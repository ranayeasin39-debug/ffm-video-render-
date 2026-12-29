import asyncio
import html
import json
import os
import re
import shutil
import subprocess
import sys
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
        "badge": os.environ.get("REEL_TITLE", "REEL VIDEO"),
        "brand": "",
        "language": "bn",
        "edge_voice": "bn-BD-NabanitaNeural",
        "gemini_voice": "Puck",
        "accent_color": "#F5B942",
        "cta_title": "",
        "cta_button": os.environ.get("REEL_CTA", 'COMMENT "INFO"'),
        "cta_footer": "",
        "voice_script": text,
        "scenes": [{"keyword": "abstract travel city", "headline": os.environ.get("REEL_TITLE", "REEL"), "sub": ""}],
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
        import base64

        part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        raw = base64.b64decode(part["data"])
        pcm = OUT_DIR / "gemini_raw.pcm"
        pcm.write_bytes(raw)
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
        generate_tts_edge(text, cfg.get("edge_voice", "bn-BD-NabanitaNeural"), mp3)
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(raw_wav)])
        ok = raw_wav.exists() and raw_wav.stat().st_size > 1000

    if not ok:
        raise RuntimeError("Failed to generate voiceover with both Gemini TTS and Edge TTS.")

    run(["ffmpeg", "-y", "-i", str(raw_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", str(norm_wav)])
    return norm_wav


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[।.!?]+", text) if p.strip()]
    return parts or [text.strip()]


def fmt_srt_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_captions(vo_wav: Path, cfg: dict, duration: float) -> list[dict]:
    srt_path = OUT_DIR / "captions.srt"
    segments = []
    try:
        from faster_whisper import WhisperModel

        model_name = os.environ.get("WHISPER_MODEL", "base")
        lang = cfg.get("language", "bn")
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        raw_segs, _ = model.transcribe(str(vo_wav), language=lang, vad_filter=True)
        whisper_segs = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in raw_segs if s.text.strip()]
        sentences = split_sentences(cfg["voice_script"])
        if whisper_segs and lang != "bn":
            segments = whisper_segs
        elif sentences:
            total_chars = max(1, sum(len(x) for x in sentences))
            cursor = 0.0
            for sent in sentences:
                seg_d = max(1.4, (len(sent) / total_chars) * duration)
                end = min(duration, cursor + seg_d)
                segments.append({"start": round(cursor, 2), "end": round(end, 2), "text": sent})
                cursor = end
            if segments:
                segments[-1]["end"] = round(duration, 2)
    except Exception as e:
        print(f"[WHISPER] Fallback sentence timing ({e})")

    if not segments:
        sentences = split_sentences(cfg["voice_script"])
        total_chars = max(1, sum(len(x) for x in sentences))
        cursor = 0.0
        for sent in sentences:
            seg_d = max(1.4, (len(sent) / total_chars) * duration)
            end = min(duration, cursor + seg_d)
            segments.append({"start": round(cursor, 2), "end": round(end, 2), "text": sent})
            cursor = end
        if segments:
            segments[-1]["end"] = round(duration, 2)

    lines = []
    for idx, seg in enumerate(segments, 1):
        lines.append(f"{idx}\n{fmt_srt_time(seg['start'])} --> {fmt_srt_time(seg['end'])}\n{seg['text']}\n")
    srt_path.write_text("\n".join(lines), encoding="utf-8")
    return segments


def fetch_pixabay_clip(keyword: str, out_mp4: Path) -> bool:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return False
    q = urllib.parse.urlencode({"key": api_key, "q": keyword, "per_page": 6, "safesearch": "true"})
    url = f"https://pixabay.com/api/videos/?{q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ffm-video-render/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits", [])
        best_url = None
        for h in hits:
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
        dl_req = urllib.request.Request(best_url, headers={"User-Agent": "ffm-video-render/1.0"})
        raw_dl = out_mp4.with_suffix(".raw.mp4")
        with urllib.request.urlopen(dl_req, timeout=60) as r:
            raw_dl.write_bytes(r.read())
        run([
            "ffmpeg", "-y", "-i", str(raw_dl),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            str(out_mp4),
        ])
        raw_dl.unlink(missing_ok=True)
        return out_mp4.exists() and out_mp4.stat().st_size > 10000
    except Exception as e:
        print(f"[PIXABAY] Failed for '{keyword}': {e}")
        return False


def make_gradient_clip(out_mp4: Path, dur: float, color1: str, color2: str):
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"gradients=s=1080x1920:r=30:c0={color1}:c1={color2}:speed=0.015:d={dur:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ])


def prepare_scene_clips(cfg: dict, total_dur: float) -> list[dict]:
    scenes = cfg.get("scenes") or [{"keyword": "city sunset", "headline": cfg.get("badge", ""), "sub": ""}]
    cta_dur = min(6.0, max(4.2, total_dur * 0.17))
    body_dur = max(2.0, total_dur - cta_dur)
    per = body_dur / len(scenes)
    palettes = [("0x0b132b", "0x1c2541"), ("0x102a43", "0x243b53"), ("0x16213e", "0x0f3460"), ("0x1b262c", "0x0f4c75")]
    out = []
    cursor = 0.0
    for i, sc in enumerate(scenes):
        clip = CLIPS_DIR / f"scene_{i}.mp4"
        local_override = sc.get("asset")
        if local_override and (ROOT / local_override).exists():
            run([
                "ffmpeg", "-y", "-i", str(ROOT / local_override),
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                str(clip),
            ])
        elif not fetch_pixabay_clip(sc.get("keyword", "travel"), clip):
            c0, c1 = palettes[i % len(palettes)]
            make_gradient_clip(clip, per + 0.5, c0, c1)

        dest = WORK_DIR / f"scene_{i}.mp4"
        shutil.copy2(clip, dest)
        out.append({
            "idx": i,
            "src": f"./scene_{i}.mp4",
            "start": round(cursor, 2),
            "duration": round(per, 2),
            "headline": sc.get("headline", ""),
            "sub": sc.get("sub", ""),
        })
        cursor += per

    cta_clip = WORK_DIR / "cta_bg.mp4"
    shutil.copy2(WORK_DIR / f"scene_{len(scenes) - 1}.mp4", cta_clip)
    out.append({
        "idx": len(scenes),
        "is_cta": True,
        "src": "./cta_bg.mp4",
        "start": round(cursor, 2),
        "duration": round(max(1.0, total_dur - cursor), 2),
        "headline": cfg.get("cta_title", ""),
        "button": cfg.get("cta_button", 'COMMENT "INFO"'),
        "footer": cfg.get("cta_footer", ""),
    })
    return out


def mix_audio(vo_wav: Path, total_dur: float) -> Path:
    pad = OUT_DIR / "bgm_pad.wav"
    mixed = WORK_DIR / "mixed_audio.m4a"
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc='0.05*sin(2*PI*220*t)+0.035*sin(2*PI*277.18*t)+0.03*sin(2*PI*329.63*t)':s=48000:d={total_dur:.2f}",
        "-af", f"lowpass=f=850,afade=t=in:st=0:d=1.5,afade=t=out:st={max(0.5, total_dur - 2.0):.2f}:d=2.0,volume=0.28",
        "-ac", "2", str(pad),
    ])
    run([
        "ffmpeg", "-y", "-i", str(vo_wav), "-i", str(pad),
        "-filter_complex", "[0:a]volume=1.0[vo];[1:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
        "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(mixed),
    ])
    return mixed


