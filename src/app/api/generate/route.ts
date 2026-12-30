import { NextRequest, NextResponse } from "next/server";
import { GoogleGenAI, Type } from "@google/genai";
import type { Scene, VideoData } from "@/remotion/types";
import { getAmbientBgmDataUri } from "@/remotion/utils/soundEffects";

export const runtime = "nodejs";

function estimateDurationFromText(text: string): number {
  const words = text.trim().split(/\s+/).filter(Boolean).length;
  return Math.max(4, Math.min(12, Math.ceil(words / 2.2) + 1.5));
}

async function synthesizeFreeTtsDataUri(text: string, lang = "en"): Promise<{ audioUrl?: string; durationInSeconds: number }> {
  const estDuration = estimateDurationFromText(text);
  const trimmed = text.trim().slice(0, 200);
  if (!trimmed) return { durationInSeconds: estDuration };

  try {
    const tl = /[\u0980-\u09FF]/.test(trimmed) ? "bn" : lang;
    const url = `https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=${encodeURIComponent(tl)}&q=${encodeURIComponent(trimmed)}`;
    const res = await fetch(url, {
      headers: { "User-Agent": "Mozilla/5.0" },
      signal: AbortSignal.timeout(8000),
    });
    if (!res.ok) return { durationInSeconds: estDuration };
    const arrayBuf = await res.arrayBuffer();
    if (arrayBuf.byteLength < 500) return { durationInSeconds: estDuration };
    const base64 = Buffer.from(arrayBuf).toString("base64");
    return {
      audioUrl: `data:audio/mpeg;base64,${base64}`,
      durationInSeconds: estDuration,
    };
  } catch {
    return { durationInSeconds: estDuration };
  }
}

