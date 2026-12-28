import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { after, before, test } from "node:test";
import { createServer } from "node:net";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const fixtureId = randomUUID();
const fixtureVideoPath = `${root}/data/videos/${fixtureId}.mp4`;
const fixtureMetadataPath = `${root}/data/videos/${fixtureId}.json`;
const ffmpegAvailable = spawnSync("ffmpeg", ["-version"], { stdio: "ignore" }).status === 0;
let child;
let baseUrl;

before(async () => {
  await mkdir(`${root}/data/videos`, { recursive: true });
  await writeFile(fixtureVideoPath, "0123456789");
  await writeFile(
    fixtureMetadataPath,
    JSON.stringify({
      id: fixtureId,
      name: "test-video.mp4",
      extension: ".mp4",
      size: 10,
      duration: 1,
      width: 16,
      height: 9,
      uploadedAt: new Date().toISOString(),
    }),
  );
  const portProbe = createServer();
  await new Promise((resolve, reject) => {
    portProbe.once("error", reject);
    portProbe.listen(0, "127.0.0.1", resolve);
  });
  const { port } = portProbe.address();
  await new Promise((resolve, reject) => portProbe.close((error) => (error ? reject(error) : resolve())));

  baseUrl = `http://127.0.0.1:${port}`;
  child = spawn(process.execPath, ["src/server.mjs"], {
    cwd: root,
    env: {
      ...process.env,
      HOST: "127.0.0.1",
      PORT: String(port),
      PIXABAY_API_KEY: "",
      COVERR_API_KEY: "",
      GEMINI_API_KEY: "",
    },
    stdio: ["ignore", "ignore", "inherit"],
  });

  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (child.exitCode !== null) throw new Error(`Server exited with code ${child.exitCode}.`);
    try {
      await fetch(baseUrl);
      return;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
  }
  throw new Error("Server did not start within five seconds.");
});

after(() => {
  if (child && child.exitCode === null) child.kill("SIGTERM");
  return Promise.all([
    rm(fixtureVideoPath, { force: true }),
    rm(fixtureMetadataPath, { force: true }),
  ]);
});

test("serves the reader UI and video library API", async () => {
  const page = await fetch(baseUrl);
  assert.equal(page.status, 200);
  assert.match(await page.text(), /Video Reader/);

  const response = await fetch(`${baseUrl}/api/videos`);
  assert.equal(response.status, 200);
  assert.ok(Array.isArray(await response.json()));
});

test("returns JSON errors for missing media", async () => {
  const response = await fetch(`${baseUrl}/media/00000000-0000-0000-0000-000000000000`);
  assert.equal(response.status, 404);
  assert.deepEqual(await response.json(), { error: "Video not found." });
});

test("supports byte-range playback and missing saved transcripts", async () => {
  const media = await fetch(`${baseUrl}/media/${fixtureId}`, {
    headers: { range: "bytes=2-5" },
  });
  assert.equal(media.status, 206);
  assert.equal(media.headers.get("content-range"), "bytes 2-5/10");
  assert.equal(await media.text(), "2345");

  const transcript = await fetch(`${baseUrl}/api/transcripts/${fixtureId}`);
  assert.equal(transcript.status, 200);
  assert.deepEqual(await transcript.json(), { transcript: null });
});

test("rejects unsupported upload extensions", async () => {
  const response = await fetch(`${baseUrl}/api/upload?name=notes.txt`, {
    method: "POST",
    body: "not a video",
  });
  assert.equal(response.status, 400);
  assert.match((await response.json()).error, /Upload an MP4/);
});

test("requires a server-side Pixabay key and validates stock providers", async () => {
  const missingKey = await fetch(`${baseUrl}/api/stock/search?provider=pixabay&q=forest`);
  assert.equal(missingKey.status, 503);
  assert.match((await missingKey.json()).error, /PIXABAY_API_KEY/);

  const invalidProvider = await fetch(`${baseUrl}/api/stock/search?provider=elsewhere&q=forest`);
  assert.equal(invalidProvider.status, 400);
  assert.match((await invalidProvider.json()).error, /Pixabay or Coverr/);
});

test("validates voice-over text and voice before invoking Gemini TTS", async () => {
  const emptyText = await fetch(`${baseUrl}/api/voiceover`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text: "", voice: "Kore" }),
  });
  assert.equal(emptyText.status, 400);

  const unsupportedVoice = await fetch(`${baseUrl}/api/voiceover`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text: "Hello", voice: "unknown-voice" }),
  });
  assert.equal(unsupportedVoice.status, 400);

  const missingKey = await fetch(`${baseUrl}/api/voiceover`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text: "Hello", voice: "Kore" }),
  });
  assert.equal(missingKey.status, 503);
  assert.match((await missingKey.json()).error, /GEMINI_API_KEY/);
});

test("uploads a video and generates FFmpeg metadata and a thumbnail", { skip: !ffmpegAvailable }, async () => {
  const samplePath = `${root}/data/sample-${fixtureId}.mp4`;
  execFileSync("ffmpeg", [
    "-hide_banner",
    "-loglevel",
    "error",
    "-f",
    "lavfi",
    "-i",
    "color=c=red:s=160x120:d=1",
    "-pix_fmt",
    "yuv420p",
    "-c:v",
    "mpeg4",
    "-y",
    samplePath,
  ]);

  try {
    const response = await fetch(`${baseUrl}/api/upload?name=sample.mp4`, {
      method: "POST",
      headers: { "content-type": "video/mp4" },
      body: await readFile(samplePath),
    });
    assert.equal(response.status, 201);
    const video = await response.json();
    assert.equal(video.width, 160);
    assert.equal(video.height, 120);
    assert.ok(video.duration > 0);

    const thumbnail = await fetch(`${baseUrl}/thumbnails/${video.id}.jpg`);
    assert.equal(thumbnail.status, 200);
    assert.match(thumbnail.headers.get("content-type"), /image\/jpeg/);
    await Promise.all([
      rm(`${root}/data/videos/${video.id}.mp4`, { force: true }),
      rm(`${root}/data/videos/${video.id}.json`, { force: true }),
      rm(`${root}/data/thumbnails/${video.id}.jpg`, { force: true }),
    ]);
  } finally {
    await rm(samplePath, { force: true });
  }
});
