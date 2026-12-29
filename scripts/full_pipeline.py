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
        "badge": os.environ.get("REEL_TITLE", "REEL VIDEO"),
        "brand": "",
        "language": "bn",
        "edge_voice": "bn-BD-NabanitaNeural",
        "gemini_voice": "Puck",
        "accent_color": "#00E5FF",
        "cta_title": "",
        "cta_button": os.environ.get("REEL_CTA", 'COMMENT "INFO"'),
        "cta_footer": "",
        "voice_script": text,
        "scenes": [{"keyword": "cinematic city night", "headline": os.environ.get("REEL_TITLE", "REEL"), "sub": ""}],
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
        generate_tts_edge(text, cfg.get("edge_voice", "bn-BD-NabanitaNeural"), mp3)
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(raw_wav)])
        ok = raw_wav.exists() and raw_wav.stat().st_size > 1000

    if not ok:
        raise RuntimeError("Failed to generate voiceover with both Gemini TTS and Edge TTS.")

    run(["ffmpeg", "-y", "-i", str(raw_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", str(norm_wav)])
    return norm_wav


def split_kinetic_chunks(text: str, max_words: int = 4) -> list[str]:
    """Split script into punchy 2-4 word Reels-style subtitle pills (never multi-line walls)."""
    phrases = [p.strip() for p in re.split(r"[।.!?—–,;:\n]+", text) if p.strip()]
    chunks = []
    for ph in phrases:
        words = ph.split()
        i = 0
        while i < len(words):
            rem = len(words) - i
            if rem == max_words + 1:
                take = max_words - 1
            else:
                take = min(max_words, rem)
            chunk = " ".join(words[i:i + take]).strip()
            if chunk:
                chunks.append(chunk)
            i += take
    return chunks or [text.strip()]


def fmt_srt_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_captions(vo_wav: Path, cfg: dict, duration: float) -> list[dict]:
    srt_path = OUT_DIR / "captions.srt"
    segments = []
    lang = cfg.get("language", "bn")

    if lang != "bn":
        try:
            from faster_whisper import WhisperModel

            model_name = os.environ.get("WHISPER_MODEL", "base")
            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            raw_segs, _ = model.transcribe(str(vo_wav), language=lang, vad_filter=True)
            for s in raw_segs:
                txt = s.text.strip()
                if not txt:
                    continue
                sub_chunks = split_kinetic_chunks(txt, max_words=4)
                total_c = max(1, sum(len(x) for x in sub_chunks))
                cur = s.start
                span = max(0.4, s.end - s.start)
                for ch in sub_chunks:
                    d = span * (len(ch) / total_c)
                    segments.append({"start": round(cur, 2), "end": round(cur + d, 2), "text": ch})
                    cur += d
        except Exception as e:
            print(f"[WHISPER] Fallback chunk alignment ({e})")

    if not segments:
        chunks = split_kinetic_chunks(cfg["voice_script"], max_words=4)
        total_chars = max(1, sum(len(x) for x in chunks))
        cursor = 0.0
        for ch in chunks:
            seg_d = max(0.65, (len(ch) / total_chars) * duration)
            end = min(duration, cursor + seg_d)
            segments.append({"start": round(cursor, 2), "end": round(end, 2), "text": ch})
            cursor = end
        if segments:
            # Normalize cleanly to exact VO duration so captions never drift or overlap
            scale = duration / max(0.1, segments[-1]["end"])
            cur = 0.0
            for idx, seg in enumerate(segments):
                orig_d = max(0.35, seg["end"] - seg["start"])
                new_d = orig_d * scale
                seg["start"] = round(cur, 2)
                seg["end"] = round(duration if idx == len(segments) - 1 else min(duration, cur + new_d), 2)
                cur = seg["end"]

    srt_lines = [
        f"{i}\n{fmt_srt_time(s['start'])} --> {fmt_srt_time(s['end'])}\n{s['text']}\n"
        for i, s in enumerate(segments, 1)
    ]
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    print(f"[CAPTIONS] Built {len(segments)} short kinetic caption pills.")
    return segments


def fetch_pixabay_clip(keyword: str, out_mp4: Path) -> bool:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return False
    q = urllib.parse.urlencode({"key": api_key, "q": keyword, "per_page": 6, "safesearch": "true"})
    url = f"https://pixabay.com/api/videos/?{q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ffm-video-render/3.0"})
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
        dl_req = urllib.request.Request(best_url, headers={"User-Agent": "ffm-video-render/3.0"})
        with urllib.request.urlopen(dl_req, timeout=60) as r:
            raw_dl.write_bytes(r.read())
        run([
            "ffmpeg", "-y", "-i", str(raw_dl),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=contrast=1.08:saturation=1.14:brightness=-0.02,fps=30",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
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
        "-i", f"gradients=s=1080x1920:r=30:c0={color1}:c1={color2}:speed=0.018:d={dur:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ])


def prepare_scene_clips(cfg: dict, total_dur: float) -> list[dict]:
    scenes = cfg.get("scenes") or [{"keyword": "city sunset", "headline": cfg.get("badge", ""), "sub": ""}]
    cta_dur = min(5.8, max(4.2, total_dur * 0.17))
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
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=contrast=1.08:saturation=1.14,fps=30",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                str(clip),
            ])
        elif not fetch_pixabay_clip(sc.get("keyword", "technology"), clip):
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


def mix_audio(vo_wav: Path, scenes: list[dict], total_dur: float) -> Path:
    """Pro audio chain: audible upbeat synth BGM + opening impact + scene whooshes + pop SFX + normalize=0!"""
    bgm_wav = OUT_DIR / "bgm_track.wav"
    impact_wav = OUT_DIR / "impact.wav"
    whoosh_wav = OUT_DIR / "whoosh.wav"
    pop_wav = OUT_DIR / "pop.wav"
    mixed = WORK_DIR / "mixed_audio.m4a"

    # Upbeat tech ambient BGM (warm chords + rhythmic pulse bass ~116 BPM)
    bgm_expr = (
        "(0.14*sin(2*PI*110*t)*(0.55+0.45*max(0,sin(2*PI*1.933*t))))"
        "+(0.08*sin(2*PI*220*t)+0.065*sin(2*PI*261.63*t)+0.055*sin(2*PI*329.63*t))"
        "+(0.035*sin(2*PI*440*t)*pow(0.5+0.5*sin(2*PI*3.866*t),3))"
    )
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc='{bgm_expr}':s=48000:d={total_dur:.2f}",
        "-af", f"lowpass=f=1800,aecho=0.8:0.88:120:0.22,afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.5, total_dur - 1.5):.2f}:d=1.5,volume=0.55",
        "-ac", "2", str(bgm_wav),
    ])

    # Opening punchy bass drop impact (0.55s)
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.75*sin(2*PI*(110*exp(-4.5*t)+38)*t)*exp(-4.8*t)':s=48000:d=0.55",
        "-af", "lowpass=f=450,volume=0.65",
        "-ac", "2", str(impact_wav),
    ])

    # Crisp transition whoosh SFX (0.34s)
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "anoisesrc=d=0.34:c=pink:r=48000:a=0.75",
        "-af", "bandpass=f=1100:w=900,afade=t=in:st=0:d=0.09,afade=t=out:st=0.10:d=0.24,volume=0.65",
        "-ac", "2", str(whoosh_wav),
    ])

    # Snappy card pop SFX (0.09s)
    run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", "aevalsrc='0.65*sin(2*PI*(780-420*t)*t)*exp(-32*t)':s=48000:d=0.09",
        "-af", "volume=0.40",
        "-ac", "2", str(pop_wav),
    ])

    inputs = ["-i", str(vo_wav), "-i", str(bgm_wav), "-i", str(impact_wav)]
    fc_parts = [
        "[0:a]volume=1.18[vo]",
        "[1:a]volume=0.26[bg]",
        "[2:a]adelay=0|0,volume=0.50[imp]",
    ]
    mix_labels = ["[vo]", "[bg]", "[imp]"]
    next_idx = 3

    for idx, sc in enumerate(scenes[1:]):
        ct = sc["start"]
        # Whoosh slightly before scene cut
        inputs.extend(["-i", str(whoosh_wav)])
        wh_ms = int(max(0, (ct - 0.10) * 1000))
        fc_parts.append(f"[{next_idx}:a]adelay={wh_ms}|{wh_ms},volume=0.48[wh{idx}]")
        mix_labels.append(f"[wh{idx}]")
        next_idx += 1

        # Pop right as card lands
        inputs.extend(["-i", str(pop_wav)])
        pop_ms = int(max(0, (ct + 0.08) * 1000))
        fc_parts.append(f"[{next_idx}:a]adelay={pop_ms}|{pop_ms},volume=0.35[pp{idx}]")
        mix_labels.append(f"[pp{idx}]")
        next_idx += 1

    # normalize=0 prevents FFmpeg amix from dividing every track's volume by N!
    n_in = len(mix_labels)
    fc_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_in}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.92,loudnorm=I=-15:TP=-1.2:LRA=10[out]"
    )
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc_parts), "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    return mixed


