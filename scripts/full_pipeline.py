import asyncio
import base64
import html
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("REEL_CONFIG", ROOT / "scripts/latest_reel.json"))
OUT_DIR = ROOT / "output"
WORK_DIR = OUT_DIR / "hyperframes_reel"
CLIPS_DIR = OUT_DIR / "clips"
OUT_MP4 = Path(os.environ.get("OUT_MP4", OUT_DIR / "final_reel.mp4"))

for d in (OUT_DIR, WORK_DIR, CLIPS_DIR):
    d.mkdir(parents=True, exist_ok=True)


# Crisp inline SVG Brand & Universal Concept Logo Library
SVG_ICONS = {
    "gemini": ("Gemini", "#4285F4", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 1.5C12.8 7.5 16.5 11.2 22.5 12C16.5 12.8 12.8 16.5 12 22.5C11.2 16.5 7.5 12.8 1.5 12C7.5 11.2 11.2 7.5 12 1.5Z"/></svg>'),
    "github": ("GitHub", "#111827", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.57.1.78-.25.78-.55v-2.16c-3.2.7-3.87-1.36-3.87-1.36-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.76 2.7 1.25 3.36.96.1-.74.4-1.25.73-1.54-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.18-3.08-.12-.29-.51-1.46.11-3.04 0 0 .97-.31 3.16 1.18a10.9 10.9 0 0 1 5.76 0c2.19-1.49 3.16-1.18 3.16-1.18.62 1.58.23 2.75.11 3.04.73.8 1.18 1.83 1.18 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.06.78 2.13v3.16c0 .31.21.66.79.55A11.5 11.5 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z"/></svg>'),
    "video": ("Video", "#F93B00", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="14" height="14" rx="3"/><path d="m16 10 6-3.5v11L16 14"/></svg>'),
    "editor": ("Editor", "#7C3AED", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M8 4l2 6M14 4l2 6"/></svg>'),
    "mic": ("Voice", "#EF4444", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/></svg>'),
    "caption": ("Captions", "#0EA5E9", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="3"/><path d="M10 10.5a2 2 0 1 0 0 3M17 10.5a2 2 0 1 0 0 3"/></svg>'),
    "music": ("Audio", "#10B981", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>'),
    "whatsapp": ("WhatsApp", "#16A34A", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18a8 8 0 0 1-4.1-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8 8 0 1 1 12 20Zm4.4-5.9c-.2-.1-1.4-.7-1.7-.8-.2-.1-.4-.1-.6.1-.2.2-.6.8-.8 1-.1.2-.3.2-.5.1-1.2-.6-2.1-1.2-2.9-2.5-.2-.4.2-.3.6-1.1.1-.2 0-.3 0-.4s-.6-1.4-.8-1.9c-.2-.5-.4-.4-.6-.4h-.5c-.2 0-.5.1-.7.3-.2.3-.9.9-.9 2.2s.9 2.6 1 2.7c.1.2 1.8 2.8 4.4 3.9 1.6.7 2.2.7 3 .6.5-.1 1.4-.6 1.6-1.2.2-.6.2-1.1.1-1.2-.1-.1-.2-.2-.4-.3Z"/></svg>'),
    "telegram": ("Telegram", "#0284C7", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M21.9 4.3a1 1 0 0 0-1.1-.2L2.9 11.2a1 1 0 0 0 .1 1.9l4.4 1.4 1.7 5.3a1 1 0 0 0 1.6.4l2.4-2.2 4.6 3.4a1 1 0 0 0 1.6-.6l3-15.4a1 1 0 0 0-.4-1.1ZM9.8 14.3l8.1-6.7-6.4 8.2-.4 2.4-1.3-3.9Z"/></svg>'),
    "instagram": ("Instagram", "#E1306C", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor"/></svg>'),
    "youtube": ("YouTube", "#DC2626", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M23 7.3a3 3 0 0 0-2.1-2.1C19 4.7 12 4.7 12 4.7s-7 0-8.9.5A3 3 0 0 0 1 7.3 31 31 0 0 0 .5 12a31 31 0 0 0 .5 4.7 3 3 0 0 0 2.1 2.1c1.9.5 8.9.5 8.9.5s7 0 8.9-.5a3 3 0 0 0 2.1-2.1A31 31 0 0 0 23.5 12a31 31 0 0 0-.5-4.7ZM9.7 15.2V8.8l5.8 3.2-5.8 3.2Z"/></svg>'),
    "cloud": ("Cloud", "#0EA5E9", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H7a5 5 0 0 1-.5-9.97A6.5 6.5 0 0 1 19 10a4 4 0 0 1-1.5 9Z"/></svg>'),
    "code": ("Code", "#6366F1", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="m8 6-6 6 6 6M16 6l6 6-6 6M14 4l-4 16"/></svg>'),
    "money": ("Money", "#16A34A", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/></svg>'),
    "chart": ("Growth", "#16A34A", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M3 20h18M7 16v-4M12 16V8M17 16v-7"/></svg>'),
    "plane": ("Travel", "#0284C7", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5Z"/></svg>'),
    "location": ("Location", "#E11D48", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11Z"/><circle cx="12" cy="10" r="2.5"/></svg>'),
    "bolt": ("Auto", "#F59E0B", '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M13 2 3 14h7l-1 8 10-12h-7l1-8Z"/></svg>'),
    "shield": ("Safe", "#0D9488", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 4 5v6c0 5 3.4 9.7 8 11 4.6-1.3 8-6 8-11V5l-8-3Z"/><path d="m9 12 2 2 4-4"/></svg>'),
    "rocket": ("Launch", "#F93B00", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09Z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2Z"/></svg>'),
}

ICON_RULES = [
    ("gemini", ["gemini", "জেমিনি"]),
    ("github", ["github", "গিটহাব", "repo", "রেপো"]),
    ("whatsapp", ["whatsapp", "হোয়াটসঅ্যাপ", "হোয়াটসঅ্যাপ"]),
    ("telegram", ["telegram", "টেলিগ্রাম"]),
    ("instagram", ["instagram", "ইনস্টাগ্রাম"]),
    ("youtube", ["youtube", "ইউটিউব"]),
    ("editor", ["editor", "এডিটর", "edit", "এডিট", "timeline", "ffmpeg", "hyperframes", "রেন্ডার", "render"]),
    ("video", ["video", "ভিডিও", "reel", "রিল", "রিলস", "mp4", "clip", "শুট"]),
    ("mic", ["voice", "ভয়েস", "ভয়েস", "mic", "মাইক", "tts", "audio", "অডিও", "ভয়েসওভার", "ভয়েসওভার"]),
    ("caption", ["caption", "ক্যাপশন", "subtitle", "সাবটাইটেল", "whisper"]),
    ("music", ["bgm", "sfx", "sound", "সাউন্ড", "music", "মিউজিক"]),
    ("plane", ["flight", "ফ্লাইট", "airport", "tour", "ট্যুর", "travel", "europe", "ইউরোপ", "paris", "italy", "swiss", "dubai", "bali", "thailand"]),
    ("location", ["hotel", "হোটেল", "city", "সিটি", "trip", "দেশ", "place", "map"]),
    ("money", ["টাকা", "৳", "income", "ইনকাম", "price", "budget", "বাজেট", "emi", "পেইড", "ফ্রি", "free", "cost", "খরচ"]),
    ("chart", ["growth", "গ্রোথ", "profit", "views", "ভিউ", "reach", "stat", "আয়", "আয়"]),
    ("cloud", ["cloud", "ক্লাউড", "auto", "অটো", "pipeline", "পাইপলাইন"]),
    ("code", ["code", "কোড", "json", "script", "স্ক্রিপ্ট", "python"]),
    ("shield", ["safe", "insurance", "hidden", "হিডেন", "টেনশন", "trust", "guarantee"]),
    ("bolt", ["fast", "দ্রুত", "মিনিটে", "smart", "স্মার্ট", "instant"]),
    ("rocket", ["start", "শুরু", "launch", "grow"]),
]

# Reject generic YouTube outro / subscribe / template videos from Pixabay & Coverr
BANNED_STOCK_TAGS = (
    "subscribe", "outro", "thank you", "thanks for watching", "end screen",
    "intro", "lower third", "green screen", "chroma", "template", "youtube logo",
    "like and subscribe", "follow us", "notification bell", "mockup",
)

ROTATING_CLEAN_KEYWORDS = [
    "coding laptop dark screen",
    "smartphone typing hand",
    "creative desk neon lights",
    "abstract technology network",
    "camera lens studio dark",
    "modern workspace coffee laptop",
]

USED_STOCK_URLS: set[str] = set()


def safe_trim_words(text: str, max_words: int = 5) -> str:
    """Trim strictly on word boundaries so Bengali words are NEVER chopped in half."""
    words = [w for w in str(text).strip().split() if w]
    return " ".join(words[:max_words])


def font_px_for_text(text: str, base_lg: int = 86, base_md: int = 66, base_sm: int = 52, base_xs: int = 44) -> int:
    n = len(str(text).strip())
    if n <= 14:
        return base_lg
    if n <= 26:
        return base_md
    if n <= 40:
        return base_sm
    return base_xs


def detect_scene_icons(scene: dict) -> list[str]:
    explicit = scene.get("icons")
    if isinstance(explicit, list) and explicit:
        return [k for k in explicit if k in SVG_ICONS][:2]
    if scene.get("icon") in SVG_ICONS:
        return [scene["icon"]]
    blob = " ".join([
        str(scene.get("top", "")),
        str(scene.get("hero", "")),
        str(scene.get("sub", "")),
        str(scene.get("sticker", "")),
        " ".join(str(x) for x in scene.get("items", [])),
    ]).lower()
    found = []
    for key, kws in ICON_RULES:
        if any(kw in blob for kw in kws):
            if key not in found:
                found.append(key)
        if len(found) >= 2:
            break
    return found


def build_logo_badges_html(icon_keys: list[str], idx: int, t0: float, tweens: list[str]) -> str:
    if not icon_keys:
        return ""
    chips = []
    for k_i, key in enumerate(icon_keys):
        label, color, svg = SVG_ICONS[key]
        cid = f"lg-{idx}-{k_i}"
        chips.append(
            f'<div class="logo-chip" id="{cid}">'
            f'<span class="logo-ico" style="background:{color}">{svg}</span>'
            f'<span class="logo-name">{html.escape(label)}</span>'
            f'</div>'
        )
        tweens.append(
            f'tl.fromTo("#{cid}", {{scale:0.6,y:-16,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.25,ease:"back.out(2.0)"}}, {round(t0 + 0.05 + k_i * 0.10, 2)});'
        )
    return f'<div class="logo-row">{"".join(chips)}</div>'


def build_mini_ui_widget(icon_keys: list[str], scene_type: str, idx: int, t0: float, dur: float, ac: str, tweens: list[str]) -> str:
    if scene_type in ("player", "clock", "grid", "checklist", "comment", "follow", "video"):
        return ""
    if "editor" in icon_keys:
        wid = f"ed-{idx}"
        ph_id = f"ph-{idx}"
        tweens.append(f'tl.fromTo("#{wid}", {{scale:0.88,y:16,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(1.7)"}}, {round(t0 + 0.24, 2)});')
        tweens.append(f'tl.fromTo("#{ph_id}", {{left:"6%"}}, {{left:"92%",duration:{max(0.8, dur - 0.35):.2f},ease:"none"}}, {round(t0 + 0.28, 2)});')
        return f"""
        <div class="mini-editor" id="{wid}">
          <div class="ed-track"><span class="ed-blk b1"></span><span class="ed-blk b2"></span><span class="ed-blk b3"></span></div>
          <div class="ed-track"><span class="ed-blk b4"></span><span class="ed-blk b5"></span></div>
          <div class="ed-track"><span class="ed-blk b6"></span></div>
          <div class="ed-playhead" id="{ph_id}" style="background:{ac}"></div>
        </div>"""
    if "mic" in icon_keys:
        wid = f"wv-{idx}"
        bars = []
        heights = [38, 72, 50, 92, 60, 84, 44, 96, 56, 78, 42, 68]
        for bi, h in enumerate(heights):
            bid = f"wb-{idx}-{bi}"
            bars.append(f'<span class="wv-bar" id="{bid}" style="height:{h}%;background:{ac}"></span>')
            tweens.append(
                f'tl.fromTo("#{bid}", {{scaleY:0.28}}, {{scaleY:1.05,duration:{0.22 + (bi % 4) * 0.06:.2f},yoyo:true,repeat:7,ease:"sine.inOut"}}, {round(t0 + bi * 0.03, 2)});'
            )
        tweens.append(f'tl.fromTo("#{wid}", {{scale:0.88,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.8)"}}, {round(t0 + 0.22, 2)});')
        return f'<div class="mini-wave" id="{wid}">{"".join(bars)}</div>'
    return ""


def run(cmd, cwd=None, check=True):
    print(f"[CMD] {' '.join(map(str, cmd))}")
    return subprocess.run(cmd, cwd=cwd, check=check)


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    script_txt = ROOT / "scripts/latest_reel_script.txt"
    text = script_txt.read_text(encoding="utf-8").strip() if script_txt.exists() else "Hello world"
    return {
        "badge": os.environ.get("REEL_TITLE", "KINETIC REEL"),
        "brand": "",
        "language": "bn",
        "edge_voice": "bn-BD-PradeepNeural",
        "gemini_voice": "Puck",
        "dark_bg": "#060606",
        "bright_bg": "#FFE11A",
        "accent_color": "#F93B00",
        "dark_accent": "#FFE11A",
        "show_captions": False,
        "auto_scenes": True,
        "voice_script": text,
        "scenes": [],
    }


def get_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return max(1.0, float(res.stdout.strip()))


def generate_tts_edge(text: str, voice: str, out_mp3: Path):
    import edge_tts

    async def _go():
        comm = edge_tts.Communicate(text=text, voice=voice)
        await comm.save(str(out_mp3))

    asyncio.run(_go())


def generate_tts_gemini(text: str, voice: str, out_wav: Path) -> bool:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = OUT_DIR / "gemini_raw.pcm"
        pcm.write_bytes(base64.b64decode(part["data"]))
        run(["ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm), str(out_wav)])
        return out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception as e:
        print(f"[TTS] Gemini TTS unavailable ({e}), falling back to Edge TTS.")
        return False


def build_voiceover(cfg: dict) -> Path:
    mode = os.environ.get("TTS_MODE", "auto").lower()
    raw_wav = OUT_DIR / "voiceover_raw.wav"
    norm_wav = OUT_DIR / "voiceover.wav"
    text = cfg["voice_script"].strip()

    ok = False
    if mode in ("auto", "gemini"):
        ok = generate_tts_gemini(text, cfg.get("gemini_voice", "Puck"), raw_wav)

    if not ok and mode in ("auto", "edge"):
        mp3 = OUT_DIR / "voiceover_edge.mp3"
        generate_tts_edge(text, cfg.get("edge_voice", "bn-BD-PradeepNeural"), mp3)
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(raw_wav)])
        ok = raw_wav.exists() and raw_wav.stat().st_size > 1000

    if not ok:
        raise RuntimeError("Failed to generate voiceover with both Gemini TTS and Edge TTS.")

    run(["ffmpeg", "-y", "-i", str(raw_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", str(norm_wav)])
    return norm_wav


def split_kinetic_chunks(text: str, max_words: int = 4) -> list[str]:
    phrases = [p.strip() for p in re.split(r"[।.!?—–,;:\n]+", text) if p.strip()]
    chunks = []
    for ph in phrases:
        words = ph.split()
        i = 0
        while i < len(words):
            rem = len(words) - i
            take = max_words - 1 if rem == max_words + 1 else min(max_words, rem)
            chunk = " ".join(words[i:i + take]).strip()
            if chunk:
                chunks.append(chunk)
            i += take
    return chunks or [text.strip()]


def build_captions(cfg: dict, duration: float) -> list[dict]:
    if not cfg.get("show_captions", False):
        return []
    chunks = split_kinetic_chunks(cfg["voice_script"], max_words=4)
    total_chars = max(1, sum(len(x) for x in chunks))
    cursor = 0.0
    segs = []
    for idx, ch in enumerate(chunks):
        seg_d = max(0.6, (len(ch) / total_chars) * duration)
        end = duration if idx == len(chunks) - 1 else min(duration, cursor + seg_d)
        segs.append({"start": round(cursor, 2), "end": round(end, 2), "text": ch})
        cursor = end
    return segs


def is_clean_stock_item(tags_text: str) -> bool:
    t = str(tags_text or "").lower()
    return not any(bad in t for bad in BANNED_STOCK_TAGS)


def download_and_normalize_clip(best_url: str, out_mp4: Path, agent: str) -> bool:
    raw_dl = out_mp4.with_suffix(".raw.mp4")
    dl_req = urllib.request.Request(best_url, headers={"User-Agent": agent})
    with urllib.request.urlopen(dl_req, timeout=60) as r:
        raw_dl.write_bytes(r.read())
    run([
        "ffmpeg", "-y", "-i", str(raw_dl),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=contrast=1.08:saturation=1.14:brightness=-0.05,fps=30",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ])
    raw_dl.unlink(missing_ok=True)
    return out_mp4.exists() and out_mp4.stat().st_size > 10000


def fetch_pixabay_clip(keyword: str, out_mp4: Path) -> bool:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key or not keyword:
        return False
    q = urllib.parse.urlencode({"key": api_key, "q": keyword, "per_page": 15, "safesearch": "true", "video_type": "film"})
    url = f"https://pixabay.com/api/videos/?{q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ffm-video-render/7.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for h in data.get("hits", []):
            if not is_clean_stock_item(h.get("tags", "")):
                continue
            vids = h.get("videos", {})
            for tier in ("large", "medium", "small"):
                u = vids.get(tier, {}).get("url")
                if u and u not in USED_STOCK_URLS:
                    USED_STOCK_URLS.add(u)
                    print(f"[STOCK] Pixabay CLEAN hit for '{keyword}' tags='{h.get('tags', '')}'")
                    return download_and_normalize_clip(u, out_mp4, "ffm-video-render/7.0")
    except Exception as e:
        print(f"[PIXABAY] Failed for '{keyword}': {e}")
    return False


def fetch_coverr_clip(keyword: str, out_mp4: Path) -> bool:
    api_key = os.environ.get("COVERR_API_KEY", "").strip()
    if not api_key or not keyword:
        return False
    q = urllib.parse.urlencode({"query": keyword, "page_size": 10})
    url = f"https://api.coverr.co/videos?{q}"
    try:
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "ffm-video-render/7.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for h in data.get("hits", []) or data.get("videos", []):
            meta = f"{h.get('title', '')} {h.get('tags', '')}"
            if not is_clean_stock_item(meta):
                continue
            urls = h.get("urls", {})
            u = urls.get("mp4_download") or urls.get("mp4") or h.get("playback_url")
            if u and u not in USED_STOCK_URLS:
                USED_STOCK_URLS.add(u)
                print(f"[STOCK] Coverr CLEAN hit for '{keyword}'")
                return download_and_normalize_clip(u, out_mp4, "ffm-video-render/7.0")
    except Exception as e:
        print(f"[COVERR] Failed for '{keyword}': {e}")
    return False


def fetch_stock_clip(keyword: str, out_mp4: Path) -> bool:
    """ALWAYS preserves Pixabay + Coverr with strict anti-outro/subscribe filtering and no duplicate clips."""
    if fetch_pixabay_clip(keyword, out_mp4):
        return True
    if fetch_coverr_clip(keyword, out_mp4):
        return True
    return False


def auto_direct_scenes(cfg: dict, total_dur: float) -> list[dict]:
    script = cfg["voice_script"].strip()
    lang = cfg.get("language", "bn")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    target_beats = max(6, min(14, int(round(total_dur / 3.8))))

    if api_key:
        valid_types = "hook, stat, follow, grid, player, clock, checklist, comment, warning, video"
        valid_icons = ", ".join(SVG_ICONS.keys())
        prompt = (
            f"You are a viral vertical 9:16 Reel director. Break this voiceover script (language={lang}) "
            f"into {target_beats} clean, punchy visual beats matched 1:1 to the script meaning. "
            f"RULES:\n"
            f"- NEVER cut words in half. Keep 'top' <= 5 words, 'hero' <= 3 words, 'sub' <= 7 words.\n"
            f"- Mix Kinetic UI cards AND 2-3 real stock video scenes (type='video', bg='video', unique descriptive English keyword WITHOUT words like 'subscribe'/'outro'/'youtube').\n"
            f"- Use 'comment' ONLY on the final CTA scene!\n"
            f"- For 'checklist' or 'grid', ALWAYS provide real meaningful 'items' array (2-4 short items, NEVER 'Item 1').\n"
            f"- Return ONLY a raw JSON array.\n"
            f"Fields: type ({valid_types}), bg ('dark'|'bright'|'video'), weight (0.7..1.4), "
            f"top, hero, sub, sticker, accent_word, keyword, items, active_index, keyword_text, "
            f"icons (1-2 from: {valid_icons}).\n\n"
            f"SCRIPT:\n{script}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.35},
        }
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            txt = re.sub(r"^```json\s*|\s*```$", "", txt, flags=re.I)
            scenes = json.loads(txt)
            if isinstance(scenes, list) and len(scenes) >= 3:
                print(f"[AUTO-DIRECTOR] Gemini planned {len(scenes)} clean hybrid UI + Stock Video beats!")
                return scenes
        except Exception as e:
            print(f"[AUTO-DIRECTOR] Gemini planning fallback reason: {e}")

    # Clean, safe fallback: NEVER chop words, NEVER emit Item 1/2/3, 'comment' ONLY at end!
    raw_parts = [p.strip() for p in re.split(r"[।.!?]+", script) if p.strip()] or [script]
    cycle = ["hook", "video", "stat", "grid", "video", "clock", "warning"]
    out = []
    vid_idx = 0
    for i, part in enumerate(raw_parts):
        is_last = (i == len(raw_parts) - 1)
        st = "comment" if is_last else cycle[i % len(cycle)]
        bg = "video" if st == "video" else ("dark" if i % 2 == 0 else "bright")
        kw = ROTATING_CLEAN_KEYWORDS[vid_idx % len(ROTATING_CLEAN_KEYWORDS)]
        if st == "video":
            vid_idx += 1

        words = part.split()
        top_txt = " ".join(words[:5])
        sub_txt = " ".join(words[5:12]) if len(words) > 5 else ""
        hero_txt = cfg.get("badge", "PRO GUIDE") if i == 0 else safe_trim_words(" ".join(words[:3]), 3)

        sc = {
            "type": st,
            "bg": bg,
            "weight": 1.0,
            "top": top_txt,
            "hero": hero_txt,
            "sub": sub_txt,
            "keyword": kw,
            "keyword_text": cfg.get("cta_keyword", "FILE"),
            "sticker": cfg.get("cta_button", "COMMENT: FILE") if is_last else "",
        }
        if st == "grid":
            # Build real short step pills from the sentence or clean step labels
            sc["items"] = [f"০{k+1}" for k in range(4)]
            sc["hero"] = "স্টেপ বাই স্টেপ"
            sc["active_index"] = min(3, i % 4)
        out.append(sc)
    return out


def schedule_scenes(cfg: dict, total_dur: float) -> list[dict]:
    raw_scenes = cfg.get("scenes") or []
    if cfg.get("auto_scenes", False) or not raw_scenes:
        raw_scenes = auto_direct_scenes(cfg, total_dur)

    weights = [max(0.6, float(sc.get("weight", 1.0))) for sc in raw_scenes]
    tw = sum(weights)
    cursor = 0.0
    out = []
    for i, (sc, w) in enumerate(zip(raw_scenes, weights)):
        dur = (total_dur - cursor) if i == len(raw_scenes) - 1 else (total_dur * (w / tw))
        s = dict(sc)
        s["idx"] = i
        s["start"] = round(cursor, 2)
        s["duration"] = round(max(1.2, dur), 2)
        s["type"] = s.get("type", "hook").lower()
        s["bg"] = s.get("bg", "dark" if i % 2 == 0 else "bright").lower()
        s["vid_src"] = ""
        if s["bg"] == "video" or s["type"] == "video":
            clip_p = CLIPS_DIR / f"scene_{i}.mp4"
            kw = s.get("keyword") or ROTATING_CLEAN_KEYWORDS[i % len(ROTATING_CLEAN_KEYWORDS)]
            if fetch_stock_clip(kw, clip_p):
                dest = WORK_DIR / f"scene_{i}.mp4"
                shutil.copy2(clip_p, dest)
                s["vid_src"] = f"./scene_{i}.mp4"
            else:
                s["bg"] = "dark"
        out.append(s)
        cursor += s["duration"]
    return out


def mix_audio(vo_wav: Path, scenes: list[dict], total_dur: float) -> Path:
    bgm_wav = OUT_DIR / "bgm_track.wav"
    impact_wav = OUT_DIR / "impact.wav"
    whoosh_wav = OUT_DIR / "whoosh.wav"
    pop_wav = OUT_DIR / "pop.wav"
    click_wav = OUT_DIR / "click.wav"
    chime_wav = OUT_DIR / "chime.wav"
    mixed = WORK_DIR / "mixed_audio.m4a"

    bgm_expr = (
        "(0.12*sin(2*PI*110*t)*(0.5+0.5*max(0,sin(2*PI*2.0*t))))"
        "+(0.06*sin(2*PI*220*t)+0.05*sin(2*PI*261.63*t)+0.045*sin(2*PI*329.63*t))"
        "+(0.03*sin(2*PI*523.25*t)*pow(0.5+0.5*sin(2*PI*4.0*t),4))"
    )
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc='{bgm_expr}':s=48000:d={total_dur:.2f}",
        "-af", f"lowpass=f=1900,aecho=0.8:0.86:110:0.18,afade=t=in:st=0:d=0.45,afade=t=out:st={max(0.4, total_dur - 1.3):.2f}:d=1.3,volume=0.52",
        "-ac", "2", str(bgm_wav),
    ])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "aevalsrc='0.78*sin(2*PI*(118*exp(-4.8*t)+38)*t)*exp(-5.0*t)':s=48000:d=0.52", "-af", "lowpass=f=480,volume=0.65", "-ac", "2", str(impact_wav)])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.28:c=pink:r=48000:a=0.75", "-af", "bandpass=f=1250:w=950,afade=t=in:st=0:d=0.07,afade=t=out:st=0.08:d=0.20,volume=0.62", "-ac", "2", str(whoosh_wav)])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "aevalsrc='0.72*sin(2*PI*(860-480*t)*t)*exp(-34*t)':s=48000:d=0.08", "-af", "volume=0.48", "-ac", "2", str(pop_wav)])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "aevalsrc='0.8*sin(2*PI*1600*t)*exp(-70*t)':s=48000:d=0.045", "-af", "volume=0.45", "-ac", "2", str(click_wav)])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "aevalsrc='0.28*(sin(2*PI*523.25*t)+sin(2*PI*659.25*t)+sin(2*PI*783.99*t)+sin(2*PI*1046.5*t))*exp(-4.5*t)':s=48000:d=0.68", "-af", "volume=0.55", "-ac", "2", str(chime_wav)])

    inputs = ["-i", str(vo_wav), "-i", str(bgm_wav), "-i", str(impact_wav)]
    fc_parts = ["[0:a]volume=1.18[vo]", "[1:a]volume=0.22[bg]", "[2:a]adelay=0|0,volume=0.52[imp]"]
    labels = ["[vo]", "[bg]", "[imp]"]
    ni = 3

    def add_cue(wav: Path, sec: float, vol: float, tag: str):
        nonlocal ni
        if sec < 0 or sec >= total_dur:
            return
        inputs.extend(["-i", str(wav)])
        ms = int(sec * 1000)
        lbl = f"{tag}{ni}"
        fc_parts.append(f"[{ni}:a]adelay={ms}|{ms},volume={vol:.2f}[{lbl}]")
        labels.append(f"[{lbl}]")
        ni += 1

    for sc in scenes:
        t0 = sc["start"]
        st = sc["type"]
        if sc["idx"] > 0:
            add_cue(whoosh_wav, max(0.0, t0 - 0.09), 0.48, "wh")
        if st == "follow":
            add_cue(click_wav, t0 + 0.65, 0.55, "ck")
            add_cue(pop_wav, t0 + 1.05, 0.44, "pp")
        elif st == "grid":
            for k in range(min(4, len(sc.get("items", [])))):
                add_cue(pop_wav, t0 + 0.25 + k * 0.16, 0.34, "gp")
            add_cue(chime_wav, t0 + 1.15, 0.32, "gc")
        elif st == "checklist":
            for k in range(min(3, len(sc.get("items", [])))):
                add_cue(pop_wav, t0 + 0.28 + k * 0.32, 0.40, "cp")
        elif st == "comment":
            kw = sc.get("keyword_text", "FILE")
            for k in range(min(6, len(kw))):
                add_cue(click_wav, t0 + 0.45 + k * 0.12, 0.42, "tk")
            add_cue(chime_wav, t0 + 1.25, 0.40, "ch")
        elif st == "warning":
            add_cue(impact_wav, t0, 0.38, "wi")
        else:
            add_cue(pop_wav, t0 + 0.18, 0.36, "sp")

    fc_parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.92,loudnorm=I=-15:TP=-1.2:LRA=10[out]")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc_parts), "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    return mixed


def render_accent_text(text: str, accent_word: str, color: str) -> str:
    esc = html.escape(text)
    if accent_word and accent_word in text:
        aw = html.escape(accent_word)
        return esc.replace(aw, f'<span style="color:{color}">{aw}</span>', 1)
    return esc


def build_hyperframes_html(cfg: dict, scenes: list[dict], captions: list[dict], total_dur: float):
    dark_bg = html.escape(cfg.get("dark_bg", "#060606"))
    bright_bg = html.escape(cfg.get("bright_bg", "#FFE11A"))
    accent = html.escape(cfg.get("accent_color", "#F93B00"))
    dark_accent = html.escape(cfg.get("dark_accent", "#FFE11A"))
    brand = html.escape(cfg.get("brand", ""))

    scene_html = []
    tweens = [f'tl.to("#prog", {{ width: "100%", duration: {total_dur:.2f}, ease: "none" }}, 0);']

    for s in scenes:
        i = s["idx"]
        t0 = s["start"]
        dur = s["duration"]
        st = s["type"]
        is_dark = s["bg"] == "dark" or bool(s["vid_src"])
        bg_cls = "bg-dark" if is_dark else "bg-bright"
        ac = dark_accent if is_dark else accent
        fg = "#FFFFFF" if is_dark else "#0A0A0A"
        fg_muted = "#E5E7EB" if is_dark else "#1F2937"

        top = str(s.get("top", "")).strip()
        hero = str(s.get("hero", "")).strip()
        sub = str(s.get("sub", "")).strip()
        sticker = str(s.get("sticker", "")).strip()
        acc_w = str(s.get("accent_word", "")).strip()

        top_fs = font_px_for_text(top, 70, 58, 48, 42)
        hero_fs = font_px_for_text(hero, 92, 68, 54, 46)

        icon_keys = detect_scene_icons(s)
        logos_html = build_logo_badges_html(icon_keys, i, t0, tweens)
        mini_ui_html = build_mini_ui_widget(icon_keys, st, i, t0, dur, ac, tweens)

        bg_layer = (
            f'<video id="vid-{i}" class="bg-vid" src="{s["vid_src"]}" muted playsinline preload="auto" loop></video><div class="vid-shade"></div>'
            if s["vid_src"] else f'<div class="orb orb-a"></div><div class="orb orb-b"></div>'
        )
        if s["vid_src"]:
            tweens.append(f'tl.fromTo("#vid-{i}", {{scale:1.0}}, {{scale:1.09, duration:{dur:.2f}, ease:"none"}}, {t0});')

        if i > 0 and s["bg"] != scenes[i - 1]["bg"] and not s["vid_src"]:
            tweens.append(f'tl.fromTo("#scene-{i}", {{clipPath:"circle(0% at 50% 50%)"}}, {{clipPath:"circle(150% at 50% 50%)", duration:0.38, ease:"power3.out"}}, {t0});')

        inner = ""
        if st == "hook":
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              {f'<div class="k-hero" id="kh-{i}" style="color:{ac};font-size:{hero_fs}px">{html.escape(hero)}</div>' if hero else ''}
              {mini_ui_html}
              {f'<div class="k-sticker" id="ks-{i}" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
              {f'<div class="k-sub" id="kb-{i}" style="color:{fg_muted}">{html.escape(sub)}</div>' if sub else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-26,opacity:0}}, {{y:0,opacity:1,duration:0.25,ease:"power3.out"}}, {t0});' if top else '',
                f'tl.fromTo("#kh-{i}", {{scale:0.80,opacity:0}}, {{scale:1,opacity:1,duration:0.28,ease:"back.out(1.8)"}}, {round(t0+0.08,2)});' if hero else '',
                f'tl.fromTo("#ks-{i}", {{rotation:-7,scale:0.75,opacity:0}}, {{rotation:-2,scale:1,opacity:1,duration:0.28,ease:"back.out(2.0)"}}, {round(t0+0.20,2)});' if sticker else '',
                f'tl.fromTo("#kb-{i}", {{y:18,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power2.out"}}, {round(t0+0.30,2)});' if sub else '',
            ])

        elif st == "stat":
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="ui-stat-card" id="sc-{i}">
                <div class="stat-val" style="color:{ac};font-size:{hero_fs}px">{html.escape(hero)}</div>
                {f'<div class="stat-sub">{html.escape(sub)}</div>' if sub else ''}
              </div>
              {mini_ui_html}
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-22,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power3.out"}}, {t0});' if top else '',
                f'tl.fromTo("#sc-{i}", {{scale:0.84,y:28,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.30,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.26,ease:"back.out(1.9)"}}, {round(t0+0.24,2)});' if sticker else '',
            ])

        elif st == "follow":
            b1 = s.get("button_before", "Follow")
            b2 = s.get("button_after", "✓ Following")
            sv = s.get("save_label", "Reel Save")
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="follow-wrap">
                <div class="ui-btn-follow" id="fb1-{i}" style="background:{ac}">+ {html.escape(b1)}</div>
                <div class="ui-btn-following" id="fb2-{i}" style="background:{ac}">{html.escape(b2)}</div>
              </div>
              <div class="ui-btn-save" id="fs-{i}">🔖 {html.escape(sv)}</div>
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power3.out"}}, {t0});' if top else '',
                f'tl.fromTo("#fb1-{i}", {{scale:0.82,opacity:0}}, {{scale:1,opacity:1,duration:0.26,ease:"back.out(1.8)"}}, {round(t0+0.08,2)});',
                f'tl.to("#fb1-{i}", {{scale:0.88,opacity:0,duration:0.14}}, {round(t0+0.62,2)});',
                f'tl.fromTo("#fb2-{i}", {{scale:0.82,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(2.0)"}}, {round(t0+0.66,2)});',
                f'tl.fromTo("#fs-{i}", {{y:30,opacity:0,scale:0.88}}, {{y:0,opacity:1,scale:1,duration:0.28,ease:"back.out(1.8)"}}, {round(t0+0.96,2)});',
            ])

        elif st == "grid":
            items = s.get("items", ["০১", "০২", "০৩", "০৪"])
            active_idx = int(s.get("active_index", min(len(items) - 1, 1)))
            tiles_html = ""
            for ti, lbl in enumerate(items[:4]):
                is_act = (ti == active_idx)
                cls = "grid-tile tile-active" if is_act else "grid-tile"
                ico = "✓" if is_act else "●"
                tiles_html += f'<div class="{cls}" id="gt-{i}-{ti}"><span class="tile-dot" style="background:{ac}">{ico}</span><span class="tile-lbl">{html.escape(lbl)}</span></div>'
                tweens.append(f'tl.fromTo("#gt-{i}-{ti}", {{scale:0.68,y:22,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.24,ease:"back.out(1.8)"}}, {round(t0+0.14+ti*0.13,2)});')
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              {f'<div class="k-mid" id="km-{i}" style="color:{ac}">{html.escape(hero)}</div>' if hero else ''}
              <div class="tile-grid">{tiles_html}</div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#km-{i}", {{scale:0.86,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.7)"}}, {round(t0+0.06,2)});' if hero else '',
                f'tl.fromTo("#gt-{i}-{active_idx}", {{backgroundColor:"#FFFFFF",color:"#0A0A0A"}}, {{backgroundColor:"#0A0A0A",color:"#FFFFFF",scale:1.05,duration:0.26,ease:"back.out(1.8)"}}, {round(t0+1.05,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.25,ease:"back.out(1.8)"}}, {round(t0+1.15,2)});' if sticker else '',
            ])

        elif st == "player":
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="ui-player" id="pl-{i}">
                <div class="player-screen"><div class="play-btn" id="pb-{i}" style="background:{ac}">▶</div></div>
                <div class="player-bar"><div class="player-fill" id="pf-{i}" style="background:{ac}"></div></div>
                <div class="player-meta">{html.escape(sub or hero)}</div>
              </div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#pl-{i}", {{scale:0.84,y:28,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.28,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#pb-{i}", {{scale:0.9}}, {{scale:1.12,duration:0.45,yoyo:true,repeat:4,ease:"sine.inOut"}}, {round(t0+0.3,2)});',
                f'tl.to("#pf-{i}", {{width:"92%",duration:{max(0.8,dur-0.5):.2f},ease:"none"}}, {round(t0+0.35,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.8,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.8)"}}, {round(t0+0.42,2)});' if sticker else '',
            ])

        elif st == "clock":
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="clock-face" id="cf-{i}">
                <div class="clock-hand" id="ch-{i}" style="background:{ac}"></div>
                <div class="clock-hand-short"></div>
                <div class="clock-center"></div>
              </div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
              {f'<div class="k-hero-dark" id="kh-{i}" style="color:{fg};font-size:{hero_fs}px">{html.escape(hero)}</div>' if hero else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#cf-{i}", {{scale:0.72,opacity:0}}, {{scale:1,opacity:1,duration:0.28,ease:"back.out(1.9)"}}, {round(t0+0.06,2)});',
                f'tl.fromTo("#ch-{i}", {{rotation:0}}, {{rotation:330,duration:{max(0.9,dur-0.3):.2f},ease:"power1.inOut"}}, {round(t0+0.15,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.9)"}}, {round(t0+0.26,2)});' if sticker else '',
                f'tl.fromTo("#kh-{i}", {{y:20,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power3.out"}}, {round(t0+0.34,2)});' if hero else '',
            ])

        elif st == "checklist":
            items = [x for x in s.get("items", []) if str(x).strip() and not str(x).startswith("Item ")]
            if not items:
                items = [sub or hero or top]
            rows_html = ""
            for ci, item in enumerate(items[:4]):
                row_icons = detect_scene_icons({"top": item})
                if row_icons:
                    _, rc, rsvg = SVG_ICONS[row_icons[0]]
                    ico_html = f'<span class="check-ico" style="background:{rc}">{rsvg}</span>'
                else:
                    ico_html = f'<span class="check-ico" style="background:{ac}">✓</span>'
                rows_html += f'<div class="check-row" id="cr-{i}-{ci}">{ico_html}<span class="check-txt">{html.escape(item)}</span><span class="check-end">✔</span></div>'
                tweens.append(f'tl.fromTo("#cr-{i}-{ci}", {{x:-40,opacity:0}}, {{x:0,opacity:1,duration:0.26,ease:"back.out(1.6)"}}, {round(t0+0.18+ci*0.26,2)});')
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="check-stack">{rows_html}</div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,y:20,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(1.9)"}}, {round(t0+0.25+len(items[:4])*0.26,2)});' if sticker else '',
            ])

        elif st == "comment":
            kw = s.get("keyword_text", "FILE")
            letters = "".join(f'<span class="ty-ch" id="ty-{i}-{k}">{html.escape(ch)}</span>' for k, ch in enumerate(kw))
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="comment-box" id="cbx-{i}">
                <div class="comment-input">{letters}<span class="cursor" style="background:{ac}"></span></div>
                <div class="send-btn" id="sbx-{i}" style="background:{ac}">➤</div>
              </div>
              <div class="added-pill" id="ap-{i}">✓ {html.escape(sticker or "Setup Link Sent!")}</div>
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#cbx-{i}", {{scale:0.84,y:24,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#ap-{i}", {{scale:0.74,y:22,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(2.0)"}}, {round(t0+1.15,2)});',
                f'tl.fromTo("#sbx-{i}", {{scale:0.9}}, {{scale:1.12,duration:0.18,yoyo:true,repeat:2}}, {round(t0+1.05,2)});',
            ])
            for k in range(len(kw)):
                tweens.append(f'tl.fromTo("#ty-{i}-{k}", {{opacity:0}}, {{opacity:1,duration:0.05}}, {round(t0+0.42+k*0.11,2)});')

        elif st == "warning":
            inner = f"""
            <div class="stage">
              {logos_html}
              {f'<div class="k-top" id="kt-{i}" style="color:{fg};font-size:{top_fs}px">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="warn-card" id="wc-{i}" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">
                <div class="warn-icon">⚠</div>
                <div class="warn-text" style="font-size:{min(hero_fs, 62)}px">{html.escape(hero)}</div>
              </div>
              {mini_ui_html}
              {f'<div class="k-sub" id="kb-{i}" style="color:{fg_muted}">{html.escape(sub)}</div>' if sub else ''}
              {f'<div class="pill-cta" id="sp-{i}" style="background:#F93B00;color:#FFFFFF">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#wc-{i}", {{scale:0.74,rotation:-2.5,opacity:0}}, {{scale:1,rotation:0,opacity:1,duration:0.28,ease:"back.out(2.0)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#kb-{i}", {{y:18,opacity:0}}, {{y:0,opacity:1,duration:0.22}}, {round(t0+0.24,2)});' if sub else '',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.26,ease:"back.out(1.8)"}}, {round(t0+0.38,2)});' if sticker else '',
            ])

        else:  # video
            inner = f"""
            <div class="stage">
              {logos_html}
              <div class="video-card" id="vc-{i}" style="border-color:{ac}">
                {f'<div class="badge-pill" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">{html.escape(top)}</div>' if top else ''}
                <div class="k-hero-vid" style="color:#FFFFFF;font-size:{min(hero_fs, 64)}px">{html.escape(hero)}</div>
                {f'<div class="k-sub" style="color:#E5E7EB">{html.escape(sub)}</div>' if sub else ''}
              </div>
            </div>"""
            tweens.append(f'tl.fromTo("#vc-{i}", {{scale:0.86,y:32,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.28,ease:"back.out(1.7)"}}, {t0});')

        scene_html.append(f"""
        <div class="clip scene {bg_cls}" id="scene-{i}" data-start="{t0}" data-duration="{dur}" data-track-index="1" style="z-index:{i + 1}">
          {bg_layer}
          {inner}
        </div>""")

    cap_html = []
    for ci, c in enumerate(captions):
        cd = max(0.32, round(c["end"] - c["start"], 2))
        cap_html.append(
            f'<div class="clip cap-box" id="cap-{ci}" data-start="{c["start"]}" data-duration="{cd}" data-track-index="4">'
            f'<div class="cap-pill" id="caps-{ci}">{html.escape(c["text"])}</div></div>'
        )
        tweens.append(f'tl.fromTo("#caps-{ci}", {{scale:0.85,y:12,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.14,ease:"back.out(1.9)"}}, {c["start"]});')

    tweens_clean = [t for t in tweens if t]

    doc = f"""<!doctype html>
<html lang="{html.escape(cfg.get('language', 'bn'))}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=1080, height=1920">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: {dark_bg}; font-family: "Noto Sans Bengali", "DejaVu Sans", sans-serif; }}
    #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; }}
    .scene {{ position: absolute; inset: 0; width: 1080px; height: 1920px; overflow: hidden; }}
    .bg-dark {{ background: {dark_bg}; }}
    .bg-bright {{ background: {bright_bg}; }}
    .orb {{ position: absolute; border-radius: 50%; filter: blur(95px); opacity: 0.42; }}
    .bg-dark .orb-a {{ width: 620px; height: 620px; top: -120px; right: -140px; background: #ffffff; opacity: 0.16; }}
    .bg-dark .orb-b {{ width: 640px; height: 640px; bottom: -140px; left: -160px; background: {accent}; opacity: 0.24; }}
    .bg-bright .orb-a {{ width: 660px; height: 660px; top: -140px; right: -160px; background: #ffffff; opacity: 0.45; }}
    .bg-bright .orb-b {{ width: 600px; height: 600px; bottom: -160px; left: -140px; background: {accent}; opacity: 0.14; }}
    .bg-vid {{ position: absolute; inset: 0; width: 1080px; height: 1920px; object-fit: cover; }}
    .vid-shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.52) 0%, rgba(0,0,0,0.40) 45%, rgba(0,0,0,0.85) 100%); }}
    .prog-top {{ position: absolute; top: 0; left: 0; right: 0; height: 14px; background: rgba(0,0,0,0.16); z-index: 99; }}
    .prog-fill {{ width: 0%; height: 100%; background: {accent}; }}
    .brand-tag {{ position: absolute; top: 72px; left: 50%; transform: translateX(-50%); padding: 10px 28px; border-radius: 999px; background: rgba(10,10,10,0.84); color: #FFFFFF; font-size: 24px; font-weight: 800; letter-spacing: 2px; z-index: 98; white-space: nowrap; }}
    .stage {{ position: relative; z-index: 4; width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 150px 72px 170px 72px; text-align: center; gap: 36px; }}
    .logo-row {{ display: flex; flex-wrap: wrap; gap: 18px; justify-content: center; align-items: center; }}
    .logo-chip {{ display: flex; align-items: center; gap: 14px; background: #FFFFFF; color: #0A0A0A; padding: 11px 24px 11px 12px; border-radius: 999px; box-shadow: 0 14px 34px rgba(0,0,0,0.22); }}
    .logo-ico {{ width: 48px; height: 48px; border-radius: 50%; color: #FFFFFF; display: flex; align-items: center; justify-content: center; padding: 9px; }}
    .logo-ico svg {{ width: 100%; height: 100%; }}
    .logo-name {{ font-size: 28px; font-weight: 900; }}
    .mini-editor {{ position: relative; width: 760px; background: rgba(15,23,42,0.94); border: 2px solid rgba(255,255,255,0.20); border-radius: 24px; padding: 20px 22px; display: flex; flex-direction: column; gap: 12px; box-shadow: 0 20px 48px rgba(0,0,0,0.34); overflow: hidden; flex-shrink: 0; }}
    .ed-track {{ display: flex; gap: 10px; height: 30px; width: 100%; }}
    .ed-blk {{ border-radius: 9px; height: 100%; }}
    .b1 {{ width: 32%; background: #3B82F6; }} .b2 {{ width: 42%; background: #06B6D4; }} .b3 {{ width: 22%; background: #8B5CF6; }}
    .b4 {{ width: 54%; background: #F59E0B; }} .b5 {{ width: 42%; background: #F93B00; }} .b6 {{ width: 88%; background: #10B981; }}
    .ed-playhead {{ position: absolute; top: 8px; bottom: 8px; width: 6px; border-radius: 99px; box-shadow: 0 0 16px rgba(255,255,255,0.85); }}
    .mini-wave {{ width: 600px; height: 104px; background: rgba(15,23,42,0.90); border: 2px solid rgba(255,255,255,0.18); border-radius: 26px; padding: 16px 32px; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0; }}
    .wv-bar {{ flex: 1; border-radius: 99px; transform-origin: center center; }}
    .k-top {{ font-weight: 900; line-height: 1.28; max-width: 920px; overflow-wrap: break-word; }}
    .k-mid {{ font-size: 56px; font-weight: 900; line-height: 1.22; }}
    .k-hero {{ font-weight: 900; line-height: 1.18; max-width: 900px; overflow-wrap: break-word; text-shadow: 0 10px 26px rgba(0,0,0,0.22); }}
    .k-hero-dark {{ font-weight: 900; line-height: 1.2; max-width: 900px; overflow-wrap: break-word; }}
    .k-hero-vid {{ font-weight: 900; line-height: 1.25; overflow-wrap: break-word; }}
    .k-sticker {{ display: inline-block; font-size: 48px; font-weight: 900; padding: 18px 42px; border-radius: 24px; box-shadow: 0 20px 44px rgba(0,0,0,0.28); max-width: 900px; }}
    .k-sub {{ font-size: 40px; font-weight: 700; line-height: 1.38; max-width: 860px; overflow-wrap: break-word; }}
    .pill-cta {{ display: inline-block; font-size: 42px; font-weight: 900; padding: 20px 48px; border-radius: 999px; box-shadow: 0 16px 38px rgba(0,0,0,0.24); }}
    .ui-stat-card {{ width: 100%; max-width: 860px; background: #FFFFFF; border-radius: 40px; padding: 52px 44px; box-shadow: 0 28px 64px rgba(0,0,0,0.18); display: flex; flex-direction: column; gap: 18px; }}
    .stat-val {{ font-weight: 900; line-height: 1.18; overflow-wrap: break-word; }}
    .stat-sub {{ font-size: 40px; font-weight: 800; color: #0A0A0A; line-height: 1.35; }}
    .follow-wrap {{ position: relative; width: 620px; height: 150px; display: flex; align-items: center; justify-content: center; }}
    .ui-btn-follow, .ui-btn-following {{ position: absolute; color: #FFFFFF; font-size: 56px; font-weight: 900; padding: 26px 62px; border-radius: 999px; box-shadow: 0 20px 46px rgba(249,59,0,0.36); white-space: nowrap; }}
    .ui-btn-save {{ background: #FFFFFF; color: #0A0A0A; font-size: 48px; font-weight: 900; padding: 22px 54px; border-radius: 999px; box-shadow: 0 18px 42px rgba(0,0,0,0.14); }}
    .tile-grid {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 24px; max-width: 820px; }}
    .grid-tile {{ width: 250px; background: #FFFFFF; color: #0A0A0A; border-radius: 30px; padding: 30px 18px; display: flex; flex-direction: column; align-items: center; gap: 14px; box-shadow: 0 16px 38px rgba(0,0,0,0.14); }}
    .tile-dot {{ width: 60px; height: 60px; border-radius: 16px; color: #FFFFFF; font-size: 30px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
    .tile-lbl {{ font-size: 40px; font-weight: 900; }}
    .ui-player {{ width: 100%; max-width: 880px; background: #FFFFFF; border-radius: 36px; padding: 24px; box-shadow: 0 24px 58px rgba(0,0,0,0.32); }}
    .player-screen {{ width: 100%; height: 370px; background: #0B0B0B; border-radius: 24px; display: flex; align-items: center; justify-content: center; }}
    .play-btn {{ width: 120px; height: 120px; border-radius: 32px; color: #FFFFFF; font-size: 52px; display: flex; align-items: center; justify-content: center; padding-left: 10px; }}
    .player-bar {{ width: 100%; height: 14px; background: #E5E7EB; border-radius: 99px; margin: 20px 0 16px 0; overflow: hidden; }}
    .player-fill {{ width: 12%; height: 100%; border-radius: 99px; }}
    .player-meta {{ font-size: 34px; font-weight: 800; color: #111827; text-align: left; padding: 0 8px 4px 8px; }}
    .clock-face {{ position: relative; width: 310px; height: 310px; border-radius: 50%; background: #FFFFFF; border: 14px solid #0A0A0A; box-shadow: 0 24px 56px rgba(0,0,0,0.18); flex-shrink: 0; }}
    .clock-hand {{ position: absolute; left: 50%; top: 50%; width: 12px; height: 108px; margin-left: -6px; margin-top: -108px; transform-origin: bottom center; border-radius: 99px; }}
    .clock-hand-short {{ position: absolute; left: 50%; top: 50%; width: 14px; height: 74px; margin-left: -7px; margin-top: -74px; background: #0A0A0A; transform-origin: bottom center; transform: rotate(25deg); border-radius: 99px; }}
    .clock-center {{ position: absolute; left: 50%; top: 50%; width: 26px; height: 26px; margin: -13px 0 0 -13px; border-radius: 50%; background: #0A0A0A; }}
    .check-stack {{ width: 100%; max-width: 880px; display: flex; flex-direction: column; gap: 22px; }}
    .check-row {{ background: #FFFFFF; border-radius: 26px; padding: 22px 30px; display: flex; align-items: center; gap: 22px; box-shadow: 0 14px 36px rgba(0,0,0,0.14); }}
    .check-ico {{ width: 64px; height: 64px; border-radius: 16px; color: #FFFFFF; font-size: 32px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0; padding: 14px; }}
    .check-ico svg {{ width: 100%; height: 100%; }}
    .check-txt {{ flex: 1; text-align: left; font-size: 38px; font-weight: 800; color: #0A0A0A; line-height: 1.3; }}
    .check-end {{ color: {accent}; font-size: 34px; font-weight: 900; }}
    .comment-box {{ width: 100%; max-width: 860px; background: #FFFFFF; border-radius: 999px; padding: 20px 24px 20px 46px; display: flex; align-items: center; justify-content: space-between; box-shadow: 0 24px 56px rgba(0,0,0,0.16); }}
    .comment-input {{ display: flex; align-items: center; font-size: 62px; font-weight: 900; color: #0A0A0A; letter-spacing: 2px; }}
    .ty-ch {{ display: inline-block; opacity: 0; }}
    .cursor {{ display: inline-block; width: 7px; height: 58px; margin-left: 8px; border-radius: 4px; }}
    .send-btn {{ width: 98px; height: 98px; border-radius: 50%; color: #FFFFFF; font-size: 44px; display: flex; align-items: center; justify-content: center; }}
    .added-pill {{ background: #FFFFFF; color: #0A0A0A; font-size: 46px; font-weight: 900; padding: 18px 46px; border-radius: 999px; box-shadow: 0 16px 36px rgba(0,0,0,0.14); }}
    .warn-card {{ border-radius: 38px; padding: 44px 52px; box-shadow: 0 22px 56px rgba(0,0,0,0.42); max-width: 860px; }}
    .warn-icon {{ font-size: 74px; margin-bottom: 12px; }}
    .warn-text {{ font-weight: 900; line-height: 1.24; overflow-wrap: break-word; }}
    .video-card {{ background: rgba(7,12,24,0.86); border: 3px solid; border-radius: 38px; padding: 48px 42px; max-width: 900px; box-shadow: 0 26px 64px rgba(0,0,0,0.52); display: flex; flex-direction: column; align-items: center; gap: 22px; }}
    .badge-pill {{ display: inline-block; font-size: 28px; font-weight: 900; padding: 10px 28px; border-radius: 999px; line-height: 1.25; }}
    .cap-box {{ position: absolute; left: 56px; right: 56px; bottom: 130px; z-index: 95; text-align: center; }}
    .cap-pill {{ display: inline-block; background: rgba(5,5,5,0.9); color: #FFFFFF; font-size: 44px; font-weight: 900; padding: 16px 34px; border-radius: 22px; }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="kinetic-reel" data-start="0" data-duration="{total_dur:.2f}" data-width="1080" data-height="1920">
    <div class="prog-top"><div class="prog-fill" id="prog"></div></div>
    {f'<div class="brand-tag">{brand}</div>' if brand else ''}
    {''.join(scene_html)}
    {''.join(cap_html)}
    <audio id="main-audio" src="./mixed_audio.m4a" data-start="0" data-duration="{total_dur:.2f}"></audio>
  </div>
  <script src="./gsap.min.js"></script>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join(tweens_clean)}
    window.__timelines["kinetic-reel"] = tl;
  </script>
</body>
</html>
"""
    (WORK_DIR / "index.html").write_text(doc, encoding="utf-8")


def render_with_hyperframes() -> bool:
    if not shutil.which("hyperframes"):
        return False
    try:
        if not (WORK_DIR / "gsap.min.js").exists():
            run(["npm", "init", "-y"], cwd=WORK_DIR)
            run(["npm", "install", "--no-audit", "--no-fund", "gsap"], cwd=WORK_DIR)
            shutil.copy2(WORK_DIR / "node_modules/gsap/dist/gsap.min.js", WORK_DIR / "gsap.min.js")
        run(["hyperframes", "render", "--output", str(OUT_MP4), "--fps", "30", "--quality", "delivery"], cwd=WORK_DIR)
        return OUT_MP4.exists() and OUT_MP4.stat().st_size > 20000
    except Exception as e:
        print(f"[HYPERFRAMES] Render failed ({e})")
        return False


def main():
    cfg = load_config()
    print(f"[PIPELINE] Kinetic Engine v7 (Clean Stock Filter + Word-Safe Auto-Scale + Zero Overlap) | Badge: {cfg.get('badge')}")
    vo_wav = build_voiceover(cfg)
    total_dur = round(get_duration(vo_wav) + 0.5, 2)
    print(f"[PIPELINE] Voiceover ready: {total_dur:.2f}s")
    captions = build_captions(cfg, total_dur)
    scenes = schedule_scenes(cfg, total_dur)
    mixed_audio = mix_audio(vo_wav, scenes, total_dur)
    build_hyperframes_html(cfg, scenes, captions, total_dur)
    if not render_with_hyperframes():
        raise RuntimeError("HyperFrames render failed — check browser/node logs.")
    print(f"[DONE] Clean Pro Kinetic Reel v7 rendered -> {OUT_MP4}")


if __name__ == "__main__":
    main()
