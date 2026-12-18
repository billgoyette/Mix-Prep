"""Export check: listen to the exported mix the way a reviewer would, and report - nothing is changed.

  Loudness and true peak      against the target you chose
  Loudness range (LRA)        how much the song breathes, against what suits the Dynamics setting
  Tone, octave by octave      against the mix style target, or your reference track at matched loudness
  Harshness and fatigue       2-5 kHz and the top octaves, the usual sources of listening fatigue
  Stereo and mono             width, correlation, and how much is lost when folded to mono
With a reference track, the same measures are shown side by side (loudness-matched), so the comparison isn't
fooled by one being louder - the ear's own adaptation is what A/B referencing is for.
"""
import html
import os

import numpy as np

from .audio_io import load_audio
from .mixbalance import OCT, MIX_STYLES, AUTO

# loudness range (EBU R128 LRA, dB) that suits each Dynamics setting
LRA_RANGE = {"Light": (7, 14), "Natural": (6, 12), "Balanced": (5, 9), "Controlled": (4, 7), "Punchy": (4, 8)}


def _k_power(x, sr):
    """K-weighted mono power (BS.1770 pre-filter + RLB high-pass, summed over channels)."""
    from scipy.signal import lfilter
    from .analysis import k_weighting
    y = x
    for b, a in k_weighting(sr):
        y = lfilter(b, a, y, axis=0)
    return (y ** 2).sum(axis=1)


def loudness_range(x, sr):
    """EBU R128 loudness range: spread (10th-95th percentile) of 3 s short-term loudness, gated."""
    p = _k_power(x, sr)
    win, hop = int(3 * sr), int(sr)
    if len(p) < win:
        return 0.0
    c = np.concatenate([[0.0], np.cumsum(p)])
    st = np.array([(c[k + win] - c[k]) / win for k in range(0, len(p) - win + 1, hop)])
    l_ = -0.691 + 10 * np.log10(st + 1e-20)
    l_ = l_[l_ > -70]
    if not l_.size:
        return 0.0
    rel = -0.691 + 10 * np.log10(np.mean(10 ** ((l_ + 0.691) / 10))) - 20
    l_ = l_[l_ > rel]
    return float(np.percentile(l_, 95) - np.percentile(l_, 10)) if l_.size > 2 else 0.0


def _octaves(x, sr):
    from scipy.signal import welch
    m = x.mean(axis=1)
    hop = sr * 3
    n = len(m) // hop
    if n >= 2:
        lv = np.array([10 * np.log10((m[k * hop:(k + 1) * hop] ** 2).mean() + 1e-20) for k in range(n)])
        keep = [k for k in range(n) if lv[k] > lv.max() - 12]
        m = np.concatenate([m[k * hop:(k + 1) * hop] for k in keep])
    f, p = welch(m, sr, nperseg=16384)
    o = []
    for c in OCT:
        s = (f >= c / np.sqrt(2)) & (f < c * np.sqrt(2))
        o.append(10 * np.log10(p[s].sum() + 1e-20))
    o = np.array(o)
    return o - o[OCT.index(1000)]


def measure_mix(path):
    from .analysis import integrated_lufs
    from .master import true_peak_db
    from .stereo import measure_image
    x, sr = load_audio(path)
    if x.ndim == 1:
        x = x[:, None]
    lufs, _ = integrated_lufs(x, sr)
    mono = x.mean(axis=1, keepdims=True).repeat(x.shape[1], axis=1)
    lufs_mono, _ = integrated_lufs(mono, sr)
    img = measure_image(x, sr)
    return dict(name=os.path.basename(path), lufs=round(float(lufs), 1), tp=round(float(true_peak_db(x)), 1),
                lra=round(loudness_range(x, sr), 1), octaves=[round(float(v), 1) for v in _octaves(x, sr)],
                width_db=img["width_db"], corr=img["corr"], low_width_db=img["low_width_db"],
                mono_loss=round(float(lufs - lufs_mono), 1))


