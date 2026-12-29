/**
 * Clip Theory — editor controller.
 *
 * Owns the ProjectStore, the preview Player, and every control in the editor:
 * media bin, transport, timeline, the five inspector tabs, export and the paywall
 * gates. All rendering is local; the only network call in the whole app is a
 * platform upload page the user opens themselves.
 */

import * as TL from './core/timeline.js';
import {
  PLATFORMS, CAPTION_STYLES, getPlatform, resolutionFor,
  loadRecipes, saveRecipe, deleteRecipe,
} from './core/presets.js';
import { parseCaptions, toSRT, timeWords } from './core/captions.js';
import { decodeAudio, energyEnvelope, findMoments } from './core/scoring.js';
import { Player, exportVideo, downloadBlob } from './core/engine.js';
import { shareToPlatform, openUploader, validateForPlatform, canShareFiles } from './core/publish.js';
import { $, $$, ent, toast, openPaywall, refreshPlanUI, go, fmtTime, esc, openModal, closeModal } from './ui.js';

const PLACEHOLDER = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='88' height='60'%3E%3Crect width='88' height='60' fill='%2315151f'/%3E%3C/svg%3E";

let store = null;
let player = null;
let canvas = null;
let video = null;

let selectedClipId = null;
let tab = 'clip';
let chosenRes = 720;
let exportBlob = null;
let exportMeta = null;
let exporting = false;
let abortCtl = null;
let moments = [];
let momentsMediaId = null;
let analyzing = false;
let seekTimer = null;

// ------------------------------------------------------------------ boot

export function initEditor() {
  canvas = $('#preview');
  video = $('#playerVideo');

  store = new TL.ProjectStore(TL.createProject('Untitled project'));
  player = new Player(canvas, video);
  player.onTick = onTick;
  player.onStateChange = onPlayState;
  player.onEnd = () => onTick(player.duration);
  player.setProject(store.project);
  store.subscribe(() => render());

  sizeCanvas();
  bindEditor();
  bindDropzone();
  bindKeyboard();
  render();
}

// ------------------------------------------------------------------ helpers

function selectedClip() {
  return store.project.clips.find((c) => c.id === selectedClipId) || null;
}

function currentMedia() {
  const c = selectedClip();
  if (c) return store.project.media[c.mediaId] || null;
  const all = Object.values(store.project.media);
  return all[0] || null;
}

function sizeCanvas() {
  const { width, height } = resolutionFor(store.project.style.aspect, 540);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
}

function clampRes() {
  const max = ent.plan.limits.maxResolution;
  if (chosenRes > max) chosenRes = max;
}

function seekToClip() {
  const c = selectedClip();
  if (!c) return;
  const laid = TL.layout(store.project).find((x) => x.id === c.id);
  if (laid) player.seek(laid.tStart);
}

function scheduleSeek() {
  clearTimeout(seekTimer);
  seekTimer = setTimeout(() => {
    player.seek(Math.min(player.t, player.duration));
  }, 90);
}

// ------------------------------------------------------------------ media in

export async function loadFiles(fileList) {
  const files = Array.from(fileList || []).filter(
    (f) => f.type.startsWith('video/') || /\.(mp4|m4v|mov|webm|mkv|avi)$/i.test(f.name),
  );
  if (!files.length) {
    toast("That doesn't look like a video file.", 'bad');
    return;
  }
  go('editor');

  for (const file of files) {
    try {
      const url = URL.createObjectURL(file);
      const meta = await probe(url);
      if (!meta.duration || !isFinite(meta.duration)) {
        toast(`Couldn't read ${file.name} — try MP4 or WebM.`, 'bad');
        continue;
      }
      const media = {
        id: TL.uid(), name: file.name, url, file,
        duration: meta.duration, width: meta.width, height: meta.height, thumb: null,
      };
      TL.addMedia(store.project, media);

      let clipId = null;
      store.commit((p) => { clipId = TL.addClip(p, media.id).id; });
      selectedClipId = clipId;

      makeThumb(media);
      toast(`Added ${file.name} · ${fmtTime(media.duration)}`, 'good');
    } catch (err) {
      toast(`Couldn't load ${file.name}: ${err.message}`, 'bad');
    }
  }

  clampRes();
  render();
  seekToClip();
}

