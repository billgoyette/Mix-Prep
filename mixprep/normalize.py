"""Normalize stems in place: bring every WAV to a nominal level, once, before the mix is planned.

Only the sample data inside the file's 'data' chunk is rewritten. The header, bit depth,
sample rate, channel count and every other chunk (Studio Pro / BWF metadata) stay exactly
as they were. The first time a file is changed, the untouched original is copied to
<stems folder>/Mix Prep/Originals so it can be put back with restore_originals().

Modes
    "-24 dBFS RMS"  : the level while the part is playing (silence ignored) goes to -24 dBFS RMS
    "-6 dBFS peak"  : the highest sample goes to -6 dBFS
Either way no file is raised so far that its peak passes -1 dBFS (CEILING).
Files already within 0.5 dB of the target are left alone, so running it again changes nothing.
"""
import os
import shutil
import struct

import numpy as np

NORMALIZE = ["Off", "-24 dBFS RMS", "-6 dBFS peak"]
CEILING = -1.0          # dBFS: never raise a peak above this
TOLERANCE = 0.5         # dB: closer than this to the target = already normalized
BACKUP_DIR = os.path.join("Mix Prep", "Originals")

_PCM, _FLOAT, _EXT = 1, 3, 0xFFFE


def _chunks(buf):
    """[(id, payload_start, payload_size)] of a RIFF/WAVE file, or None if it isn't one we can rewrite."""
    if len(buf) < 12 or buf[0:4] != b"RIFF" or buf[8:12] != b"WAVE":
        return None
    out, pos = [], 12
    while pos + 8 <= len(buf):
        cid = buf[pos:pos + 4]
        size = struct.unpack("<I", buf[pos + 4:pos + 8])[0]
        start = pos + 8
        if cid == b"data":
            size = min(size, len(buf) - start)     # some writers leave a bad size on the last chunk
        out.append((cid, start, size))
        pos = start + size + (size & 1)
    return out


