#!/usr/bin/env python3
"""
AI Reel Pipeline v2: Topic -> Script -> Voiceover -> Whisper Timestamps -> HyperFrames UI Motion -> FFmpeg Final MP4.

Features:
  - Generates structured multi-beat script from any topic via Gemini API (falls back to scripts/latest_reel.json)
  - Synthesizes voiceover via Gemini TTS (with automatic edge-tts fallback)
  - Extracts timed captions via faster-whisper
  - Builds deterministic 1080x1920 HTML/CSS/SVG/GSAP motion scenes across 4 templates:
      kinetic_yellow_black | cyber_neon | minimal_editorial | bold_gradient
  - Renders via HyperFrames CLI (with Playwright/Chromium deterministic frame capture fallback)
  - Mixes voiceover + synthesized subtle BGM + loudness normalization via FFmpeg
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from reel_templates import TEMPLATES, build_hyperframes_html  # noqa: E402


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, check: bool = True) -> subprocess.CompletedProcess:
    print(f"[CMD] {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=check)


def load_json_safe(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def split_sentences(text: str) -> List[str]:
    parts = [p.strip() for p in re.split(r"[।!?]+|\n+", text) if p.strip()]
    return parts if parts else [text.strip()]


def generate_script_from_topic(
    topic: str,
    language: str,
    duration_sec: int,
    fallback_json: Path,
) -> Dict[str, Any]:
    """Generate structured reel script using Gemini API if available; otherwise use fallback JSON."""
    existing = load_json_safe(fallback_json)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not topic.strip():
        print("[SCRIPT] No custom topic passed; using scripts/latest_reel.json")
        return existing

    if api_key:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            lang_name = "Bengali (natural spoken Bangla)" if language == "bn" else "English"
            word_target = int(duration_sec * 2.2)
            prompt = f"""Write a high-retention {duration_sec}-second vertical Reel script in {lang_name} about:
"{topic}"

Return ONLY valid JSON (no markdown fences) with this exact schema:
{{
  "brand": "AI REEL STUDIO",
  "cta_keyword": "AI",
  "voice_script": "Full natural narration script (~{word_target} words).",
  "beats": [
    {{
      "badge": "SHORT BADGE (1-3 words)",
      "keyword": "PUNCHY HEADLINE (2-4 words)",
      "sub": "Supporting line (4-8 words)",
      "icon": "spark|mic|doc|mail|camera|calendar|bolt|comment",
      "voice_script": "Narration sentence(s) for this beat."
    }}
  ]
}}
Make 6 to 8 punchy beats (Hook -> Main points -> Value recap -> CTA)."""
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            raw = (resp.text or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
            data = json.loads(raw)
            if isinstance(data, dict) and data.get("beats") and data.get("voice_script"):
                print(f"[SCRIPT] Generated {len(data['beats'])} beats via Gemini API.")
                return data
        except Exception as exc:
            print(f"[SCRIPT] Gemini generation failed ({exc}); using fallback.")

    if existing.get("voice_script"):
        print("[SCRIPT] Using latest_reel.json fallback script.")
        return existing

    return {
        "brand": "AI REEL STUDIO",
        "cta_keyword": "AI",
        "voice_script": f"{topic}. আজকের এই শর্ট রিলসে জানবেন গুরুত্বপূর্ণ পয়েন্টগুলো। ভিডিওটি সেভ করে রাখুন এবং কমেন্টে লিখুন AI।",
        "beats": [
            {"badge": "TOPIC", "keyword": topic[:28], "sub": "সহজ ও কার্যকর গাইড", "icon": "spark", "voice_script": topic},
            {"badge": "CTA", "keyword": "কমেন্ট করুন AI", "sub": "আরও টিপসের জন্য ফলো করুন", "icon": "comment", "voice_script": "কমেন্টে লিখুন AI।"},
        ],
    }


def ensure_beats_from_script(script_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    beats = script_data.get("beats")
    if isinstance(beats, list) and beats:
        return beats

    voice_script = str(script_data.get("voice_script", "")).strip()
    sentences = split_sentences(voice_script)
    default_badge = str(script_data.get("badge", "SMART TIPS"))
    cta_kw = str(script_data.get("cta_keyword", "AI"))
    built: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sentences):
        words = sent.split()
        kw = " ".join(words[:3]) if words else f"পয়েন্ট {idx + 1}"
        sub = " ".join(words[3:10]) if len(words) > 3 else sent
        badge = default_badge if idx == 0 else ("CTA" if idx == len(sentences) - 1 else f"টিপস {idx:02d}")
        built.append({"badge": badge, "keyword": kw, "sub": sub, "voice_script": sent})
    if not built:
        built.append({"badge": default_badge, "keyword": cta_kw, "sub": "AI Reel Pipeline v2", "voice_script": ""})
    return built


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def _edge_tts_async(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice)
    await comm.save(str(out_mp3))


def synthesize_voiceover(
    text: str,
    out_wav: Path,
    language: str,
    provider: str,
    gemini_voice: str,
    edge_voice: str,
) -> float:
    """Create normalized 48 kHz voiceover WAV using Gemini TTS or edge-tts fallback."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_raw = out_wav.with_suffix(".raw.mp3")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    synthesized = False

    if provider in ("auto", "gemini") and api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=gemini_voice)
                        )
                    ),
                ),
            )
            audio_bytes = None
            for cand in getattr(resp, "candidates", []) or []:
                for part in getattr(cand.content, "parts", []) or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        audio_bytes = inline.data
                        break
            if audio_bytes:
                pcm_path = out_wav.with_suffix(".pcm")
                pcm_path.write_bytes(audio_bytes)
                run_cmd(
                    [
                        "ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                        "-i", str(pcm_path),
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                        "-ar", "48000", "-ac", "1", str(out_wav),
                    ]
                )
                pcm_path.unlink(missing_ok=True)
                synthesized = out_wav.exists() and out_wav.stat().st_size > 1000
                print(f"[TTS] Synthesized voiceover via Gemini TTS ({gemini_voice}).")
        except Exception as exc:
            print(f"[TTS] Gemini TTS unavailable ({exc}); falling back to edge-tts.")

    if not synthesized:
        chosen_voice = edge_voice or ("bn-BD-PradeepNeural" if language == "bn" else "en-US-AndrewMultilingualNeural")
        asyncio.run(_edge_tts_async(text, chosen_voice, tmp_raw))
        run_cmd(
            [
                "ffmpeg", "-y", "-i", str(tmp_raw),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "48000", "-ac", "1", str(out_wav),
            ]
        )
        tmp_raw.unlink(missing_ok=True)
        print(f"[TTS] Synthesized voiceover via edge-tts ({chosen_voice}).")

    return probe_duration(out_wav)


