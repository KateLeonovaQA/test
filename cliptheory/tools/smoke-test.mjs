import { chromium } from 'playwright-core';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
// same algorithm as js/core/licensing.js (kept inline so we don't have to import
// through the repo's broken root package.json)
function checksum(plan) {
  let h = 2166136261;
  for (const ch of 'cliptheory:' + plan) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; }
  return h.toString(36).toUpperCase().slice(-4).padStart(4, '0');
}
const makeKey = (plan, serial = '7K2M') => `CT-${plan.toUpperCase()}-${serial}-${checksum(plan.toLowerCase() + ':' + serial)}`;

const ROOT = path.resolve(import.meta.dirname, '../web');
const EXE = process.env.CHROME || '/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  if (p === '/') p = '/index.html';
  const file = path.join(ROOT, p);
  if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    res.writeHead(404); res.end('not found'); return;
  }
  res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const PORT = server.address().port;
const URL = `http://127.0.0.1:${PORT}/`;

const results = [];
const errors = [];
let failed = 0;
const bail = (e) => {
  console.log(results.join('\n'));
  console.log('\nCRASH: ' + (e && e.message ? e.message : e));
  process.exit(1);
};
process.on('uncaughtException', bail);
process.on('unhandledRejection', bail);
function check(name, cond, extra = '') {
  results.push(`${cond ? 'PASS' : 'FAIL'}  ${name}${extra ? '  — ' + extra : ''}`);
  if (!cond) failed++;
}

const browser = await chromium.launch({
  executablePath: EXE,
  args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'],
});
const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 }, acceptDownloads: true });
const page = await ctx.newPage();
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));

await page.goto(URL, { waitUntil: 'networkidle' });

// ---------- landing
check('page title', (await page.title()).includes('Clip Theory'));
check('landing hero visible', await page.locator('#view-home .hero h1').isVisible());
check('dropzone present', await page.locator('#dropzone').isVisible());
check('feature cards = 6', (await page.locator('#view-home .grid.cols-3').first().locator('.card').count()) === 6);
check('plan pill shows Free', (await page.locator('#planPill').innerText()).includes('Free'));
await page.screenshot({ path: './.tmp/shot-landing.png' });

// ---------- pricing
await page.click('.nav button[data-view="pricing"]');
await page.waitForTimeout(150);
check('pricing cards = 4', (await page.locator('#pricingGrid .price-card').count()) === 4);
const fee = await page.locator('#feeNote').innerText();
check('fee note mentions Stripe fee math', fee.includes('3.6%') && fee.includes('$0.30'));
check('fee note explains annual', /annual/i.test(fee));
check('comparison table present', (await page.locator('table.cmp tbody tr').count()) >= 6);
check('pricing shows 6 platforms row', (await page.locator('table.cmp').innerText()).includes('Facebook'));
await page.screenshot({ path: './.tmp/shot-pricing.png', fullPage: true });

// ---------- editor + media
await page.click('.nav button[data-view="editor"]');
await page.waitForTimeout(150);
check('editor visible', await page.locator('#view-editor').isVisible());
await page.setInputFiles('#fileInput', './.tmp/test.webm');
await page.waitForSelector('#binList .bin-item', { timeout: 20000 });
await page.waitForTimeout(600);
check('media bin has 1 item', (await page.locator('#binList .bin-item').count()) === 1);
check('timeline has 1 clip', (await page.locator('#timeline .tl-clip').count()) === 1);
const tlMeta = await page.locator('#tlMeta').innerText();
check('timeline meta shows duration', /\d+ clip · \d+:\d\d/i.test(tlMeta), tlMeta);

// preview actually drew a frame
await page.waitForTimeout(1200);
const px = await page.evaluate(() => {
  const c = document.getElementById('preview');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let nonBlack = 0;
  for (let i = 0; i < d.length; i += 4 * 97) if (d[i] + d[i + 1] + d[i + 2] > 30) nonBlack++;
  return { w: c.width, h: c.height, nonBlack };
});
check('preview canvas has pixels', px.nonBlack > 50, JSON.stringify(px));
check('canvas is 9:16 by default', px.h > px.w, `${px.w}x${px.h}`);

// ---------- moments
await page.click('#tabs .tab[data-tab="moments"]');
await page.click('#btnAnalyze');
await page.waitForSelector('#momentsList .moment', { timeout: 40000 });
const momentCount = await page.locator('#momentsList .moment').count();
check('analyzer returns moments', momentCount >= 1, `${momentCount} moments`);
const mText = await page.locator('#momentsList .moment').first().innerText();
check('moment shows a score', /\d{2}/.test(mText));
check('moment shows reasons (explainable)', /Speech density|Vocal dynamics|Loudness|Emphasis/.test(mText));
await page.locator('#momentsList .moment').first().click();
await page.waitForTimeout(500);
check('moment added a second clip', (await page.locator('#timeline .tl-clip').count()) === 2);

