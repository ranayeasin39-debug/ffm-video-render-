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
        "voice_script": text,
        "scenes": [{"type": "hook", "bg": "dark", "top": os.environ.get("REEL_TITLE", "REEL"), "hero": text[:28], "sticker": ""}],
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


def fetch_pixabay_clip(keyword: str, out_mp4: Path) -> bool:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key or not keyword:
        return False
    q = urllib.parse.urlencode({"key": api_key, "q": keyword, "per_page": 5, "safesearch": "true"})
    url = f"https://pixabay.com/api/videos/?{q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ffm-video-render/4.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        best_url = None
        for h in data.get("hits", []):
            vids = h.get("videos", {})
            for tier in ("large", "medium", "small"):
                u = vids.get(tier, {}).get("url")
                if u:
                    best_url = u
                    break
            if best_url:
                break
        if not best_url:
            return False
        raw_dl = out_mp4.with_suffix(".raw.mp4")
        dl_req = urllib.request.Request(best_url, headers={"User-Agent": "ffm-video-render/4.0"})
        with urllib.request.urlopen(dl_req, timeout=60) as r:
            raw_dl.write_bytes(r.read())
        run([
            "ffmpeg", "-y", "-i", str(raw_dl),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=contrast=1.08:saturation=1.14:brightness=-0.03,fps=30",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            str(out_mp4),
        ])
        raw_dl.unlink(missing_ok=True)
        return out_mp4.exists() and out_mp4.stat().st_size > 10000
    except Exception as e:
        print(f"[PIXABAY] Skipping clip for '{keyword}': {e}")
        return False


def schedule_scenes(cfg: dict, total_dur: float) -> list[dict]:
    raw_scenes = cfg.get("scenes") or []
    if not raw_scenes:
        raw_scenes = [{
            "type": "hook", "bg": "dark",
            "top": cfg.get("badge", "REEL"),
            "hero": cfg.get("brand", "START NOW"),
            "sticker": cfg.get("cta_button", 'COMMENT "FILE"'),
        }]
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
            if fetch_pixabay_clip(s.get("keyword", ""), clip_p):
                dest = WORK_DIR / f"scene_{i}.mp4"
                shutil.copy2(clip_p, dest)
                s["vid_src"] = f"./scene_{i}.mp4"
            else:
                s["bg"] = "dark"
        out.append(s)
        cursor += s["duration"]
    return out


