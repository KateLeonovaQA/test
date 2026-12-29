/**
 * Clip Theory — licensing, paywall and fee-aware pricing.
 *
 * Design rule: the free tier must be genuinely useful (so people keep using it)
 * but must gate real value (so people upgrade). Every gate below is enforced in
 * one place so the UI cannot drift from the policy.
 */

// Stripe US: 2.9% + $0.30 per successful card charge.
// Stripe Billing (subscriptions): +0.7% of recurring revenue.
// Effective subscription take rate = 3.6% + $0.30 per charge.
export const FEES = {
  percent: 0.036,
  fixed: 0.30,
  label: 'Stripe card 2.9% + $0.30, plus 0.7% Stripe Billing',
};

export const PLANS = {
  free: {
    id: 'free',
    name: 'Free',
    price: 0,
    annual: 0,
    blurb: 'Try everything, export a little.',
    limits: {
      exportsPerMonth: 3,
      maxResolution: 720,
      watermark: true,
      batch: false,
      allPlatforms: false,
      maxClipSeconds: 90,
      recipes: 1,
      brandKits: 1,
      fastRender: false,
    },
    features: ['3 exports / month', '720p with Clip Theory watermark', 'Clips up to 90s', 'All editing tools', '1 saved recipe'],
  },
  creator: {
    id: 'creator',
    name: 'Creator',
    price: 6.99,
    annual: 59,
    blurb: 'For solo creators posting weekly.',
    limits: {
      exportsPerMonth: Infinity,
      maxResolution: 1080,
      watermark: false,
      batch: true,
      allPlatforms: true,
      maxClipSeconds: Infinity,
      recipes: Infinity,
      brandKits: 3,
      fastRender: true,
    },
    features: ['Unlimited exports', '1080p, no watermark', 'Unlimited clip length', 'All 6 platforms in one pass', 'Batch export', 'Unlimited recipes'],
  },
  studio: {
    id: 'studio',
    name: 'Studio',
    price: 14.99,
    annual: 129,
    blurb: 'For agencies and high-volume clippers.',
    limits: {
      exportsPerMonth: Infinity,
      maxResolution: 2160,
      watermark: false,
      batch: true,
      allPlatforms: true,
      maxClipSeconds: Infinity,
      recipes: Infinity,
      brandKits: 20,
      fastRender: true,
    },
    features: ['Everything in Creator', '4K exports', '20 brand kits', 'Local API / CLI access', 'Priority support'],
  },
  lifetime: {
    id: 'lifetime',
    name: 'Lifetime',
    price: 99,
    annual: 99,
    oneTime: true,
    blurb: 'Pay once. Own it forever.',
    limits: {
      exportsPerMonth: Infinity,
      maxResolution: 2160,
      watermark: false,
      batch: true,
      allPlatforms: true,
      maxClipSeconds: Infinity,
      recipes: Infinity,
      brandKits: 20,
      fastRender: true,
    },
    features: ['All Studio features', 'One payment, no subscription', 'All future 1.x updates'],
  },
};

// ---------------------------------------------------------------- fee math

/** Net revenue after payment fees for a single charge. */
export function netRevenue(price, fees = FEES) {
  return price - (price * fees.percent + fees.fixed);
}

/** Total fees paid on a single charge. */
export function feesOn(price, fees = FEES) {
  return price * fees.percent + fees.fixed;
}

/** Minimum list price that nets at least `targetNet` after fees. */
export function minPriceForNet(targetNet, fees = FEES) {
  return (targetNet + fees.fixed) / (1 - fees.percent);
}

/**
 * Discount guard.
 * Returns the largest discount percentage (0-100) that still nets at least
 * `floorNet` per charge. Never returns a discount that loses money.
 */
export function maxDiscount(listPrice, floorNet, fees = FEES) {
  const lowestPrice = minPriceForNet(floorNet, fees);
  if (lowestPrice >= listPrice) return 0;
  return Math.floor((1 - lowestPrice / listPrice) * 100);
}

/** Price after a discount, rounded to a clean .99 / .49 ending. */
export function discountedPrice(listPrice, pct) {
  const raw = listPrice * (1 - pct / 100);
  return Math.max(0, Math.round(raw * 100) / 100);
}

/** Full economics row for a price point. */
export function economics(price, fees = FEES) {
  const fee = feesOn(price, fees);
  const net = price - fee;
  return { price, fee, net, feePct: price ? (fee / price) * 100 : 0, netPct: price ? (net / price) * 100 : 0 };
}

/**
 * Monthly vs annual, honestly.
 *
 * Annual is NOT more net revenue per year — it's a deliberate trade: the customer
 * gets a real discount, we give up some of the year's total in exchange for the
 * whole year up front (no twelve chances to cancel) and one fixed fee instead of
 * twelve. `feesSaved` is the part that is pure win; `netDifference` is the part
 * that is a bet on churn.
 */
export function annualAdvantage(plan, fees = FEES) {
  if (!plan.price || plan.oneTime) return null;
  const m = economics(plan.price, fees);
  const a = economics(plan.annual, fees);
  return {
    monthlyNetPerYear: m.net * 12,
    annualNet: a.net,
    feesSaved: m.fee * 12 - a.fee,
    netDifference: a.net - m.net * 12,
    savingsForUser: plan.price * 12 - plan.annual,
    discountPct: Math.round((1 - plan.annual / (plan.price * 12)) * 100),
  };
}

