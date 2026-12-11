"""Synthetic test stems (60 s, 48 kHz, 100 BPM) to exercise Mix Prep."""
import os
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

SR, BPM = 48000, 100.0
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
N = int(SR * DUR)
t = np.arange(N) / SR
beat = 60 / BPM
rng = np.random.default_rng(1)
out = sys.argv[1]
os.makedirs(out, exist_ok=True)


def env(start, length, attack=0.002, decay=0.2):
    e = np.zeros(N)
    a, n = int(start * SR), int(length * SR)
    if a >= N:
        return e
    n = min(n, N - a)
    tt = np.arange(n) / SR
    e[a:a + n] = np.minimum(tt / attack, 1) * np.exp(-tt / decay)
    return e


def gate(*spans):
    g = np.zeros(N)
    for a, b in spans:
        g[int(a * SR):int(b * SR)] = 1
    return signal.lfilter([0.002], [1, -0.998], g)


def save(name, x, stereo=None):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.5
    data = np.stack([x, stereo / (np.max(np.abs(stereo)) + 1e-9) * 0.5], 1) if stereo is not None else x
    wavfile.write(os.path.join(out, name + ".wav"), SR, (data * 32767).astype(np.int16))


# Kick
k = np.zeros(N)
for b in np.arange(0, DUR, beat):
    n = int(0.35 * SR)
    a = int(b * SR)
    if a + n > N:
        break
    tt = np.arange(n) / SR
    f = 50 + 70 * np.exp(-tt / 0.03)
    k[a:a + n] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.12) + 0.3 * rng.standard_normal(n) * np.exp(-tt / 0.004)
save("Kick", k)

# Snare on 2 and 4
s = np.zeros(N)
for b in np.arange(beat, DUR, 2 * beat):
    s += env(b, 0.3, 0.001, 0.06) * (rng.standard_normal(N) * 0.8 + np.sin(2 * np.pi * 190 * t))
save("Snare", s)

# Bass, 8th notes from 8 s
notes = [55, 55, 73.4, 82.4]
bs = np.zeros(N)
for i, b in enumerate(np.arange(8, DUR, beat / 2)):
    f = notes[(i // 8) % 4]
    e = env(b, beat / 2, 0.005, 0.4)
    bs += e * signal.sawtooth(2 * np.pi * f * t)
bs = signal.lfilter(*signal.butter(2, 900 / (SR / 2)), bs)
save("Bass DI", bs)

# Lead vocal: formant-ish tone with esses, verses+choruses
f0 = 220 * (1 + 0.03 * np.sin(2 * np.pi * 5 * t)) * np.where((t // 2) % 2 == 0, 1.0, 1.122)
voice = sum(np.sin(2 * np.pi * h * np.cumsum(f0) / SR) / h for h in range(1, 18))
for fc, bw in ((700, 150), (1200, 200), (2600, 300), (3400, 400)):
    b_, a_ = signal.iirpeak(fc / (SR / 2), fc / bw)
    voice = voice + 1.5 * signal.lfilter(b_, a_, voice)
sib = np.zeros(N)
for b in np.arange(8.3, DUR, 1.7):
    sib += env(b, 0.12, 0.01, 0.05)
ess = signal.lfilter(*signal.butter(4, [5500 / (SR / 2), 9000 / (SR / 2)], "band"), rng.standard_normal(N)) * sib * 3
vg = gate((8, 24), (32, 56))
save("Lead Vox", (voice * (0.6 + 0.4 * np.abs(np.sin(2 * np.pi * 0.7 * t))) + ess) * vg)

# Acoustic guitars: strums with mud and pick click
def strum(seed):
    r = np.random.default_rng(seed)
    x = np.zeros(N)
    for b in np.arange(0, DUR, beat / 2):
        e = env(b + r.uniform(0, 0.01), beat, 0.001, 0.35)
        chord = sum(np.sin(2 * np.pi * f * t + r.uniform(0, 6)) for f in (98, 147, 196, 247, 294, 392))
        click = env(b, 0.02, 0.0005, 0.003) * r.standard_normal(N) * 6
        x += e * chord + click
    b_, a_ = signal.iirpeak(250 / (SR / 2), 2)
    return x + 2.0 * signal.lfilter(b_, a_, x)
save("Acoustic Gtr L", strum(3))
save("Acoustic Gtr R", strum(4))

# Mandolin with steady 2.5 kHz ring, plays fills
m = np.zeros(N)
for i, b in enumerate(np.arange(16, DUR, beat / 4)):
    f = [659, 784, 880, 988][i % 4]
    m += env(b, 0.2, 0.0005, 0.08) * sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 6))
b_, a_ = signal.iirpeak(2500 / (SR / 2), 25)
m = m + 4 * signal.lfilter(b_, a_, m)
save("Mandolin", m * gate((16, 30), (40, 56)))

# Pad, stereo, from 16 s
padL = sum(np.sin(2 * np.pi * f * 0.998 * t) for f in (196, 247, 294, 392, 494))
padR = sum(np.sin(2 * np.pi * f * 1.002 * t) for f in (196, 247, 294, 392, 494))
pg = gate((16, 60))
save("Pad Strings", padL * pg, padR * pg)

# Lap steel: gliding lead in the gaps
f_st = 440 * 2 ** (np.sin(2 * np.pi * 0.25 * t) * 0.25)
st = sum(np.sin(2 * np.pi * h * np.cumsum(f_st) / SR) / h ** 1.5 for h in range(1, 8))
save("Lap Steel", st * gate((24, 32), (52, 60)))
print("wrote stems to", out)
