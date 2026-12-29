# Clip Theory

Turn long videos into vertical, captioned, ready-to-post clips — **entirely on the user's device**.

No upload. No cloud render queue. No per-minute metering. No server to pay for.

This repository contains the full redevelopment: a browser-side video editor that ships as a
**web app**, a **desktop app** (Tauri 2) and a **mobile app** (Capacitor 6), plus the pricing,
paywall and licence-key tooling that lets it earn money with zero backend.

---

## Why it is built this way

Everything runs client-side: decoding, trimming, reframing, captioning and encoding all happen in
the browser via `<canvas>`, Web Audio and `MediaRecorder`. That single decision produces the whole
product:

- **It is fast.** No upload, no queue, no download. Export time ≈ clip length.
- **It is private.** Footage never leaves the machine. That is a feature people pay for.
- **It costs nothing to run.** Our only recurring cost is serving ~120 KB of static files.
  Every dollar of net revenue is profit, which is why we can charge $6.99 where cloud tools
  charge $15–29.

See [`docs/RESEARCH.md`](docs/RESEARCH.md) for the competitor research behind the feature set and
[`docs/MONETIZATION.md`](docs/MONETIZATION.md) for the cost model, tier table and fee math.

---

## Repository layout

```
cliptheory/
├── web/                     ← the app. one codebase, all three platforms
│   ├── index.html
│   ├── css/app.css          ← design system
│   ├── css/extra.css        ← components + mobile chrome
│   └── js/
│       ├── app.js           ← entry point, routing, pricing render
│       ├── editor.js        ← editor controller (bin / preview / timeline / inspector)
│       ├── ui.js            ← modals, paywall, plan UI
│       ├── config.js        ← ← ← put your Stripe Payment Links here
│       └── core/
│           ├── timeline.js  ← project model, trim/split/move/merge, undo/redo
│           ├── engine.js    ← canvas render loop + audio graph + MediaRecorder export
│           ├── captions.js  ← 4 caption styles, word-level highlight, SRT/VTT
│           ├── scoring.js   ← explainable clip scoring (audio energy envelope)
│           ├── reframe.js   ← 9:16 / 1:1 / 16:9, motion-centroid tracking
│           ├── presets.js   ← platform presets, resolutions, caption styles, recipes
│           ├── licensing.js ← plans, paywall gates, fee-aware pricing, offline keys
│           └── publish.js   ← native share sheet, deep links, Capacitor adapter
├── desktop/                 ← Tauri 2 shell (wraps ../web)
├── mobile/                  ← Capacitor 6 shell (wraps ../web)
├── tools/
│   ├── make-key.mjs         ← owner tooling: mint keys, check economics
│   ├── smoke-test.mjs       ← 32 browser assertions (free tier)
│   ├── smoke-paid.mjs       ← 10 browser assertions (paid tier)
│   ├── make-media.mjs       ← generates a test clip
│   └── mobile-shot.mjs      ← 390×844 layout check
└── docs/
    ├── RESEARCH.md
    └── MONETIZATION.md
```

There is **no build step**. The web app is plain ES modules — edit a file, refresh the browser.

---

## Run it

```bash
cd cliptheory
npm run serve          # → http://localhost:8080
```

That is the whole setup. Drop in a video and start editing.

### Tests

The browser tests use `playwright-core` and a local Chromium.

```bash
npm install            # pulls playwright-core
npx playwright-core install chromium   # or point CHROME= at an existing Chrome

npm run media          # generates .tmp/test.webm (a 9s synthetic clip)
npm test               # 32 assertions: landing, editor, export, quota, paywall, keys
npm run test:paid      # 10 assertions: Studio, trim/split/undo, 4K, 6-platform batch
npm run test:mobile    # 390×844 layout + overflow check
```

`npm test` covers the money path end to end: it exports a real MP4, checks the file is non-empty,
checks the free-tier counter decrements, checks the paywall blocks the fourth export, checks 1080p
is locked, activates a licence key, and checks a forged key is rejected.

---

## Taking money (zero backend)

1. Create a **Stripe Payment Link** for each plan/cycle (Creator monthly, Creator annual, Studio
   monthly, Studio annual, Lifetime).
2. Paste the URLs into `web/js/config.js`:

   ```js
   export const CONFIG = {
     paymentLinks: {
       creator_month: 'https://buy.stripe.com/…',
       creator_year:  'https://buy.stripe.com/…',
       studio_month:  'https://buy.stripe.com/…',
       studio_year:   'https://buy.stripe.com/…',
       lifetime:      'https://buy.stripe.com/…',
     },
     supportEmail: 'you@example.com',
   };
   ```

3. When a payment lands, mint a key and send it:

   ```bash
   node tools/make-key.mjs key creator        # → CT-CREATOR-7K2M-4XQ9
   node tools/make-key.mjs key studio 5       # five keys
   ```

4. The customer pastes the key into **Upgrade → I have a key**. It activates offline.

Keys look like `CT-<PLAN>-<SERIAL>-<CHECKSUM>`, where the checksum is an FNV-1a hash of
`plan:serial`. Serials are random per customer, so no two customers share a key.

