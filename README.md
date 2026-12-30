# AI Motion-Graphics & Short Video Studio

Production-ready automated video generator built with **Next.js (App Router, TypeScript, Tailwind CSS)**, **Remotion (`@remotion/player`)**, **Google Gemini API (`@google/genai`)**, and **Pixabay / Coverr** stock videos.

## Features
- **Zero Static Images**: Uses `<OffthreadVideo>` MP4 backgrounds or animated dark tech-grid/radial-glow canvases with glassmorphic UI components.
- **Smart Topic-Based Stock Video + Fallback**: Gemini selects `useStockVideo` per scene -> Pixabay Videos API -> Coverr API -> Animated Canvas.
- **Scriptable UI Visual Cards**: `hero-title`, `stat-card`, `bar-chart`, and `feature-cards` built with Remotion spring animations and inline SVGs.
- **4 Dynamic Text Styles**: `gradient-glow`, `word-pop`, `typewriter`, and `slide-reveal` (supports English and Bengali).
- **Procedural Audio & Voiceover**: Per-scene TTS voiceover (`audioUrl`), auto-adjusted scene durations, synthesized base64 WAV SFX (`whoosh`, `pop`, `chime`), and ambient BGM loop (`volume={0.12}`).

## Tech Stack
- Next.js 15 (App Router) & React 19
- TypeScript & Tailwind CSS v4
- Remotion & `@remotion/player`
- Google Gemini API (`@google/genai`, `gemini-2.5-flash`)
- Pixabay Videos API / Coverr API (optional)

## Quick Start

1. **Install dependencies:**
   ```bash
   npm install
   ```

2. **Configure environment variables:**
   Copy `.env.example` to `.env.local` and add your keys:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   PIXABAY_API_KEY=your_pixabay_api_key_here
   COVERR_API_KEY=optional_coverr_api_key_here
   ```

3. **Run the development server:**
   ```bash
   npm run dev
   ```
   Open `http://localhost:3000`, enter any topic (English or Bengali), and click **Generate Video**.

## Security Best Practices
- Never commit `.env.local` or hardcode API keys in client components (`src/app/page.tsx`).
- All Gemini, Pixabay, Coverr, and TTS requests run strictly inside server-side API route `src/app/api/generate/route.ts`.
