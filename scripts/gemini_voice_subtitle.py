#!/usr/bin/env python3
"""Generate Gemini TTS, Whisper subtitles, and mux them into the rendered reel."""

import base64
import json
import os
import subprocess
import time
import wave
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
WORK = ROOT / "work_reel"
SCRIPT_PATH = Path(os.getenv("VOICEOVER_SCRIPT", str(ROOT / "assets" / "voiceover.txt")))
MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
VOICE = os.getenv("GEMINI_TTS_VOICE", "Achernar")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "bn")
EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "bn-BD-NabanitaNeural")
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "auto").lower()
GEMINI_REQUEST_GAP = max(0, int(os.getenv("GEMINI_REQUEST_GAP_SECONDS", "21")))
LAST_GEMINI_REQUEST = 0.0
BASE_VIDEO = OUT / "hyperframes_render.mp4"
VOICE_WAV = OUT / "voiceover.wav"
SRT = OUT / "captions.srt"
FINAL_VIDEO = OUT / "ai_reel_final.mp4"


def run(cmd):
    subprocess.run(cmd, check=True)


def timestamp(seconds):
    ms = max(0, int(round(seconds * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def extract_wav(audio_bytes):
    work = WORK / "tts_parts"
    work.mkdir(parents=True, exist_ok=True)
    path = work / f"scene_{len(list(work.glob('scene_*.wav'))) + 1:02}.wav"
    if audio_bytes[:4] == b"RIFF":
        path.write_bytes(audio_bytes)
    else:
        # Gemini may return headerless 24 kHz, signed 16-bit mono PCM.
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(audio_bytes)
    with wave.open(str(path), "rb") as wf:
        if wf.getnframes() == 0:
            raise RuntimeError("Gemini returned an empty audio segment.")
    return path


def generate_scene(text, index, api_key):
    global LAST_GEMINI_REQUEST
    wait_for = GEMINI_REQUEST_GAP - (time.monotonic() - LAST_GEMINI_REQUEST)
    if LAST_GEMINI_REQUEST and wait_for > 0:
        print(f"Gemini request pacing: waiting {wait_for:.1f}s before scene {index}")
        time.sleep(wait_for)
    style = (
        "Read the following script as one female narrator. Soft intimate whisper, "
        "warm smiling and friendly, natural conversational Banglish, clear English "
        "technical terms, gentle pacing and short natural pauses. Sound human, not "
        "robotic. Do not sing. Speak only the script; do not add words."
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": style + "\n\n" + text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}
            },
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    LAST_GEMINI_REQUEST = time.monotonic()
    try:
        with urlopen(req, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini TTS HTTP {exc.code}: {detail[:1200]}") from exc
    except URLError as exc:
        raise RuntimeError(f"Gemini TTS network error: {exc}") from exc

    candidates = result.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini TTS returned no candidates: " + json.dumps(result)[:1200])
    candidate = candidates[0]
    if candidate.get("finishReason") not in (None, "STOP"):
        raise RuntimeError(f"Gemini TTS stopped unexpectedly: {candidate.get('finishReason')}")
    parts = candidate.get("content", {}).get("parts", [])
    audio_part = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
    if not audio_part or not audio_part.get("data"):
        raise RuntimeError("Gemini TTS response did not contain audio data.")
    audio_bytes = base64.b64decode(audio_part["data"])
    path = extract_wav(audio_bytes)
    print(f"Generated scene {index}: {path} ({audio_part.get('mimeType', 'audio')})")
    return path


def generate_edge_scene(text, index):
    """Generate a scene with Microsoft's free Edge Neural TTS endpoint."""
    work = WORK / "edge_parts"
    work.mkdir(parents=True, exist_ok=True)
    mp3_path = work / f"scene_{index:02}.mp3"
    wav_path = work / f"scene_{index:02}.wav"
    run(["python", "-m", "edge_tts", "--voice", EDGE_TTS_VOICE, "--text", text, "--write-media", str(mp3_path)])
    run(["ffmpeg", "-y", "-i", str(mp3_path), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(wav_path)])
    with wave.open(str(wav_path), "rb") as wf:
        if wf.getnframes() == 0:
            raise RuntimeError(f"Edge TTS returned an empty audio segment for scene {index}.")
    print(f"Generated scene {index} with Edge TTS ({EDGE_TTS_VOICE}): {wav_path}")
    return wav_path


def generate_voiceover(scenes):
    """Prefer Gemini; if any Gemini scene fails, regenerate all scenes with Edge TTS."""
    api_key = os.getenv("GEMINI_API_KEY")
    if TTS_PROVIDER not in ("auto", "gemini", "edge"):
        raise SystemExit("TTS_PROVIDER must be one of: auto, gemini, edge.")
    if TTS_PROVIDER == "edge":
        print("TTS_PROVIDER=edge: using Edge TTS for all scenes.")
        return [generate_edge_scene(scene, i + 1) for i, scene in enumerate(scenes)]
    if not api_key:
        if TTS_PROVIDER == "gemini":
            raise SystemExit("TTS_PROVIDER=gemini but GEMINI_API_KEY is missing.")
        print("GEMINI_API_KEY is missing; using Edge TTS fallback for all scenes.")
        return [generate_edge_scene(scene, i + 1) for i, scene in enumerate(scenes)]
    try:
        return [generate_scene(scene, i + 1, api_key) for i, scene in enumerate(scenes)]
    except Exception as exc:
        if TTS_PROVIDER == "gemini":
            raise
        print(f"Gemini TTS failed ({exc}). Switching the complete voiceover to Edge TTS.")
        return [generate_edge_scene(scene, i + 1) for i, scene in enumerate(scenes)]


def combine_wavs(paths, destination):
    with wave.open(str(paths[0]), "rb") as first:
        params = first.getparams()
        frames = [first.readframes(first.getnframes())]
    for path in paths[1:]:
        with wave.open(str(path), "rb") as wf:
            if (wf.getnchannels(), wf.getsampwidth(), wf.getframerate()) != (
                params.nchannels, params.sampwidth, params.framerate
            ):
                raise RuntimeError("Gemini returned audio segments with incompatible WAV formats.")
            frames.append(b"\x00" * int(params.framerate * params.nchannels * params.sampwidth * 0.28))
            frames.append(wf.readframes(wf.getnframes()))
    with wave.open(str(destination), "wb") as out:
        out.setparams(params)
        out.writeframes(b"".join(frames))


def make_subtitles(audio_path):
    model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        str(audio_path), language=WHISPER_LANGUAGE, beam_size=5, vad_filter=True
    )
    rows = []
    for segment in segments:
        text = segment.text.strip()
        if text:
            rows.append((segment.start, segment.end, text))
    if not rows:
        raise RuntimeError("Whisper did not produce any subtitle segments.")
    with SRT.open("w", encoding="utf-8") as out:
        for i, (start, end, text) in enumerate(rows, 1):
            out.write(f"{i}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n\n")
    print(f"Whisper detected language={info.language}; subtitle segments={len(rows)}")


def mux_final():
    subtitle_filter = (
        "subtitles=output/captions.srt:"
        "force_style='FontName=Noto Sans Bengali,FontSize=18,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,"
        "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=235'"
    )
    run([
        "ffmpeg", "-y", "-i", str(BASE_VIDEO), "-i", str(VOICE_WAV),
        "-filter_complex", "[0:a]volume=0.20[bed];[1:a]volume=1.0[voice];"
                           "[bed][voice]amix=inputs=2:duration=first:dropout_transition=2[a]",
        "-vf", subtitle_filter,
        "-map", "0:v:0", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", "-shortest", str(FINAL_VIDEO),
    ])
    if not FINAL_VIDEO.exists() or FINAL_VIDEO.stat().st_size < 100_000:
        raise RuntimeError("Final MP4 was not created or is unexpectedly small.")
    print(f"FINAL_VIDEO={FINAL_VIDEO}")


def main():
    if not SCRIPT_PATH.exists():
        raise SystemExit(f"Voiceover script not found: {SCRIPT_PATH}")
    if not BASE_VIDEO.exists():
        raise SystemExit(f"HyperFrames render missing: {BASE_VIDEO}. Run the HyperFrames composition render step first.")

    scenes = [part.strip() for part in SCRIPT_PATH.read_text(encoding="utf-8").split("\n\n") if part.strip()]
    if len(scenes) != 7:
        raise SystemExit(f"Expected exactly 7 scene paragraphs in {SCRIPT_PATH}; found {len(scenes)}.")
    OUT.mkdir(exist_ok=True)
    WORK.mkdir(exist_ok=True)
    parts = generate_voiceover(scenes)
    combine_wavs(parts, VOICE_WAV)
    make_subtitles(VOICE_WAV)
    mux_final()


if __name__ == "__main__":
    main()
