"""Original cinematic corporate instrumental for the Afribiz Connect festive-season promo.

Synthesised from scratch with numpy (no samples, no third-party music), so it is
fully owned and royalty free. 115.38 BPM (one beat = 0.52 s), so scene cuts land on beats:
  0.00  impact + intro pad
  5.20  piano arpeggio enters             (scene 2)
 10.40  full groove: kick, bass, plucks    (scene 3, services)
 27.04  drop / strings swell, half time    (scene 4, big message)
 30.68  re-lift                            ("Prepare today. Grow tomorrow.")
 33.28  final section                      (scene 5)
 36.40  logo impact, ring-out to 40.0 s
Usage: python3 music.py out.wav
"""
import sys
import wave

import numpy as np

SR = 48000
DUR = 40.0
BEAT = 0.52
N = int(SR * DUR)
rng = np.random.default_rng(7)

L = np.zeros(N)
R = np.zeros(N)


def add(sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N:
        return
    sig = sig[: N - i]
    gl = gain * np.sqrt(0.5 * (1 - pan))
    gr = gain * np.sqrt(0.5 * (1 + pan))
    L[i : i + len(sig)] += sig * gl
    R[i : i + len(sig)] += sig * gr


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def env_adsr(n, a, d, s, r, sr=SR):
    a, d, r = int(a * sr), int(d * sr), int(r * sr)
    sus = max(n - a - d - r, 0)
    e = np.concatenate([
        np.linspace(0, 1, a, endpoint=False),
        np.linspace(1, s, d, endpoint=False),
        np.full(sus, s),
        np.linspace(s, 0, r),
    ])
    return e[:n] if len(e) >= n else np.pad(e, (0, n - len(e)))



def fft_filter(x, lo=None, hi=None):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.ones_like(f)
    if lo:
        m *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1)) ** 4)
    if hi:
        m *= 1 / np.sqrt(1 + (f / hi) ** 4)
    return np.fft.irfft(X * m, len(x))


# ---------------------------------------------------------------- harmony
# vi - IV - I - V in C major, one chord per bar (4 beats = 2.08 s)
CHORDS = [
    [57, 60, 64],  # Am
    [53, 57, 60],  # F
    [48, 52, 55],  # C
    [55, 59, 62],  # G
]
BAR = 4 * BEAT


