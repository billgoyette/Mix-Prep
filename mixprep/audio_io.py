"""Audio loading for Mix Prep.

WAV files are read with SciPy (16/24/32-bit PCM and 32/64-bit float).
FLAC, AIFF, OGG and MP3 are read with soundfile (libsndfile); anything else
(M4A/AAC) goes through ffmpeg when it is installed and on the PATH.
"""
import os
import shutil
import subprocess
import tempfile

import numpy as np
from scipy.io import wavfile

AUDIO_EXTS = {".wav", ".wave", ".aif", ".aiff", ".flac", ".mp3", ".m4a", ".ogg"}


def list_audio_files(folder):
    files = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.path.splitext(name)[1].lower() in AUDIO_EXTS:
            files.append(path)
    return files


def _to_float(data):
    if data.dtype == np.int16:
        return data.astype(np.float32) / 32768.0
    if data.dtype == np.int32:
        return data.astype(np.float32) / 2147483648.0
    if data.dtype == np.uint8:
        return (data.astype(np.float32) - 128.0) / 128.0
    return data.astype(np.float32)


def load_audio(path):
    """Return (samples[n, channels] float32, sample_rate)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".wav", ".wave"):
        try:
            sr, data = wavfile.read(path)
            data = _to_float(data)
            if data.ndim == 1:
                data = data[:, None]
            return data, int(sr)
        except Exception:
            pass  # fall through to ffmpeg (e.g. unusual WAV headers)
    try:    # libsndfile reads FLAC, AIFF, OGG and MP3 without ffmpeg
        import soundfile
        data, sr = soundfile.read(path, dtype="float32", always_2d=True)
        return data, int(sr)
    except Exception:
        pass
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            f"Can't read {os.path.basename(path)}: use WAV, MP3 or FLAC, or install ffmpeg for other formats."
        )
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "conv.wav")
        subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-i", path, "-c:a", "pcm_f32le", out],
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        sr, data = wavfile.read(out)
    data = _to_float(data)
    if data.ndim == 1:
        data = data[:, None]
    return data, int(sr)
