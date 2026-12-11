"""Add multi-mic drum stems with known phase problems to a test folder.

Kick Out = Kick In delayed 1.5 ms with polarity inverted; Snare Bottom = Snare Top
inverted (as a real bottom mic is); toms, stereo overheads and room, two backing vocals.
"""
import os
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

out = sys.argv[1]
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
SR, BPM = 48000, 100.0
N = int(SR * DUR)
t = np.arange(N) / SR
beat = 60 / BPM
rng = np.random.default_rng(7)


def save(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.5
    wavfile.write(os.path.join(out, name + ".wav"), SR, (x * 32767).astype(np.int16))


def hits(times, make):
    x = np.zeros(N)
    for b in times:
        a = int(b * SR)
        h = make()
        n = min(len(h), N - a)
        if n > 0:
            x[a:a + n] += h[:n]
    return x


def kick():
    n = int(0.4 * SR); tt = np.arange(n) / SR
    f = 55 + 80 * np.exp(-tt / 0.025)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.15) + 0.2 * rng.standard_normal(n) * np.exp(-tt / 0.003)


def snare():
    n = int(0.3 * SR); tt = np.arange(n) / SR
    return (0.7 * rng.standard_normal(n) + np.sin(2 * np.pi * 200 * tt)) * np.exp(-tt / 0.07)


def tom(f):
    def m():
        n = int(0.5 * SR); tt = np.arange(n) / SR
        return np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.2)
    return m


kt = np.arange(0, DUR, beat)
k_in = hits(kt, kick)
d = int(0.0015 * SR)
k_out = -np.concatenate([np.zeros(d), k_in[:-d]])
k_out = signal.lfilter(*signal.butter(2, 3000 / (SR / 2)), k_out) * 1.3
save("Kick In", k_in + 0.02 * rng.standard_normal(N))
save("Kick Out", k_out + 0.02 * rng.standard_normal(N))
sn = hits(np.arange(beat, DUR, 2 * beat), snare)
save("Snare Top", sn)
save("Snare Bottom", -signal.lfilter(*signal.butter(2, 1500 / (SR / 2), "high"), sn) * 0.8 + 0.5 * sn * 0)
fill = np.arange(DUR - 4, DUR - 2, beat / 2)
save("Tom 1", hits(fill[::2], tom(160)) * 0.3 + 0.001 * rng.standard_normal(N))
save("Tom 2", hits(fill[1::2], tom(100)) + 0.001 * rng.standard_normal(N))
cym = signal.lfilter(*signal.butter(2, 4000 / (SR / 2), "high"), rng.standard_normal(N)) * (0.3 + 0.2 * np.sin(2 * np.pi * t / beat) ** 2)
ohL, ohR = cym + 0.3 * sn + 0.2 * k_in, np.roll(cym, 30) + 0.3 * sn + 0.2 * k_in
wavfile.write(os.path.join(out, "OH.wav"), SR, (np.stack([ohL, ohR], 1) / np.max(np.abs(ohL)) * 0.4 * 32767).astype(np.int16))
room = signal.lfilter([1], [1, -0.995], 0.05 * (sn + k_in)) + 0.1 * cym
wavfile.write(os.path.join(out, "Room.wav"), SR, (np.stack([room, np.roll(room, 200)], 1) / np.max(np.abs(room)) * 0.3 * 32767).astype(np.int16))
for i, f0 in enumerate((330, 392)):
    v = sum(np.sin(2 * np.pi * f0 * h * t) / h for h in range(1, 10)) * ((t // 4) % 2)
    save(f"Whit {i + 1}", v)
print("kit written")