function probe(url) {
  return new Promise((resolve, reject) => {
    const v = document.createElement('video');
    v.preload = 'metadata';
    v.muted = true;
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      const dur = isFinite(v.duration) ? v.duration : 0;
      resolve({ duration: dur, width: v.videoWidth || 0, height: v.videoHeight || 0 });
    };
    v.onloadedmetadata = () => {
      if (isFinite(v.duration)) { done(); return; }
      // Some WebM files report Infinity until seeked to the end.
      v.currentTime = 1e6;
      v.ontimeupdate = () => { v.ontimeupdate = null; done(); };
      setTimeout(done, 1500);
    };
    v.onerror = () => reject(new Error('unsupported format'));
    v.src = url;
    setTimeout(() => { if (!settled) reject(new Error('timed out reading metadata')); }, 9000);
  });
}

async function makeThumb(media) {
  try {
    const v = document.createElement('video');
    v.preload = 'auto';
    v.muted = true;
    v.src = media.url;
    await new Promise((res) => {
      v.onloadeddata = res;
      v.onerror = res;
      setTimeout(res, 3000);
    });
    v.currentTime = Math.min(1, (media.duration || 2) / 3);
    await new Promise((res) => { v.onseeked = res; setTimeout(res, 1500); });

    const c = document.createElement('canvas');
    c.width = 88; c.height = 60;
    const ctx = c.getContext('2d');
    const ar = c.width / c.height;
    let sw = v.videoWidth || 16;
    let sh = v.videoHeight || 9;
    let sx = 0, sy = 0;
    if (sw / sh > ar) { const nw = sh * ar; sx = (sw - nw) / 2; sw = nw; }
    else { const nh = sw / ar; sy = (sh - nh) / 2; sh = nh; }
    ctx.drawImage(v, sx, sy, sw, sh, 0, 0, c.width, c.height);
    media.thumb = c.toDataURL('image/jpeg', 0.72);
    renderBin();
  } catch { /* placeholder stays */ }
}

// ------------------------------------------------------------------ render

function render() {
  sizeCanvas();
  renderBin();
  renderTimeline();
  renderInspector();
  renderTransport();
  player.draw();
  refreshPlanUI();
}

function renderBin() {
  const media = Object.values(store.project.media);
  $('#mediaCount').textContent = String(media.length);
  const list = $('#binList');
  if (!media.length) {
    list.innerHTML = '<p class="tiny">No media yet. Add a video to get started.</p>';
    return;
  }
  const active = selectedClip()?.mediaId || null;
  list.innerHTML = media.map((m) => `
    <div class="bin-item${m.id === active ? ' active' : ''}" data-id="${m.id}" title="Click to add to the timeline">
      <img class="bin-thumb" src="${m.thumb || PLACEHOLDER}" alt="">
      <div class="bin-meta">
        <div class="bin-name">${esc(m.name)}</div>
        <div class="bin-dur">${fmtTime(m.duration)} · ${m.width || '?'}×${m.height || '?'}</div>
      </div>
    </div>`).join('');
  $$('#binList .bin-item').forEach((el) => el.addEventListener('click', () => addClipFromMedia(el.dataset.id)));
}

function renderTimeline() {
  const laid = TL.layout(store.project);
  const tl = $('#timeline');
  const total = TL.totalDuration(store.project);
  $('#tlMeta').textContent = laid.length ? `${laid.length} clip${laid.length > 1 ? 's' : ''} · ${fmtTime(total)}` : '';

  if (!laid.length) {
    tl.innerHTML = '<div class="tl-empty">Your timeline is empty — click a media item on the left to add it.</div>';
    return;
  }
  tl.innerHTML = laid.map((c, i) => {
    const m = store.project.media[c.mediaId];
    const w = Math.max(96, Math.min(280, c.duration * 9));
    return `<div class="tl-clip${c.id === selectedClipId ? ' selected' : ''}" draggable="true" data-id="${c.id}" data-i="${i}" style="width:${w}px">
      <span class="tl-idx">${i + 1}</span>
      <span class="tl-name">${esc(m ? m.name : 'clip')}</span>
      <span class="tl-dur">${c.duration.toFixed(1)}s</span>
    </div>`;
  }).join('');

  $$('#timeline .tl-clip').forEach((el) => {
    el.addEventListener('click', () => {
      selectedClipId = el.dataset.id;
      seekToClip();
      render();
    });
    el.addEventListener('dragstart', (e) => {
      e.dataTransfer.setData('text/plain', el.dataset.i);
      e.dataTransfer.effectAllowed = 'move';
      el.classList.add('dragging');
    });
    el.addEventListener('dragend', () => el.classList.remove('dragging'));
    el.addEventListener('dragover', (e) => e.preventDefault());
    el.addEventListener('drop', (e) => {
      e.preventDefault();
      const from = Number(e.dataTransfer.getData('text/plain'));
      const to = Number(el.dataset.i);
      if (!Number.isFinite(from) || from === to) return;
      store.commit((p) => TL.moveClip(p, from, to));
      render();
    });
  });
}

