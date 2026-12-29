/**
 * Clip Theory — captions: SRT / VTT parsing, word-level timing, canvas rendering.
 */

import { getCaptionStyle } from './presets.js';
import { uid } from './timeline.js';

function tcToSeconds(tc) {
  const s = tc.trim().replace(',', '.');
  const parts = s.split(':').map(Number);
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return parts[0] || 0;
}

function secondsToTc(sec) {
  const ms = Math.round((sec % 1) * 1000);
  const s = Math.floor(sec) % 60;
  const m = Math.floor(sec / 60) % 60;
  const h = Math.floor(sec / 3600);
  const p = (n, w = 2) => String(n).padStart(w, '0');
  return `${p(h)}:${p(m)}:${p(s)},${p(ms, 3)}`;
}

/** Distribute word timings evenly across a cue. */
export function timeWords(text, start, end) {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const span = Math.max(0.05, end - start);
  const weights = words.map((w) => Math.max(1, w.replace(/[^\w]/g, '').length));
  const total = weights.reduce((a, b) => a + b, 0);
  let t = start;
  return words.map((w, i) => {
    const d = (weights[i] / total) * span;
    const out = { text: w, start: t, end: t + d };
    t += d;
    return out;
  });
}

/** Parse SRT or WebVTT into cue objects. */
export function parseCaptions(text) {
  const src = (text || '').replace(/\r/g, '').trim();
  if (!src) return [];
  const blocks = src.split(/\n{2,}/);
  const cues = [];
  for (const block of blocks) {
    const lines = block.split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) continue;
    const timeLineIdx = lines.findIndex((l) => l.includes('-->'));
    if (timeLineIdx === -1) continue;
    const [a, b] = lines[timeLineIdx].split('-->');
    const start = tcToSeconds(a);
    const end = tcToSeconds((b || '').split(' ')[0]);
    const body = lines.slice(timeLineIdx + 1).join(' ').replace(/<[^>]+>/g, '').trim();
    if (!body) continue;
    cues.push({ id: uid(), start, end: Math.max(end, start + 0.2), text: body, words: timeWords(body, start, Math.max(end, start + 0.2)) });
  }
  cues.sort((x, y) => x.start - y.start);
  return cues;
}

export function toSRT(captions) {
  return captions
    .slice()
    .sort((a, b) => a.start - b.start)
    .map((c, i) => `${i + 1}\n${secondsToTc(c.start)} --> ${secondsToTc(c.end)}\n${c.text}\n`)
    .join('\n');
}

export function activeCaption(captions, t) {
  for (const c of captions) if (t >= c.start && t < c.end) return c;
  return null;
}

/** Wrap words into lines that fit maxWidth at the given font. */
function wrapWords(ctx, words, maxWidth) {
  const lines = [];
  let line = [];
  let width = 0;
  const space = ctx.measureText(' ').width;
  for (const w of words) {
    const ww = ctx.measureText(w.text).width;
    if (line.length && width + space + ww > maxWidth) {
      lines.push(line);
      line = [];
      width = 0;
    }
    width += (line.length ? space : 0) + ww;
    line.push(w);
  }
  if (line.length) lines.push(line);
  return lines;
}

/** '#rrggbb' -> 'rgba(r,g,b,a)' (falls back to the input on anything unexpected). */
function hexA(hex, alpha) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return hex;
  const n = parseInt(m[1], 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`;
}

/** Pick black or white text for a given background colour. */
function textOn(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return '#ffffff';
  const n = parseInt(m[1], 16);
  const lum = (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  return lum > 0.62 ? '#0b0b12' : '#ffffff';
}

/**
 * Draw the active caption on a canvas.
 * ctx is a 2D context of size W x H.
 * Brand colours from project.style.brand override the style's highlight, pill
 * tint and text colour, so one brand kit restyles every caption preset.
 */
export function drawCaption(ctx, W, H, project, t) {
  if (!project.style.captionEnabled) return;
  const cap = activeCaption(project.captions, t);
  if (!cap) return;
  const st = getCaptionStyle(project.style.captionStyleId);
  const brand = project.style.brand || {};
  const highlight = brand.primary || st.highlight;
  const pillColor = brand.accent || '#22d3ee';
  const textColor = brand.text || st.color;
  const highlightText = brand.primary ? textOn(brand.primary) : st.highlightText;

  const size = Math.round(H * st.size);
  const lineH = Math.round(size * 1.18);
  ctx.save();
  ctx.font = `${st.weight} ${size}px ${st.font}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const maxWidth = W * 0.84;
  const words = (cap.words && cap.words.length ? cap.words : timeWords(cap.text, cap.start, cap.end))
    .map((w) => ({ ...w, text: st.uppercase ? w.text.toUpperCase() : w.text }));

  let lines = wrapWords(ctx, words, maxWidth);
  if (lines.length > st.lines) lines = lines.slice(lines.length - st.lines);

  const blockH = lines.length * lineH;
  const margin = H * 0.10;
  const pos = project.style.captionPosition || 'bottom';
  let y = pos === 'top' ? margin + lineH / 2 : H - margin - blockH + lineH / 2;

  for (const line of lines) {
    const lineWidth = line.reduce((s, w) => s + ctx.measureText(w.text).width, 0) + ctx.measureText(' ').width * (line.length - 1);
    let x = W / 2 - lineWidth / 2;

    if (st.pill) {
      ctx.save();
      ctx.fillStyle = 'rgba(8,8,14,0.55)';
      const padX = size * 0.5;
      const padY = size * 0.28;
      roundRect(ctx, x - padX, y - lineH / 2 - padY * 0.2, lineWidth + padX * 2, lineH + padY, size * 0.3);
      ctx.fill();
      ctx.fillStyle = hexA(pillColor, 0.22);
      ctx.fill();
      ctx.restore();
    }

    for (const w of line) {
      const ww = ctx.measureText(w.text).width;
      const isActive = t >= w.start && t < w.end;
      if (isActive && st.highlight) {
        ctx.save();
        ctx.fillStyle = highlight;
        roundRect(ctx, x - size * 0.10, y - size * 0.62, ww + size * 0.20, size * 1.24, size * 0.22);
        ctx.fill();
        ctx.restore();
      }
      ctx.lineWidth = Math.max(2, size * st.strokeWidth);
      ctx.strokeStyle = st.stroke;
      ctx.lineJoin = 'round';
      ctx.strokeText(w.text, x + ww / 2, y);
      ctx.fillStyle = isActive && st.highlight ? highlightText : textColor;
      ctx.fillText(w.text, x + ww / 2, y);
      x += ww + ctx.measureText(' ').width;
    }
    y += lineH;
  }
  ctx.restore();
}

export function roundRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}
