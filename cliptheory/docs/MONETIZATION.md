# Monetization: how Clip Theory makes money and what it costs to run

The rule this whole document follows: **the app must make money on day one, with no fixed costs,
and it must never be possible for a user to consume unlimited value for free.**

## 1. Cost structure

Clip Theory has no server. Every frame is decoded, reframed, captioned and encoded inside the
user's browser (or app window) using canvas, Web Audio and MediaRecorder. Nothing is uploaded.

That gives us an unusually clean cost model:

| Cost | Who pays | Our exposure |
| --- | --- | --- |
| Video compute | The user's device | $0 |
| Storage of user footage | Nobody — it never leaves the device | $0 |
| Bandwidth for footage | Nobody | $0 |
| Static hosting (HTML/CSS/JS, ~120 KB gzipped) | Us | $0 on a free static host, ~$0–5/mo on a paid one |
| Payment processing | Deducted from revenue | 3.6% + $0.30 per charge |
| Licence-key issuance | Us | $0 (offline keys, generated locally, no server to check them) |
| Support | Us | Time only |

So our break-even is effectively zero. **Every dollar of net revenue is profit.** That is the
single most important fact about this business, and it is what lets us price at $6.99 when
competitors with GPU bills price at $15–29.

The trade-off we accept: no cloud rendering means we are limited by the user's device. That is a
fine trade — a modern laptop encodes 1080p in real time, and a phone does 720p fine.

## 2. The fee math

Payment fees are the only variable cost, so pricing has to respect them.

- Stripe US card charge: **2.9% + $0.30**
- Stripe Billing (subscriptions): **+0.7%** of recurring revenue
- Effective take rate on a subscription charge: **3.6% + $0.30**

Net revenue for a charge of `p` is `p - (0.036 * p + 0.30)`.

Computed with `node tools/make-key.mjs economics`:

| Plan | Price | Fee | Net | Net % |
| --- | --- | --- | --- | --- |
| Creator monthly | $6.99 | $0.55 | $6.44 | 92.1% |
| Creator annual | $59.00 | $2.42 | $56.58 | 95.9% |
| Studio monthly | $14.99 | $0.84 | $14.15 | 94.4% |
| Studio annual | $129.00 | $4.94 | $124.06 | 96.2% |
| Lifetime (one charge) | $99.00 | $3.86 | $95.14 | 96.1% |

Note how the fixed $0.30 hurts small charges proportionally more. That is the whole reason annual
plans exist: one charge instead of twelve.

## 3. The discount floor (the "reduction" rule)

You asked for discounts as long as fees still leave a profit. That is implemented as a hard floor,
not a judgement call.

`maxDiscount(price, minNet)` in `licensing.js` solves for the lowest price that still nets a
target amount after fees:

```
net(p) = p - (0.036 * p + 0.30) = 0.964 * p - 0.30
p_min   = (minNet + 0.30) / 0.964
```

Example, from `node tools/make-key.mjs discount 6.99 4.00`:

- Target net: $4.00
- Lowest safe price: **$4.46**
- Maximum discount: **36%**
- Recommended price: **$4.47** (rounds up so you never dip below target)

**Rule: never run a promotion below `minPriceForNet(price, targetNet)`.** A "50% off" sale on
Creator would net $3.07 — still profitable, but it trains the customer to wait for sales. The
floor exists to protect the price anchor, not just the margin.

## 4. The tiers

| | Free | Creator $6.99/mo · $59/yr | Studio $14.99/mo · $129/yr | Lifetime $99 once |
| --- | --- | --- | --- | --- |
| Exports / month | **3** | Unlimited | Unlimited | Unlimited |
| Max resolution | **720p** | 1080p | 2160p (4K) | 1080p |
| Watermark | **Yes** | No | No | No |
| Clip length | **90s** | Unlimited | Unlimited | Unlimited |
| Batch export | **No** | Yes | Yes | Yes |
| All 6 platforms in one pass | **No** | Yes | Yes | Yes |
| Saved recipes | **1** | Unlimited | Unlimited | Unlimited |
| Brand kits | 1 | 3 | 20 | 3 |
| Local API / CLI | No | No | Yes | No |
| Priority support | No | No | Yes | No |