def mix_audio(vo_wav: Path, scenes: list[dict], total_dur: float) -> Path:
    """Crisp reference-style audio: rhythmic upbeat synth BGM + impact + whoosh + click + pop + chime SFX (normalize=0)."""
    bgm_wav = OUT_DIR / "bgm_track.wav"
    impact_wav = OUT_DIR / "impact.wav"
    whoosh_wav = OUT_DIR / "whoosh.wav"
    pop_wav = OUT_DIR / "pop.wav"
    click_wav = OUT_DIR / "click.wav"
    chime_wav = OUT_DIR / "chime.wav"
    mixed = WORK_DIR / "mixed_audio.m4a"

    # Subtle energetic tech bed (~120 BPM)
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

    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.78*sin(2*PI*(118*exp(-4.8*t)+38)*t)*exp(-5.0*t)':s=48000:d=0.52",
        "-af", "lowpass=f=480,volume=0.65", "-ac", "2", str(impact_wav),
    ])
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "anoisesrc=d=0.28:c=pink:r=48000:a=0.75",
        "-af", "bandpass=f=1250:w=950,afade=t=in:st=0:d=0.07,afade=t=out:st=0.08:d=0.20,volume=0.62",
        "-ac", "2", str(whoosh_wav),
    ])
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.72*sin(2*PI*(860-480*t)*t)*exp(-34*t)':s=48000:d=0.08",
        "-af", "volume=0.48", "-ac", "2", str(pop_wav),
    ])
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.8*sin(2*PI*1600*t)*exp(-70*t)':s=48000:d=0.045",
        "-af", "volume=0.45", "-ac", "2", str(click_wav),
    ])
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.28*(sin(2*PI*523.25*t)+sin(2*PI*659.25*t)+sin(2*PI*783.99*t)+sin(2*PI*1046.5*t))*exp(-4.5*t)':s=48000:d=0.68",
        "-af", "volume=0.55", "-ac", "2", str(chime_wav),
    ])

    inputs = ["-i", str(vo_wav), "-i", str(bgm_wav), "-i", str(impact_wav)]
    fc_parts = [
        "[0:a]volume=1.18[vo]",
        "[1:a]volume=0.22[bg]",
        "[2:a]adelay=0|0,volume=0.52[imp]",
    ]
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

    fc_parts.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.92,loudnorm=I=-15:TP=-1.2:LRA=10[out]"
    )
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

        top = s.get("top", "")
        hero = s.get("hero", "")
        sub = s.get("sub", "")
        sticker = s.get("sticker", "")
        acc_w = s.get("accent_word", "")

        bg_layer = (
            f'<video id="vid-{i}" class="bg-vid" src="{s["vid_src"]}" muted playsinline preload="auto" loop></video><div class="vid-shade"></div>'
            if s["vid_src"] else f'<div class="orb orb-a"></div><div class="orb orb-b"></div>'
        )
        if s["vid_src"]:
            tweens.append(f'tl.fromTo("#vid-{i}", {{scale:1.0}}, {{scale:1.09, duration:{dur:.2f}, ease:"none"}}, {t0});')

        # Circle iris wipe transition when background polarity changes
        if i > 0 and s["bg"] != scenes[i - 1]["bg"] and not s["vid_src"]:
            tweens.append(f'tl.fromTo("#scene-{i}", {{clipPath:"circle(0% at 50% 50%)"}}, {{clipPath:"circle(150% at 50% 50%)", duration:0.38, ease:"power3.out"}}, {t0});')

        inner = ""
        if st == "hook":
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              {f'<div class="k-hero" id="kh-{i}" style="color:{ac}">{html.escape(hero)}</div>' if hero else ''}
              {f'<div class="k-sticker" id="ks-{i}" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
              {f'<div class="k-sub" id="kb-{i}" style="color:{fg_muted}">{html.escape(sub)}</div>' if sub else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-30,opacity:0}}, {{y:0,opacity:1,duration:0.25,ease:"power3.out"}}, {t0});' if top else '',
                f'tl.fromTo("#kh-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.28,ease:"back.out(1.8)"}}, {round(t0+0.08,2)});' if hero else '',
                f'tl.fromTo("#ks-{i}", {{rotation:-8,scale:0.7,opacity:0}}, {{rotation:-2.5,scale:1,opacity:1,duration:0.28,ease:"back.out(2.0)"}}, {round(t0+0.20,2)});' if sticker else '',
                f'tl.fromTo("#kb-{i}", {{y:22,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power2.out"}}, {round(t0+0.30,2)});' if sub else '',
            ])

        elif st == "stat":
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="ui-stat-card" id="sc-{i}">
                <div class="stat-val" style="color:{ac}">{html.escape(hero)}</div>
                {f'<div class="stat-sub">{html.escape(sub)}</div>' if sub else ''}
              </div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-24,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power3.out"}}, {t0});' if top else '',
                f'tl.fromTo("#sc-{i}", {{scale:0.82,y:32,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.30,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.75,opacity:0}}, {{scale:1,opacity:1,duration:0.26,ease:"back.out(1.9)"}}, {round(t0+0.24,2)});' if sticker else '',
            ])

        elif st == "follow":
            b1 = s.get("button_before", "Follow")
            b2 = s.get("button_after", "✓ Following")
            sv = s.get("save_label", "Reel Save")
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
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
                f'tl.fromTo("#fs-{i}", {{y:34,opacity:0,scale:0.88}}, {{y:0,opacity:1,scale:1,duration:0.28,ease:"back.out(1.8)"}}, {round(t0+0.96,2)});',
            ])

        elif st == "grid":
            items = s.get("items", ["০১", "০২", "০৩", "০৪"])
            active_idx = int(s.get("active_index", min(len(items) - 1, 1)))
            tiles_html = ""
            for ti, lbl in enumerate(items[:6]):
                is_act = (ti == active_idx)
                cls = "grid-tile tile-active" if is_act else "grid-tile"
                ico = "✓" if is_act else "●"
                tiles_html += f'<div class="{cls}" id="gt-{i}-{ti}"><span class="tile-dot" style="background:{ac}">{ico}</span><span class="tile-lbl">{html.escape(lbl)}</span></div>'
                tweens.append(
                    f'tl.fromTo("#gt-{i}-{ti}", {{scale:0.65,y:24,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.24,ease:"back.out(1.8)"}}, {round(t0+0.14+ti*0.13,2)});'
                )
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              {f'<div class="k-mid" id="km-{i}" style="color:{ac}">{html.escape(hero)}</div>' if hero else ''}
              <div class="tile-grid">{tiles_html}</div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#km-{i}", {{scale:0.85,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.7)"}}, {round(t0+0.06,2)});' if hero else '',
                f'tl.fromTo("#gt-{i}-{active_idx}", {{backgroundColor:"#FFFFFF",color:"#0A0A0A"}}, {{backgroundColor:"#0A0A0A",color:"#FFFFFF",scale:1.06,duration:0.26,ease:"back.out(1.8)"}}, {round(t0+1.05,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.75,opacity:0}}, {{scale:1,opacity:1,duration:0.25,ease:"back.out(1.8)"}}, {round(t0+1.15,2)});' if sticker else '',
            ])

        elif st == "player":
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="ui-player" id="pl-{i}">
                <div class="player-screen">
                  <div class="play-btn" id="pb-{i}" style="background:{ac}">▶</div>
                </div>
                <div class="player-bar"><div class="player-fill" id="pf-{i}" style="background:{ac}"></div></div>
                <div class="player-meta">{html.escape(sub or hero)}</div>
              </div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#pl-{i}", {{scale:0.84,y:30,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.28,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#pb-{i}", {{scale:0.9}}, {{scale:1.12,duration:0.45,yoyo:true,repeat:4,ease:"sine.inOut"}}, {round(t0+0.3,2)});',
                f'tl.to("#pf-{i}", {{width:"92%",duration:{max(0.8,dur-0.5):.2f},ease:"none"}}, {round(t0+0.35,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.8,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.8)"}}, {round(t0+0.42,2)});' if sticker else '',
            ])

        elif st == "clock":
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="clock-face" id="cf-{i}">
                <div class="clock-hand" id="ch-{i}" style="background:{ac}"></div>
                <div class="clock-hand-short"></div>
                <div class="clock-center"></div>
              </div>
              {f'<div class="pill-cta" id="sp-{i}" style="background:{ac};color:{"#0A0A0A" if is_dark else "#FFFFFF"}">{html.escape(sticker)}</div>' if sticker else ''}
              {f'<div class="k-hero-dark" id="kh-{i}" style="color:{fg}">{html.escape(hero)}</div>' if hero else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-20,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#cf-{i}", {{scale:0.72,opacity:0}}, {{scale:1,opacity:1,duration:0.28,ease:"back.out(1.9)"}}, {round(t0+0.06,2)});',
                f'tl.fromTo("#ch-{i}", {{rotation:0}}, {{rotation:330,duration:{max(0.9,dur-0.3):.2f},ease:"power1.inOut"}}, {round(t0+0.15,2)});',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.24,ease:"back.out(1.9)"}}, {round(t0+0.26,2)});' if sticker else '',
                f'tl.fromTo("#kh-{i}", {{y:24,opacity:0}}, {{y:0,opacity:1,duration:0.24,ease:"power3.out"}}, {round(t0+0.34,2)});' if hero else '',
            ])

        elif st == "checklist":
            items = s.get("items", ["Item 1", "Item 2", "Item 3"])
            rows_html = ""
            for ci, item in enumerate(items[:4]):
                rows_html += f'<div class="check-row" id="cr-{i}-{ci}"><span class="check-ico" style="background:{ac}">✓</span><span class="check-txt">{html.escape(item)}</span><span class="check-end">✔</span></div>'
                tweens.append(
                    f'tl.fromTo("#cr-{i}-{ci}", {{x:-42,opacity:0}}, {{x:0,opacity:1,duration:0.26,ease:"back.out(1.6)"}}, {round(t0+0.18+ci*0.26,2)});'
                )
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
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
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="comment-box" id="cbx-{i}">
                <div class="comment-input">{letters}<span class="cursor" style="background:{ac}"></span></div>
                <div class="send-btn" id="sbx-{i}" style="background:{ac}">➤</div>
              </div>
              {f'<div class="added-pill" id="ap-{i}">✓ {html.escape(sticker or "DM Sent!")}</div>'}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-22,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#cbx-{i}", {{scale:0.84,y:26,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(1.7)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#ap-{i}", {{scale:0.72,y:24,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.26,ease:"back.out(2.0)"}}, {round(t0+1.15,2)});',
                f'tl.fromTo("#sbx-{i}", {{scale:0.9}}, {{scale:1.12,duration:0.18,yoyo:true,repeat:2}}, {round(t0+1.05,2)});',
            ])
            for k in range(len(kw)):
                tweens.append(
                    f'tl.fromTo("#ty-{i}-{k}", {{opacity:0}}, {{opacity:1,duration:0.05}}, {round(t0+0.42+k*0.11,2)});'
                )

        elif st == "warning":
            inner = f"""
            <div class="stage">
              {f'<div class="k-top" id="kt-{i}" style="color:{fg}">{render_accent_text(top, acc_w, ac)}</div>' if top else ''}
              <div class="warn-card" id="wc-{i}" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">
                <div class="warn-icon">⚠</div>
                <div class="warn-text">{html.escape(hero)}</div>
              </div>
              {f'<div class="k-sub" id="kb-{i}" style="color:{fg_muted}">{html.escape(sub)}</div>' if sub else ''}
              {f'<div class="pill-cta" id="sp-{i}" style="background:#F93B00;color:#FFFFFF">{html.escape(sticker)}</div>' if sticker else ''}
            </div>"""
            tweens.extend([
                f'tl.fromTo("#kt-{i}", {{y:-22,opacity:0}}, {{y:0,opacity:1,duration:0.24}}, {t0});' if top else '',
                f'tl.fromTo("#wc-{i}", {{scale:0.72,rotation:-3,opacity:0}}, {{scale:1,rotation:0,opacity:1,duration:0.28,ease:"back.out(2.0)"}}, {round(t0+0.08,2)});',
                f'tl.fromTo("#kb-{i}", {{y:20,opacity:0}}, {{y:0,opacity:1,duration:0.22}}, {round(t0+0.24,2)});' if sub else '',
                f'tl.fromTo("#sp-{i}", {{scale:0.78,opacity:0}}, {{scale:1,opacity:1,duration:0.26,ease:"back.out(1.8)"}}, {round(t0+0.38,2)});' if sticker else '',
            ])

        else:  # video / default
            inner = f"""
            <div class="stage">
              <div class="video-card" id="vc-{i}" style="border-color:{ac}">
                {f'<div class="badge-pill" style="background:{ac};color:{"#090909" if is_dark else "#FFFFFF"}">{html.escape(top)}</div>' if top else ''}
                <div class="k-hero-vid" style="color:#FFFFFF">{html.escape(hero)}</div>
                {f'<div class="k-sub" style="color:#E5E7EB">{html.escape(sub)}</div>' if sub else ''}
              </div>
            </div>"""
            tweens.append(f'tl.fromTo("#vc-{i}", {{scale:0.86,y:34,opacity:0}}, {{scale:1,y:0,opacity:1,duration:0.28,ease:"back.out(1.7)"}}, {t0});')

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
    .vid-shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0.35) 45%, rgba(0,0,0,0.82) 100%); }}
    .prog-top {{ position: absolute; top: 0; left: 0; right: 0; height: 14px; background: rgba(0,0,0,0.16); z-index: 99; }}
    .prog-fill {{ width: 0%; height: 100%; background: {accent}; }}
    .brand-tag {{ position: absolute; top: 68px; left: 50%; transform: translateX(-50%); padding: 10px 28px; border-radius: 999px; background: rgba(10,10,10,0.82); color: #FFFFFF; font-size: 24px; font-weight: 800; letter-spacing: 2px; z-index: 98; white-space: nowrap; }}
    .stage {{ position: relative; z-index: 4; width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 130px 68px 170px 68px; text-align: center; gap: 38px; }}
    .k-top {{ font-size: 72px; font-weight: 900; line-height: 1.24; letter-spacing: -0.5px; max-width: 940px; }}
    .k-mid {{ font-size: 62px; font-weight: 900; line-height: 1.2; }}
    .k-hero {{ font-size: 118px; font-weight: 900; line-height: 1.08; text-shadow: 0 12px 30px rgba(0,0,0,0.22); }}
    .k-hero-dark {{ font-size: 86px; font-weight: 900; line-height: 1.15; }}
    .k-hero-vid {{ font-size: 76px; font-weight: 900; line-height: 1.2; }}
    .k-sticker {{ display: inline-block; font-size: 58px; font-weight: 900; padding: 20px 46px; border-radius: 26px; box-shadow: 0 22px 48px rgba(0,0,0,0.28); }}
    .k-sub {{ font-size: 46px; font-weight: 700; line-height: 1.32; max-width: 880px; }}
    .pill-cta {{ display: inline-block; font-size: 44px; font-weight: 900; padding: 22px 52px; border-radius: 999px; box-shadow: 0 18px 42px rgba(0,0,0,0.24); }}
    .ui-stat-card {{ width: 100%; max-width: 860px; background: #FFFFFF; border-radius: 44px; padding: 66px 46px; box-shadow: 0 30px 70px rgba(0,0,0,0.18); }}
    .stat-val {{ font-size: 108px; font-weight: 900; line-height: 1.1; margin-bottom: 18px; }}
    .stat-sub {{ font-size: 44px; font-weight: 800; color: #0A0A0A; }}
    .follow-wrap {{ position: relative; width: 620px; height: 150px; display: flex; align-items: center; justify-content: center; }}
    .ui-btn-follow, .ui-btn-following {{ position: absolute; color: #FFFFFF; font-size: 58px; font-weight: 900; padding: 28px 66px; border-radius: 999px; box-shadow: 0 20px 48px rgba(249,59,0,0.38); white-space: nowrap; }}
    .ui-btn-save {{ background: #FFFFFF; color: #0A0A0A; font-size: 50px; font-weight: 900; padding: 24px 58px; border-radius: 999px; box-shadow: 0 20px 48px rgba(0,0,0,0.14); }}
    .tile-grid {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 24px; max-width: 880px; }}
    .grid-tile {{ width: 260px; background: #FFFFFF; color: #0A0A0A; border-radius: 32px; padding: 34px 20px; display: flex; flex-direction: column; align-items: center; gap: 16px; box-shadow: 0 18px 42px rgba(0,0,0,0.14); }}
    .tile-dot {{ width: 66px; height: 66px; border-radius: 18px; color: #FFFFFF; font-size: 34px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
    .tile-lbl {{ font-size: 44px; font-weight: 900; }}
    .ui-player {{ width: 100%; max-width: 900px; background: #FFFFFF; border-radius: 38px; padding: 24px; box-shadow: 0 26px 64px rgba(0,0,0,0.34); }}
    .player-screen {{ width: 100%; height: 420px; background: #0B0B0B; border-radius: 26px; display: flex; align-items: center; justify-content: center; }}
    .play-btn {{ width: 130px; height: 130px; border-radius: 34px; color: #FFFFFF; font-size: 56px; display: flex; align-items: center; justify-content: center; padding-left: 10px; }}
    .player-bar {{ width: 100%; height: 14px; background: #E5E7EB; border-radius: 99px; margin: 22px 0 18px 0; overflow: hidden; }}
    .player-fill {{ width: 12%; height: 100%; border-radius: 99px; }}
    .player-meta {{ font-size: 36px; font-weight: 800; color: #111827; text-align: left; padding: 0 8px 6px 8px; }}
    .clock-face {{ position: relative; width: 340px; height: 340px; border-radius: 50%; background: #FFFFFF; border: 14px solid #0A0A0A; box-shadow: 0 26px 60px rgba(0,0,0,0.18); }}
    .clock-hand {{ position: absolute; left: 50%; top: 50%; width: 12px; height: 120px; margin-left: -6px; margin-top: -120px; transform-origin: bottom center; border-radius: 99px; }}
    .clock-hand-short {{ position: absolute; left: 50%; top: 50%; width: 14px; height: 82px; margin-left: -7px; margin-top: -82px; background: #0A0A0A; transform-origin: bottom center; transform: rotate(25deg); border-radius: 99px; }}
    .clock-center {{ position: absolute; left: 50%; top: 50%; width: 28px; height: 28px; margin: -14px 0 0 -14px; border-radius: 50%; background: #0A0A0A; }}
    .check-stack {{ width: 100%; max-width: 900px; display: flex; flex-direction: column; gap: 24px; }}
    .check-row {{ background: #FFFFFF; border-radius: 28px; padding: 26px 32px; display: flex; align-items: center; gap: 24px; box-shadow: 0 16px 40px rgba(0,0,0,0.14); }}
    .check-ico {{ width: 68px; height: 68px; border-radius: 18px; color: #FFFFFF; font-size: 36px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .check-txt {{ flex: 1; text-align: left; font-size: 40px; font-weight: 800; color: #0A0A0A; }}
    .check-end {{ color: {accent}; font-size: 36px; font-weight: 900; }}
    .comment-box {{ width: 100%; max-width: 880px; background: #FFFFFF; border-radius: 999px; padding: 22px 26px 22px 48px; display: flex; align-items: center; justify-content: space-between; box-shadow: 0 26px 60px rgba(0,0,0,0.16); }}
    .comment-input {{ display: flex; align-items: center; font-size: 64px; font-weight: 900; color: #0A0A0A; letter-spacing: 2px; }}
    .ty-ch {{ display: inline-block; opacity: 0; }}
    .cursor {{ display: inline-block; width: 7px; height: 62px; margin-left: 8px; border-radius: 4px; }}
    .send-btn {{ width: 102px; height: 102px; border-radius: 50%; color: #FFFFFF; font-size: 46px; display: flex; align-items: center; justify-content: center; }}
    .added-pill {{ background: #FFFFFF; color: #0A0A0A; font-size: 48px; font-weight: 900; padding: 20px 50px; border-radius: 999px; box-shadow: 0 18px 40px rgba(0,0,0,0.14); }}
    .warn-card {{ border-radius: 40px; padding: 54px 60px; box-shadow: 0 24px 64px rgba(0,0,0,0.45); max-width: 840px; }}
    .warn-icon {{ font-size: 86px; margin-bottom: 16px; }}
    .warn-text {{ font-size: 72px; font-weight: 900; line-height: 1.18; }}
    .video-card {{ background: rgba(7,12,24,0.82); border: 3px solid; border-radius: 40px; padding: 52px 44px; max-width: 920px; box-shadow: 0 28px 70px rgba(0,0,0,0.52); }}
    .badge-pill {{ display: inline-block; font-size: 28px; font-weight: 900; padding: 10px 28px; border-radius: 999px; margin-bottom: 24px; }}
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
    print(f"[PIPELINE] Kinetic Engine v4 | Badge: {cfg.get('badge')} | Scenes: {len(cfg.get('scenes', []))}")
    vo_wav = build_voiceover(cfg)
    total_dur = round(get_duration(vo_wav) + 0.5, 2)
    print(f"[PIPELINE] Voiceover ready: {total_dur:.2f}s")
    captions = build_captions(cfg, total_dur)
    scenes = schedule_scenes(cfg, total_dur)
    mixed_audio = mix_audio(vo_wav, scenes, total_dur)
    build_hyperframes_html(cfg, scenes, captions, total_dur)
    if not render_with_hyperframes():
        raise RuntimeError("HyperFrames render failed — check browser/node logs.")
    print(f"[DONE] Kinetic UI Reel rendered -> {OUT_MP4}")


if __name__ == "__main__":
    main()
