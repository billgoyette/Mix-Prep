"""Vocal space: does the lead vocal "float" - slightly above the band, clear in its own range, steady, and not
fought from the centre? Report only; nothing is changed.

Measured where the lead sings, on Mix Prep's model of the mix (each stem's third-octave band levels per frame
with its fader, EQ, volume rides and pan applied), the way the research measures commercial records:

  - Vocal over the band (LAR): A-weighted level of the lead vs everything else, in 1-second segments, skipping
    segments where either is more than 20 dB below its own maximum (Gerdes & Siedenburg 2023, JASA-EL 3, 043201:
    1990-2020 averages Country 3.9 dB, Pop 2.7, Rock 0.2, Metal -3.1; solo artists higher).
  - Its own range (0.5-4 kHz): long-term level of the lead vs the band in each third octave. Commercial mixes
    put the lead up to ~2.5 dB above the band here (Buergel et al. 2021, Frontiers in Psychology 12:769663).
  - Glimpses: share of the moments and bands in 0.5-4 kHz where the lead is at least 3 dB clear of everything
    else - the local-SNR criterion of the glimpsing model of hearing a voice in a mixture (Cooke 2006, JASA 119).
  - Centre clearance (1-4 kHz): the lead vs the part of the band that sits in the centre with it. Hard-panned
    parts don't compete for the centre; centred ones do.
  - Steadiness: spread of the lead-over-band level from phrase to phrase, after the rides.
  - Dryness: the lead's reverb send against the band's average - a dry voice in a wetter bed reads as in front.
"""
import math

import numpy as np

from .analysis import BAND_CENTERS, FFT, _band_matrix

# vocal over the band (dB), measured where the lead sings. Country, Pop and Rock from the study above; Folk,
# Worship and Ballad estimated from it (sparse, singer-led and solo records run highest). Calibrate from
# separated reference tracks with measure_separated().
LAR_TARGET = {"Country": (3.0, 6.0), "Folk": (4.0, 8.0), "Alt Folk": (3.5, 7.5), "Americana": (3.0, 7.0),
              "Praise & Worship": (3.0, 6.0), "Pop": (2.0, 5.0), "Indie Pop": (1.5, 4.5), "Rock": (0.0, 3.0),
              "Ballad": (4.0, 8.0), "Hip-Hop / Trap": (2.5, 5.5)}
VOCAL_SHIFT = {"Upfront": 1.0, "Balanced": 0.0, "Blended": -1.5}
GLIMPSE_DB = 3.0
BAND = (BAND_CENTERS >= 500) & (BAND_CENTERS <= 4000)
CENTRE = (BAND_CENTERS >= 1000) & (BAND_CENTERS <= 4000)


def _a_weight(f):
    f2 = np.asarray(f, float) ** 2
    ra = (12194.0 ** 2 * f2 ** 2) / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2))
                                    * (f2 + 12194.0 ** 2))
    return (ra / (ra[np.argmin(np.abs(np.asarray(f) - 1000))])) ** 2       # power weights, 1 kHz = 1


AW = _a_weight(BAND_CENTERS)


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def _eq_curve(cands):
    lvl = np.zeros(len(BAND_CENTERS))
    for c in cands:
        f, g, q, shelf = c["freq"], c["gain"], c.get("q", 1.0), bool(c.get("shelf"))
        x = np.log2(BAND_CENTERS / f)
        if shelf:
            w = 1 / (1 + np.exp(-3 * x)) if f >= 1000 else 1 / (1 + np.exp(3 * x))
        else:
            w = np.exp(-0.5 * (x * q * 1.5) ** 2)
        lvl = lvl + g * w
    return 10 ** (lvl / 10)


def _centre_share(t, pan):
    """Share of a part's power that sits in the centre with a centred vocal (1 centred, 0 hard-panned)."""
    if getattr(t, "is_stereo", False):
        return float(np.clip(t.m.get("correlation", 0.0), 0.0, 1.0))
    th = (np.clip(pan, -100, 100) / 100.0 + 1) * math.pi / 4
    return float(math.sin(2 * th))


def _ride_offsets(lanes, name, n, dt):
    lane = (lanes or {}).get(name)
    if not lane or not lane.get("points"):
        return np.zeros(n)
    pts = lane["points"]
    ts = np.array([p[0] for p in pts], float)
    vs = np.array([p[1] for p in pts], float)
    return np.interp(np.arange(n) * dt, ts, vs)


