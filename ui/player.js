import {icon} from "./icons.js";
import {t} from "./i18n.js";

const $ = id => document.getElementById(id);
const BRAND = ["#22d3ee", "#3b82f6", "#8b5cf6", "#e040fb"];

export function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const minutes = Math.floor(seconds / 60);
  const remainder = String(Math.floor(seconds % 60)).padStart(2, "0");
  return minutes < 60 ? `${minutes}:${remainder}` : `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}:${remainder}`;
}

function canvasContext(canvas) {
  const width = canvas.clientWidth, height = canvas.clientHeight, scale = devicePixelRatio || 1;
  if (!width || !height) return null;
  const pixelWidth = Math.round(width * scale), pixelHeight = Math.round(height * scale);
  if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
  if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, width, height);
  return {ctx, width, height};
}

const color = token => getComputedStyle(document.documentElement).getPropertyValue(token).trim();

function bar(ctx, x, y, width, height) {
  if (ctx.roundRect) ctx.roundRect(x, y, width, height, Math.min(width, height) / 2);
  else ctx.rect(x, y, width, height);
}

function brandGradient(ctx, width) {
  const gradient = ctx.createLinearGradient(0, 0, width, 0);
  BRAND.forEach((stop, index) => gradient.addColorStop(index / (BRAND.length - 1), stop));
  return gradient;
}

// Rounded bars mirrored around the centre line. While Apollo works, the part
// already processed fills with the brand gradient; while playing, with ink.
export function paintWave(canvas, samples, fraction = 0, isStudio = false, working = false) {
  const frame = canvasContext(canvas);
  if (!frame) return;
  const {ctx, width, height} = frame;
  if (!samples?.length) {
    ctx.fillStyle = color("--line");
    ctx.fillRect(0, height / 2 - .5, width, 1);
    return;
  }
  const thickness = isStudio ? 3 : 2, gap = isStudio ? 2.2 : 1.6, step = thickness + gap;
  const count = Math.max(1, Math.floor((width + gap) / step));
  const played = Math.min(1, Math.max(0, fraction)) * width;
  const done = new Path2D(), rest = new Path2D();
  for (let index = 0; index < count; index++) {
    const start = Math.floor(index * samples.length / count);
    const end = Math.max(start + 1, Math.floor((index + 1) * samples.length / count));
    let peak = 0;
    for (let sample = start; sample < end; sample++) peak = Math.max(peak, samples[sample] || 0);
    const x = index * step;
    const length = Math.max(thickness, peak * height * (isStudio ? .86 : .92));
    bar(x < played && played > 0 ? done : rest, x, (height - length) / 2, thickness, length);
  }
  ctx.fillStyle = color("--text-3");
  ctx.fill(rest);
  ctx.fillStyle = working ? brandGradient(ctx, width) : color("--text");
  ctx.fill(done);
  if (working && played > 0 && played < width) {
    ctx.globalAlpha = .55 + .4 * Math.sin(performance.now() / 260) ** 2;
    ctx.fillStyle = brandGradient(ctx, width);
    ctx.fillRect(played, 0, 2, height);
    ctx.globalAlpha = 1;
  } else if (isStudio && played > 0 && played < width) {
    ctx.fillStyle = color("--text");
    ctx.fillRect(played - .75, 0, 1.5, height);
  }
}

const rendered = new WeakMap();
// Quiet greys up to white: the brightest detail is what Apollo restored.
const palette = [[12, 12, 14], [58, 58, 66], [154, 154, 166], [255, 255, 255]];

function spectrumImages(data) {
  if (rendered.has(data)) return rendered.get(data);
  const images = [data.before, data.after].map(encoded => {
    const canvas = document.createElement("canvas");
    canvas.width = data.width;
    canvas.height = data.height;
    const ctx = canvas.getContext("2d"), image = ctx.createImageData(data.width, data.height);
    const values = atob(encoded);
    for (let pixel = 0; pixel < values.length; pixel++) {
      const colorIndex = values.charCodeAt(pixel) * 3 / 255;
      const start = Math.min(2, Math.floor(colorIndex)), blend = colorIndex - start;
      for (let channel = 0; channel < 3; channel++) {
        image.data[pixel * 4 + channel] = palette[start][channel] * (1 - blend) + palette[start + 1][channel] * blend;
      }
      image.data[pixel * 4 + 3] = 255;
    }
    ctx.putImageData(image, 0, 0);
    return canvas;
  });
  rendered.set(data, images);
  return images;
}