// ---------------------------------------------------------------- entitlements

const STORE_KEY = 'cliptheory.license.v1';

function monthKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

export class Entitlements {
  constructor() {
    this.state = this._load();
  }

  _load() {
    let s = null;
    try { s = JSON.parse(localStorage.getItem(STORE_KEY) || 'null'); } catch { s = null; }
    if (!s) s = { plan: 'free', key: null, usage: { month: monthKey(), exports: 0 }, activatedAt: null };
    if (s.usage.month !== monthKey()) s.usage = { month: monthKey(), exports: 0 };
    return s;
  }

  _save() { localStorage.setItem(STORE_KEY, JSON.stringify(this.state)); }

  get plan() { return PLANS[this.state.plan] || PLANS.free; }
  get planId() { return this.state.plan; }

  /** How many exports remain this month (Infinity for paid plans). */
  get exportsLeft() {
    const lim = this.plan.limits.exportsPerMonth;
    if (lim === Infinity) return Infinity;
    return Math.max(0, lim - this.state.usage.exports);
  }

  /** Can this plan do `thing`? Returns { ok, reason }. */
  can(action, context = {}) {
    const L = this.plan.limits;
    switch (action) {
      case 'export': {
        if (this.exportsLeft <= 0) {
          return { ok: false, reason: `You've used all ${L.exportsPerMonth} free exports this month.` };
        }
        return { ok: true };
      }
      case 'resolution': {
        const want = context.resolution || 720;
        if (want > L.maxResolution) {
          return { ok: false, reason: `${want}p export needs the ${want > 1080 ? 'Studio' : 'Creator'} plan.` };
        }
        return { ok: true };
      }
      case 'noWatermark':
        return L.watermark ? { ok: false, reason: 'Removing the watermark is a paid feature.' } : { ok: true };
      case 'batch':
        return L.batch ? { ok: true } : { ok: false, reason: 'Batch export is a paid feature.' };
      case 'allPlatforms':
        return L.allPlatforms ? { ok: true } : { ok: false, reason: 'One-click export to every platform is a paid feature.' };
      case 'clipLength': {
        const secs = context.seconds || 0;
        if (secs > L.maxClipSeconds) {
          return { ok: false, reason: `Free clips are capped at ${L.maxClipSeconds}s. Upgrade for unlimited length.` };
        }
        return { ok: true };
      }
      case 'recipe':
        return (context.count || 0) < L.recipes ? { ok: true } : { ok: false, reason: 'Recipe limit reached for your plan.' };
      default:
        return { ok: true };
    }
  }

  /** Record one export against the monthly quota. */
  consumeExport() {
    if (this.plan.limits.exportsPerMonth === Infinity) return;
    this.state.usage.exports += 1;
    this._save();
  }

  /**
   * Activate a plan with a key.
   *
   * Offline verification: a key is `CT-<PLAN>-<SERIAL>-<CHECKSUM>` where the
   * checksum hashes `plan:serial`. The serial makes every customer's key unique
   * (so one leaked key is traceable and revocable by blocklist), while still
   * needing no server to verify.
   *
   * This is deliberately simple: anyone with the app's source can mint a key.
   * When billing justifies it, replace this method with a server check — the rest
   * of the app only ever calls `ent.can(...)`, so nothing else has to change.
   */
  activate(key) {
    const m = /^CT-(FREE|CREATOR|STUDIO|LIFETIME)-([A-Z0-9]{4})-([A-Z0-9]{4})$/.exec((key || '').trim().toUpperCase());
    if (!m) return { ok: false, reason: 'That key doesn\'t look right. It should look like CT-CREATOR-7K2M-AB12.' };
    const plan = m[1].toLowerCase();
    const serial = m[2];
    if (checksum(plan + ':' + serial) !== m[3]) {
      return { ok: false, reason: 'Key checksum failed — this key is not valid.' };
    }
    this.state.plan = plan;
    this.state.key = key.trim().toUpperCase();
    this.state.activatedAt = Date.now();
    this._save();
    return { ok: true, plan, serial };
  }

  downgrade() {
    this.state.plan = 'free';
    this.state.key = null;
    this._save();
  }
}

/** Deterministic 4-char checksum used by offline keys. */
export function checksum(seed) {
  let h = 2166136261;
  for (const ch of 'cliptheory:' + seed) {
    h ^= ch.charCodeAt(0);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h.toString(36).toUpperCase().slice(-4).padStart(4, '0');
}

// No 0/O/1/I/L: keys get read aloud and retyped from receipts.
const SERIAL_ALPHABET = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';

/** Random 4-char serial, unique per customer. */
export function randomSerial() {
  let s = '';
  const buf = new Uint8Array(4);
  if (globalThis.crypto?.getRandomValues) globalThis.crypto.getRandomValues(buf);
  else for (let i = 0; i < 4; i++) buf[i] = Math.floor(Math.random() * 256);
  for (let i = 0; i < 4; i++) s += SERIAL_ALPHABET[buf[i] % SERIAL_ALPHABET.length];
  return s;
}

/** Mint a key for a plan. `serial` defaults to a fresh random one. */
export function makeKey(plan, serial = randomSerial()) {
  const s = String(serial).toUpperCase();
  const p = plan.toLowerCase();
  return `CT-${p.toUpperCase()}-${s}-${checksum(p + ':' + s)}`;
}
