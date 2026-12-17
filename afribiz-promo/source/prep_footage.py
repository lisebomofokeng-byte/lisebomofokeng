#!/usr/bin/env python3
"""Conform every shot in project.json to a graded 30 fps 1188x2112 intermediate.

1188x2112 is the 1080x1920 frame plus 10% headroom, used by render.py for camera moves.
Sources may be video (mp4/mov/webm) or stills (jpg/png); a still is held for the shot length
and given motion by render.py.
Usage: python3 prep_footage.py <source_dir> <work_dir>
"""
import glob
import json
import os
import subprocess
import sys

SRC, WORK = sys.argv[1], sys.argv[2]
P = json.load(open(os.path.join(SRC, "project.json")))
OW, OH = 1188, 2112
os.makedirs(os.path.join(WORK, "shots"), exist_ok=True)


def find(base):
    hits = sorted(glob.glob(os.path.join(SRC, base + ".*")))
    if not hits:
        sys.exit(f"missing footage for {base}")
    return hits[0]


for s in P["shots"]:
    src = find(s["src"])
    dur = s["end"] - s["start"] + 0.25
    speed = s.get("speed", 1.0)
    grade = P["grades"][s["grade"]]
    cx, cy = s.get("cx", 0.5), s.get("cy", 0.5)  # crop centre (0..1) within the scaled source
    cover = (f"scale={OW}:{OH}:force_original_aspect_ratio=increase:flags=lanczos,"
             f"crop={OW}:{OH}:(iw-{OW})*{cx}:(ih-{OH})*{cy}")
    out = os.path.join(WORK, "shots", s["id"] + ".mp4")
    is_still = src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    if is_still:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-loop", "1", "-framerate", "30", "-i", src, "-t", f"{dur:.3f}",
               "-vf", f"{cover},{grade},format=yuv420p"]
    else:
        vf = f"setpts={1/speed:.4f}*PTS,fps=30,{cover},{grade},tpad=stop_mode=clone:stop_duration=6,format=yuv420p"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{s.get('in', 0):.3f}", "-i", src, "-t", f"{dur:.3f}", "-vf", vf]
    cmd += ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", out]
    subprocess.run(cmd, check=True)
    print("prepared", s["id"], "<-", os.path.relpath(src, SRC))
