# Installed Skills

This directory stores reusable AI agent skills synced with the `ffm-video-render-` pipeline.

## Included Skills

- **`skills/video-studio/SKILL.md`** — Unified end-to-end video production skill covering:
  - HyperFrames + Remotion-style UI motion graphics & GSAP timelines
  - Stock video-only B-roll sourcing via **Pixabay** (`PIXABAY_API_KEY`) and **Coverr** (`COVERR_API_KEY`)
  - **Gemini API** (`GEMINI_API_KEY`) integration for script generation & Bangla (`bn-BD`) / English (`en-US`) TTS voiceover
  - Safe Bengali/English Whisper captions (`--language bn`, `Noto Sans Bengali`)
  - Audible ducked BGM (`0.18-0.24`), synced SFX cues, and FFmpeg mixing (`amix=inputs=3:normalize=0,alimiter=limit=0.95`)
- **`skills/video-studio/scripts/fetch_stock_videos.sh`** — Reusable scriptable fetcher with Pixabay primary + Coverr fallback and FFmpeg normalization.

## Security Note

Do **not** commit raw API keys or `.env.local`. Set `GEMINI_API_KEY`, `PIXABAY_API_KEY`, and `COVERR_API_KEY` via environment variables or GitHub Actions secrets.