// ---------- captions
await page.click('#tabs .tab[data-tab="captions"]');
await page.fill('#capText', 'this is a test of the caption engine and it should split into several cues nicely across the timeline');
await page.click('#btnCapsFromScript');
await page.waitForTimeout(200);
const capCount = await page.locator('#capCount').innerText();
check('script produced caption cues', /\d+ cues/.test(capCount), capCount);
await page.click('#tabs .tab[data-tab="clip"]');
await page.screenshot({ path: './.tmp/shot-editor.png' });

// ---------- export
await page.click('#tabs .tab[data-tab="export"]');
await page.fill('#expCaption', 'Test caption for the export');
await page.click('#btnExport');
await page.waitForSelector('#exportResult:not(.hidden)', { timeout: 90000 });
const resultMeta = await page.locator('#resultMeta').innerText();
check('export produced a file', /MB/.test(resultMeta), resultMeta);
const status = await page.locator('#exportStatus').innerText();
check('export status reports size', /Done —/.test(status), status);
await page.screenshot({ path: './.tmp/shot-export.png' });

// download actually works
const dl = await Promise.all([page.waitForEvent('download', { timeout: 15000 }), page.click('#btnDownload')]);
const dlPath = await dl[0].path();
check('download fires with a non-empty file', fs.statSync(dlPath).size > 10000, (fs.statSync(dlPath).size / 1024).toFixed(0) + ' KB');

// ---------- paywall: exhaust the free quota
const before = await page.locator('#planPill').innerText();
check('quota decremented after 1 export', before.includes('2 exports left'), before);

await page.evaluate(() => {
  const s = JSON.parse(localStorage.getItem('cliptheory.license.v1'));
  s.usage.exports = 3;
  localStorage.setItem('cliptheory.license.v1', JSON.stringify(s));
});
await page.reload({ waitUntil: 'networkidle' });
await page.click('.nav button[data-view="editor"]');
await page.setInputFiles('#fileInput', './.tmp/test.webm');
await page.waitForSelector('#timeline .tl-clip', { timeout: 20000 });
await page.click('#tabs .tab[data-tab="export"]');
await page.click('#btnExport');
await page.waitForSelector('#modalRoot .modal', { timeout: 10000 });
const modalText = await page.locator('#modalRoot .modal').innerText();
check('paywall blocks export at quota', /paid feature/i.test(modalText) && /free exports/i.test(modalText), modalText.split('\n')[1]);
await page.screenshot({ path: './.tmp/shot-paywall.png' });

// ---------- paywall: resolution gate
await page.click('#modalRoot [data-act="close"]');
const resLocked = await page.evaluate(() => {
  const b = document.querySelector('#segRes button[data-res="1080"]');
  return b ? b.disabled : null;
});
check('1080p is locked on free', resLocked === true);
const allBtn = await page.locator('#btnExportAll').innerText();
check('batch export marked Paid', /paid/i.test(allBtn), allBtn);

// ---------- key activation
const key = makeKey('creator');
await page.click('#btnUpgrade');
await page.waitForSelector('#modalRoot .modal');
await page.click('#modalRoot [data-act="activate"]');
await page.fill('#keyInput', key);
await page.click('#modalRoot [data-act="apply"]');
await page.waitForTimeout(400);
const pill = await page.locator('#planPill').innerText();
check('licence key activates Creator', /Creator/.test(pill), pill);
check('paid plan removes export cap', (await page.locator('#planPill').innerText()).includes('Creator') && !pill.includes('left'));
const resUnlocked = await page.evaluate(() => document.querySelector('#segRes button[data-res="1080"]').disabled);
check('1080p unlocked after upgrade', resUnlocked === false);
await page.screenshot({ path: './.tmp/shot-upgraded.png' });

// bad key is rejected (paid plan -> Manage plan opens the key dialog directly)
await page.evaluate(() => document.getElementById('btnUpgrade').click());
await page.waitForSelector('#modalRoot .modal');
await page.fill('#keyInput', 'CT-CREATOR-0000-0000');
await page.click('#modalRoot [data-act="apply"]');
const keyMsg = await page.locator('#keyMsg').innerText();
check('bad key rejected', /checksum/i.test(keyMsg), keyMsg);

console.log(results.join('\n'));
console.log('\nconsole/page errors: ' + (errors.length ? '\n' + errors.join('\n') : 'none'));
console.log(`\n${results.filter((r) => r.startsWith('PASS')).length} passed, ${failed} failed`);

await browser.close();
server.close();
process.exit(failed || errors.length ? 1 : 0);