def style_caption_html(text: str, accent: str) -> str:
    """Highlight the punchiest word in accent color for modern Reels/Hormozi caption styling."""
    words = text.split()
    if len(words) <= 1:
        return f'<span class="cw-hl" style="color:{accent}">{html.escape(text)}</span>'
    hl_idx = len(words) - 1 if len(words) == 2 else max(range(len(words)), key=lambda i: len(words[i]))
    parts = []
    for i, w in enumerate(words):
        esc = html.escape(w)
        if i == hl_idx:
            parts.append(f'<span class="cw-hl" style="color:{accent}">{esc}</span>')
        else:
            parts.append(esc)
    return " ".join(parts)


def build_hyperframes_html(cfg: dict, scenes: list[dict], captions: list[dict], total_dur: float):
    accent = html.escape(cfg.get("accent_color", "#00E5FF"))
    badge = html.escape(cfg.get("badge", ""))
    brand = html.escape(cfg.get("brand", ""))
    total_scenes = len(scenes)

    scene_html = []
    tween_lines = [
        f'tl.to("#prog", {{ width: "100%", duration: {total_dur:.2f}, ease: "none" }}, 0);',
    ]

    for s in scenes:
        idx = s["idx"]
        t0 = s["start"]
        dur = s["duration"]
        vid_id = f"vid-{idx}"
        card_id = f"card-{idx}"
        step_label = f"{idx + 1:02d} / {total_scenes:02d}"

        if s.get("is_cta"):
            inner = f"""
            <div class="top-chip" id="tc-{idx}">⚡ READY TO AUTOMATE</div>
            <div class="card cta-card" id="{card_id}">
              <div class="laser-line"></div>
              <div class="step-tag" id="st-{idx}">FINAL STEP • {step_label}</div>
              {f'<div class="cta-title" id="ct-{idx}">{html.escape(s["headline"])}</div>' if s.get("headline") else ''}
              <div class="cta-btn" id="cb-{idx}">{html.escape(s["button"])}</div>
              {f'<div class="cta-footer" id="cf-{idx}">{html.escape(s["footer"])}</div>' if s.get("footer") else ''}
            </div>"""
            tween_lines.extend([
                f'tl.fromTo("#{vid_id}", {{scale: 1.0}}, {{scale: 1.11, duration: {dur:.2f}, ease: "none"}}, {t0});',
                f'tl.fromTo("#tc-{idx}", {{y: -20, opacity: 0, scale: 0.85}}, {{y: 0, opacity: 1, scale: 1, duration: 0.25, ease: "back.out(1.8)"}}, {round(t0 + 0.04, 2)});',
                f'tl.fromTo("#{card_id}", {{scale: 0.84, y: 40, opacity: 0}}, {{scale: 1, y: 0, opacity: 1, duration: 0.30, ease: "back.out(1.7)"}}, {t0});',
                f'tl.fromTo("#cb-{idx}", {{scale: 0.90}}, {{scale: 1.06, duration: 0.48, yoyo: true, repeat: 6, ease: "sine.inOut"}}, {round(t0 + 0.32, 2)});',
            ])
        else:
            raw_sub = s.get("sub", "")
            sub_items = [x.strip() for x in re.split(r"[•|]+", raw_sub) if x.strip()]
            hl_text = s.get("headline", "")
            hl_cls = "headline hl-sm" if len(hl_text) > 19 else "headline"
            card_variant = "card card-left" if idx % 2 == 1 else "card card-center"

            chips_html = ""
            for ci, item in enumerate(sub_items[:3]):
                chips_html += f'<div class="mini-card" id="mc-{idx}-{ci}">✓ {html.escape(item)}</div>'
                tween_lines.append(
                    f'tl.fromTo("#mc-{idx}-{ci}", {{y: 18, scale: 0.82, opacity: 0}}, {{y: 0, scale: 1, opacity: 1, duration: 0.24, ease: "back.out(1.8)"}}, {round(t0 + 0.24 + ci * 0.14, 2)});'
                )

            top_chip_text = f"STEP {idx + 1:02d} • {badge}" if idx > 0 else "⚡ 100% AUTO EDIT"
            inner = f"""
            <div class="step-counter" id="scn-{idx}">{step_label}</div>
            <div class="top-chip" id="tc-{idx}">{html.escape(top_chip_text)}</div>
            <div class="{card_variant}" id="{card_id}">
              <div class="laser-line"></div>
              <div class="badge" id="bd-{idx}">{badge}</div>
              <div class="{hl_cls}" id="hd-{idx}">{html.escape(hl_text)}</div>
              <div class="accent-bar" id="ab-{idx}"></div>
              {f'<div class="mini-grid">{chips_html}</div>' if chips_html else ''}
            </div>"""

            tween_lines.extend([
                f'tl.fromTo("#{vid_id}", {{scale: 1.0}}, {{scale: 1.10, duration: {dur:.2f}, ease: "none"}}, {t0});',
                f'tl.fromTo("#scn-{idx}", {{scale: 0.75, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.22, ease: "back.out(2.0)"}}, {t0});',
                f'tl.fromTo("#tc-{idx}", {{y: -22, scale: 0.85, opacity: 0}}, {{y: 0, scale: 1, opacity: 1, duration: 0.24, ease: "back.out(1.7)"}}, {round(t0 + 0.06, 2)});',
                f'tl.fromTo("#{card_id}", {{scale: 0.86, y: 38, opacity: 0}}, {{scale: 1, y: 0, opacity: 1, duration: 0.28, ease: "back.out(1.6)"}}, {t0});',
                f'tl.fromTo("#bd-{idx}", {{scale: 0.72, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.22, ease: "back.out(2.0)"}}, {round(t0 + 0.06, 2)});',
                f'tl.fromTo("#hd-{idx}", {{y: 20, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.24, ease: "power3.out"}}, {round(t0 + 0.11, 2)});',
                f'tl.fromTo("#ab-{idx}", {{scaleX: 0}}, {{scaleX: 1, duration: 0.30, ease: "power2.out"}}, {round(t0 + 0.17, 2)});',
            ])

        scene_html.append(f"""
        <div class="clip scene" id="scene-{idx}" data-start="{t0}" data-duration="{dur}" data-track-index="1">
          <video id="{vid_id}" class="bg-vid" src="{s['src']}" muted playsinline preload="auto" loop></video>
          <div class="shade"></div>
          {inner}
        </div>""")

    cap_html = []
    for i, c in enumerate(captions):
        cd = max(0.32, round(c["end"] - c["start"], 2))
        rich = style_caption_html(c["text"], accent)
        cap_html.append(
            f'<div class="clip cap-box" id="cap-{i}" data-start="{c["start"]}" data-duration="{cd}" data-track-index="3">'
            f'<div class="cap-pill" id="caps-{i}">{rich}</div></div>'
        )
        tween_lines.append(
            f'tl.fromTo("#caps-{i}", {{scale: 0.84, y: 14, opacity: 0}}, {{scale: 1, y: 0, opacity: 1, duration: 0.14, ease: "back.out(1.9)"}}, {c["start"]});'
        )

    doc = f"""<!doctype html>
<html lang="{html.escape(cfg.get('language', 'bn'))}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=1080, height=1920">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #050811; font-family: "Noto Sans Bengali", "DejaVu Sans", sans-serif; }}
    #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; }}
    .scene {{ position: absolute; inset: 0; width: 1080px; height: 1920px; z-index: 1; overflow: hidden; }}
    .bg-vid {{ position: absolute; inset: 0; width: 1080px; height: 1920px; object-fit: cover; transform-origin: center center; }}
    .shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(4,8,18,0.68) 0%, rgba(4,8,18,0.22) 34%, rgba(4,8,18,0.78) 72%, rgba(4,8,18,0.95) 100%); }}
    .brand {{ position: absolute; top: 82px; left: 60px; padding: 12px 28px; border-radius: 999px; background: rgba(9,15,28,0.84); border: 2px solid rgba(255,255,255,0.22); color: #ffffff; font-weight: 800; font-size: 25px; letter-spacing: 1.8px; z-index: 8; white-space: nowrap; box-shadow: 0 10px 28px rgba(0,0,0,0.45); }}
    .step-counter {{ position: absolute; top: 82px; right: 60px; padding: 12px 24px; border-radius: 999px; background: rgba(9,15,28,0.86); border: 2px solid {accent}; color: {accent}; font-weight: 800; font-size: 26px; letter-spacing: 1.5px; z-index: 8; box-shadow: 0 0 24px rgba(0,229,255,0.22); }}
    .top-chip {{ position: absolute; left: 64px; bottom: 880px; display: inline-block; padding: 12px 26px; border-radius: 18px; background: rgba(10,16,30,0.88); border: 2px solid {accent}; color: #f8fafc; font-weight: 800; font-size: 26px; letter-spacing: 0.8px; z-index: 5; box-shadow: 0 12px 30px rgba(0,0,0,0.45); }}
    .card {{ position: absolute; left: 60px; right: 60px; bottom: 430px; background: rgba(7,12,24,0.86); border-radius: 38px; padding: 48px 42px; overflow: hidden; box-shadow: 0 30px 78px rgba(0,0,0,0.60); backdrop-filter: blur(12px); }}
    .card-center {{ text-align: center; border: 2.5px solid {accent}; }}
    .card-left {{ text-align: left; border: 2px solid rgba(255,255,255,0.16); border-left: 12px solid {accent}; }}
    .laser-line {{ position: absolute; top: 0; left: 0; right: 0; height: 6px; background: linear-gradient(90deg, transparent 0%, {accent} 50%, transparent 100%); opacity: 0.9; }}
    .badge {{ display: inline-block; background: {accent}; color: #060b16; font-weight: 900; font-size: 25px; padding: 9px 26px; border-radius: 999px; margin-bottom: 20px; letter-spacing: 1px; }}
    .step-tag {{ display: inline-block; color: {accent}; font-weight: 800; font-size: 26px; letter-spacing: 1.5px; margin-bottom: 18px; }}
    .headline {{ color: #ffffff; font-size: 72px; font-weight: 900; line-height: 1.22; text-shadow: 0 6px 20px rgba(0,0,0,0.55); }}
    .hl-sm {{ font-size: 58px; line-height: 1.24; }}
    .accent-bar {{ width: 170px; height: 7px; background: {accent}; border-radius: 99px; margin: 22px 0 24px 0; transform-origin: left center; }}
    .card-center .accent-bar {{ margin: 22px auto 24px auto; transform-origin: center center; }}
    .mini-grid {{ display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; }}
    .card-left .mini-grid {{ justify-content: flex-start; }}
    .mini-card {{ display: inline-block; background: rgba(255,255,255,0.09); border: 1.5px solid rgba(255,255,255,0.20); color: #f1f5f9; font-size: 31px; font-weight: 700; padding: 12px 24px; border-radius: 18px; box-shadow: 0 8px 22px rgba(0,0,0,0.35); }}
    .cta-card {{ text-align: center; border: 3px solid {accent}; padding: 56px 42px; }}
    .cta-title {{ color: #f1f5f9; font-size: 42px; font-weight: 800; margin-bottom: 28px; line-height: 1.3; }}
    .cta-btn {{ display: inline-block; background: {accent}; color: #060b16; font-size: 54px; font-weight: 900; padding: 26px 58px; border-radius: 999px; margin-bottom: 26px; box-shadow: 0 14px 42px rgba(0,229,255,0.45); }}
    .cta-footer {{ color: #cbd5e1; font-size: 34px; font-weight: 700; letter-spacing: 0.5px; }}
    .cap-box {{ position: absolute; left: 56px; right: 56px; bottom: 175px; z-index: 9; text-align: center; }}
    .cap-pill {{ display: inline-block; background: rgba(5,9,19,0.90); color: #ffffff; font-size: 46px; font-weight: 900; line-height: 1.28; padding: 18px 36px; border-radius: 24px; border: 2px solid rgba(255,255,255,0.18); border-bottom: 5px solid {accent}; max-width: 940px; box-shadow: 0 16px 36px rgba(0,0,0,0.58); text-shadow: 0 3px 12px rgba(0,0,0,0.65); }}
    .cw-hl {{ font-weight: 900; }}
    .prog-track {{ position: absolute; left: 60px; right: 60px; bottom: 82px; height: 10px; background: rgba(255,255,255,0.22); border-radius: 99px; z-index: 9; overflow: hidden; }}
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
    mixed_audio = mix_audio(vo_wav, scenes, total_dur)
    build_hyperframes_html(cfg, scenes, captions, total_dur)
    if not render_with_hyperframes():
        render_ffmpeg_fallback(scenes, mixed_audio, total_dur)
    print(f"[DONE] Ultra Pro-level Reel rendered -> {OUT_MP4}")


if __name__ == "__main__":
    main()
