#!/usr/bin/env python3
"""
AI Reel Pipeline v3:
  Topic -> Script (Gemini / latest_reel.json)
        -> Natural Voiceover (Gemini TTS with expressive prompt / edge-tts tuned fallback)
        -> Safe Bengali/English Subtitles (NEVER emits Arabic/garbled Whisper output!)
        -> Pixabay + Coverr HD Stock Footage (deduplicated, optional via API keys)
        -> Layered UI Motion Visuals (HyperFrames / Playwright + GSAP, 4 styles)
        -> Synthesized Upbeat BGM + Beat Transition Whoosh/Impact/Pop SFX (FFmpeg mixed)
        -> Final 1080x1920 H.264/AAC MP4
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
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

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


def contains_bengali(text: str) -> bool:
    return any("\u0980" <= ch <= "\u09FF" for ch in text)


def contains_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in text)


def is_valid_caption_script(captions: List[Dict[str, Any]], expected_lang: str) -> bool:
    """Reject garbled Whisper transcripts (e.g. Arabic output when language is Bengali)."""
    if not captions:
        return False
    joined = " ".join(str(c.get("text", "")) for c in captions)
    if expected_lang == "bn":
        if contains_arabic(joined):
            return False
        bn_chars = sum(1 for ch in joined if "\u0980" <= ch <= "\u09FF")
        return bn_chars >= max(8, int(len(joined) * 0.25))
    return True


def build_clean_script_captions(voice_text: str, total_dur: float, words_per_chunk: int = 4) -> List[Dict[str, Any]]:
    """Deterministically align the EXACT original script text to the audio duration (zero garbled script)."""
    tokens = [w.strip() for w in voice_text.split() if w.strip()]
    if not tokens:
        return []
    chunks = [" ".join(tokens[i : i + words_per_chunk]) for i in range(0, len(tokens), words_per_chunk)]
    weights = [max(len(ch), 3) for ch in chunks]
    w_sum = sum(weights) or 1
    cursor = 0.0
    captions: List[Dict[str, Any]] = []
    for i, ch in enumerate(chunks):
        dur = total_dur * (weights[i] / w_sum)
        start = cursor
        end = total_dur if i == len(chunks) - 1 else cursor + dur
        captions.append({"start": round(start, 3), "end": round(end, 3), "text": ch})
        cursor = end
    return captions


def generate_script_from_topic(
    topic: str,
    language: str,
    duration_sec: int,
    fallback_json: Path,
) -> Dict[str, Any]:
    existing = load_json_safe(fallback_json)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not topic.strip():
        print("[SCRIPT] No custom topic passed; using scripts/latest_reel.json")
        return existing

    if api_key:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            lang_name = "natural conversational Bangladeshi Bengali (not stiff textbook style)" if language == "bn" else "English"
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
      "stock_query": "short english stock video keyword (e.g. smartphone typing tech)",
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
            {"badge": "TOPIC", "keyword": topic[:28], "sub": "সহজ ও কার্যকর গাইড", "stock_query": "smartphone technology", "icon": "spark", "voice_script": topic},
            {"badge": "CTA", "keyword": "কমেন্ট করুন AI", "sub": "আরও টিপসের জন্য ফলো করুন", "stock_query": "social media creator", "icon": "comment", "voice_script": "কমেন্টে লিখুন AI।"},
        ],
    }


def ensure_beats_from_script(script_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    beats = script_data.get("beats")
    if isinstance(beats, list) and beats:
        return beats

    voice_script = str(script_data.get("voice_script", "")).strip()
    sentences = split_sentences(voice_script)
    default_badge = str(script_data.get("badge", "SMART TIPS"))
    default_kw = str(script_data.get("default_keyword", "technology smartphone workspace"))
    cta_kw = str(script_data.get("cta_keyword", "AI"))
    stock_keywords = [
        default_kw,
        "voice recording microphone phone",
        "reading document laptop coffee",
        "typing email smartphone office",
        "taking photo smartphone camera",
        "daily planner notebook desk",
        "creative workspace glowing screen",
        "social media mobile creator",
    ]
    built: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sentences):
        words = sent.split()
        kw = " ".join(words[:3]) if words else f"পয়েন্ট {idx + 1}"
        sub = " ".join(words[3:10]) if len(words) > 3 else sent
        badge = default_badge if idx == 0 else ("CTA" if idx == len(sentences) - 1 else f"টিপস {idx:02d}")
        built.append(
            {
                "badge": badge,
                "keyword": kw,
                "sub": sub,
                "stock_query": stock_keywords[idx % len(stock_keywords)],
                "voice_script": sent,
            }
        )
    if not built:
        built.append({"badge": default_badge, "keyword": cta_kw, "sub": "AI Reel Pipeline v3", "stock_query": default_kw, "voice_script": ""})
    return built


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def _edge_tts_async(text: str, voice: str, out_mp3: Path, rate: str = "+5%", pitch: str = "+0Hz") -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def synthesize_voiceover(
    text: str,
    out_wav: Path,
    language: str,
    provider: str,
    gemini_voice: str,
    edge_voice: str,
) -> float:
    """Create natural, warm 48 kHz voiceover WAV using Gemini TTS (preferred) or tuned edge-tts."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_raw = out_wav.with_suffix(".raw.mp3")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    synthesized = False

    if provider in ("auto", "gemini") and api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            style_prompt = (
                "Speak naturally, warmly, and energetically like a top Bangladeshi tech creator making a viral Reel. "
                "Keep crisp pauses between tips and sound human, NOT robotic:\n\n"
                f"{text}"
                if language == "bn"
                else f"Speak naturally, warmly, and energetically like a creator recording a viral Reel:\n\n{text}"
            )
            resp = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=style_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=gemini_voice or "Puck")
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
                        "-af", "highpass=f=85,equalizer=f=3000:width_type=o:width=1:g=2.5,loudnorm=I=-15:TP=-1.2:LRA=9",
                        "-ar", "48000", "-ac", "1", str(out_wav),
                    ]
                )
                pcm_path.unlink(missing_ok=True)
                synthesized = out_wav.exists() and out_wav.stat().st_size > 1000
                print(f"[TTS] Synthesized natural voiceover via Gemini TTS ({gemini_voice}).")
        except Exception as exc:
            print(f"[TTS] Gemini TTS unavailable ({exc}); falling back to edge-tts.")

    if not synthesized:
        chosen_voice = edge_voice or ("bn-BD-PradeepNeural" if language == "bn" else "en-US-AndrewMultilingualNeural")
        asyncio.run(_edge_tts_async(text, chosen_voice, tmp_raw, rate="+5%", pitch="+1Hz"))
        run_cmd(
            [
                "ffmpeg", "-y", "-i", str(tmp_raw),
                "-af", "highpass=f=85,equalizer=f=3000:width_type=o:width=1:g=2.5,loudnorm=I=-15:TP=-1.2:LRA=9",
                "-ar", "48000", "-ac", "1", str(out_wav),
            ]
        )
        tmp_raw.unlink(missing_ok=True)
        print(f"[TTS] Synthesized voiceover via tuned edge-tts ({chosen_voice}).")

    return probe_duration(out_wav)


