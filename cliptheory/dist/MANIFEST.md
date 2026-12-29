# Clip Theory — distribution package

Built 2026-12-29. Everything here is self-contained.

| File | Size | sha256 (first 16) |
| --- | --- | --- |
| `clip-theory-standalone.html` | 128 KB | `dacc4907014cf116` |
| `clip-theory-source.zip` | 2202 KB | `8f460596a5122a9d` |
| `REBUILD_PROMPT.md` | 16 KB | `145f19bbeb2d53d0` |
| `clip-theory-lovable.zip` | 45 KB | `fc3449aafbc58e50` |
| `lovable/LOVABLE.md` | 5 KB | `0a99cf6c2f136bea` |

## Which file do I use?

**`clip-theory-standalone.html`** — the whole app in one file (CSS + JS inlined, no
network, no dependencies). Double-click it and the editor runs. Use this to:
- hand the app to someone as a single attachment
- drop into a builder app that only accepts one HTML file
- archive a known-good build

**`clip-theory-source.zip`** — the full source tree: `web/` (the app), `desktop/`
(Tauri 2 shell), `mobile/` (Capacitor 6 shell), `tools/` (key minting, tests,
bundler), `docs/` (research + monetization). Unzip, then:

```bash
cd cliptheory
npm run serve        # → http://localhost:8080
```

No build step. Plain ES modules.

**`REBUILD_PROMPT.md`** — a complete specification of the app, written so an AI builder
can recreate it from scratch: design tokens, data model, the export pipeline, the
scoring algorithm, the exact pricing numbers, the paywall gates, the licence-key format,
and 15 acceptance criteria. Paste it into Lovable / Bolt / Replit / v0 / Cursor / Claude
Code as the prompt.

**`clip-theory-lovable.zip`** (and `lovable/`) — the optional package for AI builders
like Lovable, Bolt, Replit or v0: the built `index.html`, the spec, and `LOVABLE.md`,
which tells the builder in plain terms *not* to port the app to React. Upload the two
files, paste the prompt, and let it build only the marketing shell. Costs ~1–2 credits
instead of a rebuild. Not needed to run or sell the app.

## Taking money

```bash
node tools/make-key.mjs economics            # what each plan nets after Stripe fees
node tools/make-key.mjs discount 6.99 4.00   # lowest safe price → $4.46 (36% max)
node tools/make-key.mjs key creator          # mint a key for a paying customer
```

Create Stripe Payment Links, paste the five URLs into `web/js/config.js`, mint a key per
payment. No webhook, no server, no monthly bill.

## Verify it

```bash
npm install
npm run media            # generates .tmp/test.webm
npm test                 # 32 assertions — free tier
npm run test:paid        # 10 assertions — paid tier
npm run test:standalone  # 11 assertions — the single-file build
npm run test:mobile      # 390×844 layout check
```
