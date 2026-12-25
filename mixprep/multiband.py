"""Multiband Dynamics on Main: smooth the whole mix band by band.

Band settings follow iZotope's mastering starting points: 2:1, 100 ms attack, 100 ms release, soft knee, the
Core band a little gentler and the Air band lower and faster. Five bands, split by four crossovers into the zones that matter in a mainstream country mix: Low (below ~100 Hz,
moved to just above the song's bass and kick fundamentals, 80-120 Hz), Body (to 400 Hz), Core (to 2 kHz),
Presence & twang (to 6 kHz), Air & sparkle. Hip-Hop / Trap: 70 / 300 / 2k / 6k, the 808 on its own. Then each
crossover learns from the mix (like Ozone's Crossover Learn): it moves within its zone's window to where the
spectrum dips and the bands either side move most independently. Each band's threshold comes from that band's own level
in Mix Prep's model of the mix, so it only catches the band's louder moments; bands that swing a lot (an 808 low
end, a 2-5 kHz region that flares) get a little more ratio, steady bands less. Attack and release are slower in
the lows and faster in the highs, the releases timed to the song.

Studio Pro stores the plug-in as an .fxpreset (XML): corner1-4 = crossovers in Hz; per band N (1-5):
lowthreshbandN = where compression starts (dB), hithreshbandN = top of the window it works in (12 = open),
ratiobandN = 1 - 1/ratio (0.9 = 10:1), attackbandN / releasebandN in seconds, gainbandN in dB; global gain
(linear), mix (0-1), knee, autospeed; firstactive/lastactive = which bands are on (0-4).
"""
import math
import numpy as np

STRENGTHS = ["Off", "Smooth", "Medium", "Firm"]
# base ratio, gain reduction on each band's nominal peaks in the loudest section (dB)
AMOUNT = {"Smooth": (1.3, 2.0), "Medium": (1.8, 4.0), "Firm": (2.5, 6.0)}
# soft knee, dB: 3 dB at Medium, a little softer for Smooth, a little harder for Firm
KNEE_DB = {"Smooth": 4.0, "Medium": 3.0, "Firm": 2.0}
# Four crossovers make the five bands - the five zones that matter in a mainstream country mix:
#   Low (kick, bass, a programmed 808) | Body (warmth, boom, mud) | Core (lead vocal, acoustic and piano body,
#   snare) | Presence & twang (vocal intelligibility, pick attack, Telecaster, banjo, steel, harshness) |
#   Air & sparkle (acoustic shimmer, cymbals, fiddle and steel sheen, sibilance)
# The low crossover follows the song (just above its bass/kick fundamentals). Hip-Hop / Trap gives the 808 its
# own sub band instead.
CROSS = (100.0, 400.0, 2000.0, 6000.0)
LOW_RANGE = (80.0, 120.0)
STYLE_CROSS = {"Hip-Hop / Trap": ((70.0, 300.0, 2000.0, 6000.0), (60.0, 90.0))}
NAMES = ("Low", "Body", "Core", "Presence", "Air")
# iZotope's mastering starting points (Multiband Compression Basics): 2:1, 100 ms attack, 100 ms release, soft
# knee, every band the same - then a slightly lower ratio on the mid band (Core) and a lower threshold with faster
# attack and release on the high band (Air).
RATIO = (2.0, 2.0, 1.8, 2.0, 2.0)
ATTACK_MS = (100.0, 100.0, 100.0, 100.0, 30.0)
RELEASE_MS = (100.0, 100.0, 100.0, 100.0, 50.0)
GR_SCALE = (1.0, 1.0, 1.0, 1.0, 1.25)      # Air: a lower threshold - a quarter more on its peaks
DETECTOR_DB = 3.0       # the plug-in's detector reads a little over the model's ~46 ms RMS


