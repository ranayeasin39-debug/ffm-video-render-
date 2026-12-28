import math
import os
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

W, H = 1080, 1920
FPS = 30
SR = 48000
DUR = float(os.getenv("DURATION_SECONDS", "39.0"))
TOTAL_FRAMES = int(FPS * DUR)
BADGE_TEXT = os.getenv("BADGE_TEXT", "FREE GITHUB + GEMINI REEL")
CTA_TEXT = os.getenv("CTA_TEXT", 'COMMENT  "REPO"')

OUT_DIR = Path("output")
WORK_DIR = Path("work_reel")
OUT_DIR.mkdir(parents=True, exist_ok=True)
WORK_DIR.mkdir(parents=True, exist_ok=True)

OUT_MP4 = OUT_DIR / "free_github_gemini_reel.mp4"
AUDIO_MASTER = WORK_DIR / "mixed_master.wav"


def find_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


FONT_BN_BOLD = find_font([
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansBengali-Bold.otf",
    "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf",
])
FONT_EN_BOLD = find_font([
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
])
FONT_MONO = find_font([
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
])


def load_font(path, size):
    if path and os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_audio():
    n = int(SR * DUR)
    rng = np.random.default_rng(42)
    sfx = np.zeros((n, 2), dtype=np.float32)

    def bandpass(sig, lo, hi):
        b, a = butter(3, [lo / (SR / 2), hi / (SR / 2)], btype="band")
        return filtfilt(b, a, sig).astype(np.float32)

    def lowpass(sig, hi):
        b, a = butter(3, hi / (SR / 2), btype="low")
        return filtfilt(b, a, sig).astype(np.float32)

    def add(start_sec, audio, gain=1.0, pan=0.0):
        i0 = int(start_sec * SR)
        if i0 < 0 or i0 >= n:
            return
        L = min(len(audio), n - i0)
        if audio.ndim == 1:
            gl = gain * np.cos((pan + 1) * np.pi / 4)
            gr = gain * np.sin((pan + 1) * np.pi / 4)
            sfx[i0:i0 + L, 0] += audio[:L] * gl
            sfx[i0:i0 + L, 1] += audio[:L] * gr
        else:
            sfx[i0:i0 + L] += audio[:L] * gain

    def bass_impact(dur=0.65, f0=125, f1=34):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        freq = f0 * (f1 / f0) ** (t / dur)
        phase = 2 * np.pi * np.cumsum(freq) / SR
        sub = np.sin(phase) * np.exp(-t * 5.2)
        punch = lowpass(rng.normal(0, 1, len(t)).astype(np.float32), 400) * np.exp(-t * 28.0) * 0.45
        return (sub * 0.85 + punch).astype(np.float32)

    def whoosh(dur=0.38, lo=300, hi=2600):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        env = np.sin(np.pi * (t / dur) ** 0.75) ** 1.6
        wl = bandpass(rng.normal(0, 1, len(t)).astype(np.float32), lo, hi) * env
        wr = bandpass(rng.normal(0, 1, len(t)).astype(np.float32), lo, hi) * env
        return np.stack([wl, wr], axis=1)

    def pop(freq=600, dur=0.11):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        f = np.linspace(freq * 1.6, freq * 0.75, len(t))
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 36.0)).astype(np.float32)

    def chime(notes=(523.25, 659.25, 783.99, 1046.5), dur=0.85):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        out = np.zeros(len(t), dtype=np.float32)
        for idx, f in enumerate(notes):
            dt = np.maximum(0, t - idx * 0.045)
            out += (np.sin(2 * np.pi * f * dt) + 0.25 * np.sin(2 * np.pi * f * 2 * dt)) * np.exp(-dt * 4.5) * (t >= idx * 0.045)
        return (out / max(1e-6, np.max(np.abs(out)))).astype(np.float32)

    def riser(dur=0.9):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        f = 160 * (6.0 ** (t / dur))
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / dur) ** 2 * 0.35
        nz = bandpass(rng.normal(0, 1, len(t)).astype(np.float32), 600, 5000) * (t / dur) ** 2.3 * 0.22
        return (tone + nz).astype(np.float32)

    def click():
        t = np.linspace(0, 0.035, int(SR * 0.035), endpoint=False)
        return (bandpass(rng.normal(0, 1, len(t)).astype(np.float32), 1800, 6000) * np.exp(-t * 140)).astype(np.float32)

    t_all = np.linspace(0, DUR, n, endpoint=False)
    pad = (
        0.045 * np.sin(2 * np.pi * 110.0 * t_all)
        + 0.035 * np.sin(2 * np.pi * 164.81 * t_all)
        + 0.025 * np.sin(2 * np.pi * 220.0 * t_all)
    )
    pulse = 0.65 + 0.35 * np.maximum(0.0, np.sin(2 * np.pi * 2.0 * t_all))
    bgm = (pad * pulse * np.clip(t_all / 0.5, 0, 1) * np.clip((DUR - t_all) / 1.5, 0, 1)).astype(np.float32)
    sfx[:, 0] += bgm
    sfx[:, 1] += bgm

    add(0.00, bass_impact(0.7, 130, 34), 0.45)
    add(1.38, whoosh(0.32, 350, 2800), 0.38)
    add(1.65, pop(620), 0.30, -0.2)
    add(6.22, whoosh(0.38, 280, 2200), 0.35)
    add(7.50, pop(540), 0.22, -0.35)
    add(8.60, pop(620), 0.22, 0.0)
    add(9.70, pop(700), 0.22, 0.35)
    add(11.05, riser(0.95), 0.24)
    add(11.98, bass_impact(0.55, 115, 38), 0.38)
    add(14.70, whoosh(0.38, 400, 3200), 0.34)
    add(15.05, chime((587.33, 880.0, 1174.66), 0.55), 0.16)
    add(19.00, whoosh(0.36, 420, 3400), 0.34)
    for ct in [20.1, 20.6, 21.2, 21.8, 22.5, 23.1]:
        add(ct, click(), 0.16, float(np.sin(ct * 3.1) * 0.4))
    add(23.75, riser(0.85), 0.22)
    add(24.55, whoosh(0.40, 300, 3600), 0.38)
    add(29.80, chime(), 0.26)
    add(31.85, whoosh(0.38, 350, 2900), 0.36)
    add(34.75, pop(880), 0.30, 0.0)
    add(34.82, chime((659.25, 987.77, 1318.51), 0.7), 0.22)

    master = np.tanh(sfx * 1.1) * 0.92
    pre = WORK_DIR / "pre.wav"
    wavfile.write(pre, SR, (master * 32767.0).astype(np.int16))
    subprocess.run([
        "ffmpeg", "-y", "-i", str(pre),
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=10",
        "-ar", str(SR), "-ac", "2", str(AUDIO_MASTER)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return master[:, 0]


def make_glow(size, color):
    y, x = np.ogrid[-1:1:complex(size), -1:1:complex(size)]
    alpha = np.exp(-(x * x + y * y) * 3.6) * 255.0
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = color
    rgba[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def main():
    audio_mono = build_audio()
    spf = SR / FPS
    vo_norm = np.array([
        np.sqrt(np.mean(audio_mono[int(f * spf):min(len(audio_mono), int((f + 1) * spf))] ** 2))
        for f in range(TOTAL_FRAMES)
    ], dtype=np.float32)
    vo_norm = np.clip(vo_norm / (np.percentile(vo_norm, 98) + 1e-6), 0.0, 1.0)

    F_BADGE = load_font(FONT_EN_BOLD, 28)
    F_TAG = load_font(FONT_EN_BOLD, 30)
    F_HERO = load_font(FONT_EN_BOLD, 88)
    F_HERO_SM = load_font(FONT_EN_BOLD, 66)
    F_SUB = load_font(FONT_EN_BOLD, 35)
    F_CARD = load_font(FONT_EN_BOLD, 42)
    F_MONO_LG = load_font(FONT_MONO, 29)
    F_MONO_SM = load_font(FONT_MONO, 25)
    F_BN_CAP = load_font(FONT_BN_BOLD or FONT_EN_BOLD, 42)
    F_CTA = load_font(FONT_EN_BOLD, 56)

    CYAN = (0, 229, 255)
    VIOLET = (140, 82, 255)
    EMERALD = (0, 230, 118)
    AMBER = (255, 193, 7)
    ROSE = (255, 82, 120)
    WHITE = (245, 248, 255)
    MUTED = (165, 180, 210)
    CARD_BG = (18, 26, 48, 228)

    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    base_grad = np.broadcast_to(
        np.array([7, 11, 22], dtype=np.float32)[None, None, :] * (1 - yy)
        + np.array([14, 18, 38], dtype=np.float32)[None, None, :] * yy,
        (H, W, 3)
    ).astype(np.uint8)

    GLOW_CYAN = make_glow(760, CYAN)
    GLOW_VIOLET = make_glow(760, VIOLET)
    GLOW_EMERALD = make_glow(680, EMERALD)

    def clamp01(x): return max(0.0, min(1.0, x))
    def ease_out(x): x = clamp01(x); return 1.0 - (1.0 - x) ** 3
    def ease_back(x):
        x = clamp01(x)
        return 1.0 + 2.70158 * ((x - 1) ** 3) + 1.70158 * ((x - 1) ** 2)

    def draw_centered(draw, text, y, font, fill, shadow=True):
        tw = draw.textbbox((0, 0), text, font=font)[2]
        x = (W - tw) // 2
        if shadow:
            draw.text((x + 3, y + 4), text, font=font, fill=(0, 0, 0, 150))
        draw.text((x, y), text, font=font, fill=fill)

    CAPTIONS = [
        (0.00, 1.65, "পেইড ভিডিও এডিটর লাগবে না!"),
        (1.65, 6.45, "একটা ফ্রি গিটহাব রেপো আর জেমিনি দিয়ে নিজেই অটোমেটিক রিল বানান"),
        (6.45, 11.95, "ভয়েস-ওভার, ক্যাপশন, এডিটিং—সব আলাদা করতে অনেক সময় লাগে"),
        (11.95, 14.95, "তাই বানিয়েছি একটা সিম্পল গিটহাব পাইপলাইন"),
        (14.95, 19.20, "প্রথমে জেমিনি টিটিএস ন্যাচারাল ভয়েস-ওভার জেনারেট করে"),
        (19.20, 24.60, "তারপর ফাস্টার-হুইসপার সিপিইউ-তেই অ্যাকিউরেট সাবটাইটেল বের করে"),
        (24.60, 31.95, "শেষে এফএফএমপেগ সব কম্বাইন করে ভার্টিকাল রিল রেন্ডার করে—একদম ফ্রি-তে!"),
        (31.95, 35.10, "এই পাইপলাইনটা ট্রাই করতে চাইলে কমেন্টে লিখুন ‘রেপো’"),
        (35.10, DUR, "আর ডেইলি টেক টিপসের জন্য ফলো করতে ভুলবেন না!"),
    ]

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-", "-i", str(AUDIO_MASTER),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(OUT_MP4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    for f in range(TOTAL_FRAMES):
        t = f / FPS
        img = Image.fromarray(base_grad.copy(), mode="RGB").convert("RGBA")
        img.alpha_composite(GLOW_CYAN, (int(W * 0.15 + math.sin(t * 0.55) * 140) - 380, int(H * 0.22 + math.cos(t * 0.42) * 110) - 380))
        img.alpha_composite(GLOW_VIOLET, (int(W * 0.85 + math.cos(t * 0.48) * 130) - 380, int(H * 0.62 + math.sin(t * 0.37) * 120) - 380))
        if t >= 24.4:
            img.alpha_composite(GLOW_EMERALD, (int(W * 0.5 + math.sin(t * 0.6) * 120) - 340, int(H * 0.48 + math.cos(t * 0.5) * 90) - 340))

        overlay = Image.new("RGBA", (W, H), (6, 10, 20, 125))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle([0, 0, W, 12], fill=(255, 255, 255, 30))
        draw.rectangle([0, 0, int(W * clamp01(t / DUR)), 12], fill=CYAN + (255,))
        draw.rounded_rectangle([(W - 560) // 2, 76, (W + 560) // 2, 138], radius=31, fill=(16, 26, 48, 220), outline=CYAN + (150,), width=2)
        draw_centered(draw, BADGE_TEXT, 90, F_BADGE, WHITE, shadow=False)

        if t < 6.45:
            p1 = ease_back(t / 0.45)
            ys = int((1 - p1) * 70)
            draw_centered(draw, "NO PAID", 390 + ys, F_HERO, WHITE)
            draw_centered(draw, "EDITOR", 495 + ys, F_HERO, ROSE)
            if t > 1.1:
                sp = ease_out((t - 1.1) / 0.35)
                draw.line([(240, 600), (int(240 + 600 * sp), int(600 - 190 * sp))], fill=CYAN + (245,), width=14)
            if t > 1.45:
                dy = int((1 - ease_back((t - 1.45) / 0.55)) * 90)
                draw.rounded_rectangle([90, 675 + dy, W - 90, 1140 + dy], radius=44, fill=(16, 26, 52, 240), outline=CYAN + (210,), width=4)
                draw_centered(draw, "AUTO VIDEO PIPELINE", 740 + dy, F_TAG, CYAN, shadow=False)
                draw_centered(draw, "GitHub Repo", 825 + dy, F_HERO_SM, WHITE)
                draw_centered(draw, "+ Gemini TTS", 920 + dy, F_HERO_SM, VIOLET)
                draw.rounded_rectangle([290, 1028 + dy, W - 290, 1094 + dy], radius=33, fill=EMERALD + (235,))
                draw_centered(draw, "100% FREE", 1041 + dy, F_TAG, (7, 15, 22), shadow=False)
        elif t < 11.95:
            lt = t - 6.45
            draw_centered(draw, "MANUAL EDITING", 265, F_HERO_SM, WHITE)
            draw_centered(draw, "TAKES FOREVER", 350, F_HERO_SM, ROSE)
            for idx, (d, num, title, desc, col) in enumerate([
                (0.6, "01", "Separate Voice-Over", "Slow recording & retakes", ROSE),
                (1.65, "02", "Manual Captions", "Hours typing timestamps", AMBER),
                (2.7, "03", "Timeline Editing", "Complex paid software", VIOLET),
            ]):
                if lt >= d:
                    dx = int((1 - ease_back((lt - d) / 0.45)) * (180 if idx % 2 == 0 else -180))
                    cy = 510 + idx * 225
                    draw.rounded_rectangle([95 + dx, cy, W - 95 + dx, cy + 175], radius=32, fill=CARD_BG, outline=col + (210,), width=3)
                    draw.text((150 + dx, cy + 38), f"{num}  {title}", font=F_CARD, fill=WHITE)
                    draw.text((150 + dx, cy + 102), desc, font=F_SUB, fill=MUTED)
        elif t < 14.95:
            draw_centered(draw, "ONE SIMPLE PIPELINE", 290, F_HERO_SM, CYAN)
            for i, (st, name, desc, col) in enumerate([
                ("STEP 1", "Gemini TTS", "Natural Voice-Over", CYAN),
                ("STEP 2", "faster-whisper", "Auto Subtitles (CPU)", VIOLET),
                ("STEP 3", "FFmpeg", "9:16 Vertical Render", EMERALD),
            ]):
                cy = 505 + i * 260
                draw.rounded_rectangle([130, cy, W - 130, cy + 185], radius=36, fill=(16, 26, 52, 242), outline=col + (230,), width=4)
                draw.text((170, cy + 44), f"{st}  •  {name}", font=F_CARD, fill=WHITE)
                draw.text((170, cy + 114), desc, font=F_SUB, fill=MUTED)
        elif t < 19.20:
            draw.rounded_rectangle([90, 270, W - 90, 1220], radius=44, fill=(14, 24, 48, 238), outline=CYAN + (210,), width=4)
            draw_centered(draw, "STEP 01", 335, F_TAG, CYAN, shadow=False)
            draw_centered(draw, "Gemini TTS", 400, F_HERO_SM, WHITE)
            amp = float(vo_norm[f])
            sx = (W - (28 * 18 + 27 * 10)) // 2
            for b in range(28):
                bh = int(36 + (amp * 240 * (0.45 + 0.55 * abs(math.sin(t * 7.5 + b * 0.55)))))
                draw.rounded_rectangle([sx + b * 28, 785 - bh // 2, sx + b * 28 + 18, 785 + bh // 2], radius=9, fill=CYAN + (240,))
            draw_centered(draw, "Script -> Studio WAV", 1044, F_MONO_LG, WHITE, shadow=False)
        elif t < 24.60:
            draw.rounded_rectangle([90, 270, W - 90, 1220], radius=44, fill=(16, 22, 46, 242), outline=VIOLET + (220,), width=4)
            draw_centered(draw, "STEP 02", 335, F_TAG, VIOLET, shadow=False)
            draw_centered(draw, "faster-whisper", 400, F_HERO_SM, WHITE)
            draw.rounded_rectangle([135, 595, W - 135, 1015], radius=28, fill=(9, 13, 26, 250), outline=(95, 110, 165, 180), width=3)
            draw.text((170, 695), "[00:00 -> 00:06]  Free GitHub + Gemini", font=F_MONO_SM, fill=CYAN)
            draw.text((170, 765), "[00:14 -> 00:19]  Gemini TTS ready", font=F_MONO_SM, fill=EMERALD)
            draw.text((170, 835), "[00:19 -> 00:24]  Subtitles synced!", font=F_MONO_SM, fill=VIOLET)
        elif t < 31.95:
            lt = t - 24.60
            draw.rounded_rectangle([90, 270, W - 90, 1220], radius=44, fill=(12, 26, 40, 240), outline=EMERALD + (220,), width=4)
            draw_centered(draw, "STEP 03", 335, F_TAG, EMERALD, shadow=False)
            draw_centered(draw, "FFmpeg Render", 400, F_HERO_SM, WHITE)
            rp = ease_out(clamp01(lt / 4.8))
            draw.rounded_rectangle([165, 1020, W - 165, 1068], radius=24, fill=(255, 255, 255, 35))
            draw.rounded_rectangle([165, 1020, max(195, int(165 + (W - 330) * rp)), 1068], radius=24, fill=EMERALD + (255,))
            draw_centered(draw, "RENDER COMPLETE • 100% FREE" if rp >= 0.99 else f"Rendering... {int(rp * 100)}%", 1095, F_SUB, EMERALD if rp >= 0.99 else WHITE, shadow=False)
        else:
            pulse = 1.0 + 0.04 * math.sin(t * 7.0)
            bw, bh = int(700 * pulse), int(156 * pulse)
            draw_centered(draw, "TRY IT", 360, F_HERO, WHITE)
            draw_centered(draw, "FOR FREE", 465, F_HERO, EMERALD)
            draw.rounded_rectangle([(W - bw) // 2, 765, (W + bw) // 2, 765 + bh], radius=78, fill=CYAN + (255,), outline=WHITE, width=4)
            draw_centered(draw, CTA_TEXT, 765 + (bh - 66) // 2, F_CTA, (7, 14, 24), shadow=False)
            draw_centered(draw, "FOLLOW FOR TECH TIPS", 1060, F_TAG, WHITE, shadow=False)

        for cs, ce, ct in CAPTIONS:
            if cs <= t < ce:
                draw.rounded_rectangle([72, 1520, W - 72, 1690], radius=30, fill=(8, 12, 24, 222), outline=CYAN + (110,), width=2)
                draw_centered(draw, ct, 1575, F_BN_CAP, WHITE, shadow=True)
                break

        draw_centered(draw, "ffm-video-render  •  Gemini TTS + faster-whisper + FFmpeg", 1745, F_MONO_SM, (150, 170, 205, 175), shadow=False)
        img.alpha_composite(overlay)
        proc.stdin.write(img.convert("RGB").tobytes())

    proc.stdin.close()
    err = proc.stderr.read()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(err.decode("utf-8", errors="ignore"))
    print("Rendered:", OUT_MP4)


if __name__ == "__main__":
    main()
