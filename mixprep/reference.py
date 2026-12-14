"""Reference track: measure a finished song and use its tone (and, if asked, its loudness) as the target."""
import os

import numpy as np
from scipy.signal import welch

from .audio_io import load_audio
from .mixbalance import OCT


def measure_reference(path):
    """Octave balance relative to 1 kHz (same measure the mix styles are written in), loudness and peak."""
    from .analysis import integrated_lufs
    x, sr = load_audio(path)
    if len(x) < sr * 10:
        raise RuntimeError("The reference track is shorter than 10 seconds.")
    m = x.mean(axis=1)
    # leave out quiet intros/outros and breaks: keep the 3 s blocks within 12 dB of the loudest
    hop = sr * 3
    n = len(m) // hop
    lv = np.array([10 * np.log10((m[k * hop:(k + 1) * hop] ** 2).mean() + 1e-20) for k in range(n)])
    keep = [k for k in range(n) if lv[k] > lv.max() - 12]
    body = np.concatenate([m[k * hop:(k + 1) * hop] for k in keep]) if keep else m
    f, p = welch(body, sr, nperseg=16384)
    oct_db = []
    for c in OCT:
        s = (f >= c / np.sqrt(2)) & (f < c * np.sqrt(2))
        oct_db.append(10 * np.log10(p[s].sum() + 1e-20))
    oct_db = np.array(oct_db) - oct_db[OCT.index(1000)]
    # nothing above Nyquist, or an MP3/AAC low-pass at 16 kHz, under-reads the top octave: don't copy that
    lossy = os.path.splitext(path)[1].lower() in (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma")
    if sr < 32000 or lossy:
        oct_db[-1] = max(oct_db[-1], oct_db[-2] - 4.5) if sr >= 32000 else oct_db[-2] - 4.5
    lufs, _ = integrated_lufs(x, sr)
    peak = float(20 * np.log10(max(np.abs(x).max(), 1e-9)))
    from .stereo import measure_image
    img = measure_image(x, sr)
    return dict(name=os.path.basename(path), path=path, octaves=[round(float(v), 1) for v in oct_db],
                lufs=round(float(lufs), 1), peak=round(peak, 1),
                width_db=None if img.get("mono") else img["width_db"])