function renderInspector() {
  renderClipPane();
  renderStylePane();
  renderCaptionsPane();
  renderMomentsPane();
  renderExportPane();
}

function renderClipPane() {
  const c = selectedClip();
  const empty = $('#clipEmpty');
  const ctrl = $('#clipControls');
  if (!c) {
    empty.classList.remove('hidden');
    ctrl.classList.add('hidden');
    return;
  }
  empty.classList.add('hidden');
  ctrl.classList.remove('hidden');

  const m = store.project.media[c.mediaId];
  const max = m ? m.duration : 1;
  $('#clipName').textContent = m ? m.name : '—';

  const inEl = $('#clipIn');
  const outEl = $('#clipOut');
  inEl.max = max; outEl.max = max;
  inEl.value = c.in; outEl.value = c.out;

  $('#inVal').textContent = c.in.toFixed(2) + 's';
  $('#outVal').textContent = c.out.toFixed(2) + 's';
  $('#clipDur').textContent = (c.out - c.in).toFixed(2) + 's';
  const cap = ent.plan.limits.maxClipSeconds;
  $('#clipLimit').textContent = cap === Infinity ? '' : `free cap ${cap}s`;
  $('#focusX').value = c.focus?.x ?? 0.5;
  $('#focusY').value = c.focus?.y ?? 0.5;
}

function renderStylePane() {
  const s = store.project.style;
  $$('#segAspect button').forEach((b) => b.classList.toggle('active', b.dataset.aspect === s.aspect));
  $('#selCaptionStyle').value = s.captionStyleId;
  $$('#segCapPos button').forEach((b) => b.classList.toggle('active', b.dataset.pos === s.captionPosition));
  $('#chkCaptions').checked = !!s.captionEnabled;
  $('#colPrimary').value = s.brand.primary;
  $('#colAccent').value = s.brand.accent;
  $('#colText').value = s.brand.text;
  renderRecipes();
}

function renderRecipes() {
  const recipes = loadRecipes();
  const sel = $('#selRecipe');
  const cur = sel.value;
  sel.innerHTML = '<option value="">No recipe</option>' + recipes.map((r) => `<option value="${r.id}">${esc(r.name)}</option>`).join('');
  if (recipes.some((r) => r.id === cur)) sel.value = cur;
  const lim = ent.plan.limits.recipes;
  $('#recipeHint').textContent = lim === Infinity
    ? `${recipes.length} saved recipe${recipes.length === 1 ? '' : 's'}`
    : `${recipes.length} of ${lim} recipes used on the free plan`;
}

function renderCaptionsPane() {
  const caps = store.project.captions;
  const total = TL.totalDuration(store.project);
  $('#capCount').textContent = caps.length
    ? `${caps.length} cue${caps.length === 1 ? '' : 's'} · ${fmtTime(total)} of timeline`
    : 'No captions yet.';
}

function renderMomentsPane() {
  const list = $('#momentsList');
  const btn = $('#btnAnalyze');
  if (analyzing) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span> Listening to the audio track…';
    list.innerHTML = '';
    return;
  }
  btn.disabled = false;
  btn.textContent = 'Analyze audio';

  if (!moments.length) {
    list.innerHTML = '<p class="tiny">No analysis yet. Add a video, then hit Analyze.</p>';
    return;
  }
  list.innerHTML = moments.map((m, i) => `
    <div class="moment" data-i="${i}">
      <div class="moment-top">
        <span class="moment-score">${m.score}</span>
        <span class="moment-time">${fmtTime(m.start)} – ${fmtTime(m.end)}</span>
      </div>
      ${m.reasons.slice(0, 3).map((r) => `<div class="reason"><b>${esc(r.label)}:</b> ${esc(r.detail)}</div>`).join('')}
      <div class="tiny" style="margin-top:7px;color:var(--accent-2)">＋ Add as clip</div>
    </div>`).join('');
  $$('#momentsList .moment').forEach((el) => el.addEventListener('click', () => addMoment(moments[Number(el.dataset.i)])));
}