def transcribe_safe_captions(wav_path: Path, voice_text: str, language: str, model_size: str, total_dur: float) -> List[Dict[str, Any]]:
    """Run Whisper if available, but reject Arabic/garbled output and fall back to exact original script text."""
    try:
        from faster_whisper import WhisperModel

        print(f"[WHISPER] Loading model '{model_size}' (language={language})...")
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

        if is_valid_caption_script(captions, language):
            print(f"[WHISPER] Verified {len(captions)} clean caption chunks.")
            return captions
        print("[WHISPER] Detected garbled/non-matching script (e.g. Arabic for Bengali). Using exact original script alignment instead!")
    except Exception as exc:
        print(f"[WHISPER] Skipped ({exc}). Using exact original script alignment.")

    clean_caps = build_clean_script_captions(voice_text, total_dur, words_per_chunk=4)
    print(f"[CAPTIONS] Built {len(clean_caps)} exact script-aligned caption chunks.")
    return clean_caps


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


def _fetch_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 20) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, timeout: int = 45) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            dest.write_bytes(resp.read())
        return dest.exists() and dest.stat().st_size > 25000
    except Exception as exc:
        print(f"[STOCK] Download failed ({exc})")
        return False


def fetch_stock_video_for_query(query: str, out_mp4: Path, used_urls: Set[str]) -> bool:
    """Fetch deduplicated stock video from Pixabay or Coverr API (skips subscribe/outro clips)."""
    bad_words = ("subscribe", "outro", "intro", "green screen", "like button", "end screen")
    clean_q = re.sub(r"[^a-zA-Z0-9\s]", " ", query).strip() or "technology smartphone"
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    coverr_key = os.getenv("COVERR_API_KEY", "").strip()

    if pixabay_key:
        try:
            url = f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}&q={urllib.parse.quote(clean_q)}&per_page=10&safesearch=true"
            data = _fetch_json(url)
            for hit in data.get("hits", []) or []:
                tags = str(hit.get("tags", "")).lower()
                if any(b in tags for b in bad_words):
                    continue
                vids = hit.get("videos", {}) or {}
                chosen = (vids.get("medium") or vids.get("large") or vids.get("small") or {}).get("url", "")
                if chosen and chosen not in used_urls:
                    if _download_file(chosen, out_mp4):
                        used_urls.add(chosen)
                        print(f"[STOCK] Pixabay hit for '{clean_q}'")
                        return True
        except Exception as exc:
            print(f"[STOCK] Pixabay error ({exc})")

    if coverr_key:
        try:
            url = f"https://api.coverr.co/videos?query={urllib.parse.quote(clean_q)}&page_size=10"
            data = _fetch_json(url, headers={"Authorization": f"Bearer {coverr_key}", "User-Agent": "Mozilla/5.0"})
            for hit in data.get("hits", data.get("videos", [])) or []:
                title = str(hit.get("title", "")).lower()
                if any(b in title for b in bad_words):
                    continue
                chosen = (hit.get("urls") or {}).get("mp4") or hit.get("url") or ""
                if chosen and chosen not in used_urls:
                    if _download_file(chosen, out_mp4):
                        used_urls.add(chosen)
                        print(f"[STOCK] Coverr hit for '{clean_q}'")
                        return True
        except Exception as exc:
            print(f"[STOCK] Coverr error ({exc})")

    return False


