/**
 * Clip Theory — distribution packager.
 *
 * Produces, in dist/:
 *   clip-theory-standalone.html   one file, no dependencies, double-click to run
 *   clip-theory-source.zip        the whole source tree
 *   REBUILD_PROMPT.md             spec for an AI builder (hand-authored, kept as-is)
 *   MANIFEST.md                   what's in the package + sha256 of each file
 *
 * Usage:  node tools/package.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

const ROOT = path.resolve(import.meta.dirname, '..');
const DIST = path.join(ROOT, 'dist');
const ZIP = path.join(DIST, 'clip-theory-source.zip');

fs.mkdirSync(DIST, { recursive: true });

// 1. Rebuild the standalone file first.
execFileSync(process.execPath, [path.join(ROOT, 'tools/bundle.mjs')], { stdio: 'inherit' });

// 1b. Build the optional Lovable-ready package (standalone + spec + guardrails).
execFileSync(process.execPath, [path.join(ROOT, 'tools/lovable.mjs')], { stdio: 'inherit' });

// 2. Zip the source tree (exclude build artefacts, deps, and dist itself).
if (fs.existsSync(ZIP)) fs.rmSync(ZIP);
const excludes = [
  'node_modules', '.tmp', 'dist', 'desktop/src-tauri/target', 'desktop/src-tauri/gen',
  'mobile/android', 'mobile/ios', '.git', '.DS_Store',
];
const args = ['-r', '-q', ZIP, '.', '-x'];
for (const e of excludes) args.push(`${e}/*`, e);
execFileSync('zip', args, { cwd: ROOT, stdio: 'inherit' });

// 3. Manifest with checksums.
const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex').slice(0, 16);
const kb = (f) => (fs.statSync(f).size / 1024).toFixed(0);

const files = [
  'clip-theory-standalone.html', 'clip-theory-source.zip', 'REBUILD_PROMPT.md',
  'clip-theory-lovable.zip', 'lovable/LOVABLE.md',
];
const rows = files
  .filter((f) => fs.existsSync(path.join(DIST, f)))
  .map((f) => `| \`${f}\` | ${kb(path.join(DIST, f))} KB | \`${sha(path.join(DIST, f))}\` |`)
  .join('\n');

const manifest = `# Clip Theory — distribution package

Built ${new Date().toISOString().slice(0, 10)}. Everything here is self-contained.

| File | Size | sha256 (first 16) |
| --- | --- | --- |
${rows}

## Which file do I use?

**\`clip-theory-standalone.html\`** — the whole app in one file (CSS + JS inlined, no
network, no dependencies). Double-click it and the editor runs. Use this to:
- hand the app to someone as a single attachment
- drop into a builder app that only accepts one HTML file
- archive a known-good build

**\`clip-theory-source.zip\`** — the full source tree: \`web/\` (the app), \`desktop/\`
(Tauri 2 shell), \`mobile/\` (Capacitor 6 shell), \`tools/\` (key minting, tests,
bundler), \`docs/\` (research + monetization). Unzip, then:

\`\`\`bash
cd cliptheory
npm run serve        # → http://localhost:8080
\`\`\`

No build step. Plain ES modules.

**\`REBUILD_PROMPT.md\`** — a complete specification of the app, written so an AI builder
can recreate it from scratch: design tokens, data model, the export pipeline, the
scoring algorithm, the exact pricing numbers, the paywall gates, the licence-key format,
and 15 acceptance criteria. Paste it into Lovable / Bolt / Replit / v0 / Cursor / Claude
Code as the prompt.

**\`clip-theory-lovable.zip\`** (and \`lovable/\`) — the optional package for AI builders
like Lovable, Bolt, Replit or v0: the built \`index.html\`, the spec, and \`LOVABLE.md\`,
which tells the builder in plain terms *not* to port the app to React. Upload the two
files, paste the prompt, and let it build only the marketing shell. Costs ~1–2 credits
instead of a rebuild. Not needed to run or sell the app.

## Taking money

\`\`\`bash
node tools/make-key.mjs economics            # what each plan nets after Stripe fees
node tools/make-key.mjs discount 6.99 4.00   # lowest safe price → $4.46 (36% max)
node tools/make-key.mjs key creator          # mint a key for a paying customer
\`\`\`

Create Stripe Payment Links, paste the five URLs into \`web/js/config.js\`, mint a key per
payment. No webhook, no server, no monthly bill.

## Verify it

\`\`\`bash
npm install
npm run media            # generates .tmp/test.webm
npm test                 # 32 assertions — free tier
npm run test:paid        # 10 assertions — paid tier
npm run test:standalone  # 11 assertions — the single-file build
npm run test:mobile      # 390×844 layout check
\`\`\`
`;

fs.writeFileSync(path.join(DIST, 'MANIFEST.md'), manifest);

console.log('\npackage complete:');
for (const f of [...files, 'MANIFEST.md']) {
  const p = path.join(DIST, f);
  if (fs.existsSync(p)) console.log(`  dist/${f}  ${kb(p)} KB`);
}
