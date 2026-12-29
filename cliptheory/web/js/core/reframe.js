/**
 * Clip Theory — reframe: aspect-ratio crop math + lightweight subject tracking.
 * Tracking uses frame differencing (works for any content, not just faces) with an
 * optional FaceDetector fast path where the browser supports it.
 */

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

/** Compute the source crop rectangle for a target aspect and focus point. */
export function cropRect(srcW, srcH, targetAspect, focus = { x: 0.5, y: 0.5 }) {
  let cw = srcW;
  let ch = srcH;
  if (srcW / srcH > targetAspect) {
    cw = srcH * targetAspect;   // source is wider -> crop sides
  } else {
    ch = srcW / targetAspect;   // source is taller -> crop top/bottom
  }
  const fx = clamp(focus.x ?? 0.5, 0, 1);
  const fy = clamp(focus.y ?? 0.5, 0, 1);
  const cx = clamp(fx * srcW, cw / 2, srcW - cw / 2);
  const cy = clamp(fy * srcH, ch / 2, srcH - ch / 2);
  return { sx: cx - cw / 2, sy: cy - ch / 2, sw: cw, sh: ch };
}

/** aspect string -> numeric */
export function aspectRatio(aspect) {
  switch (aspect) {
    case '16:9': return 16 / 9;
    case '1:1': return 1;
    case '4:5': return 4 / 5;
    default: return 9 / 16;
  }
}

/**
 * Motion-centroid tracker.
 * Downsamples frames to a tiny canvas, diffs consecutive frames, and returns the
 * centroid of motion. Smoothing avoids jitter. Cheap enough to run every frame.
 */
export class MotionTracker {
  constructor(width = 48, height = 27) {
    this.w = width;
    this.h = height;
    this.canvas = document.createElement('canvas');
    this.canvas.width = width;
    this.canvas.height = height;
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
    this.prev = null;
    this.focus = { x: 0.5, y: 0.5 };
    this.smooth = 0.82;
    this.lastUpdate = 0;
  }

  reset() { this.prev = null; this.focus = { x: 0.5, y: 0.5 }; }

  /** Feed a video frame (or any drawable). Returns the smoothed focus point. */
  update(source, now = performance.now()) {
    if (now - this.lastUpdate < 33) return this.focus; // ~30fps cap
    this.lastUpdate = now;
    const { w, h, ctx } = this;
    try {
      ctx.drawImage(source, 0, 0, w, h);
    } catch { return this.focus; }
    const data = ctx.getImageData(0, 0, w, h).data;
    if (!this.prev) { this.prev = data; return this.focus; }

    let sx = 0, sy = 0, sw = 0;
    const prev = this.prev;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        const lum = (data[i] * 0.299 + data[i + 1] * 0.587 + data[i + 2] * 0.114);
        const plum = (prev[i] * 0.299 + prev[i + 1] * 0.587 + prev[i + 2] * 0.114);
        const d = Math.abs(lum - plum);
        if (d > 26) { sx += x * d; sy += y * d; sw += d; }
      }
    }
    this.prev = data;
    if (sw > 800) {
      const nx = sx / sw / w;
      const ny = sy / sw / h;
      const s = this.smooth;
      this.focus = {
        x: clamp(this.focus.x * s + nx * (1 - s), 0.15, 0.85),
        y: clamp(this.focus.y * s + ny * (1 - s), 0.15, 0.85),
      };
    }
    return this.focus;
  }
}

/** Optional face-detection fast path (Chromium behind a flag, some Android). */
export async function detectFaceCenter(video) {
  if (!('FaceDetector' in window)) return null;
  try {
    const det = new window.FaceDetector({ fastMode: true, maxDetectedFaces: 1 });
    const faces = await det.detect(video);
    if (!faces || !faces.length) return null;
    const b = faces[0].boundingBox;
    const vw = video.videoWidth || 1;
    const vh = video.videoHeight || 1;
    return { x: clamp((b.x + b.width / 2) / vw, 0.1, 0.9), y: clamp((b.y + b.height / 2) / vh, 0.1, 0.9) };
  } catch {
    return null;
  }
}