def build_stock_background_track(beats: List[Dict[str, Any]], work_dir: Path, out_bg: Path) -> bool:
    """Download per-beat Pixabay/Coverr clips, normalize to 1080x1920 30fps, and concat."""
    if not (os.getenv("PIXABAY_API_KEY", "").strip() or os.getenv("COVERR_API_KEY", "").strip()):
        print("[STOCK] No PIXABAY_API_KEY / COVERR_API_KEY found in env; using animated UI gradient canvas.")
        return False

    stock_dir = work_dir / "stock"
    stock_dir.mkdir(parents=True, exist_ok=True)
    used_urls: Set[str] = set()
    segments: List[Path] = []

    for idx, beat in enumerate(beats):
        dur = max(0.8, float(beat["end"]) - float(beat["start"]))
        raw_clip = stock_dir / f"raw_{idx:02d}.mp4"
        norm_clip = stock_dir / f"norm_{idx:02d}.mp4"
        query = str(beat.get("stock_query") or beat.get("keyword") or "smartphone technology")
        if fetch_stock_video_for_query(query, raw_clip, used_urls):
            run_cmd(
                [
                    "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_clip),
                    "-t", f"{dur:.3f}",
                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.18:saturation=1.1,fps=30",
                    "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p",
                    str(norm_clip),
                ]
            )
            segments.append(norm_clip)
        else:
            run_cmd(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", f"color=c=#080B14:s=1080x1920:r=30:d={dur:.3f}",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p",
                    str(norm_clip),
                ]
            )
            segments.append(norm_clip)

    if not any((stock_dir / f"raw_{i:02d}.mp4").exists() for i in range(len(beats))):
        return False

    concat_list = stock_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in segments), encoding="utf-8")
    run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(out_bg)])
    return out_bg.exists() and out_bg.stat().st_size > 20000


