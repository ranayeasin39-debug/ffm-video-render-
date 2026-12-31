#!/usr/bin/env bash
set -euo pipefail

# Fetch HD stock video clips from Pixabay (primary) or Coverr (fallback)
# and normalize them with FFmpeg for HyperFrames / vertical or horizontal video.
#
# Required env vars (never hardcode keys):
#   PIXABAY_API_KEY  - primary stock video source
#   COVERR_API_KEY   - optional fallback stock video source
#
# Usage:
#   ORIENTATION=vertical DURATION=5 ./fetch_stock_videos.sh "tropical beach" assets/video/01-hero.mp4

QUERY="${1:?Usage: $0 <search-query> <output.mp4>}"
OUTPUT="${2:?Usage: $0 <search-query> <output.mp4>}"
ORIENTATION="${ORIENTATION:-vertical}"
DURATION="${DURATION:-5}"
RAW_TMP="$(mktemp /tmp/stock_raw_XXXXXX.mp4)"
trap 'rm -f "$RAW_TMP"' EXIT

if [[ "$ORIENTATION" == "vertical" ]]; then
  WIDTH=1080
  HEIGHT=1920
else
  WIDTH=1920
  HEIGHT=1080
fi

mkdir -p "$(dirname "$OUTPUT")"

VIDEO_URL=""

if [[ -n "${PIXABAY_API_KEY:-}" ]]; then
  ENCODED_QUERY="$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$QUERY")"
  RESPONSE="$(curl -fsSL "https://pixabay.com/api/videos/?key=${PIXABAY_API_KEY}&q=${ENCODED_QUERY}&orientation=${ORIENTATION}&per_page=5" || true)"
  if [[ -n "$RESPONSE" ]]; then
    VIDEO_URL="$(python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
hits = data.get("hits", [])
for h in hits:
    vids = h.get("videos", {})
    for q in ("large", "medium", "small"):
        u = vids.get(q, {}).get("url")
        if u:
            print(u)
            raise SystemExit(0)
' <<< "$RESPONSE" || true)"
  fi
fi

if [[ -z "$VIDEO_URL" && -n "${COVERR_API_KEY:-}" ]]; then
  ENCODED_QUERY="$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$QUERY")"
  RESPONSE="$(curl -fsSL -H "Authorization: Bearer ${COVERR_API_KEY}" "https://api.coverr.co/videos?query=${ENCODED_QUERY}&page_size=5" || true)"
  if [[ -n "$RESPONSE" ]]; then
    VIDEO_URL="$(python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
hits = data.get("hits", [])
for h in hits:
    urls = h.get("urls", {})
    u = urls.get("mp4_download") or urls.get("mp4") or h.get("playback_url")
    if u:
        print(u)
        raise SystemExit(0)
' <<< "$RESPONSE" || true)"
  fi
fi

if [[ -z "$VIDEO_URL" ]]; then
  echo "No stock video found. Set PIXABAY_API_KEY or COVERR_API_KEY and retry." >&2
  exit 1
fi

curl -fsSL "$VIDEO_URL" -o "$RAW_TMP"

ffmpeg -y -i "$RAW_TMP" -t "$DURATION" \
  -vf "scale=${WIDTH}:${HEIGHT}:force_original_aspect_ratio=increase,crop=${WIDTH}:${HEIGHT},fps=30" \
  -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart \
  "$OUTPUT"

echo "Saved normalized stock clip to: $OUTPUT"
