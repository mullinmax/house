// Training views for a room's gaussian splat.
//
//   node tools/splat/bake.mjs <config.json> <out_dir> [--views N] [--seed S] [--gpu] [--photo SPP] [--first K] [--raw]
//
// Opens the walkthrough headless, samples camera spots inside the room (config "spots", plan feet), and for every spot
// renders one linear light (HDR, before tone mapping) picture per light group in the config, plus a depth picture.
// Light adds up: the room lit by the cans and the pendants together is the cans picture plus the pendants picture.
// So the splat learns one colour per group for every gaussian, and the viewer fades each group's share in and out.
//
// Raster mode (default) uses the normal renderer: quick, exact shapes, but no bounced light and no shadows from the
// room lights. It is for teaching the splat its shape. --photo SPP uses Photo mode's path tracer for SPP samples a
// picture instead, for fine tuning the colours (slow: use it for a smaller set of spots). Each photo goes through Photo
// mode's denoiser before it is saved (the grain would otherwise be learned as glitter); --raw keeps the raw samples.
//
// Output: cameras.json (intrinsics, camera to world matrices in three.js world metres, y up, camera looks down -z)
// and per view v####_<group>.f16 (RGB half floats, rows top to bottom) and v####_depth.f16 (metres along -z, 0 = sky).
import { createRequire } from 'node:module';
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const { chromium } = createRequire(import.meta.url)('playwright');

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : (args[i + 1] === undefined || args[i + 1].startsWith('--') ? true : args[i + 1]); };
const cfgPath = path.resolve(args[0]), out = path.resolve(args[1]);
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const N = +opt('--views', 300), SEED = +opt('--seed', 1), GPU = !!opt('--gpu', false), SPP = +opt('--photo', 0), FIRST = +opt('--first', 0), RAW = !!opt('--raw', false);
cfg.__raw = RAW;
fs.mkdirSync(out, { recursive: true });
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..');

const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.glb': 'model/gltf-binary', '.css': 'text/css', '.wasm': 'application/wasm', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  const f = path.join(root, decodeURIComponent(req.url.split('?')[0]));
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
}).listen(0);
const port = server.address().port;

const glArgs = GPU ? ['--use-gl=angle', '--use-angle=vulkan', '--enable-features=Vulkan,DefaultANGLEVulkan,VulkanFromANGLE', '--ignore-gpu-blocklist', '--enable-gpu']
  : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
// In a container the NVIDIA toolkit mounts libGLX_nvidia / libEGL_nvidia but often not the loader json files that
// point Vulkan and EGL at them, so Chromium falls back to SwiftShader. Write our own unless the system has them.
const env = { ...process.env };
if (GPU) {
  const has = (d) => fs.existsSync(d) && fs.readdirSync(d).some((f) => f.includes('nvidia'));
  const dir = path.join(out, '.nv-icd'); fs.mkdirSync(dir, { recursive: true });
  if (!env.VK_ICD_FILENAMES && !has('/usr/share/vulkan/icd.d') && !has('/etc/vulkan/icd.d')) {
    fs.writeFileSync(path.join(dir, 'nvidia_icd.json'), JSON.stringify({ file_format_version: '1.0.1', ICD: { library_path: 'libGLX_nvidia.so.0', api_version: '1.3.0' } }));
    env.VK_ICD_FILENAMES = path.join(dir, 'nvidia_icd.json');
  }
  if (!env.__EGL_VENDOR_LIBRARY_FILENAMES && !has('/usr/share/glvnd/egl_vendor.d')) {
    fs.writeFileSync(path.join(dir, '10_nvidia.json'), JSON.stringify({ file_format_version: '1.0.0', ICD: { library_path: 'libEGL_nvidia.so.0' } }));
    env.__EGL_VENDOR_LIBRARY_FILENAMES = path.join(dir, '10_nvidia.json');
  }
}
const browser = await chromium.launch({ args: glArgs, env });
const [W, H] = cfg.size;
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
page.on('pageerror', (e) => console.error('page error:', e.message));
page.on('console', (m) => { if (m.type() === 'error') console.error('console:', m.text()); });
await page.goto(`http://127.0.0.1:${port}/site/index.html?dpr=1&show=furniture`);
await page.waitForFunction('window.__allLoaded', null, { timeout: 600000 });
await page.waitForTimeout(2000);
console.log('gpu:', await page.evaluate(() => { const gl = window.__walk.renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : '?'; }));

