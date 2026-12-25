"""Per-track and cross-track analysis for Mix Prep (NumPy/SciPy only)."""
import os
import re

import numpy as np
from scipy import signal

from .audio_io import load_audio
from .roles import MULTI_MIC_ROLES, ROLES, guess_role, pair_word, side_hint

FFT = 4096
# Third-octave band centres 25 Hz .. 16 kHz
BAND_CENTERS = np.array([25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800,
                         1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000],
                        dtype=float)
ZONES = {  # broad regions used in reports and tone checks
    "sub": (20, 60), "low": (60, 200), "lowmid": (200, 500), "mid": (500, 2000),
    "uppermid": (2000, 5000), "presence": (5000, 9000), "air": (9000, 18000),
}


def db(x, floor=1e-12):
    return 10.0 * np.log10(np.maximum(x, floor))


# ---------------------------------------------------------------- loudness
def _biquad(b, a):
    return np.array(b, float), np.array(a, float)


def k_weighting(sr):
    """ITU-R BS.1770 K-weighting coefficients at any sample rate."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * f0 / sr)
    Vh = 10 ** (G / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0 = 1.0 + K / Q + K * K
    b1 = ((Vh + Vb * K / Q + K * K) / a0, 2.0 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0)
    a1 = (1.0, 2.0 * (K * K - 1.0) / a0, (1.0 - K / Q + K * K) / a0)
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = np.tan(np.pi * f0 / sr)
    b2 = (1.0, -2.0, 1.0)
    a2 = (1.0, 2.0 * (K * K - 1.0) / (1.0 + K / Q + K * K), (1.0 - K / Q + K * K) / (1.0 + K / Q + K * K))
    return [_biquad(b1, a1), _biquad(b2, a2)]


def integrated_lufs(x, sr):
    y = x
    for b, a in k_weighting(sr):
        y = signal.lfilter(b, a, y, axis=0)
    block, hop = int(0.4 * sr), int(0.1 * sr)
    if len(y) < block:
        return -70.0, np.array([])
    ms = np.sum(y ** 2, axis=1)
    c = np.concatenate([[0.0], np.cumsum(ms)])
    starts = np.arange(0, len(y) - block + 1, hop)
    z = (c[starts + block] - c[starts]) / block
    lk = -0.691 + db(z)
    gated = z[lk > -70]
    if gated.size == 0:
        return -70.0, lk
    rel = -0.691 + db(np.mean(gated)) - 10
    gated = z[(lk > -70) & (lk > rel)]
    if gated.size == 0:
        return -70.0, lk
    return float(-0.691 + db(np.mean(gated))), lk


def hit_lufs(x, sr, pct=95.0):
    """How loud a part's hits sound: K-weighted 100 ms windows, the level exceeded 5% of the time while it plays
    (like ISO 532-1's N5 for sounds that come and go). One stray click doesn't move it, unlike the sample peak."""
    y = x
    for b, a in k_weighting(sr):
        y = signal.lfilter(b, a, y, axis=0)
    ms = np.sum(y.astype(np.float64) ** 2, axis=1) if y.ndim > 1 else y.astype(np.float64) ** 2
    blk, hop = int(0.1 * sr), int(0.025 * sr)
    if len(ms) < blk:
        return -70.0
    c = np.concatenate([[0.0], np.cumsum(ms)])
    st = np.arange(0, len(ms) - blk + 1, hop)
    lk = -0.691 + db((c[st + blk] - c[st]) / blk + 1e-20)
    act = lk > max(float(np.max(lk)) - 45, -70)
    return float(np.percentile(lk[act], pct)) if act.any() else -70.0


# ---------------------------------------------------------------- per track
class SilentTrack(Exception):
    pass


class Track:
    def __init__(self, path):
        self.path = path
        self.name = re.sub(r"\(\d+\)$", "", os.path.splitext(os.path.basename(path))[0]).strip()
        self.set_role(guess_role(self.name))
        self.side = side_hint(self.name)
        self.m = {}          # scalar measurements
        self.issues = []     # (kind, dict) found by analysis
        self.override = {}   # from the track list: role, pan, priority, skip

    def set_role(self, role):
        """A variant role (e.g. fingerpicked acoustic) follows its base role's rules with its own settings."""
        self.variant = role
        self.info = ROLES[role]
        self.role = ROLES[role].get("base", role)


def _band_matrix(freqs):
    """Weights mapping FFT bins to third-octave bands."""
    W = np.zeros((len(BAND_CENTERS), len(freqs)), np.float32)
    for i, fc in enumerate(BAND_CENTERS):
        lo, hi = fc / 2 ** (1 / 6), fc * 2 ** (1 / 6)
        W[i, (freqs >= lo) & (freqs < hi)] = 1.0
    return W


def analyse_track(path, role=None, timeline=None):
    t = Track(path)
    if role and role in ROLES:
        t.set_role(role)
    x, sr = load_audio(path)
    t.timeline = None
    if timeline:
        from .envelope import edited, render_timeline
        if edited(timeline, len(x) / sr):
            # analyze the part as it plays in the song: trims, cut-outs, moved clips and fades included
            x = render_timeline(x, sr, timeline["clips"])
            live = [c for c in timeline["clips"] if not c["muted"]]
            t.timeline = dict(clips=len(live), plays=round(sum(c["length"] for c in live), 1),
                              fades=any(c["fade_in"] > 0.01 or c["fade_out"] > 0.01 for c in live))
    t.sr = sr
    t.channels = x.shape[1]
    t.duration = len(x) / sr
    mono = x.mean(axis=1)

    # level basics
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if peak < 10 ** (-80 / 20) or len(x) < sr:
        raise SilentTrack(t.name)
    t.m["peak_db"] = float(20 * np.log10(max(peak, 1e-9)))
    t.m["lufs"], _ = integrated_lufs(x, sr)
    t.m["hit_lufs"] = hit_lufs(x, sr)
    t.m["mean_power_db"] = float(db(np.mean(mono.astype(np.float64) ** 2) + 1e-20))

    # short-term RMS (300 ms) and activity
    hop = int(sr * 0.1)
    win = int(sr * 0.3)
    sq = np.concatenate([[0.0], np.cumsum(mono.astype(np.float64) ** 2)])
    st_starts = np.arange(0, max(len(mono) - win, 1), hop)
    st = db((sq[np.minimum(st_starts + win, len(mono))] - sq[st_starts]) / win)
    t.short_term = st
    t.st_hop = hop / sr
    active = st > max(np.max(st) - 45, -60) if st.size else np.array([], bool)
    t.active_st = active
    t.m["active_pct"] = float(active.mean() * 100) if active.size else 0.0
    act_lv = st[active] if active.any() else st
    if act_lv.size:
        t.m["level_p10"] = float(np.percentile(act_lv, 10))
        t.m["level_p50"] = float(np.percentile(act_lv, 50))
        t.m["level_p90"] = float(np.percentile(act_lv, 90))
        t.m["level_p98"] = float(np.percentile(act_lv, 98))
        t.m["spread"] = t.m["level_p90"] - t.m["level_p10"]
        # how far the sample peaks and a 10 ms RMS sit over the 300 ms level in the loud moments - for plug-ins
        # whose compressors listen to peaks or a fast RMS (Vocal Strip), so their thresholds can match
        try:
            loud_i = np.where(active & (st >= t.m["level_p90"] - 0.01))[0]
            if loud_i.size:
                a_ = np.abs(mono)
                h10 = max(1, int(sr * 0.01))
                n10 = len(mono) // h10
                r10 = db((mono[:n10 * h10].astype(np.float64) ** 2).reshape(n10, h10).mean(axis=1) + 1e-20)
                cp, cr = [], []
                for i_ in loud_i:
                    s0, s1 = st_starts[i_], min(len(mono), st_starts[i_] + win)
                    cp.append(db(float(a_[s0:s1].max()) ** 2 + 1e-20) - st[i_])
                    r_ = r10[s0 // h10:max(s0 // h10 + 1, s1 // h10)]
                    cr.append(float(r_.max()) - st[i_])
                t.m["crest_peak"] = float(np.median(cp))
                t.m["crest_rms10"] = float(np.median(cr))
        except Exception:
            pass
    else:
        for k in ("level_p10", "level_p50", "level_p90", "level_p98", "spread"):
            t.m[k] = -90.0
    rms_active = t.m["level_p50"]
    t.m["crest_db"] = t.m["peak_db"] - rms_active

    # transient sharpness: fast (3 ms) vs slow (60 ms) envelope
    env = np.abs(mono)
    fast = signal.lfilter([1 - np.exp(-1 / (0.003 * sr))], [1, -np.exp(-1 / (0.003 * sr))], env)
    slow = signal.lfilter([1 - np.exp(-1 / (0.06 * sr))], [1, -np.exp(-1 / (0.06 * sr))], env)
    ratio = db((fast + 1e-9) ** 2 / (slow + 1e-9) ** 2)
    loud = slow > (10 ** ((t.m["level_p50"] - 20) / 20))
    t.m["transient_db"] = float(np.percentile(ratio[loud], 99.5)) if loud.any() else 0.0

    # spectrogram
    f, _, Z = signal.stft(mono, sr, nperseg=FFT, noverlap=FFT // 2, boundary=None, padded=False)
    P = (np.abs(Z) ** 2).astype(np.float32)
    t.freqs = f
    t.frame_dt = (FFT // 2) / sr
    W = _band_matrix(f)
    bands = W @ P                                   # [bands, frames]
    frame_pow = P.sum(axis=0)
    fdb = db(frame_pow)
    t.frame_active = fdb > (np.max(fdb) - 45 if fdb.size else 0)
    t.band_db = db(bands)                           # per frame per band
    act = t.frame_active if t.frame_active.any() else np.ones(P.shape[1], bool)
    ltas = P[:, act].mean(axis=1)                   # long-term average spectrum
    t.ltas_db = db(ltas)
    band_avg = bands[:, act].mean(axis=1)
    t.band_avg_db = db(band_avg) - db(band_avg.sum())   # relative band balance (dB re total)

    # zone balance
    tot = ltas.sum() + 1e-20
    t.zones = {}
    for z, (lo, hi) in ZONES.items():
        sel = (f >= lo) & (f < hi)
        t.zones[z] = float(db(ltas[sel].sum() / tot))
    cen = float((f * ltas).sum() / tot)
    t.m["centroid_hz"] = cen

    # lowest useful content -> HPF suggestion
    cum = np.cumsum(ltas) / tot
    cum[-1] = 1.0
    t.m["low_1pct_hz"] = float(f[np.searchsorted(cum, 0.01)])
    t.m["low_3pct_hz"] = float(f[np.searchsorted(cum, 0.03)])
    t.m["fundamental_hz"] = _lowest_strong_peak(f, t.ltas_db)

    # resonances: narrow peaks above a smoothed (1/3-oct) curve
    t.resonances = _find_resonances(f, P, act)

    # sibilance (only meaningful for vocals, measured for all)
    t.sibilance = _sibilance(f, P, act, t.frame_dt)

    # stereo
    if x.shape[1] >= 2:
        L, R = x[:, 0], x[:, 1]
        mid, side = (L + R) / 2, (L - R) / 2
        e_m, e_s = float(np.sum(mid ** 2)) + 1e-12, float(np.sum(side ** 2)) + 1e-12
        t.m["width_db"] = float(db(e_s / e_m))   # < -30 means basically mono
        denom = np.sqrt(np.sum(L ** 2) * np.sum(R ** 2)) + 1e-12
        t.m["correlation"] = float(np.sum(L * R) / denom)
        t.m["balance_db"] = float(db((np.sum(L ** 2) + 1e-12) / (np.sum(R ** 2) + 1e-12)))
        # level change when folded to mono: 0 dB identical channels, -3 dB unrelated, far lower if out of phase
        t.m["mono_loss_db"] = float(db(np.sum((L + R) ** 2) / (2 * np.sum(L ** 2 + R ** 2) + 1e-12)))
        bl, al = signal.butter(2, 250 / (sr / 2))
        lL, lR = signal.lfilter(bl, al, L), signal.lfilter(bl, al, R)
        t.m["mono_loss_low_db"] = float(db(np.sum((lL + lR) ** 2) / (2 * np.sum(lL ** 2 + lR ** 2) + 1e-12)))
    else:
        t.m["mono_loss_db"] = t.m["mono_loss_low_db"] = 0.0
        t.m["width_db"], t.m["correlation"], t.m["balance_db"] = -99.0, 1.0, 0.0
    t.is_stereo = t.m["width_db"] > -30

    # level of the 40-125 Hz band on the loudest moments (kick/bass matching)
    lb = (BAND_CENTERS >= 40) & (BAND_CENTERS <= 125)
    lowband = db(bands[lb].sum(axis=0) + 1e-20)
    t.m["low_hit_db"] = float(np.percentile(lowband[act], 98)) if act.any() else -120.0
    kb = (f >= 40) & (f <= 110)
    t.m["low_peak_hz"] = float(f[kb][np.argmax(t.ltas_db[kb])]) if kb.any() else 0.0

    # low-end hits at 1 ms resolution (kick-to-bass duck): the typical hit's peak through a 40-125 Hz
    # sidechain filter, and how long it takes to fall 10 dB
    t.m["low_hit_peak_db"], t.m["low_decay_ms"] = _low_hits(x, sr)

    # onset envelope (for tempo and kick/bass timing)
    flux = np.maximum(np.diff(db(bands + 1e-12), axis=1), 0).sum(axis=0)
    t.onset = np.concatenate([[0], flux]).astype(np.float32)
    low_sel = (BAND_CENTERS >= 40) & (BAND_CENTERS <= 125)
    t.low_onset = np.concatenate([[0], np.maximum(np.diff(t.band_db[low_sel], axis=1), 0).sum(axis=0)])
    return t


def _lowest_strong_peak(f, ldb):
    sel = (f > 30) & (f < 1000)
    if not sel.any():
        return 0.0
    ff, dd = f[sel], ldb[sel]
    top = dd.max()
    idx, _ = signal.find_peaks(dd, height=top - 12, prominence=3)
    return float(ff[idx[0]]) if len(idx) else float(ff[np.argmax(dd)])


def _smooth_octave(f, ldb, frac=3):
    out = np.empty_like(ldb)
    for i, fc in enumerate(f):
        if fc <= 0:
            out[i] = ldb[i]
            continue
        lo, hi = fc / 2 ** (1 / (2 * frac)), fc * 2 ** (1 / (2 * frac))
        a, b = np.searchsorted(f, lo), np.searchsorted(f, hi)
        out[i] = ldb[a:max(b, a + 1)].mean()
    return out


def _find_resonances(f, P, act):
    ldb = db(P[:, act].mean(axis=1))
    sm = _smooth_octave(f, ldb, frac=2)
    excess = ldb - sm
    sel = (f >= 120) & (f <= 12000)
    idx, props = signal.find_peaks(np.where(sel, excess, -99), height=4.5, distance=6)
    res = []
    for i in idx:
        fc = f[i]
        # how steady is the peak over time? (static cut vs dynamic band)
        band = (f >= fc / 2 ** (1 / 12)) & (f <= fc * 2 ** (1 / 12))
        ctx = (f >= fc / 2 ** 0.5) & (f <= fc * 2 ** 0.5) & ~band
        if not ctx.any():
            continue
        per = db(P[band][:, act].mean(axis=0)) - db(P[ctx][:, act].mean(axis=0))
        steady = float(np.mean(per > 3))
        res.append(dict(freq=float(fc), excess_db=float(excess[i]), steady=steady,
                        peak_excess_db=float(np.percentile(per, 95))))
    res.sort(key=lambda r: -r["excess_db"])
    return res[:4]


def _sibilance(f, P, act, dt):
    s = (f >= 4500) & (f <= 10000)
    b = (f >= 300) & (f <= 3000)
    if not s.any() or not act.any():
        return dict(events_per_min=0, freq=0.0, ratio_db=-99.0)
    sib = P[s][:, act].sum(axis=0)
    body = P[b][:, act].sum(axis=0)
    r = db(sib) - db(body)
    thresh = np.median(r) + 9
    hits = r > thresh
    # count separate events
    events = int(np.sum(np.diff(hits.astype(int)) == 1))
    minutes = max(act.sum() * dt / 60, 1e-3)
    if hits.any():
        spec = P[s][:, act][:, hits].mean(axis=1)
        freq = float(f[s][np.argmax(spec)])
    else:
        freq = float(f[s][np.argmax(P[s][:, act].mean(axis=1))])
    return dict(events_per_min=events / minutes, freq=freq, ratio_db=float(np.percentile(r, 95)))


# ---------------------------------------------------------------- whole song
def estimate_tempo(tracks):
    """Rough BPM from drum/percussion onsets (or everything if no drums)."""
    pool = [t for t in tracks if t.info["family"] == "drums"] or tracks
    n = min(len(t.onset) for t in pool)
    if n < 64:
        return None
    env = sum(t.onset[:n] / (np.std(t.onset[:n]) + 1e-9) for t in pool)
    env = env - signal.medfilt(env, 9)
    env = np.maximum(env, 0)
    dt = pool[0].frame_dt
    ac = np.correlate(env, env, mode="full")[n - 1:]
    lags = np.arange(len(ac)) * dt
    bpm_axis = np.zeros_like(lags)
    bpm_axis[1:] = 60.0 / lags[1:]
    sel = (bpm_axis >= 60) & (bpm_axis <= 180)
    if not sel.any():
        return None
    # weight toward ~100 BPM to avoid octave errors
    w = np.exp(-0.5 * (np.log2(bpm_axis[sel] / 100.0) / 0.9) ** 2)
    i = np.argmax(ac[sel] * w)
    bpm = float(bpm_axis[sel][i])
    return round(bpm, 1)


def find_sections(tracks, block_s=4.0):
    """Split the song where the set of playing tracks changes noticeably."""
    dur = max(t.duration for t in tracks)
    nblk = max(int(np.ceil(dur / block_s)), 1)
    A = np.zeros((len(tracks), nblk))
    for i, t in enumerate(tracks):
        per = max(int(round(block_s / t.st_hop)), 1)
        lv = t.short_term
        for b in range(nblk):
            seg = lv[b * per:(b + 1) * per]
            A[i, b] = 1.0 if seg.size and np.mean(seg > t.m["level_p10"] - 6) > 0.3 else 0.0
    # total loudness per block from short-term levels
    energy = np.zeros(nblk)
    for t in tracks:
        per = max(int(round(block_s / t.st_hop)), 1)
        for b in range(nblk):
            seg = t.short_term[b * per:(b + 1) * per]
            if seg.size:
                energy[b] += 10 ** (np.mean(seg) / 10)
    edb = db(energy)
    bounds = [0]
    for b in range(1, nblk):
        changed = np.sum(np.abs(A[:, b] - A[:, b - 1]))
        jump = abs(edb[b] - edb[b - 1])
        if (changed >= max(2, 0.2 * len(tracks)) or jump > 4.5) and b - bounds[-1] >= 2:
            bounds.append(b)
    bounds.append(nblk)
    sections = []
    sig_to_label = {}
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        playing = tuple(int(v) for v in (A[:, a:b].mean(axis=1) > 0.5))
        level = float(np.mean(edb[a:b]))
        key = playing
        if key not in sig_to_label:
            sig_to_label[key] = chr(ord("A") + len(sig_to_label) % 26)
        sections.append(dict(start=a * block_s, end=min(b * block_s, dur), label=sig_to_label[key],
                             playing=[tracks[i].name for i, p in enumerate(playing) if p], level_db=level))
    # mark the loudest section type as the likely chorus
    if sections:
        loud = max(sections, key=lambda s: s["level_db"])["label"]
        for s in sections:
            s["hint"] = "fullest" if s["label"] == loud else ""
    return sections, A, block_s


def arranger_to_sections(tracks, arranger, res=1.0):
    """Sections from the song's Arranger Track: its names and times, with the same fields find_sections gives."""
    dur = max(t.duration for t in tracks)
    n = max(int(np.ceil(dur / res)), 1)
    energy = np.zeros(n)
    act = np.zeros((len(tracks), n))
    for i, t in enumerate(tracks):
        per = max(int(round(res / t.st_hop)), 1)
        for b in range(n):
            seg = t.short_term[b * per:(b + 1) * per]
            if seg.size:
                energy[b] += 10 ** (np.mean(seg) / 10)
                act[i, b] = np.mean(seg > t.m["level_p10"] - 6)
    edb = db(energy)
    out = []
    for name, kind, a, b in arranger:
        a, b = max(a, 0.0), min(b, dur)
        ia, ib = int(a / res), max(int(np.ceil(b / res)), int(a / res) + 1)
        if b - a < 1.0 or ia >= n:
            continue
        playing = [tracks[i].name for i in range(len(tracks)) if act[i, ia:ib].mean() > 0.3]
        out.append(dict(start=round(a, 2), end=round(b, 2), label=name, kind=kind, playing=playing,
                        level_db=float(np.mean(edb[ia:ib])), arranger=True))
    if len(out) < 2:
        return []
    ch = [s for s in out if s["kind"] == "chorus"]
    loud = max(s["level_db"] for s in out)
    for s in out:
        s["hint"] = "fullest" if (s in ch if ch else s["level_db"] >= loud - 1.0) else ""
    return out


def fullest(sections):
    """Which sections are the big ones: the named choruses when the Arranger Track has them, else the loudest
    quarter. Returns a list of booleans."""
    if not sections:
        return []
    if any(s.get("arranger") for s in sections) and any(s.get("kind") == "chorus" for s in sections):
        return [s.get("kind") == "chorus" for s in sections]
    lv = np.array([s["level_db"] for s in sections])
    lo, hi = float(np.percentile(lv, 25)), float(np.percentile(lv, 75))
    return [hi - lo >= 3 and s["level_db"] >= hi for s in sections]


def sparse(sections):
    """The thin sections: named intros, outros, breaks and solos, else the quietest quarter."""
    if not sections:
        return []
    lv = np.array([s["level_db"] for s in sections])
    lo, hi = float(np.percentile(lv, 25)), float(np.percentile(lv, 75))
    named = any(s.get("arranger") for s in sections)
    return [(named and s.get("kind") in ("intro", "outro", "solo")) or (hi - lo >= 3 and s["level_db"] <= lo)
            for s in sections]


def find_conflicts(tracks, sections):
    """Pairwise masking: bands where both tracks are strong at the same time."""
    out = []
    n = len(tracks)
    lo_b = BAND_CENTERS >= 40
    for i in range(n):
        for j in range(i + 1, n):
            a, b = tracks[i], tracks[j]
            frames = min(a.band_db.shape[1], b.band_db.shape[1])
            if frames < 4:
                continue
            both = a.frame_active[:frames] & b.frame_active[:frames]
            if both.mean() < 0.05:
                continue
            Ad, Bd = a.band_db[:, :frames][:, both], b.band_db[:, :frames][:, both]
            # each track's band level relative to its own loudest band in that frame
            Ar, Br = Ad - Ad.max(axis=0), Bd - Bd.max(axis=0)
            strong = (Ar > -12) & (Br > -12) & (np.abs(Ad - Bd) < 8)
            score = strong.mean(axis=1)                       # fraction of shared time, per band
            score[~lo_b] = 0
            if score.max() < 0.25:
                continue
            # contiguous band run around the worst band
            k = int(np.argmax(score))
            lo = k
            while lo > 0 and score[lo - 1] > 0.6 * score[k]:
                lo -= 1
            hi = k
            while hi < len(score) - 1 and score[hi + 1] > 0.6 * score[k]:
                hi += 1
            # which sections contain the clash
            dt = a.frame_dt
            idx_both = np.where(both)[0]
            clash_frames = idx_both[strong[k]]
            secs = set()
            for s in sections:
                f0, f1 = int(s["start"] / dt), int(s["end"] / dt)
                if np.any((clash_frames >= f0) & (clash_frames < f1)):
                    secs.add(s["label"])
            # time-varying? (clash only some of the time)
            overlap_time = float(both.mean())
            out.append(dict(a=a.name, b=b.name, ai=i, bi=j, center=float(BAND_CENTERS[k]),
                            lo=float(BAND_CENTERS[lo] / 2 ** (1 / 6)), hi=float(BAND_CENTERS[hi] * 2 ** (1 / 6)),
                            score=float(score[k]), overlap=overlap_time, sections=sorted(secs)))
    # kick/bass timing check
    for i, a in enumerate(tracks):
        if a.role not in ("kick", "drums"):
            continue
        for j, b in enumerate(tracks):
            if b.role != "bass":
                continue
            n_ = min(len(a.low_onset), len(b.band_db[0]))
            k_on = a.low_onset[:n_]
            hits = k_on > np.percentile(k_on, 90)
            low_sel = (BAND_CENTERS >= 40) & (BAND_CENTERS <= 125)
            bass_low = b.band_db[low_sel][:, :n_].max(axis=0)
            on_hits = bass_low[hits]
            busy = float(np.mean(on_hits > np.percentile(bass_low, 50))) if on_hits.size else 0.0
            out.append(dict(a=a.name, b=b.name, ai=i, bi=j, center=63.0, lo=40.0, hi=125.0,
                            score=busy, overlap=busy, sections=[], kind="kick_bass"))
    out.sort(key=lambda c: -c["score"])
    return out


def find_pairs(tracks):
    """Multi-mic pairs: two kick or two snare tracks, or same-role tracks named in/out, top/bottom, DI/amp."""
    pairs, used = [], set()
    for role in ("kick", "snare"):
        group = [t for t in tracks if t.role == role]
        if len(group) == 2:
            a, b = group
            wa, wb = pair_word(a.name)[0], pair_word(b.name)[0]
            if wa == "secondary" or wb == "primary":
                a, b = b, a
            pairs.append((a, b))
            used.update({a.name, b.name})
    for i, a in enumerate(tracks):
        for b in tracks[i + 1:]:
            if a.name in used or b.name in used or a.role != b.role or a.role not in MULTI_MIC_ROLES:
                continue
            (wa, base_a), (wb, base_b) = pair_word(a.name), pair_word(b.name)
            if wa and wb and wa != wb and base_a == base_b:
                pairs.append((a, b) if wa == "primary" else (b, a))
                used.update({a.name, b.name})
    return pairs


def phase_check(a, b, max_ms=10.0, seconds=30.0):
    """Polarity and time offset between two mics of one source.

    Returns lag in samples (positive: b arrives later than a), polarity (+1/-1),
    correlation at zero lag and at the best lag, and how much the pair's low end
    (40-250 Hz) gains when the fix is applied.
    """
    xa, sra = load_audio(a.path)
    xb, srb = load_audio(b.path)
    if sra != srb:
        return None
    sr = sra
    ma, mb = xa.mean(axis=1), xb.mean(axis=1)
    n = min(len(ma), len(mb))
    ma, mb = ma[:n], mb[:n]
    # loudest window of the primary
    win = int(min(seconds, n / sr) * sr)
    hop = max(sr // 2, 1)
    e = np.array([np.sum(ma[i:i + win] ** 2) for i in range(0, max(n - win, 1), hop)])
    st = int(np.argmax(e)) * hop
    sa, sb = ma[st:st + win], mb[st:st + win]
    bb, aa = signal.butter(2, [40 / (sr / 2), 4000 / (sr / 2)], "band")
    fa, fb = signal.filtfilt(bb, aa, sa), signal.filtfilt(bb, aa, sb)
    L = int(max_ms / 1000 * sr)
    nfft = 1 << int(np.ceil(np.log2(len(fa) * 2)))
    xc = np.fft.irfft(np.conj(np.fft.rfft(fa, nfft)) * np.fft.rfft(fb, nfft), nfft)
    xc = np.concatenate([xc[-L:], xc[:L + 1]])            # lags -L..L
    norm = np.sqrt(np.sum(fa ** 2) * np.sum(fb ** 2)) + 1e-12
    xc = xc / norm
    lags = np.arange(-L, L + 1)
    k = int(np.argmax(np.abs(xc)))
    lag, best = int(lags[k]), float(xc[k])
    r0 = float(xc[L])
    pol = -1 if best < 0 else 1
    # low-end gain of the sum after the fix
    bl, al = signal.butter(2, [40 / (sr / 2), 250 / (sr / 2)], "band")
    la, lb_ = signal.filtfilt(bl, al, sa), signal.filtfilt(bl, al, sb)
    before = np.sum((la + lb_) ** 2)
    lb_fix = np.roll(lb_, -lag) * pol
    after = np.sum((la + lb_fix) ** 2)
    return dict(primary=a.name, secondary=b.name, role=a.role, lag_samples=lag, lag_ms=round(lag / sr * 1000, 3),
                polarity=pol, corr_zero=round(r0, 2), corr_best=round(best, 2),
                low_gain_db=round(float(10 * np.log10((after + 1e-20) / (before + 1e-20))), 1), sr=sr)


def _nm(n):
    return re.sub(r"[\s_]+", " ", re.sub(r"\(\d+\)$", "", str(n).strip())).strip().lower()


def analyse_folder(folder, files, progress=None, overrides=None, arranger=None, timeline=None):
    overrides = overrides or {}
    tracks, skipped = [], []
    if timeline and not any(os.path.basename(p).lower() in timeline
                            or os.path.basename(p).lower().replace("_", " ") in timeline for p in files):
        timeline = None          # these files aren't the song's media (a separate stem export): use them as they are
    for k, p in enumerate(files):
        if progress:
            progress(f"Analyzing {os.path.basename(p)} ({k + 1}/{len(files)})", (k + 0.5) / (len(files) + 2))
        try:
            ov = overrides.get(os.path.basename(p), {})
            if ov.get("skip"):
                skipped.append(dict(file=os.path.basename(p), reason="unticked in the track list"))
                continue
            bn = os.path.basename(p).lower()
            tl = (timeline or {}).get(bn) or (timeline or {}).get(bn.replace("_", " "))
            if timeline and not tl:
                # with a song: a file no clip uses (an old take, a stem split's leftovers) isn't part of the mix
                skipped.append(dict(file=os.path.basename(p), reason="not on the song's timeline (no clip uses it)"))
                continue
            if tl and (tl["muted"] or not any(not c["muted"] for c in tl["clips"])):
                skipped.append(dict(file=os.path.basename(p), reason="muted in the song"))
                continue
            t = analyse_track(p, ov.get("role"), tl)
            t.override = ov
            if tl and tl.get("track") and _nm(tl["track"]) != _nm(t.name) \
                    and sum(1 for e in timeline.values() if e.get("track") == tl["track"]) == 1:
                # the file plays on a track with another name (Bass1.wav on the Bass2 track): the settings belong
                # to that track's channel
                t.file_name = t.name
                t.name = tl["track"]
                if not ov.get("role"):
                    t.set_role(guess_role(t.name) if guess_role(t.name) != "other" else t.role)
            tracks.append(t)
        except SilentTrack:
            skipped.append(dict(file=os.path.basename(p), reason="silent or under 1 second"))
        except Exception as e:  # unreadable file: report it, keep going
            skipped.append(dict(file=os.path.basename(p), reason=str(e)))
    from .roles import resolve_leads
    fixed = resolve_leads([t.name for t in tracks], [t.role for t in tracks])
    for t, r in zip(tracks, fixed):
        if r != t.role and not (getattr(t, "override", {}) or {}).get("role"):
            t.set_role(r)
    if not tracks:
        raise RuntimeError("None of the files could be analyzed: " + "; ".join(f"{x['file']} ({x['reason']})" for x in skipped))
    if progress:
        progress("Comparing tracks against each other", len(files) / (len(files) + 2))
    pairs = []
    for a, b in find_pairs(tracks):
        if progress:
            progress(f"Checking phase: {a.name} + {b.name}", len(files) / (len(files) + 2))
        try:
            r = phase_check(a, b)
        except Exception:
            r = None
        if r:
            pairs.append(r)
    sections, act_map, block_s = find_sections(tracks)
    if arranger:
        sections = arranger_to_sections(tracks, arranger) or sections
    conflicts = find_conflicts(tracks, sections)
    bpm = estimate_tempo(tracks)
    return dict(tracks=tracks, sections=sections, activity=act_map, block_s=block_s,
                conflicts=conflicts, bpm_estimate=bpm, skipped=skipped, pairs=pairs)


def _low_hits(x, sr):
    mono = x.mean(axis=1) if x.ndim > 1 else x
    sos = signal.butter(2, [40 / (sr / 2), 125 / (sr / 2)], btype="band", output="sos")
    y = np.abs(signal.sosfilt(sos, mono))
    step = max(1, int(sr / 1000))
    n = len(y) // step
    if n < 50:
        return -120.0, 0.0
    env = y[:n * step].reshape(n, step).max(axis=1)              # 1 ms peak envelope
    from scipy.ndimage import maximum_filter1d
    env = maximum_filter1d(env, 13)                               # peak hold over one 40 Hz cycle
    e = 20 * np.log10(env + 1e-9)
    top = np.percentile(e, 99.5)
    pk, _ = signal.find_peaks(e, height=top - 12, distance=80)     # hits at least 80 ms apart
    if len(pk) < 4:
        return -120.0, 0.0
    peaks = e[pk]
    decays = []
    for i in pk:
        j = i + 1
        lim = min(len(e), i + 400)
        while j < lim and e[j] > e[i] - 10:
            j += 1
        if j < lim:
            decays.append(j - i)
    return float(np.median(peaks)), float(np.median(decays)) if decays else 0.0

