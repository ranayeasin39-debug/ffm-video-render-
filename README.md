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

## One-click AI Reel render (HyperFrames + Gemini/Edge TTS + Whisper + FFmpeg)

The GitHub Actions render now has a HyperFrames stage. The Python/FFmpeg script creates the animated scene source; HyperFrames then renders that 9:16 composition to MP4, and the voice/subtitle stage adds narration, Whisper captions, and final audio mixing. This means HyperFrames is actively used in CI, while the Python renderer remains the scene-source generator.

### Run it manually
1. For Gemini-first mode, add a repository secret named `GEMINI_API_KEY` under **Settings → Secrets and variables → Actions**. The secret is optional if you choose Edge-only mode.
2. Open **Actions → Render AI Reel → Run workflow**.
3. Choose duration, badge, CTA, Gemini voice, Whisper model, and **TTS provider**:
   - `auto`: try Gemini first; if any Gemini scene fails (including quota/rate limit), regenerate the complete narration with Edge TTS so the reel uses one consistent voice.
   - `gemini`: require Gemini; stop if it fails.
   - `edge`: use Edge TTS only; no Gemini API key is needed.
4. Download the `ai-reel-final` artifact. It contains the final MP4, HyperFrames-rendered base MP4, generated WAV voiceover, and Whisper SRT subtitles.

### Trigger from ChatGPT, Gemini, Claude, or another agent

**One-comment method (easiest):**
1. Connect the AI assistant to this GitHub repository with permission to create issue comments.
2. Open the [AI Reel Render Control issue](https://github.com/ranayeasin39-debug/ffm-video-render-/issues/3).
3. Ask ChatGPT, Gemini, or Claude to post this exact comment:

`/render-ai-reel`

The workflow starts only when a newly created issue comment exactly matches that command and the commenter is a repository owner, member, or collaborator. Pull-request comments and comments from other users are ignored. The AI connection must act as an authorized repository collaborator; read-only connections cannot start a render.

**Custom settings:** use **Actions → Render AI Reel → Run workflow** to select duration, badge, CTA, Gemini voice, TTS provider, and Whisper model. Alternatively, call the `repository_dispatch` endpoint below with a user-authorized GitHub token. The workflow is also reusable through `workflow_call`.



```http
POST https://api.github.com/repos/ranayeasin39-debug/ffm-video-render-/dispatches
Accept: application/vnd.github+json
Authorization: Bearer YOUR_GITHUB_TOKEN
X-GitHub-Api-Version: 2022-11-28
Content-Type: application/json

{
  "event_type": "render-ai-reel",
  "client_payload": {
    "duration_seconds": "55",
    "badge_text": "GITHUB + GEMINI AI REEL",
    "cta_text": "COMMENT REPO",
    "tts_provider": "auto",
    "gemini_voice": "Achernar",
    "whisper_model": "base"
  }
}
```

Use a fine-grained GitHub token restricted to this repository with **Contents: Read and write** permission for `repository_dispatch`. For the one-comment method, the connected GitHub app/user needs permission to create issue comments (typically **Issues: Read and write**). Keep tokens in the AI service's secure connection/secret store; never paste them into prompts, source files, or chat messages. ChatGPT, Gemini, and Claude do not gain permission automatically: each needs an authorized GitHub connection or secure action/tool. The workflow itself does not store or expose the token.

The workflow uses the seven paragraphs in `assets/voiceover.txt`. Keep exactly seven paragraphs (one blank line between scenes) when editing the narration. Gemini requests are spaced by 21 seconds to reduce free-tier rate-limit errors. Edge fallback uses the `bn-BD-NabanitaNeural` voice by default; set `EDGE_TTS_VOICE` to another supported Edge voice if desired. Edge TTS is an unofficial client of Microsoft's online speech service, so availability and usage limits may change. Faster-whisper transcribes the selected voice; FFmpeg mixes narration with the existing sound bed and burns subtitles into the final 1080×1920 video.

HyperFrames CLI requires Node.js 22.19 or newer and FFmpeg. The workflow pins HyperFrames 0.10.80 and provisions its browser before rendering. See the [HyperFrames CLI documentation](https://github.com/heygen-com/hyperframes/blob/main/docs/packages/cli.mdx).