def plan(tracks, recs, st, bpm, est_lufs, note_ms):
    """Settings for Multiband Dynamics on Main, or None when it's Off (or nothing to measure)."""
    strength = st.get("main_multiband", "Off")
    if strength not in AMOUNT:
        return None
    from .vocalspace import mix_model
    from .analysis import BAND_CENTERS
    parts, n, dt = mix_model(tracks, recs)
    if not parts or n < 20:
        return None
    tot = sum(P for P, _c in parts.values())                   # [bands, frames]
    allp = tot.sum(axis=0)
    act = allp > np.percentile(allp, 20) if allp.any() else np.zeros(n, bool)
    if act.sum() < 20:
        return None
    # thresholds come from the loudest section (the choruses): there the multiband does its ~1-3 dB, the quieter
    # sections pass mostly untouched. Sections within 1 dB of the loudest count too (repeated choruses).
    loud = np.zeros(n, bool)
    secs = [x for x in (st.get("_sections") or []) if x.get("end", 0) - x.get("start", 0) >= 4]
    if secs:
        lv = []
        for x in secs:
            a, b = int(x["start"] / dt), min(n, int(x["end"] / dt))
            m = act[a:b]
            lv.append(10 * math.log10(allp[a:b][m].mean() + 1e-30) if b > a and m.any() else -999)
        top = max(lv)
        for x, l in zip(secs, lv):
            if l >= top - 1.0:
                loud[int(x["start"] / dt):min(n, int(x["end"] / dt))] = True
        loud &= act
        names = sorted({x["label"] for x, l in zip(secs, lv) if l >= top - 1.0})
    if loud.sum() < 20:
        # no section map: the loudest quarter of the song, smoothed over ~2 s
        w = max(1, int(2.0 / dt))
        sm = np.convolve(allp, np.ones(w) / w, mode="same")
        loud = act & (sm >= np.percentile(sm[act], 75))
        names = []
    # the model's power -> the mix's level at the Main inserts (LUFS-like), from the stems' summed loudness
    cross, why_x = crossovers(tracks, st.get("style"), tot, loud)
    k = est_lufs - 10 * math.log10(allp[act].mean() + 1e-30)
    edges = (0.0,) + tuple(cross) + (1e9,)
    lev = []
    for b in range(5):
        sel = (BAND_CENTERS >= edges[b]) & (BAND_CENTERS < edges[b + 1])
        e = 10 * np.log10(tot[sel].sum(axis=0) + 1e-30) + k
        lev.append(e)
    # nominal peak: near the top of the band's level in the loudest section (98th percentile of ~46 ms frames,
    # plus what the plug-in's detector reads over that) - the band compresses by the chosen amount there
    p95 = [float(np.percentile(e[loud], 98)) for e in lev]
    p50 = [float(np.percentile(e[act], 50)) for e in lev]           # swing: against the song's typical level
    swing = [a - b for a, b in zip(p95, p50)]
    _ratio, gr = AMOUNT[strength]
    bands = []
    for b in range(5):
        ratio = RATIO[b]
        thr = p95[b] + DETECTOR_DB - gr * GR_SCALE[b] / (1 - 1 / ratio)
        thr = round(max(-48.0, min(0.0, thr)), 1)
        bands.append(dict(name=NAMES[b], threshold=thr, ratio=ratio, attack_ms=ATTACK_MS[b], release_ms=RELEASE_MS[b],
                          swing=round(swing[b], 1), level=round(p95[b], 1)))
    return dict(strength=strength, gr=gr, cross=list(cross), cross_why=why_x, bands=bands, from_sections=names,
                knee=KNEE_DB[strength])


# where each crossover may move when it learns from the mix (Hz)
WINDOWS = ((70.0, 130.0), (300.0, 600.0), (1600.0, 2800.0), (4500.0, 8000.0))
STYLE_WINDOWS = {"Hip-Hop / Trap": ((55.0, 100.0), (220.0, 400.0), (1600.0, 2800.0), (4500.0, 8000.0))}


def _nice(f):
    step = 5 if f < 200 else 10 if f < 1000 else 50
    return float(round(f / step) * step)


