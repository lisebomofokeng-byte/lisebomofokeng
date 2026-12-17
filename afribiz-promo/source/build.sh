#!/bin/bash
# Rebuild the Afribiz Connect festive promo from source.
#   ./build.sh [am_michael|af_heart]      (default: am_michael, the male narrator)
# Needs: python3 + numpy + pillow, ffmpeg. Footage is fetched by ./download_footage.sh.
set -euo pipefail
cd "$(dirname "$0")"
VOICE=${1:-am_michael}
WORK=${WORK:-build}
mkdir -p "$WORK" ..
[ -s footage/s5.mp4 ] || ./download_footage.sh
python3 music.py "$WORK/music.wav"
python3 prep_footage.py . "$WORK"
python3 build_audio.py . "voiceover/$VOICE" "$WORK/music.wav" "$WORK/audio_$VOICE"
python3 render.py . "$WORK" "$WORK/video_$VOICE.mp4" "$WORK/audio_$VOICE/captions.json"
OUT="../Afribiz_Connect_Festive_Promo_40s_1080x1920${2:-}.mp4"
ffmpeg -nostdin -v error -y -i "$WORK/video_$VOICE.mp4" -i "$WORK/audio_$VOICE/mix.wav" \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k -ar 48000 -t 40 -movflags +faststart \
  -metadata title="Afribiz Connect - While Everyone Takes a Holiday" "$OUT"
cp "$WORK/audio_$VOICE/captions.srt" "${OUT%.mp4}.srt"
echo "built $OUT"