function renderExportPane() {
  const plat = getPlatform($('#selPlatform').value || 'tiktok');
  $('#platformNote').textContent = plat.note;

  const total = TL.totalDuration(store.project);
  const caption = $('#expCaption').value;
  const issues = validateForPlatform(total, caption, plat.id).issues;
  const capNote = $('#capLimitNote');
  capNote.textContent = `${caption.length}/${plat.captionLimit} characters` + (issues.length ? ` · ${issues[0]}` : '');
  capNote.style.color = issues.length ? 'var(--warn)' : '';

  const maxRes = ent.plan.limits.maxResolution;
  $$('#segRes button').forEach((b) => {
    const r = Number(b.dataset.res);
    const locked = r > maxRes;
    b.classList.toggle('active', r === chosenRes);
    b.disabled = locked;
    b.innerHTML = (r === 2160 ? '4K' : r + 'p') + (locked ? ' 🔒' : '');
  });
  $('#resHint').textContent = maxRes >= 2160
    ? '4K available on your plan.'
    : `Your plan exports up to ${maxRes}p — ${maxRes === 720 ? 'Creator' : 'Studio'} unlocks more.`;

  const wm = ent.plan.limits.watermark;
  $('#exportSummary').textContent = `${plat.aspect} · ${chosenRes}p · ${fmtTime(total)}${wm ? ' · watermark' : ''}`;

  const btn = $('#btnExport');
  if (exporting) btn.textContent = 'Cancel export';
  else btn.textContent = 'Export clip';

  const allBtn = $('#btnExportAll');
  if (allBtn) allBtn.innerHTML = `Export for all 6 platforms ${ent.plan.limits.allPlatforms ? '' : '<span class="lock">Paid</span>'}`;
}

function renderTransport() {
  const dur = player ? player.duration : 0;
  $('#tcTotal').textContent = fmtTime(dur);
  $('#tcNow').textContent = fmtTime(player ? player.t : 0);
  $('#scrubFill').style.width = dur ? Math.min(100, (player.t / dur) * 100) + '%' : '0%';
  $('#btnPlay').textContent = player && player.playing ? '❚❚' : '▶';
}

function onTick(t) {
  const dur = player.duration;
  $('#tcNow').textContent = fmtTime(t);
  $('#scrubFill').style.width = dur ? Math.min(100, (t / dur) * 100) + '%' : '0%';
}

function onPlayState(playing) {
  $('#btnPlay').textContent = playing ? '❚❚' : '▶';
}

// ------------------------------------------------------------------ timeline actions

function addClipFromMedia(mediaId) {
  let clipId = null;
  store.commit((p) => { clipId = TL.addClip(p, mediaId).id; });
  selectedClipId = clipId;
  render();
  seekToClip();
}

function addMoment(m) {
  const media = store.project.media[momentsMediaId] || currentMedia();
  if (!media) return;
  store.commit((p) => {
    const clip = TL.addClip(p, media.id, { in: m.start, out: m.end });
    selectedClipId = clip.id;
  });
  render();
  seekToClip();
  toast(`Added moment ${fmtTime(m.start)}–${fmtTime(m.end)} (score ${m.score})`, 'good');
}

function splitAtPlayhead() {
  if (!store.project.clips.length) return;
  const right = store.commit((p) => TL.splitAt(p, player.t));
  if (!right) {
    toast('Move the playhead inside a clip to split it.', 'bad');
    return;
  }
  selectedClipId = right.id;
  render();
  toast('Split at ' + fmtTime(player.t));
}

function deleteSelected() {
  if (!selectedClipId) return;
  const id = selectedClipId;
  store.commit((p) => TL.removeClip(p, id));
  selectedClipId = null;
  render();
  scheduleSeek();
}

function duplicateClip() {
  const c = selectedClip();
  if (!c) return;
  store.commit((p) => {
    const i = p.clips.findIndex((x) => x.id === c.id);
    const copy = { ...c, id: TL.uid(), focus: { ...c.focus } };
    p.clips.splice(i + 1, 0, copy);
    selectedClipId = copy.id;
  });
  render();
}

function mergeWithNext() {
  const c = selectedClip();
  if (!c) return;
  const i = store.project.clips.findIndex((x) => x.id === c.id);
  const next = store.project.clips[i + 1];
  if (!next) { toast('No clip after this one.', 'bad'); return; }
  if (next.mediaId !== c.mediaId) { toast('Clips must come from the same file to merge.', 'bad'); return; }
  const before = store.project.clips.length;
  store.commit((p) => TL.mergeClips(p, [c.id, next.id]));
  if (store.project.clips.length === before) toast('These clips are not contiguous in the source file.', 'bad');
  else toast('Merged');
  render();
}

