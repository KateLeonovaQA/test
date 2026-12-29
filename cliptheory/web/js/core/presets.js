/**
 * Clip Theory — presets: publish targets, caption styles, export recipes.
 * Every preset carries the platform's real constraints so exports are correct by default.
 */

export const PLATFORMS = [
  {
    id: 'tiktok', name: 'TikTok', aspect: '9:16', maxDuration: 600,
    captionLimit: 2200, color: '#25f4ee',
    note: 'Vertical, hook in first 2s, captions on.',
  },
  {
    id: 'reels', name: 'Instagram Reels', aspect: '9:16', maxDuration: 180,
    captionLimit: 2200, color: '#e1306c',
    note: 'Vertical 9:16, up to 3 min, cover frame matters.',
  },
  {
    id: 'facebook', name: 'Facebook Reels', aspect: '9:16', maxDuration: 90,
    captionLimit: 2200, color: '#1877f2',
    note: 'Vertical, 90s sweet spot, sound-off viewers.',
  },
  {
    id: 'shorts', name: 'YouTube Shorts', aspect: '9:16', maxDuration: 180,
    captionLimit: 100, color: '#ff0033',
    note: 'Vertical, title is the caption (100 chars max).',
  },
  {
    id: 'x', name: 'X', aspect: '1:1', maxDuration: 140,
    captionLimit: 280, color: '#e7e9ea',
    note: 'Square crops best in feed; 2:20 max.',
  },
  {
    id: 'linkedin', name: 'LinkedIn', aspect: '1:1', maxDuration: 600,
    captionLimit: 3000, color: '#0a66c2',
    note: 'Square or vertical; captions required for sound-off.',
  },
];

export const CAPTION_STYLES = [
  {
    id: 'bold-pop', name: 'Bold Pop',
    font: 'Inter, system-ui, sans-serif', weight: 900, size: 0.062,
    color: '#ffffff', stroke: '#000000', strokeWidth: 0.012,
    highlight: '#7c5cff', highlightText: '#ffffff', uppercase: true, lines: 3, pill: false,
  },
  {
    id: 'clean-white', name: 'Clean White',
    font: 'Inter, system-ui, sans-serif', weight: 700, size: 0.052,
    color: '#ffffff', stroke: '#000000', strokeWidth: 0.006,
    highlight: null, highlightText: '#ffffff', uppercase: false, lines: 3, pill: true,
  },
  {
    id: 'karaoke', name: 'Karaoke',
    font: 'Inter, system-ui, sans-serif', weight: 800, size: 0.058,
    color: '#ffffff', stroke: '#000000', strokeWidth: 0.010,
    highlight: '#22d3ee', highlightText: '#04121a', uppercase: true, lines: 2, pill: true,
  },
  {
    id: 'editorial', name: 'Editorial',
    font: 'Georgia, serif', weight: 700, size: 0.050,
    color: '#f8fafc', stroke: '#0b0b12', strokeWidth: 0.008,
    highlight: '#facc15', highlightText: '#0b0b12', uppercase: false, lines: 3, pill: false,
  },
];

export function getCaptionStyle(id) {
  return CAPTION_STYLES.find((s) => s.id === id) || CAPTION_STYLES[0];
}

export function getPlatform(id) {
  return PLATFORMS.find((p) => p.id === id) || PLATFORMS[0];
}

/** Resolution ladder. `short` = the short edge in pixels. */
export const RESOLUTIONS = [
  { id: 720, label: '720p', short: 720, minPlan: 'free' },
  { id: 1080, label: '1080p', short: 1080, minPlan: 'creator' },
  { id: 2160, label: '4K', short: 2160, minPlan: 'studio' },
];

export function resolutionFor(aspect, short) {
  const a = aspect === '16:9' ? [16, 9] : aspect === '1:1' ? [1, 1] : aspect === '4:5' ? [4, 5] : [9, 16];
  const [aw, ah] = a;
  if (aw >= ah) return { width: Math.round(short * (aw / ah)), height: short };
  return { width: short, height: Math.round(short * (ah / aw)) };
}

/** Reusable edit recipes — a saved combination of style + aspect + caption style + resolution. */
export const RECIPE_KEY = 'cliptheory.recipes.v1';

export function loadRecipes() {
  try { return JSON.parse(localStorage.getItem(RECIPE_KEY) || '[]'); } catch { return []; }
}

export function saveRecipe(recipe) {
  const all = loadRecipes();
  const next = { ...recipe, id: recipe.id || 'r' + Date.now().toString(36) };
  const i = all.findIndex((r) => r.id === next.id);
  if (i >= 0) all[i] = next; else all.push(next);
  localStorage.setItem(RECIPE_KEY, JSON.stringify(all));
  return next;
}

export function deleteRecipe(id) {
  localStorage.setItem(RECIPE_KEY, JSON.stringify(loadRecipes().filter((r) => r.id !== id)));
}
