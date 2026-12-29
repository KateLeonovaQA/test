/**
 * Clip Theory — Lovable-ready package builder.
 *
 * Produces, in dist/lovable/:
 *   index.html          the whole app, already bundled (opaque asset — do not edit)
 *   REBUILD_PROMPT.md   the spec, in case a full rebuild is ever wanted
 *   LOVABLE.md          the guardrails: "do not port this to React"
 * and dist/clip-theory-lovable.zip containing those three files.
 *
 * Why this exists: Lovable's Free plan cannot download your own code, credits are
 * usage-based, and it assumes React + Vite. Shipping one pre-built HTML file plus an
 * explicit "do not refactor this" note keeps a builder from rewriting the app and
 * keeps the whole job at roughly 1–2 credits.
 *
 * Usage:  node tools/lovable.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

const ROOT = path.resolve(import.meta.dirname, '..');
const DIST = path.join(ROOT, 'dist');
const OUT = path.join(DIST, 'lovable');
const ZIP = path.join(DIST, 'clip-theory-lovable.zip');

fs.mkdirSync(OUT, { recursive: true });

// 1. Make sure the standalone build is current.
execFileSync(process.execPath, [path.join(ROOT, 'tools/bundle.mjs')], { stdio: 'inherit' });

// 2. Assemble the package.
const copies = [
  [path.join(DIST, 'clip-theory-standalone.html'), 'index.html'],
  [path.join(DIST, 'REBUILD_PROMPT.md'), 'REBUILD_PROMPT.md'],
  [path.join(ROOT, 'docs/LOVABLE.md'), 'LOVABLE.md'],
];

for (const [src, name] of copies) {
  if (!fs.existsSync(src)) {
    console.error(`missing source file: ${src}`);
    process.exit(1);
  }
  fs.copyFileSync(src, path.join(OUT, name));
}

// 3. Zip it (flat, so the three files land at the root of the archive).
if (fs.existsSync(ZIP)) fs.rmSync(ZIP);
execFileSync('zip', ['-q', '-j', ZIP, ...copies.map(([, n]) => path.join(OUT, n))], {
  stdio: 'inherit',
});

// 4. Report, with the same size/limit framing LOVABLE.md uses.
const kb = (f) => (fs.statSync(f).size / 1024).toFixed(0);
const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex').slice(0, 16);

console.log('\nlovable package:');
for (const [, name] of copies) {
  const p = path.join(OUT, name);
  console.log(`  dist/lovable/${name}  ${kb(p)} KB  sha256:${sha(p)}`);
}
console.log(`  dist/clip-theory-lovable.zip  ${kb(ZIP)} KB`);
console.log('\nUpload index.html + REBUILD_PROMPT.md to the builder, then paste the prompt in LOVABLE.md.');
