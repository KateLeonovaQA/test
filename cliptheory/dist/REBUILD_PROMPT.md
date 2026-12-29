# Clip Theory — rebuild specification

> **How to use this file.** Paste this whole document into a builder app (Lovable, Bolt,
> Replit Agent, v0, Cursor, Claude Code, ChatGPT) as the prompt, or attach it alongside
> `clip-theory-standalone.html` as the reference implementation. It is written to be
> self-sufficient: an agent that has never seen the original can rebuild it from this.
>
> If the builder accepts a single file, give it `clip-theory-standalone.html` and say
> "reproduce this app, keeping its structure". If it accepts a repo, give it
> `clip-theory-source.zip`.

---

## 1. The brief, in one paragraph

Build **Clip Theory**: a video clipping app that turns long videos into vertical,
captioned, ready-to-post clips. Every part of the pipeline — decoding, trimming,
reframing, captioning, encoding — runs **in the browser on the user's device**. Nothing
is uploaded, there is no server, no database, no build step, no framework, and no
external dependencies. The app is a premium dark-mode editor with a landing page, a
pricing page, a paywall, and a licensing system that works offline. It must be
genuinely shippable and genuinely monetisable: the free tier is useful but gated.

## 2. Hard constraints (do not violate these)

1. **No server, no backend, no database.** All state lives in `localStorage`.
2. **No upload.** The user's video file must never leave the page.
3. **No build step.** Plain ES modules loaded with `<script type="module">`. No bundler
   required to run.
4. **No framework.** No React/Vue/Svelte. No CDN. No web fonts. No npm runtime deps.
5. **No external network requests at runtime.** The app must work offline once loaded.
6. **The paywall is enforced in one place.** A single `Entitlements.can(action)` method.
   The UI asks; the UI never decides.
7. **Every number that touches money must be computed, never hard-coded in copy.**

## 3. Design system

Copy these tokens exactly — the look is the product.

```css
:root {
  --bg: #07070d;              /* near-black with a violet cast */
  --bg-2: #0b0b14;
  --panel: rgba(255,255,255,.038);
  --panel-2: rgba(255,255,255,.06);
  --border: rgba(255,255,255,.085);
  --border-strong: rgba(255,255,255,.16);
  --text: #e9eaf2;
  --muted: #8b8fa6;
  --dim: #5f6379;
  --accent: #7c5cff;          /* violet */
  --accent-2: #22d3ee;        /* cyan */
  --good: #34d399;
  --warn: #fbbf24;
  --bad: #f87171;
  --radius: 14px;
  --radius-sm: 9px;
  --shadow: 0 18px 50px rgba(0,0,0,.55);
  --grad: linear-gradient(120deg, #7c5cff 0%, #a78bfa 45%, #22d3ee 100%);
  --font: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
```

Body background: `--bg` plus two large radial gradients — violet at top-left
(`rgba(124,92,255,.20)`), cyan at top-right (`rgba(34,211,238,.14)`). Cards are
`--panel` with a 1px `--border` and `backdrop-filter: blur(...)`. Headline text uses
`--grad` with `background-clip: text`. Buttons: primary = `--grad` with dark text;
secondary = `--panel-2` with `--border-strong`.

**Layout**: 1440px max content width, CSS grid. The editor is a 3-column grid:
media bin (260px) | preview + transport + timeline (1fr) | inspector (340px).

**Mobile (≤680px)**: the topbar nav becomes a full-width second row (this is essential —
without it phone users are stranded in the editor with no way out), the transport wraps
with the scrub bar on its own line, `#preview { max-height: 46vh }`, tabs and modal
padding shrink.

## 4. File layout

```
web/
├── index.html          all views in one document; views toggled by class
├── css/app.css         design system
├── css/extra.css       components + the ≤680px block
└── js/
    ├── app.js          entry: initEditor(), refreshPlanUI(), renderPricing()
    ├── editor.js       editor controller — the biggest file (~950 lines)
    ├── ui.js           $, $$, ent, toast, modals, paywall, upgrade
    ├── config.js       CONFIG.paymentLinks (Stripe URLs go here)
    └── core/
        ├── timeline.js   project model + undo/redo
        ├── engine.js     canvas render loop + audio graph + MediaRecorder export
        ├── captions.js   4 styles, word-level highlight, SRT/VTT
        ├── scoring.js    explainable clip scoring
        ├── reframe.js    aspect crop + motion-centroid tracking
        ├── presets.js    platforms, resolutions, caption styles, recipes
        ├── licensing.js  plans, fees, gates, offline keys
        └── publish.js    share sheet + deep links
```