def _metrics(V, A, C, dt, active):
    """V, A, C: [bands, frames] linear power of the lead, the whole band, and the band's centred part."""
    n = V.shape[1]
    seg = max(int(round(1.0 / dt)), 1)
    nseg = n // seg
    if nseg < 4:
        return None
    va = (V * AW[:, None]).sum(axis=0)
    aa = (A * AW[:, None]).sum(axis=0)
    vs = va[:nseg * seg].reshape(nseg, seg).mean(axis=1)
    as_ = aa[:nseg * seg].reshape(nseg, seg).mean(axis=1)
    act = active[:nseg * seg].reshape(nseg, seg).mean(axis=1) >= 0.5
    vdb, adb = _db(vs), _db(as_)
    keep = act & (vdb > vdb.max() - 20) & (adb > adb.max() - 20)
    if keep.sum() < 4:
        return None
    lar_seg = vdb[keep] - adb[keep]
    lar = float(lar_seg.mean())
    # phrases: runs of kept segments; the spread of their average level over the band
    phrases, cur = [], []
    for k in range(nseg):
        if keep[k]:
            cur.append(vdb[k] - adb[k])
        elif cur:
            phrases.append(float(np.mean(cur)))
            cur = []
    if cur:
        phrases.append(float(np.mean(cur)))
    spread = float(np.std(phrases)) if len(phrases) >= 3 else float(np.std(lar_seg))
    # frames where the lead sings (inside kept segments)
    fk = np.repeat(keep, seg)
    fk = np.concatenate([fk, np.zeros(n - len(fk), bool)]) & active
    Vs, As, Cs = V[:, fk], A[:, fk], C[:, fk]
    band = _db(Vs[BAND].mean(axis=1)) - _db(As[BAND].mean(axis=1))      # long-term, per third octave
    centre = float(_db(Vs[CENTRE].mean()) - _db(Cs[CENTRE].mean()))
    vb, ab = _db(Vs[BAND]), _db(As[BAND])
    # cells where the voice has something to say (within 30 dB of its own strong level in that band)
    live = vb > (np.percentile(vb, 95, axis=1, keepdims=True) - 30)
    glimpse = float(((vb - ab) >= GLIMPSE_DB)[live].mean() * 100) if live.any() else 0.0
    worst = int(np.argmin(band))
    return dict(lar=round(lar, 1), band=round(float(band.mean()), 1),
                band_worst=(float(BAND_CENTERS[BAND][worst]), round(float(band[worst]), 1)),
                glimpse=round(glimpse), centre=round(centre, 1), spread=round(spread, 1),
                phrases=len(phrases), seconds=int(keep.sum()))


def _fmt_hz(f):
    return f"{f / 1000:g} kHz" if f >= 1000 else f"{f:.0f} Hz"


# The lead vocal is also heard through its own effects. Each send adds the vocal at roughly its send level: the
# doubler and the plate fully, the delay a bit more (its repeats add up), the exciter partly (it carries only the
# top of the voice). Checked against separated stems of three real mixes: the model read 0.4-1.4 dB low without it.
FX_WEIGHT = {"Double": 1.0, "Reverb": 1.0, "Delay": 1.3, "Exciter": 0.3, "Blend": 0.5, "Throw": 0.0}


def fx_credit(r):
    """How much the lead's effect sends add to it, as a power factor (1.0 = nothing)."""
    extra = 0.0
    for s in r.get("sends") or []:
        fx = s.get("fx", "")
        w = next((v for k, v in FX_WEIGHT.items() if fx.startswith(k)), 0.0)
        lv = s.get("level_db")
        if w and lv is not None and lv > -60:
            extra += w * 10 ** (lv / 10)
    return 1.0 + extra