def check(export, st, target_lufs=None, ref_path=None):
    """Findings for one export: list of dict(area, status ok|note|check, text), plus the measurements."""
    mx = measure_mix(export)
    ref = measure_mix(ref_path) if ref_path else None
    out = []

    def add(area, status, text):
        out.append(dict(area=area, status=status, text=text))

    # loudness and peak
    if target_lufs is not None:
        d = mx["lufs"] - target_lufs
        add("Loudness", "ok" if abs(d) <= 1.0 else "check",
            f"{mx['lufs']:.1f} LUFS against a {target_lufs:.0f} LUFS target ({d:+.1f} dB)."
            + ("" if abs(d) <= 1.0 else " 'Fine-tune master from an export' sets it exactly."))
    else:
        add("Loudness", "ok", f"{mx['lufs']:.1f} LUFS (no streaming target set).")
    add("True peak", "ok" if mx["tp"] <= -1.0 else "check",
        f"{mx['tp']:.1f} dBTP." + ("" if mx["tp"] <= -1.0 else " Above -1 dBTP: lossy encoding may clip - keep the "
                                                                "Limiter on with its ceiling at -1 dB."))
    # loudness range
    dyn = st.get("dynamics", "Natural")
    lo, hi = LRA_RANGE.get(dyn, (5, 10))
    lra = mx["lra"]
    if lra < lo:
        add("Loudness range", "note", f"{lra:.1f} LU - tighter than usual for {dyn} ({lo}-{hi} LU): the song may "
            "feel flat; lower Compression amount, or let the verses sit lower than the choruses.")
    elif lra > hi:
        add("Loudness range", "note", f"{lra:.1f} LU - wider than usual for {dyn} ({lo}-{hi} LU): quiet parts may get "
            "lost on phones and in the car; try volume automation or a step up in Dynamics.")
    else:
        add("Loudness range", "ok", f"{lra:.1f} LU - in the usual range for {dyn} ({lo}-{hi} LU).")
    # tone against the target (or the reference)
    if ref:
        tgt, what = np.array(ref["octaves"]), f"the reference ({ref['name']})"
    elif (st.get("custom") or {}).get("tone") and st.get("mix_style") not in MIX_STYLES:
        tgt, what = np.array(st["custom"]["tone"]), f"the learned {st.get('custom_name')} style"
    else:
        name = st.get("mix_style")
        if name not in MIX_STYLES:
            name = AUTO.get(st.get("style"), "Natural / Americana")
        tgt, what = np.array(MIX_STYLES[name]), f"the {name} target"
    diff = np.array(mx["octaves"]) - tgt
    lossy = any(os.path.splitext(p)[1].lower() in (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma")
                for p in [export] + ([ref_path] if ref_path else []))
    if lossy:
        diff[OCT.index(16000)] = 0.0       # MP3/AAC cut the top octave: not a fair comparison there
    big = [(OCT[k], float(diff[k])) for k in range(len(OCT)) if OCT[k] >= 63 and abs(diff[k]) >= 3.0]
    if big:
        add("Tone", "note", "Against " + what + ": " + ", ".join(
            f"{'more' if d > 0 else 'less'} {(str(f) + ' Hz') if f < 1000 else (str(f // 1000) + ' kHz')} "
            f"({d:+.1f} dB)" for f, d in big) + ". Small differences are taste; 3 dB and more is worth a listen.")
    else:
        add("Tone", "ok", f"Within 3 dB of {what} in every octave from 63 Hz up.")
    # harshness / fatigue: 2-5 kHz and the sustained top, against the target's shape
    k2, k4, k16 = OCT.index(2000), OCT.index(4000), OCT.index(16000)
    harsh = float(max(diff[k2], diff[k4]))
    if harsh >= 2.5:
        add("Harshness", "check", f"2-4 kHz sits {harsh:.1f} dB above {what} - the range that tires the ear at "
            "volume. Look at the lead vocal and guitars there; a dynamic band that dips only on loud notes keeps "
            "the brightness.")
    if diff[k16 - 1] >= 3.0 or diff[k16] >= 3.0:
        add("Top end", "note", "The top octaves (8-16 kHz) are well above " + what + " - fizz and cymbal wash tire "
            "the ear; air is best taken from the hits (snare, hats) rather than held parts.")
    # stereo and mono
    add("Mono", "ok" if mx["mono_loss"] <= 2.0 and mx["corr"] >= 0.2 else "check",
        f"Loses {mx['mono_loss']:.1f} dB folded to mono (correlation {mx['corr']:+.2f})."
        + ("" if mx["mono_loss"] <= 2.0 and mx["corr"] >= 0.2 else
           " Something wide or out of phase disappears on phones and single speakers - check the hard-panned and "
           "stereo-widened parts."))
    if mx["low_width_db"] > -15:
        add("Low end", "check", "The lows below 120 Hz are fairly wide - keep kick, bass and the lows of pads centered.")
    if lossy:
        add("File type", "note", "MP3/AAC files lose the top octave, so 16 kHz isn't compared - export WAV for "
            "the fullest check.")
    if ref and ref["width_db"] > -60 and mx["width_db"] > -60:
        add("Width", "note" if abs(mx["width_db"] - ref["width_db"]) >= 2 else "ok",
            f"{mx['width_db']:.1f} dB side/mid against the reference's {ref['width_db']:.1f} dB.")
        add("Reference loudness", "ok", f"Reference {ref['lufs']:.1f} LUFS, LRA {ref['lra']:.1f} LU - compared "
            f"loudness-matched, so tone isn't judged by which is louder.")
    return dict(mix=mx, ref=ref, findings=out, target=what)


def write_html(path, res, export):
    mx, ref = res["mix"], res["ref"]
    color = {"ok": "#3a7d44", "note": "#b07a00", "check": "#b03a2e"}
    rows = "".join(f"<tr><td><b>{html.escape(f['area'])}</b></td><td style='color:{color[f['status']]}'>"
                   f"{f['status']}</td><td>{html.escape(f['text'])}</td></tr>" for f in res["findings"])

    def lab(f):
        return f"{f} Hz" if f < 1000 else f"{f // 1000} kHz"
    tone = "<tr><th>Octave</th>" + "".join(f"<th class=n>{lab(f)}</th>" for f in OCT) + "</tr>"
    tone += "<tr><td>Your mix</td>" + "".join(f"<td class=n>{v:+.1f}</td>" for v in mx["octaves"]) + "</tr>"
    if ref:
        tone += "<tr><td>Reference</td>" + "".join(f"<td class=n>{v:+.1f}</td>" for v in ref["octaves"]) + "</tr>"
    meas = (f"<tr><td>Your mix</td><td class=n>{mx['lufs']}</td><td class=n>{mx['tp']}</td><td class=n>{mx['lra']}</td>"
            f"<td class=n>{mx['width_db']}</td><td class=n>{mx['corr']:+.2f}</td><td class=n>{mx['mono_loss']}</td></tr>")
    if ref:
        meas += (f"<tr><td>Reference</td><td class=n>{ref['lufs']}</td><td class=n>{ref['tp']}</td>"
                 f"<td class=n>{ref['lra']}</td><td class=n>{ref['width_db']}</td><td class=n>{ref['corr']:+.2f}</td>"
                 f"<td class=n>{ref['mono_loss']}</td></tr>")
    doc = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Export Check</title>
<style>body{{font:15px/1.5 system-ui,Segoe UI,sans-serif;max-width:1000px;margin:auto;padding:32px}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0 20px}}td,th{{text-align:left;padding:6px 8px;
border-bottom:1px solid #ddd;vertical-align:top}}.n{{text-align:right;font-variant-numeric:tabular-nums}}
.meta{{color:#666;font-size:13px}}</style></head><body>
<h1>Export Check</h1><p class=meta>{html.escape(os.path.basename(export))} - measured, nothing changed. Compared with
{html.escape(res['target'])}.</p>
<table><tr><th>Area</th><th>Status</th><th>Finding</th></tr>{rows}</table>
<h2>Measurements</h2><table><tr><th></th><th class=n>LUFS</th><th class=n>True peak</th><th class=n>LRA (LU)</th>
<th class=n>Width S/M (dB)</th><th class=n>Correlation</th><th class=n>Mono loss (dB)</th></tr>{meas}</table>
<h2>Tone by octave</h2><p class=meta>dB relative to 1 kHz, loud sections only.</p><table>{tone}</table>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path
