"""Split the services line (L3) into phrases at its natural pauses so each phrase can be
placed on its own service card. Cut points (seconds in L3_t.wav) were found with
ffmpeg silencedetect; the AI/software boundary in the male read is the energy minimum.
Usage: python3 split_l3.py   (run inside voiceover/)"""
import wave
import numpy as np

CUTS = {
    # (start, end) of each phrase: A websites+marketing, B branding, C social, D AI, E software, F brand line
    "am_michael": [(0.00, 2.55), (2.90, 3.65), (4.01, 5.55), (5.97, None), (None, 8.47), (9.03, None)],
    "af_heart":   [(0.00, 2.36), (2.68, 3.42), (3.58, 4.95), (5.30, 6.50), (6.52, 7.70), (8.20, None)],
}


def energy_min(x, sr, a, b):
    hop = int(0.01 * sr)
    seg = x[int(a * sr):int(b * sr)]
    e = [np.mean(seg[i:i + hop] ** 2) for i in range(0, len(seg) - hop, hop)]
    return a + int(np.argmin(e)) * 0.01 + 0.005


for voice, cuts in CUTS.items():
    w = wave.open(f"{voice}/L3_t.wav")
    sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    total = len(x) / sr
    if cuts[3][1] is None:  # find AI | software boundary between 6.75 and 7.10 s
        m = energy_min(x, sr, 6.75, 7.10)
        cuts[3] = (cuts[3][0], m)
        cuts[4] = (m, cuts[4][1])
    for k, (a, b) in enumerate(cuts):
        b = total if b is None else b
        seg = x[int(a * sr):int(b * sr)].copy()
        f = int(0.01 * sr)
        seg[:f] *= np.linspace(0, 1, f)
        seg[-f:] *= np.linspace(1, 0, f)
        o = wave.open(f"{voice}/L3{'abcdef'[k]}_t.wav", "wb")
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr)
        o.writeframes(seg.clip(-32768, 32767).astype(np.int16).tobytes())
        o.close()
        print(voice, "L3" + "abcdef"[k], f"{a:.2f}-{b:.2f}", f"{(b - a):.2f}s")
