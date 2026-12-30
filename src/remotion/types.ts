export type TextStyle = "gradient-glow" | "word-pop" | "typewriter" | "slide-reveal";

export type SfxType = "whoosh" | "pop" | "chime";

export type LayoutType = "hero-title" | "stat-card" | "bar-chart" | "feature-cards";

export interface ChartItem {
  label: string;
  value: number;
  color?: string;
}

export interface FeatureCardItem {
  title: string;
  description: string;
  icon?: "spark" | "bolt" | "shield" | "layers" | "chart" | "cpu";
}

export interface Scene {
  id: string;
  badge?: string;
  headline: string;
  subtitle?: string;
  voiceoverScript: string;
  layoutType: LayoutType;
  textStyle: TextStyle;
  sfxType: SfxType;
  useStockVideo: boolean;
  stockQuery?: string;
  videoUrl?: string;
  audioUrl?: string;
  bgColor?: string;
  accentColor?: string;
  durationInSeconds: number;
  // Layout-specific structured data
  statValue?: string;
  statLabel?: string;
  statProgress?: number; // 0..100
  chartItems?: ChartItem[];
  featureCards?: FeatureCardItem[];
}

export interface VideoData {
  title: string;
  bgmUrl: string;
  scenes: Scene[];
}
