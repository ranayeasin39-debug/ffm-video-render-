import React from "react";
import { AbsoluteFill, Audio, OffthreadVideo, Sequence, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { BarChartVisual, FeatureCardsVisual, HeroTitleVisual, StatCardVisual } from "./components/UiVisuals";
import type { Scene, VideoData } from "./types";
import { getSfxDataUri } from "./utils/soundEffects";

interface VideoCompositionProps {
  data: VideoData;
  bgmMuted?: boolean;
}

const SceneFrame: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const totalFrames = Math.max(1, Math.round(scene.durationInSeconds * fps));
  const accent = scene.accentColor || "#38bdf8";

  const fadeIn = interpolate(frame, [0, 10], [0, 1], { extrapolateRight: "clamp" });
  const fadeOut = interpolate(frame, [Math.max(0, totalFrames - 10), totalFrames], [1, 0], { extrapolateLeft: "clamp" });
  const opacity = Math.min(fadeIn, fadeOut);
  const bgShift = (frame * 0.6) % 60;

  const renderLayout = () => {
    switch (scene.layoutType) {
      case "stat-card":
        return <StatCardVisual scene={scene} />;
      case "bar-chart":
        return <BarChartVisual scene={scene} />;
      case "feature-cards":
        return <FeatureCardsVisual scene={scene} />;
      case "hero-title":
      default:
        return <HeroTitleVisual scene={scene} />;
    }
  };

  return (
    <AbsoluteFill style={{ backgroundColor: scene.bgColor || "#090D16", overflow: "hidden" }}>
      {scene.videoUrl ? (
        <>
          <OffthreadVideo
            src={scene.videoUrl}
            muted
            loop
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
          <AbsoluteFill style={{ backgroundColor: "rgba(9, 13, 22, 0.72)" }} />
        </>
      ) : (
        <AbsoluteFill
          style={{
            background: `radial-gradient(circle at 25% 25%, ${accent}2a 0%, transparent 45%), radial-gradient(circle at 80% 75%, #6366f12a 0%, transparent 50%), ${scene.bgColor || "#090D16"}`,
          }}
        >
          <div
            style={{
              position: "absolute",
              inset: -60,
              backgroundImage:
                "linear-gradient(rgba(148,163,184,0.09) 1px, transparent 1px), linear-gradient(90deg, rgba(148,163,184,0.09) 1px, transparent 1px)",
              backgroundSize: "60px 60px",
              transform: `translate(${bgShift}px, ${bgShift}px)`,
            }}
          />
        </AbsoluteFill>
      )}

      <Audio src={getSfxDataUri(scene.sfxType)} volume={0.25} />
      {scene.audioUrl ? <Audio src={scene.audioUrl} volume={1.0} /> : null}

      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity }}>
        {renderLayout()}
      </AbsoluteFill>

      {/* Bottom progress bar */}
      <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: 6, background: "rgba(255,255,255,0.12)" }}>
        <div style={{ height: "100%", width: `${(frame / totalFrames) * 100}%`, background: accent }} />
      </div>
    </AbsoluteFill>
  );
};

export const VideoComposition: React.FC<VideoCompositionProps> = ({ data, bgmMuted = false }) => {
  const { fps } = useVideoConfig();
  let startFrame = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#060911" }}>
      {data.bgmUrl && !bgmMuted ? <Audio src={data.bgmUrl} volume={0.12} loop /> : null}

      {data.scenes.map((scene) => {
        const durationInFrames = Math.max(30, Math.round(scene.durationInSeconds * fps));
        const from = startFrame;
        startFrame += durationInFrames;
        return (
          <Sequence key={scene.id} from={from} durationInFrames={durationInFrames}>
            <SceneFrame scene={scene} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
