/**
 * Clip Theory — explainable clip scoring.
 *
 * Competitors ship an opaque "virality score". We do the opposite: every score
 * comes with the reasons behind it, computed on-device from the audio envelope.
 * No network, no model download, no black box.
 */

/** Decode a media file's audio into an AudioBuffer (null if it has no audio). */
export async function decodeAudio(file) {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    const ctx = new AC();
    const buf = await file.arrayBuffer();
    const audio = await ctx.decodeAudioData(buf.slice(0));
    ctx.close();
    return audio;
  } catch {
    return null;
  }
}

/** RMS energy envelope, one value per `hop` seconds. */
export function energyEnvelope(audioBuffer, hop = 0.1) {
  const ch = audioBuffer.numberOfChannels;
  const sr = audioBuffer.sampleRate;
  const len = audioBuffer.length;
  const hopSamples = Math.max(1, Math.round(sr * hop));
  const frames = Math.floor(len / hopSamples);
  const env = new Float32Array(frames);
  // mix channels into one
  const data = new Float32Array(len);
  for (let c = 0; c < ch; c++) {
    const d = audioBuffer.getChannelData(c);
    for (let i = 0; i < len; i++) data[i] += d[i] / ch;
  }
  for (let f = 0; f < frames; f++) {
    const s = f * hopSamples;
    let sum = 0;
    for (let i = 0; i < hopSamples; i++) { const v = data[s + i] || 0; sum += v * v; }
    env[f] = Math.sqrt(sum / hopSamples);
  }
  return { env, hop };
}

function stats(arr) {
  let sum = 0, max = 0;
  for (const v of arr) { sum += v; if (v > max) max = v; }
  const mean = arr.length ? sum / arr.length : 0;
  let vsum = 0;
  for (const v of arr) vsum += (v - mean) ** 2;
  return { mean, max, std: arr.length ? Math.sqrt(vsum / arr.length) : 0 };
}

/**
 * Score a time window and explain it.
 * Returns { score: 0-100, reasons: [{ label, detail, weight }] }
 */
export function scoreWindow(envInfo, start, end, sweet = [18, 62]) {
  const { env, hop } = envInfo;
  const i0 = Math.max(0, Math.floor(start / hop));
  const i1 = Math.min(env.length, Math.ceil(end / hop));
  const slice = env.slice(i0, i1);
  if (slice.length < 4) return { score: 0, reasons: [] };

  const s = stats(slice);
  const peak = s.max || 1e-6;

  // speech presence: frames above 18% of the window peak
  let speechFrames = 0;
  let peaks = 0;
  for (let i = 0; i < slice.length; i++) {
    if (slice[i] > peak * 0.18) speechFrames++;
    if (i > 0 && i < slice.length - 1 && slice[i] > slice[i - 1] && slice[i] > slice[i + 1] && slice[i] > peak * 0.55) peaks++;
  }
  const speechRatio = speechFrames / slice.length;
  const dynamics = Math.min(1, s.std / (s.mean || 1e-6));       // variation = engagement
  const loudness = Math.min(1, s.mean / 0.18);                    // normalised loudness
  const peakRate = Math.min(1, peaks / Math.max(1, slice.length / 12)); // emphasis bursts
  const duration = end - start;
  const [lo, hi] = sweet;
  const lengthFit = duration >= lo - 0.5 && duration <= hi + 0.5 ? 1 : duration < lo ? 0.55 : 0.7;

  const parts = [
    { label: 'Speech density', detail: `${Math.round(speechRatio * 100)}% of the window is active speech`, weight: 0.30, value: speechRatio },
    { label: 'Vocal dynamics', detail: `energy variation ${(dynamics * 100).toFixed(0)}% — variation keeps attention`, weight: 0.22, value: dynamics },
    { label: 'Loudness', detail: `average level ${(loudness * 100).toFixed(0)}% of reference`, weight: 0.16, value: loudness },
    { label: 'Emphasis peaks', detail: `${peaks} emphasis bursts detected`, weight: 0.16, value: peakRate },
    { label: 'Clip length', detail: `${duration.toFixed(0)}s — ${lengthFit === 1 ? `in the sweet spot (${lo.toFixed(0)}–${hi.toFixed(0)}s)` : duration < lo ? 'a little short' : 'on the long side'}`, weight: 0.16, value: lengthFit },
  ];

  const score = Math.round(parts.reduce((a, p) => a + p.weight * p.value, 0) * 100);
  return {
    score,
    reasons: parts.map((p) => ({ label: p.label, detail: p.detail, weight: p.weight, contribution: Math.round(p.weight * p.value * 100) })),
  };
}

/**
 * Find the best non-overlapping moments in a media file.
 * Returns candidates sorted by score with full explanations.
 */
export function findMoments(envInfo, { duration, count = 5, minLen = 18, maxLen = 60 } = {}) {
  const total = duration || envInfo.env.length * envInfo.hop;
  if (!total || total < 2) return [];

  // Short media still deserves suggestions: scale the window down instead of
  // returning nothing (a 10s clip used to produce zero moments).
  const lo = Math.min(minLen, Math.max(3, total * 0.5));
  const hi = Math.min(maxLen, Math.max(lo, total * 0.9));

  const candidates = [];
  const step = Math.max(1, lo * 0.5);
  for (let start = 0; start < total - lo + 1e-6; start += step) {
    for (const len of [lo, Math.round((lo + hi) / 2), hi]) {
      const end = Math.min(total, start + len);
      if (end - start < lo - 1e-6) continue;
      const { score, reasons } = scoreWindow(envInfo, start, end, [lo, hi]);
      candidates.push({ start, end, score, reasons });
    }
  }
  candidates.sort((a, b) => b.score - a.score);
  // greedy non-overlap
  const picked = [];
  for (const c of candidates) {
    if (picked.length >= count) break;
    if (picked.every((p) => c.end <= p.start + 1 || c.start >= p.end - 1)) picked.push(c);
  }
  return picked.sort((a, b) => a.start - b.start);
}
