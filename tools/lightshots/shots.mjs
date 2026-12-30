// Headless pictures and timings of the walkthrough's lighting, for before/after checks of site/lights.js.
//
//   node tools/lightshots/shots.mjs --site site --out /tmp/shots --prefix a_ [--views tools/lightshots/views.js]
//        [--size 1280x720] [--gpu] [--chrome /path/to/chrome] [--quality high]
//
// It serves --site on a local port, opens it in headless Chromium (software GL unless --gpu), runs the views file in
// the page with the helpers below it, and writes one PNG per view plus results.json (frame times, settle times).
// Playwright comes from the PLAYWRIGHT env (a node_modules folder) or the usual resolution.
import http from 'http';
import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : (process.argv[i + 1] && !process.argv[i + 1].startsWith('--') ? process.argv[i + 1] : true); };
const here = path.dirname(new URL(import.meta.url).pathname);
const site = path.resolve(arg('site', 'site')), out = path.resolve(arg('out', 'shots')), prefix = arg('prefix', '');
const [w, h] = String(arg('size', '1280x720')).split('x').map(Number);
let chromium;
try { ({ chromium } = createRequire(process.env.PLAYWRIGHT || import.meta.url)('playwright')); } catch (e) { ({ chromium } = await import('playwright')); }
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.wasm': 'application/wasm', '.hdr': 'application/octet-stream', '.ktx2': 'application/octet-stream', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  let f = path.join(site, decodeURIComponent(req.url.split('?')[0])); if (f.endsWith(path.sep)) f += 'index.html';
  if (!f.startsWith(site) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, r));
const port = server.address().port;
const gpu = arg('gpu', false);
const args = gpu ? ['--ignore-gpu-blocklist', '--enable-gpu', '--use-angle=vulkan', '--enable-features=Vulkan', '--disable-gpu-vsync', '--disable-frame-rate-limit']
  : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
if (process.env.CHROME_ARGS) args.push(...process.env.CHROME_ARGS.split(' '));
const browser = await chromium.launch({ args, executablePath: arg('chrome', undefined) === true ? undefined : arg('chrome', undefined), headless: true });
const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
page.on('console', (m) => { const t = m.text(); if (!/GPU stall|GL Driver/.test(t) && /error|warn|lights:/i.test(t)) console.log('[page]', t.slice(0, 300)); });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
const q = arg('quality', 'high');
// --query replaces the usual ?dpr=1 (a pinned render scale), e.g. --query noidle to let the scale adapt
const query = arg('query', 'dpr=1');
await page.goto(`http://localhost:${port}/?${query === true ? '' : query}${q === 'low' ? '&lite' : ''}`);
await page.waitForFunction(() => window.__walk && window.__walk.lights.lights.length > 0 && document.getElementById('loading').hidden, null, { timeout: 600000 });
await page.waitForTimeout(+arg('wait', gpu ? 8000 : 20000));
const helpers = fs.readFileSync(path.join(here, 'helpers.js'), 'utf8'), body = fs.readFileSync(path.resolve(arg('views', path.join(here, 'views.js'))), 'utf8');
fs.mkdirSync(out, { recursive: true });
await page.exposeFunction('__save', (name, url) => { fs.writeFileSync(path.join(out, name + '.png'), Buffer.from(url.split(',')[1], 'base64')); console.log('wrote', name); });
// data files from a views script, base64, a piece at a time
await page.exposeFunction('__write', (n, t, first) => { (first ? fs.writeFileSync : fs.appendFileSync)(path.join(out, path.basename(n)), Buffer.from(t, 'base64')); });
const res = await page.evaluate(`(async () => { const PRE = ${JSON.stringify(prefix)}, GPU = ${!!gpu}, QUERY = ${JSON.stringify(query === true ? '' : query)};\n${helpers}\nreturn await (async () => { ${body} })(); })()`);
res.renderer = await page.evaluate(() => { const gl = window.__walk.renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; });
fs.writeFileSync(path.join(out, prefix + 'results.json'), JSON.stringify(res, null, 1));
console.log(JSON.stringify(res, null, 1));
await browser.close(); server.close();
