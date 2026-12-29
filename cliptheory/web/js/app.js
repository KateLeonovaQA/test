/**
 * Clip Theory — app entry point.
 * Boots the editor, wires navigation, and renders the pricing page from the
 * single source of truth in core/licensing.js (so the page can never disagree
 * with what the paywall actually enforces).
 */

import { $, $$, ent, toast, go, refreshPlanUI, openUpgrade, openActivate } from './ui.js';
import { PLANS, FEES, economics, annualAdvantage } from './core/licensing.js';
import { initEditor } from './editor.js';

initEditor();
refreshPlanUI();
renderPricing();

// ------------------------------------------------------------------ navigation

document.addEventListener('click', (e) => {
  const nav = e.target.closest('[data-view]');
  if (nav) { go(nav.dataset.view); return; }

  const buy = e.target.closest('[data-plan]');
  if (buy) {
    const id = buy.dataset.plan;
    if (id === 'free') go('editor');
    else openUpgrade(id);
  }
});

document.addEventListener('viewchange', (e) => {
  if (e.detail === 'pricing') renderPricing();
});

document.addEventListener('planchange', () => { refreshPlanUI(); renderPricing(); });

$('#btnUpgrade').addEventListener('click', () => {
  if (ent.planId === 'free') openUpgrade('creator');
  else openActivate();
});

// ------------------------------------------------------------------ pricing

function renderPricing() {
  const grid = $('#pricingGrid');
  if (!grid) return;

  const order = ['free', 'creator', 'studio', 'lifetime'];
  const current = ent.planId;

  grid.innerHTML = order.map((id) => {
    const p = PLANS[id];
    const featured = id === 'creator';
    const price = p.oneTime ? `$${p.price}` : `$${p.price.toFixed(2)}`;
    const per = p.oneTime ? 'once' : '/mo';
    const alt = p.oneTime
      ? 'No subscription, ever'
      : p.price
        ? `or $${p.annual}/yr — save ${Math.round((1 - p.annual / (p.price * 12)) * 100)}%`
        : 'Free forever — no card needed';
    const cta = id === current ? 'Current plan' : id === 'free' ? 'Start free' : `Choose ${p.name}`;
    const isCurrent = id === current;

    return `
      <div class="price-card${featured ? ' featured' : ''}">
        ${featured ? '<span class="badge">Most popular</span>' : ''}
        <h3>${p.name}</h3>
        <div class="blurb">${p.blurb}</div>
        <div class="price"><span class="amt">${price}</span><span class="per">${per}</span></div>
        <div class="price-alt">${alt}</div>
        <ul>${p.features.map((f) => `<li>${f}</li>`).join('')}</ul>
        <button class="btn${featured && !isCurrent ? ' primary' : ''}" data-plan="${id}"${isCurrent ? ' disabled' : ''}>${cta}</button>
      </div>`;
  }).join('');

  renderFeeNote();
}

function renderFeeNote() {
  const note = $('#feeNote');
  if (!note) return;
  const creator = PLANS.creator;
  const adv = annualAdvantage(creator);
  const perCharge = economics(creator.price);

  note.innerHTML = `
    <b>Why the pricing looks like this.</b>
    Card processing costs us ${(FEES.percent * 100).toFixed(1)}% + $${FEES.fixed.toFixed(2)} per charge
    (Stripe's 2.9% + $0.30 card fee, plus 0.7% for subscription billing). On a $${creator.price} month that
    leaves $${perCharge.net.toFixed(2)} before we pay for anything else. Annual plans exist because that
    $0.30 is charged once a year instead of twelve times: Creator annual is ${adv.discountPct}% cheaper for
    you ($${adv.savingsForUser.toFixed(2)} saved), saves us $${adv.feesSaved.toFixed(2)} in card fees, and
    pays us $${adv.annualNet.toFixed(2)} up front — one payment instead of twelve chances to cancel.
    No per-minute meter, no expiring credits, no overage.
    <br><br>
    The free plan is genuinely useful — 3 exports a month at 720p with every editing tool unlocked — but it is
    capped on purpose. We're a small shop, and paid plans are what keep the lights on. If you outgrow it,
    Creator removes every limit for less than a coffee a week.
  `;
}