def _format(buf, chunks):
    fmt = next((c for c in chunks if c[0] == b"fmt "), None)
    if fmt is None or fmt[2] < 16:
        return None
    tag, ch, sr, _br, align, bits = struct.unpack("<HHIIHH", buf[fmt[1]:fmt[1] + 16])
    if tag == _EXT and fmt[2] >= 26:
        tag = struct.unpack("<H", buf[fmt[1] + 24:fmt[1] + 26])[0]
    if tag not in (_PCM, _FLOAT) or ch < 1 or align != ch * ((bits + 7) // 8):
        return None
    if (tag == _PCM and bits not in (8, 16, 24, 32)) or (tag == _FLOAT and bits not in (32, 64)):
        return None
    return dict(tag=tag, ch=ch, sr=sr, bits=bits, align=align)


def _decode(raw, f):
    n = len(raw) // f["align"]
    raw = raw[:n * f["align"]]
    b = f["bits"]
    if f["tag"] == _FLOAT:
        x = np.frombuffer(raw, dtype="<f4" if b == 32 else "<f8").astype(np.float64)
    elif b == 8:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    elif b == 16:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif b == 24:
        a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / 8388608.0
    else:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    return x.reshape(-1, f["ch"])


def _encode(x, f, rng):
    b = f["bits"]
    flat = x.reshape(-1)
    if f["tag"] == _FLOAT:
        return flat.astype("<f4" if b == 32 else "<f8").tobytes()
    full = {8: 128.0, 16: 32768.0, 24: 8388608.0, 32: 2147483648.0}[b]
    v = flat * full
    if b <= 16:     # TPDF dither at 8/16 bit; 24/32 bit is far below audibility already
        v = v + rng.random(v.shape) - rng.random(v.shape)
    v = np.clip(np.round(v), -full, full - 1)
    if b == 8:
        return (v + 128).astype(np.uint8).tobytes()
    if b == 16:
        return v.astype("<i2").tobytes()
    if b == 24:
        i = v.astype(np.int64) & 0xFFFFFF
        return np.stack([i & 0xFF, (i >> 8) & 0xFF, (i >> 16) & 0xFF], axis=1).astype(np.uint8).tobytes()
    return v.astype("<i4").tobytes()


def measure(x, sr):
    """(peak dBFS, RMS dBFS while playing). Silence and the quiet tails between notes are left out."""
    peak = float(np.abs(x).max()) if x.size else 0.0
    peak_db = 20 * np.log10(max(peak, 1e-9))
    hop = max(1, int(sr * 0.05))
    n = len(x) // hop
    if n == 0:
        return peak_db, -120.0
    ms = (x[:n * hop] ** 2).mean(axis=1).reshape(n, hop).mean(axis=1)
    lv = 10 * np.log10(ms + 1e-20)
    act = lv > max(lv.max() - 40.0, -80.0)
    if not act.any():
        return peak_db, -120.0
    return peak_db, float(10 * np.log10(ms[act].mean() + 1e-20))


def plan_gain(mode, peak_db, rms_db):
    """(gain dB, note). Gain 0 means leave the file alone."""
    if peak_db < -110:
        return 0.0, "silent - left alone"
    want = (-24.0 - rms_db) if mode.startswith("-24") else (-6.0 - peak_db)
    room = CEILING - peak_db
    note = ""
    if want > room:
        want, note = room, f"limited by its peaks (they stop at {CEILING:.0f} dBFS)"
    if abs(want) < TOLERANCE:
        return 0.0, "already at level"
    return float(want), note


def normalize_file(path, mode, backup_root, rng=None):
    """Normalize one WAV in place. Returns a dict describing what happened."""
    name = os.path.basename(path)
    res = dict(file=name, gain_db=0.0, changed=False, note="")
    if os.path.splitext(name)[1].lower() not in (".wav", ".wave"):
        res["note"] = "not a WAV - left alone"
        return res
    with open(path, "rb") as fh:
        buf = fh.read()
    chunks = _chunks(buf)
    f = _format(buf, chunks) if chunks else None
    data = next((c for c in chunks if c[0] == b"data"), None) if chunks else None
    if f is None or data is None:
        res["note"] = "WAV format it can't rewrite safely - left alone"
        return res
    raw = buf[data[1]:data[1] + data[2]]
    x = _decode(raw, f)
    peak_db, rms_db = measure(x, f["sr"])
    res.update(peak_before=round(peak_db, 1), rms_before=round(rms_db, 1))
    gain, note = plan_gain(mode, peak_db, rms_db)
    res["note"] = note
    if gain == 0.0:
        return res
    y = x * (10 ** (gain / 20))
    new = _encode(y, f, rng or np.random.default_rng(0))
    new = new + raw[len(new):]          # keep any partial trailing frame exactly
    os.makedirs(backup_root, exist_ok=True)
    keep = os.path.join(backup_root, name)
    if not os.path.exists(keep):         # the first original is the one worth keeping
        shutil.copy2(path, keep)
    tmp = path + ".mixprep-tmp"
    with open(tmp, "wb") as fh:
        fh.write(buf[:data[1]] + new + buf[data[1] + len(new):])
    try:
        os.replace(tmp, path)
    except OSError:
        os.remove(tmp)
        raise
    res.update(gain_db=round(gain, 1), changed=True, peak_after=round(peak_db + gain, 1),
               rms_after=round(rms_db + gain, 1))
    return res


def normalize_folder(folder, files, mode, progress=None):
    """Normalize every WAV in the list. Returns a list of per-file results (see normalize_file)."""
    backup_root = os.path.join(folder, BACKUP_DIR)
    out, rng = [], np.random.default_rng(0)
    for i, p in enumerate(files):
        if progress:
            progress(f"Normalizing {os.path.basename(p)} ({i + 1}/{len(files)})", 0.02 + 0.1 * i / max(1, len(files)))
        try:
            out.append(normalize_file(p, mode, backup_root, rng))
        except PermissionError:
            out.append(dict(file=os.path.basename(p), gain_db=0.0, changed=False,
                            note="file is in use (close the song in Studio Pro) - left alone"))
        except Exception as e:
            out.append(dict(file=os.path.basename(p), gain_db=0.0, changed=False, note=f"couldn't rewrite it: {e}"))
    return out


def restore_originals(folder):
    """Copy every backed-up original back over the normalized file. Returns the names restored."""
    root = os.path.join(folder, BACKUP_DIR)
    done = []
    if not os.path.isdir(root):
        return done
    for name in sorted(os.listdir(root)):
        src = os.path.join(root, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(folder, name))
            done.append(name)
    from . import processlog
    processlog.forget(folder, done)
    return done