def mix_model(tracks, recs, automation=None):
    """Mix Prep's model of the mix: each kept part's third-octave power per frame with its fader, EQ, volume
    rides and pan applied. Returns (parts {index: (P [bands, frames], centre share)}, n frames, dt)."""
    n = min(t.band_db.shape[1] for t in tracks)
    dt = tracks[0].frame_dt
    lanes = (automation or {}).get("lanes") if isinstance(automation, dict) else None
    parts = {}
    for i, (t, r) in enumerate(zip(tracks, recs)):
        if r.get("skip"):
            continue
        g = 10 ** ((r["fader_db"] + _ride_offsets(lanes, t.name, n, dt)) / 10)
        from .balancecheck import _balance_gain
        g = g * _balance_gain(t, r.get("pan", 0))          # a stereo channel panned off-centre loses level
        if t.role == "lead_vocal":
            g = g * fx_credit(r)                           # its exciter, doubler, plate and delay are heard as vocal
        P = 10 ** (t.band_db[:, :n] / 10) * _eq_curve(r.get("_vs_eq") or r.get("eq_candidates") or [])[:, None] * g[None, :]
        parts[i] = (P, _centre_share(t, r.get("pan", 0)))
    return parts, n, dt


def check(tracks, recs, st, automation=None, model=None):
    lead = [i for i, t in enumerate(tracks) if t.role == "lead_vocal"]
    if not lead or len(tracks) < 2:
        return None
    parts_i, n, dt = model or mix_model(tracks, recs, automation)
    V = np.zeros((len(BAND_CENTERS), n))
    A = np.zeros_like(V)
    C = np.zeros_like(V)
    parts = {}
    for i, (P, c) in parts_i.items():
        if i in lead:
            V += P
        else:
            A += P
            C += P * c
            parts[tracks[i].name] = (P, c)
    if not V.any():
        return None
    active = np.zeros(n, bool)
    for i in lead:
        active |= tracks[i].frame_active[:n]
    m = _metrics(V, A, C, dt, active)
    if not m:
        return None
    return _judge(m, st, parts, active, recs, lead)