function setTrim(which, value) {
  const c = selectedClip();
  if (!c) return;
  store.commitWith('trim:' + c.id, (p) => {
    const clip = p.clips.find((x) => x.id === c.id);
    if (!clip) return;
    if (which === 'in') TL.trimClip(p, c.id, Math.min(value, clip.out - 0.1), clip.out);
    else TL.trimClip(p, c.id, clip.in, Math.max(value, clip.in + 0.1));
  });
  renderTransport();
  player.draw();
}

function setFocus(axis, value) {
  const c = selectedClip();
  if (!c) return;
  store.commitWith('focus:' + c.id, (p) => {
    const clip = p.clips.find((x) => x.id === c.id);
    if (clip) clip.focus = { ...clip.focus, [axis]: value };
  });
  player.draw();
}

function setStyle(patch) {
  store.commitWith('style:' + Object.keys(patch)[0], (p) => Object.assign(p.style, patch));
  render();
}

function setBrand(key, value) {
  store.commitWith('brand:' + key, (p) => { p.style.brand[key] = value; });
  player.draw();
}

// ------------------------------------------------------------------ captions

function parseCapText() {
  const text = $('#capText').value;
  const cues = parseCaptions(text);
  if (!cues.length) {
    toast('No cues found — is that a valid SRT or VTT file?', 'bad');
    return;
  }
  store.commit((p) => { p.captions = cues; });
  render();
  toast(`Loaded ${cues.length} caption cues`, 'good');
}

function capsFromScript() {
  const text = $('#capText').value.trim();
  if (!text) { toast('Paste a script into the box first.', 'bad'); return; }
  if (text.includes('-->')) { parseCapText(); return; }
  const duration = TL.totalDuration(store.project);
  if (!duration) { toast('Add a clip to the timeline first so captions know how long to be.', 'bad'); return; }

  const words = text.split(/\s+/).filter(Boolean);
  const perCue = 7;
  const chunks = [];
  for (let i = 0; i < words.length; i += perCue) chunks.push(words.slice(i, i + perCue));
  const weights = chunks.map((c) => c.join(' ').length);
  const totalW = weights.reduce((a, b) => a + b, 0) || 1;

  let t = 0;
  const cues = chunks.map((chunk, i) => {
    const d = (weights[i] / totalW) * duration;
    const start = t;
    const end = t + d;
    t = end;
    const body = chunk.join(' ');
    return { id: TL.uid(), start, end, text: body, words: timeWords(body, start, end) };
  });
  store.commit((p) => { p.captions = cues; });
  render();
  toast(`${cues.length} cues timed across ${fmtTime(duration)}`, 'good');
}

// ------------------------------------------------------------------ moments

async function analyzeAudio() {
  const media = currentMedia();
  if (!media) { toast('Add a video first.', 'bad'); return; }
  if (!media.file) { toast('This media has no local file to analyse.', 'bad'); return; }

  analyzing = true;
  moments = [];
  renderMomentsPane();
  try {
    const audio = await decodeAudio(media.file);
    if (!audio) {
      toast('No audio track found in this file.', 'bad');
      analyzing = false;
      renderMomentsPane();
      return;
    }
    const env = energyEnvelope(audio, 0.1);
    moments = findMoments(env, { duration: media.duration, count: 5 });
    momentsMediaId = media.id;
    if (!moments.length) toast('No clear moments found — try a longer file.', 'bad');
    else toast(`Found ${moments.length} candidate moments`, 'good');
  } catch (err) {
    toast('Analysis failed: ' + (err.message || err), 'bad');
  }
  analyzing = false;
  renderMomentsPane();
}

// ------------------------------------------------------------------ export

function setProgress(v) {
  const bar = $('#exportProg');
  bar.classList.remove('hidden');
  bar.firstElementChild.style.width = Math.round(Math.max(0, Math.min(1, v)) * 100) + '%';
}

function extFor(mime) {
  return (mime || '').includes('mp4') ? 'mp4' : 'webm';
}

