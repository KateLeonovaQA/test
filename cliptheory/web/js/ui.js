/**
 * Clip Theory — shared UI plumbing: DOM helpers, toast, modal, view switching,
 * the plan pill, and the paywall / upgrade / activate dialogs.
 */

import { PLANS, Entitlements } from './core/licensing.js';
import { CONFIG } from './config.js';

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

/** The one and only entitlements instance for the page. */
export const ent = new Entitlements();

export function fmtTime(sec) {
  if (!isFinite(sec) || sec < 0) sec = 0;
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function esc(str) {
  return String(str ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// ------------------------------------------------------------------ toast

let toastTimer = null;
export function toast(msg, kind = '') {
  const t = $('#toast');
  if (!t) return;
  t.textContent = msg;
  t.className = 'show ' + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.className = ''; }, 3400);
}

// ------------------------------------------------------------------ modal

function escClose(e) { if (e.key === 'Escape') closeModal(); }

export function openModal(html) {
  const root = $('#modalRoot');
  if (!root) return;
  root.innerHTML = `<div class="modal-backdrop" data-close="1"><div class="modal" role="dialog" aria-modal="true">${html}</div></div>`;
  const backdrop = root.querySelector('.modal-backdrop');
  backdrop.addEventListener('click', (e) => { if (e.target.dataset.close) closeModal(); });
  document.addEventListener('keydown', escClose);
  const first = root.querySelector('input, button');
  if (first) setTimeout(() => { try { first.focus(); } catch { /* ignore */ } }, 30);
}

export function closeModal() {
  const root = $('#modalRoot');
  if (root) root.innerHTML = '';
  document.removeEventListener('keydown', escClose);
}

// ------------------------------------------------------------------ views

export function go(view) {
  for (const v of ['home', 'editor', 'pricing']) {
    const el = document.getElementById('view-' + v);
    if (el) el.classList.toggle('hidden', v !== view);
  }
  $$('.nav button').forEach((b) => b.classList.toggle('active', b.dataset.view === view));
  window.scrollTo(0, 0);
  document.dispatchEvent(new CustomEvent('viewchange', { detail: view }));
}

// ------------------------------------------------------------------ plan pill

export function refreshPlanUI() {
  const plan = ent.plan;
  const paid = plan.id !== 'free';
  const pill = $('#planPill');
  if (pill) {
    pill.className = 'plan-pill' + (paid ? ' paid' : '');
    const left = ent.exportsLeft;
    pill.innerHTML = `<span class="dot"></span> ${esc(plan.name)}${left === Infinity ? '' : ` · ${left} export${left === 1 ? '' : 's'} left`}`;
  }
  const btn = $('#btnUpgrade');
  if (btn) btn.textContent = paid ? 'Manage plan' : 'Upgrade';
}

// ------------------------------------------------------------------ paywall

export function openPaywall(reason) {
  openModal(`
    <h3>That's a paid feature</h3>
    <p>${esc(reason || 'This action is part of a paid plan.')}</p>
    <div class="hr"></div>
    <p class="muted"><b>Creator — $6.99/mo</b> unlocks unlimited exports, 1080p with no watermark, unlimited clip length, all six platforms in one pass, batch export and unlimited recipes.</p>
    <div class="modal-actions">
      <button class="btn ghost" data-act="close">Not now</button>
      <button class="btn" data-act="activate">I have a key</button>
      <button class="btn primary" data-act="plans">See plans</button>
    </div>`);
  $$('#modalRoot [data-act]').forEach((b) => b.addEventListener('click', () => {
    const act = b.dataset.act;
    if (act === 'close') closeModal();
    if (act === 'plans') { closeModal(); go('pricing'); }
    if (act === 'activate') openActivate();
  }));
}

export function openActivate() {
  openModal(`
    <h3>Activate a licence key</h3>
    <p>Keys look like <span class="kbd">CT-CREATOR-XXXX</span>. They are verified on your device, so activation works offline and needs no account.</p>
    <div class="field" style="margin-top:16px">
      <label>Licence key</label>
      <input type="text" id="keyInput" placeholder="CT-CREATOR-XXXX" autocomplete="off" spellcheck="false">
    </div>
    <p class="tiny" id="keyMsg"></p>
    <div class="modal-actions">
      <button class="btn ghost" data-act="close">Cancel</button>
      <button class="btn primary" data-act="apply">Activate</button>
    </div>`);

  const input = $('#keyInput');
  const msg = $('#keyMsg');
  const apply = () => {
    const res = ent.activate(input.value);
    if (!res.ok) { msg.textContent = res.reason; msg.style.color = 'var(--bad)'; return; }
    closeModal();
    refreshPlanUI();
    document.dispatchEvent(new CustomEvent('planchange'));
    toast(`Licence activated — ${PLANS[res.plan].name}`, 'good');
  };
  $('#modalRoot [data-act="close"]').addEventListener('click', closeModal);
  $('#modalRoot [data-act="apply"]').addEventListener('click', apply);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') apply(); });
}

export function openUpgrade(focusId) {
  const ids = ['creator', 'studio', 'lifetime'];
  const rows = ids.map((id) => {
    const p = PLANS[id];
    const link = CONFIG.paymentLinks[id + '_month'] || CONFIG.paymentLinks[id + '_year'] || CONFIG.paymentLinks[id] || '';
    const price = p.oneTime ? `$${p.price} once` : `$${p.price}/mo · $${p.annual}/yr`;
    return `
      <div class="plan-row"${id === focusId ? ' style="border-color:rgba(124,92,255,.55)"' : ''}>
        <div class="pr-main">
          <h4>${esc(p.name)}</h4>
          <div class="pr-price">${price}</div>
        </div>
        <button class="btn sm ${id === 'creator' ? 'primary' : ''}" data-buy="${id}">${link ? 'Buy' : 'Set link'}</button>
      </div>`;
  }).join('');

  openModal(`
    <h3>Unlock Clip Theory</h3>
    <p>Paid plans are unlimited because rendering happens on your device — there is no server meter running.</p>
    <div class="hr"></div>
    ${rows}
    <p class="tiny">Bought already? Your key is in the receipt.</p>
    <div class="modal-actions">
      <button class="btn ghost" data-act="close">Close</button>
      <button class="btn" data-act="activate">I have a key</button>
    </div>`);

  $$('#modalRoot [data-buy]').forEach((b) => b.addEventListener('click', () => {
    const id = b.dataset.buy;
    const link = CONFIG.paymentLinks[id + '_month'] || CONFIG.paymentLinks[id + '_year'] || CONFIG.paymentLinks[id] || '';
    if (!link) {
      toast('Checkout link not set — add your Stripe Payment Link in js/config.js', 'bad');
      return;
    }
    window.open(link, '_blank', 'noopener,noreferrer');
    toast('Complete checkout, then activate the key from your receipt.');
  }));
  $$('#modalRoot [data-act]').forEach((b) => b.addEventListener('click', () => {
    if (b.dataset.act === 'close') closeModal();
    if (b.dataset.act === 'activate') openActivate();
  }));
}
