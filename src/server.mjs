import { spawn } from "node:child_process";
import { createReadStream, createWriteStream, existsSync } from "node:fs";
import { mkdir, readFile, readdir, stat, unlink, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";
import { Readable, Transform } from "node:stream";
import { randomUUID } from "node:crypto";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const publicDir = join(root, "public");
const dataDir = join(root, "data");
const videosDir = join(dataDir, "videos");
const thumbnailsDir = join(dataDir, "thumbnails");
const transcriptsDir = join(dataDir, "transcripts");
const projectsDir = join(dataDir, "projects");
const rendersDir = join(dataDir, "renders");
const voiceoversDir = join(dataDir, "voiceovers");
const maxUploadBytes = 1024 * 1024 * 1024;
const stockResultCache = new Map();
const pythonScriptsDir = join(root, ".venv", process.platform === "win32" ? "Scripts" : "bin");
const localPython = join(pythonScriptsDir, process.platform === "win32" ? "python.exe" : "python");
const localWhisper = join(pythonScriptsDir, process.platform === "win32" ? "whisper.exe" : "whisper");
const allowedExtensions = new Set([".mp4", ".mov", ".mkv", ".webm", ".m4v"]);
const supportedVoices = new Set([
  "Kore",
  "Puck",
  "Charon",
  "Aoede",
  "Fenrir",
  "Leda",
]);
const mimeTypes = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".jpg": "image/jpeg",
  ".json": "application/json; charset=utf-8",
  ".mp4": "video/mp4",
  ".m4v": "video/mp4",
  ".mkv": "video/x-matroska",
  ".mp3": "audio/mpeg",
  ".mov": "video/quicktime",
  ".webm": "video/webm",
};

await Promise.all(
  [
    ...[videosDir, thumbnailsDir, transcriptsDir, projectsDir, rendersDir].map((dir) =>
      mkdir(dir, { recursive: true }),
    ),
    mkdir(voiceoversDir, { recursive: true }),
  ],
);

