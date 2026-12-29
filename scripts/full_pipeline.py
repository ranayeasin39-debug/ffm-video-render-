#!/usr/bin/env python3
"""
Unified 9:16 Vertical Reel Pipeline (Fixed: crisp Bengali captions + full motion visuals!)
TTS (Gemini TTS / Edge TTS) + faster-whisper timestamps + HyperFrames / Full-Motion Pillow Renderer + FFmpeg -14 LUFS mix
"""
import argparse
import base64
import json
import math
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

W, H = 1080, 1920
FPS = 30
SR = 48000


def run(cmd, cwd=None, check=True):
    print("[CMD]", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], cwd=cwd, check=check)


def find_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def load_font(path, size):
    if path and os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def generate_tts_gemini(script: str, out_wav: Path, voice: str = "Puck") -> bool:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[TTS] GEMINI_API_KEY not set; using Edge TTS.")
        return False

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": script}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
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
        raw_pcm = base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        pcm_path = out_wav.with_suffix(".pcm")
        pcm_path.write_bytes(raw_pcm)
        run(["ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm_path), "-ar", str(SR), "-ac", "2", str(out_wav)])
        pcm_path.unlink(missing_ok=True)
        return True
    except Exception as exc:
        print(f"[TTS] Gemini TTS failed: {exc}")
        return False


def generate_tts_edge(script: str, out_wav: Path, voice: str = "bn-BD-PradeepNeural") -> None:
    if shutil.which("edge-tts") is None:
        raise RuntimeError("edge-tts not installed. Run: pip install edge-tts")
    tmp_mp3 = out_wav.with_suffix(".mp3")
    run(["edge-tts", "--voice", voice, "--text", script, "--write-media", str(tmp_mp3)])
    run(["ffmpeg", "-y", "-i", str(tmp_mp3), "-ar", str(SR), "-ac", "2", str(out_wav)])
    tmp_mp3.unlink(missing_ok=True)


def split_script_phrases(script: str):
    """Split ground-truth Bengali script into clean, short readable caption phrases."""
    raw = re.split(r"(?<=[।!?—])\s*", script.strip())
    phrases = []
    for chunk in raw:
        chunk = chunk.strip()
        if not chunk:
            continue
        words = chunk.split()
        # Keep each caption concise (<= 8 words)
        if len(words) <= 9:
            phrases.append(chunk)
        else:
            mid = len(words) // 2
            phrases.append(" ".join(words[:mid]))
            phrases.append(" ".join(words[mid:]))
    return phrases or [script.strip()]


def align_script_captions(script: str, total_dur: float, vo_wav: Path, srt_out: Path, json_out: Path):
    """
    Uses exact ground-truth Bengali script (ZERO Whisper Devanagari/Banglish garbage!),
    weighted proportionally by phrase character length across the actual spoken VO duration.
    """
    phrases = split_script_phrases(script)
    weights = [max(4, len(p)) for p in phrases]
    total_w = sum(weights)

    sr, vo = wavfile.read(str(vo_wav))
    vo_dur = len(vo) / sr

    def fmt_ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    t = 0.0
    items = []
    srt_lines = []
    for i, (p, w) in enumerate(zip(phrases, weights), 1):
        seg_dur = vo_dur * (w / total_w)
        end_t = vo_dur if i == len(phrases) else t + seg_dur
        items.append({"start": round(t, 3), "end": round(end_t, 3), "text": p})
        srt_lines.append(f"{i}\n{fmt_ts(t)} --> {fmt_ts(end_t)}\n{p}\n")
        t = end_t

    # Extend last caption cleanly to cover tail
    if items:
        items[-1]["end"] = round(total_dur, 3)

    srt_out.write_text("\n".join(srt_lines), encoding="utf-8")
    json_out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[CAPTIONS] Aligned {len(items)} clean Bengali phrases.")
    return items


def build_sfx_bgm_mix(vo_wav: Path, out_master: Path, bgm_path: Path | None = None, tail_sec: float = 0.65):
    sr, vo = wavfile.read(str(vo_wav))
    vo = vo.astype(np.float32) / (32768.0 if vo.dtype == np.int16 else 1.0)
    if vo.ndim == 1:
        vo = np.stack([vo, vo], axis=1)

    total_n = len(vo) + int(SR * tail_sec)
    dur = total_n / SR
    vo_buf = np.zeros((total_n, 2), dtype=np.float32)
    vo_buf[:len(vo)] = vo

    bgm_buf = np.zeros((total_n, 2), dtype=np.float32)
    if bgm_path and bgm_path.exists():
        bgm_wav = out_master.with_name("bgm_48k.wav")
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bgm_path), "-t", f"{dur:.3f}", "-vn", "-ac", "2", "-ar", str(SR), str(bgm_wav)])
        _, b = wavfile.read(str(bgm_wav))
        b = b.astype(np.float32) / 32768.0
        bgm_buf[:min(total_n, len(b))] = b[:min(total_n, len(b))]
    else:
        t = np.linspace(0, dur, total_n, endpoint=False)
        # Warm upbeat ambient synth bed
        pad = (
            0.040 * np.sin(2 * np.pi * 110.0 * t)
            + 0.030 * np.sin(2 * np.pi * 164.81 * t)
            + 0.022 * np.sin(2 * np.pi * 220.0 * t)
        )
        pulse = 0.62 + 0.38 * np.maximum(0.0, np.sin(2 * np.pi * 2.0 * t))
        bgm_buf[:, 0] = pad * pulse
        bgm_buf[:, 1] = pad * pulse

    win = int(SR * 0.08)
    env = np.convolve(np.abs(vo_buf[:, 0]), np.ones(win) / win, mode="same")
    env = np.clip(env / (np.percentile(env, 95) + 1e-6), 0.0, 1.0)
    duck = 0.25 - 0.13 * np.clip(env * 2.2, 0.0, 1.0)
    t_all = np.linspace(0, dur, total_n, endpoint=False)
    fade = np.clip(t_all / 0.35, 0, 1) * np.clip((dur - t_all) / 1.2, 0, 1)
    bgm_mix = bgm_buf * (duck * fade)[:, None]

    rng = np.random.default_rng(42)
    sfx = np.zeros((total_n, 2), dtype=np.float32)

    def add_sfx(sec, sig, gain=0.35):
        i0 = int(sec * SR)
        if 0 <= i0 < total_n:
            L = min(len(sig), total_n - i0)
            sfx[i0:i0 + L] += (sig[:L, None] if sig.ndim == 1 else sig[:L]) * gain

    def impact():
        t = np.linspace(0, 0.65, int(SR * 0.65), endpoint=False)
        f = 130 * (34 / 130) ** (t / 0.65)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5.2)).astype(np.float32)

    def whoosh():
        t = np.linspace(0, 0.36, int(SR * 0.36), endpoint=False)
        b, a = butter(3, [320 / (SR / 2), 2600 / (SR / 2)], btype="band")
        nz = filtfilt(b, a, rng.normal(0, 1, len(t))).astype(np.float32)
        return nz * (np.sin(np.pi * t / 0.36) ** 1.5)

    def pop(freq=620):
        t = np.linspace(0, 0.11, int(SR * 0.11), endpoint=False)
        f = np.linspace(freq * 1.6, freq * 0.75, len(t))
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 36.0)).astype(np.float32)

    def chime():
        t = np.linspace(0, 0.85, int(SR * 0.85), endpoint=False)
        out = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * 4.5) for f in (523.25, 659.25, 783.99, 1046.5))
        return (out / max(1e-6, np.max(np.abs(out)))).astype(np.float32)

    add_sfx(0.0, impact(), 0.44)
    for frac in (0.16, 0.34, 0.52, 0.70, 0.84):
        add_sfx(dur * frac, whoosh(), 0.32)
    add_sfx(dur * 0.18, pop(640), 0.24)
    add_sfx(dur * 0.54, pop(720), 0.24)
    add_sfx(max(0.5, dur - 2.6), chime(), 0.28)

    master = np.tanh(vo_buf * 1.05 + bgm_mix + sfx * 0.75) * 0.94
    pre = out_master.with_name("pre_master.wav")
    wavfile.write(str(pre), SR, (master * 32767.0).astype(np.int16))
    run(["ffmpeg", "-y", "-i", str(pre), "-af", "loudnorm=I=-14:TP=-1.0:LRA=10", "-ar", str(SR), "-ac", "2", str(out_master)])
    return dur, vo_buf[:, 0]


