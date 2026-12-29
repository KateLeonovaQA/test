/**
 * Clip Theory — timeline model
 * A project is an ordered list of clips. Timeline positions are derived, never stored,
 * so reorder / split / merge can never desync.
 */

export const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);

export const ASPECTS = {
  '9:16': { label: 'Vertical 9:16', w: 9, h: 16 },
  '1:1': { label: 'Square 1:1', w: 1, h: 1 },
  '16:9': { label: 'Landscape 16:9', w: 16, h: 9 },
  '4:5': { label: 'Portrait 4:5', w: 4, h: 5 },
};

export function defaultStyle() {
  return {
    aspect: '9:16',
    captionStyleId: 'bold-pop',
    captionEnabled: true,
    captionPosition: 'bottom',
    brand: { primary: '#7c5cff', accent: '#22d3ee', text: '#ffffff', font: 'Inter, system-ui, sans-serif' },
    watermark: false,
  };
}

export function createProject(name = 'Untitled project') {
  return {
    id: uid(),
    name,
    createdAt: Date.now(),
    media: {},      // id -> { id, name, url, duration, width, height, hasAudio }
    clips: [],      // ordered: { id, mediaId, in, out, focus }
    captions: [],   // { id, start, end, text, words? }
    style: defaultStyle(),
  };
}

/** Derived timeline layout: adds tStart / tEnd / duration to each clip. */
export function layout(project) {
  let t = 0;
  const out = [];
  for (const c of project.clips) {
    const d = Math.max(0, (c.out ?? 0) - (c.in ?? 0));
    out.push({ ...c, tStart: t, tEnd: t + d, duration: d });
    t += d;
  }
  return out;
}

export function totalDuration(project) {
  return project.clips.reduce((s, c) => s + Math.max(0, (c.out ?? 0) - (c.in ?? 0)), 0);
}

/** Which laid-out clip contains timeline time t. */
export function clipAt(project, t) {
  const clips = layout(project);
  for (let i = 0; i < clips.length; i++) {
    if (t >= clips[i].tStart - 1e-6 && t < clips[i].tEnd - 1e-6) return { clip: clips[i], index: i, clips };
  }
  return { clip: clips[clips.length - 1] || null, index: clips.length - 1, clips };
}

export function addMedia(project, media) {
  project.media[media.id] = media;
  return media;
}

export function addClip(project, mediaId, { in: tin = 0, out: tout } = {}) {
  const m = project.media[mediaId];
  if (!m) throw new Error('Unknown media ' + mediaId);
  const clip = { id: uid(), mediaId, in: tin, out: tout ?? m.duration, focus: { x: 0.5, y: 0.5 } };
  project.clips.push(clip);
  return clip;
}

export function removeClip(project, clipId) {
  const i = project.clips.findIndex((c) => c.id === clipId);
  if (i >= 0) project.clips.splice(i, 1);
}

export function moveClip(project, from, to) {
  if (from === to || from < 0 || to < 0 || from >= project.clips.length) return;
  const [c] = project.clips.splice(from, 1);
  project.clips.splice(Math.max(0, Math.min(to, project.clips.length)), 0, c);
}

/** Split the clip under timeline time t into two clips. Returns the new clip or null. */
export function splitAt(project, t) {
  const { clip, index } = clipAt(project, t);
  if (!clip) return null;
  const local = clip.in + (t - clip.tStart);
  if (local - clip.in < 0.05 || clip.out - local < 0.05) return null;
  const right = { ...clip, id: uid(), in: local, out: clip.out, focus: { ...clip.focus } };
  project.clips[index].out = local;
  project.clips.splice(index + 1, 0, right);
  return right;
}

export function trimClip(project, clipId, tin, tout) {
  const c = project.clips.find((x) => x.id === clipId);
  if (!c) return;
  const m = project.media[c.mediaId];
  const max = m ? m.duration : Infinity;
  c.in = Math.max(0, Math.min(tin, max - 0.05));
  c.out = Math.max(c.in + 0.05, Math.min(tout, max));
}

/** Merge = concatenate adjacent clips (the "merging" half of the product). */
export function mergeClips(project, ids) {
  const set = new Set(ids);
  const kept = [];
  for (const c of project.clips) {
    if (set.has(c.id) && kept.length && kept[kept.length - 1].mediaId === c.mediaId) {
      const prev = kept[kept.length - 1];
      // only merge if contiguous in source
      if (Math.abs(prev.out - c.in) < 0.08) { prev.out = c.out; continue; }
    }
    kept.push(c);
  }
  project.clips = kept;
}

/** Snapshot for undo/redo — media blobs are excluded (they never change). */
function snapshot(project) {
  return JSON.stringify({ clips: project.clips, captions: project.captions, style: project.style, name: project.name });
}

export class ProjectStore {
  constructor(project = createProject()) {
    this.project = project;
    this._undo = [];
    this._redo = [];
    this._subs = new Set();
  }
  subscribe(fn) { this._subs.add(fn); return () => this._subs.delete(fn); }
  emit() { for (const fn of this._subs) fn(this.project); }
  /** Mutate inside a transaction so it is undoable. */
  commit(mutator) {
    const before = snapshot(this.project);
    const result = mutator(this.project);
    const after = snapshot(this.project);
    if (before !== after) {
      this._undo.push(before);
      if (this._undo.length > 80) this._undo.shift();
      this._redo.length = 0;
      this.emit();
    }
    return result;
  }
  /**
   * Like commit(), but consecutive edits with the same `key` inside 700ms collapse
   * into one undo step. Used for slider drags so trimming does not flood the history.
   */
  commitWith(key, mutator) {
    const before = snapshot(this.project);
    const result = mutator(this.project);
    const after = snapshot(this.project);
    if (before === after) return result;
    const now = Date.now();
    const coalesce = this._lastKey === key && now - this._lastAt < 700 && this._undo.length;
    if (!coalesce) {
      this._undo.push(before);
      if (this._undo.length > 80) this._undo.shift();
    }
    this._redo.length = 0;
    this._lastKey = key;
    this._lastAt = now;
    this.emit();
    return result;
  }
  undo() {
    if (!this._undo.length) return false;
    this._lastKey = null;
    this._redo.push(snapshot(this.project));
    this._restore(this._undo.pop());
    return true;
  }
  redo() {
    if (!this._redo.length) return false;
    this._lastKey = null;
    this._undo.push(snapshot(this.project));
    this._restore(this._redo.pop());
    return true;
  }
  _restore(json) {
    const s = JSON.parse(json);
    this.project.clips = s.clips;
    this.project.captions = s.captions;
    this.project.style = s.style;
    this.project.name = s.name;
    this.emit();
  }
  canUndo() { return this._undo.length > 0; }
  canRedo() { return this._redo.length > 0; }
}

/** Serialise a project for saving (media referenced by name — media files stay local). */
export function serializeProject(project) {
  return JSON.stringify({
    version: 1,
    name: project.name,
    clips: project.clips,
    captions: project.captions,
    style: project.style,
    media: Object.values(project.media).map((m) => ({ id: m.id, name: m.name, duration: m.duration, width: m.width, height: m.height })),
  }, null, 2);
}