**Why the free tier is shaped this way.** It has to be *limited* but not *insulting*. A user can
do a real job with it — full editor, all caption styles, all six aspect ratios, real 720p export,
three times a month. What they cannot do is run a business on it. The watermark is the visible
nudge; the export cap is the hard wall; the 90s clip limit makes the free tier useless for the
long-form-to-shorts workflow that is the product's whole point.

Three exports a month is deliberate. It is enough to form a habit (three posts is roughly a week
of a real posting schedule) and small enough that anyone doing this seriously hits the wall within
their first session. The paywall arrives at the moment of maximum intent — right after they have
seen their own clip come out looking good.

**Why Lifetime exists.** It converts the people who will never subscribe (they hate subscriptions
on principle) into cash today. $99 nets $95.14 in a single charge with no churn risk. It is priced
above a year of Creator ($59) so it never cannibalises the subscription.

## 5. The annual plan, honestly

`node tools/make-key.mjs economics` prints:

```
monthly x12 nets      $77.26/yr   (12 charges, 12 chances to cancel)
annual nets           $56.58 up front  (1 charge)
net difference        $-20.68/yr  <- what you trade for the lock-in
card fees saved       $4.20/yr
customer saves        $24.88 (30%)
```

Annual nets **less per year** than monthly if the customer would have stayed all twelve months.
The $4.20 of saved card fees does not cover the $24.88 discount. So annual is not a margin play —
it is a **churn bet**: $56.58 guaranteed today versus $77.26 that might stop in month two. For an
indie product where most subscribers leave within 90 days, that bet usually wins. It is also cash
now, which matters more than a slightly larger number later.

This is stated in the app's pricing page and in the CLI output. Do not let anyone "fix" the copy
to claim annual nets more — it doesn't, and a pricing page that lies to its owner is worse than no
pricing page.

## 6. Paywall enforcement

All gates live in `Entitlements.can(action)` in `web/js/core/licensing.js`. The UI asks, the UI
never decides. Current gates:

| Action key | Free behaviour |
| --- | --- |
| `export` | Blocked at 0 remaining monthly exports |
| `resolution` | Anything above 720p is locked |
| `watermark` | Forced on |
| `batch` | Batch export button disabled, labelled "Paid" |
| `allPlatforms` | "Export all platforms" locked; single-platform export still allowed |
| `clipLength` | Clips over 90s cannot be exported |
| `recipe` | Only the first saved recipe is kept |

When a gate blocks, `openPaywall(reason)` shows the reason and the upgrade path — never a silent
failure. The export counter is consumed **only after a successful export**, so a failed render
never costs the user a credit.

Licence keys are offline: `CT-<PLAN>-<SERIAL>-<CHECKSUM>`, where the checksum is an FNV-1a hash of
`plan:serial` and the serial is random per customer. There is no licence server, so there is no
licence server to run, breach, or pay for. The trade-off is that a determined user can crack a
client-side check — acceptable, because our marginal cost per user is zero and the people who
crack it were never going to pay. The people who will pay are the ones who value the time saved.

## 7. Owner runbook

```bash
cd cliptheory

# What a plan actually nets after fees
node tools/make-key.mjs economics

# Lowest price that still nets a target (the discount floor)
node tools/make-key.mjs discount 6.99 4.00

# Mint a licence key for a paying customer
node tools/make-key.mjs key creator        # → CT-CREATOR-XXXX-XXXX
node tools/make-key.mjs key studio 5       # five keys at once

# Plan table
node tools/make-key.mjs plans
```

**To take money**, create Stripe Payment Links for each paid plan and paste the URLs into
`web/js/config.js` under `paymentLinks`. That is the entire backend. When a payment lands, mint a
key and email it. Optionally, set the Payment Link's "after payment" redirect to a page that
explains the key is on its way.

**Costs to expect**: hosting (free tier is fine), a domain (~$12/yr), Stripe's per-charge fee.
Nothing else. There is no server to keep alive.

## 8. What would break this model

- **Adding cloud rendering.** It would introduce a GPU bill and force per-minute pricing. Don't,
  unless a specific enterprise customer is paying enough to cover it.
- **Adding accounts/sync.** A login means a database means a bill. Licence keys avoid it.
- **Free-tier abuse.** Because keys are offline, one key can be shared. Acceptable at this scale;
  if it becomes a problem, the fix is a cheap server-side check on a single endpoint, not a rewrite.
