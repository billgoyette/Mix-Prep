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
}
AUTO = {"Country": "Modern Nashville", "Folk": "Natural / Americana", "Americana": "Natural / Americana",
        "Praise & Worship": "Worship", "Pop": "Modern Pop", "Rock": "Classic (70s/80s)", "Ballad": "Natural / Americana"}
MIX_STYLE_CHOICES = ["Auto (from style)"] + list(MIX_STYLES)

# Third-octave bands 25 Hz..16 kHz; each third-octave band is ~1/3 of an octave's power (-4.8 dB)
_THIRD = -10 * math.log10(3)


def target_curve(name):
    oct_db = MIX_STYLES[name]
    lo = np.log2(OCT)
    return np.interp(np.log2(BAND_CENTERS), lo, oct_db) + _THIRD


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def track_band_power(t, fader_db, cuts=None):
    """Linear band power of one track as it will sit in the mix."""
    lvl = t.m["lufs"] + fader_db + t.band_avg_db       # band levels, dB
    if cuts:
        for f, g, q in cuts:
            w = np.exp(-0.5 * (np.log2(BAND_CENTERS / f) * q * 1.5) ** 2)
            lvl = lvl + g * w
    return 10 ** (lvl / 10)


def predict(tracks, recs, extra_cuts=None):
    total = np.zeros(len(BAND_CENTERS))
    per = []
    for t, r in zip(tracks, recs):
        cuts = [(c["freq"], c["gain"], c.get("q", 1.0)) for c in r.get("eq_candidates", [])]
        cuts += (extra_cuts or {}).get(r["name"], [])
        p = track_band_power(t, r["fader_db"], cuts)
        per.append(p)
        total += p
    return total, per


def relative_to_1k(total):
    """Mix band levels relative to the 1 kHz octave (third-octave units)."""
    k = (BAND_CENTERS >= 800) & (BAND_CENTERS <= 1250)
    return _db(total) - _db(total[k].sum())


PROTECT_LOW = ("kick", "bass", "drums")
PROTECT_BODY = ("snare", "toms")   # their body lives around 100-250 Hz
NEVER_CUT = ("lead_vocal",)
AIR_ORDER = ("lead_vocal", "overheads", "acoustic", "bgv", "snare", "mandolin", "piano", "hats")


def balance(tracks, recs, st, prio):
    """Add build-up cuts and air shelves as EQ candidates. Returns a report dict."""
    name = st.get("mix_style") or "Auto (from style)"
    if name not in MIX_STYLES:
        name = AUTO.get(st["style"], "Natural / Americana")
    tgt = target_curve(name)
    extra = {}
    actions = []
    bands = BAND_CENTERS
    for _ in range(8):
        total, per = predict(tracks, recs, extra)
        rel = relative_to_1k(total)
        # compare octave-wide power around each band, so one note doesn't trigger a cut
        # but a broad pile-up does
        k3 = np.ones(3) / 3
        sm = _db(np.convolve(10 ** (rel / 10), k3, mode="same")) - _db(np.convolve(10 ** (tgt / 10), k3, mode="same"))
        zone = ((bands >= 160) & (bands <= 800)) | ((bands >= 2000) & (bands <= 6300))
        cand = np.where(zone, sm, -99)
        k = int(np.argmax(cand))
        excess = float(cand[k])
        if excess < 1.5:
            break
        f = float(bands[k])
        shares = np.array([p[k] for p in per]) / max(total[k], 1e-30)
        order = np.argsort(-shares)
        cut_to = []
        for i in order:
            t, r = tracks[i], recs[i]
            if shares[i] < 0.06 or t.role in NEVER_CUT or (f < 200 and t.role in PROTECT_LOW) \
                    or (f < 260 and t.role in PROTECT_BODY):
                continue
            if any(abs(math.log2(f0 / f)) < 0.4 for f0, _, _ in extra.get(r["name"], [])):
                continue   # already cut there once
            if any(c["gain"] <= -3 and abs(math.log2(c["freq"] / f)) < 0.4 for c in r.get("eq_candidates", [])):
                continue   # already cut hard there by its own analysis
            if prio(t) >= 85 and len(cut_to) == 0 and any(prio(tracks[j]) < 85 and shares[j] >= 0.08 for j in order):
                continue   # prefer cutting supporting parts first
            cut_to.append(i)
            if len(cut_to) == 3:
                break
        if not cut_to:
            break
        amt = -round(min(3.0, excess + 0.5), 1)
        names = [tracks[i].name for i in cut_to]
        n_play = int((shares >= 0.05).sum())
        for i in cut_to:
            extra.setdefault(recs[i]["name"], []).append((f, amt, 1.2))
            recs[i]["eq_candidates"].append(dict(
                freq=round(f), gain=amt, q=1.2, prio=62,
                why=f"Mix build-up at {f:.0f} Hz ({n_play} parts stacking, {excess:+.1f} dB over the {name} target)"))
        actions.append(f"Build-up at {f:.0f} Hz ({excess:+.1f} dB): cut {amt} dB on " + ", ".join(names))
    # dark top: add air on the parts that carry the top end
    total, per = predict(tracks, recs, extra)
    rel = relative_to_1k(total)
    top = (bands >= 6300) & (bands <= 12500)
    dark = float(np.mean(tgt[top] - rel[top]))
    if dark > 1.5:
        boost = round(min(3.0, dark * 0.8), 1)
        done = []
        for role in AIR_ORDER:
            for t, r in zip(tracks, recs):
                if t.role == role and len(done) < 3:
                    r["eq_candidates"].append(dict(freq=10000, gain=boost, q=0.7, shelf=True, prio=52,
                                                   why=f"Mix top end {dark:.1f} dB darker than the {name} target: air"))
                    done.append(t.name)
        if done:
            actions.append(f"Top end {dark:.1f} dB dark: +{boost} dB shelf at 10 kHz on " + ", ".join(done))
    # final prediction for the report
    total, per = predict(tracks, recs, {})
    rel = relative_to_1k(total)
    oct_rel, oct_tgt = [], []
    for c in OCT:
        sel = (bands >= c / 2 ** 0.5) & (bands < c * 2 ** 0.5)
        oct_rel.append(round(float(_db((10 ** (rel[sel] / 10)).sum())), 1))
        oct_tgt.append(round(float(_db((10 ** (tgt[sel] / 10)).sum())), 1))
    return dict(style=name, octaves=OCT, predicted=oct_rel, target=oct_tgt, actions=actions)
