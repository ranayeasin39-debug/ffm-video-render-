import type { SfxType } from "../types";

const SAMPLE_RATE = 22050;

function encodeWavBase64(samples: Float32Array, sampleRate = SAMPLE_RATE): string {
  const numSamples = samples.length;
  const buffer = new ArrayBuffer(44 + numSamples * 2);
  const view = new DataView(buffer);

  const writeStr = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + numSamples * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // Audio format = PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // Byte rate
  view.setUint16(32, 2, true); // Block align
  view.setUint16(34, 16, true); // Bits per sample
  writeStr(36, "data");
  view.setUint32(40, numSamples * 2, true);

  let offset = 44;
  for (let i = 0; i < numSamples; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }

  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }

  if (typeof btoa === "function") {
    return `data:audio/wav;base64,${btoa(binary)}`;
  }
  return `data:audio/wav;base64,${Buffer.from(buffer).toString("base64")}`;
}

const sfxCache = new Map<string, string>();

export function getSfxDataUri(type: SfxType): string {
  const cached = sfxCache.get(type);
  if (cached) return cached;

  let samples: Float32Array;

  if (type === "whoosh") {
    const len = Math.floor(SAMPLE_RATE * 0.34);
    samples = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const t = i / SAMPLE_RATE;
      const env = Math.sin(Math.PI * (t / 0.34));
      const pseudoNoise = Math.sin(i * 12.9898) * 43758.5453;
      const n = (pseudoNoise - Math.floor(pseudoNoise)) * 2 - 1;
      const sweep = Math.sin(2 * Math.PI * (140 + 420 * (t / 0.34)) * t);
      samples[i] = (n * 0.35 + sweep * 0.25) * env * 0.45;
    }
  } else if (type === "pop") {
    const len = Math.floor(SAMPLE_RATE * 0.14);
    samples = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const t = i / SAMPLE_RATE;
      const freq = 640 - 380 * (t / 0.14);
      const env = Math.exp(-t * 28);
      samples[i] = Math.sin(2 * Math.PI * freq * t) * env * 0.65;
    }
  } else {
    // chime
    const len = Math.floor(SAMPLE_RATE * 0.48);
    samples = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const t = i / SAMPLE_RATE;
      const env = Math.exp(-t * 7.5);
      samples[i] =
        (Math.sin(2 * Math.PI * 523.25 * t) * 0.45 +
          Math.sin(2 * Math.PI * 659.25 * t) * 0.35 +
          Math.sin(2 * Math.PI * 1046.5 * t) * 0.2) *
        env *
        0.55;
    }
  }

  const uri = encodeWavBase64(samples);
  sfxCache.set(type, uri);
  return uri;
}

export function getAmbientBgmDataUri(): string {
  const cached = sfxCache.get("bgm");
  if (cached) return cached;

  const durationSec = 8;
  const len = Math.floor(SAMPLE_RATE * durationSec);
  const samples = new Float32Array(len);
  const chords = [
    [130.81, 196.0, 246.94], // Cmaj7
    [110.0, 164.81, 220.0], // Am
    [146.83, 220.0, 261.63], // Dm7
    [98.0, 146.83, 196.0], // G
  ];

  for (let i = 0; i < len; i++) {
    const t = i / SAMPLE_RATE;
    const chordIdx = Math.floor(t / 2) % chords.length;
    const localT = t % 2;
    const env = Math.sin(Math.PI * (localT / 2)) * 0.7 + 0.3;
    const chord = chords[chordIdx];
    const pad =
      (Math.sin(2 * Math.PI * chord[0] * t) +
        Math.sin(2 * Math.PI * chord[1] * t) * 0.65 +
        Math.sin(2 * Math.PI * chord[2] * t) * 0.4) /
      2.05;
    const pulse = Math.sin(2 * Math.PI * 2 * t) * 0.12 + 0.88;
    samples[i] = pad * env * pulse * 0.24;
  }

  const uri = encodeWavBase64(samples);
  sfxCache.set("bgm", uri);
  return uri;
}
