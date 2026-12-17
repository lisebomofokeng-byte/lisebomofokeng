#!/bin/bash
# Fetch the Pexels clips listed in footage_manifest.json into footage/<slot>.mp4 (first 12 s of the
# best available file: portrait HD/4K first, else 4K landscape so a 9:16 crop stays sharp).
cd "$(dirname "$0")"; mkdir -p footage
python3 -c "import json;[print(k,v) for k,v in json.load(open('footage_manifest.json')).items() if not k.startswith('_')]" |
while read slot id; do
  [ -s "footage/$slot.mp4" ] && { echo "have $slot"; continue; }
  url=""
  for res in hd_1080_1920 uhd_2160_3840 uhd_1440_2560 uhd_2160_4096 uhd_3840_2160 uhd_4096_2160 uhd_2560_1440 hd_1920_1080 hd_2048_1080 hd_1080_2048 hd_720_1280 hd_1280_720 sd_540_960; do
    for fps in 25 30 24 50 60 29 23 48 120; do
      u="https://videos.pexels.com/video-files/$id/$id-${res}_${fps}fps.mp4"
      if [ "$(curl -s -o /dev/null -I -m 15 -w '%{http_code}' "$u")" = 200 ]; then url=$u; break 2; fi
    done
  done
  if [ -z "$url" ]; then echo "NOT FOUND $slot $id"; continue; fi
  curl -sfL -m 600 -o "footage/.$slot.full.mp4" "$url" &&
  ffmpeg -nostdin -v error -y -t 12 -i "footage/.$slot.full.mp4" -c copy -an "footage/$slot.mp4" && echo "$slot $id ${url##*/}"
  rm -f "footage/.$slot.full.mp4"
done