def _judge(m, st, parts=None, active=None, recs=None, lead=None):
    style = st.get("style", "Country")
    lo, hi = LAR_TARGET.get(style, (2.0, 6.0))
    lar_l = (st.get("custom") or {}).get("lar")
    if lar_l:                                  # a learned style: where its songs put the vocal, +/-1.5 dB
        lo, hi = lar_l["mean"] - 1.5, lar_l["mean"] + 1.5
        style = st.get("custom_name") or style
    sh = VOCAL_SHIFT.get(st.get("vocal"), 0.0)
    lo, hi = lo + sh, hi + sh
    rows = []

    def top(mask, centred=False, k=3):
        if not parts:
            return ""
        sc = {nm: float((P[mask][:, active[:P.shape[1]]] * (c if centred else 1)).mean()) for nm, (P, c) in parts.items()}
        best = sorted(sc, key=sc.get, reverse=True)[:k]
        return ", ".join(best)

    lar = m["lar"]
    if lar < lo - 2:
        rows.append(("check", "Vocal over the band", f"{lar:+.1f} dB (target {lo:g} to {hi:g} for {style})",
                     f"Buried: raise the lead vocal about {lo - lar:.0f} dB, or bring the band down"))
    elif lar < lo:
        rows.append(("note", "Vocal over the band", f"{lar:+.1f} dB (target {lo:g} to {hi:g} for {style})",
                     f"A touch low: up to {lo - lar:.1f} dB more on the lead vocal"))
    elif lar > hi + 2:
        rows.append(("check", "Vocal over the band", f"{lar:+.1f} dB (target {lo:g} to {hi:g} for {style})",
                     f"Sits on top of the band: about {lar - hi:.0f} dB less on the lead, or more band"))
    elif lar > hi:
        rows.append(("note", "Vocal over the band", f"{lar:+.1f} dB (target {lo:g} to {hi:g} for {style})",
                     "On the loud side for the style - fine if that's the intent"))
    else:
        rows.append(("ok", "Vocal over the band", f"{lar:+.1f} dB (target {lo:g} to {hi:g} for {style})", ""))

    # its own range runs a couple of dB above its overall lead (the band is thinner there); judged against the
    # style's target rather than a fixed number (Buergel et al. measured up to +2.5 dB on mixes with the vocal
    # level with the band overall)
    b = m["band"]
    wf, wv = m["band_worst"]
    blo, bhi = lo - 1.0, hi + 3.0
    val = f"{b:+.1f} dB over the band (weakest {_fmt_hz(wf)}: {wv:+.1f}; target {blo:g} to {bhi:g})"
    if b < blo - 2 or wv < -3:
        rows.append(("check", "Its own range (0.5-4 kHz)", val,
                     f"Masked where the words live: dip {_fmt_hz(wf)} on " + (top(BAND) or "the busiest parts")))
    elif wv < 0:
        rows.append(("note", "Its own range (0.5-4 kHz)", val,
                     f"Under the band at {_fmt_hz(wf)}: a small dip there on {top(BAND) or 'the busiest parts'}"))
    elif b < blo:
        rows.append(("note", "Its own range (0.5-4 kHz)", val,
                     f"Just under target here: a small dip around {_fmt_hz(wf)} on {top(BAND) or 'the busiest parts'}"))
    elif b > bhi:
        rows.append(("note", "Its own range (0.5-4 kHz)", val,
                     "Well clear of the band - the band may be thin in the mids, or the vocal bright or loud"))
    else:
        rows.append(("ok", "Its own range (0.5-4 kHz)", val, ""))

    g = m["glimpse"]
    if g < 25:
        rows.append(("check", "Glimpses", f"{g}% of 0.5-4 kHz moments with the voice 3 dB clear",
                     "Few clear moments: the band fills the vocal's gaps - see the range and centre lines"))
    elif g < 40:
        rows.append(("note", "Glimpses", f"{g}% of 0.5-4 kHz moments with the voice 3 dB clear",
                     "Fewer clear moments than a floating vocal usually has (provisional target 40%+)"))
    else:
        rows.append(("ok", "Glimpses", f"{g}% of 0.5-4 kHz moments with the voice 3 dB clear", ""))

    c = m["centre"]
    if c < 0:
        rows.append(("check", "Centre clearance (1-4 kHz)", f"{c:+.1f} dB over the centred band",
                     f"Fought from the middle: pan {top(CENTRE, True) or 'centred parts'} wider, or dip 2-3 kHz on them"))
    elif c < 3:
        rows.append(("note", "Centre clearance (1-4 kHz)", f"{c:+.1f} dB over the centred band",
                     f"Some centre competition from {top(CENTRE, True) or 'centred parts'}"))
    else:
        rows.append(("ok", "Centre clearance (1-4 kHz)", f"{c:+.1f} dB over the centred band", ""))

    s = m["spread"]
    if s > 3.0:
        rows.append(("check", "Steadiness", f"{s:.1f} dB spread phrase to phrase",
                     "The vocal comes and goes against the band - ride the quiet phrases up"))
    elif s > 2.0:
        rows.append(("note", "Steadiness", f"{s:.1f} dB spread phrase to phrase", "A little uneven - check the quiet phrases"))
    else:
        rows.append(("ok", "Steadiness", f"{s:.1f} dB spread phrase to phrase", ""))

    if recs is not None and lead:
        def rev(r):
            v = [s_["level_db"] for s_ in r.get("sends", []) if s_["fx"].startswith("Reverb")]
            return max(v) if v else None
        lv = [rev(recs[i]) for i in lead]
        lv = [x for x in lv if x is not None]
        band_rev = [rev(r) for k, r in enumerate(recs) if k not in lead and rev(r) is not None]
        if lv and band_rev:
            d = float(np.mean(band_rev) - max(lv))
            if d < -3:
                rows.append(("note", "Dryness", f"lead reverb send {-d:.0f} dB above the band's average",
                             "Wetter than the band - it may sit back rather than float in front"))
            else:
                rows.append(("ok", "Dryness", f"lead reverb send {abs(d):.0f} dB {'below' if d >= 0 else 'above'} the band's average", ""))

    worst = "check" if any(r[0] == "check" for r in rows) else "note" if any(r[0] == "note" for r in rows) else "ok"
    summary = {"ok": "The vocal floats: slightly above the band, clear in its range and steady",
               "note": "Close - a few things to look at",
               "check": "The vocal is fighting the band - see below"}[worst]
    return dict(summary=summary, status=worst, metrics=m, rows=rows, style=style, target=(lo, hi))


