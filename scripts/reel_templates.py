"""
Modular UI Motion Explainer Templates (v4) — inspired by high-retention 2.5D creator reels.

Key features:
  - Default theme `explainer_orange`: alternating warm cream (#F7F3EC) & deep dark (#0A0A0E)
    with signature vibrant orange (#FF5A1F) accents (plus kinetic_yellow_black, cyber_neon, bold_gradient)
  - Persistent top step progress tracker (1 - 2 - 3 - 4 - 5...) with animated orange checkmarks
  - 6 DISTINCT animated UI mockup scene types cycled across beats so no two consecutive scenes look identical:
      hook       - Big bold headline + dual floating card mockups + badge
      toggle     - Smartphone mockup with animated sliding Chat/ON toggle + clicking cursor
      checklist  - Dark panel with 3 staggered rows ticking orange checkmarks sequentially
      card_stack - Stacked deck card with index number badge + animated progress curve
      timeline   - Mini video-editor timeline scrubber with moving orange playhead
      cta        - Tactile dual buttons (FOLLOW mint + COMMENT orange) + floating bubble + cursor
  - Kinetic 1-3 word captions with active-word orange highlight
  - Deterministic GSAP paused timeline + transparent overlay support for Pixabay/Coverr stock footage
"""

from __future__ import annotations

import html
import json
from typing import Any, Dict, List

TEMPLATES: Dict[str, Dict[str, str]] = {
    "explainer_orange": {
        "name": "Explainer Cream/Dark/Orange",
        "dark_bg": "#0A0A0E",
        "alt_bg": "#F7F3EC",
        "dark_fg": "#FFFFFF",
        "alt_fg": "#111114",
        "accent": "#FF5A1F",
        "accent2": "#4CE0B3",
        "card_dark": "#15151B",
        "card_alt": "#141418",
        "border_dark": "rgba(255,255,255,0.12)",
        "border_alt": "rgba(17,17,20,0.14)",
    },
    "kinetic_yellow_black": {
        "name": "Kinetic Yellow/Black",
        "dark_bg": "#060606",
        "alt_bg": "#FFE11A",
        "dark_fg": "#FFFFFF",
        "alt_fg": "#060606",
        "accent": "#F93B00",
        "accent2": "#FFE11A",
        "card_dark": "#141414",
        "card_alt": "#0D0D0D",
        "border_dark": "rgba(255,225,26,0.35)",
        "border_alt": "rgba(6,6,6,0.22)",
    },
    "cyber_neon": {
        "name": "Cyber Neon",
        "dark_bg": "#050914",
        "alt_bg": "#0D1528",
        "dark_fg": "#F0F6FF",
        "alt_fg": "#E6FFF9",
        "accent": "#00F5D4",
        "accent2": "#7B61FF",
        "card_dark": "#0C162B",
        "card_alt": "#141F3A",
        "border_dark": "rgba(0,245,212,0.45)",
        "border_alt": "rgba(123,97,255,0.45)",
    },
    "bold_gradient": {
        "name": "Bold Gradient",
        "dark_bg": "#140A2E",
        "alt_bg": "#241145",
        "dark_fg": "#FFFFFF",
        "alt_fg": "#FFF8E7",
        "accent": "#FF5E7E",
        "accent2": "#FFB703",
        "card_dark": "#231246",
        "card_alt": "#2E1759",
        "border_dark": "rgba(255,94,126,0.45)",
        "border_alt": "rgba(255,183,3,0.45)",
    },
}

SVG_ICONS: Dict[str, str] = {
    "spark": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4L12 2z"/></svg>',
    "mic": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3M8 21h8"/></svg>',
    "doc": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>',
    "mail": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/></svg>',
    "camera": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2z"/><circle cx="12" cy="13" r="4"/></svg>',
    "calendar": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
    "bolt": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "comment": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 11.5a8.38 8.38 0 01-.9 3.8 8.5 8.5 0 01-7.6 4.7 8.38 8.38 0 01-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 01-.9-3.8 8.5 8.5 0 014.7-7.6 8.38 8.38 0 013.8-.9h.5a8.48 8.48 0 018 8v.5z"/></svg>',
}