def chord_at(t):
    return CHORDS[int(t // BAR) % 4]


# ---------------------------------------------------------------- instruments
def pad(freqs, dur, bright=0.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.0, 0.11):
            ff = f * 2 ** (det / 12)
            ph = rng.uniform(0, 2 * np.pi)
            for h in range(1, 7):
                s += (bright ** (h - 1)) / h * np.sin(2 * np.pi * ff * h * t + ph * h)
    s *= env_adsr(n, min(0.9, dur / 3), 0.3, 0.85, min(1.0, dur / 3))
    return s / (len(freqs) * 6)


def piano(f, dur=1.4, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for h, a in zip(range(1, 8), (1, 0.55, 0.32, 0.2, 0.12, 0.07, 0.04)):
        s += a * np.sin(2 * np.pi * f * h * (1 + 0.0004 * h * h) * t) * np.exp(-t * (2.2 + 1.3 * h))
    s *= np.minimum(t / 0.004, 1)
    return s * vel * 0.35


def pluck(f, dur=0.45, bright=0.6):
    """Karplus-Strong."""
    n = int(dur * SR)
    p = max(2, int(SR / f))
    buf = rng.uniform(-1, 1, p)
    out = np.empty(n)
    idx = 0
    for i in range(n):
        out[i] = buf[idx]
        nxt = (idx + 1) % p
        buf[idx] = 0.5 * (buf[idx] + buf[nxt]) * (0.994 - 0.02 * (1 - bright))
        idx = nxt
    out *= np.exp(-np.arange(n) / SR * 5)
    return out * 0.5


def bass(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
    s = np.tanh(1.6 * s) * env_adsr(n, 0.005, 0.08, 0.7, 0.06)
    return s * 0.42


def kick(vel=1.0):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 7.5)
    s += 0.15 * rng.uniform(-1, 1, n) * np.exp(-t * 300)
    return np.tanh(1.5 * s) * vel * 0.8


def clap(vel=1.0):
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    nz = fft_filter(rng.uniform(-1, 1, n), lo=900, hi=6000)
    e = np.exp(-t * 22) + 0.6 * np.exp(-((t - 0.012) % 0.011) * 400) * (t < 0.035)
    return nz * e * vel * 0.5


def hat(vel=1.0, dur=0.07):
    n = int(dur * SR)
    t = np.arange(n) / SR
    nz = fft_filter(rng.uniform(-1, 1, n), lo=7000)
    return nz * np.exp(-t * 60) * vel * 0.25


def impact(size=1.0):
    n = int(3.5 * SR)
    t = np.arange(n) / SR
    f = 32 + 60 * np.exp(-t * 6)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6)
    nz = fft_filter(rng.uniform(-1, 1, n), hi=2500) * np.exp(-t * 3.5) * 0.5
    boom = np.tanh(2 * (sub + nz)) * size * 0.75
    return boom


def riser(dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    nz = rng.uniform(-1, 1, n)
    # sweep: progressively brighter by mixing filtered layers
    lo = fft_filter(nz, lo=300, hi=1500)
    hi = fft_filter(nz, lo=2500, hi=11000)
    x = t / dur
    s = (lo * (1 - x) + hi * x) * x ** 2.2
    tone = np.sin(2 * np.pi * np.cumsum(200 + 900 * x ** 2) / SR) * x ** 3 * 0.25
    return (s + tone) * 0.55


def whoosh(dur=0.7):
    n = int(dur * SR)
    t = np.arange(n) / SR
    nz = fft_filter(rng.uniform(-1, 1, n), lo=500, hi=7000)
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    return nz * e * 0.45


def shimmer(dur=3.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for k, m in enumerate([84, 88, 91, 96, 100]):
        s += np.sin(2 * np.pi * midi(m) * t) * np.exp(-t * (1.2 + 0.3 * k)) * np.minimum(t / (0.02 + 0.05 * k), 1)
    return s * 0.08


# ---------------------------------------------------------------- arrangement
# Pads through the whole piece, swelling in scene 4/5
t = 0.0
while t < DUR:
    ch = chord_at(t)
    bright = 0.45 if t < 10.4 else (0.55 if t < 27.04 else 0.62)
    g = 0.55 if t < 5.2 else (0.6 if t < 27.04 else 0.85)
    voicing = [midi(n) for n in ch] + [midi(ch[0] - 12)]
    if t >= 27.04:
        voicing += [midi(n + 12) for n in ch]  # strings octave
    add(pad(voicing, BAR + 0.9, bright), t, g, 0.0)
    t += BAR

# Piano arpeggio from 5.2 (8ths), thinning in the drop, back for final section
t = 5.2
step = BEAT / 2
i = 0
while t < 39.0:
    if 27.04 <= t < 30.68:
        step_ok = (i % 2 == 0)  # half-density in the drop
    else:
        step_ok = True
    if step_ok:
        ch = chord_at(t)
        pattern = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 24, ch[2] + 12, ch[1] + 12, ch[0] + 24, ch[2] + 12]
        n = pattern[i % 8]
        vel = 0.55 + 0.25 * (i % 4 == 0)
        if t < 10.4:
            vel *= 0.8 + 0.2 * (t - 5.2) / 5.2
        add(piano(midi(n), 1.4, vel), t, 0.9, (-0.35 if i % 2 else 0.35))
    t += step
    i += 1

# Plucks (16ths) during the services groove and final section
t = 10.4
i = 0
while t < 36.4:
    if 27.04 <= t < 30.68:
        t += BEAT / 4
        i += 1
        continue
    ch = chord_at(t)
    seq = [ch[0] + 24, ch[2] + 12, ch[1] + 24, ch[2] + 12]
    add(pluck(midi(seq[i % 4]), 0.4, 0.7), t, 0.28 if i % 4 else 0.36, 0.55 if (i // 2) % 2 else -0.55)
    t += BEAT / 4
    i += 1

# Bass: 8th-note pulse from 10.4; sustained root in the drop
t = 10.4
while t < 36.4:
    ch = chord_at(t)
    root = midi(ch[0] - 24 if ch[0] - 24 >= 28 else ch[0] - 12)
    if 27.04 <= t < 30.68:
        add(bass(root, BAR * 0.95), t, 0.8)
        t += BAR
        continue
    add(bass(root, BEAT / 2 * 0.85), t, 0.9 if (round((t - 10.4) / (BEAT / 2)) % 2 == 0) else 0.65)
    t += BEAT / 2

# Drums
nb = int(DUR / BEAT)
for b in range(nb):
    t = b * BEAT
    if 10.4 <= t < 27.04 or 30.68 <= t < 36.4:
        add(kick(1.0 if b % 4 == 0 else 0.85), t, 0.9)
        if b % 2 == 1:
            add(clap(0.8), t, 0.55, 0.1)
        add(hat(0.8), t + BEAT / 2, 0.6, 0.4)
        if t >= 16:
            add(hat(0.5, 0.04), t + BEAT / 4, 0.4, -0.4)
            add(hat(0.5, 0.04), t + 3 * BEAT / 4, 0.4, -0.4)
    elif 27.04 <= t < 30.68 and b % 4 == 0:  # half-time heartbeat in the drop
        add(kick(0.9), t, 0.85)
    elif 5.2 <= t < 10.4 and b % 2 == 0:  # soft heartbeat in scene 2
        add(kick(0.55), t, 0.6)

# Sound design
add(impact(1.0), 0.0, 0.9)
add(shimmer(4.0), 0.25, 0.8)
add(riser(2.6), 10.4 - 2.6, 0.7)
add(impact(0.8), 10.4, 0.7)
for k, tc in enumerate([12.05, 14.15, 16.45, 18.75, 21.05, 23.30]):  # service card changes
    add(whoosh(0.6), tc - 0.35, 0.55, (-0.6 if k % 2 else 0.6))
add(riser(3.0), 27.04 - 3.0, 0.8)
add(impact(1.1), 27.04, 0.95)
add(whoosh(0.8), 30.68 - 0.45, 0.6)
add(whoosh(0.8), 33.28 - 0.45, 0.6)
add(riser(2.2), 36.4 - 2.2, 0.7)
add(impact(1.2), 36.4, 1.0)
add(shimmer(3.5), 36.42, 1.3)
# final sustained chord (C major add9) ring-out
add(pad([midi(n) for n in (48, 55, 60, 64, 67, 74)], 4.0, 0.55), 36.4, 0.9)
add(piano(midi(72), 3.5, 0.8), 36.4, 0.9, 0.2)
add(piano(midi(76), 3.5, 0.6), 36.4, 0.9, -0.2)
add(piano(midi(79), 3.5, 0.5), 36.4, 0.9, 0.0)

# ---------------------------------------------------------------- reverb (FFT convolution)
def reverb(x, seconds=2.2, seed=1):
    r = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = r.uniform(-1, 1, n) * np.exp(-t * 6.9 / seconds)
    ir = fft_filter(ir, hi=6000)
    ir /= np.sqrt(np.sum(ir ** 2))
    m = len(x) + n
    nfft = 1 << (m - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return y


wetL = reverb(L, seed=1)
wetR = reverb(R, seed=2)
L = L + 0.32 * wetL
R = R + 0.32 * wetR

# master: gentle low cut, soft clip, fades
L = fft_filter(L, lo=28)
R = fft_filter(R, lo=28)
peak = max(np.abs(L).max(), np.abs(R).max())
L, R = L / peak * 1.4, R / peak * 1.4
L, R = np.tanh(L) * 0.89, np.tanh(R) * 0.89
fade = np.ones(N)
fo = int(0.35 * SR)
fade[-fo:] = np.linspace(1, 0, fo) ** 2
L *= fade
R *= fade

out = sys.argv[1] if len(sys.argv) > 1 else "music.wav"
data = (np.stack([L, R], 1) * 32767).astype("<i2")
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(data.tobytes())
print("wrote", out)
