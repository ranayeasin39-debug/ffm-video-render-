# Full Reel Pipeline (HyperFrames + FFmpeg + Whisper + Edge/Gemini TTS)

This pipeline lets you render a 1080×1920 vertical Reel end-to-end with:
- **TTS:** `gemini` (Gemini TTS via `GEMINI_API_KEY`), `edge` (`edge-tts`, 100% free), or `auto` (Gemini with Edge fallback)
- **Subtitles:** `faster-whisper` (CPU `int8`) → `captions.srt` + `captions.json`
- **Visuals:** **HyperFrames** (`hyperframes_template/index.html` + GSAP paused timeline)
- **Audio Mix & Export:** **FFmpeg** (ducked BGM + procedural SFX + `-14 LUFS` loudnorm → H.264/AAC MP4)

## Install Dependencies
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg fonts-noto-core fonts-dejavu-core libraqm-dev
pip install numpy scipy faster-whisper edge-tts
```

## Quick Run (100% Free with Edge TTS)
```bash
python3 scripts/full_pipeline.py \
  --tts edge \
  --edge-voice bn-BD-PradeepNeural \
  --script "পেইড ভিডিও এডিটর লাগবে না! একটা ফ্রি গিটহাব রেপো আর জেমিনি দিয়ে নিজেই অটোমেটিক রিল বানান।" \
  --out output/final_reel.mp4
```

## Run with Gemini TTS + Custom BGM
```bash
export GEMINI_API_KEY="your-key-here"
python3 scripts/full_pipeline.py \
  --tts auto \
  --gemini-voice Puck \
  --bgm assets/bgm.mp3 \
  --title "FREE GITHUB + GEMINI REEL" \
  --cta 'COMMENT "SETUP"' \
  --out output/final_reel.mp4
```