CURSOR_SVG = (
    '<svg class="cursor-svg" viewBox="0 0 36 36" fill="none">'
    '<path d="M10 4L28 19L19 21L15 30L10 4Z" fill="#FFFFFF" stroke="#111114" stroke-width="2.4" stroke-linejoin="round"/>'
    '</svg>'
)

SCENE_CYCLE = ["toggle", "checklist", "card_stack", "timeline"]


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def pick_icon(beat: Dict[str, Any], index: int) -> str:
    key = str(beat.get("icon", "")).lower().strip()
    if key in SVG_ICONS:
        return SVG_ICONS[key]
    txt = f"{beat.get('badge', '')} {beat.get('keyword', '')} {beat.get('sub', '')}".lower()
    if any(k in txt for k in ["voice", "mic", "ভয়েস", "অডিও"]):
        return SVG_ICONS["mic"]
    if any(k in txt for k in ["pdf", "doc", "summary", "নোট", "সামারি", "সারসংক্ষেপ"]):
        return SVG_ICONS["doc"]
    if any(k in txt for k in ["mail", "reply", "ইমেইল", "মেসেজ", "রিপ্লাই"]):
        return SVG_ICONS["mail"]
    if any(k in txt for k in ["camera", "photo", "ছবি", "ক্যামেরা"]):
        return SVG_ICONS["camera"]
    if any(k in txt for k in ["schedule", "plan", "শিডিউল", "পরিকল্পনা"]):
        return SVG_ICONS["calendar"]
    if any(k in txt for k in ["comment", "cta", "ফলো", "কমেন্ট"]):
        return SVG_ICONS["comment"]
    keys = list(SVG_ICONS.keys())
    return SVG_ICONS[keys[index % len(keys)]]


def choose_scene_type(beat: Dict[str, Any], idx: int, total: int) -> str:
    explicit = str(beat.get("scene_type", "")).lower().strip()
    if explicit in ("hook", "toggle", "checklist", "card_stack", "timeline", "cta"):
        return explicit
    if idx == 0:
        return "hook"
    if idx == total - 1:
        return "cta"
    return SCENE_CYCLE[(idx - 1) % len(SCENE_CYCLE)]


