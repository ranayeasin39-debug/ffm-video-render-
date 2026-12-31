---
name: video-studio
description: End-to-end video production pipeline combining HyperFrames, Remotion-style UI motion graphics, kinetic text templates, GSAP animations, stock video B-roll sourcing (Pixabay/Coverr, strictly video only and no still photos), Gemini API script/TTS integration, Bangla and English voiceover (TTS), Whisper captions, FFmpeg media processing, BGM ducking, and timestamped SFX cues. Use when the user asks to plan, script, build, animate, voice, caption, mix, or render a full promo, explainer, travel, launch, or short-form video using HyperFrames, Remotion visuals, FFmpeg, Whisper, stock footage, Gemini API, Bangla voiceover, BGM, or SFX.
---
# Video Studio

Build complete, deterministic HTML-to-video and FFmpeg-rendered productions using HyperFrames, Remotion-style UI visuals, Pixabay/Coverr stock video footage, Gemini API script generation & TTS, Bangla or English voiceover, Whisper captions, BGM, and synced SFX cues.

## When to Use

- Create promos, explainers, launch films, travel packages, or vertical Reels/Shorts/TikTok clips.
- Turn a topic into a timed script, beat sheet, stock video search plan, BGM plan, and timestamped SFX cue sheet.
- Generate scripts and expressive voiceover narration using the **Gemini API (`GEMINI_API_KEY`)** in **Bangla (`bn-BD`) or English (`en-US`)** with clean fallback handling.
- Source HD stock video B-roll via **Pixabay (`PIXABAY_API_KEY`)** and **Coverr (`COVERR_API_KEY`)** (strictly video only).
- Build Remotion-style animated UI cards, lower thirds, badges, KPI counters, and kinetic text templates inside HyperFrames.
- Transcribe voiceovers with Whisper (or safe Bengali/English subtitle generation) and mix VO, ducked BGM, and SFX with FFmpeg.

## Environment Variables (Server-Side Only)

Configure these in `.env.local` or your CI/GitHub Actions secrets — never hardcode API keys in client code or commit `.env.local`:

```env
GEMINI_API_KEY=your_gemini_api_key
PIXABAY_API_KEY=your_pixabay_api_key
COVERR_API_KEY=your_coverr_api_key
```

### Repo Integration (`ffm-video-render-`)

- `scripts/ai_reel_pipeline.py` — End-to-end reel pipeline: Topic -> Script (Gemini / `latest_reel.json`) -> Gemini TTS voiceover (`edge-tts` fallback) -> safe Bengali/English subtitles -> Pixabay + Coverr HD stock video -> HyperFrames/Playwright + GSAP layered visuals -> BGM + SFX FFmpeg mix -> `1080x1920` H.264/AAC MP4.
- `scripts/full_pipeline.py` — Multi-beat pipeline reading `GEMINI_API_KEY`, `PIXABAY_API_KEY`, and `COVERR_API_KEY`.
- `scripts/gemini_voice_subtitle.py` — Gemini voiceover and subtitle generation utility.
- `src/app/api/generate/route.ts` — Server-side Next.js API route keeping Gemini, Pixabay, and Coverr requests strictly off the client.
- `src/server.mjs` — Stock video search endpoint supporting `pixabay` and `coverr` plus supported Gemini voices.

## Visual Rules (Stock Video First & Scriptable Fallback)

- **Default: Stock video only, no still photos:** Use `<video class="clip">` footage or animated motion graphics (GSAP, SVG, Canvas, Lottie, CSS) for every scene. Do not insert raw static `<img>` photos.
- **Scriptable footage pipeline:** Always generate a reusable script (for example `skills/video-studio/scripts/fetch_stock_videos.sh`) that reads `PIXABAY_API_KEY` (with `COVERR_API_KEY` fallback), queries matching orientation (`horizontal` for `1920x1080` or `vertical` for `1080x1920`), downloads MP4 clips into `assets/video/`, and normalizes them with FFmpeg.
- **Offline fallback:** If outbound internet is unavailable and the user asks to render a playable video immediately, generate animated motion backgrounds and clearly note that real stock clips can be swapped in via the script.
- **Deterministic timing:** Drive every HyperFrames animation with a single paused GSAP timeline registered on `window.__timelines["<composition-id>"]`. Avoid `Date.now()`, unseeded `Math.random()`, `repeat: -1`, timers, and media `.play()`/`.pause()` calls.
- **Safe areas:** Keep primary graphics inside the 90% action-safe area and text/captions inside the 80% title-safe area.

## Gemini API (Script & Voiceover) Rules

- **Server-side only:** Always read `process.env.GEMINI_API_KEY` / `os.environ.get("GEMINI_API_KEY")` on the server or in scripts — never expose keys to browser code.
- **Language & Script:** When Bangla voiceover is requested, write natural, conversational Bangla script in Bengali Unicode script (avoid awkward literal translation) and synthesize with `language_code: "bn-BD"` via Gemini TTS (with `edge-tts` fallback or user-provided VO audio).
- **Duration sync:** Measure the actual VO duration with `ffprobe` and set the final video duration to `VO_DURATION + 1.0s to 1.8s` outro hold so narration never cuts off.
- **Bangla font support:** Use `Noto Sans Bengali` (or local Bangla TTF via `@font-face` in HyperFrames / font path in FFmpeg/PIL) whenever rendering on-screen Bangla headlines or captions so conjuncts and glyphs display cleanly.
- **Loudness target:** Normalize VO to `-15` to `-16 LUFS` before mixing with BGM and SFX.

## End-to-End Pipeline