def transcribe_with_whisper(wav_path: Path, language: str, model_size: str) -> List[Dict[str, Any]]:
    """Extract timed caption chunks using faster-whisper."""
    try:
        from faster_whisper import WhisperModel

        print(f"[WHISPER] Loading model '{model_size}'...")
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav_path), language=language or None, word_timestamps=True)
        captions: List[Dict[str, Any]] = []
        for seg in segments:
            words = list(seg.words or [])
            if words:
                chunk: List[str] = []
                c_start = words[0].start
                for i, w in enumerate(words):
                    chunk.append(w.word.strip())
                    if len(chunk) >= 4 or i == len(words) - 1:
                        captions.append({"start": float(c_start), "end": float(w.end), "text": " ".join(chunk)})
                        chunk = []
                        if i + 1 < len(words):
                            c_start = words[i + 1].start
            elif seg.text.strip():
                captions.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip()})
        print(f"[WHISPER] Generated {len(captions)} caption chunks.")
        return captions
    except Exception as exc:
        print(f"[WHISPER] Failed ({exc}); captions disabled for this run.")
        return []


def align_beats_to_duration(beats: List[Dict[str, Any]], total_dur: float) -> List[Dict[str, Any]]:
    weights = [max(len(str(b.get("voice_script", "")).split()), 4) for b in beats]
    w_sum = sum(weights) or len(beats)
    cursor = 0.0
    aligned: List[Dict[str, Any]] = []
    for i, b in enumerate(beats):
        dur = total_dur * (weights[i] / w_sum)
        start = cursor
        end = total_dur if i == len(beats) - 1 else cursor + dur
        aligned.append({**b, "start": start, "end": end})
        cursor = end
    return aligned


def generate_subtle_bgm(out_wav: Path, duration: float, sample_rate: int = 48000) -> None:
    """Synthesize a clean, royalty-free ambient pulse BGM WAV deterministically."""
    n_samples = int(duration * sample_rate)
    freqs = [110.0, 164.81, 220.0, 261.63]
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        buf = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            beat_idx = int(t * 2.0) % len(freqs)
            f = freqs[beat_idx]
            env = 0.55 + 0.45 * math.sin(2 * math.pi * 2.0 * t)
            fade = min(1.0, t / 0.8, max(0.0, (duration - t) / 1.2))
            val = (0.55 * math.sin(2 * math.pi * f * t) + 0.25 * math.sin(2 * math.pi * (f * 1.5) * t)) * env * fade
            sample = int(max(-1.0, min(1.0, val * 0.14)) * 32767)
            buf.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(buf))


def mix_audio(voice_wav: Path, bgm_wav: Path, out_m4a: Path) -> None:
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
            "-filter_complex",
            "[1:a]volume=0.22[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
            "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
        ]
    )


def ensure_gsap(work_dir: Path) -> str:
    local_gsap = work_dir / "gsap.min.js"
    for cand in [REPO_ROOT / "node_modules/gsap/dist/gsap.min.js", work_dir / "node_modules/gsap/dist/gsap.min.js"]:
        if cand.exists():
            shutil.copy2(cand, local_gsap)
            return "gsap.min.js"
    try:
        run_cmd(["npm", "install", "--no-audit", "--no-fund", "gsap"], cwd=work_dir)
        cand = work_dir / "node_modules/gsap/dist/gsap.min.js"
        if cand.exists():
            shutil.copy2(cand, local_gsap)
            return "gsap.min.js"
    except Exception as exc:
        print(f"[GSAP] npm install skipped ({exc}).")
    return "https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"


