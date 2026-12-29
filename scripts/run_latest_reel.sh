#!/usr/bin/env bash
set -euo pipefail

SCRIPT_TEXT="$(cat scripts/latest_reel_script.txt)"

python3 scripts/full_pipeline.py \
  --tts "${TTS_MODE:-auto}" \
  --gemini-voice "${GEMINI_VOICE:-Puck}" \
  --edge-voice "${EDGE_VOICE:-bn-BD-PradeepNeural}" \
  --title "${REEL_TITLE:-FREE AI REEL PIPELINE}" \
  --cta "${REEL_CTA:-COMMENT \"SETUP\"}" \
  --script "${SCRIPT_TEXT}" \
  --out "${OUT_MP4:-output/final_reel.mp4}"
