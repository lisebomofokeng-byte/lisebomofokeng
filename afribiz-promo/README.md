# Afribiz Connect: "While Everyone Takes a Holiday, Your Business Can Get Ahead"

A 40-second vertical (1080×1920, 9:16) promo for TikTok, Instagram Reels, Facebook Reels and LinkedIn.

## Deliverables

| File | What it is |
|---|---|
| `Afribiz_Connect_Festive_Promo_40s_1080x1920.mp4` | **Main cut.** H.264 High, 30 fps, AAC 320 kb/s, −14 LUFS. Male narrator, burned-in captions. |
| `Afribiz_Connect_Festive_Promo_40s_1080x1920_FemaleVO.mp4` | Alternate cut with a female narrator. Picture is the same; captions are re-timed to her read. |
| `*.srt` | Caption files for each cut, to upload as platform captions as well as the burned-in ones. |
| `source/` | Editable project: rebuilds both cuts from scratch with `./build.sh`. |

## Edit structure

| Time | Scene | On screen |
|---|---|---|
| 0.0–5.2 | Hook | Night skyline, then a quiet city street. "WHILE EVERYONE IS SWITCHING OFF THIS FESTIVE SEASON…" ("switching off" flickers out like a light). |
| 5.2–10.4 | Opportunity | Entrepreneur in an office tower, then reviewing documents. "WHAT IF YOU USED THIS TIME TO GET AHEAD?" |
| 10.4–23.3 | Services | Six cards, each with its own clip and animated line icon: website, SEO chart, design crop marks, social network, AI neural net, code brackets. Brand-gradient wipes between cards. Each card is timed to the phrase the narrator is speaking, so the cards follow the script's order (branding before social media). |
| 23.3–27.0 | Services close | All six icons build into a grid: "BUILD FOR THE FUTURE." under "Afribiz Connect helps businesses build for the future." |
| 27.0–33.3 | Big message | Team celebrating. "DON'T WAIT UNTIL ~~JANUARY~~ TO INVEST IN YOUR BUSINESS." Then "PREPARE TODAY. GROW TOMORROW." |
| 33.3–40.0 | CTA | "MAKE 2027 YOUR BUSINESS'S BEST YEAR YET." / "INVEST IN YOUR BUSINESS THIS FESTIVE SEASON." Logo reveal at 36.4 s with an impact hit, "LET'S BUILD YOUR BUSINESS FOR TOMORROW.", and contact details from the company profile. |

The logo is the original artwork taken from the company-profile PDF with its transparency. It is only scaled uniformly and faded in, never recoloured or redrawn.

## Sources and licensing

* **Footage:** 13 clips from Pexels, free for commercial use under the [Pexels License](https://www.pexels.com/license/), no attribution required. IDs are in `source/footage_manifest.json`; each clip's page is `https://www.pexels.com/video/<id>/`.
* **Music:** an original instrumental composed for this spot in code (`source/music.py`). It uses no samples or third-party recordings, so it is fully owned and royalty-free.
* **Voice-over:** synthetic narration from the open-weight Kokoro TTS model (Apache-2.0). The voices are `am_michael` (male) and `af_heart` (female). For a human voice actor, replace the WAVs in `source/voiceover/<voice>/` and re-run the build. There is one file per line (L1, L2, L4–L7); the services line is split into six phrases (L3a–L3f, cut by `voiceover/split_l3.py`). Timings are in `project.json → voiceover`.
* **Fonts:** Inter Display / Inter and JetBrains Mono (SIL Open Font License).

## Editing and rebuilding

Everything is driven by `source/project.json`:

* `shots`: footage file per slot, in-point, start/end, colour grade, camera move (`zoom`, `pan`), crop centre (`cx`), and transition (`cut`, `xfade`, `flash`, `wipe`).
* `texts` / `services` / `endcard`: all on-screen copy and timings.
* `grades`: ffmpeg colour-grade recipes.
* `voiceover`: where each narration line sits.

```bash
cd source
./download_footage.sh                  # fetch the Pexels clips (not stored in git)
./build.sh am_michael                  # main cut
./build.sh af_heart _FemaleVO          # female-voice cut
```

Requirements: Python 3 with numpy and Pillow, plus ffmpeg. Regenerating the voice (`voiceover/tts.py`) also needs `pip install kokoro-onnx soundfile` and the Kokoro model files from the kokoro-onnx GitHub releases.

To swap a clip, put any video (or still image) at `source/footage/<slot>.mp4` and rebuild. Framing and grade are applied automatically.
