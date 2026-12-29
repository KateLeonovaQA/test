# Clip Theory — Lovable handoff

This folder is a **self-contained, optional** package for pasting Clip Theory into an AI
builder such as Lovable, Bolt, Replit, v0 or Cursor. It is not required to run, ship or
sell the app — the real project lives in this repository and runs from a static host.

Read this file before you upload anything.

---

## The one rule

**Do not port Clip Theory to React.**

Clip Theory is plain ES modules: no build step, no framework, no dependencies, no
backend, no CDN. That is not an accident — it is what makes the app a single 127 KB HTML
file that runs from a double-click and costs nothing to host.

Lovable generates React + Vite + Tailwind. If you hand it the source tree, it will try to
rewrite the app into components. That rewrite loses the zero-build property, adds a
pipeline, and buys you nothing. So don't hand it the source tree.

Hand it **`index.html`** (the whole app, already built) and treat it as an opaque asset.

---

## How to use this package

**Step 1 — upload two files.** In a new Lovable project, attach:

| File | Size | Why |
| --- | --- | --- |
| `index.html` | ~127 KB | the working app, as a static asset |
| `REBUILD_PROMPT.md` | ~16 KB | the full spec, if you ever do need a rebuild |

Both are far under Lovable's limits (see the table below).

**Step 2 — paste this prompt.**

> This project is a marketing shell around an existing application. The application
> itself is `index.html` — a single self-contained file with all CSS and JS inlined.
>
> Put `index.html` in `public/cliptheory/index.html` and serve it unchanged at
> `/app`. Do **not** read, refactor, port or "modernise" it. Do not convert it to React.
> Do not add dependencies to it. It is a build artefact and must stay byte-identical.
>
> Your job is only the marketing site around it: a landing page at `/` that links to
> `/app`, and a pricing section. Match the app's dark palette — background `#0b0b12`,
> surface `#14141f`, primary `#7c5cff`, accent `#22d3ee`, text `#ffffff`.
>
> Pricing to display, exactly: Free $0; Creator $6.99/mo or $59/yr; Studio $14.99/mo or
> $129/yr; Lifetime $99 once. Add one line under the table: "Payments are processed by
> Stripe; 3.6% + $0.30 per charge." Do not invent other tiers, trials or discounts.

**Step 3 — link the buttons to your Stripe Payment Links.** The app's own Buy buttons
read their URLs from `web/js/config.js`. The marketing shell should point at the same
links, or simply link to `/app`.

---

## Limits this package respects

| Lovable limit | Ours | Status |
| --- | --- | --- |
| 10 MB per-file code commit | `index.html` 127 KB | ✅ 78× under |
| Text files > 1 MB not previewable in chat | both files < 200 KB | ✅ |
| ZIP preview lists only first 100 files | we ship 2 files, no zip needed | ✅ |
| 20 MB per attachment (Free) | largest is 127 KB | ✅ |
| 10 attachments per message | we need 2 | ✅ |
| 15 MB total image payload per prompt | we send no images | ✅ |
| Cloud Storage 2 GB default | we store nothing | ✅ not used |
| Free: 5 credits/day, 30/month cap | 2 files + 1 prompt | ✅ ~1–2 credits |
| Free: no "Edit code" / "Download code" | we never need to download from Lovable | ✅ |

The last two are why this package exists: **on the Free plan you cannot download your
own code**, and a full rebuild would burn most of a 100-credit Pro month. Uploading one
built file and asking for a marketing shell costs a couple of credits and keeps the
source of truth in your own repository.

---

## What to ask Lovable to do — and what not to

**Good asks** (cheap, low-risk, genuinely useful):

- landing page layouts and hero copy variations
- a pricing section that matches the app's palette
- an FAQ / comparison page against OpusClip, Klap, Vizard
- SEO metadata, Open Graph images, a changelog page
- a "how it works" three-step section

**Bad asks** (expensive, and they break things):

- "rebuild this app in React" — loses zero-build, costs a month of credits
- "add authentication" — there is no server and no accounts; keys are offline
- "add a backend / database" — the entire cost model is that there isn't one
- "optimise the video export" — the export pipeline is browser-native; a rewrite would
  break the audio graph
- "refactor the CSS into Tailwind" — 537 lines of hand-tuned CSS, and Tailwind adds a
  build step

---

## If you ever want Lovable to be the production home

The trade is explicit, so write it down before you make it:

1. **$25/month minimum** (Pro) — otherwise you cannot download your own code.
2. **Credit-metered iteration** — Build mode runs ~0.5–2+ credits per task, and long
   runs pause at a 20-credit check-in. A rebuild of a ~3,000-line app plausibly eats
   most of a 100-credit month.
3. **A React port** — the app stops being one file, gains a build pipeline, and can no
   longer be handed to someone as an attachment.

You already have the thing this would buy you. Recommendation: use Lovable as a
**skinning and prototyping tool**, keep the app in your repo and on your static host.

---

## Where the real project lives

```
web/          the app — plain ES modules, no build step
desktop/      Tauri 2 shell
mobile/       Capacitor 6 shell
tools/        key minting, pricing math, tests, bundler
docs/         RESEARCH.md, MONETIZATION.md, this file
dist/         the built distribution package
```

Run it: `npm run serve` → http://localhost:8080
Test it: `npm test` (32 assertions), `npm run test:paid`, `npm run test:standalone`
Mint a key: `node tools/make-key.mjs creator`