1. **Plan Script & Beat Sheet (`SCRIPT.md`):**
   - Generate via Gemini API (`GEMINI_API_KEY`) or draft manually.
   - Break the video into timed scenes starting with a dedicated Title Hero (2-5s) and ending with an Outro CTA (4-6s).
   - List for every scene: timestamp range, voiceover line (Bangla or English), on-screen copy, stock video search keyword (Pixabay/Coverr), UI template type, BGM mood/ducking note, and exact SFX cues.

2. **Source Stock Video Footage (Pixabay + Coverr):**
   - Match orientation to canvas: `horizontal` for `1920x1080` (16:9) or `vertical` for `1080x1920` (9:16).
   - Primary API: Pixabay (`https://pixabay.com/api/videos/?key=$PIXABAY_API_KEY&q=<keyword>&orientation=<orientation>`).
   - Secondary fallback: Coverr (`COVERR_API_KEY`, deduplicated MP4 URLs from `mp4_download` / `mp4` / `playback_url`).
   - Normalize every clip with FFmpeg before rendering:

```bash
ffmpeg -y -i raw_clip.mp4 -t 5 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30" \
  -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart assets/video/01-hero.mp4
```

3. **Prepare Voiceover (Gemini TTS / Bangla / English) & Captions:**
   - Extract clean 16 kHz mono WAV audio for Whisper:

```bash
ffmpeg -y -i voiceover_raw.wav -vn -ac 1 -ar 16000 -c:a pcm_s16le assets/audio/vo_16k.wav
```

   - Transcribe word or segment timestamps with Whisper (for Bangla pass `--language bn`) — always validate output so garbled/wrong-script captions are never burned in:

```bash
whisper assets/audio/vo_16k.wav --model small --language bn --output_format json --word_timestamps True --output_dir assets/audio
```

   - Normalize final voiceover loudness:

```bash
ffmpeg -y -i voiceover_raw.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11" -ar 48000 assets/audio/voiceover.wav
```

4. **Prepare Audible, Ducked BGM & Timestamped SFX:**
   - Place BGM in `assets/audio/bgm.mp3` (loop or trim to match total duration, `0.8-1.0s` fade-in, `2.0s` fade-out). Keep clearly audible under narration (`volume=0.18-0.24`, about `-14 dB` to `-18 dB` relative to VO).
   - Store SFX under `assets/audio/sfx/` and sync cues to GSAP transitions and reveals:
     - `riser.mp3` leading into the Title Hero or major cut
     - `impact.mp3` on bold headline reveals or key numbers
     - `whoosh.mp3` on scene cuts and sliding UI cards
     - `pop.mp3` / `click.mp3` on badges, bullets, stats, or callouts
     - `chime.mp3` on takeaways or Outro CTA
   - Give every `<audio>` tag a unique `id` (`vo-main`, `bgm-main`, `sfx-whoosh-1`, `sfx-pop-1`) so HyperFrames includes every layer in the mix.
   - Mix VO + BGM + SFX in FFmpeg with `amix=inputs=3:normalize=0,alimiter=limit=0.95` so VO loudness is never diluted by `amix`.

5. **Build HyperFrames Project & Remotion-Style UI Templates:**
   - Keep `index.html` as the root composition mounting one sub-composition per scene from `compositions/`.
   - Give every timed element `class="clip"`, `data-start`, and `data-duration` in seconds. Never tween `display`, `visibility`, or `autoAlpha` directly on a `.clip`; animate child elements instead.
   - Reusable templates:
     - **Title Hero (`compositions/title-hero.html`):** Centered kicker pill, bold display headline, subtitle, animated accent bar, over dimmed stock `<video>` scrim (`rgba(5,9,18,0.45-0.65)`).
     - **Lower-Third / Feature Card:** Glassmorphic rounded card (`backdrop-filter: blur(12px)`, subtle hairline border) sliding in from left/right with uppercase badge, title, and metadata line.
     - **KPI / Stat Callout:** Oversized numeric counter animated cleanly with GSAP plus compact label and accent pill.
     - **Kinetic Caption Bar:** High-contrast bottom-center subtitle group inside the 80% title-safe area, timed to Whisper segments or safe script timing.
     - **Outro CTA:** Urgency badge, summary headline, value proposition line, and glowing pill button entering with `back.out(1.7)`.

6. **Validate, Preview & Render:**
   - Run `npx hyperframes lint`, `npx hyperframes check --json`, and `npx hyperframes snapshot --review`.
   - Render final MP4 (`npx hyperframes render --quality delivery -o out.mp4`) and verify resolution, duration, file size, and audio stream with `ffprobe`:

```bash
ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_name,codec_type,width,height,r_frame_rate -of default=noprint_wrappers=1 out.mp4
```

## Animation Choreography Defaults

- **Entrances:** `power3.out` or `power4.out` (`0.45s-0.7s`) with subtle `20px-60px` translate and opacity fade.
- **Badges & CTAs:** `back.out(1.6-1.7)` (`0.4s-0.55s`) for tactile pop synced with `pop.mp3` or `chime.mp3`.
- **Exits:** `power2.in` (`0.35s-0.45s`) timed `0.15s-0.25s` before the scene ends so frames never clip mid-motion.
- **Staggers:** Offset kicker, headline, subtitle, and accent elements by `0.12s-0.25s` for clean visual hierarchy.

## Gotchas

- Never commit `.env.local` or hardcode `GEMINI_API_KEY`, `PIXABAY_API_KEY`, or `COVERR_API_KEY`.
- Always verify local files exist inside `assets/video/` and `assets/audio/` before rendering.
- Always pass `normalize=0` to FFmpeg `amix` followed by `alimiter` when mixing VO, BGM, and SFX so VO and BGM stay punchy instead of getting cut to 1/3 volume.
- Mute raw stock video clips (`-an` in FFmpeg and `muted` on `<video>`) unless ambient audio is explicitly requested.
- Avoid CSS `transform` on elements already animated by GSAP.
