import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { FeatureCardItem, Scene } from "../types";
import { AnimatedText } from "./AnimatedText";

const glassStyle = (accent: string): React.CSSProperties => ({
  background: "rgba(13, 19, 33, 0.76)",
  border: `1.5px solid ${accent}44`,
  borderRadius: 28,
  boxShadow: "0 28px 80px rgba(0, 0, 0, 0.45)",
  backdropFilter: "blur(18px)",
});

const InlineIcon: React.FC<{ name?: FeatureCardItem["icon"]; color: string }> = ({ name, color }) => {
  const stroke = { stroke: color, strokeWidth: 2, fill: "none", strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  switch (name) {
    case "bolt":
      return <svg width="26" height="26" viewBox="0 0 24 24"><polygon {...stroke} points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" /></svg>;
    case "shield":
      return <svg width="26" height="26" viewBox="0 0 24 24"><path {...stroke} d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /></svg>;
    case "layers":
      return <svg width="26" height="26" viewBox="0 0 24 24"><polygon {...stroke} points="12 2 2 7 12 12 22 7 12 2" /><polyline {...stroke} points="2 17 12 22 22 17" /><polyline {...stroke} points="2 12 12 17 22 12" /></svg>;
    case "chart":
      return <svg width="26" height="26" viewBox="0 0 24 24"><line {...stroke} x1="18" y1="20" x2="18" y2="10" /><line {...stroke} x1="12" y1="20" x2="12" y2="4" /><line {...stroke} x1="6" y1="20" x2="6" y2="14" /></svg>;
    case "cpu":
      return <svg width="26" height="26" viewBox="0 0 24 24"><rect {...stroke} x="4" y="4" width="16" height="16" rx="2" /><rect {...stroke} x="9" y="9" width="6" height="6" /></svg>;
    default:
      return <svg width="26" height="26" viewBox="0 0 24 24"><path {...stroke} d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4L12 2z" /></svg>;
  }
};

export const HeroTitleVisual: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = scene.accentColor || "#38bdf8";
  const badgePop = spring({ frame, fps, config: { damping: 14, stiffness: 150 } });

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 26, maxWidth: 960, padding: "0 40px" }}>
      {scene.badge ? (
        <div
          style={{
            padding: "10px 26px",
            borderRadius: 999,
            border: `1.5px solid ${accent}88`,
            background: `${accent}1f`,
            color: accent,
            fontSize: 20,
            fontWeight: 700,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            transform: `scale(${badgePop})`,
            opacity: badgePop,
          }}
        >
          {scene.badge}
        </div>
      ) : null}

      <AnimatedText text={scene.headline} styleType={scene.textStyle} accentColor={accent} fontSize={74} fontWeight={900} />

      {scene.subtitle ? (
        <p
          style={{
            color: "rgba(226, 232, 240, 0.88)",
            fontSize: 28,
            textAlign: "center",
            lineHeight: 1.45,
            maxWidth: 780,
            margin: 0,
            opacity: interpolate(frame, [10, 28], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
          }}
        >
          {scene.subtitle}
        </p>
      ) : null}
    </div>
  );
};

export const StatCardVisual: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = scene.accentColor || "#34d399";
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 130 } });
  const pct = Math.max(0, Math.min(100, scene.statProgress ?? 82));
  const barWidth = interpolate(enter, [0, 1], [0, pct]);

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 28, width: 920 }}>
      <AnimatedText text={scene.headline} styleType={scene.textStyle} accentColor={accent} fontSize={50} fontWeight={800} />
      <div
        style={{
          ...glassStyle(accent),
          width: "100%",
          padding: "46px 52px",
          display: "flex",
          flexDirection: "column",
          gap: 24,
          transform: `translateY(${interpolate(enter, [0, 1], [32, 0])}px) scale(${interpolate(enter, [0, 1], [0.95, 1])})`,
          opacity: enter,
        }}
      >
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
          <span style={{ fontSize: 96, fontWeight: 900, color: accent, letterSpacing: "-0.04em" }}>
            {scene.statValue || "85%"}
          </span>
          <span style={{ fontSize: 28, color: "#CBD5E1", fontWeight: 600 }}>
            {scene.statLabel || scene.subtitle || "Efficiency Gain"}
          </span>
        </div>
        <div style={{ height: 18, borderRadius: 999, background: "rgba(255,255,255,0.1)", overflow: "hidden" }}>
          <div
            style={{
              height: "100%",
              width: `${barWidth}%`,
              borderRadius: 999,
              background: `linear-gradient(90deg, ${accent}, #38bdf8)`,
              boxShadow: `0 0 22px ${accent}88`,
            }}
          />
        </div>
      </div>
    </div>
  );
};