def render_frames_with_playwright(html_path: Path, frames_dir: Path, total_dur: float, fps: int = 30) -> int:
    from playwright.sync_api import sync_playwright

    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(math.ceil(total_dur * fps)))
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        page.wait_for_timeout(300)
        for frame_idx in range(total_frames):
            t = min(total_dur, frame_idx / fps)
            page.evaluate(f"if (window.__seekTo) window.__seekTo({t:.4f});")
            page.screenshot(path=str(frames_dir / f"frame_{frame_idx:05d}.png"), type="png")
        browser.close()
    print(f"[RENDER] Captured {total_frames} frames via Playwright.")
    return total_frames


def render_video(work_dir: Path, html_path: Path, mixed_audio: Path, out_mp4: Path, total_dur: float, fps: int = 30) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = work_dir / "visual_only.mp4"

    if shutil.which("hyperframes"):
        try:
            run_cmd(
                ["hyperframes", "render", "--output", str(raw_mp4), "--fps", str(fps), "--quality", "delivery"],
                cwd=work_dir,
            )
        except Exception as exc:
            print(f"[HYPERFRAMES] CLI render failed ({exc}); falling back to Playwright frame renderer.")

    if not raw_mp4.exists() or raw_mp4.stat().st_size < 10000:
        frames_dir = work_dir / "frames"
        render_frames_with_playwright(html_path, frames_dir, total_dur, fps=fps)
        run_cmd(
            [
                "ffmpeg", "-y", "-framerate", str(fps),
                "-i", str(frames_dir / "frame_%05d.png"),
                "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(raw_mp4),
            ]
        )

    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(raw_mp4), "-i", str(mixed_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(out_mp4),
        ]
    )
    print(f"[DONE] Final MP4 written to {out_mp4} ({out_mp4.stat().st_size / (1024 * 1024):.2f} MB)")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AI Reel Pipeline v2")
    p.add_argument("--topic", default=os.getenv("REEL_TOPIC", ""), help="Topic to generate script from")
    p.add_argument("--template", default=os.getenv("REEL_TEMPLATE", "kinetic_yellow_black"), choices=list(TEMPLATES.keys()))
    p.add_argument("--language", default=os.getenv("REEL_LANGUAGE", "bn"))
    p.add_argument("--duration", type=int, default=int(os.getenv("REEL_DURATION", "60")))
    p.add_argument("--tts-provider", default=os.getenv("TTS_PROVIDER", "auto"), choices=["auto", "gemini", "edge"])
    p.add_argument("--gemini-voice", default=os.getenv("GEMINI_VOICE", "Puck"))
    p.add_argument("--edge-voice", default=os.getenv("EDGE_VOICE", "bn-BD-PradeepNeural"))
    p.add_argument("--whisper-model", default=os.getenv("WHISPER_MODEL", "base"))
    p.add_argument("--show-captions", default=os.getenv("SHOW_CAPTIONS", "true"))
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--output", default=str(REPO_ROOT / "output/final_reel.mp4"))
    return p.parse_args()


def main() -> None:
    args = parse_args()
    work_dir = REPO_ROOT / "build_v2"
    work_dir.mkdir(parents=True, exist_ok=True)
    show_caps = str(args.show_captions).lower() in ("1", "true", "yes")

    script_data = generate_script_from_topic(
        topic=args.topic,
        language=args.language,
        duration_sec=args.duration,
        fallback_json=SCRIPT_DIR / "latest_reel.json",
    )
    voice_text = str(script_data.get("voice_script", "")).strip()
    if not voice_text:
        raise RuntimeError("No voice_script available to synthesize.")

    voice_wav = work_dir / "voiceover.wav"
    total_dur = synthesize_voiceover(
        text=voice_text,
        out_wav=voice_wav,
        language=args.language,
        provider=args.tts_provider,
        gemini_voice=args.gemini_voice,
        edge_voice=args.edge_voice,
    )

    captions = transcribe_with_whisper(voice_wav, args.language, args.whisper_model) if show_caps else []
    beats = align_beats_to_duration(ensure_beats_from_script(script_data), total_dur)

    bgm_wav = work_dir / "bgm.wav"
    mixed_m4a = work_dir / "mixed_audio.m4a"
    generate_subtle_bgm(bgm_wav, total_dur)
    mix_audio(voice_wav, bgm_wav, mixed_m4a)

    gsap_src = ensure_gsap(work_dir)
    html_doc = build_hyperframes_html(
        beats=beats,
        captions=captions,
        total_duration=total_dur,
        template_style=args.template,
        brand=str(script_data.get("brand", "AI REEL STUDIO")),
        cta_keyword=str(script_data.get("cta_keyword", "AI")),
        show_captions=show_caps,
        gsap_src=gsap_src,
    )
    html_path = work_dir / "index.html"
    html_path.write_text(html_doc, encoding="utf-8")

    render_video(work_dir, html_path, mixed_m4a, Path(args.output), total_dur, fps=args.fps)


if __name__ == "__main__":
    main()
