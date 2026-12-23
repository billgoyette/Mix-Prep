"""Whole-mix tonal balance: predict the mix spectrum from the stems at their planned
faders, compare it with a mix-style target, and fix build-ups / dark tops.

Curves are octave-band power relative to the 1 kHz octave (dB). They are starting
targets drawn from typical mixes of each kind, meant to be refined by ear.
"""
import math

import numpy as np

from .analysis import BAND_CENTERS

OCT = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
MIX_STYLES = {
    # mid-forward, controlled lows, bright and open top
    "Modern Nashville": [5.0, 4.0, 2.0, 1.0, 0.0, -0.5, -2.5, -4.5, -8.0],
    # big lows, scooped mids, bright top
    "Modern Pop": [8.0, 6.5, 3.5, 1.0, 0.0, -1.5, -3.0, -4.5, -8.0],
    # balanced, natural acoustic sound
    "Natural / Americana": [5.5, 5.0, 3.0, 1.5, 0.0, -1.5, -3.5, -6.0, -10.0],
    # warmer, rounder, softer top (70s/80s records)
    "Classic (70s/80s)": [5.0, 5.0, 4.0, 2.5, 0.0, -2.0, -4.5, -7.5, -12.0],
    # full lows and pads, smooth bright top
    "Worship": [7.0, 5.5, 3.0, 1.5, 0.0, -1.5, -3.0, -5.0, -8.5],
    # warm lows, present mids, softer and less hyped top than mainstream pop
    "Indie Pop": [6.0, 5.0, 3.0, 1.5, 0.0, -1.0, -3.0, -6.0, -10.5],
    # acoustic-led: lighter lows, natural mids, gentle top
    "Folk": [3.5, 4.0, 3.0, 1.5, 0.0, -1.5, -3.5, -6.0, -10.0],
    # warm and roomy, low-mid body, rolled-off intimate top
    "Modern Alt Folk": [4.5, 4.5, 3.5, 2.0, 0.0, -1.5, -4.0, -7.0, -11.5],
    # sub-heavy: 808 and kick well over the mids, lean low-mids, crisp top
    "Hip-Hop / Trap": [10.0, 7.0, 3.0, 1.0, 0.0, -1.5, -3.0, -4.5, -8.5],
}
from .vibes import VIBES
MIX_STYLES.update({name: v["curve"] for name, v in VIBES.items()})
AUTO = {"Country": "Modern Nashville", "Folk": "Folk", "Americana": "Natural / Americana",
        "Praise & Worship": "Worship", "Pop": "Modern Pop", "Rock": "Classic (70s/80s)", "Ballad": "Natural / Americana",
        "Indie Pop": "Indie Pop", "Alt Folk": "Modern Alt Folk",
        "Hip-Hop / Trap": "Hip-Hop / Trap"}
MIX_STYLE_CHOICES = ["Auto (from style)"] + list(MIX_STYLES)

# Third-octave bands 25 Hz..16 kHz; each third-octave band is ~1/3 of an octave's power (-4.8 dB)
_THIRD = -10 * math.log10(3)


def target_curve(name, octaves=None):
    oct_db = octaves if octaves is not None else MIX_STYLES[name]
    lo = np.log2(OCT)
    return np.interp(np.log2(BAND_CENTERS), lo, oct_db) + _THIRD


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def track_band_power(t, fader_db, cuts=None):
    """Linear band power of one track as it will sit in the mix."""
    # unweighted average power (LUFS is K-weighted and under-reads bass-heavy tracks by several dB)
    lvl = t.m.get("mean_power_db", t.m["lufs"]) + fader_db + t.band_avg_db       # band levels, dB
    if cuts:
        for c in cuts:
            f, g, q = c[0], c[1], c[2]
            shelf = c[3] if len(c) > 3 else False
            x = np.log2(BAND_CENTERS / f)
            if shelf:
                w = 1 / (1 + np.exp(-3 * x)) if f >= 1000 else 1 / (1 + np.exp(3 * x))
            else:
                w = np.exp(-0.5 * (x * q * 1.5) ** 2)
            lvl = lvl + g * w
    return 10 ** (lvl / 10)