## 5. Data model

```js
project = {
  id, name,
  media: [{ id, name, file, url, width, height, duration, thumb }],
  clips: [{ id, mediaId, inPoint, outPoint, focus: { x, y } }],   // x,y in 0..1
  style: {
    aspect: '9:16' | '1:1' | '16:9' | '4:5',
    captionStyleId: 'bold-pop' | 'clean-white' | 'karaoke' | 'editorial',
    captionEnabled, captionPosition: 'bottom' | 'top',
    brand: { primary, accent, text, font },
    watermark: boolean,
  },
  captions: [{ id, start, end, text, words: [{ text, start, end }] }],
}
```

`ASPECTS = { '9:16': {w:9,h:16}, '1:1': {w:1,h:1}, '16:9': {w:16,h:9}, '4:5': {w:4,h:5} }`.

**Undo/redo** lives in `ProjectStore`: `subscribe(fn)`, `commit(mutator)`,
`commitWith(key, mutator)` (coalesces consecutive edits with the same key within 700ms
into one undo step — this is what makes slider drags one undo, not fifty), `undo()`,
`redo()`, `canUndo()`, `canRedo()`. Snapshots are JSON clones.

## 6. The export pipeline (the heart)

This is the part that must be right. Do not substitute a library.

1. Create an offscreen `<canvas>` at the output size.
2. `canvas.captureStream(fps)` → a `MediaStreamTrack`.
3. Build an audio graph: `AudioContext` → `createMediaElementSource(videoEl)` →
   `createMediaStreamDestination()`. Take `dest.stream.getAudioTracks()[0]` and add it
   to the stream. **This is what gets audio into the file** — `captureStream()` alone
   produces a silent video.
4. `new MediaRecorder(stream, { mimeType: pickMime(), videoBitsPerSecond })`.
   `pickMime()` should probe `video/mp4;codecs=avc1` → `video/webm;codecs=vp9` →
   `video/webm`. `bitrateFor(shortEdge)` ≈ 2.5 Mbps at 720p scaling with resolution.
