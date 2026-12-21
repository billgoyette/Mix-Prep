"""Fast first look at each file for the track list: stereo?, loudness, and a role guess from the sound
when the file name doesn't give one. Reads up to 60 s from the busiest part of the file."""
import numpy as np
from scipy import signal

from .audio_io import load_audio


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-20))


def quick_scan(path, max_seconds=60.0):
    x, sr = load_audio(path)
    stereo = False
    narrow = True
    if x.shape[1] >= 2:
        L, R = x[:, 0], x[:, 1]
        side = np.sum((L - R) ** 2) / (np.sum((L + R) ** 2) + 1e-20)
        stereo = side > 10 ** (-30 / 10)
        narrow = side < 10 ** (-12 / 10)     # two channels, but nearly mono: can be panned like a mono part
    mono = x.mean(axis=1).astype(np.float64)
    rms_db = float(_db(np.mean(mono ** 2)))
    if np.max(np.abs(mono)) < 1e-4:
        return dict(stereo=stereo, narrow=narrow, rms_db=rms_db, sound_role=None, sound_why="silent")
    # busiest window
    win = int(min(max_seconds, len(mono) / sr) * sr)
    if len(mono) > win:
        hop = sr
        c = np.concatenate([[0], np.cumsum(mono ** 2)])
        starts = np.arange(0, len(mono) - win, hop)
        st = starts[np.argmax(c[starts + win] - c[starts])]
        mono = mono[st:st + win]
    if sr > 24000:
        q = sr // 24000
        mono = signal.decimate(mono, q, ftype="fir", zero_phase=False) if q > 1 else mono
        sr = sr // q
    f, t, Z = signal.stft(mono, sr, nperseg=2048, noverlap=1024, boundary=None, padded=False)
    P = np.abs(Z) ** 2
    fp = P.sum(axis=0)
    act = _db(fp) > _db(fp.max()) - 35
    if act.sum() < 10:
        return dict(stereo=stereo, narrow=narrow, rms_db=rms_db, sound_role=None, sound_why="too little sound")
    Pa = P[:, act]
    spec = Pa.mean(axis=1)
    tot = spec.sum()
    low = spec[f < 150].sum() / tot
    lowmid = spec[(f >= 150) & (f < 600)].sum() / tot
    high = spec[f >= 5000].sum() / tot
    cent = float((f * spec).sum() / tot)
    flat = float(np.exp(np.mean(np.log(Pa + 1e-20), axis=0)).mean() / (Pa.mean(axis=0).mean() + 1e-20))
    activity = float(act.mean())
    # transients and hit rate
    env = np.abs(mono)
    fast = signal.lfilter([1 - np.exp(-1 / (0.003 * sr))], [1, -np.exp(-1 / (0.003 * sr))], env)
    slow = signal.lfilter([1 - np.exp(-1 / (0.08 * sr))], [1, -np.exp(-1 / (0.08 * sr))], env)
    loud = slow > np.percentile(slow, 60)
    trans = float(np.percentile(_db((fast[loud] + 1e-9) ** 2 / (slow[loud] + 1e-9) ** 2), 99)) if loud.any() else 0.0
    flux = np.maximum(np.diff(_db(P + 1e-20), axis=1), 0).sum(axis=0)
    thr = np.median(flux) + 3 * np.std(flux)
    hits = int(np.sum((flux[1:] > thr) & (flux[:-1] <= thr)))
    rate = hits / (len(mono) / sr)
    # voice-ish: energy 1-4 kHz relative to 100-1000 Hz, with gaps between phrases and some esses
    form = spec[(f >= 1000) & (f < 4000)].sum() / (spec[(f >= 100) & (f < 1000)].sum() + 1e-20)
    sib = P[(f >= 5000) & (f < 9000)].sum(axis=0) / (P[(f >= 300) & (f < 3000)].sum(axis=0) + 1e-20)
    sib_events = float(np.mean(sib[act] > np.median(sib[act]) * 8))
    fdb = _db(fp[act])
    dyn = float(np.percentile(fdb, 90) - np.percentile(fdb, 20))   # how punchy: hits vs gaps
    role, why = None, ""
    if low > 0.4 and dyn > 12 and rate > 0.5:
        role, why = "kick", "short low thumps"
    elif stereo and high > 0.15 and dyn > 6 and low < 0.4:
        role, why = "overheads", "cymbals and kit in stereo"
    elif low > 0.35 and dyn <= 12 and activity > 0.3:
        role, why = "bass", "steady low end"
    elif high > 0.35 and trans > 8:
        role, why = ("overheads", "bright cymbal wash (stereo)") if stereo else ("hats", "bright short hits")
    elif trans > 12 and flat > 0.15 and 800 < cent < 5000 and rate > 0.5:
        role, why = "snare", "noisy cracks on the beat"
    elif dyn > 15 and cent < 800 and low < 0.5 and rate < 3:
        role, why = "toms", "sparse low pitched hits"
    elif 0.15 < activity < 0.9 and 0.12 < form < 1.2 and sib_events > 0.01 and trans < 14 and 300 < cent < 3500:
        role, why = "lead_vocal", "voice-like with phrases and esses"
    elif trans < 7 and activity > 0.5 and cent < 2500:
        role, why = ("pad", "slow, sustained (stereo)") if stereo else ("organ", "slow, sustained")
    elif trans > 10 and cent > 1200:
        role, why = "acoustic", "bright plucked/strummed attacks"
    elif trans > 9 and lowmid > 0.35:
        role, why = "piano", "struck notes with body"
    elif cent > 600:
        role, why = "electric", "sustained midrange"
    return dict(stereo=stereo, narrow=narrow, rms_db=rms_db, sound_role=role, sound_why=why)
