// Draws the trailer's frames in a headless browser.
//   node tools/trailer/render.mjs OUT --size 1920x1080 --from 0 --to 53 [--samples 12] [--fps 30] [--at 1.5,3,8] [--port 8124]
// Needs three (npm install three, its folder in THREE or in node_modules) and Playwright with Chromium.
import { createServer } from 'node:http';
import { readFile, mkdir, writeFile, access } from 'node:fs/promises';
import { dirname, join, resolve, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url)), repo = resolve(here, '../..');
const { chromium } = createRequire(import.meta.url)('playwright');
const args = process.argv.slice(2), out = args[0];
const option = (name, or) => { const i = args.indexOf('--' + name); return i < 0 ? or : args[i + 1]; };
const [w, h] = option('size', '1920x1080').split('x').map(Number), fps = Number(option('fps', 30)), samples = Number(option('samples', 12)), port = Number(option('port', 8124));
const three = process.env.THREE ?? join(repo, 'node_modules/three');
const roots = { '/three/': three, '/hands.json': join(repo, 'src/gestura/ui/assets/hands.json'), '/fonts/': join(repo, 'src/gestura/ui/assets/fonts'), '/images/': join(repo, 'docs/images') };
const types = { '.js': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.ttf': 'font/ttf' };
const server = createServer(async (q, a) => {
  const url = decodeURIComponent(q.url.split('?')[0]), root = Object.keys(roots).find((r) => url.startsWith(r));
  const path = root ? (root.endsWith('/') ? join(roots[root], url.slice(root.length)) : roots[root]) : join(here, url === '/' ? 'index.html' : url);
  try { const data = await readFile(path); a.writeHead(200, { 'content-type': types[extname(path)] ?? 'application/octet-stream' }); a.end(data); } catch { a.writeHead(404); a.end(); }
}).listen(port);
const browser = await chromium.launch({ args: ['--use-angle=gl-egl', '--ignore-gpu-blocklist', '--disable-frame-rate-limit'] });
const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
let failed = false;
page.on('pageerror', (e) => { failed = true; console.error('page:', e.stack?.slice(0, 900) ?? e.message); });
page.on('console', (m) => (m.type() === 'error' || m.type() === 'log') && !m.text().includes('favicon') && console.log(m.text().slice(0, 1200)));
await page.goto(`http://localhost:${port}/${option('page', '')}`);
await page.waitForFunction(() => window.ready, null, { timeout: 90000 }).catch(() => { failed = true; });
await mkdir(out, { recursive: true });
const from = Number(option('from', 0)), to = Number(option('to', 53)), only = option('at');
const frames = only ? only.split(',').map((t) => Math.round(Number(t) * fps)) : Array.from({ length: Math.round((to - from) * fps) }, (_, i) => Math.round(from * fps) + i);
const began = Date.now(); let drawn = 0;
for (const n of failed ? [] : frames) {
  const file = join(out, `${String(n).padStart(5, '0')}.${option('type', 'png')}`);
  if (!only && await access(file).then(() => true, () => false)) continue; // so that a render can go on where it stopped
  const url = await page.evaluate(([t, w, h, o, type]) => window.frame(t, w, h, o, type), [n / fps, w, h, { samples, fps }, option('type', 'png') === 'png' ? 'image/png' : 'image/jpeg']);
  if (!url) continue; // the app's own part of the film
  await writeFile(file, Buffer.from(url.slice(url.indexOf(',') + 1), 'base64')); drawn++;
  if (drawn % 50 === 0) console.log(`${drawn} frames, ${((Date.now() - began) / drawn / 1000).toFixed(2)} s each`);
}
console.log(`${drawn} frames in ${((Date.now() - began) / 1000).toFixed(0)} s`);
await browser.close(); server.close();
process.exit(failed ? 1 : 0);
