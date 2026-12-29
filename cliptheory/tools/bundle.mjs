/**
 * Clip Theory — single-file bundler.
 *
 * Produces dist/clip-theory-standalone.html: one file, no network, no build
 * server. Double-click it and the whole editor runs. Useful for:
 *   - handing the app to someone as a single attachment
 *   - dropping into a builder app that only accepts one HTML file
 *   - archiving a known-good build
 *
 * Usage:  node tools/bundle.mjs
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const ROOT = path.resolve(import.meta.dirname, '..');
const WEB = path.join(ROOT, 'web');
const DIST = path.join(ROOT, 'dist');

const require = createRequire(import.meta.url);
let esbuild;
try {
  esbuild = require('esbuild');
} catch {
  console.error('esbuild is required for bundling. Run: npm install');
  process.exit(1);
}

fs.mkdirSync(DIST, { recursive: true });

// 1. Bundle the ES modules into one script.
// esbuild walks up the directory tree reading every package.json it finds, and
// this repo's root package.json is malformed (pre-existing, unrelated to us), so
// we bundle from a throwaway copy of web/ instead of in place.
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ct-bundle-'));
fs.cpSync(WEB, tmp, { recursive: true });

const built = await esbuild.build({
  entryPoints: [path.join(tmp, 'js/app.js')],
  absWorkingDir: tmp,
  bundle: true,
  format: 'iife',
  write: false,
  minify: false,
  target: ['chrome100', 'safari15', 'firefox100'],
  legalComments: 'none',
});

const js = built.outputFiles[0].text;
fs.rmSync(tmp, { recursive: true, force: true });

// 2. Inline the stylesheets in the order index.html loads them.
const cssFiles = ['css/app.css', 'css/extra.css'];
const css = cssFiles
  .map((f) => fs.readFileSync(path.join(WEB, f), 'utf8'))
  .join('\n');

// 3. Rewrite index.html: inline CSS, inline JS, drop external scripts.
let html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');

// NB: pass a function as the replacement, never a string — String.replace
// interprets `$$`, `$&`, `$1`… in a replacement string, which silently corrupts
// the bundled JS (it ate the `$$` helper and broke the whole app).
html = html.replace(
  /<link rel="stylesheet" href="\.\/css\/app\.css">\s*<link rel="stylesheet" href="\.\/css\/extra\.css">/,
  () => `<style>\n${css}\n</style>`
);

if (!html.includes('<style>')) {
  console.error('Could not find the stylesheet tags in index.html — aborting.');
  process.exit(1);
}

html = html.replace(
  /<script type="module" src="\.\/js\/app\.js"><\/script>/,
  () => `<script>\n${js}\n</script>`
);

if (!html.includes('</script>')) {
  console.error('Could not find the module script tag in index.html — aborting.');
  process.exit(1);
}

// Any remaining external script (e.g. a preview-server injection) is not part of
// the app and would break offline use.
html = html.replace(/<script src="https?:\/\/[^"]*"><\/script>\s*/g, () => '');

const out = path.join(DIST, 'clip-theory-standalone.html');
fs.writeFileSync(out, html);

const kb = (fs.statSync(out).size / 1024).toFixed(0);
console.log(`wrote dist/clip-theory-standalone.html  (${kb} KB, single file, no dependencies)`);
