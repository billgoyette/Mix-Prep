"""Stereo image: measure how wide a mix is, compare it with the genre's (or a reference's) width, and work out
the Binaural Pan width on the Main bus that brings it there - gently, and never at the cost of mono safety.

Width is the side level against the mid level (S/M, dB) over the loud body of the song: about -20 dB and below is
near-mono, -12 to -8 dB is a typical modern stereo mix, -6 dB and above is very wide (LCR records).
Correlation: +1 mono, 0 unrelated sides, below 0 phase trouble that disappears in mono.
"""
import numpy as np
from scipy.signal import butter, sosfilt

# typical S/M width for each tonal target (vibes and mix styles); Auto follows the style's mix style
WIDTH_TARGETS = {
    "Modern Nashville": -7.5, "Modern Pop": -6.5, "Natural / Americana": -8.5, "Classic (70s/80s)": -8.0,
    "Worship": -7.0, "Indie Pop": -7.5, "Folk": -9.5, "Modern Alt Folk": -8.5,
    "50s (mono, tape, echo chamber)": -22.0, "60s (Motown / Beatles, plate and chamber)": -5.5,
    "70s (Eagles / Jackson Browne, warm and smooth)": -8.0, "80s (big, bright, gated)": -6.5,
    "90s Grunge (Nirvana / Pearl Jam, raw rooms)": -7.0, "90s Alt Rock (Counting Crows, organic)": -8.0,
}
MAX_CHANGE = 25          # % either way from 100
DEADBAND = 2.0           # dB: closer than this to the target = leave it
SHARE = 0.5              # close half the gap: a nudge toward the target, not a remake


def _body(x, sr):
    """The loud body of the song (3 s blocks within 12 dB of the loudest) - intros and tails left out."""
    m = x.mean(axis=1)
    hop = sr * 3
    n = len(m) // hop
    if n < 2:
        return x
    lv = np.array([10 * np.log10((m[k * hop:(k + 1) * hop] ** 2).mean() + 1e-20) for k in range(n)])
    keep = [k for k in range(n) if lv[k] > lv.max() - 12]
    return np.concatenate([x[k * hop:(k + 1) * hop] for k in keep])


def measure_image(x, sr):
    """dict(width_db=S/M, corr, low_width_db=S/M below 120 Hz) of a stereo mix."""
    if x.ndim == 1 or x.shape[1] < 2:
        return dict(width_db=-60.0, corr=1.0, low_width_db=-60.0, mono=True)
    b = _body(x[:, :2].astype(np.float64), sr)
    L, R = b[:, 0], b[:, 1]
    M, S = (L + R) / 2, (L - R) / 2
    w = 10 * np.log10((S ** 2).sum() / max((M ** 2).sum(), 1e-20) + 1e-12)
    corr = float((L * R).sum() / max(np.sqrt((L ** 2).sum() * (R ** 2).sum()), 1e-20))
    sos = butter(4, 120, "lowpass", fs=sr, output="sos")
    Ml, Sl = sosfilt(sos, M), sosfilt(sos, S)
    wl = 10 * np.log10((Sl ** 2).sum() / max((Ml ** 2).sum(), 1e-20) + 1e-12)
    return dict(width_db=round(float(w), 1), corr=round(corr, 2), low_width_db=round(float(wl), 1), mono=False)


def width_target(mix_style, style_auto, ref=None):
    """S/M target in dB: the reference's own width if there is one, else the tonal target's typical width."""
    if ref and ref.get("width_db") is not None:
        return ref["width_db"], "the reference track"
    name = mix_style if mix_style in WIDTH_TARGETS else style_auto
    return WIDTH_TARGETS.get(name, -9.5), name


def plan_width(img, target):
    """(Binaural Pan width %, notes). Side gain = width/100, so S/M moves by 20*log10(width/100)."""
    notes = []
    need = target - img["width_db"]
    w = 100.0
    if img.get("mono"):
        return 100, ["The export is mono - nothing to widen."]
    if abs(need) > DEADBAND:
        w = 100.0 * 10 ** (need * SHARE / 20)
    if w > 100 and img["corr"] < 0.3:
        w = 100.0
        notes.append(f"Wider would suit the target, but the sides are already weakly related (correlation "
                     f"{img['corr']:+.2f}) - widening would hurt mono playback. Left at 100%.")
    if img["corr"] < 0:
        w = min(w, 85.0)
        notes.append(f"Correlation {img['corr']:+.2f}: parts of the mix cancel in mono - narrowed, and check for a "
                     f"track with flipped polarity or a very wide stereo effect.")
    floor = 50 if target <= -15 else 100 - MAX_CHANGE      # near-mono eras may narrow further
    w = int(round(max(floor, min(100 + MAX_CHANGE, w)) / 5) * 5)
    if img["low_width_db"] > -15:
        notes.append(f"The low end (below 120 Hz) is fairly wide ({img['low_width_db']:.0f} dB side): keep bass, "
                     f"kick and the lows of pads and keys centered - Binaural Pan can't narrow just the lows.")
    return w, notes
