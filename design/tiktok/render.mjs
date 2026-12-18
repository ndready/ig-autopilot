// Renders a TikTok analysis video: player.html driven frame by frame, piped into ffmpeg with the voice track.
//   node render.mjs timeline.json voice.wav out.mp4 [--fps 30]
//   node render.mjs timeline.json - stills_dir --stills 1.2,5,9.5      (PNG previews, no audio)
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
function loadPlaywright() {
  for (const base of [path.join(here, '../automation/package.json'), path.join(here, 'package.json'), import.meta.url]) {
    try { return createRequire(base)('playwright'); } catch (e) { /* try next */ }
  }
  throw new Error('playwright not found (npm install in design/automation)');
}
const { chromium } = loadPlaywright();

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const [timelinePath, audioPath, outPath] = args;
const fps = Number(opt('--fps', 30));
const stills = opt('--stills', null);
const data = JSON.parse(fs.readFileSync(timelinePath, 'utf8'));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
page.on('pageerror', e => { console.error('page error:', e.message); process.exitCode = 3; });
await page.goto(pathToFileURL(path.join(here, 'player.html')).href);
const info = await page.evaluate(d => window.setup(d), data);
console.error(`render: ${info.scenes} scenes, ${info.chunks} caption chunks, ${data.duration.toFixed(1)}s @ ${fps}fps`);

if (stills) {
  fs.mkdirSync(outPath, { recursive: true });
  for (const t of stills.split(',').map(Number)) {
    await page.evaluate(x => window.seek(x), t);
    await page.screenshot({ path: path.join(outPath, `still_${t.toFixed(2)}.png`) });
  }
  await browser.close();
  process.exit(process.exitCode || 0);
}

const total = Math.ceil(data.duration * fps);
const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(fps), '-i', '-',
  '-i', audioPath, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
  '-pix_fmt', 'yuv420p', '-r', String(fps), '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', outPath],
  { stdio: ['pipe', 'inherit', 'inherit'] });
const done = new Promise((res, rej) => ff.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg exit ' + c))));
const t0 = Date.now();
for (let f = 0; f < total; f++) {
  await page.evaluate(x => window.seek(x), f / fps);
  const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
  if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  if (f % (fps * 10) === 0) console.error(`render: frame ${f}/${total} (${((Date.now() - t0) / 1000).toFixed(0)}s)`);
}
ff.stdin.end();
await done;
await browser.close();
console.error(`render: done ${outPath} in ${((Date.now() - t0) / 1000).toFixed(0)}s`);
