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

## Run

```sh
npm start
```

Open <http://127.0.0.1:3000>. Select or drop a video to upload it, or search Coverr/Pixabay and add stock clips. Play videos in the reader, review FFmpeg metadata and generated thumbnails, transcribe with Whisper, or create a captioned HyperFrames export.

Uploads, transcripts, HyperFrames projects, and rendered videos are kept under `data/`. Do not expose this development server to the public internet: it intentionally has no authentication. To use a different address, set `HOST` and `PORT` before starting the server.