def measure_separated(vocal_path, rest_path, st=None):
    """Measure a reference: its vocal and its accompaniment as two files (e.g. from Studio Pro or Moises stem
    separation). Returns the same metrics, so targets can be calibrated from records you like."""
    from scipy import signal
    from .audio_io import load_audio
    xv, sr = load_audio(vocal_path)
    xa, sr2 = load_audio(rest_path)
    if sr2 != sr:
        raise ValueError("The two files must have the same sample rate")
    n = min(len(xv), len(xa))
    xv, xa = xv[:n], xa[:n]

    def spec(x):
        f, _, Z = signal.stft(x, sr, nperseg=FFT, noverlap=FFT // 2, boundary=None, padded=False)
        return f, Z
    f, Zv = spec(xv.mean(axis=1))
    W = _band_matrix(f)
    V = W @ (np.abs(Zv) ** 2)
    if xa.shape[1] >= 2:
        _, ZL = spec(xa[:, 0])
        _, ZR = spec(xa[:, 1])
        Am = (np.abs(ZL) ** 2 + np.abs(ZR) ** 2) / 2
        Cm = np.maximum(np.real(ZL * np.conj(ZR)), 0)
        A, C = W @ Am, W @ Cm
    else:
        _, Za = spec(xa.mean(axis=1))
        A = W @ (np.abs(Za) ** 2)
        C = A.copy()
    dt = (FFT // 2) / sr
    fp = _db(V.sum(axis=0))
    active = fp > fp.max() - 45
    m = _metrics(V, A, C, dt, active)
    if not m:
        raise ValueError("Not enough singing found in the vocal file")
    return _judge(m, st or {})


def text_lines(vs):
    if not vs or not vs.get("metrics"):
        return []
    L = ["", f"VOCAL SPACE: {vs['summary']}",
         f"  (where the lead sings: {vs['metrics']['seconds']} s, {vs['metrics']['phrases']} phrases; "
         f"style {vs['style']}, target {vs['target'][0]:g} to {vs['target'][1]:g} dB)"]
    for status, name, val, fix in vs["rows"]:
        L.append(f"  [{status}] {name}: {val}" + (f" - {fix}" if fix else ""))
    am = vs.get("aimed")
    if am and am.get("moved"):
        L.append(f"  Vocal setting aimed the lead: {am['moved']:+.1f} dB (it measured {am['before']:+.1f}, aimed at "
                 f"{am['aim']:.1f}; backing vocals followed halfway)")
    if vs.get("applied"):
        L.append("  Gentle fix applied: " + ", ".join(f"{k} {v:+.1f} dB" for k, v in vs["applied"].items()))
    return L


def html(vs, esc):
    if not vs or not vs.get("metrics"):
        return ""
    col = {"ok": "#2e7d32", "note": "#b26a00", "check": "#c62828"}
    rows = "".join(f"<tr><td style='color:{col[s]}'><b>{s}</b></td><td>{esc(n)}</td><td>{esc(v)}</td>"
                   f"<td>{esc(f)}</td></tr>" for s, n, v, f in vs["rows"])
    m = vs["metrics"]
    return (f"<h2>Vocal space</h2><p><b>{esc(vs['summary'])}</b></p>"
            f"<p class=meta>Does the lead vocal float - slightly above the band, clear where the words live, steady, "
            f"and not fought from the centre? Measured on Mix Prep's model of this mix (the lead's own exciter, doubler, "
            f"plate and delay counted as vocal), only where the lead sings "
            f"({m['seconds']} s, {m['phrases']} phrases). Style {esc(vs['style'])}: vocal {vs['target'][0]:g} to "
            f"{vs['target'][1]:g} dB over the band. The Vocal setting aims the lead into this range (the middle of it) "
            f"when it starts outside; the rest is measured and reported.</p>"
            + (f"<p><b>Vocal setting aimed the lead:</b> {vs['aimed']['moved']:+.1f} dB (it measured "
               f"{vs['aimed']['before']:+.1f}, aimed at {vs['aimed']['aim']:.1f}; backing vocals followed halfway)</p>"
               if (vs.get("aimed") or {}).get("moved") else "")
            + (f"<p><b>Gentle fix applied:</b> {esc(', '.join(f'{k} {v:+.1f} dB' for k, v in vs['applied'].items()))}</p>"
               if vs.get("applied") else "")
            + f"<table><tr><th></th><th>Measure</th><th>This mix</th><th>What to try</th></tr>{rows}</table>")


def log_reference(vocal_path, vs):
    """Keep every measured reference in one file next to the settings, to calibrate the targets from."""
    import json
    import os
    import time
    path = os.path.join(os.path.expanduser("~"), "MixPrep-vocal-references.json")
    try:
        data = json.load(open(path, encoding="utf-8"))
    except Exception:
        data = []
    data.append(dict(file=os.path.basename(vocal_path), style=vs.get("style"), when=time.strftime("%Y-%m-%d %H:%M"),
                     **{k: v for k, v in vs["metrics"].items() if k != "band_worst"}))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return path
