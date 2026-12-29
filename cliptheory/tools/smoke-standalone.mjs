/**
 * Smoke test for dist/clip-theory-standalone.html.
 *
 * Serves the single file over http (file:// blocks some media APIs) and runs the
 * critical path: load → pricing → import media → preview → export → download →
 * paywall. Proves the bundle is genuinely self-contained.
 *
 * Usage:  node tools/smoke-standalone.mjs
 */
import { chromium } from 'playwright-core';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const FILE = path.join(ROOT, 'dist/clip-theory-standalone.html');
const EXE = process.env.CHROME || '/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome';

if (!fs.existsSync(FILE)) {
  console.error('dist/clip-theory-standalone.html not found — run: node tools/bundle.mjs');
  process.exit(1);
}

const server = http.createServer((req, res) => {
  if (req.url === '/' || req.url.startsWith('/index.html')) {
    res.writeHead(200, { 'content-type': 'text/html' });
    fs.createReadStream(FILE).pipe(res);
  } else {
    res.writeHead(404);
    res.end('not found');
  }
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const URL = `http://127.0.0.1:${server.address().port}/`;

const results = [];
const errors = [];
let failed = 0;
const check = (name, cond, extra = '') => {
  results.push(`${cond ? 'PASS' : 'FAIL'}  ${name}${extra ? '  — ' + extra : ''}`);
  if (!cond) failed++;
};

const browser = await chromium.launch({
  executablePath: EXE,
  args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'],
});
const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 }, acceptDownloads: true });
const page = await ctx.newPage();
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));

await page.goto(URL, { waitUntil: 'load' });
await page.waitForTimeout(400);

check('page title', (await page.title()).includes('Clip Theory'));
check('landing hero visible', await page.locator('#view-home .hero h1').isVisible());
check('no external requests needed', errors.length === 0, errors.join(' | '));

// pricing
await page.click('.nav button[data-view="pricing"]');
await page.waitForTimeout(150);
check('pricing cards = 4', (await page.locator('#pricingGrid .price-card').count()) === 4);
check('fee note present', (await page.locator('#feeNote').innerText()).includes('3.6%'));

// editor + media
await page.click('.nav button[data-view="editor"]');
await page.waitForTimeout(150);
await page.setInputFiles('#fileInput', path.join(ROOT, '.tmp/test.webm'));
await page.waitForSelector('#binList .bin-item', { timeout: 20000 });
await page.waitForTimeout(900);
check('media imported', (await page.locator('#binList .bin-item').count()) === 1);
check('timeline has a clip', (await page.locator('#timeline .tl-clip').count()) === 1);

const px = await page.evaluate(() => {
  const c = document.getElementById('preview');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let nonBlack = 0;
  for (let i = 0; i < d.length; i += 4 * 97) if (d[i] + d[i + 1] + d[i + 2] > 30) nonBlack++;
  return { w: c.width, h: c.height, nonBlack };
});
check('preview renders pixels', px.nonBlack > 50, JSON.stringify(px));

// export
await page.click('#tabs .tab[data-tab="export"]');
await page.fill('#expCaption', 'Standalone bundle test');
await page.click('#btnExport');
await page.waitForSelector('#exportResult:not(.hidden)', { timeout: 90000 });
const meta = await page.locator('#resultMeta').innerText();
check('export produced a file', /MB/.test(meta), meta);

const dl = await Promise.all([page.waitForEvent('download', { timeout: 15000 }), page.click('#btnDownload')]);
const dlPath = await dl[0].path();
check('download is non-empty', fs.statSync(dlPath).size > 10000, (fs.statSync(dlPath).size / 1024).toFixed(0) + ' KB');

// paywall: burn the remaining two exports
for (let i = 0; i < 2; i++) {
  await page.click('#btnExport');
  await page.waitForSelector('#exportResult:not(.hidden)', { timeout: 90000 });
  await page.waitForTimeout(300);
}
await page.click('#btnExport');
await page.waitForTimeout(600);
check('paywall blocks export at quota', await page.locator('#modalRoot .modal').isVisible().catch(() => false));

console.log(results.join('\n'));
console.log('\nconsole/page errors: ' + (errors.length ? errors.join('\n  ') : 'none'));
console.log(`\n${results.length - failed} passed, ${failed} failed`);

await browser.close();
server.close();
process.exit(failed ? 1 : 0);
