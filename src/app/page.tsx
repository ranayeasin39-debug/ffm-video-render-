"use client";

import React, { useMemo, useState } from "react";
import { Player } from "@remotion/player";
import { Film, Loader2, Sparkles, Volume2, VolumeX, Video } from "lucide-react";
import { VideoComposition } from "@/remotion/VideoComposition";
import type { VideoData } from "@/remotion/types";
import { getAmbientBgmDataUri } from "@/remotion/utils/soundEffects";

const FPS = 30;

const INITIAL_DATA: VideoData = {
  title: "AI Motion-Graphics Studio",
  bgmUrl: "",
  scenes: [
    {
      id: "demo-1",
      badge: "NEXT.JS + REMOTION",
      headline: "Topic to Motion Video",
      subtitle: "Zero static images. Dynamic glassmorphic UI cards, TTS voiceover, SFX, and stock video.",
      voiceoverScript: "Welcome to the AI Motion-Graphics Studio powered by Next.js, Remotion, and Gemini.",
      layoutType: "hero-title",
      textStyle: "gradient-glow",
      sfxType: "whoosh",
      useStockVideo: false,
      accentColor: "#38bdf8",
      bgColor: "#090D16",
      durationInSeconds: 5,
    },
    {
      id: "demo-2",
      badge: "PERFORMANCE",
      headline: "Faster Production Workflow",
      statValue: "10x",
      statLabel: "Faster than manual editing",
      statProgress: 90,
      voiceoverScript: "Automate storyboards, typography, sound effects, and voiceover up to ten times faster.",
      layoutType: "stat-card",
      textStyle: "word-pop",
      sfxType: "pop",
      useStockVideo: false,
      accentColor: "#34d399",
      bgColor: "#090D16",
      durationInSeconds: 5,
    },
  ],
};

export default function StudioPage() {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bgmMuted, setBgmMuted] = useState(false);
  const [videoData, setVideoData] = useState<VideoData>(() => ({
    ...INITIAL_DATA,
    bgmUrl: getAmbientBgmDataUri(),
  }));

  const totalFrames = useMemo(() => {
    const sum = videoData.scenes.reduce((acc, s) => acc + Math.max(1, s.durationInSeconds), 0);
    return Math.max(FPS * 2, Math.round(sum * FPS));
  }, [videoData]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json?.error || "Failed to generate video");
      setVideoData(json);
    } catch (err: any) {
      setError(err?.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="max-w-6xl mx-auto px-6 py-10 space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-6">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-sky-500/20 border border-sky-400/40 flex items-center justify-center">
            <Film className="h-6 w-6 text-sky-400" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">AI Motion-Graphics Studio</h1>
            <p className="text-sm text-slate-400">Next.js • Remotion • Gemini 2.5 Flash • Pixabay / Coverr</p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setBgmMuted((m) => !m)}
          className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-4 py-2.5 text-sm font-medium hover:bg-white/10 transition"
        >
          {bgmMuted ? <VolumeX className="h-4 w-4 text-rose-400" /> : <Volume2 className="h-4 w-4 text-emerald-400" />}
          {bgmMuted ? "BGM Muted" : "BGM Active (12%)"}
        </button>
      </header>

      <form onSubmit={handleGenerate} className="flex flex-col sm:flex-row gap-3">
        <input
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Enter any topic in English or Bengali (e.g., 5 AI tips to save 2 hours daily)..."
          className="flex-1 rounded-xl border border-white/15 bg-[#0d1321] px-4 py-3.5 text-sm outline-none focus:border-sky-400/70"
        />
        <button
          type="submit"
          disabled={loading || !prompt.trim()}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-sky-500 px-6 py-3.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50 transition"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          {loading ? "Generating Scenes..." : "Generate Video"}
        </button>
      </form>

      {error ? (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{error}</div>
      ) : null}

      <section className="rounded-2xl border border-white/10 bg-[#0b101d] overflow-hidden shadow-2xl">
        <Player
          component={VideoComposition}
          inputProps={{ data: videoData, bgmMuted }}
          durationInFrames={totalFrames}
          compositionWidth={1280}
          compositionHeight={720}
          fps={FPS}
          controls
          style={{ width: "100%", aspectRatio: "16 / 9" }}
        />
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold flex items-center gap-2">
          <Video className="h-5 w-5 text-sky-400" />
          Scene Script &amp; Visual Inspector ({videoData.scenes.length} Scenes)
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {videoData.scenes.map((scene, idx) => (
            <div key={scene.id} className="rounded-xl border border-white/10 bg-[#0d1321] p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-sky-400">Scene {idx + 1} • {scene.durationInSeconds}s</span>
                <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold">
                  <span className="rounded-full bg-white/10 px-2.5 py-0.5">{scene.layoutType}</span>
                  <span className="rounded-full bg-indigo-500/20 text-indigo-300 px-2.5 py-0.5">{scene.textStyle}</span>
                  <span className="rounded-full bg-emerald-500/20 text-emerald-300 px-2.5 py-0.5">
                    {scene.videoUrl ? "Stock MP4" : "Animated Canvas"}
                  </span>
                </div>
              </div>
              <div className="font-semibold text-base">{scene.headline}</div>
              <p className="text-sm text-slate-400 leading-relaxed">{scene.voiceoverScript}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