### Owner commands

```bash
node tools/make-key.mjs economics              # what each plan nets after Stripe fees
node tools/make-key.mjs discount 6.99 4.00     # lowest price that still nets $4 → $4.46 (36% max)
node tools/make-key.mjs plans                  # the tier table
```

**Never discount below the printed floor.** The floor is derived from Stripe's 3.6% + $0.30, so a
price above it is guaranteed profitable. See `docs/MONETIZATION.md` §3.

---

## The tiers

| | Free | Creator $6.99/mo · $59/yr | Studio $14.99/mo · $129/yr | Lifetime $99 |
| --- | --- | --- | --- | --- |
| Exports / month | 3 | Unlimited | Unlimited | Unlimited |
| Resolution | 720p | 1080p | 4K | 1080p |
| Watermark | Yes | No | No | No |
| Clip length | 90s | Unlimited | Unlimited | Unlimited |
| Batch + all 6 platforms | No | Yes | Yes | Yes |
| Recipes | 1 | Unlimited | Unlimited | Unlimited |
| Local API / CLI | No | No | Yes | No |

Every gate is enforced in `Entitlements.can()` in `web/js/core/licensing.js` — one place, so the UI
cannot drift from the policy. The export counter is only consumed after a **successful** export.

---

## What the editor does

**Timeline.** Multi-clip, trim in/out, split at playhead, reorder, duplicate, merge, delete. Full
undo/redo with coalesced history (dragging a slider is one undo step, not fifty).

**Preview.** Live canvas render at the project's aspect ratio, 9:16 / 1:1 / 16:9 / 4:5.

**Reframe.** Motion-centroid tracking follows the subject even when it isn't a face (hands,
products, gameplay). Optional `FaceDetector` fast path when the browser has it.

**Captions.** Four styles (Bold Pop, Clean White, Karaoke, Editorial) with word-level highlighting.
Import SRT/VTT, or paste a script and let it distribute words across the timeline. Brand colours
override the style's colours. Export captions as SRT/VTT.

**Find moments.** Audio RMS energy envelope → speech density, vocal dynamics, loudness, emphasis
peaks and clip length are scored into a 0–100 rating. **Every score comes with its reasons**, so
when you disagree you can see why and overrule it. This is the deliberate opposite of an opaque
"virality score".

**Export.** Real MP4 (or WebM) via `MediaRecorder`, with an audio graph that mixes the source
audio. A watchdog detects a stalled playback (autoplay blocked) and tells the user to click Export
again rather than hanging forever.

**Publish.** Native share sheet with the file attached (`navigator.share` on web, Capacitor
Share + Filesystem on mobile), falling back to per-platform deep links. Platforms: TikTok,
Instagram Reels, Facebook Reels, YouTube Shorts, X, LinkedIn.

**Batch.** Export the same clip at all six platform aspect ratios in one pass (paid).

**Recipes.** Save a look — aspect, style, brand colours, caption settings — and reapply it in one
click. Stored locally.

---

## The three platforms

**Web** — the acquisition surface. Zero install, instant, and free to serve. This is the version
that can be tried without us losing money.

**Desktop** (`desktop/`, Tauri 2) — the power surface. Native window, native file dialogs, no
browser sandbox limits, and the natural home for the roadmap items that only make sense locally:
native FFmpeg export, a batch queue, watch folders, and a local API/CLI (the Studio perk).
See [`desktop/README.md`](desktop/README.md).

**Mobile** (`mobile/`, Capacitor 6) — the publishing surface. The point is the share sheet: export
a clip and hand it straight to TikTok, Instagram or Facebook without a download-and-reupload round
trip. See [`mobile/README.md`](mobile/README.md).

Both shells point at `../web` — there is no forked copy of the app to maintain.

---

## Design notes

- **Dark, violet-to-cyan, one accent.** Chosen to read as a creative tool, not a utility.
- **No external dependencies in the app.** No framework, no CDN, no font fetch. It loads offline
  and it loads instantly.
- **Print-friendly CSS** is not needed here, but the layout is built with CSS grid and clamp() so
  it holds from 390px to 4K.
- **Mobile** gets a dedicated ≤680px block: the nav becomes a full-width row, the transport wraps
  with the scrub bar on its own line, and the preview caps at 46vh so the timeline stays reachable.

---

## Known limits (honest list)

- **Export speed is device-bound.** A slow phone will export slowly. That is the price of having no
  server, and it is the right trade.
- **`MediaRecorder` is real-time.** A 60s clip takes ~60s to export. A future WebCodecs backend
  (the registry in `engine.js` is already pluggable) would make it faster than real time.
- **Offline licence keys can be shared.** Acceptable at this scale — marginal cost per user is
  zero. If it becomes a problem, the fix is one server-side check in `Entitlements.activate()`,
  not a rewrite.
- **macOS WKWebView** does not honour `<a download>` the way Chromium does. The desktop README
  documents the dialog/fs plugin fix.