async function fetchStockVideoUrl(query: string): Promise<string | undefined> {
  const cleanQuery = query.replace(/[^a-zA-Z0-9\s]/g, " ").trim() || "abstract technology";
  const pixabayKey = process.env.PIXABAY_API_KEY?.trim();
  const coverrKey = process.env.COVERR_API_KEY?.trim();

  if (pixabayKey) {
    try {
      const url = `https://pixabay.com/api/videos/?key=${encodeURIComponent(pixabayKey)}&q=${encodeURIComponent(cleanQuery)}&per_page=5&safesearch=true`;
      const res = await fetch(url, { signal: AbortSignal.timeout(8000) });
      if (res.ok) {
        const json = await res.json();
        const hit = (json.hits || []).find((h: any) => h?.videos?.medium?.url || h?.videos?.large?.url);
        const videoUrl = hit?.videos?.medium?.url || hit?.videos?.large?.url;
        if (videoUrl) return videoUrl;
      }
    } catch {
      // Fallback to Coverr
    }
  }

  if (coverrKey) {
    try {
      const url = `https://api.coverr.co/videos?query=${encodeURIComponent(cleanQuery)}&page_size=5`;
      const res = await fetch(url, {
        headers: { Authorization: `Bearer ${coverrKey}` },
        signal: AbortSignal.timeout(8000),
      });
      if (res.ok) {
        const json = await res.json();
        const hits = json.hits || json.videos || [];
        const found = hits.find((h: any) => h?.urls?.mp4 || h?.url);
        if (found) return found?.urls?.mp4 || found?.url;
      }
    } catch {
      // Fallback to animated tech-grid background
    }
  }

  return undefined;
}

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const prompt = String(body?.prompt || "").trim();
    if (!prompt) {
      return NextResponse.json({ error: "Prompt is required." }, { status: 400 });
    }

    const apiKey = process.env.GEMINI_API_KEY?.trim();
    if (!apiKey) {
      return NextResponse.json({ error: "GEMINI_API_KEY is not configured in environment variables." }, { status: 500 });
    }

    const ai = new GoogleGenAI({ apiKey });
    const response = await ai.models.generateContent({
      model: "gemini-2.5-flash",
      contents: `Create a high-retention 4 to 6 scene motion-graphics video storyboard for the topic: "${prompt}".
Match the language of the prompt for headlines, subtitles, and voiceoverScript (if Bengali, write natural Bengali; if English, write English).
Keep stockQuery strictly in short English words (e.g. "smartphone ai technology", "city timelapse night").
Vary layoutType, textStyle, and sfxType across scenes.`,
      config: {
        responseMimeType: "application/json",
        responseSchema: {
          type: Type.OBJECT,
          properties: {
            title: { type: Type.STRING },
            scenes: {
              type: Type.ARRAY,
              items: {
                type: Type.OBJECT,
                properties: {
                  id: { type: Type.STRING },
                  badge: { type: Type.STRING },
                  headline: { type: Type.STRING },
                  subtitle: { type: Type.STRING },
                  voiceoverScript: { type: Type.STRING },
                  layoutType: { type: Type.STRING, enum: ["hero-title", "stat-card", "bar-chart", "feature-cards"] },
                  textStyle: { type: Type.STRING, enum: ["gradient-glow", "word-pop", "typewriter", "slide-reveal"] },
                  sfxType: { type: Type.STRING, enum: ["whoosh", "pop", "chime"] },
                  useStockVideo: { type: Type.BOOLEAN },
                  stockQuery: { type: Type.STRING },
                  bgColor: { type: Type.STRING },
                  accentColor: { type: Type.STRING },
                  statValue: { type: Type.STRING },
                  statLabel: { type: Type.STRING },
                  statProgress: { type: Type.NUMBER },
                  chartItems: {
                    type: Type.ARRAY,
                    items: {
                      type: Type.OBJECT,
                      properties: {
                        label: { type: Type.STRING },
                        value: { type: Type.NUMBER },
                        color: { type: Type.STRING },
                      },
                      required: ["label", "value"],
                    },
                  },
                  featureCards: {
                    type: Type.ARRAY,
                    items: {
                      type: Type.OBJECT,
                      properties: {
                        title: { type: Type.STRING },
                        description: { type: Type.STRING },
                        icon: { type: Type.STRING, enum: ["spark", "bolt", "shield", "layers", "chart", "cpu"] },
                      },
                      required: ["title", "description"],
                    },
                  },
                },
                required: ["id", "headline", "voiceoverScript", "layoutType", "textStyle", "sfxType", "useStockVideo"],
              },
            },
          },
          required: ["title", "scenes"],
        },
      },
    });

    const parsed = JSON.parse(response.text || "{}");
    const rawScenes: any[] = Array.isArray(parsed?.scenes) ? parsed.scenes.slice(0, 6) : [];
    const scenes: Scene[] = await Promise.all(
      rawScenes.map(async (s, idx) => {
        const voiceoverScript = String(s.voiceoverScript || s.headline || "");
        const [tts, videoUrl] = await Promise.all([
          synthesizeFreeTtsDataUri(voiceoverScript),
          s.useStockVideo ? fetchStockVideoUrl(String(s.stockQuery || s.headline || "technology")) : Promise.resolve(undefined),
        ]);
        return {
          id: String(s.id || `scene-${idx + 1}`),
          badge: s.badge ? String(s.badge) : undefined,
          headline: String(s.headline || `Scene ${idx + 1}`),
          subtitle: s.subtitle ? String(s.subtitle) : undefined,
          voiceoverScript,
          layoutType: s.layoutType || "hero-title",
          textStyle: s.textStyle || "gradient-glow",
          sfxType: s.sfxType || "whoosh",
          useStockVideo: Boolean(s.useStockVideo),
          stockQuery: s.stockQuery ? String(s.stockQuery) : undefined,
          videoUrl,
          audioUrl: tts.audioUrl,
          bgColor: s.bgColor || "#090D16",
          accentColor: s.accentColor || "#38bdf8",
          durationInSeconds: tts.durationInSeconds,
          statValue: s.statValue,
          statLabel: s.statLabel,
          statProgress: typeof s.statProgress === "number" ? s.statProgress : undefined,
          chartItems: Array.isArray(s.chartItems) ? s.chartItems : undefined,
          featureCards: Array.isArray(s.featureCards) ? s.featureCards : undefined,
        };
      })
    );

    const videoData: VideoData = {
      title: String(parsed?.title || prompt),
      bgmUrl: getAmbientBgmDataUri(),
      scenes,
    };

    return NextResponse.json(videoData);
  } catch (err: any) {
    return NextResponse.json({ error: err?.message || "Generation failed." }, { status: 500 });
  }
}