def generate_bgm_and_sfx(out_wav: Path, beats: List[Dict[str, Any]], duration: float, sample_rate: int = 48000) -> None:
    """Synthesize punchy upbeat synth BGM + beat-synced whoosh/impact/pop SFX deterministically."""
    n_samples = int(duration * sample_rate)
    beat_starts = [float(b.get("start", 0.0)) for b in beats]
    chord_roots = [130.81, 146.83, 164.81, 196.00]
    bpm = 122.0
    beat_period = 60.0 / bpm

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        buf = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            step = int(t / beat_period)
            local_t = t % beat_period
            root = chord_roots[(step // 4) % len(chord_roots)]
            kick = math.exp(-local_t * 22.0) * math.sin(2 * math.pi * (55.0 + 70.0 * math.exp(-local_t * 30.0)) * local_t) * 0.28
            pad = (math.sin(2 * math.pi * root * t) + 0.5 * math.sin(2 * math.pi * root * 1.5 * t)) * 0.06
            arp_freq = root * (2.0 if (step % 2 == 0) else 2.5)
            arp = math.exp(-local_t * 8.0) * math.sin(2 * math.pi * arp_freq * t) * 0.055
            bgm = (kick + pad + arp) * min(1.0, t / 0.4, max(0.0, (duration - t) / 1.0))

            sfx = 0.0
            for bs in beat_starts:
                dt = t - bs
                if 0.0 <= dt < 0.35:
                    impact = math.exp(-dt * 14.0) * math.sin(2 * math.pi * (95.0 - 120.0 * dt) * dt) * 0.42
                    pop = math.exp(-dt * 35.0) * math.sin(2 * math.pi * 680.0 * dt) * 0.22
                    n = math.sin(i * 12.9898) * 43758.5453
                    noise = (n - math.floor(n)) * 2.0 - 1.0
                    whoosh = noise * math.sin(math.pi * (dt / 0.35)) * 0.14
                    sfx += impact + pop + whoosh

            sample = int(max(-1.0, min(1.0, bgm + sfx)) * 32767)
            buf.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(buf))
    print(f"[AUDIO] Synthesized upbeat BGM + {len(beat_starts)} beat-synced SFX cues.")


def mix_audio(voice_wav: Path, bgm_sfx_wav: Path, out_m4a: Path) -> None:
    """Mix voiceover clearly over upbeat BGM + SFX using normalize=0 so SFX/BGM stay punchy."""
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_sfx_wav),
            "-filter_complex",
            "[0:a]volume=1.15[v];[1:a]volume=0.45[m];[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]",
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


def render_frames_with_playwright(
    html_path: Path,
    frames_dir: Path,
    total_dur: float,
    fps: int = 30,
    transparent_bg: bool = False,
) -> int:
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
            page.screenshot(
                path=str(frames_dir / f"frame_{frame_idx:05d}.png"),
                type="png",
                omit_background=transparent_bg,
            )
        browser.close()
    print(f"[RENDER] Captured {total_frames} frames via Playwright (transparent={transparent_bg}).")
    return total_frames


def render_video(
    work_dir: Path,
    html_path: Path,
    mixed_audio: Path,
    out_mp4: Path,
    total_dur: float,
    stock_bg_mp4: Optional[Path] = None,
    fps: int = 30,
) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    frames_dir = work_dir / "frames"
    has_stock = stock_bg_mp4 is not None and stock_bg_mp4.exists()

    render_frames_with_playwright(html_path, frames_dir, total_dur, fps=fps, transparent_bg=has_stock)

    if has_stock:
        run_cmd(
            [
                "ffmpeg", "-y",
                "-i", str(stock_bg_mp4),
                "-framerate", str(fps), "-i", str(frames_dir / "frame_%05d.png"),
                "-i", str(mixed_audio),
                "-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1[v]",
                "-map", "[v]", "-map", "2:a:0",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                "-shortest", "-movflags", "+faststart", str(out_mp4),
            ]
        )
    else:
        raw_mp4 = work_dir / "visual_only.mp4"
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
    p = argparse.ArgumentParser(description="AI Reel Pipeline v3")
    p.add_argument("--topic", default=os.getenv("REEL_TOPIC", ""))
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

    captions = transcribe_safe_captions(voice_wav, voice_text, args.language, args.whisper_model, total_dur) if show_caps else []
    beats = align_beats_to_duration(ensure_beats_from_script(script_data), total_dur)

    bgm_sfx_wav = work_dir / "bgm_sfx.wav"
    mixed_m4a = work_dir / "mixed_audio.m4a"
    generate_bgm_and_sfx(bgm_sfx_wav, beats, total_dur)
    mix_audio(voice_wav, bgm_sfx_wav, mixed_m4a)

    stock_bg = work_dir / "stock_bg.mp4"
    has_stock = build_stock_background_track(beats, work_dir, stock_bg)

    gsap_src = ensure_gsap(work_dir)
    html_doc = build_hyperframes_html(
        beats=beats,
        captions=captions,
        total_duration=total_dur,
        template_style=args.template,
        brand=str(script_data.get("brand", "AI REEL STUDIO")),
        cta_keyword=str(script_data.get("cta_keyword", "AI")),
        show_captions=show_caps,
        transparent_bg=has_stock,
        gsap_src=gsap_src,
    )
    html_path = work_dir / "index.html"
    html_path.write_text(html_doc, encoding="utf-8")

    render_video(
        work_dir,
        html_path,
        mixed_m4a,
        Path(args.output),
        total_dur,
        stock_bg_mp4=stock_bg if has_stock else None,
        fps=args.fps,
    )


if __name__ == "__main__":
    main()
