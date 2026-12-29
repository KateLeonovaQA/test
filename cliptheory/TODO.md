# Clip Theory — roadmap and handoff

**Status: shippable.** The app runs, exports video, gates the paywall, and takes money
once you paste Stripe links in. Everything below is *next*, not *missing*.

Last verified: 32/32 free-tier assertions, 10/10 paid-tier, 11/11 standalone, 390px
mobile layout clean, zero console errors.

---

## How to pick this up cold

```bash
cd cliptheory
npm install
npm run media            # generates .tmp/test.webm (9s, 640x360)
npm run serve            # → http://localhost:8080
npm test                 # 32 assertions — free tier
npm run test:paid        # 10 assertions — paid tier
npm run test:standalone  # 11 assertions — the single-file build
npm run test:mobile      # 390x844 layout check
npm run package          # rebuilds everything in dist/
```

If a test needs Chromium: `CHROME=/path/to/chrome npm test`. Default path is
`/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome`.

---

## 1. Money path — the only thing blocking revenue

- [x] Fee-aware pricing engine (`web/js/core/licensing.js`) — 3.6% + $0.30 effective
- [x] Discount floor: `node tools/make-key.mjs discount 6.99 4.00` → **$4.46** (36% max)
- [x] Paywall gates enforced in one place: `Entitlements.can(action)`
- [x] `paymentLink(plan, cycle)` builder in `web/js/config.js` — promo codes,
      `client_reference_id`, rejects non-https, never throws
- [ ] **Create the five Stripe Payment Links and paste them into `web/js/config.js`**
      (`creator_month`, `creator_year`, `studio_month`, `studio_year`, `lifetime`)
- [ ] Put a real address in `CONFIG.supportEmail`
- [ ] Set the Stripe Payment Link "after payment" message to show the licence key, or
      attach it to the receipt email
- [ ] Optional: create a Stripe promotion code, put it in `CONFIG.promoCode`

Until the links are set, the Buy buttons say *"Set link"* and toast a reminder — the app
does not break, it just can't charge.

**Minting a key for a paying customer:**

```bash
node tools/make-key.mjs key creator     # → CT-CREATOR-XXXX-XXXX
node tools/make-key.mjs economics       # what each plan nets after fees
```

---

## 2. Export speed — the biggest remaining product win

`MediaRecorder` is **real-time**: a 60s clip takes ~60s. That is the honest limit of the
current backend, and it is the one thing a competitor can beat us on.

- [ ] **WebCodecs export backend.** `engine.js` already has `registerBackend()` /
      `getBackend()` for exactly this. Plan: `VideoEncoder` (avc1 or vp9) fed from the
      same canvas, frames pushed as fast as the encoder accepts them, muxed to MP4/WebM.
      Needs a muxer — no dependencies allowed, so a minimal one has to be written or
      vendored. **This is the highest-value next task.**

      **Feasibility already checked** (Chromium 1217, `http://127.0.0.1` — note it is
      `undefined` on `about:blank`, so test on a real origin):
      `VideoEncoder.isConfigSupported()` → `avc1.42001f` ✅, `vp8` ✅,
      `vp09.00.10.08` ✅. `AudioEncoder` is also present.

      Suggested shape, to keep the risk contained:
      1. Buffer encoded chunks in memory, serialise the container once at the end — the
         project duration is known up front, so `Duration` can be written immediately and
         the Segment can use the unknown-size form (`0x01FFFFFFFFFFFFFF`) to avoid a
         second pass.
      2. WebM/EBML is the cheaper muxer to hand-write: `TimecodeScale` 1e6 (1 ms),
         `Tracks` with `CodecID` `V_VP9`/`V_VP8`, then `Cluster`s each opening on a
         keyframe with `SimpleBlock`s (track 1, int16 relative ms, keyframe flag 0x80).
      3. Audio is the fiddly part: Opus in WebM needs a 19-byte `OpusHead` as
         `CodecPrivate`, plus `CodecDelay`/`SeekPreRoll`. Do video-only first, then audio.
      4. Register it as a backend and **only use it when it succeeds** — keep the
         `MediaRecorder` path as the fallback for Safari < 17 and any encoder error.
      5. Memory ceiling: ~8 Mbps × 60 s ≈ 60 MB buffered. Cap or stream above that.
