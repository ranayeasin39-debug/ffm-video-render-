const videoInput = document.querySelector("#video-input");
const uploadZone = document.querySelector("#upload-zone");
const uploadStatus = document.querySelector("#upload-status");
const videoList = document.querySelector("#video-list");
const videoCount = document.querySelector("#video-count");
const emptyState = document.querySelector("#empty-state");
const videoDetail = document.querySelector("#video-detail");
const player = document.querySelector("#player");
const videoName = document.querySelector("#video-name");
const metadata = document.querySelector("#metadata");
const transcribeButton = document.querySelector("#transcribe-button");
const transcriptStatus = document.querySelector("#transcript-status");
const transcriptText = document.querySelector("#transcript-text");
const renderButton = document.querySelector("#render-button");
const renderResult = document.querySelector("#render-result");
const modelSelect = document.querySelector("#model-select");
const stockSearchForm = document.querySelector("#stock-search-form");
const stockQuery = document.querySelector("#stock-query");
const stockProvider = document.querySelector("#stock-provider");
const stockSearchButton = document.querySelector("#stock-search-button");
const stockStatus = document.querySelector("#stock-status");
const stockResults = document.querySelector("#stock-results");
const voiceoverText = document.querySelector("#voiceover-text");
const voiceoverVoice = document.querySelector("#voiceover-voice");
const voiceoverButton = document.querySelector("#voiceover-button");
const voiceoverStatus = document.querySelector("#voiceover-status");
const voiceoverResult = document.querySelector("#voiceover-result");

let videos = [];
let selectedVideo = null;

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}` : `${minutes}:${String(rest).padStart(2, "0")}`;
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes)) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let size = bytes;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${size.toFixed(unit ? 1 : 0)} ${units[unit]}`;
}

function trustedSourceUrl(video) {
  try {
    const url = new URL(video.sourceUrl);
    const hostMatches =
      video.source === "pixabay"
        ? url.hostname === "pixabay.com" || url.hostname.endsWith(".pixabay.com")
        : video.source === "coverr" &&
          (url.hostname === "coverr.co" || url.hostname.endsWith(".coverr.co"));
    return url.protocol === "https:" && hostMatches ? url.href : null;
  } catch {
    return null;
  }
}

async function requestJson(url, options) {
  const response = await fetch(url, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
  return body;
}

function renderList() {
  videoCount.textContent = String(videos.length);
  videoList.replaceChildren();
  for (const video of videos) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `video-card${selectedVideo?.id === video.id ? " active" : ""}`;
    button.setAttribute("aria-label", `Open ${video.name}`);
    const image = document.createElement("img");
    image.className = "video-thumb";
    image.src = `/thumbnails/${video.id}.jpg`;
    image.alt = "";
    const copy = document.createElement("span");
    copy.className = "video-card-copy";
    const name = document.createElement("span");
    name.className = "video-card-name";
    name.textContent = video.name;
    const details = document.createElement("span");
    details.className = "video-card-meta";
    details.textContent = `${formatDuration(video.duration)} · ${formatSize(video.size)}`;
    copy.append(name, details);
    button.append(image, copy);
    button.addEventListener("click", () => void selectVideo(video));
    videoList.append(button);
  }
}

async function selectVideo(video) {
  selectedVideo = video;
  emptyState.hidden = true;
  videoDetail.hidden = false;
  videoName.textContent = video.name;
  player.src = `/media/${video.id}`;
  metadata.replaceChildren();
  for (const [label, value] of [
    ["Duration", formatDuration(video.duration)],
    ["Resolution", `${video.width} × ${video.height}`],
    ["File size", formatSize(video.size)],
    ["Format", video.extension.slice(1).toUpperCase()],
    ["Source", video.source || "Local upload"],
    ["Creator", video.creator || "—"],
  ]) {
    const item = document.createElement("div");
    item.className = "metadata-item";
    const title = document.createElement("span");
    title.className = "metadata-label";
    title.textContent = label;
    const data = document.createElement("span");
    data.className = "metadata-value";
    data.textContent = value;
    item.append(title, data);
    metadata.append(item);
  }
  const sourceUrl = trustedSourceUrl(video);
  if (sourceUrl) {
    const item = document.createElement("div");
    item.className = "metadata-item";
    const title = document.createElement("span");
    title.className = "metadata-label";
    title.textContent = "Provider page";
    const link = document.createElement("a");
    link.className = "metadata-link";
    link.href = sourceUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = `View on ${video.source}`;
    item.append(title, link);
    metadata.append(item);
  }
  transcriptStatus.textContent = "Loading saved transcript…";
  transcriptText.textContent = "";
  voiceoverText.value = "";
  voiceoverStatus.textContent = "Set GEMINI_API_KEY on the server to enable voice-over.";
  voiceoverResult.hidden = true;
  voiceoverResult.replaceChildren();
  renderResult.hidden = true;
  renderList();
  try {
    const { transcript } = await requestJson(`/api/transcripts/${video.id}`);
    if (selectedVideo?.id !== video.id) return;
    transcriptText.textContent = transcript?.text || "";
    voiceoverText.value = transcript?.text || "";
    transcriptStatus.textContent = transcript
      ? "Saved transcript loaded."
      : "Generate a transcript locally with OpenAI Whisper.";
  } catch (error) {
    if (selectedVideo?.id === video.id) transcriptStatus.textContent = error.message;
  }
}

async function loadVideos() {
  videos = await requestJson("/api/videos");
  renderList();
}