async function doExport() {
  const p = store.project;
  if (!p.clips.length) { toast('Add a clip to the timeline first.', 'bad'); return; }

  const total = TL.totalDuration(p);
  const gateExport = ent.can('export');
  if (!gateExport.ok) return openPaywall(gateExport.reason);

  const gateLen = ent.can('clipLength', { seconds: total });
  if (!gateLen.ok) return openPaywall(gateLen.reason);

  clampRes();
  const gateRes = ent.can('resolution', { resolution: chosenRes });
  if (!gateRes.ok) return openPaywall(gateRes.reason);

  const watermark = ent.plan.limits.watermark;
  const plat = getPlatform($('#selPlatform').value || 'tiktok');

  exporting = true;
  abortCtl = new AbortController();
  exportBlob = null;
  exportMeta = null;
  $('#exportResult').classList.add('hidden');
  $('#exportStatus').textContent = 'Rendering on your device — keep this tab in front…';
  renderExportPane();
  setProgress(0);

  try {
    const out = await exportVideo(p, {
      resolution: chosenRes,
      fps: 30,
      watermark,
      onProgress: setProgress,
      signal: abortCtl.signal,
    });
    exportBlob = out.blob;
    exportMeta = { ...out, platformId: plat.id, caption: $('#expCaption').value };
    ent.consumeExport();
    const mb = (out.blob.size / 1048576).toFixed(1);
    $('#exportStatus').textContent = `Done — ${mb} MB, ${out.width}×${out.height}, ${fmtTime(out.duration)}.`;
    $('#resultMeta').textContent = `${mb} MB · ${out.width}×${out.height} · ${extFor(out.mime).toUpperCase()}${watermark ? ' · watermarked' : ''}`;
    $('#exportResult').classList.remove('hidden');
    toast('Export ready', 'good');
  } catch (err) {
    const msg = err && err.message ? err.message : 'Export failed';
    $('#exportStatus').textContent = msg;
    if (msg !== 'Export cancelled') toast(msg, 'bad');
  }

  exporting = false;
  abortCtl = null;
  $('#exportProg').classList.add('hidden');
  renderExportPane();
  refreshPlanUI();
  document.dispatchEvent(new CustomEvent('planchange'));
}

function downloadResult() {
  if (!exportBlob) return;
  const plat = getPlatform($('#selPlatform').value || 'tiktok');
  downloadBlob(exportBlob, `clip-theory-${plat.id}-${Date.now().toString(36)}.${extFor(exportMeta?.mime)}`);
}

async function shareResult() {
  if (!exportBlob) return;
  const platId = $('#selPlatform').value || 'tiktok';
  const file = new File(
    [exportBlob],
    `clip-theory-${platId}.${extFor(exportMeta?.mime)}`,
    { type: exportBlob.type || 'video/webm' },
  );
  const res = await shareToPlatform(file, platId, $('#expCaption').value);
  if (res.ok) { toast('Handed to the share sheet', 'good'); return; }
  if (res.reason === 'share-unavailable') {
    downloadResult();
    openUploader(platId);
    toast('No share sheet here — downloaded the file and opened the uploader.');
    return;
  }
  if (res.reason !== 'cancelled') toast('Share failed', 'bad');
}

async function exportAll() {
  const chk = ent.can('allPlatforms');
  if (!chk.ok) return openPaywall(chk.reason);
  if (!store.project.clips.length) { toast('Add a clip first.', 'bad'); return; }
  if (exporting) return;

  const p = store.project;
  const prevAspect = p.style.aspect;
  const res = Math.min(chosenRes, ent.plan.limits.maxResolution);
  const results = [];

  exporting = true;
  abortCtl = new AbortController();
  renderExportPane();
  setProgress(0);

  for (let i = 0; i < PLATFORMS.length; i++) {
    const plat = PLATFORMS[i];
    $('#exportStatus').textContent = `Exporting ${i + 1}/${PLATFORMS.length}: ${plat.name}…`;
    p.style.aspect = plat.aspect;
    try {
      const out = await exportVideo(p, {
        resolution: res, fps: 30, watermark: false,
        onProgress: setProgress, signal: abortCtl.signal,
      });
      results.push({ plat, out });
    } catch (err) {
      if (err && err.message === 'Export cancelled') break;
      toast(`${plat.name} failed: ${err.message || err}`, 'bad');
    }
  }

  p.style.aspect = prevAspect;
  exporting = false;
  abortCtl = null;
  $('#exportProg').classList.add('hidden');
  renderExportPane();
  render();
  $('#exportStatus').textContent = `Batch done — ${results.length} file${results.length === 1 ? '' : 's'}.`;

  if (results.length) showBatchResults(results);
}

function showBatchResults(results) {
  const rows = results.map((r, i) => `
    <div class="plan-row">
      <div class="pr-main">
        <h4>${esc(r.plat.name)}</h4>
        <div class="pr-price">${r.plat.aspect} · ${(r.out.blob.size / 1048576).toFixed(1)} MB</div>
      </div>
      <button class="btn sm" data-dl="${i}">Download</button>
    </div>`).join('');

  openModal(`
    <h3>Six platforms, ready to post</h3>
    <p>Each file is cropped and sized for its platform. Download them all, or use the share sheet on mobile.</p>
    <div class="hr"></div>
    ${rows}
    <div class="modal-actions"><button class="btn primary" data-act="close">Done</button></div>`);

  $$('#modalRoot [data-dl]').forEach((b) => b.addEventListener('click', () => {
    const r = results[Number(b.dataset.dl)];
    downloadBlob(r.out.blob, `clip-theory-${r.plat.id}.${extFor(r.out.mime)}`);
  }));
  $('#modalRoot [data-act="close"]').addEventListener('click', closeModal);
}