- [ ] Audio for the WebCodecs path: `AudioEncoder` (opus/aac) from the existing
      `MediaStreamDestination` graph, or offline `OfflineAudioContext` render.
- [ ] Fall back to `MediaRecorder` when `VideoEncoder` is unavailable (Safari < 17).

---

## 3. Desktop perks (Tauri 2 shell is already in `desktop/`)

The web app is feature-complete; the desktop build is where we can add things a browser
can't do. These are the differentiators that justify a desktop download.

- [ ] Native FFmpeg sidecar — hardware encode, faster than real time, no browser limits
- [ ] Batch queue that survives closing the window
- [ ] Watch folders — drop a file in, get clips out
- [ ] Local CLI / HTTP API on `127.0.0.1` (the Studio-tier perk)
- [ ] Build and sign: `cd desktop && npm run tauri build`

---

## 4. Mobile (Capacitor 6 shell is already in `mobile/`)

- [ ] `npx cap add android` / `npx cap add ios` — the native projects are gitignored
- [ ] Verify `navigator.share` with files on a real device (the `publish.js` chain
      already falls back to the Capacitor Share + Filesystem adapter)
- [ ] Test export on a mid-range Android — this is where real-time export hurts most,
      and where the WebCodecs backend would matter most
- [ ] Store listings, screenshots, privacy policy (we collect nothing — easy win)

---

## 5. Nice-to-have, in priority order

- [ ] **Explainable scoring, richer.** Currently audio RMS energy envelope. Adding
      on-screen text density and scene-cut frequency would sharpen the "why this clip"
      reasons, which is our main differentiator against opaque virality scores.
- [ ] **Caption word-level timing from forced alignment** instead of char-length
      weighting — better karaoke sync on fast speech.
- [ ] **Speaker diarisation** (energy + spectral clustering) so clips can be "all one
      speaker" — cheap heuristic, no model download.
- [ ] **Template gallery** — ship 4–6 starter recipes instead of an empty list.
- [ ] **Multi-track audio** (music bed with ducking).
- [ ] **Project import/export** as a `.ctproj` JSON file so users can move between
      devices without a server.

---

## 6. Things we deliberately did not do

Write these down so nobody "fixes" them later:

- **No backend, no accounts, no database.** The entire cost model is that there isn't
  one. Adding auth means adding a bill and a liability.
- **No build step in the app.** Plain ES modules. `esbuild` is used *only* to produce
  the single-file distribution bundle.
- **No framework, no CDN, no external requests.** The standalone HTML must run from
  `file://` with the network unplugged.
- **No upload of user media.** Ever. It never leaves the device — that is both the
  privacy story and the reason marginal cost per user is zero.
- **Offline licence keys can be shared.** Accepted at this scale; the fix, if it ever
  matters, is one server-side check inside `Entitlements.activate()` and nothing else.

---

## 7. Files worth knowing

| Path | What it is |
| --- | --- |
| `web/js/core/licensing.js` | plans, limits, fee math, discount floor, key format |
| `web/js/core/engine.js` | export pipeline, backend registry, stall watchdog |
| `web/js/core/scoring.js` | the explainable clip finder |
| `web/js/core/reframe.js` | motion-centroid crop tracking |
| `web/js/config.js` | **the only file you edit to start charging** |
| `tools/make-key.mjs` | mint keys, print economics, compute discount floors |
| `docs/MONETIZATION.md` | why the tiers are shaped this way, owner runbook |
| `docs/RESEARCH.md` | competitor landscape and the desirability drivers |
| `docs/LOVABLE.md` | how to use an AI builder without letting it rewrite the app |
| `dist/REBUILD_PROMPT.md` | full spec, for rebuilding from scratch |