async function upload(file) {
  uploadStatus.textContent = `Uploading ${file.name}…`;
  uploadStatus.dataset.error = "";
  try {
    const video = await requestJson(`/api/upload?name=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { "content-type": file.type || "application/octet-stream" },
      body: file,
    });
    await loadVideos();
    await selectVideo(video);
    uploadStatus.textContent = `${video.name} is ready to play.`;
  } catch (error) {
    uploadStatus.textContent = error.message;
    uploadStatus.dataset.error = "true";
  } finally {
    videoInput.value = "";
  }
}

videoInput.addEventListener("change", () => {
  const [file] = videoInput.files ?? [];
  if (file) void upload(file);
});

for (const eventName of ["dragenter", "dragover"]) {
  uploadZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    uploadZone.classList.add("dragging");
  });
}
for (const eventName of ["dragleave", "drop"]) {
  uploadZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    uploadZone.classList.remove("dragging");
  });
}
uploadZone.addEventListener("drop", (event) => {
  const [file] = event.dataTransfer?.files ?? [];
  if (file) void upload(file);
});

transcribeButton.addEventListener("click", async () => {
  if (!selectedVideo) return;
  transcribeButton.disabled = true;
  transcriptStatus.textContent = "Whisper is processing the video. Longer clips can take a while…";
  transcriptText.textContent = "";
  try {
    const result = await requestJson("/api/transcribe", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: selectedVideo.id, model: modelSelect.value }),
    });
    transcriptText.textContent = result.transcript.text || "";
    voiceoverText.value = result.transcript.text || "";
    transcriptStatus.textContent = "Transcript generated locally.";
  } catch (error) {
    transcriptStatus.textContent = error.message;
  } finally {
    transcribeButton.disabled = false;
  }
});

renderButton.addEventListener("click", async () => {
  if (!selectedVideo) return;
  renderButton.disabled = true;
  renderButton.textContent = "Rendering with HyperFrames…";
  renderResult.hidden = false;
  renderResult.textContent = "Rendering can take a few minutes, depending on video length.";
  try {
    const result = await requestJson("/api/render", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: selectedVideo.id }),
    });
    renderResult.replaceChildren();
    const link = document.createElement("a");
    link.href = result.url;
    link.textContent = "Download the rendered MP4";
    renderResult.append("Your HyperFrames export is ready. ", link);
  } catch (error) {
    renderResult.textContent = error.message;
  } finally {
    renderButton.disabled = false;
    renderButton.innerHTML = 'Create HyperFrames video <span aria-hidden="true">↗</span>';
  }
});

loadVideos().catch((error) => {
  uploadStatus.textContent = error.message;
  uploadStatus.dataset.error = "true";
});

voiceoverButton.addEventListener("click", async () => {
  voiceoverButton.disabled = true;
  voiceoverStatus.textContent = "Generating voice-over…";
  voiceoverResult.hidden = true;
  voiceoverResult.replaceChildren();
  try {
    const result = await requestJson("/api/voiceover", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: voiceoverText.value, voice: voiceoverVoice.value }),
    });
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.src = result.url;
    const link = document.createElement("a");
    link.href = result.url;
    link.download = "voiceover.mp3";
    link.textContent = "Download voice-over MP3";
    voiceoverResult.append(audio, link);
    voiceoverResult.hidden = false;
    voiceoverStatus.textContent = `${result.voice} voice-over ready.`;
  } catch (error) {
    voiceoverStatus.textContent = error.message;
  } finally {
    voiceoverButton.disabled = false;
  }
});

stockSearchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = stockQuery.value.trim();
  if (!query) return;
  stockSearchButton.disabled = true;
  stockStatus.textContent = `Searching ${stockProvider.value}…`;
  stockResults.replaceChildren();
  try {
    const params = new URLSearchParams({ provider: stockProvider.value, q: query });
    const result = await requestJson(`/api/stock/search?${params}`);
    if (!result.items.length) {
      stockStatus.textContent = "No videos found. Try a different search.";
      return;
    }
    stockStatus.textContent = `${result.total} results · showing ${result.items.length}`;
    for (const item of result.items) {
      const card = document.createElement("article");
      card.className = "stock-card";
      const image = document.createElement("img");
      image.className = "stock-thumb";
      image.src = item.thumbnail;
      image.alt = "";
      const copy = document.createElement("div");
      copy.className = "stock-card-copy";
      const title = document.createElement("span");
      title.className = "stock-card-title";
      title.textContent = item.title;
      const creator = document.createElement("span");
      creator.className = "stock-card-creator";
      creator.textContent = `${item.provider} · ${item.creator}`;
      copy.append(title, creator);
      const addButton = document.createElement("button");
      addButton.type = "button";
      addButton.className = "button button-secondary";
      addButton.textContent = "Add to library";
      addButton.addEventListener("click", async () => {
        addButton.disabled = true;
        addButton.textContent = "Downloading…";
        try {
          const video = await requestJson("/api/stock/import", {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ provider: item.provider, id: item.id }),
          });
          await loadVideos();
          await selectVideo(video);
          addButton.textContent = "Added";
        } catch (error) {
          addButton.disabled = false;
          addButton.textContent = "Try again";
          stockStatus.textContent = error.message;
        }
      });
      card.append(image, copy, addButton);
      stockResults.append(card);
    }
  } catch (error) {
    stockStatus.textContent = error.message;
  } finally {
    stockSearchButton.disabled = false;
  }
});