5. Drive playback: seek the `<video>` to the clip's `inPoint`, `play()`, and on each
   `requestAnimationFrame` draw the current frame to the canvas (cropped to the target
   aspect, offset by the clip's `focus`), then draw the active caption and the watermark.
6. Stop when the timeline's total duration has elapsed.
7. `recorder.stop()` → `new Blob(chunks)`.

**A stall watchdog is mandatory.** Browsers block `play()` without a user gesture. If
the video does not advance for 6 seconds, reject with a message telling the user to
click Export again so the browser allows audio playback. Without this the export hangs
forever and the user has no idea why.

**Pluggable backends**: keep `registerBackend(name, fn)` / `getBackend(name)` so a
WebCodecs path can be dropped in later for faster-than-real-time encoding.

## 7. Captions

Four styles: **Bold Pop** (heavy uppercase, coloured highlight pill), **Clean White**
(minimal, white on a soft shadow), **Karaoke** (word-by-word fill), **Editorial**
(serif, lower-third). Each style is an object in `CAPTION_STYLES` with font, size
ratio, weight, colours, stroke, background and a `highlight` colour.

`drawCaption(ctx, W, H, project, t)`:
- find the active cue via `activeCaption(captions, t)`
- wrap text to the canvas width, position at top or bottom
- for the active word, draw a rounded pill behind it in `brand.accent` (falling back to
  the style's highlight colour) and switch that word's text colour to a contrasting
  colour (`textOn(hex)` — luminance-based black/white)
- respect `brand.primary` / `brand.accent` / `brand.text` overrides so a user's brand
  colours apply to captions, not just to the UI

`parseCaptions(text)` must accept **SRT, WebVTT and plain script text**. `toSRT()` for
export. "From script" splits text into ~7-word chunks weighted by character length and
distributes them across the timeline duration, generating word timings.

## 8. Explainable clip scoring (the differentiator)

Do **not** build an opaque "virality score". Build this instead:

1. `decodeAudio(file)` → `AudioBuffer` via `AudioContext.decodeAudioData`.
2. `energyEnvelope(buffer, hop=0.1)` → per-100ms RMS energy, normalised, plus
   `mean`, `std`, `peak` and the envelope array.
3. `scoreWindow(envInfo, start, end, sweet=[18,62])` → a 0–100 score built from five
   named components: **speech density** (fraction of frames above the noise floor),
   **vocal dynamics** (std/mean — energy variation), **loudness** (mean vs. peak),
   **emphasis peaks** (count of local maxima), **clip length** (fit to the sweet spot).
4. `findMoments(envInfo, {minLen, maxLen, top})` slides a window and returns the top
   windows **with a `reasons` array of human-readable strings** — e.g. "Speech density
   0.82 — dense talking", "Clip length 34s — inside the 18–62s sweet spot".

**Scale the window to the media.** A 9-second clip must still produce a moment: use
`lo = min(minLen, max(3, total*0.5))`, `hi = min(maxLen, max(lo, total*0.9))`,
`step = max(1, lo*0.5)`, and return `[]` if `total < 2`. Hard-coding `minLen = 18`
silently returns nothing on short clips.

## 9. Reframe

`cropRect(srcW, srcH, targetAspect, focus)` returns the source rectangle to draw.
`MotionTracker` does frame differencing on a small offscreen canvas, computes the
motion centroid, and smooths it (exponential moving average) so the crop follows the
subject without jitter. This works on hands, products, gameplay and pets — not just
faces. Optionally use `FaceDetector` when the browser exposes it, as a fast path.

## 10. Monetization — the exact numbers

```js
FEES = { percent: 0.036, fixed: 0.30 }   // Stripe card 2.9%+$0.30, Billing +0.7%
```

```js
PLANS = {
  free:     { price: 0,     annual: 0,   limits: { exportsPerMonth: 3, maxResolution: 720,
              watermark: true, batch: false, allPlatforms: false, maxClipSeconds: 90,
              recipes: 1, brandKits: 1, fastRender: false } },
  creator:  { price: 6.99,  annual: 59,  limits: { exportsPerMonth: Infinity, maxResolution: 1080,
              watermark: false, batch: true, allPlatforms: true, maxClipSeconds: Infinity,
              recipes: Infinity, brandKits: 3, fastRender: true } },
  studio:   { price: 14.99, annual: 129, limits: { exportsPerMonth: Infinity, maxResolution: 2160,
              watermark: false, batch: true, allPlatforms: true, maxClipSeconds: Infinity,
              recipes: Infinity, brandKits: 20, fastRender: true } },
  lifetime: { price: 99,    annual: 99,  limits: /* same as creator */ },
}
```

**Fee-aware pricing** (must be implemented, not faked):

```js
netRevenue(price)      = price - (0.036*price + 0.30)
feesOn(price)          = 0.036*price + 0.30
minPriceForNet(target) = (target + 0.30) / 0.964
maxDiscount(listPrice, floorNet) = 1 - minPriceForNet(floorNet)/listPrice
```

`node tools/make-key.mjs discount 6.99 4.00` → floor **$4.46**, max discount **36%**,
recommended **$4.47**. **Never discount below the floor.**

**`annualAdvantage(plan)` must be honest.** Annual nets *less* per year than monthly if
the customer stays all 12 months (Creator: $56.58 vs $77.26, a $20.68 difference; the
$4.20 of saved card fees does not cover the $24.88 discount). Return
`{ monthlyNetPerYear, annualNet, feesSaved, netDifference, savingsForUser, discountPct }`
and say so in the UI and the CLI. It is a churn bet and a cash-now play, not a margin
play.

**Gates** — `Entitlements.can(action)`:

| action | free |
|---|---|
| `export` | blocked at 0 remaining monthly exports |
| `resolution` | >720p locked |
| `watermark` | forced on |
| `batch` | disabled, labelled "Paid" |
| `allPlatforms` | locked (single-platform still allowed) |
| `clipLength` | clips >90s cannot export |
| `recipe` | only 1 saved |

Consume the export counter **only after a successful export** — a failed render must
not cost the user a credit.

**Offline licence keys**: `CT-<PLAN>-<SERIAL>-<CHECKSUM>`.
`checksum(seed)` = FNV-1a 32-bit over `plan:serial`, base36, uppercase, last 4 chars,
padded. `randomSerial()` = 4 chars from `23456789ABCDEFGHJKMNPQRSTUVWXYZ` (no ambiguous
glyphs) via `crypto.getRandomValues`. **Serials must be random per customer** — a
deterministic key means every customer gets the same key. `activate(key)` validates the
format *and* the checksum and returns a reason string on failure.

## 11. Publishing

Six platforms: **TikTok, Instagram Reels, Facebook Reels, YouTube Shorts, X, LinkedIn** —
each with `{ id, name, aspect, maxDuration, captionLimit, color, note }`.

Share chain, in order:
1. `navigator.share({ files: [file] })` when `navigator.canShare({ files })` — web.
2. **Capacitor**: `globalThis.Capacitor.isNativePlatform()` → write the blob to
   `Filesystem.writeFile({ path, data: base64, directory: 'CACHE' })` then
   `Share.share({ files: [uri] })` — mobile.
3. Fall back to opening the platform's upload URL.

`registerPublisher(id, fn)` lets a native shell override any platform.

## 12. UI structure

One `index.html`, three views toggled by a class:

- `#view-home` — hero, dropzone (`#dropzone`, `#dzPick`, `#heroStart`), 6 feature cards,
  3 platform cards, 3 how-it-works cards, trust row.
- `#view-editor` — `#binList`, `#preview` (canvas 540×960), transport
  (`#btnPlay`, `#btnPrev`, `#tcNow`, `#tcTotal`, `#scrub`, `#btnSplit`), `#timeline`
  with `#tlMeta`, `#btnUndo`, `#btnRedo`, and an inspector `#tabs` with 5 panes:
  **Clip / Style / Captions / Moments / Export**.
- `#view-pricing` — `#pricingGrid` (4 cards), `#feeNote` (the computed fee math),
  a comparison table with a "Platforms" row naming all six.

Topbar: brand, nav (Home / Editor / Pricing), `#planPill` (e.g. "Free · 3 exports left"),
`#btnUpgrade`. Hidden `#fileInput`, `#playerVideo`, `#toast`, `#modalRoot`.

**Keyboard**: Space = play/pause, Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y = undo/redo, S = split,
Delete = delete clip, ←/→ = seek.

## 13. Acceptance criteria

The build is done when all of these pass in a real browser with **zero console errors**:

1. Landing renders; 6 feature cards; plan pill shows "Free · 3 exports left".
2. Pricing renders 4 cards; the fee note contains "3.6%" and "$0.30" and explains annual.
3. Importing a video adds it to the bin and creates a clip on the timeline.
4. The preview canvas has non-black pixels and is 9:16 by default (540×960).
5. "Find moments" returns ≥1 moment, each showing a score **and reasons**.
6. Clicking a moment adds a second clip.
7. Pasting a script and clicking "From script" produces caption cues.
8. Export produces a non-empty MP4; the status reports size, resolution and watermark.
9. Download fires with a file >10 KB.
10. After 3 exports the paywall blocks the 4th.
11. 1080p is locked on free; batch is labelled "Paid".
12. A valid key activates Creator; a forged key is rejected with a reason.
13. Studio unlocks 4K; batch export produces 6 files covering all six platforms.
14. Trim, split, undo and redo all work.
15. At 390×844 there is no horizontal overflow and no page errors.

## 14. Do not do these

- Do not add a backend, login, database or cloud render. It breaks the cost model
  (zero marginal cost) and the privacy promise.
- Do not meter by source minutes. Flat pricing is the differentiator.
- Do not show a "virality score" without reasons.
- Do not make the free watermark a giant banner across the subject — it must be a small
  legible corner mark. The export cap is the hard wall; the watermark is the reminder.
- Do not use a build step, a framework, or a CDN.
- Do not hard-code prices into copy — read them from `PLANS`.

## 15. Owner tooling (ship this too)

```
node tools/make-key.mjs economics            # per-plan net after fees
node tools/make-key.mjs discount 6.99 4.00   # discount floor
node tools/make-key.mjs key creator          # mint a key
node tools/make-key.mjs plans                # tier table
```

To take money: create Stripe Payment Links, paste the five URLs into
`web/js/config.js` under `paymentLinks`, mint a key per payment, email it. No webhook,
no server, no monthly bill.
