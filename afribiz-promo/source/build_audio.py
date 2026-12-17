#!/usr/bin/env python3
"""Place voice-over lines, build captions (JSON for the renderer + SRT), and mix with music.

Usage: python3 build_audio.py <source_dir> <vo_dir> <music.wav> <out_dir>
  vo_dir holds L1_t.wav ... L7_t.wav (silence-trimmed narration lines)
Writes <out_dir>/mix.wav, captions.json, captions.srt
"""
import json
import os
import re
import subprocess
import sys

SRC, VO, MUSIC, OUT = sys.argv[1:5]
P = json.load(open(os.path.join(SRC, "project.json")))
DUR = P["duration"]
os.makedirs(OUT, exist_ok=True)


def dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", path]).decode())


# ---------------------------------------------------------------- captions
MAXC = 34
caps = []
for ln in P["voiceover"]["lines"]:
    wav = os.path.join(VO, ln["id"] + "_t.wav")
    d = dur(wav)
    words = ln["text"].split()
    # weight = characters + extra for trailing punctuation (speech pauses)
    wts = [len(w) + 1.5 + (4 if re.search(r"[.?!]$", w) else 2 if w.endswith(",") else 0) for w in words]
    tot = sum(wts)
    t = ln["at"]
    stamps = []
    for w, wt in zip(words, wts):
        stamps.append((w, t, t + d * wt / tot))
        t += d * wt / tot
    # phrase-aware chunking: split at punctuation, balance long phrases, merge short neighbours
    phrases, cur = [], []
    for s_ in stamps:
        cur.append(s_)
        if re.search(r"[.?!,]$", s_[0]):
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)
    clen = lambda ch: len(" ".join(x[0] for x in ch))
    pieces = []
    for ph in phrases:
        k = -(-clen(ph) // MAXC)  # number of balanced pieces
        if k <= 1:
            pieces.append(ph)
            continue
        target = clen(ph) / k
        piece = []
        for s_ in ph:
            if piece and clen(piece + [s_]) > target + 4 and len(pieces) >= 0:
                pieces.append(piece)
                piece = []
            piece.append(s_)
        pieces.append(piece)
    merged = []
    for pc in pieces:
        if merged and clen(merged[-1] + pc) <= MAXC and not re.search(r"[.?!]$", merged[-1][-1][0]):
            merged[-1] = merged[-1] + pc
        else:
            merged.append(pc)
    caps.extend(merged)

out_caps = []
for c in caps:
    out_caps.append({"start": round(c[0][1], 3), "end": round(c[-1][2], 3), "text": " ".join(w for w, _, _ in c)})
# close tiny gaps so captions don't flicker
for a, b in zip(out_caps, out_caps[1:]):
    if 0 < b["start"] - a["end"] < 0.35:
        a["end"] = b["start"] - 0.02
json.dump(out_caps, open(os.path.join(OUT, "captions.json"), "w"), indent=1)


def ts(x):
    h, r = divmod(x, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


with open(os.path.join(OUT, "captions.srt"), "w") as f:
    for i, c in enumerate(out_caps, 1):
        f.write(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n\n")

# ---------------------------------------------------------------- mix
inputs, filt = [], []
lines = P["voiceover"]["lines"]
for i, ln in enumerate(lines):
    inputs += ["-i", os.path.join(VO, ln["id"] + "_t.wav")]
    ms = int(ln["at"] * 1000)
    filt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,adelay={ms}:all=1[v{i}]")
n = len(lines)
inputs += ["-i", MUSIC]
vo_chain = ("highpass=f=75,equalizer=f=200:t=q:w=1:g=-1.5,equalizer=f=3200:t=q:w=1.2:g=2.5,"
            "equalizer=f=9000:t=h:w=1:g=1.5,acompressor=threshold=-20dB:ratio=3:attack=5:release=120:makeup=2,"
            "aecho=0.8:0.5:28:0.06")
filt.append("".join(f"[v{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest,"
            f"apad=whole_dur={DUR},atrim=0:{DUR},{vo_chain},pan=stereo|c0=c0|c1=c0,asplit=2[vo][key]")
filt.append(f"[{n}:a]aresample=48000,atrim=0:{DUR},volume=-5dB[mus]")
filt.append("[mus][key]sidechaincompress=threshold=0.025:ratio=5:attack=25:release=380:makeup=1[duck]")
filt.append("[duck][vo]amix=inputs=2:normalize=0:weights=1 1.25,alimiter=limit=0.95[mix]")
premix = os.path.join(OUT, "premix.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[mix]",
                "-ar", "48000", premix], check=True)

# two-pass loudness normalisation to -14 LUFS / -1.5 dBTP (social platform target)
meas = subprocess.run(["ffmpeg", "-hide_banner", "-i", premix, "-af",
                       "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                      capture_output=True, text=True).stderr
js = json.loads(meas[meas.rindex("{"):meas.rindex("}") + 1])
ln_f = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
        f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", premix, "-af", ln_f, "-ar", "48000",
                os.path.join(OUT, "mix.wav")], check=True)
print("captions:", len(out_caps), "| mix ->", os.path.join(OUT, "mix.wav"))
