# Video Reader

A local video workspace for playback, FFmpeg-based video details and thumbnails, Whisper transcription, captioned MP4 export with HyperFrames, and stock-video search/import from Pixabay and Coverr.

## Requirements

- Node.js 20 or later
- FFmpeg and FFprobe on `PATH`
- faster-whisper or OpenAI Whisper CLI (`whisper`) for transcription
- Gemini TTS API for voice-over MP3
- HyperFrames CLI (`hyperframes`) on `PATH` for MP4 export

Install FFmpeg using your operating system's package manager. Install faster-whisper in a project virtual environment, and install HyperFrames globally (HyperFrames requires Node.js 22.19 or later):

```sh
python3 -m venv .venv
.venv/bin/pip install -U faster-whisper
npm install --global hyperframes
```

The app prefers `.venv/bin/whisper` when the OpenAI CLI is installed; otherwise it uses faster-whisper on CPU with int8. The first transcription downloads the selected model; model files and uploaded videos remain local.

### Stock media APIs

Pixabay search requires an API key from [Pixabay's API page](https://pixabay.com/api/docs/). Coverr can use its free API tier without a key; set `COVERR_API_KEY` if you have one. Configure keys in the server environment, never in browser code. Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey):

```sh
export PIXABAY_API_KEY="your-pixabay-key"
export COVERR_API_KEY="your-coverr-key" # optional
export GEMINI_API_KEY="your-gemini-key"
npm start
```

Search results can be downloaded into the local video library and used for playback, transcription, and HyperFrames export. Follow the providers' current usage terms: [Pixabay license](https://pixabay.com/service/license/) and [Coverr license](https://coverr.co/license).

The voice-over panel uses Gemini TTS to generate a downloadable MP3 from the saved transcript or edited text. The selected text is sent to Google's Gemini API.

## Daily test reports

GitHub Actions runs `npm test` against `main` on every push, daily at 00:00 UTC, and on manual dispatch from the Actions tab. The workflow installs FFmpeg for the upload/thumbnail integration test. If tests fail, it opens one `Daily test failure` issue and avoids creating another while that issue remains open.

To enable AI summaries, add `GEMINI_API_KEY` as a repository Actions secret. A separate, read-only job runs Gemini CLI 0.74.1 on the captured test output; it does not receive the issue-writing token or repository checkout. Test reporting and failure issues still work if the secret is missing or Gemini is unavailable.

## Run

```sh
npm start
```

Open <http://127.0.0.1:3000>. Select or drop a video to upload it, or search Coverr/Pixabay and add stock clips. Play videos in the reader, review FFmpeg metadata and generated thumbnails, transcribe with Whisper, or create a captioned HyperFrames export.

Uploads, transcripts, HyperFrames projects, and rendered videos are kept under `data/`. Do not expose this development server to the public internet: it intentionally has no authentication. To use a different address, set `HOST` and `PORT` before starting the server.

## One-click AI Reel render (Gemini + Whisper + FFmpeg)

1. In GitHub, open **Settings → Secrets and variables → Actions** and add a repository secret named `GEMINI_API_KEY` (Google AI Studio API key). Never paste the key into a source file.
2. Open **Actions → Render AI Reel → Run workflow**.
3. Choose duration, badge, CTA, Gemini voice, and Whisper model, then start the run.
4. Download the `ai-reel-final` artifact. It contains the final MP4, generated WAV voiceover, and Whisper SRT subtitles.

The workflow uses the seven paragraphs in `assets/voiceover.txt`. Keep exactly seven paragraphs (one blank line between scenes) when editing the narration. Gemini TTS generates each scene with the selected voice; faster-whisper transcribes the generated voice; FFmpeg mixes narration with the existing sound bed and burns subtitles into the final 1080×1920 video. HyperFrames remains available in the local app export workflow; the GitHub Actions renderer currently uses the repository's Python/FFmpeg animation renderer.