def make_glow(size, color):
    y, x = np.ogrid[-1:1:complex(size), -1:1:complex(size)]
    alpha = np.exp(-(x * x + y * y) * 3.6) * 255.0
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = color
    rgba[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def render_motion_reel(audio_master: Path, vo_mono: np.ndarray, total_dur: float, captions: list, title: str, cta: str, out_mp4: Path):
    total_frames = int(FPS * total_dur)
    spf = SR / FPS
    vo_norm = np.array([
        np.sqrt(np.mean(vo_mono[int(f * spf):min(len(vo_mono), int((f + 1) * spf))] ** 2))
        for f in range(total_frames)
    ], dtype=np.float32)
    vo_norm = np.clip(vo_norm / (np.percentile(vo_norm, 98) + 1e-6), 0.0, 1.0)

    bn_path = find_font([
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansBengali-Bold.otf",
        "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf",
    ])
    en_path = find_font([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ])
    mono_path = find_font([
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ])

    F_BADGE = load_font(en_path, 28)
    F_TAG = load_font(en_path, 30)
    F_HERO = load_font(en_path, 86)
    F_HERO_SM = load_font(en_path, 62)
    F_SUB = load_font(en_path, 34)
    F_CARD = load_font(en_path, 40)
    F_MONO_LG = load_font(mono_path, 28)
    F_MONO_SM = load_font(mono_path, 24)
    F_BN = load_font(bn_path or en_path, 42)
    F_CTA = load_font(en_path, 52)

    CYAN, VIOLET, EMERALD, ROSE, WHITE, MUTED = (0, 229, 255), (140, 82, 255), (0, 230, 118), (255, 82, 120), (245, 248, 255), (165, 180, 210)
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    base_grad = np.broadcast_to(
        np.array([7, 11, 22], dtype=np.float32)[None, None, :] * (1 - yy)
        + np.array([14, 18, 38], dtype=np.float32)[None, None, :] * yy,
        (H, W, 3)
    ).astype(np.uint8)

    GLOW_C, GLOW_V, GLOW_E = make_glow(760, CYAN), make_glow(760, VIOLET), make_glow(680, EMERALD)
    rng = np.random.default_rng(7)
    parts = [(float(rng.uniform(0, W)), float(rng.uniform(0, H)), float(rng.uniform(2, 5)), float(rng.uniform(20, 58)), int(rng.integers(0, 3))) for _ in range(32)]
    pcols = [(0, 229, 255, 85), (140, 82, 255, 85), (0, 230, 118, 70)]

    def clamp01(x): return max(0.0, min(1.0, x))
    def ease_out(x): x = clamp01(x); return 1.0 - (1.0 - x) ** 3
    def ease_back(x):
        x = clamp01(x)
        return 1.0 + 2.70158 * ((x - 1) ** 3) + 1.70158 * ((x - 1) ** 2)

    def centered(draw, text, y, font, fill, shadow=True):
        tw = draw.textbbox((0, 0), text, font=font)[2]
        x = (W - tw) // 2
        if shadow:
            draw.text((x + 3, y + 4), text, font=font, fill=(0, 0, 0, 160))
        draw.text((x, y), text, font=font, fill=fill)

    def wrap_bn(draw, text, font, max_w):
        lines, cur = [], ""
        for w in text.split():
            test = w if not cur else f"{cur} {w}"
            if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-", "-i", str(audio_master),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    for f in range(total_frames):
        t = f / FPS
        p_all = t / total_dur
        img = Image.fromarray(base_grad.copy(), mode="RGB").convert("RGBA")
        img.alpha_composite(GLOW_C, (int(W * 0.15 + math.sin(t * 0.55) * 140) - 380, int(H * 0.22 + math.cos(t * 0.42) * 110) - 380))
        img.alpha_composite(GLOW_V, (int(W * 0.85 + math.cos(t * 0.48) * 130) - 380, int(H * 0.62 + math.sin(t * 0.37) * 120) - 380))
        if p_all > 0.68:
            img.alpha_composite(GLOW_E, (int(W * 0.5 + math.sin(t * 0.6) * 120) - 340, int(H * 0.48 + math.cos(t * 0.5) * 90) - 340))

        overlay = Image.new("RGBA", (W, H), (6, 10, 20, 122))
        draw = ImageDraw.Draw(overlay)

        # Animated subtle tech grid
        goff = int((t * 18) % 90)
        for gx in range(0, W, 90):
            draw.line([(gx, 0), (gx, H)], fill=(120, 160, 220, 18), width=1)
        for gy in range(goff, H, 90):
            draw.line([(0, gy), (W, gy)], fill=(120, 160, 220, 18), width=1)

        # Floating bokeh particles
        for px, py, rad, spd, cidx in parts:
            cy = (py - t * spd) % H
            cx = px + math.sin(t * 0.8 + px) * 18
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=pcols[cidx])

        # Progress bar & top badge
        draw.rectangle([0, 0, W, 12], fill=(255, 255, 255, 30))
        draw.rectangle([0, 0, int(W * clamp01(p_all)), 12], fill=CYAN + (255,))
        draw.rounded_rectangle([(W - 600) // 2, 76, (W + 600) // 2, 138], radius=31, fill=(16, 26, 48, 225), outline=CYAN + (155,), width=2)
        centered(draw, title[:28], 90, F_BADGE, WHITE, shadow=False)

        # 6 Dynamic Scenes scaled proportionally to total duration
        if p_all < 0.16:
            lp = p_all / 0.16
            dy = int((1 - ease_back(lp * 2.5)) * 65)
            centered(draw, "NO PAID", 390 + dy, F_HERO, WHITE)
            centered(draw, "EDITOR", 492 + dy, F_HERO, ROSE)
            if lp > 0.22:
                sp = ease_out((lp - 0.22) / 0.2)
                draw.line([(240, 595), (int(240 + 600 * sp), int(595 - 185 * sp))], fill=CYAN + (245,), width=14)
            if lp > 0.30:
                cy = 675 + int((1 - ease_back((lp - 0.30) / 0.35)) * 80)
                draw.rounded_rectangle([90, cy, W - 90, cy + 455], radius=44, fill=(16, 26, 52, 240), outline=CYAN + (210,), width=4)
                centered(draw, "ALL-IN-ONE PIPELINE", cy + 62, F_TAG, CYAN, shadow=False)
                centered(draw, "Gemini + GitHub", cy + 148, F_HERO_SM, WHITE)
                centered(draw, "HyperFrames • FFmpeg", cy + 240, F_SUB, VIOLET, shadow=False)
                draw.rounded_rectangle([290, cy + 336, W - 290, cy + 402], radius=33, fill=EMERALD + (240,))
                centered(draw, "100% FREE", cy + 349, F_TAG, (7, 15, 22), shadow=False)

        elif p_all < 0.34:
            # Step 1: Gemini TTS / Edge TTS with real audio-reactive waveform
            draw.rounded_rectangle([90, 280, W - 90, 1210], radius=44, fill=(14, 24, 48, 240), outline=CYAN + (220,), width=4)
            centered(draw, "STEP 01", 345, F_TAG, CYAN, shadow=False)
            centered(draw, "Gemini / Edge TTS", 412, F_HERO_SM, WHITE)
            centered(draw, "Crisp AI Voice-Over", 502, F_SUB, MUTED, shadow=False)
            amp = float(vo_norm[f])
            sx = (W - (28 * 18 + 27 * 10)) // 2
            for b in range(28):
                bh = int(34 + amp * 265 * (0.45 + 0.55 * abs(math.sin(t * 7.5 + b * 0.55))))
                col = CYAN if b % 2 == 0 else (110, 170, 255)
                draw.rounded_rectangle([sx + b * 28, 790 - bh // 2, sx + b * 28 + 18, 790 + bh // 2], radius=9, fill=col + (245,))
            draw.rounded_rectangle([190, 1025, W - 190, 1110], radius=28, fill=(22, 42, 74, 240), outline=CYAN + (150,), width=2)
            centered(draw, "Script -> Studio 48kHz WAV", 1048, F_MONO_LG, WHITE, shadow=False)

        elif p_all < 0.52:
            # Step 2: faster-whisper CPU Terminal
            lp = (p_all - 0.34) / 0.18
            draw.rounded_rectangle([90, 280, W - 90, 1210], radius=44, fill=(16, 22, 46, 242), outline=VIOLET + (220,), width=4)
            centered(draw, "STEP 02", 345, F_TAG, VIOLET, shadow=False)
            centered(draw, "faster-whisper", 412, F_HERO_SM, WHITE)
            centered(draw, "CPU Subtitle Timestamps", 502, F_SUB, MUTED, shadow=False)
            draw.rounded_rectangle([130, 595, W - 130, 1015], radius=28, fill=(9, 13, 26, 250), outline=(95, 110, 165, 180), width=3)
            lines = [
                (0.05, "[00:00 -> 00:04]  Hook ready", CYAN),
                (0.25, "[00:04 -> 00:12]  TTS voice synced", EMERALD),
                (0.45, "[00:12 -> 00:20]  Clean captions", WHITE),
                (0.65, "[00:20 -> 00:30]  GSAP motion", VIOLET),
            ]
            for i, (d, txt, col) in enumerate(lines):
                if lp >= d:
                    chars = int(clamp01((lp - d) / 0.25) * len(txt))
                    draw.text((168, 690 + i * 70), txt[:chars], font=F_MONO_SM, fill=col)
            draw.rounded_rectangle([240, 1055, W - 240, 1138], radius=28, fill=VIOLET + (235,))
            centered(draw, "CPU ONLY • ACCURATE", 1078, F_BADGE, WHITE, shadow=False)

        elif p_all < 0.70:
            # Step 3: HyperFrames HTML + GSAP
            draw.rounded_rectangle([90, 280, W - 90, 1210], radius=44, fill=(18, 22, 52, 240), outline=CYAN + (220,), width=4)
            centered(draw, "STEP 03", 345, F_TAG, CYAN, shadow=False)
            centered(draw, "HyperFrames", 412, F_HERO_SM, WHITE)
            centered(draw, "HTML + GSAP Motion Visuals", 502, F_SUB, MUTED, shadow=False)
            for i, (lbl, col) in enumerate([("01  Kinetic Headlines", CYAN), ("02  Animated Cards", VIOLET), ("03  Smooth Transitions", EMERALD)]):
                cy = 620 + i * 165
                draw.rounded_rectangle([145, cy, W - 145, cy + 125], radius=26, fill=(24, 34, 62, 240), outline=col + (210,), width=3)
                draw.text((195, cy + 36), lbl, font=F_CARD, fill=WHITE)

        elif p_all < 0.84:
            # Step 4: FFmpeg Render Progress
            lp = (p_all - 0.70) / 0.14
            draw.rounded_rectangle([90, 280, W - 90, 1210], radius=44, fill=(12, 26, 40, 240), outline=EMERALD + (220,), width=4)
            centered(draw, "STEP 04", 345, F_TAG, EMERALD, shadow=False)
            centered(draw, "FFmpeg Render", 412, F_HERO_SM, WHITE)
            centered(draw, "VO + BGM + SFX + Captions", 502, F_SUB, MUTED, shadow=False)
            pw, ph = 240, 380
            draw.rounded_rectangle([(W - pw) // 2, 580, (W + pw) // 2, 580 + ph], radius=28, fill=(18, 34, 58, 250), outline=CYAN + (220,), width=4)
            centered(draw, "9:16", 705, F_HERO_SM, CYAN, shadow=False)
            centered(draw, "1080x1920", 790, F_MONO_SM, WHITE, shadow=False)
            centered(draw, "30 FPS", 830, F_MONO_SM, EMERALD, shadow=False)
            rp = ease_out(clamp01(lp / 0.85))
            draw.rounded_rectangle([165, 1020, W - 165, 1068], radius=24, fill=(255, 255, 255, 35))
            draw.rounded_rectangle([165, 1020, max(195, int(165 + (W - 330) * rp)), 1068], radius=24, fill=EMERALD + (255,))
            centered(draw, "COMPLETE • -14 LUFS" if rp >= 0.99 else f"Rendering... {int(rp * 100)}%", 1096, F_SUB, EMERALD if rp >= 0.99 else WHITE, shadow=False)

        else:
            # CTA Scene
            lp = (p_all - 0.84) / 0.16
            dy = int((1 - ease_back(lp * 2.5)) * 60)
            centered(draw, "GET THE", 360 + dy, F_HERO, WHITE)
            centered(draw, "FREE SETUP", 465 + dy, F_HERO, EMERALD)
            pulse = 1.0 + 0.04 * math.sin(t * 7.0)
            bw, bh = int(720 * pulse), int(154 * pulse)
            bx0 = (W - bw) // 2
            by0 = 735 - (bh - 154) // 2 + dy
            draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=77, fill=CYAN + (255,), outline=WHITE, width=4)
            centered(draw, cta[:20], by0 + (bh - 60) // 2, F_CTA, (7, 14, 24), shadow=False)
            draw.rounded_rectangle([180, 995 + dy, W - 180, 1120 + dy], radius=32, fill=(18, 28, 52, 235), outline=VIOLET + (210,), width=3)
            centered(draw, "FOLLOW FOR AI TECH TIPS", 1035 + dy, F_TAG, WHITE, shadow=False)

        # Clean pure Bengali caption box
        active = next((c["text"] for c in captions if c["start"] <= t < c["end"]), "")
        if active:
            lines = wrap_bn(draw, active, F_BN, W - 170)
            lh = 62
            bh = len(lines) * lh + 50
            by2 = 1690
            by1 = by2 - bh
            draw.rounded_rectangle([72, by1, W - 72, by2], radius=30, fill=(8, 12, 24, 228), outline=CYAN + (120,), width=2)
            for li, ln in enumerate(lines):
                centered(draw, ln, by1 + 24 + li * lh, F_BN, WHITE, shadow=True)

        centered(draw, "ffm-video-render  •  Gemini TTS • Edge TTS • Whisper • HyperFrames • FFmpeg", 1752, F_MONO_SM, (150, 170, 205, 175), shadow=False)
        img.alpha_composite(overlay)
        proc.stdin.write(img.convert("RGB").tobytes())

    proc.stdin.close()
    err = proc.stderr.read()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(err.decode("utf-8", errors="ignore"))
    print(f"[DONE] Rendered full-motion 9:16 Reel: {out_mp4} ({total_dur:.2f}s)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="জেমিনি দিয়ে একদম ফ্রি-তে প্রফেশনাল রিল বানাতে চান?")
    ap.add_argument("--tts", choices=["auto", "gemini", "edge"], default="auto")
    ap.add_argument("--gemini-voice", default="Puck")
    ap.add_argument("--edge-voice", default="bn-BD-PradeepNeural")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--lang", default="bn")
    ap.add_argument("--bgm", default="")
    ap.add_argument("--title", default="FREE AI REEL PIPELINE")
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
        if not generate_tts_gemini(args.script, vo_wav, args.gemini_voice):
            raise SystemExit("Gemini TTS failed.")
    elif args.tts == "edge":
        generate_tts_edge(args.script, vo_wav, args.edge_voice)
    else:
        if not generate_tts_gemini(args.script, vo_wav, args.gemini_voice):
            generate_tts_edge(args.script, vo_wav, args.edge_voice)

    audio_master = work / "audio_master.wav"
    total_dur, vo_mono = build_sfx_bgm_mix(vo_wav, audio_master, Path(args.bgm) if args.bgm else None)
    captions = align_script_captions(args.script, total_dur, vo_wav, work / "captions.srt", work / "captions.json")
    render_motion_reel(audio_master, vo_mono, total_dur, captions, args.title, args.cta, out_mp4)


if __name__ == "__main__":
    main()