// ------------------------------------------------------------------ recipes

function saveCurrentRecipe() {
  const recipes = loadRecipes();
  const chk = ent.can('recipe', { count: recipes.length });
  if (!chk.ok) return openPaywall(chk.reason);

  const s = store.project.style;
  const name = `Recipe ${recipes.length + 1}`;
  saveRecipe({
    name,
    aspect: s.aspect,
    captionStyleId: s.captionStyleId,
    captionPosition: s.captionPosition,
    captionEnabled: s.captionEnabled,
    brand: { ...s.brand },
    resolution: chosenRes,
  });
  renderRecipes();
  toast(`Saved ${name}`, 'good');
}

function applyRecipe() {
  const id = $('#selRecipe').value;
  if (!id) return;
  const r = loadRecipes().find((x) => x.id === id);
  if (!r) return;
  store.commit((p) => {
    p.style.aspect = r.aspect;
    p.style.captionStyleId = r.captionStyleId;
    p.style.captionPosition = r.captionPosition;
    p.style.captionEnabled = r.captionEnabled;
    p.style.brand = { ...r.brand };
  });
  if (r.resolution) { chosenRes = Math.min(r.resolution, ent.plan.limits.maxResolution); }
  render();
  toast(`Applied ${r.name}`, 'good');
}

// ------------------------------------------------------------------ bindings

function bindEditor() {
  $('#btnAddMedia').addEventListener('click', () => $('#fileInput').click());
  $('#fileInput').addEventListener('change', (e) => {
    loadFiles(e.target.files);
    e.target.value = '';
  });

  // transport
  $('#btnPlay').addEventListener('click', () => player.toggle());
  $('#btnPrev').addEventListener('click', () => player.seek(Math.max(0, player.t - 1)));
  $('#btnSplit').addEventListener('click', splitAtPlayhead);
  $('#scrub').addEventListener('click', (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const ratio = (e.clientX - r.left) / r.width;
    player.seek(ratio * player.duration);
  });

  // undo / redo
  $('#btnUndo').addEventListener('click', () => { if (store.undo()) afterUndo(); });
  $('#btnRedo').addEventListener('click', () => { if (store.redo()) afterUndo(); });

  // tabs
  $$('#tabs .tab').forEach((b) => b.addEventListener('click', () => {
    tab = b.dataset.tab;
    $$('#tabs .tab').forEach((x) => x.classList.toggle('active', x === b));
    $$('.tabpane').forEach((p) => p.classList.toggle('hidden', p.dataset.pane !== tab));
    renderInspector();
  }));

  // clip pane
  $('#clipIn').addEventListener('input', (e) => setTrim('in', Number(e.target.value)));
  $('#clipOut').addEventListener('input', (e) => setTrim('out', Number(e.target.value)));
  $('#clipIn').addEventListener('change', seekToClip);
  $('#clipOut').addEventListener('change', seekToClip);
  $('#focusX').addEventListener('input', (e) => setFocus('x', Number(e.target.value)));
  $('#focusY').addEventListener('input', (e) => setFocus('y', Number(e.target.value)));
  $('#btnDupClip').addEventListener('click', duplicateClip);
  $('#btnSplit2').addEventListener('click', splitAtPlayhead);
  $('#btnMergeClip').addEventListener('click', mergeWithNext);
  $('#btnDelClip').addEventListener('click', deleteSelected);

  // style pane
  $$('#segAspect button').forEach((b) => b.addEventListener('click', () => setStyle({ aspect: b.dataset.aspect })));
  $('#selCaptionStyle').innerHTML = CAPTION_STYLES.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join('');
  $('#selCaptionStyle').addEventListener('change', (e) => setStyle({ captionStyleId: e.target.value }));
  $$('#segCapPos button').forEach((b) => b.addEventListener('click', () => setStyle({ captionPosition: b.dataset.pos })));
  $('#chkCaptions').addEventListener('change', (e) => setStyle({ captionEnabled: e.target.checked }));
  $('#colPrimary').addEventListener('input', (e) => setBrand('primary', e.target.value));
  $('#colAccent').addEventListener('input', (e) => setBrand('accent', e.target.value));
  $('#colText').addEventListener('input', (e) => setBrand('text', e.target.value));
  $('#btnSaveRecipe').addEventListener('click', saveCurrentRecipe);
  $('#selRecipe').addEventListener('change', applyRecipe);

  // captions pane
  $('#btnParseCaps').addEventListener('click', parseCapText);
  $('#btnCapsFromScript').addEventListener('click', capsFromScript);
  $('#btnExportSrt').addEventListener('click', () => {
    const caps = store.project.captions;
    if (!caps.length) { toast('No captions to export yet.', 'bad'); return; }
    downloadBlob(new Blob([toSRT(caps)], { type: 'text/plain' }), 'clip-theory-captions.srt');
    toast('Downloaded .srt', 'good');
  });
  $('#btnClearCaps').addEventListener('click', () => {
    store.commit((p) => { p.captions = []; });
    render();
    toast('Captions cleared');
  });

  // moments pane
  $('#btnAnalyze').addEventListener('click', analyzeAudio);

  // export pane
  $('#selPlatform').innerHTML = PLATFORMS.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
  $('#selPlatform').addEventListener('change', () => {
    const plat = getPlatform($('#selPlatform').value);
    setStyle({ aspect: plat.aspect });
    renderExportPane();
  });
  $('#expCaption').addEventListener('input', renderExportPane);
  $$('#segRes button').forEach((b) => b.addEventListener('click', () => {
    const r = Number(b.dataset.res);
    if (r > ent.plan.limits.maxResolution) { openPaywall(` ${r === 2160 ? '4K' : r + 'p'} export needs the ${r > 1080 ? 'Studio' : 'Creator'} plan.`); return; }
    chosenRes = r;
    renderExportPane();
  }));
  $('#btnExport').addEventListener('click', () => {
    if (exporting) { abortCtl?.abort(); return; }
    doExport();
  });
  $('#btnDownload').addEventListener('click', downloadResult);
  $('#btnShare').addEventListener('click', shareResult);
  $('#btnOpenUploader').addEventListener('click', () => {
    const ok = openUploader($('#selPlatform').value || 'tiktok');
    if (!ok) toast('No uploader link for that platform.', 'bad');
  });
  $('#btnExportAll').addEventListener('click', exportAll);

  document.addEventListener('planchange', () => { clampRes(); render(); });
}