export const BarChartVisual: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = scene.accentColor || "#a78bfa";
  const items =
    scene.chartItems && scene.chartItems.length > 0
      ? scene.chartItems
      : [
          { label: "Speed", value: 92, color: "#38bdf8" },
          { label: "Quality", value: 84, color: "#a78bfa" },
          { label: "Reach", value: 78, color: "#34d399" },
          { label: "Cost", value: 65, color: "#fbbf24" },
        ];
  const maxVal = Math.max(...items.map((i) => i.value), 1);

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 28, width: 960 }}>
      <AnimatedText text={scene.headline} styleType={scene.textStyle} accentColor={accent} fontSize={48} fontWeight={800} />
      <div style={{ ...glassStyle(accent), width: "100%", padding: "40px 44px", display: "flex", alignItems: "flex-end", justifyContent: "space-around", height: 340, gap: 24 }}>
        {items.slice(0, 5).map((item, idx) => {
          const pop = spring({ frame: Math.max(0, frame - idx * 5), fps, config: { damping: 14, stiffness: 120 } });
          const heightPx = Math.max(20, (item.value / maxVal) * 200 * pop);
          const barColor = item.color || accent;
          return (
            <div key={`${item.label}-${idx}`} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
              <span style={{ color: "#F8FAFC", fontSize: 22, fontWeight: 700, opacity: pop }}>{item.value}</span>
              <div style={{ width: "100%", maxWidth: 88, height: heightPx, borderRadius: "14px 14px 6px 6px", background: `linear-gradient(180deg, ${barColor}, ${barColor}55)`, boxShadow: `0 0 24px ${barColor}55` }} />
              <span style={{ color: "#CBD5E1", fontSize: 20, fontWeight: 600, textAlign: "center" }}>{item.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const FeatureCardsVisual: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = scene.accentColor || "#fb923c";
  const cards =
    scene.featureCards && scene.featureCards.length > 0
      ? scene.featureCards
      : [
          { title: "Fast Automation", description: "Script to motion in seconds.", icon: "bolt" as const },
          { title: "Dynamic UI", description: "Glassmorphic data cards & charts.", icon: "layers" as const },
          { title: "Synced Audio", description: "Voiceover, SFX, and ambient BGM.", icon: "spark" as const },
        ];

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 30, width: 1060 }}>
      <AnimatedText text={scene.headline} styleType={scene.textStyle} accentColor={accent} fontSize={48} fontWeight={800} />
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.min(3, cards.length)}, 1fr)`, gap: 22, width: "100%" }}>
        {cards.slice(0, 3).map((card, idx) => {
          const pop = spring({ frame: Math.max(0, frame - idx * 6), fps, config: { damping: 14, stiffness: 135 } });
          return (
            <div
              key={`${card.title}-${idx}`}
              style={{
                ...glassStyle(accent),
                padding: "30px 26px",
                display: "flex",
                flexDirection: "column",
                gap: 14,
                transform: `translateY(${interpolate(pop, [0, 1], [34, 0])}px)`,
                opacity: pop,
              }}
            >
              <div style={{ width: 52, height: 52, borderRadius: 16, background: `${accent}22`, border: `1px solid ${accent}55`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                <InlineIcon name={card.icon} color={accent} />
              </div>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#F8FAFC" }}>{card.title}</div>
              <div style={{ fontSize: 18, color: "#CBD5E1", lineHeight: 1.45 }}>{card.description}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