PAIRS = []   # set by balance(): (index a, index b, correlation after alignment)


def predict(tracks, recs, extra_cuts=None):
    total = np.zeros(len(BAND_CENTERS))
    per = []
    for t, r in zip(tracks, recs):
        cuts = [(c["freq"], c["gain"], c.get("q", 1.0), bool(c.get("shelf"))) for c in r.get("eq_candidates", [])]
        cuts += (extra_cuts or {}).get(r["name"], [])
        p = track_band_power(t, r["fader_db"], cuts)
        per.append(p)
        total += p
    # two mics on one source add coherently in the lows (up to +3 dB over unrelated tracks)
    for a, b, rho in PAIRS:
        w = np.clip(1.0 - np.log2(np.maximum(BAND_CENTERS, 1) / 250.0), 0, 1)   # full below 250 Hz, gone by 500 Hz
        extra = 2 * rho * w * np.sqrt(per[a] * per[b])
        total += extra
        per[a] = per[a] + extra / 2
        per[b] = per[b] + extra / 2
    return total, per


# Measured correction: real exported mixes vs Mix Prep's prediction (octave dB), averaged over three
# songs (Fearfully Wonderfully, Fighter, Lies) once mic pairs are summed coherently (see predict()).
CALIBRATION = [0.9, 1.8, 2.8, 1.7, 0.0, -0.1, 0.9, 1.4, 4.5]


def relative_to_1k(total):
    """Mix band levels relative to the 1 kHz octave (third-octave units), with the measured correction."""
    k = (BAND_CENTERS >= 800) & (BAND_CENTERS <= 1250)
    corr = np.interp(np.log2(BAND_CENTERS), np.log2(OCT), CALIBRATION)
    return _db(total) - _db(total[k].sum()) + corr


LOW_OWNERS = ("kick", "bass", "drums")
PROTECT_BODY = ("snare", "toms")          # their body lives around 100-250 Hz
NEVER_CUT = ("lead_vocal",)
AIR_ROLES = ("lead_vocal", "overheads", "acoustic", "bgv", "hats", "snare", "mandolin", "piano", "percussion")
PRESENCE_ROLES = ("lead_vocal", "acoustic", "snare", "electric", "bgv")
# when the usual parts are already at their limit, these may carry some of the top end too
TOP_HELPERS = ("piano", "electric", "mandolin", "keys", "strings", "organ", "shaker", "tambourine", "percussion",
               "acoustic", "bgv", "snare", "overheads", "hats")
MAX_CUT, MAX_BOOST = -6.0, 4.5
# the balance step only nudges parts gently; the broad remainder goes to one Pro EQ on Main
BAL_CUT, BAL_BOOST = -4.0, 3.0
_CUT, _BOOST = BAL_CUT, BAL_BOOST
MAX_LIFTED = 6          # at most this many parts get a balance lift in any one octave
MAIN_MAX = 3.0          # Main bus EQ stays gentle: no band beyond +/-3 dB


def _adjust(r, freq, gain, q, shelf, why):
    """Add gain to the track's EQ move at this spot (or create one). Returns the gain actually added."""
    k = r.get("_bal_scale", 1.0)          # EQ amount, and half again on pre-processed parts
    if k <= 0.05:
        return 0.0
    BAL_CUT, BAL_BOOST = _CUT * k, _BOOST * k
    for c in r["eq_candidates"]:
        if bool(c.get("shelf")) == shelf and abs(math.log2(c["freq"] / freq)) < 0.34:
            old = c["gain"]
            # gentle: the balance never pushes a move past BAL_CUT / BAL_BOOST (moves already past it stay)
            new = max(min(old, BAL_CUT), old + gain) if gain < 0 else min(max(old, BAL_BOOST), old + gain)
            added = new - old
            if abs(added) < 0.1:
                return 0.0
            c["gain"] = round(new, 1)
            c["prio"] = max(c.get("prio", 50), 66)
            c.setdefault("locked", True)
            if why not in c["why"]:
                c["why"] += "; " + why
            return added
    g = max(BAL_CUT, min(BAL_BOOST, gain))
    r["eq_candidates"].append(dict(freq=round(freq), gain=round(g, 1), q=q, shelf=shelf, prio=66, locked=True, why=why))
    return g


