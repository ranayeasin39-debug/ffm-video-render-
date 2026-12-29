#!/usr/bin/env python3
"""
Unified 9:16 Vertical Reel Pipeline
HyperFrames + FFmpeg + faster-whisper + Edge TTS / Gemini TTS + SFX/BGM

Examples:
  # Free (no API key needed) with Edge TTS + faster-whisper + HyperFrames + FFmpeg
  python3 scripts/full_pipeline.py --tts edge --script "পেইড ভিডিও এডিটর লাগবে না!"

  # Auto mode (uses Gemini TTS if GEMINI_API_KEY is set, otherwise Edge TTS)
  python3 scripts/full_pipeline.py --tts auto --bgm assets/bgm.mp3 --out output/final_reel.mp4
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

SR = 48000


def run(cmd, cwd=None, check=True):
    print("[CMD]", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], cwd=cwd, check=check)


def get_duration(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path)
    ]).decode().strip()
    return float(out)


def generate_tts_gemini(script: str, out_wav: Path, voice: str = "Puck") -> bool:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[TTS] GEMINI_API_KEY not set; skipping Gemini TTS.")
        return False

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": script}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice}
                }
            },
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        b64_pcm = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        raw_pcm = base64.b64decode(b64_pcm)
        pcm_path = out_wav.with_suffix(".pcm")
        pcm_path.write_bytes(raw_pcm)
        run([
            "ffmpeg", "-y",
            "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm_path),
            "-ar", str(SR), "-ac", "2", str(out_wav)
        ])
        pcm_path.unlink(missing_ok=True)
        print(f"[TTS] Gemini TTS generated: {out_wav}")
        return True
    except Exception as exc:
        print(f"[TTS] Gemini TTS failed: {exc}")
        return False


def generate_tts_edge(script: str, out_wav: Path, voice: str = "bn-BD-PradeepNeural") -> None:
    if shutil.which("edge-tts") is None:
        raise RuntimeError("edge-tts not installed. Run: pip install edge-tts")
    tmp_mp3 = out_wav.with_suffix(".mp3")
    run(["edge-tts", "--voice", voice, "--text", script, "--write-media", str(tmp_mp3)])
    run([
        "ffmpeg", "-y", "-i", str(tmp_mp3),
        "-ar", str(SR), "-ac", "2", str(out_wav)
    ])
    tmp_mp3.unlink(missing_ok=True)
    print(f"[TTS] Edge TTS generated: {out_wav}")


def transcribe_faster_whisper(audio_wav: Path, srt_out: Path, json_out: Path, model_size: str = "small", lang: str = "bn"):
    from faster_whisper import WhisperModel

    wav_16k = audio_wav.with_name("vo_16k.wav")
    run(["ffmpeg", "-y", "-i", str(audio_wav), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_16k)])

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(wav_16k), language=lang or None, vad_filter=True)

    def fmt_ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    items = []
    srt_lines = []
    for i, seg in enumerate(segments, 1):
        txt = seg.text.strip()
        items.append({"start": round(seg.start, 3), "end": round(seg.end, 3), "text": txt})
        srt_lines.append(f"{i}\n{fmt_ts(seg.start)} --> {fmt_ts(seg.end)}\n{txt}\n")

    srt_out.write_text("\n".join(srt_lines), encoding="utf-8")
    json_out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[WHISPER] Saved {len(items)} segments -> {srt_out}, {json_out}")
    return items


def build_sfx_bgm_mix(vo_wav: Path, out_master: Path, bgm_path: Path | None = None, tail_sec: float = 0.6):
    sr, vo = wavfile.read(str(vo_wav))
    if vo.dtype == np.int16:
        vo = vo.astype(np.float32) / 32768.0
    if vo.ndim == 1:
        vo = np.stack([vo, vo], axis=1)

    total_n = len(vo) + int(SR * tail_sec)
    dur = total_n / SR
    vo_buf = np.zeros((total_n, 2), dtype=np.float32)
    vo_buf[:len(vo)] = vo

    # Load optional BGM or synthesize clean subtle ambient pulse
    bgm_buf = np.zeros((total_n, 2), dtype=np.float32)
    if bgm_path and bgm_path.exists():
        bgm_wav = out_master.with_name("bgm_48k.wav")
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bgm_path), "-t", f"{dur:.3f}", "-vn", "-ac", "2", "-ar", str(SR), str(bgm_wav)])
        _, b = wavfile.read(str(bgm_wav))
        b = b.astype(np.float32) / 32768.0
        bgm_buf[:min(total_n, len(b))] = b[:min(total_n, len(b))]
    else:
        t = np.linspace(0, dur, total_n, endpoint=False)
        pad = 0.04 * np.sin(2 * np.pi * 110 * t) + 0.03 * np.sin(2 * np.pi * 164.81 * t)
        pulse = 0.6 + 0.4 * np.maximum(0.0, np.sin(2 * np.pi * 2.0 * t))
        bgm_buf[:, 0] = pad * pulse
        bgm_buf[:, 1] = pad * pulse

    # Smooth ducking under VO
    win = int(SR * 0.08)
    env = np.convolve(np.abs(vo_buf[:, 0]), np.ones(win) / win, mode="same")
    env = np.clip(env / (np.percentile(env, 95) + 1e-6), 0.0, 1.0)
    duck = 0.24 - 0.12 * np.clip(env * 2.2, 0.0, 1.0)
    t_all = np.linspace(0, dur, total_n, endpoint=False)
    fade = np.clip(t_all / 0.35, 0, 1) * np.clip((dur - t_all) / 1.0, 0, 1)
    bgm_mix = bgm_buf * (duck * fade)[:, None]

    # Procedural SFX accents
    rng = np.random.default_rng(42)
    sfx = np.zeros((total_n, 2), dtype=np.float32)

    def add_sfx(sec, sig, gain=0.35):
        i0 = int(sec * SR)
        if 0 <= i0 < total_n:
            L = min(len(sig), total_n - i0)
            sfx[i0:i0 + L] += sig[:L, None] * gain if sig.ndim == 1 else sig[:L] * gain

    def impact():
        t = np.linspace(0, 0.6, int(SR * 0.6), endpoint=False)
        f = 125 * (34 / 125) ** (t / 0.6)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5.5)).astype(np.float32)

    def whoosh():
        t = np.linspace(0, 0.35, int(SR * 0.35), endpoint=False)
        b, a = butter(3, [320 / (SR / 2), 2600 / (SR / 2)], btype="band")
        nz = filtfilt(b, a, rng.normal(0, 1, len(t))).astype(np.float32)
        return nz * (np.sin(np.pi * t / 0.35) ** 1.5)

    def chime():
        t = np.linspace(0, 0.75, int(SR * 0.75), endpoint=False)
        out = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * 4.5) for f in (523.25, 659.25, 783.99))
        return (out / max(1e-6, np.max(np.abs(out)))).astype(np.float32)

    add_sfx(0.0, impact(), 0.42)
    if dur > 4:
        add_sfx(dur * 0.33, whoosh(), 0.30)
    if dur > 8:
        add_sfx(dur * 0.66, whoosh(), 0.30)
    add_sfx(max(0.5, dur - 2.2), chime(), 0.24)

    master = np.tanh((vo_buf * 1.05 + bgm_mix + sfx * 0.72)) * 0.94
    pre = out_master.with_name("pre_master.wav")
    wavfile.write(str(pre), SR, (master * 32767.0).astype(np.int16))
    run([
        "ffmpeg", "-y", "-i", str(pre),
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=10",
        "-ar", str(SR), "-ac", "2", str(out_master)
    ])
    return dur


def render_hyperframes(template_html: Path, work_hf: Path, duration: float, captions: list, title: str, cta: str, out_video: Path) -> bool:
    if shutil.which("npx") is None:
        print("[HYPERFRAMES] npx not found; skipping HyperFrames render.")
        return False
    work_hf.mkdir(parents=True, exist_ok=True)
    html = template_html.read_text(encoding="utf-8")
    html = html.replace("__DURATION__", f"{duration:.2f}")
    html = html.replace("__TITLE__", title)
    html = html.replace("__CTA__", cta)
    html = html.replace("__CAPTIONS_JSON__", json.dumps(captions, ensure_ascii=False))
    (work_hf / "index.html").write_text(html, encoding="utf-8")
    try:
        run(["npx", "--yes", "hyperframes", "render", "--quality", "delivery", "-o", str(out_video)], cwd=work_hf)
        return out_video.exists() and out_video.stat().st_size > 0
    except Exception as exc:
        print(f"[HYPERFRAMES] Render failed: {exc}")
        return False


def main():
    ap = argparse.ArgumentParser(description="HyperFrames + FFmpeg + Whisper + Edge/Gemini TTS Reel Pipeline")
    ap.add_argument("--script", default="পেইড ভিডিও এডিটর লাগবে না! একটা ফ্রি গিটহাব রেপো আর জেমিনি দিয়ে নিজেই অটোমেটিক রিল বানান।")
    ap.add_argument("--tts", choices=["auto", "gemini", "edge"], default="auto")
    ap.add_argument("--gemini-voice", default="Puck")
    ap.add_argument("--edge-voice", default="bn-BD-PradeepNeural")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--lang", default="bn")
    ap.add_argument("--bgm", default="")
    ap.add_argument("--title", default="FREE GITHUB + GEMINI REEL")
    ap.add_argument("--cta", default='COMMENT "SETUP"')
    ap.add_argument("--out", default="output/final_reel.mp4")
    ap.add_argument("--work", default="work_pipeline")
    args = ap.parse_args()

    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(args.out)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    vo_wav = work / "voiceover.wav"
    if args.tts == "gemini":
        ok = generate_tts_gemini(args.script, vo_wav, args.gemini_voice)
        if not ok:
            raise SystemExit("Gemini TTS requested but failed (check GEMINI_API_KEY).")
    elif args.tts == "edge":
        generate_tts_edge(args.script, vo_wav, args.edge_voice)
    else:
        if not generate_tts_gemini(args.script, vo_wav, args.gemini_voice):
            generate_tts_edge(args.script, vo_wav, args.edge_voice)

    srt_path = work / "captions.srt"
    json_path = work / "captions.json"
    captions = transcribe_faster_whisper(vo_wav, srt_path, json_path, args.whisper_model, args.lang)

    audio_master = work / "audio_master.wav"
    bgm_path = Path(args.bgm) if args.bgm else None
    total_dur = build_sfx_bgm_mix(vo_wav, audio_master, bgm_path=bgm_path)

    hf_video = work / "hyperframes_raw.mp4"
    template_html = Path("hyperframes_template/index.html")
    used_hf = False
    if template_html.exists():
        used_hf = render_hyperframes(template_html, work / "hf", total_dur, captions, args.title, args.cta, hf_video)

    if used_hf:
        run([
            "ffmpeg", "-y",
            "-i", str(hf_video), "-i", str(audio_master),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ])
    else:
        print("[FALLBACK] Rendering clean FFmpeg subtitle video (install HyperFrames for full motion HTML).")
        run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c=#070b16:s=1080x1920:r=30:d={total_dur:.2f}",
            "-i", str(audio_master),
            "-vf", f"subtitles={srt_path}:force_style='Fontname=Noto Sans Bengali,Fontsize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=120'",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ])

    print(f"[DONE] Rendered final 9:16 Reel: {out_mp4} ({total_dur:.2f}s)")


if __name__ == "__main__":
    main()
