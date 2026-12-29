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
 */
export const CONFIG = {
  paymentLinks: {
    creator_month: '',
    creator_year: '',
    studio_month: '',
    studio_year: '',
    lifetime: '',
  },
  supportEmail: '',
};