def _render_caption_html(text: str, accent: str) -> str:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return ""
    hl_idx = min(len(words) - 1, 1 if len(words) == 2 else (len(words) // 2))
    out = []
    for i, w in enumerate(words):
        esc_w = _esc(w)
        if i == hl_idx:
            out.append(f'<span class="cap-hl" style="color:{accent};">{esc_w}</span>')
        else:
            out.append(f'<span class="cap-word">{esc_w}</span>')
    return " ".join(out)


def _render_scene_body(
    scene_type: str,
    beat: Dict[str, Any],
    idx: int,
    t: Dict[str, str],
    cta_keyword: str,
) -> str:
    icon_svg = pick_icon(beat, idx)
    badge = _esc(beat.get("badge", f"STEP {idx + 1:02d}"))
    keyword = _esc(beat.get("keyword", ""))
    sub = _esc(beat.get("sub", ""))
    accent = t["accent"]
    accent2 = t["accent2"]

    if scene_type == "hook":
        return f"""
        <div class="hook-layout">
          <div class="hook-pill anim-el" style="background:{accent}; color:#fff;">{badge}</div>
          <h1 class="hook-title anim-el">{keyword}</h1>
          <div class="hook-stage anim-el">
            <div class="phone-card">
              <div class="phone-notch"></div>
              <div class="app-tile" style="background:linear-gradient(135deg,{accent},{accent2});">
                {icon_svg}
              </div>
              <div class="phone-mini-bars"><span></span><span></span><span></span></div>
            </div>
            <div class="side-tile anim-el" style="background:{accent};">
              <span class="big-q">?</span>
            </div>
          </div>
          <p class="scene-sub anim-el">{sub}</p>
        </div>"""

    if scene_type == "toggle":
        return f"""
        <div class="mockup-layout">
          <div class="step-label anim-el" style="color:{accent};">{badge}</div>
          <h1 class="mockup-title anim-el">{keyword}</h1>
          <div class="phone-settings anim-el">
            <div class="settings-hdr">Task Settings</div>
            <div class="settings-row">
              <div class="settings-meta">
                <strong>AI Auto Mode</strong>
                <span>{sub}</span>
              </div>
              <div class="toggle-track" style="border-color:{accent};">
                <div class="toggle-knob" style="background:{accent};"></div>
              </div>
            </div>
            <div class="settings-ghost"></div>
            <div class="settings-ghost short"></div>
            <div class="cursor-wrap">{CURSOR_SVG}</div>
          </div>
        </div>"""

    if scene_type == "checklist":
        items = beat.get("items") or [
            sub if sub else "Auto Script & Hook",
            "Voiceover & SFX Sync",
            "Captions & HD Export",
        ]
        rows = "".join(
            f"""
            <div class="chk-row">
              <span class="chk-box" style="border-color:{accent};"><span class="chk-mark" style="background:{accent};">✓</span></span>
              <span class="chk-text">{_esc(item)}</span>
            </div>"""
            for item in items[:3]
        )
        return f"""
        <div class="mockup-layout">
          <div class="step-label anim-el" style="color:{accent};">{badge}</div>
          <h1 class="mockup-title anim-el">{keyword}</h1>
          <div class="chk-panel anim-el">
            <div class="chk-top">
              <span class="chk-dot" style="background:{accent};"></span>
              <span>AI Task Running...</span>
            </div>
            {rows}
          </div>
        </div>"""

    if scene_type == "card_stack":
        return f"""
        <div class="mockup-layout">
          <div class="step-label anim-el" style="color:{accent};">{badge}</div>
          <div class="stack-wrap anim-el">
            <div class="stack-back-2"></div>
            <div class="stack-back-1"></div>
            <div class="stack-front">
              <div class="stack-icon" style="background:{accent};">{icon_svg}</div>
              <div class="stack-title">{keyword}</div>
              <div class="stack-sub">{sub}</div>
              <div class="spark-line">
                <svg viewBox="0 0 360 80" fill="none">
                  <path class="curve-path" d="M12 66 C 80 62, 110 28, 175 34 S 265 18, 348 12" stroke="{accent}" stroke-width="6" stroke-linecap="round"/>
                  <circle cx="175" cy="34" r="7" fill="#fff" stroke="{accent}" stroke-width="4"/>
                  <circle cx="348" cy="12" r="8" fill="{accent}"/>
                </svg>
              </div>
              <div class="stack-num" style="background:{accent};">{idx + 1}</div>
            </div>
          </div>
        </div>"""

    if scene_type == "timeline":
        return f"""
        <div class="mockup-layout">
          <div class="step-label anim-el" style="color:{accent};">{badge}</div>
          <h1 class="mockup-title anim-el">{keyword}</h1>
          <div class="timeline-card anim-el">
            <div class="tl-preview">
              <div class="tl-badge" style="background:{accent};">9:16 HD</div>
              <div class="tl-icon">{icon_svg}</div>
              <div class="tl-sub">{sub}</div>
            </div>
            <div class="tl-track">
              <div class="tl-clip c1">01</div>
              <div class="tl-clip c2">02</div>
              <div class="tl-clip c3">03</div>
              <div class="tl-playhead" style="background:{accent};"></div>
            </div>
            <div class="tl-wave">
              <span></span><span></span><span></span><span></span><span></span>
              <span></span><span></span><span></span><span></span><span></span>
            </div>
          </div>
        </div>"""

    return f"""
    <div class="cta-layout">
      <div class="cta-bubble anim-el" style="border-color:{accent};">
        <span class="bubble-dot" style="background:{accent};"></span>
        <span>{_esc(cta_keyword)}</span>
      </div>
      <h1 class="mockup-title anim-el">{keyword}</h1>
      <p class="scene-sub anim-el">{sub}</p>
      <div class="tactile-row anim-el">
        <div class="tactile-btn follow-btn" style="background:{accent2}; color:#0A0A0E;">FOLLOW</div>
        <div class="tactile-btn comment-btn" style="background:{accent}; color:#FFFFFF;">
          <small>COMMENT</small>
          <strong>{_esc(cta_keyword)}</strong>
        </div>
      </div>
      <div class="cta-cursor anim-el">{CURSOR_SVG}</div>
    </div>"""


def build_hyperframes_html(
    *,
    beats: List[Dict[str, Any]],
    captions: List[Dict[str, Any]],
    total_duration: float,
    template_style: str = "explainer_orange",
    brand: str = "AI REEL STUDIO",
    cta_keyword: str = "AI",
    show_captions: bool = True,
    transparent_bg: bool = False,
    width: int = 1080,
    height: int = 1920,
    gsap_src: str = "gsap.min.js",
) -> str:
    """Return a deterministic HyperFrames/GSAP HTML composition with top 1-5 progress pills and 6 UI mockup layouts."""
    t = TEMPLATES.get(template_style, TEMPLATES["explainer_orange"])
    total_duration = max(float(total_duration), 3.0)
    num_beats = max(len(beats), 1)
    step_count = min(5, max(3, num_beats))

    step_pills_html = "".join(
        f'<div id="step-pill-{s}" class="step-pill">{s + 1}</div>'
        for s in range(step_count)
    )

    scenes_html: List[str] = []
    beats_meta: List[Dict[str, Any]] = []
    for idx, beat in enumerate(beats):
        start = float(beat.get("start", idx * (total_duration / num_beats)))
        end = float(beat.get("end", (idx + 1) * (total_duration / num_beats)))
        dur = max(end - start, 0.5)
        stype = choose_scene_type(beat, idx, num_beats)
        is_light = (idx % 2 == 1) and not transparent_bg and template_style in ("explainer_orange", "kinetic_yellow_black")
        bg = "transparent" if transparent_bg else (t["alt_bg"] if is_light else t["dark_bg"])
        fg = "#FFFFFF" if transparent_bg else (t["alt_fg"] if is_light else t["dark_fg"])
        body_html = _render_scene_body(stype, beat, idx, t, cta_keyword)

        scenes_html.append(
            f"""
            <section id="scene-{idx}" class="scene clip {'is-light' if is_light else 'is-dark'}"
              data-start="{start:.3f}" data-duration="{dur:.3f}" data-track-index="1"
              style="background:{bg}; color:{fg};">
              <div class="spotlight"></div>
              <div class="scene-inner">
                {body_html}
              </div>
            </section>
            """
        )
        beats_meta.append(
            {
                "id": f"scene-{idx}",
                "start": round(start, 3),
                "end": round(end, 3),
                "type": stype,
                "isLight": is_light,
                "stepIdx": min(step_count - 1, int((idx / num_beats) * step_count)),
            }
        )

    captions_html = ""
    caps_meta: List[Dict[str, Any]] = []
    if show_captions and captions:
        items = []
        for cidx, cap in enumerate(captions):
            c_text = str(cap.get("text", "")).strip()
            if not c_text:
                continue
            c_start = float(cap.get("start", 0.0))
            c_end = float(cap.get("end", c_start + 1.0))
            c_dur = max(c_end - c_start, 0.2)
            mid = (c_start + c_end) / 2.0
            is_light_cap = False
            for bm in beats_meta:
                if bm["start"] <= mid <= bm["end"]:
                    is_light_cap = bm["isLight"]
                    break
            color_cls = "cap-light-bg" if is_light_cap else "cap-dark-bg"
            items.append(
                f'<div id="cap-{cidx}" class="caption-pill clip {color_cls}" data-start="{c_start:.3f}" data-duration="{c_dur:.3f}" data-track-index="2">'
                f'{_render_caption_html(c_text, t["accent"])}</div>'
            )
            caps_meta.append({"id": f"cap-{cidx}", "start": round(c_start, 3), "end": round(c_end, 3)})
        captions_html = '<div class="captions-layer" data-track-kind="captions">' + "".join(items) + "</div>"

    body_bg = "transparent" if transparent_bg else t["dark_bg"]
    return f"""<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={width}, height={height}, initial-scale=1.0" />
<title>{_esc(brand)} — {_esc(t['name'])}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: {body_bg};
    font-family: "Noto Sans Bengali", "Lohit Bengali", "Hind Siliguri", "Inter", system-ui, sans-serif;
  }}
  #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; background: {body_bg}; }}

  .top-stepper {{
    position: absolute; top: 88px; left: 0; right: 0; z-index: 20;
    display: flex; align-items: center; justify-content: center; gap: 28px;
  }}
  .top-stepper::before {{
    content: ""; position: absolute; left: 260px; right: 260px; top: 50%;
    height: 4px; background: rgba(128,128,128,0.32); transform: translateY(-50%); z-index: -1;
  }}
  .step-pill {{
    width: 62px; height: 62px; border-radius: 50%;
    background: rgba(110,110,118,0.42); color: rgba(255,255,255,0.8);
    display: flex; align-items: center; justify-content: center;
    font-size: 28px; font-weight: 800;
    border: 3px solid rgba(255,255,255,0.18);
  }}
  .step-pill.active {{
    background: {t['accent']}; color: #FFFFFF; border-color: #FFFFFF;
    box-shadow: 0 0 28px {t['accent']}88;
  }}
  .step-pill.done {{
    background: {t['accent']}; color: #FFFFFF; border-color: {t['accent']};
  }}

  .scene {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    display: flex; align-items: center; justify-content: center;
    z-index: 1; opacity: 0; pointer-events: none;
  }}
  .spotlight {{
    position: absolute; inset: 0; pointer-events: none; z-index: 1;
    background: radial-gradient(circle at 50% 34%, {t['accent']}22 0%, transparent 58%);
  }}
  .scene-inner {{
    position: relative; z-index: 3; width: 88%; height: 70%;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    margin-top: 40px;
  }}

  .step-label {{ font-size: 32px; font-weight: 900; letter-spacing: 0.10em; text-transform: uppercase; margin-bottom: 18px; }}
  .mockup-title {{ font-size: 68px; font-weight: 900; text-align: center; line-height: 1.22; margin-bottom: 48px; max-width: 96%; }}
  .scene-sub {{ font-size: 36px; font-weight: 600; text-align: center; line-height: 1.45; opacity: 0.88; max-width: 88%; margin-top: 34px; }}
  .hook-layout, .mockup-layout, .cta-layout {{
    width: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center;
  }}

  .hook-pill {{ padding: 12px 30px; border-radius: 999px; font-size: 28px; font-weight: 900; letter-spacing: 0.08em; margin-bottom: 26px; }}
  .hook-title {{ font-size: 86px; font-weight: 900; text-align: center; line-height: 1.15; margin-bottom: 52px; }}
  .hook-stage {{ position: relative; display: flex; align-items: center; justify-content: center; gap: 36px; }}
  .phone-card {{
    width: 340px; height: 520px; border-radius: 48px; background: #16161C;
    border: 6px solid #2D2D36; box-shadow: 0 32px 80px rgba(0,0,0,0.5);
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 32px;
    position: relative;
  }}
  .phone-notch {{ position: absolute; top: 18px; width: 110px; height: 22px; border-radius: 999px; background: #060608; }}
  .app-tile {{ width: 168px; height: 168px; border-radius: 42px; display: flex; align-items: center; justify-content: center; color: #fff; box-shadow: 0 20px 50px rgba(0,0,0,0.4); }}
  .app-tile svg {{ width: 88px; height: 88px; }}
  .phone-mini-bars {{ display: flex; gap: 12px; }}
  .phone-mini-bars span {{ width: 42px; height: 10px; border-radius: 999px; background: rgba(255,255,255,0.25); }}
  .side-tile {{
    width: 190px; height: 190px; border-radius: 44px; display: flex; align-items: center; justify-content: center;
    box-shadow: 0 24px 60px rgba(0,0,0,0.38); transform: rotate(8deg);
  }}
  .big-q {{ font-size: 120px; font-weight: 900; color: #FFFFFF; }}

  .phone-settings {{
    position: relative; width: 780px; background: #16161D; border: 4px solid rgba(255,255,255,0.14);
    border-radius: 44px; padding: 54px 48px; box-shadow: 0 32px 90px rgba(0,0,0,0.42);
    display: flex; flex-direction: column; gap: 28px; color: #FFFFFF;
  }}
  .settings-hdr {{ font-size: 38px; font-weight: 800; opacity: 0.9; }}
  .settings-row {{
    background: #23232E; border-radius: 26px; padding: 30px 32px;
    display: flex; align-items: center; justify-content: space-between; gap: 24px;
  }}
  .settings-meta {{ display: flex; flex-direction: column; gap: 8px; text-align: left; }}
  .settings-meta strong {{ font-size: 34px; font-weight: 800; }}
  .settings-meta span {{ font-size: 24px; opacity: 0.72; }}
  .toggle-track {{
    width: 124px; height: 68px; border-radius: 999px; background: #363644;
    border: 3px solid; padding: 6px; display: flex; align-items: center; flex-shrink: 0;
  }}
  .toggle-knob {{ width: 50px; height: 50px; border-radius: 50%; }}
  .settings-ghost {{ height: 22px; border-radius: 999px; background: rgba(255,255,255,0.08); width: 92%; }}
  .settings-ghost.short {{ width: 62%; }}
  .cursor-wrap {{ position: absolute; right: 72px; top: 185px; width: 78px; height: 78px; }}
  .cursor-svg {{ width: 78px; height: 78px; filter: drop-shadow(0 8px 16px rgba(0,0,0,0.45)); }}

  .chk-panel {{
    width: 820px; background: #14141B; border: 3px solid rgba(255,255,255,0.14);
    border-radius: 40px; padding: 48px 44px; color: #FFFFFF;
    box-shadow: 0 32px 90px rgba(0,0,0,0.45);
    display: flex; flex-direction: column; gap: 26px;
  }}
  .chk-top {{ display: flex; align-items: center; gap: 16px; font-size: 28px; font-weight: 700; opacity: 0.85; margin-bottom: 6px; }}
  .chk-dot {{ width: 18px; height: 18px; border-radius: 50%; }}
  .chk-row {{
    background: #22222D; border-radius: 24px; padding: 28px 30px;
    display: flex; align-items: center; gap: 24px;
  }}
  .chk-box {{
    width: 48px; height: 48px; border-radius: 14px; border: 3px solid;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0; overflow: hidden;
  }}
  .chk-mark {{
    width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;
    color: #fff; font-size: 30px; font-weight: 900; transform: scale(0);
  }}
  .chk-text {{ font-size: 34px; font-weight: 700; line-height: 1.3; }}

  .stack-wrap {{ position: relative; width: 760px; height: 640px; margin-top: 20px; }}
  .stack-back-2 {{ position: absolute; inset: 0; border-radius: 44px; background: rgba(120,120,130,0.22); transform: rotate(-6deg) translate(-24px, 16px); }}
  .stack-back-1 {{ position: absolute; inset: 0; border-radius: 44px; background: rgba(120,120,130,0.34); transform: rotate(4deg) translate(20px, 10px); }}
  .stack-front {{
    position: absolute; inset: 0; border-radius: 44px; background: #15151C; color: #FFFFFF;
    border: 3px solid rgba(255,255,255,0.16); padding: 56px 50px;
    box-shadow: 0 36px 90px rgba(0,0,0,0.5);
    display: flex; flex-direction: column; align-items: flex-start; justify-content: space-between;
  }}
  .stack-icon {{ width: 108px; height: 108px; border-radius: 30px; display: flex; align-items: center; justify-content: center; color: #fff; }}
  .stack-icon svg {{ width: 56px; height: 56px; }}
  .stack-title {{ font-size: 58px; font-weight: 900; line-height: 1.18; }}
  .stack-sub {{ font-size: 34px; opacity: 0.85; line-height: 1.4; }}
  .spark-line {{ width: 100%; height: 90px; }}
  .spark-line svg {{ width: 100%; height: 100%; }}
  .stack-num {{
    position: absolute; right: 42px; bottom: 42px; width: 78px; height: 78px;
    border-radius: 50%; display: flex; align-items: center; justify-content: center;
    font-size: 38px; font-weight: 900; color: #FFFFFF;
  }}

  .timeline-card {{
    width: 820px; background: #15151C; border: 3px solid rgba(255,255,255,0.15);
    border-radius: 44px; padding: 44px; color: #FFFFFF;
    box-shadow: 0 32px 90px rgba(0,0,0,0.45);
    display: flex; flex-direction: column; gap: 34px;
  }}
  .tl-preview {{
    height: 360px; border-radius: 28px; background: #0B0B10; position: relative;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 20px;
    padding: 28px; text-align: center;
  }}
  .tl-badge {{ position: absolute; top: 20px; left: 20px; padding: 8px 18px; border-radius: 12px; font-size: 22px; font-weight: 900; color: #fff; }}
  .tl-icon svg {{ width: 84px; height: 84px; opacity: 0.9; }}
  .tl-sub {{ font-size: 32px; font-weight: 700; opacity: 0.9; }}
  .tl-track {{ position: relative; height: 112px; display: flex; gap: 10px; align-items: stretch; }}
  .tl-clip {{
    flex: 1; border-radius: 18px; display: flex; align-items: center; justify-content: center;
    font-size: 34px; font-weight: 900;
  }}
  .tl-clip.c1 {{ background: #2D3B55; }}
  .tl-clip.c2 {{ background: #5A4BFF; }}
  .tl-clip.c3 {{ background: #1E8A74; }}
  .tl-playhead {{ position: absolute; top: -12px; bottom: -12px; left: 8%; width: 8px; border-radius: 999px; }}
  .tl-wave {{ display: flex; align-items: center; justify-content: center; gap: 14px; height: 42px; }}
  .tl-wave span {{ width: 14px; height: 26px; border-radius: 999px; background: {t['accent']}; opacity: 0.85; }}

  .cta-bubble {{
    display: inline-flex; align-items: center; gap: 16px; border: 4px solid;
    border-radius: 999px; padding: 14px 38px; font-size: 36px; font-weight: 900;
    margin-bottom: 34px; background: rgba(255,90,31,0.12);
  }}
  .bubble-dot {{ width: 18px; height: 18px; border-radius: 50%; }}
  .tactile-row {{ display: flex; gap: 26px; margin-top: 52px; align-items: stretch; }}
  .tactile-btn {{
    border-radius: 30px; padding: 34px 48px; display: flex; flex-direction: column;
    align-items: center; justify-content: center; box-shadow: 0 16px 0 rgba(0,0,0,0.35);
    font-size: 42px; font-weight: 900;
  }}
  .comment-btn small {{ font-size: 24px; letter-spacing: 0.1em; opacity: 0.9; }}
  .comment-btn strong {{ font-size: 52px; }}
  .cta-cursor {{ margin-top: -12px; margin-left: 160px; }}

  .captions-layer {{
    position: absolute; left: 60px; right: 60px; bottom: 138px; z-index: 25;
    display: flex; justify-content: center; pointer-events: none;
  }}
  .caption-pill {{
    position: absolute; bottom: 0; opacity: 0;
    font-size: 54px; font-weight: 900; line-height: 1.25; text-align: center;
    padding: 10px 26px; border-radius: 20px; max-width: 960px;
  }}
  .cap-dark-bg {{ color: #FFFFFF; text-shadow: 0 6px 24px rgba(0,0,0,0.75); }}
  .cap-light-bg {{ color: #111114; text-shadow: 0 4px 16px rgba(255,255,255,0.55); }}

  .brand-foot {{
    position: absolute; bottom: 64px; left: 0; right: 0; z-index: 15;
    text-align: center; font-size: 22px; font-weight: 800; letter-spacing: 0.16em;
    opacity: 0.45; color: {t['dark_fg']};
  }}
</style>
</head>
<body>
  <div id="root" data-composition-id="reel-v4" data-width="{width}" data-height="{height}" data-duration="{total_duration:.3f}">
    <div class="top-stepper">{step_pills_html}</div>
    {''.join(scenes_html)}
    {captions_html}
    <div class="brand-foot">{_esc(brand)}</div>
  </div>
  <script src="{_esc(gsap_src)}"></script>
  <script>
    (function () {{
      const total = {total_duration:.3f};
      const beats = {json.dumps(beats_meta)};
      const caps = {json.dumps(caps_meta)};
      const stepCount = {step_count};

      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});

      beats.forEach((b) => {{
        const el = document.getElementById(b.id);
        if (!el) return;
        const dur = Math.max(b.end - b.start, 0.4);
        const kids = el.querySelectorAll(".anim-el");

        tl.set(el, {{ opacity: 1, zIndex: 4 }}, b.start);
        tl.fromTo(
          kids,
          {{ y: 48, opacity: 0, scale: 0.92 }},
          {{ y: 0, opacity: 1, scale: 1, duration: Math.min(0.42, dur * 0.30), stagger: 0.06, ease: "back.out(1.25)" }},
          b.start
        );

        for (let s = 0; s < stepCount; s++) {{
          const pill = document.getElementById("step-pill-" + s);
          if (!pill) continue;
          if (s < b.stepIdx) {{
            tl.set(pill, {{ className: "step-pill done", innerText: "✓" }}, b.start);
          }} else if (s === b.stepIdx) {{
            tl.set(pill, {{ className: "step-pill active", innerText: String(s + 1) }}, b.start);
            tl.fromTo(pill, {{ scale: 0.85 }}, {{ scale: 1.12, duration: 0.28, ease: "back.out(1.7)" }}, b.start);
          }} else {{
            tl.set(pill, {{ className: "step-pill", innerText: String(s + 1), scale: 1 }}, b.start);
          }}
        }}

        if (b.type === "toggle") {{
          const knob = el.querySelector(".toggle-knob");
          const cur = el.querySelector(".cursor-wrap");
          if (cur) tl.fromTo(cur, {{ x: 60, y: 60 }}, {{ x: 0, y: 0, duration: 0.45, ease: "power2.out" }}, b.start + 0.35);
          if (knob) tl.to(knob, {{ x: 56, duration: 0.26, ease: "back.out(1.6)" }}, b.start + Math.min(0.95, dur * 0.35));
        }} else if (b.type === "checklist") {{
          const marks = el.querySelectorAll(".chk-mark");
          marks.forEach((m, mi) => {{
            tl.to(m, {{ scale: 1, duration: 0.24, ease: "back.out(2)" }}, b.start + 0.45 + mi * Math.min(0.65, dur * 0.22));
          }});
        }} else if (b.type === "timeline") {{
          const head = el.querySelector(".tl-playhead");
          if (head) tl.fromTo(head, {{ left: "6%" }}, {{ left: "92%", duration: dur * 0.85, ease: "none" }}, b.start + 0.2);
          const waveBars = el.querySelectorAll(".tl-wave span");
          waveBars.forEach((wb, wi) => {{
            tl.fromTo(wb, {{ scaleY: 0.35 }}, {{ scaleY: 1.5, duration: 0.28, yoyo: true, repeat: Math.max(0, Math.floor(dur / 0.3)), ease: "sine.inOut" }}, b.start + wi * 0.04);
          }});
        }} else if (b.type === "cta") {{
          const cBtn = el.querySelector(".comment-btn");
          const cCur = el.querySelector(".cta-cursor");
          if (cCur) tl.fromTo(cCur, {{ y: 50, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: "power2.out" }}, b.start + 0.35);
          if (cBtn) tl.to(cBtn, {{ scale: 0.94, duration: 0.14, yoyo: true, repeat: 1 }}, b.start + 0.8);
        }}

        tl.to(el, {{ opacity: 0, duration: 0.18, ease: "power1.in" }}, Math.max(b.start, b.end - 0.18));
        tl.set(el, {{ zIndex: 1 }}, b.end);
      }});

      caps.forEach((c) => {{
        const el = document.getElementById(c.id);
        if (!el) return;
        tl.set(el, {{ opacity: 1 }}, c.start);
        tl.fromTo(el, {{ y: 16, scale: 0.93 }}, {{ y: 0, scale: 1, duration: 0.12, ease: "power2.out" }}, c.start);
        tl.set(el, {{ opacity: 0 }}, c.end);
      }});

      window.__timelines["reel-v4"] = tl;
      window.__seekTo = function (sec) {{
        tl.seek(Math.max(0, Math.min(total, sec)), false);
      }};
      window.__seekTo(0);
    }})();
  </script>
</body>
</html>
"""
