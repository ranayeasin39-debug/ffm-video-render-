"""
Modular UI Motion Visual Templates & Styles (v3) for AI Reel Pipeline.
Upgrades:
  - Transparent stock-footage overlay mode (renders cleanly over Pixabay/Coverr video)
  - Rich multi-layer UI motion cards (floating mini-metric pills, animated timeline bar,
    glowing ring icon, waveform equalizer, checklist strip, and CTA comment box)
  - 4 distinct visual styles (9:16, 1080x1920, deterministic GSAP timeline):
      kinetic_yellow_black | cyber_neon | minimal_editorial | bold_gradient
"""

from __future__ import annotations

import html
import json
from typing import Any, Dict, List

TEMPLATES: Dict[str, Dict[str, str]] = {
    "kinetic_yellow_black": {
        "name": "Kinetic Yellow/Black",
        "dark_bg": "#060606",
        "alt_bg": "#FFE11A",
        "dark_fg": "#FFFFFF",
        "alt_fg": "#060606",
        "accent": "#F93B00",
        "accent2": "#FFE11A",
        "card_dark": "rgba(10,10,10,0.72)",
        "card_alt": "rgba(255,225,26,0.88)",
        "border_dark": "rgba(255,225,26,0.55)",
        "border_alt": "rgba(6,6,6,0.32)",
    },
    "cyber_neon": {
        "name": "Cyber Neon",
        "dark_bg": "#050914",
        "alt_bg": "#0D1528",
        "dark_fg": "#F0F6FF",
        "alt_fg": "#E6FFF9",
        "accent": "#00F5D4",
        "accent2": "#7B61FF",
        "card_dark": "rgba(6,14,28,0.74)",
        "card_alt": "rgba(18,22,48,0.76)",
        "border_dark": "rgba(0,245,212,0.55)",
        "border_alt": "rgba(123,97,255,0.60)",
    },
    "minimal_editorial": {
        "name": "Minimal Editorial",
        "dark_bg": "#F7F5F0",
        "alt_bg": "#151515",
        "dark_fg": "#141414",
        "alt_fg": "#F7F5F0",
        "accent": "#D9480F",
        "accent2": "#2B59C3",
        "card_dark": "rgba(247,245,240,0.86)",
        "card_alt": "rgba(20,20,20,0.80)",
        "border_dark": "rgba(20,20,20,0.22)",
        "border_alt": "rgba(247,245,240,0.30)",
    },
    "bold_gradient": {
        "name": "Bold Gradient",
        "dark_bg": "#140A2E",
        "alt_bg": "#2B0F4C",
        "dark_fg": "#FFFFFF",
        "alt_fg": "#FFF8E7",
        "accent": "#FF5E7E",
        "accent2": "#FFB703",
        "card_dark": "rgba(20,10,46,0.72)",
        "card_alt": "rgba(43,15,76,0.74)",
        "border_dark": "rgba(255,94,126,0.58)",
        "border_alt": "rgba(255,183,3,0.60)",
    },
}

SVG_ICONS: Dict[str, str] = {
    "spark": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4L12 2z"/></svg>',
    "mic": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3M8 21h8"/></svg>',
    "doc": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>',
    "mail": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/></svg>',
    "camera": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2z"/><circle cx="12" cy="13" r="4"/></svg>',
    "calendar": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
    "bolt": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "comment": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.38 8.38 0 01-.9 3.8 8.5 8.5 0 01-7.6 4.7 8.38 8.38 0 01-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 01-.9-3.8 8.5 8.5 0 014.7-7.6 8.38 8.38 0 013.8-.9h.5a8.48 8.48 0 018 8v.5z"/></svg>',
}

ICON_CYCLE = ["spark", "mic", "doc", "mail", "camera", "calendar", "bolt", "comment"]