def crossovers(tracks, style=None, tot=None, frames=None):
    """Learn the four crossovers from the mix, like Ozone's Crossover Learn: each one looks inside its zone's
    window for the most natural split - a dip in the spectrum, where the bands on either side also move most
    independently over time (so one band's peaks don't drag the other). A gentle pull toward the zone's usual
    point keeps it from wandering on flat material. The low one also stays above the bass/kick fundamentals."""
    from .analysis import BAND_CENTERS
    base, _lr = STYLE_CROSS.get(style, (CROSS, LOW_RANGE))
    wins = list(STYLE_WINDOWS.get(style, WINDOWS))
    why = []
    funds = [t.m.get("fundamental_hz") for t in tracks if t.role in ("bass", "kick")
             and 30 < (t.m.get("fundamental_hz") or 0) < 200]
    if funds:
        lo_min = max(wins[0][0], max(funds) * 1.2)
        wins[0] = (lo_min, max(wins[0][1], lo_min * 1.35))
    if tot is None or frames is None or frames.sum() < 20:
        out = [_nice(min(max(c, w[0]), w[1])) for c, w in zip(base, wins)]
        return tuple(out), ["the usual zone points (not enough of the mix to learn from)"]
    P = tot[:, frames] + 1e-30
    lev = 10 * np.log10(P.mean(axis=1))
    env = 10 * np.log10(P)
    out, prev = [], 0.0
    for k, (w0, w1) in enumerate(wins):
        best = None
        for i in range(len(BAND_CENTERS) - 1):
            e = math.sqrt(BAND_CENTERS[i] * BAND_CENTERS[i + 1])
            if not (w0 <= e <= w1) or e <= prev * 1.5:
                continue
            nb = [j for j in range(len(BAND_CENTERS)) if w0 / 1.6 <= BAND_CENTERS[j] <= w1 * 1.6]
            valley = (lev[i] + lev[i + 1]) / 2 - float(np.mean(lev[nb]))
            lo_ = env[max(0, i - 1):i + 1].mean(axis=0)
            hi_ = env[i + 1:i + 3].mean(axis=0)
            c = float(np.corrcoef(lo_, hi_)[0, 1]) if lo_.std() > 0 and hi_.std() > 0 else 1.0
            score = valley / 3.0 + 2.0 * c + 0.5 * abs(math.log2(e / base[k]))
            if best is None or score < best[0]:
                best = (score, e, valley, c)
        if best is None:
            f = _nice(min(max(base[k], w0), w1))
            out.append(f)
            prev = f
            continue
        f = _nice(best[1])
        out.append(f)
        prev = f
        why.append(f"{NAMES[k]}/{NAMES[k + 1]} at {f / 1000:g} kHz" if f >= 1000 else
                   f"{NAMES[k]}/{NAMES[k + 1]} at {f:g} Hz")
    return tuple(out), ["learned from the loudest section: " + ", ".join(why) +
                        " - each where the spectrum dips and the bands either side move most independently"]


def preset_attrs(mb):
    """Attribute values for the plug-in's ParameterData."""
    a = dict(firstactive="0", lastactive="4", gain="1", mix="1", autospeed="0", gang="0",
             knee=f"{mb.get('knee', 3.0):g}")
    for i, c in enumerate(mb["cross"], 1):
        a[f"corner{i}"] = f"{c:g}"
    for i, b in enumerate(mb["bands"], 1):
        a[f"lowthreshband{i}"] = f"{b['threshold']:g}"
        a[f"hithreshband{i}"] = "12"
        a[f"ratioband{i}"] = repr(round(1 - 1 / b["ratio"], 6))
        a[f"attackband{i}"] = repr(b["attack_ms"] / 1000)
        a[f"releaseband{i}"] = repr(b["release_ms"] / 1000)
        a[f"gainband{i}"] = "0"
        for k in ("intmute", "extmute", "solo", "bypass"):
            a[f"{k}band{i}"] = "0"
    return a


def text(mb):
    bs = "; ".join(f"{b['name']} {b['threshold']:g} dB {b['ratio']:g}:1, {b['attack_ms']:g}/{b['release_ms']:g} ms"
                   for b in mb["bands"])
    xs = " / ".join(f"{c / 1000:g} kHz" if c >= 1000 else f"{c:g} Hz" for c in mb["cross"])
    xw = f" ({'; '.join(mb['cross_why'])})" if mb.get("cross_why") else ""
    return (f"Multiband Dynamics on Main ({mb['strength']}, knee {mb.get('knee', 3.0):g} dB): crossovers {xs}{xw}; "
            f"about "
            f"{mb['gr']:g} dB of gain reduction on each band's peaks in the loudest section"
            f"{' (' + ', '.join(mb['from_sections']) + ')' if mb.get('from_sections') else ''}; quieter sections pass "
            f"mostly untouched. {bs}. iZotope's starting points: 2:1, 100 ms attack and release, soft knee; Core a "
            f"little gentler (1.8:1), Air a lower threshold and faster. Watch each band's meter and nudge by ear.")
