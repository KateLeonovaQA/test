/**
 * Clip Theory — render engine.
 *
 * Everything happens in the browser: no upload, no queue, no server.
 * A single <video> element is driven clip-by-clip; each frame is composited onto a
 * canvas (reframe crop + captions + optional watermark). Export records that canvas
 * plus the audio graph via MediaRecorder.
 *
 * The export backend is pluggable: `registerBackend('webcodecs', fn)` lets a faster
 * WebCodecs path be dropped in later without touching the UI.
 */

import { layout, totalDuration, clipAt } from './timeline.js';
import { cropRect, aspectRatio, MotionTracker } from './reframe.js';
import { drawCaption, roundRect } from './captions.js';
import { resolutionFor } from './presets.js';

const BACKENDS = new Map();
export function registerBackend(name, fn) { BACKENDS.set(name, fn); }
export function getBackend(name) { return BACKENDS.get(name); }

export function pickMime() {
  const candidates = [
    'video/mp4;codecs=avc1.42E01E,mp4a.40.2',
    'video/mp4',
    'video/webm;codecs=vp9,opus',
    'video/webm;codecs=vp8,opus',
    'video/webm',
  ];
  if (typeof MediaRecorder === 'undefined') return '';
  for (const m of candidates) {
    try { if (MediaRecorder.isTypeSupported(m)) return m; } catch { /* ignore */ }
  }
  return '';
}

export function bitrateFor(short) {
  if (short >= 2160) return 24_000_000;
  if (short >= 1080) return 10_000_000;
  return 5_000_000;
}

function drawWatermark(ctx, W, H) {
  const pad = Math.round(W * 0.035);
  const size = Math.round(H * 0.026);
  ctx.save();
  ctx.font = `800 ${size}px Inter, system-ui, sans-serif`;
  ctx.textBaseline = 'middle';
  const label = 'Clip Theory';
  const tw = ctx.measureText(label).width;
  const boxW = tw + size * 1.4;
  const boxH = size * 1.9;
  const x = W - pad - boxW;
  const y = H - pad - boxH;
  ctx.fillStyle = 'rgba(8,8,16,0.55)';
  roundRect(ctx, x, y, boxW, boxH, boxH / 2);
  ctx.fill();
  const g = ctx.createLinearGradient(x, y, x + boxW, y);
  g.addColorStop(0, '#a78bfa');
  g.addColorStop(1, '#22d3ee');
  ctx.fillStyle = g;
  ctx.fillText(label, x + size * 0.7, y + boxH / 2);
  ctx.restore();
}

/** Shared player used for both preview and export. */
export class Player {
  constructor(canvas, video) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.video = video;
    this.video.playsInline = true;
    this.video.preload = 'auto';
    this.video.crossOrigin = 'anonymous';
    this.project = null;
    this.t = 0;
    this.playing = false;
    this._clipIdx = -1;
    this._srcId = null;
    this._raf = null;
    this._tick = null;
    this.onTick = null;
    this.onEnd = null;
    this.onStateChange = null;
    this.watermark = false;
    this.track = true;
    this.tracker = new MotionTracker();
    this.audioCtx = null;
    this.mediaSource = null;
    this.gain = null;
    this._monitorGain = null;
  }

  setProject(project) {
    this.project = project;
    this._clipIdx = -1;
    this._srcId = null;
    this.t = 0;
    this.tracker.reset();
    this.draw();
  }

  get duration() { return this.project ? totalDuration(this.project) : 0; }

  _ensureAudio() {
    if (this.audioCtx) return;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    this.audioCtx = new AC();
    try {
      this.mediaSource = this.audioCtx.createMediaElementSource(this.video);
    } catch { return; }
    this.gain = this.audioCtx.createGain();
    this.mediaSource.connect(this.gain);
    this._monitorGain = this.audioCtx.createGain();
    this.gain.connect(this._monitorGain);
    this._monitorGain.connect(this.audioCtx.destination);
  }

  /** Create an audio destination for recording (export only). */
  createRecordingDestination() {
    this._ensureAudio();
    if (!this.audioCtx) return null;
    const dest = this.audioCtx.createMediaStreamDestination();
    this.gain.connect(dest);
    return dest;
  }

  setMonitoring(on) {
    if (this._monitorGain) this._monitorGain.gain.value = on ? 1 : 0;
  }

  async _cue(clip) {
    const media = this.project.media[clip.mediaId];
    if (!media) return false;
    if (this._srcId !== media.id) {
      this._srcId = media.id;
      this.video.src = media.url;
      this.video.load();
      await new Promise((res) => {
        const done = () => { this.video.removeEventListener('loadeddata', done); res(); };
        this.video.addEventListener('loadeddata', done);
        setTimeout(res, 4000);
      });
      this.tracker.reset();
    }
    return true;
  }

  async _activate(t, play) {
    if (!this.project) return;
    const clips = layout(this.project);
    if (!clips.length) { this.draw(); return; }
    let idx = clips.findIndex((c) => t < c.tEnd - 1e-6);
    if (idx === -1) idx = clips.length - 1;
    const clip = clips[idx];
    const ok = await this._cue(clip);
    if (!ok) return;
    this._clipIdx = idx;
    const local = clip.in + Math.max(0, Math.min(clip.duration, t - clip.tStart));
    if (Math.abs(this.video.currentTime - local) > 0.04) {
      this.video.currentTime = local;
      await new Promise((res) => {
        const done = () => { this.video.removeEventListener('seeked', done); res(); };
        this.video.addEventListener('seeked', done);
        setTimeout(res, 1200);
      });
    }
    if (play) { try { await this.video.play(); } catch { /* autoplay blocked */ } }
    this.draw();
  }

  async seek(t) {
    this.t = Math.max(0, Math.min(t, this.duration));
    await this._activate(this.t, false);
    this.onTick?.(this.t);
  }

  async play() {
    if (!this.project || this.playing || !this.project.clips.length) return;
    this._ensureAudio();
    if (this.audioCtx && this.audioCtx.state === 'suspended') { try { await this.audioCtx.resume(); } catch { /* ignore */ } }
    if (this.t >= this.duration - 0.02) this.t = 0;
    this.playing = true;
    this.onStateChange?.(true);
    await this._activate(this.t, true);
    this._loop();
  }

  pause() {
    if (!this.playing) return;
    this.playing = false;
    try { this.video.pause(); } catch { /* ignore */ }
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
    this.onStateChange?.(false);
  }

  toggle() { return this.playing ? this.pause() : this.play(); }

  _loop() {
    if (!this.playing) return;
    const clips = layout(this.project);
    const clip = clips[this._clipIdx];
    if (!clip) { this.pause(); return; }

    const vt = this.video.currentTime;
    if (vt >= clip.out - 0.02 || this.video.ended) {
      const next = clips[this._clipIdx + 1];
      if (!next) {
        this.t = this.duration;
        this.draw();
        this.pause();
        this.onEnd?.();
        return;
      }
      this._clipIdx++;
      this._activate(clips[this._clipIdx].tStart, true);
    } else {
      this.t = clip.tStart + Math.max(0, vt - clip.in);
      this.draw();
      this.onTick?.(this.t);
    }
    this._raf = requestAnimationFrame(() => this._loop());
  }

  /** Composite the current frame. */
  draw() {
    const ctx = this.ctx;
    const W = this.canvas.width;
    const H = this.canvas.height;
    ctx.fillStyle = '#07070d';
    ctx.fillRect(0, 0, W, H);
    if (!this.project) return;

    const clips = layout(this.project);
    const clip = clips[this._clipIdx];
    if (clip && this.video.readyState >= 2) {
      const vw = this.video.videoWidth || 16;
      const vh = this.video.videoHeight || 9;
      let focus = { x: 0.5, y: 0.5 };
      if (this.track && this.playing) {
        focus = this.tracker.update(this.video);
      }
      const r = cropRect(vw, vh, W / H, focus);
      try {
        ctx.drawImage(this.video, r.sx, r.sy, r.sw, r.sh, 0, 0, W, H);
      } catch { /* frame not ready */ }
    }
    drawCaption(ctx, W, H, this.project, this.t);
    if (this.watermark) drawWatermark(ctx, W, H);
  }
}

