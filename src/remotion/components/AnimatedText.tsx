import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { TextStyle } from "../types";

interface AnimatedTextProps {
  text: string;
  styleType: TextStyle;
  accentColor?: string;
  className?: string;
  fontSize?: number;
  fontWeight?: number;
  align?: "left" | "center" | "right";
  delayFrames?: number;
}

export const AnimatedText: React.FC<AnimatedTextProps> = ({
  text,
  styleType,
  accentColor = "#38bdf8",
  fontSize = 64,
  fontWeight = 800,
  align = "center",
  delayFrames = 0,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const localFrame = Math.max(0, frame - delayFrames);

  const baseStyle: React.CSSProperties = {
    fontFamily: '"Inter", "Noto Sans Bengali", "Hind Siliguri", system-ui, sans-serif',
    fontSize,
    fontWeight,
    lineHeight: 1.18,
    textAlign: align,
    letterSpacing: "-0.02em",
    margin: 0,
  };

  if (styleType === "typewriter") {
    const charsToShow = Math.floor(interpolate(localFrame, [0, Math.max(18, text.length * 1.4)], [0, text.length], { extrapolateRight: "clamp" }));
    const cursorOn = Math.floor(frame / 10) % 2 === 0;
    return (
      <h1 style={{ ...baseStyle, color: "#F8FAFC" }}>
        {text.slice(0, charsToShow)}
        <span style={{ color: accentColor, opacity: cursorOn ? 1 : 0 }}>|</span>
      </h1>
    );
  }

  if (styleType === "word-pop") {
    const words = text.split(/\s+/).filter(Boolean);
    return (
      <h1
        style={{
          ...baseStyle,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: align === "center" ? "center" : align === "right" ? "flex-end" : "flex-start",
          gap: "0.26em",
          color: "#F8FAFC",
        }}
      >
        {words.map((word, idx) => {
          const pop = spring({
            frame: Math.max(0, localFrame - idx * 3),
            fps,
            config: { damping: 11, stiffness: 180, mass: 0.7 },
          });
          const isAccent = idx === words.length - 1;
          return (
            <span
              key={`${word}-${idx}`}
              style={{
                display: "inline-block",
                transform: `scale(${interpolate(pop, [0, 1], [0.4, 1])}) translateY(${interpolate(pop, [0, 1], [18, 0])}px)`,
                opacity: interpolate(pop, [0, 0.35, 1], [0, 1, 1]),
                color: isAccent ? accentColor : "#F8FAFC",
              }}
            >
              {word}
            </span>
          );
        })}
      </h1>
    );
  }

  if (styleType === "slide-reveal") {
    const prog = spring({
      frame: localFrame,
      fps,
      config: { damping: 16, stiffness: 130 },
    });
    return (
      <div style={{ overflow: "hidden", width: "100%" }}>
        <h1
          style={{
            ...baseStyle,
            color: "#F8FAFC",
            transform: `translateY(${interpolate(prog, [0, 1], [110, 0])}%)`,
            opacity: interpolate(prog, [0, 0.4, 1], [0, 1, 1]),
          }}
        >
          {text}
        </h1>
      </div>
    );
  }

  // gradient-glow
  const enter = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 110 },
  });
  return (
    <h1
      style={{
        ...baseStyle,
        backgroundImage: `linear-gradient(95deg, #FFFFFF 0%, ${accentColor} 52%, #A78BFA 100%)`,
        WebkitBackgroundClip: "text",
        backgroundClip: "text",
        color: "transparent",
        filter: `drop-shadow(0 0 ${interpolate(enter, [0, 1], [4, 24])}px ${accentColor}66)`,
        transform: `scale(${interpolate(enter, [0, 1], [0.92, 1])})`,
        opacity: enter,
      }}
    >
      {text}
    </h1>
  );
};