function sendJson(response, status, body) {
  response.writeHead(status, { "content-type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(body));
}

function run(command, args, options = {}) {
  return new Promise((resolvePromise, reject) => {
    const child = spawn(command, args, { stdio: ["ignore", "pipe", "pipe"], ...options });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.setEncoding("utf8").on("data", (chunk) => {
      stderr += chunk;
    });
    child.once("error", (error) => {
      if (error.code === "ENOENT") {
        reject(Object.assign(new Error(`${command} is not installed or is not on PATH.`), { status: 500 }));
      } else {
        reject(error);
      }
    });
    child.once("close", (code) => {
      if (code === 0) {
        resolvePromise(stdout);
      } else {
        reject(new Error(stderr.trim() || `${command} exited with code ${code}.`));
      }
    });
  });
}

function safeId(value) {
  return typeof value === "string" && /^[0-9a-f-]{36}$/.test(value);
}

function stockError(message, status) {
  return Object.assign(new Error(message), { status });
}

function normalizePixabayVideo(hit) {
  const video = hit.videos?.medium ?? hit.videos?.large ?? hit.videos?.small ?? hit.videos?.tiny;
  if (!video?.url) return null;
  return {
    id: String(hit.id ?? ""),
    provider: "pixabay",
    title: String(hit.tags || "Pixabay video"),
    creator: String(hit.user || "Pixabay"),
    duration: Number(hit.duration) || 0,
    width: Number(video.width) || 0,
    height: Number(video.height) || 0,
    thumbnail: video.thumbnail || hit.videos?.tiny?.thumbnail || "",
    sourceUrl: hit.pageURL || "https://pixabay.com/videos/",
    downloadUrl: video.url,
  };
}

function normalizeCoverrVideo(hit) {
  const urls = hit.urls ?? {};
  const downloadUrl = urls.mp4_download || urls.mp4_1080 || urls.mp4_720 || urls.mp4_preview;
  if (!downloadUrl) return null;
  return {
    id: String(hit.id ?? hit.slug ?? ""),
    provider: "coverr",
    title: String(hit.title || hit.slug || "Coverr video"),
    creator:
      hit.creator && typeof hit.creator === "object"
        ? String(hit.creator.name || "Coverr")
        : String(hit.creator || "Coverr"),
    duration: Number(hit.duration) || 0,
    width: Number(hit.width ?? hit.max_width) || 0,
    height: Number(hit.height ?? hit.max_height) || 0,
    thumbnail: urls.poster || urls.thumbnail || "",
    sourceUrl: hit.url || `https://coverr.co/videos/${encodeURIComponent(hit.slug || "")}`,
    downloadUrl,
  };
}

async function searchStock(provider, query, page) {
  let endpoint;
  let headers = {};
  if (provider === "pixabay") {
    if (!process.env.PIXABAY_API_KEY) {
      throw stockError("Set PIXABAY_API_KEY on the server to search Pixabay.", 503);
    }
    endpoint = new URL("https://pixabay.com/api/videos/");
    endpoint.search = new URLSearchParams({
      key: process.env.PIXABAY_API_KEY,
      q: query,
      page: String(page),
      per_page: "12",
      safesearch: "true",
      order: "popular",
    }).toString();
  } else if (provider === "coverr") {
    endpoint = new URL("https://api.coverr.co/videos");
    endpoint.search = new URLSearchParams({
      query,
      page: String(page),
      page_size: "12",
      urls: "true",
    }).toString();
    if (process.env.COVERR_API_KEY) {
      headers = { authorization: `Bearer ${process.env.COVERR_API_KEY}` };
    }
  } else {
    throw stockError("Choose Pixabay or Coverr as the media source.", 400);
  }

  let response;
  try {
    response = await fetch(endpoint, { headers, signal: AbortSignal.timeout(15000) });
  } catch {
    throw stockError(`${provider} could not be reached. Try again later.`, 502);
  }
  if (!response.ok) {
    throw stockError(`${provider} API returned HTTP ${response.status}. Check the API key and try again.`, 502);
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    throw stockError(`${provider} returned an invalid response.`, 502);
  }
  if (!payload || typeof payload !== "object") {
    throw stockError(`${provider} returned an invalid response.`, 502);
  }
  const hits = provider === "pixabay" ? payload.hits : payload.hits ?? payload.videos ?? [];
  const normalize = provider === "pixabay" ? normalizePixabayVideo : normalizeCoverrVideo;
  const items = (Array.isArray(hits) ? hits : [])
    .map(normalize)
    .filter(
      (item) =>
        item?.id &&
        item.downloadUrl &&
        isTrustedStockUrl(item.downloadUrl, provider) &&
        isTrustedStockUrl(item.thumbnail, provider),
    );

  for (const [key, entry] of stockResultCache) {
    if (entry.expiresAt <= Date.now()) stockResultCache.delete(key);
  }
  for (const item of items) {
    stockResultCache.set(`${provider}:${item.id}`, { item, expiresAt: Date.now() + 10 * 60 * 1000 });
  }
  return {
    items: items.map(({ downloadUrl, ...item }) => item),
    page,
    total: Number(payload.totalHits ?? payload.total ?? items.length) || 0,
  };
}

function isTrustedStockUrl(value, provider) {
  try {
    const url = new URL(value);
    return (
      url.protocol === "https:" &&
      (provider === "pixabay"
        ? url.hostname === "pixabay.com" || url.hostname.endsWith(".pixabay.com")
        : url.hostname === "coverr.co" || url.hostname.endsWith(".coverr.co"))
    );
  } catch {
    return false;
  }
}

async function downloadStockVideo(item, videoPath) {
  if (!isTrustedStockUrl(item.downloadUrl, item.provider)) {
    throw stockError("The stock provider returned an unsupported download URL.", 502);
  }
  let response;
  try {
    response = await fetch(item.downloadUrl, {
      redirect: "error",
      signal: AbortSignal.timeout(120000),
    });
  } catch {
    throw stockError("Could not download the selected stock video.", 502);
  }
  if (!response.ok || !response.body) {
    throw stockError(`Stock video download returned HTTP ${response.status}.`, 502);
  }
  const declaredLength = Number(response.headers.get("content-length"));
  if (Number.isFinite(declaredLength) && declaredLength > maxUploadBytes) {
    throw stockError("The selected video is larger than 1 GB.", 413);
  }
  let receivedBytes = 0;
  const limiter = new Transform({
    transform(chunk, encoding, callback) {
      receivedBytes += chunk.length;
      callback(
        receivedBytes > maxUploadBytes ? stockError("The selected video is larger than 1 GB.", 413) : null,
        chunk,
      );
    },
  });
  await pipeline(Readable.fromWeb(response.body), limiter, createWriteStream(videoPath, { flags: "wx" }));
  if (receivedBytes === 0) throw stockError("The stock provider returned an empty video.", 502);
}

async function getVideo(id) {
  if (!safeId(id)) return null;
  try {
    return JSON.parse(await readFile(join(videosDir, `${id}.json`), "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") return null;
    throw error;
  }
}

async function getVideos() {
  const files = await readdir(videosDir);
  const entries = await Promise.all(
    files.filter((file) => file.endsWith(".json")).map(async (file) => {
      try {
        return JSON.parse(await readFile(join(videosDir, file), "utf8"));
      } catch (error) {
        console.error(`Could not read video record ${file}:`, error);
        return null;
      }
    }),
  );
  return entries.filter(Boolean).sort((a, b) => b.uploadedAt.localeCompare(a.uploadedAt));
}

async function readJson(request, limit = 1024 * 1024) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > limit) throw Object.assign(new Error("Request body is too large."), { status: 413 });
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw Object.assign(new Error("Request body must be valid JSON."), { status: 400 });
  }
}