def build_hyperframes_html(cfg: dict, scenes: list[dict], captions: list[dict], total_dur: float):
    accent = html.escape(cfg.get("accent_color", "#F5B942"))
    badge = html.escape(cfg.get("badge", ""))
    brand = html.escape(cfg.get("brand", ""))

    scene_html = []
    for s in scenes:
        vid_id = f"vid-{s['idx']}"
        card_id = f"card-{s['idx']}"
        if s.get("is_cta"):
            inner = f"""
            <div class="card cta-card" id="{card_id}">
              {f'<div class="cta-title">{html.escape(s["headline"])}</div>' if s.get("headline") else ''}
              <div class="cta-btn">{html.escape(s["button"])}</div>
              {f'<div class="cta-footer">{html.escape(s["footer"])}</div>' if s.get("footer") else ''}
            </div>"""
        else:
            inner = f"""
            <div class="card" id="{card_id}">
              <div class="badge">{badge}</div>
              <div class="headline">{html.escape(s["headline"])}</div>
              {f'<div class="sub">{html.escape(s["sub"])}</div>' if s.get("sub") else ''}
            </div>"""
        scene_html.append(f"""
        <div class="clip scene" id="scene-{s['idx']}" data-start="{s['start']}" data-duration="{s['duration']}" data-track-index="1">
          <video id="{vid_id}" class="bg-vid" src="{s['src']}" muted playsinline preload="auto" loop></video>
          <div class="shade"></div>
          {inner}
        </div>""")

    cap_html = []
    for i, c in enumerate(captions):
        cd = max(0.3, round(c["end"] - c["start"], 2))
        cap_html.append(
            f'<div class="clip cap-box" id="cap-{i}" data-start="{c["start"]}" data-duration="{cd}" data-track-index="3">'
            f'<span>{html.escape(c["text"])}</span></div>'
        )

    tween_lines = [
        f'tl.fromTo("#card-{s["idx"]}", {{y: 44, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.55, ease: "power3.out"}}, {s["start"]});'
        for s in scenes
    ]

    doc = f"""<!doctype html>
<html lang="{html.escape(cfg.get('language', 'bn'))}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=1080, height=1920">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #070b14; font-family: "Noto Sans Bengali", "DejaVu Sans", sans-serif; }}
    #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; }}
    .scene {{ position: absolute; inset: 0; width: 1080px; height: 1920px; z-index: 1; }}
    .bg-vid {{ position: absolute; inset: 0; width: 1080px; height: 1920px; object-fit: cover; }}
    .shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(6,10,20,0.58) 0%, rgba(6,10,20,0.18) 38%, rgba(6,10,20,0.78) 76%, rgba(6,10,20,0.92) 100%); }}
    .brand {{ position: absolute; top: 90px; left: 50%; transform: translateX(-50%); padding: 14px 36px; border-radius: 999px; background: rgba(10,16,28,0.8); border: 2px solid {accent}; color: {accent}; font-weight: 700; font-size: 30px; letter-spacing: 2px; z-index: 5; white-space: nowrap; }}
    .card {{ position: absolute; left: 68px; right: 68px; bottom: 430px; background: rgba(8,14,26,0.82); border: 3px solid {accent}; border-radius: 40px; padding: 54px 44px; text-align: center; box-shadow: 0 24px 60px rgba(0,0,0,0.45); }}
    .badge {{ display: inline-block; background: {accent}; color: #0c1220; font-weight: 800; font-size: 28px; padding: 10px 30px; border-radius: 999px; margin-bottom: 24px; letter-spacing: 1px; }}
    .headline {{ color: #ffffff; font-size: 72px; font-weight: 800; line-height: 1.25; margin-bottom: 18px; }}
    .sub {{ color: #e8ecf4; font-size: 40px; font-weight: 600; line-height: 1.35; }}
    .cta-card {{ padding: 62px 44px; }}
    .cta-title {{ color: #f1f5f9; font-size: 44px; font-weight: 700; margin-bottom: 30px; }}
    .cta-btn {{ display: inline-block; background: {accent}; color: #0c1220; font-size: 52px; font-weight: 800; padding: 24px 52px; border-radius: 999px; margin-bottom: 28px; }}
    .cta-footer {{ color: #2dd4bf; font-size: 44px; font-weight: 700; }}
    .cap-box {{ position: absolute; left: 68px; right: 68px; bottom: 150px; z-index: 6; text-align: center; }}
    .cap-box span {{ display: inline-block; background: rgba(8,12,22,0.86); color: #ffffff; font-size: 38px; font-weight: 700; line-height: 1.38; padding: 16px 32px; border-radius: 22px; border: 1px solid rgba(255,255,255,0.16); max-width: 920px; }}
    .prog-track {{ position: absolute; left: 68px; right: 68px; bottom: 72px; height: 10px; background: rgba(255,255,255,0.22); border-radius: 99px; z-index: 7; overflow: hidden; }}
    .prog-fill {{ width: 0%; height: 100%; background: {accent}; border-radius: 99px; }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="dynamic-reel" data-start="0" data-duration="{total_dur:.2f}" data-width="1080" data-height="1920">
    {f'<div class="brand">{brand}</div>' if brand else ''}
    {''.join(scene_html)}
    {''.join(cap_html)}
    <div class="prog-track"><div class="prog-fill" id="prog"></div></div>
    <audio id="main-audio" src="./mixed_audio.m4a" data-start="0" data-duration="{total_dur:.2f}"></audio>
  </div>
  <script src="./gsap.min.js"></script>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
    tl.to("#prog", {{ width: "100%", duration: {total_dur:.2f}, ease: "none" }}, 0);
    {chr(10).join(tween_lines)}
    window.__timelines["dynamic-reel"] = tl;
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
        print(f"[HYPERFRAMES] Render failed ({e}), using FFmpeg concat fallback.")
        return False


def render_ffmpeg_fallback(scenes: list[dict], mixed_audio: Path, total_dur: float):
    list_txt = OUT_DIR / "concat.txt"
    trimmed = []
    for s in scenes:
        tclip = OUT_DIR / f"trim_{s['idx']}.mp4"
        run([
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(WORK_DIR / Path(s["src"]).name),
            "-t", f"{s['duration']:.2f}", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            str(tclip),
        ])
        trimmed.append(f"file '{tclip.resolve()}'")
    list_txt.write_text("\n".join(trimmed), encoding="utf-8")
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-c:a", "copy", "-shortest",
        str(OUT_MP4),
    ])


def main():
    cfg = load_config()
    print(f"[PIPELINE] Topic badge: {cfg.get('badge')} | Scenes: {len(cfg.get('scenes', []))}")
    vo_wav = build_voiceover(cfg)
    total_dur = round(get_duration(vo_wav) + 0.5, 2)
    print(f"[PIPELINE] Voiceover ready: {total_dur:.2f}s")
    captions = build_captions(vo_wav, cfg, total_dur)
    scenes = prepare_scene_clips(cfg, total_dur)
    mixed_audio = mix_audio(vo_wav, total_dur)
    build_hyperframes_html(cfg, scenes, captions, total_dur)
    if not render_with_hyperframes():
        render_ffmpeg_fallback(scenes, mixed_audio, total_dur)
    print(f"[DONE] Final Reel rendered -> {OUT_MP4}")


if __name__ == "__main__":
    main()