// set up the scene once: layers, loop off, our own lights for every group
await page.evaluate(async (cfg) => {
  const Wk = window.__walk, T = window.__T, F = 0.3048;
  Wk.renderer.setAnimationLoop(null);
  const flip = (id, on) => { const el = document.getElementById(id); if (el && el.checked !== on) { el.checked = on; el.dispatchEvent(new Event('change', { bubbles: true })); } };
  for (const id of cfg.layers_on || []) flip(id, true);
  for (const id of cfg.layers_off || []) flip(id, false);
  if (window.__allLazy) await window.__allLazy;
  const plan = (p) => new T.Vector3(p[0] * F, p[2] * F, p[1] * F);
  const S = (window.__bake = { groups: {}, plan }); window.__bakeFov = cfg.fov; window.__bakeRaw = !!cfg.__raw;
  for (const g of cfg.groups) {
    const ls = [];
    for (const L of g.lights || []) {
      let l;
      if (L.type === 'spot') {
        l = new T.SpotLight(L.color || 0xfff0dd, 1, 0, (L.angle || 55) * Math.PI / 180, 0.6, 2);
        l.position.copy(plan(L.at)); l.target.position.copy(plan([L.at[0], L.at[1], 0])); Wk.scene.add(l.target);
      } else l = new T.PointLight(L.color || 0xffd9a8, 1, 0, 2), l.position.copy(plan(L.at));
      l.power = L.lm; l.userData.bakePower = L.lm; l.visible = false; l.castShadow = false;
      Wk.scene.add(l); ls.push(l);
    }
    S.groups[g.id] = { kind: g.kind || 'lights', lights: ls };
  }
  // the viewer's own lights
  S.sun = Wk.scene.children.find((o) => o.isDirectionalLight); S.hemi = Wk.scene.children.find((o) => o.isHemisphereLight); S.fill = Wk.scene.children.find((o) => o.isAmbientLight);
  S.day = { sun: S.sun.intensity, hemi: S.hemi.intensity, fill: S.fill.intensity, env: Wk.scene.environmentIntensity, bg: Wk.scene.background };
  Wk.scene.fog = null;
  const rt = new T.WebGLRenderTarget(cfg.size[0], cfg.size[1], { type: T.HalfFloatType, samples: 4, colorSpace: T.LinearSRGBColorSpace });
  const drt = new T.WebGLRenderTarget(cfg.size[0], cfg.size[1], { type: T.FloatType });
  S.rt = rt; S.drt = drt;
  S.depthMat = new T.ShaderMaterial({ vertexShader: 'varying float vz; void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); vz = -mv.z; gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'varying float vz; void main(){ gl_FragColor = vec4(vz, 0.0, 0.0, 1.0); }', side: T.DoubleSide });
  // Photo mode's path tracer for one picture: open, render until it has spp samples, read its linear float result
  window.__bakePhoto = async (spp) => {
    const P = window.__photo, r = Wk.renderer;
    await P.open(); P.start();
    const t0 = performance.now();
    while (P.samples < spp) {
      P.frame(); await new Promise((res) => setTimeout(res, 0));
      if (performance.now() - t0 > 30 * 60e3) throw new Error('photo timed out at ' + P.samples + ' samples');
    }
    const den = window.__bakeRaw ? null : P.denoised();
    if (!window.__bakeRaw && !den) throw new Error('photo denoiser not available (no guides); use --raw to bake without it');
    const rt = den || P.tracer.target, w = rt.width, h = rt.height, half = rt.texture.type === T.HalfFloatType;
    const a = half ? new Uint16Array(w * h * 4) : new Float32Array(w * h * 4);
    r.readRenderTargetPixels(rt, 0, 0, w, h, a);
    P.close();
    const o = new Uint16Array(w * h * 3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) { const v = a[((h - 1 - y) * w + x) * 4 + c]; o[(y * w + x) * 3 + c] = half ? v : T.DataUtils.toHalfFloat(v); }
    if (w !== cfg.size[0] || h !== cfg.size[1]) throw new Error(`photo came out ${w}x${h}, not the bake size`);
    return o;
  };
  // a camera spot is usable if the floor (not the island or a counter) is under it and nothing is within 0.35 m
  const ray = new T.Raycaster(); ray.firstHitOnly = true;
  const objs = Wk.colliders.length ? Wk.colliders : [Wk.scene];
  S.clear = (p, eye) => {
    ray.set(p, new T.Vector3(0, -1, 0)); ray.far = 10;
    const h = ray.intersectObjects(objs, true)[0];
    if (!h || p.y - h.point.y < eye - 0.08) return false;          // something stands under the spot higher than the slab
    for (const d of [[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, 1, 0], [0.7, 0, 0.7], [-0.7, 0, 0.7], [0.7, 0, -0.7], [-0.7, 0, -0.7]]) {
      ray.set(p, new T.Vector3(...d).normalize()); ray.far = 0.35;
      if (ray.intersectObjects(objs, true).length) return false;
    }
    return true;
  };
}, cfg);

// camera spots
let s = SEED >>> 0; const rnd = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
const lerp = (r, t) => r[0] + (r[1] - r[0]) * t;
const views = [];
for (let tries = 0; views.length < N && tries < N * 50; tries++) {
  const p = [lerp(cfg.spots.x, rnd()), lerp(cfg.spots.y, rnd()), lerp(cfg.spots.z, rnd())];
  const yaw = rnd() * 360, pitch = -35 + rnd() * 60;
  const ok = await page.evaluate(([p]) => { const S = window.__bake; return S.clear(S.plan(p), p[2] * 0.3048); }, [p]);
  if (ok) views.push({ p, yaw, pitch });
}
console.log('spots', views.length);

const fy = H / 2 / Math.tan(cfg.fov * Math.PI / 360);
const cams = { w: W, h: H, fl_x: fy, fl_y: fy, cx: W / 2, cy: H / 2, units: 'm', axes: 'three.js world, y up, camera looks down -z', groups: cfg.groups.map((g) => ({ id: g.id, label: g.label })), bounds_ft: cfg.bounds, mode: SPP ? `photo ${SPP}${RAW ? ' raw' : ' denoised'}` : 'raster', frames: [] };
const t0 = Date.now();
for (let i = FIRST; i < views.length; i++) {
  const v = views[i];
  const res = await page.evaluate(async ({ v, groups, spp }) => {
    const Wk = window.__walk, T = window.__T, S = window.__bake, cam = Wk.camera, r = Wk.renderer, sc = Wk.scene;
    cam.position.copy(S.plan(v.p)); cam.rotation.set(v.pitch * Math.PI / 180, v.yaw * Math.PI / 180, 0, 'YXZ');
    cam.fov = window.__bakeFov; cam.aspect = S.rt.width / S.rt.height; cam.updateProjectionMatrix(); cam.updateMatrixWorld(true);
    const f16 = (rt) => {
      const n = rt.width * rt.height, a = new Uint16Array(n * 4); r.readRenderTargetPixels(rt, 0, 0, rt.width, rt.height, a);
      const o = new Uint16Array(n * 3);                 // drop alpha, flip rows to top first
      for (let y = 0; y < rt.height; y++) for (let x = 0; x < rt.width; x++) { const si = ((rt.height - 1 - y) * rt.width + x) * 4, di = (y * rt.width + x) * 3; o[di] = a[si]; o[di + 1] = a[si + 1]; o[di + 2] = a[si + 2]; }
      return o;
    };
    const b64 = (u16) => { const u8 = new Uint8Array(u16.buffer); let s = ''; for (let i = 0; i < u8.length; i += 32768) s += String.fromCharCode.apply(null, u8.subarray(i, i + 32768)); return btoa(s); };
    const setGroup = (id) => {
      const day = id === 'day';
      S.sun.intensity = day ? S.day.sun : 0; S.hemi.intensity = day ? S.day.hemi : 0; S.fill.intensity = day ? S.day.fill : 0;
      sc.environmentIntensity = day ? S.day.env : 0; sc.background = day ? S.day.bg : new T.Color(0);
      sc.traverse((o) => { if (o.isPointLight && !Object.values(S.groups).some((g) => g.lights.includes(o))) o.visible = false; });   // the night pool
      for (const [gid, g] of Object.entries(S.groups)) for (const l of g.lights) l.visible = gid === id;
      r.shadowMap.needsUpdate = true;
    };
    const out = {};
    const tm = r.toneMapping; r.toneMapping = T.NoToneMapping;
    for (const g of groups) {
      setGroup(g);
      if (spp) out[g] = b64(await window.__bakePhoto(spp));
      else { r.setRenderTarget(S.rt); r.clear(); r.render(sc, cam); r.setRenderTarget(null); out[g] = b64(f16(S.rt)); }
    }
    // depth
    // glass is left out of the depth, so a window's pixels measure what is behind it (outdoors, outside the bounds)
    const glass = []; sc.traverse((o) => { if (o.isMesh && o.visible && [].concat(o.material).some((m) => m && (m.transparent && m.opacity < 0.95 || m.transmission > 0))) { glass.push(o); o.visible = false; } });
    const om = sc.overrideMaterial, bg = sc.background; sc.overrideMaterial = S.depthMat; sc.background = null;
    r.setClearColor(0, 0); r.setRenderTarget(S.drt); r.clear(); r.render(sc, cam); r.setRenderTarget(null);
    sc.overrideMaterial = om; sc.background = bg; r.toneMapping = tm;
    for (const o of glass) o.visible = true;
    const n = S.drt.width * S.drt.height, a = new Float32Array(n * 4); r.readRenderTargetPixels(S.drt, 0, 0, S.drt.width, S.drt.height, a);
    const d = new Float32Array(n); for (let y = 0; y < S.drt.height; y++) for (let x = 0; x < S.drt.width; x++) d[y * S.drt.width + x] = a[((S.drt.height - 1 - y) * S.drt.width + x) * 4];
    const dh = new Uint16Array(n); for (let k = 0; k < n; k++) dh[k] = T.DataUtils.toHalfFloat(d[k]);
    out.depth = b64(dh);
    return { imgs: out, c2w: cam.matrixWorld.toArray() };
  }, { v, groups: cfg.groups.map((g) => g.id), spp: SPP }).catch((e) => { console.error('view', i, e.message); return null; });
  if (!res) continue;
  const name = `v${String(i).padStart(4, '0')}`;
  for (const [k, b] of Object.entries(res.imgs)) fs.writeFileSync(path.join(out, `${name}_${k}.f16`), Buffer.from(b, 'base64'));
  cams.frames.push({ name, c2w: res.c2w, spot_ft: v.p, yaw: v.yaw, pitch: v.pitch });
  fs.writeFileSync(path.join(out, 'cameras.json'), JSON.stringify(cams));
  if (i % 10 === 0) console.log(`view ${i}/${views.length} ${((Date.now() - t0) / 1000 / (i - FIRST + 1)).toFixed(1)} s each`);
}
await browser.close(); server.close();
