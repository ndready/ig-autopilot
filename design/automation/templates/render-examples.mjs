#!/usr/bin/env node
// Renders every job in examples/jobs/ to examples/out/<id>/.  npm run examples
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { render } from './render.mjs';
const kit = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dir = path.join(kit, 'examples', 'jobs');
let bad = 0;
for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.json'))) {
  const job = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const rep = await render(job, path.join(kit, 'examples', 'out', job.id));
  console.log(`${job.id}: ${rep.rendered.length} files, ${rep.ok ? 'ok' : 'LINT ERRORS'}`);
  rep.lint.forEach((l) => console.log(`  ${l.level} ${l.at}: ${l.msg}`));
  if (!rep.ok) bad++;
}
process.exit(bad ? 2 : 0);