async function registerVideo(id, name, extension, videoPath, source = {}) {
  const probe = JSON.parse(
    await run("ffprobe", [
      "-v",
      "error",
      "-show_entries",
      "format=duration,size:stream=codec_type,width,height",
      "-of",
      "json",
      videoPath,
    ]),
  );
  const videoStream = probe.streams?.find((stream) => stream.codec_type === "video");
  if (!videoStream) throw stockError("The uploaded file contains no video stream.", 400);

  const metadata = {
    id,
    name: name.replace(/[\\/]/g, "_").slice(0, 200),
    extension,
    size: Number(probe.format?.size) || (await stat(videoPath)).size,
    duration: Number(probe.format?.duration) || 0,
    width: videoStream.width,
    height: videoStream.height,
    uploadedAt: new Date().toISOString(),
    ...source,
  };
  await run("ffmpeg", [
    "-y",
    "-i",
    videoPath,
    "-frames:v",
    "1",
    "-vf",
    "scale=480:-1",
    join(thumbnailsDir, `${id}.jpg`),
  ]);
  await writeFile(join(videosDir, `${id}.json`), JSON.stringify(metadata, null, 2));
  return metadata;
}

async function handleUpload(request, response, url) {
  const name = url.searchParams.get("name") ?? "video.mp4";
  const extension = extname(name).toLowerCase();
  if (!allowedExtensions.has(extension)) {
    return sendJson(response, 400, { error: "Upload an MP4, MOV, MKV, M4V, or WebM video." });
  }
  const declaredLength = Number(request.headers["content-length"]);
  if (Number.isFinite(declaredLength) && declaredLength > maxUploadBytes) {
    return sendJson(response, 413, { error: "Video must be smaller than 1 GB." });
  }

  const id = randomUUID();
  const videoPath = join(videosDir, `${id}${extension}`);
  let receivedBytes = 0;
  const limiter = new Transform({
    transform(chunk, encoding, callback) {
      receivedBytes += chunk.length;
      callback(
        receivedBytes > maxUploadBytes
          ? Object.assign(new Error("Video must be smaller than 1 GB."), { status: 413 })
          : null,
        chunk,
      );
    },
  });

  try {
    await pipeline(request, limiter, createWriteStream(videoPath, { flags: "wx" }));
    if (receivedBytes === 0) throw Object.assign(new Error("The uploaded video is empty."), { status: 400 });
    const metadata = await registerVideo(id, name, extension, videoPath);
    return sendJson(response, 201, metadata);
  } catch (error) {
    await unlink(videoPath).catch(() => {});
    return sendJson(response, error.status ?? 400, { error: error.message });
  }
}

