/**
 * Clip Theory — publishing.
 *
 * Two paths, both free to run:
 *  1. Native share sheet (mobile / desktop): hands the file to the OS so the user
 *     picks TikTok, Instagram, Facebook, YouTube, X or LinkedIn with the app already
 *     installed. No API keys, no server, no per-post cost.
 *  2. Uploader deep link: opens the platform's own upload page with the file ready.
 *
 * A real OAuth posting integration is a server-side concern (keys, tokens, review).
 * The hook is here: `registerPublisher(id, fn)` lets a hosted publisher be added
 * later without touching the UI.
 */

import { PLATFORMS, getPlatform } from './presets.js';

const PUBLISHERS = new Map();
export function registerPublisher(id, fn) { PUBLISHERS.set(id, fn); }

export const UPLOAD_URLS = {
  tiktok: 'https://www.tiktok.com/upload',
  reels: 'https://www.instagram.com/',
  facebook: 'https://www.facebook.com/reels/create',
  shorts: 'https://studio.youtube.com/',
  x: 'https://x.com/compose/post',
  linkedin: 'https://www.linkedin.com/feed/',
};

export function canShareFiles() {
  return typeof navigator !== 'undefined' && !!navigator.canShare;
}

/**
 * Capacitor shell: write the clip to the app cache and hand the file:// URI to the
 * OS share sheet. WKWebView does not implement navigator.share with files, so this
 * is the path that actually works inside the iOS/Android builds.
 * Returns null when not running natively (or when the plugins are missing), so the
 * caller falls through to the web paths.
 */
async function nativeShare(file, caption) {
  const cap = globalThis.Capacitor;
  if (!cap || typeof cap.isNativePlatform !== 'function' || !cap.isNativePlatform()) return null;
  const Share = cap.Plugins?.Share;
  const Filesystem = cap.Plugins?.Filesystem;
  if (!Share || !Filesystem) return null;

  try {
    const buf = new Uint8Array(await file.arrayBuffer());
    let bin = '';
    for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    const data = btoa(bin);

    const { uri } = await Filesystem.writeFile({
      path: file.name || 'clip-theory.webm',
      data,
      directory: 'CACHE',
      recursive: true,
    });
    await Share.share({
      title: caption ? caption.slice(0, 80) : 'Clip Theory clip',
      text: caption || '',
      files: [uri],
      dialogTitle: 'Share clip',
    });
    return { ok: true, via: 'capacitor-share' };
  } catch (err) {
    if (err && /cancel/i.test(err.message || '')) return { ok: false, via: 'capacitor-share', reason: 'cancelled' };
    return null;
  }
}

/** Hand a file to the OS share sheet (mobile-first, works on desktop Chrome too). */
export async function shareToPlatform(file, platformId, caption = '') {
  const platform = getPlatform(platformId);
  if (PUBLISHERS.has(platformId)) return PUBLISHERS.get(platformId)(file, caption, platform);

  const native = await nativeShare(file, caption);
  if (native) return native;

  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try {
      await navigator.share({
        files: [file],
        title: caption ? caption.slice(0, 80) : 'Clip Theory clip',
        text: caption ? caption.slice(0, platform.captionLimit) : '',
      });
      return { ok: true, via: 'share-sheet' };
    } catch (err) {
      if (err && err.name === 'AbortError') return { ok: false, via: 'share-sheet', reason: 'cancelled' };
    }
  }
  return { ok: false, via: 'none', reason: 'share-unavailable' };
}

/** Open the platform's upload page in a new tab. */
export function openUploader(platformId) {
  const url = UPLOAD_URLS[platformId];
  if (!url) return false;
  window.open(url, '_blank', 'noopener,noreferrer');
  return true;
}

/** Validate a clip against a platform's real constraints before export. */
export function validateForPlatform(duration, caption, platformId) {
  const p = getPlatform(platformId);
  const issues = [];
  if (duration > p.maxDuration) {
    issues.push(`Too long for ${p.name}: ${Math.round(duration)}s (max ${p.maxDuration}s)`);
  }
  if (caption && caption.length > p.captionLimit) {
    issues.push(`Caption is ${caption.length} chars — ${p.name} allows ${p.captionLimit}`);
  }
  return { ok: issues.length === 0, issues, platform: p };
}

/** Build a default caption + hashtag line for a platform. */
export function suggestCaption(text, platformId) {
  const p = getPlatform(platformId);
  const base = (text || '').trim();
  const tags = platformId === 'linkedin' ? '#content #video' : '#shorts #reels #fyp';
  const out = `${base}${base ? ' ' : ''}${tags}`;
  return out.slice(0, p.captionLimit);
}

export { PLATFORMS };