export function paintSpectrogram(canvas, data, mode, split) {
  const frame = canvasContext(canvas);
  if (!frame) return;
  const {ctx, width, height} = frame;
  const [before, after] = spectrumImages(data);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(mode === "after" ? after : before, 0, 0, width, height);
  if (mode === "split") {
    ctx.save();
    ctx.beginPath();
    ctx.rect(width * split, 0, width * (1 - split), height);
    ctx.clip();
    ctx.drawImage(after, 0, 0, width, height);
    ctx.restore();
  }
  ctx.strokeStyle = "rgb(255 255 255 / 9%)";
  ctx.beginPath();
  for (let tick = 1; tick < 4; tick++) {
    ctx.moveTo(0, Math.round(height * tick / 4) + .5);
    ctx.lineTo(width, Math.round(height * tick / 4) + .5);
  }
  ctx.stroke();
}

export async function decodeWave(file) {
  if (file.size > 64 * 1024 * 1024 || !window.OfflineAudioContext) return null;
  // Decoding resamples to the context rate. 8 kHz keeps the duration and the
  // outline of the wave in about a sixth of the memory of 48 kHz audio.
  const context = new OfflineAudioContext({numberOfChannels: 1, length: 1, sampleRate: 8000});
  const audio = await context.decodeAudioData(await file.arrayBuffer());
  const peaks = new Array(Math.min(420, audio.length)).fill(0);
  for (let channel = 0; channel < audio.numberOfChannels; channel++) {
    const samples = audio.getChannelData(channel);
    for (let bin = 0; bin < peaks.length; bin++) {
      const start = Math.floor(bin * samples.length / peaks.length);
      const end = Math.floor((bin + 1) * samples.length / peaks.length);
      for (let index = start; index < end; index++) peaks[bin] = Math.max(peaks[bin], Math.abs(samples[index]));
      peaks[bin] = Math.min(1, peaks[bin]);
    }
  }
  return {peaks, duration: audio.duration, channels: audio.numberOfChannels};
}

export class Player {
  constructor(notify, onUpdate) {
    this.notify = notify;
    this.onUpdate = onUpdate;
    this.media = [$("original-audio"), $("restored-audio")];
    this.side = 0;
    this.urls = [null, null];
    this.levels = new Array(9).fill(0);
    this.seekBar = $("seek");
    this.wave = $("dock-wave");
    this.viz = $("fft");
    this.playButton = $("play");
    this.playButton.onclick = () => this.toggle();
    $("original-side").onclick = () => this.switch(0);
    $("restored-side").onclick = () => this.switch(1);
    this.seekBar.oninput = () => this.seek(Number(this.seekBar.value));
    for (const audio of this.media) {
      for (const event of ["loadedmetadata", "timeupdate", "play", "pause", "ended"]) {
        audio.addEventListener(event, () => {
          if (audio === this.active) this.refresh();
        });
      }
    }
    const resize = new ResizeObserver(() => this.refresh());
    resize.observe(this.wave);
    resize.observe(this.viz);
    if ("mediaSession" in navigator) {
      const session = navigator.mediaSession;
      session.setActionHandler("play", () => { if (this.active.paused) this.toggle(); });
      session.setActionHandler("pause", () => { if (!this.active.paused) this.toggle(); });
      session.setActionHandler("seekto", details => this.seek(details.seekTime));
    }
  }

  get active() { return this.media[this.side]; }
  get position() { return this.active.currentTime; }
  get length() { return Number.isFinite(this.active.duration) ? this.active.duration : this.details?.duration || 0; }
  get playing() { return !this.active.paused && !this.active.ended; }
  get canCompare() { return Boolean(this.urls[1]); }

  set(input, output, details, reset = false) {
    this.details = details;
    this.playButton.disabled = !input;
    $("restored-side").disabled = !output;
    $("player-name").textContent = details?.name || t("Трек не выбран");
    $("player-meta").textContent = details?.meta || "—";
    $("player-art").style.setProperty("--art", details?.art || "");
    $("app-shell").classList.toggle("has-track", Boolean(details));
    if ("mediaSession" in navigator && window.MediaMetadata) {
      navigator.mediaSession.metadata = details ? new MediaMetadata({title: details.name, artist: "Rewave"}) : null;
    }
    const previous = this.position;
    if (reset) {
      this.active.pause();
      this.side = 0;
    }
    const next = [input, output];
    for (let index = 0; index < next.length; index++) {
      if (next[index] === this.urls[index]) {
        if (reset) this.media[index].currentTime = 0;
        continue;
      }
      const audio = this.media[index];
      audio.pause();
      if (next[index]) {
        audio.src = next[index];
        if (!reset && details?.duration && previous < details.duration) audio.currentTime = previous;
      } else {
        audio.removeAttribute("src");
        audio.load();
      }
    }
    if (!output) this.side = 0;
    this.urls = next;
    this.refresh();
  }