function buildComposition(video, transcript) {
  const duration = Math.max(0.1, video.duration);
  const segments = Array.isArray(transcript?.segments) ? transcript.segments : [];
  const captionRows = segments
    .filter((segment) => typeof segment.text === "string")
    .map((segment, index) => {
      const start = Math.max(0, Number(segment.start) || 0);
      const end = Math.max(start + 0.15, Number(segment.end) || start + 1);
      const escapedText = segment.text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
      return `<div class="caption" id="caption-${index}">${escapedText}</div>`;
    })
    .join("\n");
  const animationSteps = segments
    .filter((segment) => typeof segment.text === "string")
    .map((segment, index) => {
      const start = Math.max(0, Number(segment.start) || 0);
      const end = Math.max(start + 0.15, Number(segment.end) || start + 1);
      return `timeline.set("#caption-${index}", { opacity: 1 }, ${start}); timeline.set("#caption-${index}", { opacity: 0 }, ${Math.min(end, duration)});`;
    })
    .join("\n");
  const captionMarkup = captionRows || `<div class="caption">Transcription not available</div>`;

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>${video.name.replace(/[<>&"]/g, "")} — HyperFrames export</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    html, body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #080b12; font-family: Arial, sans-serif; }
    #composition { position: relative; width: 1920px; height: 1080px; background: #080b12; }
    #source { position: absolute; width: 1920px; height: 1080px; object-fit: contain; }
    #captions { position: absolute; inset: 0; display: grid; place-items: end center; padding: 0 120px 90px; box-sizing: border-box; }
    .caption { opacity: 0; max-width: 1500px; padding: 18px 28px; border-radius: 12px; color: white; background: rgba(0,0,0,.78); font-size: 46px; font-weight: 700; text-align: center; }
  </style>
</head>
<body>
  <div id="composition" data-composition-id="main-video" data-start="0" data-duration="${duration}" data-width="1920" data-height="1080">
    <video id="source" src="../videos/${video.id}${video.extension}" playsinline data-has-audio="true" data-start="0" data-duration="${duration}" data-track-index="1"></video>
    <div id="captions" data-start="0" data-duration="${duration}" data-track-index="2">${captionMarkup}</div>
  </div>
  <script>
    (() => {
      const timeline = gsap.timeline({ paused: true });
      ${animationSteps}
      window.__timelines["main-video"] = timeline;
    })();
  </script>
</body>
</html>`;
}

async function handleApi(request, response, url) {
  if (request.method === "GET" && url.pathname === "/api/videos") {
    return sendJson(response, 200, await getVideos());
  }
  const transcriptMatch = url.pathname.match(/^\/api\/transcripts\/([0-9a-f-]{36})$/);
  if (request.method === "GET" && transcriptMatch) {
    if (!(await getVideo(transcriptMatch[1]))) {
      return sendJson(response, 404, { error: "Video not found." });
    }
    try {
      const transcript = JSON.parse(
        await readFile(join(transcriptsDir, `${transcriptMatch[1]}.json`), "utf8"),
      );
      return sendJson(response, 200, { transcript });
    } catch (error) {
      if (error.code === "ENOENT") return sendJson(response, 200, { transcript: null });
      throw error;
    }
  }
  if (request.method === "GET" && url.pathname === "/api/stock/search") {
    const provider = url.searchParams.get("provider") ?? "";
    const query = (url.searchParams.get("q") ?? "").trim();
    const page = Number(url.searchParams.get("page") ?? "1");
    if (!query || query.length > 100) {
      return sendJson(response, 400, { error: "Enter a search term between 1 and 100 characters." });
    }
    if (!Number.isInteger(page) || page < 1 || page > 20) {
      return sendJson(response, 400, { error: "Choose a page between 1 and 20." });
    }
    return sendJson(response, 200, await searchStock(provider, query, page));
  }
  if (request.method === "POST" && url.pathname === "/api/stock/import") {
    const { provider, id } = await readJson(request);
    if (!["pixabay", "coverr"].includes(provider) || typeof id !== "string" || id.length > 100) {
      return sendJson(response, 400, { error: "Choose a valid stock video result." });
    }
    const cacheKey = `${provider}:${id}`;
    const cached = stockResultCache.get(cacheKey);
    if (!cached || cached.expiresAt <= Date.now()) {
      stockResultCache.delete(cacheKey);
      return sendJson(response, 404, { error: "Search for the stock video again before importing it." });
    }
    const item = cached.item;
    const extension = extname(new URL(item.downloadUrl).pathname).toLowerCase();
    const videoExtension = allowedExtensions.has(extension) ? extension : ".mp4";
    const videoId = randomUUID();
    const videoPath = join(videosDir, `${videoId}${videoExtension}`);
    try {
      await downloadStockVideo(item, videoPath);
      const metadata = await registerVideo(videoId, item.title, videoExtension, videoPath, {
        source: provider,
        sourceId: item.id,
        sourceUrl: item.sourceUrl,
        creator: item.creator,
      });
      stockResultCache.delete(cacheKey);
      return sendJson(response, 201, metadata);
    } catch (error) {
      await unlink(videoPath).catch(() => {});
      await unlink(join(thumbnailsDir, `${videoId}.jpg`)).catch(() => {});
      return sendJson(response, error.status ?? 500, { error: error.message });
    }
  }
  if (request.method === "POST" && url.pathname === "/api/upload") {
    return handleUpload(request, response, url);
  }
  if (request.method === "POST" && url.pathname === "/api/transcribe") {
    const { id, model = "base" } = await readJson(request);
    const video = await getVideo(id);
    if (!video) return sendJson(response, 404, { error: "Video not found." });
    if (!["tiny", "base", "small", "medium", "large"].includes(model)) {
      return sendJson(response, 400, { error: "Choose a supported Whisper model." });
    }
    const transcriptPath = join(transcriptsDir, `${id}.json`);
    try {
      const videoPath = join(videosDir, `${id}${video.extension}`);
      if (process.env.WHISPER_BIN || existsSync(localWhisper)) {
        await run(process.env.WHISPER_BIN || localWhisper, [
          videoPath,
          "--model",
          model,
          "--output_format",
          "json",
          "--output_dir",
          transcriptsDir,
        ]);
      } else if (existsSync(localPython)) {
        await run(localPython, [
          join(root, "src", "transcribe_faster_whisper.py"),
          videoPath,
          model,
          transcriptPath,
        ]);
      } else {
        await run("whisper", [
          videoPath,
          "--model",
          model,
          "--output_format",
          "json",
          "--output_dir",
          transcriptsDir,
        ]);
      }
      const transcript = JSON.parse(await readFile(transcriptPath, "utf8"));
      return sendJson(response, 200, { transcript });
    } catch (error) {
      return sendJson(response, 500, { error: error.message });
    }
  }
  if (request.method === "POST" && url.pathname === "/api/voiceover") {
    const { text, voice } = await readJson(request);
    if (typeof text !== "string" || !text.trim() || text.length > 4000) {
      return sendJson(response, 400, { error: "Enter voice-over text between 1 and 4,000 characters." });
    }
    if (!supportedVoices.has(voice)) {
      return sendJson(response, 400, { error: "Choose one of the supported Gemini voices." });
    }
    if (!process.env.GEMINI_API_KEY) {
      return sendJson(response, 503, { error: "Set GEMINI_API_KEY on the server to generate voice-over." });
    }
    const id = randomUUID();
    const outputPath = join(voiceoversDir, `${id}.mp3`);
    const pcmPath = join(voiceoversDir, `${id}.pcm`);
    try {
      let responseFromGemini;
      try {
        responseFromGemini = await fetch(
          "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
          {
            method: "POST",
            headers: {
              "content-type": "application/json",
              "x-goog-api-key": process.env.GEMINI_API_KEY,
            },
            body: JSON.stringify({
              contents: [{ parts: [{ text: text.trim() }] }],
              generationConfig: {
                responseModalities: ["AUDIO"],
                speechConfig: {
                  voiceConfig: { prebuiltVoiceConfig: { voiceName: voice } },
                },
              },
            }),
            signal: AbortSignal.timeout(120000),
          },
        );
      } catch {
        throw stockError("Could not reach the Gemini TTS service.", 502);
      }
      if (!responseFromGemini.ok) {
        throw stockError(`Gemini TTS returned HTTP ${responseFromGemini.status}. Check the API key and quota.`, 502);
      }
      let result;
      try {
        result = await responseFromGemini.json();
      } catch {
        throw stockError("Gemini TTS returned an invalid response.", 502);
      }
      if (!result || typeof result !== "object") {
        throw stockError("Gemini TTS returned an invalid response.", 502);
      }
      const audioPart = result.candidates?.[0]?.content?.parts?.find((part) => part.inlineData)?.inlineData;
      if (!audioPart?.data) throw stockError("Gemini TTS returned no audio.", 502);
      const mimeType = typeof audioPart.mimeType === "string" ? audioPart.mimeType : "";
      if (!/^audio\/pcm\b/i.test(mimeType)) {
        throw stockError("Gemini TTS returned an unsupported audio format.", 502);
      }
      const sampleRate = Number(mimeType.match(/rate=(\d+)/i)?.[1] || 24000);
      if (sampleRate < 8000 || sampleRate > 96000) {
        throw stockError("Gemini TTS returned an unsupported sample rate.", 502);
      }
      const pcm = Buffer.from(audioPart.data, "base64");
      if (!pcm.length || pcm.length > 50 * 1024 * 1024) {
        throw stockError("Gemini TTS audio was empty or exceeded the 50 MB limit.", 502);
      }
      await writeFile(pcmPath, pcm);
      await run("ffmpeg", [
        "-y",
        "-f",
        "s16le",
        "-ar",
        String(sampleRate),
        "-ac",
        "1",
        "-i",
        pcmPath,
        "-codec:a",
        "libmp3lame",
        "-q:a",
        "3",
        outputPath,
      ]);
      if ((await stat(outputPath)).size === 0) {
        throw new Error("Gemini TTS returned an empty audio file.");
      }
      return sendJson(response, 201, { url: `/voiceovers/${id}.mp3`, voice });
    } catch (error) {
      await unlink(outputPath).catch(() => {});
      return sendJson(response, error.status ?? 500, { error: error.message });
    } finally {
      await unlink(pcmPath).catch(() => {});
    }
  }
  if (request.method === "POST" && url.pathname === "/api/render") {
    const { id } = await readJson(request);
    const video = await getVideo(id);
    if (!video) return sendJson(response, 404, { error: "Video not found." });

    let transcript = null;
    try {
      transcript = JSON.parse(await readFile(join(transcriptsDir, `${id}.json`), "utf8"));
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
    const projectDir = join(projectsDir, id);
    const compositionPath = join(projectDir, "index.html");
    const outputPath = join(rendersDir, `${id}.mp4`);
    await mkdir(projectDir, { recursive: true });
    await writeFile(compositionPath, buildComposition(video, transcript));
    try {
      await run("hyperframes", ["render", "-c", compositionPath, "-o", outputPath], { cwd: projectDir });
      return sendJson(response, 200, { url: `/output/${id}.mp4` });
    } catch (error) {
      return sendJson(response, 500, { error: error.message });
    }
  }
  return false;
}

async function serveFile(request, response, path, contentType, download = false) {
  try {
    const info = await stat(path);
    const headers = {
      "accept-ranges": "bytes",
      "content-type": contentType,
      ...(download ? { "content-disposition": `attachment; filename="${download}"` } : {}),
    };
    const range = request.headers.range?.match(/^bytes=(\d*)-(\d*)$/);
    if (request.headers.range && !range) {
      response.writeHead(416, { "content-range": `bytes */${info.size}` });
      return response.end();
    }
    if (range) {
      const suffixLength = Number(range[1] ? 0 : range[2]);
      const start = range[1] ? Number(range[1]) : Math.max(info.size - suffixLength, 0);
      const end = range[2] && range[1] ? Math.min(Number(range[2]), info.size - 1) : info.size - 1;
      if (!Number.isInteger(start) || start < 0 || start >= info.size || start > end) {
        response.writeHead(416, { "content-range": `bytes */${info.size}` });
        return response.end();
      }
      response.writeHead(206, {
        ...headers,
        "content-length": end - start + 1,
        "content-range": `bytes ${start}-${end}/${info.size}`,
      });
      await pipeline(createReadStream(path, { start, end }), response);
      return;
    }
    response.writeHead(200, { ...headers, "content-length": info.size });
    await pipeline(createReadStream(path), response);
  } catch (error) {
    if (error.code === "ENOENT") sendJson(response, 404, { error: "File not found." });
    else throw error;
  }
}

const server = createServer(async (request, response) => {
  try {
    const url = new URL(request.url, "http://localhost");
    const apiResult = await handleApi(request, response, url);
    if (apiResult !== false) return;

    const mediaMatch = url.pathname.match(/^\/media\/([0-9a-f-]{36})$/);
    if (request.method === "GET" && mediaMatch) {
      const video = await getVideo(mediaMatch[1]);
      if (!video) return sendJson(response, 404, { error: "Video not found." });
      return serveFile(request, response, join(videosDir, `${video.id}${video.extension}`), mimeTypes[video.extension]);
    }
    const thumbnailMatch = url.pathname.match(/^\/thumbnails\/([0-9a-f-]{36})\.jpg$/);
    if (request.method === "GET" && thumbnailMatch) {
      return serveFile(request, response, join(thumbnailsDir, `${thumbnailMatch[1]}.jpg`), "image/jpeg");
    }
    const outputMatch = url.pathname.match(/^\/output\/([0-9a-f-]{36})\.mp4$/);
    if (request.method === "GET" && outputMatch) {
      return serveFile(request, response, join(rendersDir, `${outputMatch[1]}.mp4`), "video/mp4", `video-${outputMatch[1]}.mp4`);
    }
    const voiceoverMatch = url.pathname.match(/^\/voiceovers\/([0-9a-f-]{36})\.mp3$/);
    if (request.method === "GET" && voiceoverMatch) {
      return serveFile(
        request,
        response,
        join(voiceoversDir, `${voiceoverMatch[1]}.mp3`),
        "audio/mpeg",
        `voiceover-${voiceoverMatch[1]}.mp3`,
      );
    }
    if (request.method === "GET") {
      const fileName = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
      if (!/^[a-zA-Z0-9._-]+$/.test(fileName)) return sendJson(response, 404, { error: "Not found." });
      const filePath = resolve(publicDir, fileName);
      if (!filePath.startsWith(`${publicDir}${sep}`)) return sendJson(response, 404, { error: "Not found." });
      return serveFile(request, response, filePath, mimeTypes[extname(filePath)] ?? "application/octet-stream");
    }
    return sendJson(response, 404, { error: "Not found." });
  } catch (error) {
    if (error.status === undefined) console.error(error);
    if (!response.headersSent) sendJson(response, error.status ?? 500, { error: error.message });
    else response.destroy(error);
  }
});

const port = Number(process.env.PORT) || 3000;
server.listen(port, process.env.HOST || "127.0.0.1", () => {
  console.log(`Video Reader running at http://${process.env.HOST || "127.0.0.1"}:${port}`);
});