def _octave_diff(tracks, recs, tgt):
    total, per = predict(tracks, recs)
    rel = relative_to_1k(total)
    out = []
    for c in OCT:
        sel = (BAND_CENTERS >= c / 2 ** 0.5) & (BAND_CENTERS < c * 2 ** 0.5)
        out.append(float(_db((10 ** (rel[sel] / 10)).sum()) - _db((10 ** (tgt[sel] / 10)).sum())))
    return np.array(out), total, per


def _guarded(t):
    """Protected parts (other than the lead vocal, which keeps its own rules) are never cut or turned down here."""
    from .strategy import light, protected
    return (protected(t) or light(t) or bool(getattr(t, "repair", None))) and t.role not in NEVER_CUT


def balance(tracks, recs, st, prio, pairs=()):
    """Close the gap between the predicted mix and the mix-style target, octave by octave."""
    idx = {t.name: i for i, t in enumerate(tracks)}
    PAIRS[:] = [(idx[p["primary"]], idx[p["secondary"]], abs(p.get("corr_best", 0.0)))
                for p in pairs if p["primary"] in idx and p["secondary"] in idx]
    ref = st.get("reference")
    if ref:
        name = f"Reference: {ref['name']}"
        tgt_style = target_curve(None, ref["octaves"])
    elif (st.get("custom") or {}).get("tone") and (st.get("mix_style") or "Auto (from style)") not in MIX_STYLES:
        name = f"Learned: {st.get('custom_name')}"
        tgt_style = target_curve(None, st["custom"]["tone"])
    else:
        name = st.get("mix_style") or "Auto (from style)"
        if name not in MIX_STYLES:
            name = AUTO.get(st["style"], "Natural / Americana")
        tgt_style = target_curve(name)
    # match strength: 100% aims at the style target, 50% halfway from the mix as it stands, 0% leaves it alone
    s = max(0.0, min(1.0, float(st.get("match", 100) or 0) / 100.0))
    rel0 = relative_to_1k(predict(tracks, recs)[0])
    tgt = rel0 + s * (tgt_style - rel0)
    log = {}
    done = set()
    trims = {}
    for _ in range(90):
        diff, total, per = _octave_diff(tracks, recs, tgt)
        diff = diff - diff[OCT.index(1000)]          # 1 kHz is the anchor
        ad = np.abs(diff)
        for j in done:
            ad[j] = 0
        k = int(np.argmax(ad))
        d = float(diff[k])
        if abs(d) < 1.0:
            break
        f = OCT[k]
        sel = (BAND_CENTERS >= f / 2 ** 0.5) & (BAND_CENTERS < f * 2 ** 0.5)
        shares = np.array([p[sel].sum() for p in per]) / max(total[sel].sum(), 1e-30)
        step = max(-2.0, min(2.0, -d))
        moved = []
        if d > 0:   # too much energy here: cut the main contributors
            order = [i for i in np.argsort(-shares) if shares[i] >= 0.05]
            for i in order:
                t = tracks[i]
                if _guarded(t):
                    continue
                if t.role in NEVER_CUT and (f >= 500 or any(c["gain"] <= -3 and abs(math.log2(c["freq"] / f)) < 0.5
                                                              for c in recs[i]["eq_candidates"])):
                    continue   # the lead vocal gives up at most ~3 dB, and only below 500 Hz
                if f in (250,) and t.role in PROTECT_BODY:
                    continue
                if f <= 125 and t.role not in LOW_OWNERS and shares[i] < 0.2:
                    continue
                shelf = f >= 8000            # lows use bells at 63 / 125 Hz so the two octaves can be set separately
                fr = 9000 if f >= 8000 else f
                why = (f"Mix too heavy at {f if f < 1000 else str(f // 1000) + 'k'}"
                       f"{' Hz' if f < 1000 else 'Hz'} vs the {name} target")
                stp = max(step, -1.0) if t.role in NEVER_CUT else step
                if _adjust(recs[i], fr, stp, 0.7 if shelf else (1.0 if f <= 125 else 0.9), shelf, why):
                    moved.append(t.name)
                elif f < 1000 and shares[i] >= 0.08 and trims.get(i, 0) > -3 and t.role not in NEVER_CUT \
                        and not (f > 125 and (t.role in LOW_OWNERS or prio(t) >= 85)):
                    # its EQ at this spot is used up: bring the whole part down 1 dB
                    recs[i]["fader_db"] = round(recs[i]["fader_db"] - 1.0, 1)
                    trims[i] = trims.get(i, 0) - 1
                    recs[i]["notes"].append(f"Fader lowered 1 dB for the mix build-up around {f} Hz (EQ there already at its limit)")
                    moved.append(t.name + " (fader)")
                if len(moved) >= (3 if f > 125 else 2):
                    break
        else:       # too little energy: lift the parts that carry this range
            roles = AIR_ROLES if f >= 8000 else PRESENCE_ROLES if f >= 2000 else LOW_OWNERS if f <= 125 else ()
            cands = [i for i in np.argsort(-shares) if tracks[i].role in roles]
            if f >= 2000:
                cands += [i for i in np.argsort(-shares) if tracks[i].role in TOP_HELPERS and i not in cands
                          and shares[i] >= 0.02]
            if f >= 8000:
                # air comes best from attacks (drum hits, picked and strummed notes) and the vocal, not from held
                # chords and pads - sustained highs tire the ear. Bright-on-the-hit parts go first; held parts
                # (pads, organ, strings) only add air if nothing else can.
                def _held(i):
                    return tracks[i].role in ("pad", "organ", "strings", "choir") or tracks[i].m.get("transient_db", 10) < 6
                cands = [i for i in cands if not _held(i)] + [i for i in cands if _held(i)]
            lifted = log.get((f, "lift"), set())
            from .strategy import depth as _depth, light as _light, TRANSIENT_ROLES

            def _sustained(i):
                return not (tracks[i].role in TRANSIENT_ROLES or tracks[i].info["family"] == "drums")
            if f < 8000:
                # Moulton's spectral management: the most important part claims the octave, so sustained parts
                # are offered the lift in priority order...
                cands = sorted(cands, key=lambda i: (not _sustained(i), -prio(tracks[i])))
            for i in cands:
                if f < 8000 and _sustained(i) and any(
                        j != i and _sustained(j) and prio(tracks[j]) > prio(tracks[i]) and any(
                            c["gain"] >= 1.0 and not c.get("shelf") and abs(math.log2(c["freq"] / f)) < 0.5
                            for c in recs[j]["eq_candidates"]) for j in range(len(tracks))):
                    continue   # ...and a less important sustained part doesn't boost where it does (masking)
                if _light(tracks[i]) or getattr(tracks[i], "repair", None):
                    continue   # already-processed drums keep their printed tone; repaired ones get their own target
                if tracks[i].role == "bass" and f <= 125:
                    continue   # the bass keeps its dip for the kick; extra lows come from the Main EQ shelf
                if f >= 4000 and _depth(tracks[i]) <= -0.5:
                    continue   # parts placed in back keep their softer top
                if f >= 4000 and tracks[i].info.get("dark"):
                    continue   # dark on purpose (rubber bridge): its muted top is the sound
                if f >= 4000 and recs[i].get("_bright"):
                    continue   # bright as recorded: other parts (or the Main EQ) supply the top
                if len(lifted) >= MAX_LIFTED and tracks[i].name not in lifted:
                    continue   # don't spread the same lift over every part - the Main EQ takes the rest
                if f >= 8000 and tracks[i].role in ("overheads", "hats") and any(
                        c.get("shelf") and c["freq"] >= 5000 and c["gain"] >= 2.0 for c in recs[i]["eq_candidates"]):
                    continue   # cymbals are bright already: at most +2 dB of air on overheads / hats
                shelf = f >= 8000
                fr = 10000 if f >= 8000 else f
                why = (f"Mix short of {f if f < 1000 else str(f // 1000) + 'k'}{' Hz' if f < 1000 else 'Hz'} "
                       f"vs the {name} target")
                stp = min(step, 2.0 - next((c["gain"] for c in recs[i]["eq_candidates"] if c.get("shelf")
                                            and c["freq"] >= 5000), 0.0)) if (f >= 8000 and tracks[i].role in
                                                                              ("overheads", "hats")) else step
                if stp > 0.1 and _adjust(recs[i], fr, stp, 0.7 if shelf else 1.0, shelf, why):
                    moved.append(tracks[i].name)
                if len(moved) >= 4:
                    break
        if not moved and d > 0 and f >= 160:
            # many small contributors (big arrangements): a little off each supporting part that adds here
            for i in [i for i in np.argsort(-shares) if shares[i] >= 0.02]:
                t = tracks[i]
                if _guarded(t) or t.role in NEVER_CUT or (f == 250 and t.role in PROTECT_BODY):
                    continue
                if t.role in LOW_OWNERS or prio(t) >= 85:
                    if f > 500 or any(c["gain"] <= -4 and abs(math.log2(c["freq"] / f)) < 0.34
                                      for c in recs[i]["eq_candidates"]):
                        continue   # kick / bass / core parts give up at most ~4 dB, only at 250-500 Hz
                shelf = f >= 8000
                why = (f"Mix too heavy at {f if f < 1000 else str(f // 1000) + 'k'}"
                       f"{' Hz' if f < 1000 else 'Hz'} vs the {name} target (shared out over the parts that add there)")
                if _adjust(recs[i], 9000 if shelf else f, -1.0, 0.7 if shelf else 0.9, shelf, why):
                    moved.append(t.name)
                if len(moved) >= 8:
                    break
        if not moved and d > 0 and f < 1000:
            # EQ is used up on these parts: pull the biggest contributor down a little
            # (kick/bass for 63-125 Hz, supporting parts above that)
            for i in [i for i in np.argsort(-shares) if shares[i] >= 0.1]:
                t = tracks[i]
                if _guarded(t) or t.role in NEVER_CUT or t.role in LOW_OWNERS and f > 125 or prio(t) >= 85 and f > 125:
                    continue
                if f <= 125 and t.role not in LOW_OWNERS:
                    continue
                if trims.get(i, 0) > -3:
                    recs[i]["fader_db"] = round(recs[i]["fader_db"] - 1.0, 1)
                    trims[i] = trims.get(i, 0) - 1
                    recs[i]["notes"].append(f"Fader lowered 1 dB to ease the mix build-up around {f} Hz")
                    moved.append(t.name + " (fader)")
                    break
        if not moved:
            done.add(k)
            continue
        key = (f, "cut" if d > 0 else "lift")
        log.setdefault(key, set()).update(moved)
    actions = []
    for (f, kind), names in sorted(log.items()):
        lab = f"{f} Hz" if f < 1000 else f"{f // 1000} kHz"
        actions.append(f"{'Cut' if kind == 'cut' else 'Lift'} around {lab} on " + ", ".join(sorted(names)))
    diff, total, per = _octave_diff(tracks, recs, tgt)
    tracks_only = _octaves(relative_to_1k(total))
    main_eq = _main_eq(total, tgt) if st.get("main_eq", True) else []
    rel = relative_to_1k(total * 10 ** (eq_curve(main_eq) / 10))
    oct_rel = _octaves(rel)
    oct_tgt = _octaves(tgt_style)
    if main_eq:
        actions.append("Main bus Pro EQ (gentle, whole mix): " + "; ".join(_band_text(b) for b in main_eq))
    short = []
    oct_eff = _octaves(tgt)        # what this match strength aims for
    anchor = oct_rel[OCT.index(1000)] - oct_eff[OCT.index(1000)]
    for c, a, b in zip(OCT, oct_rel, oct_eff):
        g = (a - b) - anchor
        if abs(g) >= 1.5:
            lab = f"{c} Hz" if c < 1000 else f"{c // 1000} kHz"
            short.append(f"{lab} still {abs(g):.1f} dB {'over' if g > 0 else 'under'} the target")
    if short and not st.get("main_eq", True):
        actions.append("Main tone EQ is off, so the tracks alone carry the match: " + "; ".join(short)
                       + ". Tick Main tone EQ to close the rest gently on the whole mix.")
    elif short:
        actions.append("Not reached even with the gentle Main EQ (it stays within +/-3 dB): " + "; ".join(short)
                       + ". Check by ear - the arrangement may simply sit differently from this style.")
    if s < 1.0:
        actions.insert(0, f"Match strength {s * 100:.0f}%: the moves go {s * 100:.0f}% of the way from the mix "
                          f"as it stands toward the {name} target")
    return dict(style=name, octaves=OCT, predicted=oct_rel, target=oct_tgt, actions=actions, match=round(s * 100),
                tracks_only=tracks_only, main_eq=main_eq)