function afterUndo() {
  if (!store.project.clips.some((c) => c.id === selectedClipId)) selectedClipId = null;
  render();
  scheduleSeek();
}

function bindDropzone() {
  const dz = $('#dropzone');
  if (dz) {
    ['dragenter', 'dragover'].forEach((ev) => dz.addEventListener(ev, (e) => {
      e.preventDefault();
      dz.classList.add('drag');
    }));
    ['dragleave', 'drop'].forEach((ev) => dz.addEventListener(ev, (e) => {
      e.preventDefault();
      dz.classList.remove('drag');
    }));
    dz.addEventListener('drop', (e) => {
      if (e.dataTransfer?.files?.length) loadFiles(e.dataTransfer.files);
    });
    dz.addEventListener('click', (e) => {
      if (e.target.closest('button')) return;
      $('#fileInput').click();
    });
    $('#dzPick').addEventListener('click', (e) => { e.stopPropagation(); $('#fileInput').click(); });
    $('#heroStart').addEventListener('click', () => go('editor'));
  }

  // dropping anywhere on the editor also works
  const editor = $('#view-editor');
  editor.addEventListener('dragover', (e) => e.preventDefault());
  editor.addEventListener('drop', (e) => {
    e.preventDefault();
    if (e.dataTransfer?.files?.length) loadFiles(e.dataTransfer.files);
  });
}

function bindKeyboard() {
  document.addEventListener('keydown', (e) => {
    const tag = (e.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable) return;
    if ($('#view-editor').classList.contains('hidden')) return;

    if (e.code === 'Space') { e.preventDefault(); player.toggle(); return; }
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === 'z') {
      e.preventDefault();
      if (e.shiftKey ? store.redo() : store.undo()) afterUndo();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && k === 'y') {
      e.preventDefault();
      if (store.redo()) afterUndo();
      return;
    }
    if (k === 's') { splitAtPlayhead(); return; }
    if (k === 'delete' || k === 'backspace') { e.preventDefault(); deleteSelected(); return; }
    if (k === 'arrowright') { player.seek(Math.min(player.duration, player.t + 1)); return; }
    if (k === 'arrowleft') { player.seek(Math.max(0, player.t - 1)); return; }
  });
}

// re-export for app.js convenience
export { canShareFiles };
