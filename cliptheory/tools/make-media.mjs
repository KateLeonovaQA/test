// Generates a test clip (canvas + tone) using the same MediaRecorder pipeline the app uses.
import { chromium } from 'playwright-core';
import fs from 'node:fs';

const EXE = process.env.CHROME || '/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome';

const browser = await chromium.launch({
  executablePath: EXE,
  args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-fake-ui-for-media-stream'],
});
const page = await browser.newPage();
page.on('console', (m) => console.log('[page]', m.type(), m.text()));
await page.goto('about:blank');

const b64 = await page.evaluate(async () => {
  const canvas = document.createElement('canvas');
  canvas.width = 640; canvas.height = 360;
  const ctx = canvas.getContext('2d');
  const stream = canvas.captureStream(30);

  const AC = window.AudioContext || window.webkitAudioContext;
  const ac = new AC();
  const osc = ac.createOscillator();
  const gain = ac.createGain();
  gain.gain.value = 0.25;
  osc.frequency.value = 220;
  const dest = ac.createMediaStreamDestination();
  osc.connect(gain); gain.connect(dest);
  for (const t of dest.stream.getAudioTracks()) stream.addTrack(t);
  osc.start();

  let t0 = performance.now();
  let raf;
  const draw = () => {
    const t = (performance.now() - t0) / 1000;
    ctx.fillStyle = '#101020'; ctx.fillRect(0, 0, 640, 360);
    const x = 80 + Math.sin(t * 1.6) * 200;
    ctx.fillStyle = '#7c5cff'; ctx.beginPath(); ctx.arc(x, 180, 60, 0, 7); ctx.fill();
    ctx.fillStyle = '#22d3ee'; ctx.fillRect(0, 330, 640 * Math.min(1, t / 8), 30);
    ctx.fillStyle = '#fff'; ctx.font = '700 28px sans-serif';
    ctx.fillText('t=' + t.toFixed(1), 20, 50);
    // vary the tone so the energy envelope has something to find
    osc.frequency.value = 180 + Math.sin(t * 2.2) * 90;
    gain.gain.value = 0.05 + (Math.sin(t * 3.1) * 0.5 + 0.5) * 0.3;
    raf = requestAnimationFrame(draw);
  };
  draw();

  const rec = new MediaRecorder(stream, { mimeType: 'video/webm;codecs=vp8,opus', videoBitsPerSecond: 2_000_000 });
  const chunks = [];
  rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
  rec.start(250);
  await new Promise((r) => setTimeout(r, 9000));
  cancelAnimationFrame(raf);
  await new Promise((r) => { rec.onstop = r; rec.stop(); });
  const blob = new Blob(chunks, { type: 'video/webm' });
  const buf = new Uint8Array(await blob.arrayBuffer());
  let s = '';
  for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return btoa(s);
});

fs.writeFileSync('./.tmp/test.webm', Buffer.from(b64, 'base64'));
console.log('wrote test.webm', (fs.statSync('./.tmp/test.webm').size / 1024).toFixed(0) + ' KB');
await browser.close();
