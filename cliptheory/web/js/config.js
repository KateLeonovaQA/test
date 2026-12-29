/**
 * Clip Theory — deployment config.
 *
 * Everything here is optional. With no payment links set, the app still runs and
 * licence keys can be activated manually (see tools/make-key.mjs).
 *
 * HOW TO TAKE MONEY WITH ZERO SERVER CODE
 * ---------------------------------------
 * 1. Create a Stripe account.
 * 2. In Stripe, create a Payment Link for each plan/cycle (Products → Payment Links).
 *    Set "After payment" to show a confirmation message that includes the licence key
 *    for that plan, or email it with Stripe's receipt.
 * 3. Paste the link URLs below. The Upgrade modal's Buy buttons open them directly.
 * 4. Generate the keys customers receive with:  node tools/make-key.mjs creator
 *
 * No backend, no webhook, no monthly cost. The trade-off is that keys are verified
 * offline, so they can be shared — acceptable at launch, replaceable later by
 * swapping Entitlements.activate() for a server check.
 *
 * DISCOUNTS WITHOUT A COUPON SYSTEM
 * ---------------------------------
 * Stripe Payment Links accept `prefilled_promo_code`, so a single link can serve a
 * sale price. Create the promo code in Stripe (Products → Coupons → Promotion codes),
 * put its code in `promoCode` below, and every Buy button carries it. Remove it and
 * the sale ends. `tools/make-key.mjs discount <list> <floorNet>` tells you the lowest
 * price that still clears fees plus margin — never price below that number.
 */
export const CONFIG = {
  paymentLinks: {
    creator_month: '',
    creator_year: '',
    studio_month: '',
    studio_year: '',
    lifetime: '',
  },

  /**
   * Optional Stripe promotion code, applied to every checkout.
   * Leave empty to charge list price.
   */
  promoCode: '',

  /** Shown in the "I have a key" dialog and on the receipt note. */
  supportEmail: '',
};

/** Which cycle a plan is sold on. Lifetime is a one-time charge. */
export function cycleFor(planId) {
  return planId === 'lifetime' ? 'once' : 'month';
}

/**
 * Resolve the checkout URL for a plan, or '' if it has not been configured yet.
 *
 * Falls back through `<plan>_<cycle>` → `<plan>_year` → `<plan>` so a single link
 * per plan is enough to get selling. Never throws: a malformed URL is treated as
 * "not configured" so a typo can't take the whole upgrade dialog down.
 *
 * @param {string} planId  'creator' | 'studio' | 'lifetime'
 * @param {'month'|'year'|'once'} [cycle]
 * @returns {string} absolute https URL, or ''
 */
export function paymentLink(planId, cycle = cycleFor(planId)) {
  const links = CONFIG.paymentLinks || {};
  const raw =
    links[`${planId}_${cycle}`] ||
    links[`${planId}_year`] ||
    links[`${planId}_month`] ||
    links[planId] ||
    '';
  if (!raw) return '';

  try {
    const url = new URL(raw);
    // Only ever send the buyer to an https checkout — never an http or data: URL.
    if (url.protocol !== 'https:') return '';
    if (CONFIG.promoCode) url.searchParams.set('prefilled_promo_code', CONFIG.promoCode);
    // Lets you reconcile a payment back to the plan it bought in the Stripe dashboard.
    url.searchParams.set('client_reference_id', `${planId}_${cycle}`);
    return url.toString();
  } catch {
    return '';
  }
}

/** True when at least one plan can actually be bought. */
export function checkoutReady() {
  return ['creator', 'studio', 'lifetime'].some((id) => paymentLink(id) !== '');
}
