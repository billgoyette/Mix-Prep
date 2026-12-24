"""Multiband Dynamics on Main: smooth the whole mix band by band.

Five bands (crossovers 120 Hz / 500 Hz / 2.5 kHz / 7 kHz). Each band's threshold comes from that band's own level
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
# base ratio, gain reduction aimed for on each band's loud moments (dB)
AMOUNT = {"Smooth": (1.3, 1.0), "Medium": (1.8, 2.0), "Firm": (2.5, 3.0)}
CROSS = (120.0, 500.0, 2500.0, 7000.0)
NAMES = ("Low", "Low-mid", "Mid", "High-mid", "High")
ATTACK_MS = (30.0, 25.0, 15.0, 8.0, 5.0)
REL_NOTE = (0.5, 0.5, 0.25, 0.25, 0.125)            # in whole notes: 1/2, 1/2, 1/4, 1/4, 1/8
REL_RANGE = ((150, 400), (120, 350), (80, 250), (60, 200), (40, 150))
REL_DEFAULT = (250, 200, 150, 100, 80)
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
    # the model's power -> the mix's level at the Main inserts (LUFS-like), from the stems' summed loudness
    k = est_lufs - 10 * math.log10(allp[act].mean() + 1e-30)
    edges = (0.0,) + CROSS + (1e9,)
    lev = []
    for b in range(5):
        sel = (BAND_CENTERS >= edges[b]) & (BAND_CENTERS < edges[b + 1])
        e = 10 * np.log10(tot[sel].sum(axis=0)[act] + 1e-30) + k
        lev.append(e)
    p95 = [float(np.percentile(e, 95)) for e in lev]
    p50 = [float(np.percentile(e, 50)) for e in lev]
    swing = [a - b for a, b in zip(p95, p50)]
    mid_sw = float(np.median(swing)) or 1.0
    base_ratio, gr = AMOUNT[strength]
    bands = []
    for b in range(5):
        f = max(0.6, min(1.4, swing[b] / mid_sw))
        ratio = round(1 + (base_ratio - 1) * f, 2)
        thr = p95[b] + DETECTOR_DB - gr / (1 - 1 / ratio)
        thr = round(max(-48.0, min(0.0, thr)), 1)
        lo, hi = REL_RANGE[b]
        rel = max(lo, min(hi, note_ms(bpm, REL_NOTE[b]))) if bpm else REL_DEFAULT[b]
        bands.append(dict(name=NAMES[b], threshold=thr, ratio=ratio, attack_ms=ATTACK_MS[b], release_ms=round(rel),
                          swing=round(swing[b], 1), level=round(p95[b], 1)))
    return dict(strength=strength, gr=gr, cross=list(CROSS), bands=bands)


def preset_attrs(mb):
    """Attribute values for the plug-in's ParameterData."""
    a = dict(firstactive="0", lastactive="4", gain="1", mix="1", autospeed="0", gang="0")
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
    return (f"Multiband Dynamics on Main ({mb['strength']}): crossovers 120 Hz / 500 Hz / 2.5 kHz / 7 kHz; about "
            f"{mb['gr']:g} dB of gain reduction on each band's loud moments. {bs}. Bands that swing more get a little "
            f"more ratio. Watch each band's meter and nudge its threshold by ear.")