/**
 * Export the timeline to a video Blob.
 * opts: { resolution: 720|1080|2160, fps, watermark, onProgress, signal }
 */
export async function exportVideo(project, opts = {}) {
  const { resolution = 1080, fps = 30, watermark = false, onProgress, signal } = opts;
  if (typeof MediaRecorder === 'undefined') throw new Error('This browser cannot record video. Try Chrome, Edge, or Safari 16+.');

  const { width, height } = resolutionFor(project.style.aspect, resolution);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const video = document.createElement('video');
  video.muted = false;
  video.playsInline = true;
  video.preload = 'auto';

  const player = new Player(canvas, video);
  player.watermark = watermark;
  player.track = true;
  player.setProject(project);

  const dest = player.createRecordingDestination();
  player.setMonitoring(false); // silent render: user's speakers stay quiet

  const stream = canvas.captureStream(fps);
  if (dest) for (const tr of dest.stream.getAudioTracks()) stream.addTrack(tr);

  const mime = pickMime();
  const rec = new MediaRecorder(stream, {
    ...(mime ? { mimeType: mime } : {}),
    videoBitsPerSecond: bitrateFor(resolution),
    audioBitsPerSecond: 160_000,
  });

  const chunks = [];
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  const stopped = new Promise((res) => { rec.onstop = res; });

  const total = totalDuration(project);
  let lastTick = Date.now();
  player.onTick = (t) => {
    lastTick = Date.now();
    if (onProgress) onProgress(total ? Math.min(1, t / total) : 0);
  };

  const aborted = new Promise((_, rej) => {
    if (signal) signal.addEventListener('abort', () => rej(new Error('Export cancelled')));
  });

  // Watchdog: if the browser blocks playback (autoplay policy) the frame loop would
  // never advance and the recorder would hang forever. Fail loudly instead.
  let rejectStall;
  const stalled = new Promise((_, rej) => { rejectStall = rej; });
  const watchdog = setInterval(() => {
    if (Date.now() - lastTick > 6000) {
      rejectStall(new Error('Playback stalled — click Export again so the browser allows audio playback.'));
    }
  }, 1000);

  rec.start(500);
  const ended = new Promise((res) => { player.onEnd = res; });

  try {
    await Promise.race([player.play().then(() => ended), aborted, stalled]);
  } catch (err) {
    clearInterval(watchdog);
    try { rec.stop(); } catch { /* ignore */ }
    player.pause();
    throw err;
  }
  clearInterval(watchdog);

  player.pause();
  await new Promise((r) => setTimeout(r, 220)); // let the last frame land
  rec.stop();
  await stopped;
  if (onProgress) onProgress(1);

  const type = mime || 'video/webm';
  return { blob: new Blob(chunks, { type }), width, height, mime: type, duration: total };
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
