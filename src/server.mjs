import { spawn } from "node:child_process";
import { createReadStream, createWriteStream } from "node:fs";
import { mkdir, readFile, readdir, stat, unlink, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";
import { Transform } from "node:stream";
import { randomUUID } from "node:crypto";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const publicDir = join(root, "public");
const dataDir = join(root, "data");
const videosDir = join(dataDir, "videos");
const thumbnailsDir = join(dataDir, "thumbnails");
const transcriptsDir = join(dataDir, "transcripts");
const projectsDir = join(dataDir, "projects");
const rendersDir = join(dataDir, "renders");
const maxUploadBytes = 1024 * 1024 * 1024;
const allowedExtensions = new Set([".mp4", ".mov", ".mkv", ".webm", ".m4v"]);
const mimeTypes = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".jpg": "image/jpeg",
  ".json": "application/json; charset=utf-8",
  ".mp4": "video/mp4",
  ".m4v": "video/mp4",
  ".mkv": "video/x-matroska",
  ".mov": "video/quicktime",
  ".webm": "video/webm",
};

await Promise.all(
  [videosDir, thumbnailsDir, transcriptsDir, projectsDir, rendersDir].map((dir) =>
    mkdir(dir, { recursive: true }),
  ),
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
    if (!videoStream) throw Object.assign(new Error("The uploaded file contains no video stream."), { status: 400 });

    const metadata = {
      id,
      name: name.replace(/[\\/]/g, "_").slice(0, 200),
      extension,
      size: Number(probe.format?.size) || receivedBytes,
      duration: Number(probe.format?.duration) || 0,
      width: videoStream.width,
      height: videoStream.height,
      uploadedAt: new Date().toISOString(),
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
      await run("whisper", [
        join(videosDir, `${id}${video.extension}`),
        "--model",
        model,
        "--output_format",
        "json",
        "--output_dir",
        transcriptsDir,
      ]);
      const transcript = JSON.parse(await readFile(transcriptPath, "utf8"));
      return sendJson(response, 200, { transcript });
    } catch (error) {
      return sendJson(response, 500, { error: error.message });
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
    if (request.method === "GET") {
      const fileName = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
      if (!/^[a-zA-Z0-9._-]+$/.test(fileName)) return sendJson(response, 404, { error: "Not found." });
      const filePath = resolve(publicDir, fileName);
      if (!filePath.startsWith(`${publicDir}${sep}`)) return sendJson(response, 404, { error: "Not found." });
      return serveFile(request, response, filePath, mimeTypes[extname(filePath)] ?? "application/octet-stream");
    }
    return sendJson(response, 404, { error: "Not found." });
  } catch (error) {
    console.error(error);
    if (!response.headersSent) sendJson(response, error.status ?? 500, { error: error.message });
    else response.destroy(error);
  }
});

const port = Number(process.env.PORT) || 3000;
server.listen(port, process.env.HOST || "127.0.0.1", () => {
  console.log(`Video Reader running at http://${process.env.HOST || "127.0.0.1"}:${port}`);
});
