import { chromium } from 'playwright-core';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

function checksum(seed) {
  let h = 2166136261;
  for (const ch of 'cliptheory:' + seed) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; }
  return h.toString(36).toUpperCase().slice(-4).padStart(4, '0');
}
const makeKey = (plan, serial = '7K2M') => `CT-${plan.toUpperCase()}-${serial}-${checksum(plan.toLowerCase() + ':' + serial)}`;

const ROOT = path.resolve(import.meta.dirname, '../web');
const EXE = process.env.CHROME || '/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  if (p === '/') p = '/index.html';
  const file = path.join(ROOT, p);
  if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const URL = `http://127.0.0.1:${server.address().port}/`;

const results = []; const errors = []; let failed = 0;
const check = (n, c, x = '') => { results.push(`${c ? 'PASS' : 'FAIL'}  ${n}${x ? '  — ' + x : ''}`); if (!c) failed++; };
const bail = (e) => { console.log(results.join('\n')); console.log('\nCRASH: ' + (e?.message || e)); process.exit(1); };
process.on('uncaughtException', bail); process.on('unhandledRejection', bail);

const browser = await chromium.launch({ executablePath: EXE, args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 }, acceptDownloads: true });
const page = await ctx.newPage();
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));

await page.goto(URL, { waitUntil: 'networkidle' });

// activate Studio through the real UI
await page.click('#btnUpgrade');
await page.waitForSelector('#modalRoot .modal');
await page.click('#modalRoot [data-act="activate"]');
await page.fill('#keyInput', makeKey('studio'));
await page.click('#modalRoot [data-act="apply"]');
await page.waitForTimeout(300);
check('Studio key activates', (await page.locator('#planPill').innerText()).includes('Studio'));

// load media + shorten to 2s so the batch is quick
await page.click('.nav button[data-view="editor"]');
await page.setInputFiles('#fileInput', './.tmp/test.webm');
await page.waitForSelector('#timeline .tl-clip', { timeout: 20000 });
await page.waitForTimeout(400);
await page.evaluate(() => {
  const el = document.getElementById('clipOut');
  el.value = 2;
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
});
await page.waitForTimeout(300);
check('trim shortened the clip', (await page.locator('#tlMeta').innerText()).includes('0:02'), await page.locator('#tlMeta').innerText());

// split + undo
// move the playhead to the middle of the clip, then split
const scrub = await page.locator('#scrub').boundingBox();
await page.mouse.click(scrub.x + scrub.width / 2, scrub.y + scrub.height / 2);
await page.waitForTimeout(500);
await page.click('#btnSplit');
await page.waitForTimeout(200);
check('split creates 2 clips', (await page.locator('#timeline .tl-clip').count()) === 2);
await page.click('#btnUndo');
await page.waitForTimeout(200);
check('undo restores 1 clip', (await page.locator('#timeline .tl-clip').count()) === 1);
await page.click('#btnRedo');
await page.waitForTimeout(200);
check('redo re-applies split', (await page.locator('#timeline .tl-clip').count()) === 2);
await page.click('#btnUndo');
await page.waitForTimeout(200);

// 4K unlocked on Studio
await page.click('#tabs .tab[data-tab="export"]');
const res4k = await page.evaluate(() => document.querySelector('#segRes button[data-res="2160"]').disabled);
check('4K unlocked on Studio', res4k === false);

// batch export to all 6 platforms
await page.click('#btnExportAll');
await page.waitForSelector('#modalRoot .modal', { timeout: 180000 });
const rows = await page.locator('#modalRoot .plan-row').count();
check('batch produced 6 files', rows === 6, `${rows} rows`);
const modalText = await page.locator('#modalRoot .modal').innerText();
check('batch covers Facebook + Instagram', /Facebook/.test(modalText) && /Instagram/.test(modalText));
check('batch covers TikTok + YouTube + X + LinkedIn', /TikTok/.test(modalText) && /YouTube/.test(modalText) && /X\b/.test(modalText) && /LinkedIn/.test(modalText));
await page.screenshot({ path: './.tmp/shot-batch.png' });

const dl = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), page.click('#modalRoot [data-dl="1"]')]);
check('batch download works', fs.statSync(await dl[0].path()).size > 5000, (fs.statSync(await dl[0].path()).size / 1024).toFixed(0) + ' KB');

console.log(results.join('\n'));
console.log('\nconsole/page errors: ' + (errors.length ? '\n' + errors.join('\n') : 'none'));
console.log(`\n${results.filter((r) => r.startsWith('PASS')).length} passed, ${failed} failed`);
await browser.close(); server.close();
process.exit(failed || errors.length ? 1 : 0);