def _escape(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def pick_icon(beat: Dict[str, Any], index: int) -> str:
    key = str(beat.get("icon", "")).lower().strip()
    if key in SVG_ICONS:
        return SVG_ICONS[key]
    text = f"{beat.get('badge', '')} {beat.get('keyword', '')} {beat.get('sub', '')}".lower()
    if any(k in text for k in ["voice", "mic", "ভয়েস", "অডিও"]):
        return SVG_ICONS["mic"]
    if any(k in text for k in ["pdf", "doc", "summary", "নোট", "সামারি", "সারসংক্ষেপ"]):
        return SVG_ICONS["doc"]
    if any(k in text for k in ["mail", "reply", "ইমেইল", "মেসেজ", "রিপ্লাই"]):
        return SVG_ICONS["mail"]
    if any(k in text for k in ["camera", "photo", "ছবি", "ক্যামেরা"]):
        return SVG_ICONS["camera"]
    if any(k in text for k in ["schedule", "plan", "শিডিউল", "পরিকল্পনা"]):
        return SVG_ICONS["calendar"]
    if any(k in text for k in ["comment", "cta", "ফলো", "কমেন্ট"]):
        return SVG_ICONS["comment"]
    return SVG_ICONS[ICON_CYCLE[index % len(ICON_CYCLE)]]


def build_hyperframes_html(
    *,
    beats: List[Dict[str, Any]],
    captions: List[Dict[str, Any]],
    total_duration: float,
    template_style: str = "kinetic_yellow_black",
    brand: str = "AI REEL STUDIO",
    cta_keyword: str = "AI",
    show_captions: bool = True,
    transparent_bg: bool = False,
    width: int = 1080,
    height: int = 1920,
    gsap_src: str = "gsap.min.js",
) -> str:
    """Return a deterministic HyperFrames/GSAP HTML composition with layered UI motion visuals."""
    t = TEMPLATES.get(template_style, TEMPLATES["kinetic_yellow_black"])
    total_duration = max(float(total_duration), 3.0)
    num_beats = max(len(beats), 1)

    scenes_html: List[str] = []
    for idx, beat in enumerate(beats):
        start = float(beat.get("start", idx * (total_duration / num_beats)))
        end = float(beat.get("end", (idx + 1) * (total_duration / num_beats)))
        dur = max(end - start, 0.5)
        is_alt = idx % 2 == 1
        bg = "transparent" if transparent_bg else (t["alt_bg"] if is_alt else t["dark_bg"])
        fg = "#FFFFFF" if transparent_bg else (t["alt_fg"] if is_alt else t["dark_fg"])
        card_bg = "rgba(8,10,16,0.72)" if transparent_bg else (t["card_alt"] if is_alt else t["card_dark"])
        border = t["border_dark"] if (transparent_bg or not is_alt) else t["border_alt"]
        badge_bg = t["accent"] if (transparent_bg or not is_alt) else (t["dark_bg"] if template_style == "kinetic_yellow_black" else t["accent2"])
        badge_fg = "#FFFFFF" if badge_bg != "#FFE11A" else "#060606"

        is_cta = idx == num_beats - 1
        icon_svg = pick_icon(beat, idx)
        badge = _escape(beat.get("badge", f"STEP {idx + 1:02d}"))
        keyword = _escape(beat.get("keyword", beat.get("title", "")))
        sub = _escape(beat.get("sub", ""))
        pct = int(round(((idx + 1) / num_beats) * 100))

        extra_cta = ""
        if is_cta:
            extra_cta = f"""
            <div class="cta-box anim-el" style="border-color:{t['accent']}; background:{card_bg};">
              <span class="cta-label">COMMENT</span>
              <span class="cta-pill" style="background:{t['accent']}; color:#fff;">"{_escape(cta_keyword)}"</span>
            </div>"""

        mini_status = "LIVE AI WORKFLOW" if idx == 0 else ("FINAL STEP" if is_cta else f"STEP {idx + 1:02d} ACTIVE")
        bg_decor = ""
        if not transparent_bg:
            if template_style == "cyber_neon":
                bg_decor = '<div class="cyber-grid"></div><div class="neon-orb orb-a"></div><div class="neon-orb orb-b"></div>'
            elif template_style == "bold_gradient":
                bg_decor = f'<div class="grad-blob" style="background:radial-gradient(circle, {t["accent"]}66 0%, transparent 70%);"></div><div class="grad-blob-2" style="background:radial-gradient(circle, {t["accent2"]}55 0%, transparent 70%);"></div>'
            elif template_style == "minimal_editorial":
                bg_decor = f'<div class="editorial-line" style="background:{t["accent"]};"></div>'
            else:
                bg_decor = f'<div class="kinetic-stripe" style="background:{t["accent"]}; opacity:0.14;"></div>'

        kw_len = len(str(beat.get("keyword", "")))
        kw_size = 86 if kw_len <= 14 else (70 if kw_len <= 24 else 56)

        scenes_html.append(
            f"""
            <section id="scene-{idx}" class="scene clip" data-start="{start:.3f}" data-duration="{dur:.3f}"
              data-track-index="1" style="background:{bg}; color:{fg};">
              {bg_decor}
              <div class="safe-frame">
                <div class="top-row anim-el">
                  <span class="brand-chip" style="border-color:{border}; color:{fg}; background:rgba(0,0,0,0.35);">
                    <span class="live-dot" style="background:{t['accent']};"></span>{_escape(brand)}
                  </span>
                  <span class="scene-counter" style="color:{fg}; background:rgba(0,0,0,0.35); border-color:{border};">{idx + 1:02d} / {num_beats:02d}</span>
                </div>

                <div class="floating-pills">
                  <div class="mini-pill anim-el" style="border-color:{border}; background:{card_bg}; color:{fg};">
                    <span class="pill-tag" style="background:{t['accent2']}; color:#060606;">AI</span>
                    <span>{mini_status}</span>
                  </div>
                  <div class="mini-pill anim-el" style="border-color:{border}; background:{card_bg}; color:{fg};">
                    <span>PROGRESS</span>
                    <strong style="color:{t['accent2']};">{pct}%</strong>
                  </div>
                </div>

                <div class="hero-card anim-el" style="background:{card_bg}; border-color:{border};">
                  <div class="icon-wrap anim-el">
                    <div class="icon-ring" style="border-color:{t['accent2']};"></div>
                    <div class="icon-circle" style="background:{badge_bg}; color:{badge_fg};">
                      {icon_svg}
                    </div>
                  </div>
                  <div class="badge anim-el" style="background:{badge_bg}; color:{badge_fg};">{badge}</div>
                  <h1 class="keyword anim-el" style="font-size:{kw_size}px; color:{fg};">{keyword}</h1>
                  <p class="sub anim-el" style="color:{fg}; opacity:0.92;">{sub}</p>

                  <div class="editor-strip anim-el" style="border-color:{border}; background:rgba(0,0,0,0.28);">
                    <div class="strip-bar" style="background:{t['accent']}; width:{max(22, pct)}%;"></div>
                    <div class="strip-meta">
                      <span>VOICE SYNC</span>
                      <span>HD 9:16</span>
                    </div>
                  </div>

                  <div class="wave-bars anim-el">
                    <span style="background:{t['accent']};"></span>
                    <span style="background:{t['accent2']};"></span>
                    <span style="background:{t['accent']};"></span>
                    <span style="background:{t['accent2']};"></span>
                    <span style="background:{t['accent']};"></span>
                    <span style="background:{t['accent2']};"></span>
                    <span style="background:{t['accent']};"></span>
                  </div>
                  {extra_cta}
                </div>
              </div>
            </section>
            """
        )

    captions_html = ""
    if show_captions and captions:
        cap_items = []
        for cidx, cap in enumerate(captions):
            c_start = float(cap.get("start", 0.0))
            c_end = float(cap.get("end", c_start + 1.5))
            c_dur = max(c_end - c_start, 0.25)
            c_text = _escape(cap.get("text", ""))
            if not c_text:
                continue
            cap_items.append(
                f'<div id="cap-{cidx}" class="caption-pill clip" data-start="{c_start:.3f}" data-duration="{c_dur:.3f}" data-track-index="2">'
                f'<span class="caption-inner">{c_text}</span></div>'
            )
        captions_html = '<div class="captions-layer" data-track-kind="captions">' + "".join(cap_items) + "</div>"

    beats_json = json.dumps(
        [
            {
                "id": f"scene-{i}",
                "start": round(float(b.get("start", i * (total_duration / num_beats))), 3),
                "end": round(float(b.get("end", (i + 1) * (total_duration / num_beats))), 3),
            }
            for i, b in enumerate(beats)
        ]
    )

    caps_json = (
        json.dumps(
            [
                {
                    "id": f"cap-{i}",
                    "start": round(float(c.get("start", 0.0)), 3),
                    "end": round(float(c.get("end", float(c.get("start", 0.0)) + 1.2)), 3),
                }
                for i, c in enumerate(captions)
                if str(c.get("text", "")).strip()
            ]
        )
        if show_captions
        else "[]"
    )

    body_bg = "transparent" if transparent_bg else t["dark_bg"]
    return f"""<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={width}, height={height}, initial-scale=1.0" />
<title>{_escape(brand)} — {_escape(t['name'])}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: {body_bg};
    font-family: "Noto Sans Bengali", "Lohit Bengali", "Hind Siliguri", "Inter", system-ui, sans-serif;
  }}
  #root {{
    position: relative;
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: {body_bg};
  }}
  .scene {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1;
    opacity: 0;
    pointer-events: none;
  }}
  .safe-frame {{
    position: relative;
    z-index: 3;
    width: 88%;
    height: 82%;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    gap: 34px;
  }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .brand-chip {{
    border: 2px solid;
    border-radius: 999px;
    padding: 12px 26px;
    font-size: 26px;
    font-weight: 800;
    letter-spacing: 0.08em;
    display: inline-flex;
    align-items: center;
    gap: 12px;
  }}
  .live-dot {{
    width: 14px;
    height: 14px;
    border-radius: 50%;
    display: inline-block;
  }}
  .scene-counter {{
    font-size: 26px;
    font-weight: 800;
    letter-spacing: 0.12em;
    border: 2px solid;
    border-radius: 999px;
    padding: 10px 22px;
  }}
  .floating-pills {{
    display: flex;
    justify-content: space-between;
    gap: 18px;
    margin-top: 24px;
  }}
  .mini-pill {{
    border: 2px solid;
    border-radius: 22px;
    padding: 14px 24px;
    font-size: 24px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    gap: 12px;
    backdrop-filter: blur(12px);
  }}
  .pill-tag {{
    padding: 4px 12px;
    border-radius: 10px;
    font-size: 20px;
    font-weight: 900;
  }}
  .hero-card {{
    border: 3px solid;
    border-radius: 48px;
    padding: 64px 52px;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 30px;
    backdrop-filter: blur(18px);
    box-shadow: 0 28px 80px rgba(0,0,0,0.35);
    margin-top: 38px;
  }}
  .icon-wrap {{
    position: relative;
    width: 152px;
    height: 152px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .icon-ring {{
    position: absolute;
    inset: 0;
    border: 4px dashed;
    border-radius: 46px;
    opacity: 0.78;
  }}
  .icon-circle {{
    width: 122px;
    height: 122px;
    border-radius: 34px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .icon-circle svg {{ width: 62px; height: 62px; }}
  .badge {{
    padding: 12px 32px;
    border-radius: 999px;
    font-size: 30px;
    font-weight: 800;
    letter-spacing: 0.06em;
  }}
  .keyword {{
    font-weight: 900;
    line-height: 1.22;
    word-break: break-word;
  }}
  .sub {{
    font-size: 38px;
    font-weight: 600;
    line-height: 1.48;
    max-width: 94%;
  }}
  .editor-strip {{
    width: 100%;
    border: 2px solid;
    border-radius: 18px;
    padding: 12px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .strip-bar {{
    height: 12px;
    border-radius: 999px;
  }}
  .strip-meta {{
    display: flex;
    justify-content: space-between;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.08em;
    opacity: 0.85;
  }}
  .wave-bars {{
    display: flex;
    align-items: center;
    gap: 12px;
    height: 46px;
  }}
  .wave-bars span {{
    display: block;
    width: 10px;
    height: 24px;
    border-radius: 999px;
  }}
  .cta-box {{
    margin-top: 8px;
    border: 3px solid;
    border-radius: 28px;
    padding: 18px 34px;
    display: flex;
    align-items: center;
    gap: 18px;
  }}
  .cta-label {{ font-size: 28px; font-weight: 800; letter-spacing: 0.08em; }}
  .cta-pill {{ font-size: 34px; font-weight: 900; padding: 10px 26px; border-radius: 16px; }}
  .progress-track {{
    position: absolute;
    left: 60px;
    right: 60px;
    bottom: 66px;
    height: 12px;
    border-radius: 999px;
    background: rgba(255,255,255,0.24);
    z-index: 10;
    overflow: hidden;
  }}
  .progress-fill {{
    height: 100%;
    width: 100%;
    transform-origin: left center;
    transform: scaleX(0);
    background: {t['accent']};
  }}
  .captions-layer {{
    position: absolute;
    left: 60px;
    right: 60px;
    bottom: 118px;
    z-index: 9;
    display: flex;
    justify-content: center;
    pointer-events: none;
  }}
  .caption-pill {{
    position: absolute;
    bottom: 0;
    opacity: 0;
    max-width: 960px;
  }}
  .caption-inner {{
    display: inline-block;
    background: rgba(6,6,6,0.88);
    color: #FFFFFF;
    border: 3px solid {t['accent']};
    border-radius: 24px;
    padding: 16px 34px;
    font-size: 38px;
    font-weight: 800;
    line-height: 1.42;
    text-align: center;
    box-shadow: 0 12px 32px rgba(0,0,0,0.45);
  }}
  .cyber-grid {{
    position: absolute;
    inset: 0;
    background-image: linear-gradient(rgba(0,245,212,0.10) 1px, transparent 1px),
                      linear-gradient(90deg, rgba(0,245,212,0.10) 1px, transparent 1px);
    background-size: 72px 72px;
    z-index: 1;
  }}
  .neon-orb {{
    position: absolute;
    width: 580px;
    height: 580px;
    border-radius: 50%;
    filter: blur(110px);
    z-index: 1;
  }}
  .orb-a {{ top: -120px; left: -100px; background: rgba(0,245,212,0.32); }}
  .orb-b {{ bottom: -140px; right: -120px; background: rgba(123,97,255,0.38); }}
  .grad-blob {{ position: absolute; width: 920px; height: 920px; top: -180px; right: -220px; z-index: 1; }}
  .grad-blob-2 {{ position: absolute; width: 840px; height: 840px; bottom: -180px; left: -200px; z-index: 1; }}
  .editorial-line {{ position: absolute; left: 0; top: 0; width: 22px; height: 100%; z-index: 2; }}
  .kinetic-stripe {{
    position: absolute;
    width: 140%;
    height: 240px;
    top: 40%;
    left: -20%;
    transform: rotate(-12deg);
    z-index: 1;
  }}
</style>
</head>
<body>
  <div id="root" data-composition-id="reel-v3" data-width="{width}" data-height="{height}" data-duration="{total_duration:.3f}">
    {''.join(scenes_html)}
    {captions_html}
    <div class="progress-track"><div id="progressFill" class="progress-fill"></div></div>
  </div>
  <script src="{_escape(gsap_src)}"></script>
  <script>
    (function () {{
      const total = {total_duration:.3f};
      const beats = {beats_json};
      const caps = {caps_json};

      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});

      tl.fromTo("#progressFill", {{ scaleX: 0 }}, {{ scaleX: 1, duration: total, ease: "none" }}, 0);

      beats.forEach((b) => {{
        const el = document.getElementById(b.id);
        if (!el) return;
        const dur = Math.max(b.end - b.start, 0.4);
        const kids = el.querySelectorAll(".anim-el");
        const bars = el.querySelectorAll(".wave-bars span");
        const ring = el.querySelector(".icon-ring");

        tl.set(el, {{ opacity: 1, zIndex: 4 }}, b.start);
        tl.fromTo(
          kids,
          {{ y: 46, opacity: 0, scale: 0.94 }},
          {{ y: 0, opacity: 1, scale: 1, duration: Math.min(0.45, dur * 0.35), stagger: 0.055, ease: "back.out(1.2)" }},
          b.start
        );

        if (ring) {{
          tl.fromTo(ring, {{ rotation: 0 }}, {{ rotation: 90, duration: dur, ease: "none" }}, b.start);
        }}

        if (bars.length) {{
          const cycles = Math.max(1, Math.floor(dur / 0.3));
          bars.forEach((bar, i) => {{
            tl.fromTo(
              bar,
              {{ scaleY: 0.4 }},
              {{ scaleY: 1.65, duration: 0.28, yoyo: true, repeat: Math.max(0, cycles - 1), ease: "sine.inOut" }},
              b.start + i * 0.04
            );
          }});
        }}

        tl.to(el, {{ opacity: 0, duration: 0.2, ease: "power1.in" }}, Math.max(b.start, b.end - 0.2));
        tl.set(el, {{ zIndex: 1 }}, b.end);
      }});

      caps.forEach((c) => {{
        const el = document.getElementById(c.id);
        if (!el) return;
        tl.set(el, {{ opacity: 1 }}, c.start);
        tl.fromTo(el, {{ y: 18, scale: 0.94 }}, {{ y: 0, scale: 1, duration: 0.14, ease: "power2.out" }}, c.start);
        tl.set(el, {{ opacity: 0 }}, c.end);
      }});

      window.__timelines["reel-v3"] = tl;
      window.__seekTo = function (sec) {{
        tl.seek(Math.max(0, Math.min(total, sec)), false);
      }};
      window.__seekTo(0);
    }})();
  </script>
</body>
</html>
"""
