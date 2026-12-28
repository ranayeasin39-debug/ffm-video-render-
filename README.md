# Video Reader

A local video workspace for playback, FFmpeg-based video details and thumbnails, Whisper transcription, and captioned MP4 export with HyperFrames.

## Requirements

- Node.js 20 or later
- FFmpeg and FFprobe on `PATH`
- OpenAI Whisper CLI (`whisper`) on `PATH`
- HyperFrames CLI (`hyperframes`) on `PATH` for MP4 export

Install FFmpeg using your operating system's package manager. Install the Whisper CLI with `pip install -U openai-whisper`, and install HyperFrames with `npm install --global hyperframes`. HyperFrames also needs FFmpeg. The first Whisper run downloads the selected model; model files and uploaded videos remain local.

## Run

```sh
npm start
```

Open <http://127.0.0.1:3000>. Select or drop a video to upload it, play it in the reader, review FFmpeg metadata and a generated thumbnail, then transcribe it or create a captioned HyperFrames export. Choose a different Whisper model when you need faster processing or more accurate transcription.

Uploads, transcripts, HyperFrames projects, and rendered videos are kept under `data/`. Do not expose this development server to the public internet: it intentionally has no authentication. To use a different address, set `HOST` and `PORT` before starting the server.