def eq_curve(moves):
    """dB response (third-octave bands) of a list of EQ moves, same shapes as track_band_power."""
    out = np.zeros(len(BAND_CENTERS))
    for m in moves:
        x = np.log2(BAND_CENTERS / m["freq"])
        if m.get("shelf"):
            w = 1 / (1 + np.exp(-3 * x)) if m["freq"] >= 1000 else 1 / (1 + np.exp(3 * x))
        else:
            w = np.exp(-0.5 * (x * m.get("q", 1.0) * 1.5) ** 2)
        out += m["gain"] * w
    return out


def _octaves(curve):
    res = []
    for c in OCT:
        sel = (BAND_CENTERS >= c / 2 ** 0.5) & (BAND_CENTERS < c * 2 ** 0.5)
        res.append(round(float(_db((10 ** (curve[sel] / 10)).sum())), 1))
    return res


# Main bus bands: (Pro EQ band, freq, q, shelf, octaves it answers for)
MAIN_BANDS = [("lf", 80, 0.7, True, (63, 125)), ("lmf", 350, 0.7, False, (250, 500)), ("mf", 2000, 0.9, False, (2000,)),
              ("hmf", 5500, 0.8, False, (4000, 8000)), ("hf", 12000, 0.7, True, (16000,))]


def _main_eq(total, tgt):
    """Gentle broad Pro EQ on Main for what the track moves leave: up to +/-3 dB, wide bells and shelves."""
    bands = list(MAIN_BANDS)
    gains = {b[0]: 0.0 for b in bands}
    t_oct = np.array(_octaves(tgt))
    d0 = np.array(_octaves(relative_to_1k(total))) - t_oct
    d0 = d0 - d0[OCT.index(1000)]
    if d0[OCT.index(125)] > 0.5 and d0[OCT.index(63)] < d0[OCT.index(125)] - 2.0:
        # a 125 Hz build-up over a sub that is already light: a wide bell at 125 Hz takes the build-up without
        # thinning the bottom octave (a low shelf would cut both)
        bands[0] = ("lf", 125, 0.9, False, (125,))
    for _ in range(12):
        moves = [dict(band=b, freq=f, q=q, shelf=sh, gain=gains[b]) for b, f, q, sh, _o in bands]
        p_oct = np.array(_octaves(relative_to_1k(total * 10 ** (eq_curve(moves) / 10))))
        d = (p_oct - t_oct) - (p_oct[OCT.index(1000)] - t_oct[OCT.index(1000)])
        for b, f, q, sh, octs in bands:
            err = float(np.mean([d[OCT.index(o)] for o in octs]))
            gains[b] = max(-MAIN_MAX, min(MAIN_MAX, gains[b] - 0.6 * err))
    out = []
    for b, f, q, sh, _o in bands:
        g = round(gains[b] * 2) / 2          # half-dB steps
        if abs(g) >= 0.5:
            out.append(dict(band=b, freq=f, q=q, shelf=sh, gain=g))
    return out


def _band_text(b):
    hz = f"{b['freq']} Hz" if b["freq"] < 1000 else f"{b['freq'] / 1000:g} kHz"
    return f"{b['gain']:+.1f} dB {'shelf' if b['shelf'] else 'wide bell'} at {hz}"