  release() {
    // Close the streams to the server so it can delete the cached files.
    for (const audio of this.media) {
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    }
    this.urls = [null, null];
    this.side = 0;
    this.refresh();
  }

  async resume() {
    try {
      if (!this.context && window.AudioContext) {
        this.context = new AudioContext();
        this.analyser = this.context.createAnalyser();
        this.analyser.fftSize = 2048;
        this.analyser.smoothingTimeConstant = .82;
        this.frequencies = new Uint8Array(this.analyser.frequencyBinCount);
        this.analyser.connect(this.context.destination);
        for (const audio of this.media) this.context.createMediaElementSource(audio).connect(this.analyser);
      }
      await this.context?.resume();
      await this.active.play();
    } catch (error) {
      if (error.name !== "AbortError") this.notify(t("Этот файл не удалось воспроизвести."));
    }
  }

  toggle() {
    if (!this.urls[this.side]) return;
    if (this.active.paused) void this.resume();
    else this.active.pause();
  }

  switch(side) {
    if (side === this.side || !this.urls[side]) return;
    const time = this.position, playing = !this.active.paused;
    this.active.pause();
    this.side = side;
    this.seek(time);
    if (playing) void this.resume();
    this.refresh();
  }

  seek(seconds) {
    if (!this.urls[this.side]) return;
    this.active.currentTime = Math.min(Math.max(0, seconds), this.length || seconds);
    this.refresh();
  }

  refresh() {
    const playing = this.playing;
    const buttonState = playing ? "pause" : "play";
    if (this.playButton.dataset.state !== buttonState) {
      this.playButton.innerHTML = icon(buttonState);
      this.playButton.dataset.state = buttonState;
      this.playButton.setAttribute("aria-label", t(playing ? "Пауза" : "Воспроизвести"));
    }
    $("original-side").setAttribute("aria-pressed", String(this.side === 0));
    $("restored-side").setAttribute("aria-pressed", String(this.side === 1));
    $("elapsed").textContent = formatTime(this.position);
    $("duration").textContent = formatTime(this.length);
    this.seekBar.disabled = !this.length || !this.urls[this.side];
    this.seekBar.max = this.length || 1;
    this.seekBar.value = this.position;
    this.seekBar.setAttribute("aria-valuetext", `${formatTime(this.position)} / ${formatTime(this.length)}`);
    paintWave(this.wave, this.side === 1 ? this.details?.outputWave : this.details?.wave, this.position / (this.length || 1));
    this.paintLevels(playing);
    this.onUpdate?.();
    if (playing && !this.animation) this.animation = requestAnimationFrame(() => {
      this.animation = null;
      this.refresh();
    });
  }

  // Nine bands from 40 Hz to 16 kHz on a log scale, mirrored like a pulse.
  paintLevels(playing) {
    const frame = canvasContext(this.viz);
    if (!frame) return;
    const {ctx, width, height} = frame;
    const bands = this.levels.length, gap = 3, thickness = (width - gap * (bands - 1)) / bands;
    if (playing && this.analyser) {
      this.analyser.getByteFrequencyData(this.frequencies);
      const nyquist = this.context.sampleRate / 2, bins = this.frequencies.length;
      for (let band = 0; band < bands; band++) {
        const low = 40 * 400 ** (band / bands), high = 40 * 400 ** ((band + 1) / bands);
        const first = Math.min(bins - 1, Math.floor(low / nyquist * bins));
        const last = Math.min(bins, Math.max(first + 1, Math.ceil(high / nyquist * bins)));
        let sum = 0;
        for (let bin = first; bin < last; bin++) sum += this.frequencies[bin];
        const level = (sum / (last - first) / 255) ** 1.4;
        this.levels[band] += (level - this.levels[band]) * .45;
      }
    } else {
      this.levels.fill(0);
    }
    const path = new Path2D();
    this.levels.forEach((level, band) => {
      const length = Math.max(thickness, level * height);
      bar(path, band * (thickness + gap), (height - length) / 2, thickness, length);
    });
    ctx.fillStyle = color(playing ? "--text" : "--text-3");
    ctx.fill(path);
  }
}
