#!/usr/bin/env node
// Render onepage.habits creatives from a JSON job.
//   node templates/render.mjs examples/jobs/carousel-paycheck.json [out/dir]
// Needs: Node 18+, playwright (npm i playwright; npx playwright install chromium).
// Output: one PNG per item + report.json with lint warnings. Exit code 2 if any item has errors.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { renderHTML } from './templates.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const kit = path.resolve(here, '..');
const brand = JSON.parse(fs.readFileSync(path.join(kit, 'brand.json'), 'utf8'));

const words = (s = '') => String(s).replace(/==|\*\*|\[|\]|\\n/g, ' ').trim().split(/\s+/).filter(Boolean).length;
const hasNumberOrTwist = (s = '') => /\d|\bnot\b|\bisn't\b|\bbut\b|\bactually\b|\binstead\b|\bvs\b|\bnever\b|\bstop\b|\bwrong\b/i.test(s);

export function lint(job) {
  const out = [];
  const lim = brand.typography.limits;
  const items = job.items || [];
  items.forEach((it, i) => {
    const at = `item ${i + 1} (${it.template})`;
    const err = (m) => out.push({ level: 'error', at, msg: m });
    const warn = (m) => out.push({ level: 'warn', at, msg: m });
    if (!brand.templates[it.template]) err(`unknown template`);
    else if (it.variant && !brand.templates[it.template].variants.includes(it.variant)) warn(`variant "${it.variant}" is not in the recommended list ${brand.templates[it.template].variants.join('/')}`);
    const hook = it.hook || (it.template === 'hottake' ? it.text : null);
    if (hook && ['cover', 'reel_cover'].includes(it.template)) {
      if (words(hook) > lim.hook_words_max) err(`hook has ${words(hook)} words (max ${lim.hook_words_max})`);
      if (!hasNumberOrTwist(hook)) warn('hook has no number or contradiction');
    }
    const all = [it.title, it.body, it.hook, it.sub, it.statement, it.text].filter(Boolean).join(' ');
    if (job.type === 'carousel' && words(all) > lim.slide_words_max) warn(`slide has ${words(all)} words (max ${lim.slide_words_max})`);
    if (it.template === 'stat' && !it.source) err('stat needs a source (name + year)');
    if (/\$?(TSLA|AAPL|NVDA|BTC|ETH|DOGE)\b/.test(all)) err('names a specific asset; brand never gives product advice');
    if (/!!/.test(all)) warn('double exclamation mark');
  });
  if (job.type === 'carousel') {
    if (items.length < 8 || items.length > 10) out.push({ level: 'warn', at: 'job', msg: `carousel has ${items.length} slides (brand: 8-10)` });
    const last = items[items.length - 1] || {};
    if (!/example|not advice/i.test(JSON.stringify(last)) && !/example|not advice/i.test(JSON.stringify(items))) out.push({ level: 'error', at: 'job', msg: 'no "examples, not advice" anywhere in the carousel' });
    for (let i = 1; i < items.length; i++) if (items[i].template === 'cover') out.push({ level: 'warn', at: `item ${i + 1}`, msg: 'cover used after slide 1' });
  }
  return out;
}

export async function render(job, outDir) {
  const { chromium } = await import('playwright');
  fs.mkdirSync(outDir, { recursive: true });
  const report = { id: job.id, rendered: [], lint: lint(job) };
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'oph-'));
  // fonts/ sits inside the kit, or one level up when the kit is used from the design system (project/automation + project/fonts)
  const fontsDir = fs.existsSync(path.join(kit, 'fonts', 'fonts.css')) ? path.join(kit, 'fonts') : path.join(kit, '..', 'fonts');
  const fontsHref = pathToFileURL(path.join(fontsDir, 'fonts.css')).href;
  const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  try {
    const items = job.items || [];
    for (let i = 0; i < items.length; i++) {
      const it = { ...(job.defaults || {}), ...items[i] };
      if (job.type === 'carousel' && !it.counter) it.counter = `${i + 1}/${items.length}`;
      const { w, h, html } = renderHTML(it.template, it, it.variant, fontsHref);
      const file = path.join(tmp, `s${i}.html`);
      fs.writeFileSync(file, html);
      const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      await page.goto(pathToFileURL(file).href);
      await page.waitForFunction(() => document.body.dataset.ready === '1', null, { timeout: 15000 });
      const overflow = await page.evaluate(() => document.body.dataset.overflow || '');
      if (overflow) report.lint.push({ level: 'error', at: `item ${i + 1} (${it.template})`, msg: `text still overflows after shrinking: ${overflow.trim()}` });
      const name = `${String(i + 1).padStart(2, '0')}-${it.template}-${it.variant || 'cobalt'}.png`;
      await page.screenshot({ path: path.join(outDir, name) });
      await page.close();
      report.rendered.push({ file: name, width: w, height: h });
    }
  } finally {
    await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  report.ok = !report.lint.some((l) => l.level === 'error');
  fs.writeFileSync(path.join(outDir, 'report.json'), JSON.stringify(report, null, 2));
  return report;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const jobPath = process.argv[2];
  if (!jobPath) { console.error('usage: node templates/render.mjs <job.json> [outDir]'); process.exit(1); }
  const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
  const outDir = process.argv[3] || path.join(kit, 'out', job.id || path.basename(jobPath, '.json'));
  const rep = await render(job, outDir);
  console.log(JSON.stringify({ out: outDir, files: rep.rendered.length, ok: rep.ok, lint: rep.lint }, null, 2));
  process.exit(rep.ok ? 0 : 2);
}
