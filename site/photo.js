// Photo mode: a path-traced still of the current view (three-gpu-pathtracer), for a picture to save.
// The normal view fakes most of its light: a hemisphere light that reaches every surface, a blurred sky reflection and one
// shadow map. Here light is followed for real: it comes in through the windows, bounces off the floor onto the ceiling,
// glass reflects and lets light through, and the room lights at night are the fixtures themselves. It takes seconds to
// minutes instead of a frame, so it is a mode: the walkthrough pauses, samples pile up on the canvas, and Save PNG keeps it.
//
// What the photo is built from is exactly what the normal renderer would draw: every mesh whose own and whose parents'
// visible flags are on and that sits on a camera layer. That means the merged draw batches (with only the pieces of the
// layers that are switched on), the see-through pieces, fan blades and instanced trees, and never the hidden originals.
// The path tracer has no clipping planes, so the height slice is cut into the triangles here (clipTris).
// Not in the photo: fog, the tape measure, and the duct x-ray's "through everything" trick (ducts keep their x-ray
// colours but walls hide them). The hemisphere and ambient lights have no meaning to a path tracer; the sky lights instead.
//
// Indoors the sky gets help. A room sees the sky through a few windows, a percent or two of all directions, so rays sent
// toward the sky nearly all die on a wall and the picture stays speckled for thousands of samples. So when the camera is
// under a roof, the few windows it can see each become a soft light of the window's size, with the sky's average colour,
// shining into the room (a "sky portal", the usual trick for interiors), and the sky itself stops lighting. The path
// tracer aims at those directly and a room clears up in hundreds of samples. The sun still comes through the glass as
// itself. Outdoors, or looking down into a sliced house, the sky lights everything as it is. Two more things keep
// rooms from staying speckled: glowing parts are turned down (photoMat) and bounced light is capped per sample (open).
import * as THREE from 'three';

const SUN_HALF_ANGLE = 0.008;       // radians. A shade over the real sun (0.0047) so shadow edges soften visibly
const MAX_PORTALS = 4, PORTAL_REACH = 18;      // window lights: the few windows that fill most of the camera's sky, within this many metres
const CLAMP = 2.5;                  // the bounced light in one sample may not be brighter than this many times display white (see open)
const KEY = 0.1;                    // exposure without a normal frame to match: the picture's typical (log average) light is brought up to this, never down

// The ray search tree (BVH) over half a million triangles takes a couple of seconds on a laptop and far longer on a
// phone, and built on the page it froze everything, the panel included. three-mesh-bvh ships a self contained worker for
// it; this is the small page side that hands it the triangles and takes the tree back. The time is the same, but the
// page keeps answering, the panel can show how far along it is, and the GPU program compiles meanwhile.
class BVHWorker {
  constructor(url) {
    this.worker = new Worker(url);
    this.ready = new Promise((res, rej) => {
      this.worker.onmessage = (e) => { if (e.data && e.data.type === 'ready') { this.worker.onmessage = null; res(); } };
      this.worker.onerror = (e) => { e.preventDefault(); rej(new Error(e.message || 'the BVH worker did not load')); };
    });
    this.ready.catch(() => {});
  }
  async generate(geometry, options = {}) {
    await this.ready;
    const { MeshBVH } = await import('three-mesh-bvh');
    return new Promise((resolve, reject) => {
      const w = this.worker, onProgress = options.onProgress;
      w.onerror = (e) => { e.preventDefault(); reject(new Error(e.message || 'the BVH worker failed')); };
      w.onmessage = ({ data }) => {
        if (data.error) { w.onmessage = null; reject(new Error(String(data.error))); return; }
        if (!data.serialized) { if (onProgress) onProgress(data.progress); return; }
        w.onmessage = null;
        const ser = data.serialized, bvh = MeshBVH.deserialize(ser, geometry, { setIndex: false });
        if (ser.index && !geometry.index) geometry.setIndex(new THREE.BufferAttribute(ser.index, 1, false));
        else if (ser.index && !bvh.indirect) { geometry.index.array.set(ser.index); geometry.index.needsUpdate = true; }
        if (onProgress) onProgress(1);
        resolve(bvh);
      };
      const position = geometry.attributes.position.array.slice(), index = geometry.index ? geometry.index.array.slice() : null;
      const opts = { ...options, onProgress: null, range: null, includedProgressCallback: !!onProgress, groups: geometry.groups.map((g) => ({ ...g })) };
      w.postMessage({ index, position, normalized: geometry.attributes.position.normalized, options: opts }, index ? [position.buffer, index.buffer] : [position.buffer]);
    });
  }
}
const BVH_WORKER_URL = new URL('./vendor/three-mesh-bvh/generateMeshBVH.worker.js', import.meta.url);

// Fixed picture sizes (Maxwell, 11/28/2026): the picture keeps its size when the window changes, and Save gives it at
// exactly that size. Screen is the window's own size when the photo starts (capped as below).
const SIZES = { screen: null, '720p': [1280, 720], '1080p': [1920, 1080], '1440p': [2560, 1440], '4k': [3840, 2160] };

export function createPhoto({ renderer, scene, camera, sun, sky = () => null, roomLights = () => [], draw = null, touch = false, toast = () => {}, onOpen = () => {}, onClose = () => {} }) {
  // Limits. A float target of 2 megapixels is about 100 MB with its two blend partners; phones get half of everything.
  const MAX_TILES = 16, TILE_MS = 60, FRAME_GPU_MS = 25, MAX_BATCH = 256, MAX_INFLIGHT = 4;
  const MAX_PIXELS = touch ? 0.6e6 : 2.1e6, MAX_TRIS = touch ? 1.2e6 : 4e6, MAX_SAMPLES = touch ? 200 : 1000;
  const pcam = new THREE.PerspectiveCamera();      // the photo's own camera: the view's, at the picture's shape
  let PT = null, pt = null, pscene = null, psun = null, plights = [], sunDir = new THREE.Vector3();
  let active = false, ready = false, go = false, picking = false, sig = 0, builds = 0, saved = null, skipped = 0, tris = 0, trimmed = 0;
  let autoExp = 1, stops = 0, expAt = 0, lastShown = -1, lastW = 0, lastH = 0, frameMs = 0, lastT = 0, done = false, token = 0;
  let texInfo = { layers: 0, empty: 0, cpu: false }, forceCpuTex = false, lost = false, inflight = [], timings = [], timer = undefined, batch = 1, gpuMs = 0, timed = false, speed = { t: 0, s: 0, sps: 0 }, minTiles = 2, resumes = 0, resumeAfterLoss = false;
  // Gentle: this browser has lost the GPU during a photo before (remembered). Smaller pieces of work per draw, fewer
  // bounces and no compiling in the background.
  let guideA = null, guideN = null, den = [null, null], denOut = null, denoiseOn = true;
  try { denoiseOn = localStorage.getItem('photoDenoise') !== '0'; } catch (err) { /* private window */ }
  let gentle = false;      // set below, once the GPU's name is known
  let redos = 0, dirty = false, snap = null, shown = false, W = 0, H = 0, warming = null, bvhWorker = null, size = 'screen', envTex = null, envFrom = null, aim = 0, clampU = { value: 1e9 }, clamped = false, panes = [], skyMean = new THREE.Color(0.5, 0.6, 0.75), portals = 0, inside = false;

  // ---- the small panel, and a sheet over the page that swallows clicks and touches while the photo runs
  const css = document.createElement('style');
  css.textContent = `#photoShield { position: fixed; inset: 0; z-index: 39; touch-action: none; cursor: progress; }
#photoPanel { position: fixed; left: 50%; bottom: max(14px, env(safe-area-inset-bottom)); transform: translateX(-50%); z-index: 40; display: grid; gap: 8px;
  background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 10px 14px; backdrop-filter: blur(6px);
  width: min(360px, calc(100vw - 24px)); touch-action: manipulation; }
#photoPanel .ptop { display: flex; align-items: baseline; gap: 10px; }
#photoPanel b { font: 600 .95rem var(--display); }
#photoPanel .pstat { flex: 1; color: var(--muted); font-size: .82rem; font-variant-numeric: tabular-nums; }
#photoPanel label { font-size: .8rem; color: var(--muted); }
#photoPanel select { margin-left: 6px; }
#photoPanel .row button { flex: 1; }
#photoPanel .pgpu { color: var(--muted); font-size: .72rem; overflow-wrap: anywhere; }
#photoPanel [data-p="go"] { font-weight: 600; }
body.photo #panel, body.photo #bar, body.photo #info, body.photo #cross, body.photo #prompt, body.photo #stick, body.photo #hint,
body.photo #measure, body.photo #mLabel, body.photo #fCrouch, body.photo #hold { display: none !important; }`;
  document.head.append(css);
  const shield = document.createElement('div'); shield.id = 'photoShield'; shield.hidden = true;
  const panel = document.createElement('div'); panel.id = 'photoPanel'; panel.hidden = true; panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', 'Photo');
  panel.innerHTML = `<div class="ptop"><b>Photo</b><span class="pstat"></span></div>
<label>Brightness <input type="range" min="-2" max="2" step="0.1" value="0" aria-label="Brightness"></label>
<label><input type="checkbox" data-p="den"> Denoise</label>
<label>Size <select aria-label="Picture size"><option value="screen">Screen</option><option value="720p">720p (1280 x 720)</option><option value="1080p">1080p (1920 x 1080)</option><option value="1440p">1440p (2560 x 1440)</option>${touch ? '' : '<option value="4k">4K (3840 x 2160)</option>'}</select></label>
<div class="pgpu"></div><div class="pgpu pspeed"></div>
<div class="row"><button data-p="go" title="Start the picture at the size above">Render</button></div>
<div class="row"><button data-p="save" title="Save the picture as it is now. More samples make it cleaner">Save PNG</button><button data-p="close" title="Back to the walkthrough (Esc)">Close</button></div>`;
  document.body.append(shield, panel);
  const stat = panel.querySelector('.pstat'), slider = panel.querySelector('input[type=range]'), sizeSel = panel.querySelector('select');
  try { const v = localStorage.getItem('photoSize'); if (v && v in SIZES && [...sizeSel.options].some((o) => o.value === v)) size = v; } catch (err) { /* private window */ }
  sizeSel.value = size;
  // Nothing renders until Render is pressed, so the menu is never fighting the path tracer for the page (Maxwell,
  // 11/28/2026: the open menu lagged while samples came in). A new size picked mid picture stops it and waits for Render
  // again, and while the menu has focus the tracer stands still, so it opens and scrolls at full speed.
  const goBtn = panel.querySelector('[data-p="go"]');
  const waitForGo = () => { go = false; goBtn.hidden = false; goBtn.textContent = shown ? `Render at ${label()}` : 'Render'; if (ready) say('Pick a size, then press Render'); };
  const label = () => sizeSel.options[sizeSel.selectedIndex].text.replace(/ \(.*/, '');
  sizeSel.onchange = () => {
    size = sizeSel.value; try { localStorage.setItem('photoSize', size); } catch (err) { /* private window */ }
    if (active && go) waitForGo(); else if (active) goBtn.textContent = shown ? `Render at ${label()}` : 'Render';
  };
  sizeSel.addEventListener('focus', () => { picking = true; });
  sizeSel.addEventListener('blur', () => { picking = false; lastT = 0; });
  const denBox = panel.querySelector('[data-p="den"]'); denBox.checked = denoiseOn;
  denBox.onchange = () => { denoiseOn = denBox.checked; try { localStorage.setItem('photoDenoise', denoiseOn ? '1' : '0'); } catch (err) { /* private window */ } dirty = true; showPass(); };
  goBtn.onclick = () => { resumes = 0; start(); };
  slider.oninput = () => { stops = parseFloat(slider.value); applyExposure(); };
  panel.querySelector('[data-p="save"]').onclick = () => save();
  panel.querySelector('[data-p="close"]').onclick = () => close();
  for (const ev of ['pointerdown', 'pointermove', 'pointerup', 'wheel', 'contextmenu', 'click']) shield.addEventListener(ev, (e) => { e.stopPropagation(); if (ev !== 'click') e.preventDefault(); }, { passive: false });
  // Which GPU the browser gave the page. A laptop with two (Intel and NVIDIA) may hand a web page the slow one
  // whatever the page asks for (Chrome on Windows follows Windows' own per app setting), so the panel says which.
  const gpuName = (() => {
    try {
      const gl = renderer.getContext(), ext = gl.getExtension('WEBGL_debug_renderer_info');
      const raw = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
      return String(raw).replace(/^ANGLE \((.*)\)$/, '$1').replace(/ Direct3D.*$/, '').replace(/\s*\(0x[0-9A-Fa-f]+\)/g, '');
    } catch (err) { return 'unknown'; }
  })();
  panel.querySelector('.pgpu').textContent = `GPU: ${gpuName}`;
  console.info('photo: GPU in use:', gpuName);
  // Gentle is remembered per GPU: a reset on a laptop's Intel chip says nothing about its NVIDIA one (Maxwell,
  // 11/28/2026: the flag set on Intel kept the NVIDIA GPU on tiny tiles and 4 bounces).
  try { gentle = localStorage.getItem('photoGentle') === gpuName; } catch (err) { /* private window */ }
  const speedEl = panel.querySelector('.pspeed');
  function showSpeed() {
    if (!pt) { speedEl.textContent = ''; return; }
    const x = pt.tiles.x;
    speedEl.textContent = `${speed.sps >= 10 ? Math.round(speed.sps) : speed.sps.toFixed(1)} samples/s · ${x * x} tile${x > 1 ? 's' : ''} · ${batch} per frame · ${timed ? gpuMs.toFixed(1) + ' ms each' : 'no GPU timer'}${gentle ? ' · gentle' : ''}`;
  }
  const say = (t) => { if (stat.textContent !== t) stat.textContent = t; };
  // Tone mapping happens when the float picture is put on the canvas, so brightness changes at once and costs no samples.
  const applyExposure = () => { renderer.toneMappingExposure = autoExp * 2 ** stops; dirty = true; };

  // ---- what would be drawn: the same test the renderer makes (visible all the way up, on a camera layer)
  function drawn(cb) {
    const walk = (o) => {
      if (!o.visible) return;
      if (o.isMesh && o.layers.test(camera.layers) && o.geometry && o.geometry.attributes.position) {
        const m = Array.isArray(o.material) ? o.material[0] : o.material;
        if (m && m.visible && m.toneMapped !== false) cb(o, m);        // not tone mapped = a tool overlay (tape measure pins)
      }
      for (const c of o.children) walk(c);
    };
    walk(scene);
  }
  // ---- what can reach the picture. Light bounces, so the photo needs more than what is on screen: everything within
  // NEAR of the camera stays (the whole house from any room, the yard around it). Past that, a piece stays only if it is
  // in view (a few degrees past the frame's edges, seen through a window) or could cast a sun shadow onto the near
  // part. The far woods behind or beside the camera go: they cost memory, BVH depth and build time and add nothing.
  const NEAR = 30, EDGE = THREE.MathUtils.degToRad(10);
  const _e = new THREE.Vector3(), _f = new THREE.Vector3(), _c = new THREE.Vector3(), _s = new THREE.Sphere();
  let trim = true, viewCos = 0;
  function aimReach() {
    camera.getWorldPosition(_e); camera.getWorldDirection(_f);
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2), asp = Math.max(camera.aspect, 16 / 9);
    viewCos = Math.atan(t * Math.sqrt(1 + asp * asp)) + EDGE;            // half the frame's diagonal, plus the margin
  }
  function reaches(c, r) {
    if (!trim) return true;
    const d = _c.subVectors(c, _e).length();
    if (d - r < NEAR) return true;
    _c.divideScalar(d);
    const spread = Math.asin(Math.min(1, r / d));
    if (Math.acos(THREE.MathUtils.clamp(_c.dot(_f), -1, 1)) < viewCos + spread) return true;
    // a sun shadow onto anything within NEAR comes from inside this cone around the sun's direction
    return sun.visible && sun.intensity > 0 && Math.acos(THREE.MathUtils.clamp(_c.dot(sunDir), -1, 1)) < Math.asin(Math.min(1, (NEAR + r) / d)) + EDGE;
  }
  function sphereOf(o, j) {
    const g = o.geometry; if (!g.boundingSphere) g.computeBoundingSphere();
    if (o.isInstancedMesh) { o.getMatrixAt(j, _m); _m.premultiply(o.matrixWorld); } else _m.copy(o.matrixWorld);
    return _s.copy(g.boundingSphere).applyMatrix4(_m);
  }
  // the copies of an instanced piece that can reach the picture (null: all of them, or not instanced)
  function kept(o) {
    if (!o.isInstancedMesh || !trim) return null;
    const out = [];
    for (let j = 0; j < o.count; j++) { const b = sphereOf(o, j); if (reaches(b.center, b.radius)) out.push(j); }
    return out.length === o.count ? null : out;
  }
  const keepsWhole = (o) => o.isInstancedMesh || (() => { const b = sphereOf(o, 0); return reaches(b.center, b.radius); })();

  // One number for everything the photo depends on. Same number as last time: the built scene and its BVH are kept
  // and only the camera moves. A door, a layer, the slice, day or night, a fan's angle all change it.
  const f32 = new Float32Array(16), u32 = new Uint32Array(f32.buffer);
  function signature() {
    let h = 2166136261;
    const add = (n) => { h = Math.imul(h ^ (n | 0), 16777619); };
    const addF = (arr, n) => { for (let i = 0; i < n; i++) f32[i] = arr[i]; for (let i = 0; i < n; i++) add(u32[i]); };
    aimReach();
    drawn((o, m) => {
      if (!keepsWhole(o)) return;
      const ks = kept(o); if (ks) { add(ks.length); for (const j of ks) add(j); }
      const g = o.geometry, dr = g.drawRange;
      add(o.id); add(g.id); add(g.attributes.position.version); add(g.index ? g.index.version : 0); add(dr.start); add(Math.min(dr.count, 1e9)); add(o.count || 0);
      // the fields the photo reads, not material.version: the ambient occlusion pass bumps that on see-through materials every frame
      add(m.id); add(m.color ? m.color.getHex() : 0); add(m.emissive ? m.emissive.getHex() : 0); add(m.map ? m.map.id : 0); add(m.side); add(m.transparent ? 1 : 0);
      addF([m.opacity, m.emissiveIntensity || 0, m.roughness || 0, m.metalness || 0, m.alphaTest || 0], 5);
      addF(o.matrixWorld.elements, 16);
      for (const p of m.clippingPlanes || []) addF([p.normal.x, p.normal.y, p.normal.z, Math.min(p.constant, 1e5)], 4);
    });
    scene.traverse((o) => { if (o.isLight && o.visible) { add(o.id); addF([o.intensity, o.color.r, o.color.g, o.color.b], 4); addF(o.matrixWorld.elements, 16); } });
    const bg = scene.background; add(bg ? (bg.isColor ? bg.getHex() : bg.id) : 0);
    addF([sunDir.x, sunDir.y, sunDir.z], 3);
    return h;
  }

  // ---- geometry for the path tracer: world space, plain floats, cut at the slice
  // A batch is already world space floats, so it is handed over as it is (only its index is trimmed to what is drawn).
  // Everything else (quantized glTF pieces, instanced trees) is baked here, one copy per instance.
  const _m = new THREE.Matrix4(), _n = new THREE.Matrix3(), _v = new THREE.Vector3(), IDENT = new THREE.Matrix4();
  const plainFloat = (a) => a && a.array instanceof Float32Array && !a.isInterleavedBufferAttribute && !a.normalized;
  function bake(o, planes, which = null) {
    const g = o.geometry, P = g.attributes.position, N = g.attributes.normal, U = g.attributes.uv, I = g.index;
    const nv = P.count, total = I ? I.count : nv, i0 = Math.min(g.drawRange.start, total), ni = Math.floor(Math.min(g.drawRange.count, total - i0) / 3) * 3;
    if (ni <= 0) return null;
    const k = which ? which.length : o.isInstancedMesh ? o.count : 1;
    if (k === 0) return null;
    let pos, nor = null, uv = null, idx;
    if (k === 1 && !o.isInstancedMesh && o.matrixWorld.equals(IDENT) && plainFloat(P) && (!N || plainFloat(N)) && (!U || plainFloat(U)) && I) {
      pos = P.array; nor = N ? N.array : null; uv = U ? U.array : null; idx = I.array.subarray(i0, i0 + ni);
    } else {
      pos = new Float32Array(nv * k * 3); if (N) nor = new Float32Array(nv * k * 3); if (U) uv = new Float32Array(nv * k * 2); idx = new Uint32Array(ni * k);
      for (let j = 0; j < k; j++) {
        if (o.isInstancedMesh) { o.getMatrixAt(which ? which[j] : j, _m); _m.premultiply(o.matrixWorld); } else _m.copy(o.matrixWorld);
        _n.getNormalMatrix(_m);
        const v0 = j * nv, flip = _m.determinant() < 0;            // a mirrored piece: restore the winding
        for (let i = 0, a = v0 * 3; i < nv; i++, a += 3) {
          _v.fromBufferAttribute(P, i).applyMatrix4(_m); pos[a] = _v.x; pos[a + 1] = _v.y; pos[a + 2] = _v.z;
          if (N) { _v.fromBufferAttribute(N, i).applyMatrix3(_n).normalize(); nor[a] = _v.x; nor[a + 1] = _v.y; nor[a + 2] = _v.z; }
          if (U) { uv[(v0 + i) * 2] = U.getX(i); uv[(v0 + i) * 2 + 1] = U.getY(i); }
        }
        for (let t = 0, w = j * ni; t < ni; t += 3, w += 3) {
          const a = I ? I.getX(i0 + t) : i0 + t, b = I ? I.getX(i0 + t + 1) : i0 + t + 1, c = I ? I.getX(i0 + t + 2) : i0 + t + 2;
          idx[w] = v0 + a; idx[w + 1] = v0 + (flip ? c : b); idx[w + 2] = v0 + (flip ? b : c);
        }
      }
    }
    let d = { pos, nor, uv, idx };
    for (const p of planes) { d = clipTris(d, p); if (!d.idx.length) return null; }
    const out = new THREE.BufferGeometry();
    out.setAttribute('position', new THREE.BufferAttribute(d.pos, 3));
    if (d.nor) out.setAttribute('normal', new THREE.BufferAttribute(d.nor, 3));
    if (d.uv) out.setAttribute('uv', new THREE.BufferAttribute(d.uv, 2));
    out.setIndex(new THREE.BufferAttribute(d.idx, 1));
    return out;
  }
  // The height slice. The renderer throws away pixels on the far side of the plane; here the triangles are cut instead:
  // one wholly on the kept side stays, one wholly beyond goes, and one that crosses is trimmed along the plane (a
  // corner becomes one triangle, the other case a quad of two), with normals and texture coordinates carried to the new
  // corners. Cut solids are left open, as in the normal view, where the inside faces are shown as the cut face.
  function clipTris({ pos, nor, uv, idx }, plane) {
    const nx = plane.normal.x, ny = plane.normal.y, nz = plane.normal.z, c = plane.constant;
    const dist = (i) => nx * pos[i * 3] + ny * pos[i * 3 + 1] + nz * pos[i * 3 + 2] + c;
    const out = new Uint32Array(idx.length * 2), ep = [], en = [], eu = [];
    let n = 0, nv = pos.length / 3;
    const mid = (a, b, da, db) => {                    // the point where edge a-b meets the plane, as a new vertex
      const t = da / (da - db), s = 1 - t;
      ep.push(pos[a * 3] * s + pos[b * 3] * t, pos[a * 3 + 1] * s + pos[b * 3 + 1] * t, pos[a * 3 + 2] * s + pos[b * 3 + 2] * t);
      if (nor) en.push(nor[a * 3] * s + nor[b * 3] * t, nor[a * 3 + 1] * s + nor[b * 3 + 1] * t, nor[a * 3 + 2] * s + nor[b * 3 + 2] * t);
      if (uv) eu.push(uv[a * 2] * s + uv[b * 2] * t, uv[a * 2 + 1] * s + uv[b * 2 + 1] * t);
      return nv++;
    };
    for (let t = 0; t < idx.length; t += 3) {
      let a = idx[t], b = idx[t + 1], cc = idx[t + 2], da = dist(a), db = dist(b), dc = dist(cc);
      const ins = (da >= 0) + (db >= 0) + (dc >= 0);
      if (ins === 3) { out[n++] = a; out[n++] = b; out[n++] = cc; continue; }
      if (ins === 0) continue;
      // turn the triangle (keeping its winding) until a is kept and c is cut
      for (let r = 0; r < 3 && !(da >= 0 && dc < 0); r++) { const ta = a, tda = da; a = b; da = db; b = cc; db = dc; cc = ta; dc = tda; }
      if (ins === 1) { const ab = mid(a, b, da, db), ac = mid(a, cc, da, dc); out[n++] = a; out[n++] = ab; out[n++] = ac; }
      else { const bc = mid(b, cc, db, dc), ac = mid(a, cc, da, dc); out[n++] = a; out[n++] = b; out[n++] = bc; out[n++] = a; out[n++] = bc; out[n++] = ac; }
    }
    if (!ep.length) return { pos, nor, uv, idx: n === idx.length ? idx : out.slice(0, n) };
    const grow = (src, extra) => { const g = new Float32Array(src.length + extra.length); g.set(src); g.set(extra, src.length); return g; };
    return { pos: grow(pos, ep), nor: nor && grow(nor, en), uv: uv && grow(uv, eu), idx: out.slice(0, n) };
  }

  // ---- materials. The path tracer reads the same fields the renderer does, so nearly every material is used as it is.
  // Glass is the exception: in the normal view it is a faint see-through sheet (real transmission there costs a second
  // pass over the whole scene). For the photo it becomes real glass: all light goes through, tinted a little, and the
  // surface mirrors the room and the sky at grazing angles. No thickness, so a pane does not bend the view behind it.
  // Glowing things are the other exception. Their glow was tuned by eye for the normal view, where it lights nothing.
  // Here anything that glows is a real lamp, and a small one that rays only find by luck: at an indoor exposure a
  // ceiling light lens "off" by day would outshine the windows and fill the room with bright specks. So the glow is
  // turned well down (GLOW): screens and LEDs still read as lit, and at night the room lights do the lighting.
  const GLOW = { day: 0.05, night: 0.3 };
  const glassOf = new Map(), glowOf = new Map();
  let glow = GLOW.day;
  const isGlass = (m) => m.transparent && !m.alphaTest && m.opacity < 0.5 && (m.roughness ?? 1) <= 0.15 && !m.map;
  function photoMat(m) {
    if (!isGlass(m)) {
      if (!(m.emissiveIntensity > 0) || !m.emissive || (!m.emissiveMap && m.emissive.getHex() === 0)) return m;
      const e = m.clone(); e.emissiveIntensity = m.emissiveIntensity * glow; glowOf.set(m, e);
      return e;
    }
    if (!glassOf.has(m)) glassOf.set(m, new THREE.MeshPhysicalMaterial({ name: m.name, side: THREE.DoubleSide }));
    const g = glassOf.get(m);
    g.color.setRGB(1, 1, 1).lerp(m.color, m.opacity);       // what a sheet of this opacity lets through
    g.roughness = m.roughness; g.metalness = 0; g.transmission = 1; g.ior = 1.5; g.thickness = 0;
    return g;
  }

  // ---- the sky as a light. The path tracer wants a float equirect image it can read back (to aim rays at the bright
  // parts); the page's sky is an 8 bit JPEG, so it is converted once. The sun in a JPEG is no brighter than a white
  // cloud, which is right here: the sun itself is the directional light.
  function skyLight() {
    const bg = sky() || (scene.background && scene.background.isTexture ? scene.background : null);
    const from = bg || 'flat';
    if (envTex && envFrom === from) return envTex;
    if (envTex) envTex.dispose();
    let w = 4, h = 2, data;
    if (bg && bg.image) {
      w = 1024; h = 512;
      const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
      const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(bg.image, 0, 0, w, h);
      const px = cx.getImageData(0, 0, w, h).data; data = new Float32Array(w * h * 4);
      const lin = new Float32Array(256); for (let i = 0; i < 256; i++) { const s = i / 255; lin[i] = s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; }
      let r = 0, g = 0, b = 0, wt = 0;
      for (let y = 0; y < h; y++) {      // a data texture's first row is the bottom of the picture
        const k = Math.sin((y + 0.5) / h * Math.PI);          // rows near the poles cover little of the sphere
        for (let x = 0; x < w; x++) {
          const s = ((h - 1 - y) * w + x) * 4, d = (y * w + x) * 4;
          data[d] = lin[px[s]]; data[d + 1] = lin[px[s + 1]]; data[d + 2] = lin[px[s + 2]]; data[d + 3] = 1;
          r += data[d] * k; g += data[d + 1] * k; b += data[d + 2] * k; wt += k;
        }
      }
      skyMean.setRGB(r / wt, g / wt, b / wt);      // what a window gets on average: sky above, ground below
    } else { data = new Float32Array(w * h * 4); for (let i = 0; i < data.length; i += 4) { data[i] = 0.5; data[i + 1] = 0.62; data[i + 2] = 0.78; data[i + 3] = 1; } skyMean.setRGB(0.5, 0.62, 0.78); }
    envTex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat, THREE.FloatType);
    envTex.mapping = THREE.EquirectangularReflectionMapping; envTex.colorSpace = THREE.LinearSRGBColorSpace;
    envTex.minFilter = envTex.magFilter = THREE.LinearFilter; envTex.wrapS = THREE.RepeatWrapping; envTex.needsUpdate = true;
    envFrom = from;
    return envTex;
  }

  // ---- rays against the model as it is shown: is something solid in the way? (For finding the outdoor side of a pane and
  // whether the camera is under a roof.) The hidden originals carry the click BVHs, and a raycast goes by layers, so this
  // sees what is switched on. Glass does not count, nor anything above the slice.
  const ray = new THREE.Raycaster(); ray.camera = camera;
  function blocked(origin, dir, far) {
    ray.set(origin, dir); ray.far = far; ray.layers.mask = camera.layers.mask;
    for (const h of ray.intersectObjects(scene.children, true)) {
      if (!h.object.isMesh) continue;
      const m = Array.isArray(h.object.material) ? h.object.material[0] : h.object.material;
      if (!m || m.toneMapped === false || isGlass(m)) continue;
      if ((m.clippingPlanes || []).some((p) => p.constant < 1e5 && p.distanceToPoint(h.point) < 0)) continue;
      return true;
    }
    return false;
  }
  // The flat panes in a glass mesh. One mesh can hold many panes (every window of the shell is one mesh), so its
  // triangles are grouped into pieces that touch, and each thin flat piece becomes a rectangle: centre, facing, size.
  function findPanes(g, tint) {
    const pos = g.attributes.position.array, idx = g.index.array, key = new Map(), root = [];
    const find = (i) => { while (root[i] !== i) { root[i] = root[root[i]]; i = root[i]; } return i; };
    const id = (v) => { const k = `${Math.round(pos[v * 3] * 500)},${Math.round(pos[v * 3 + 1] * 500)},${Math.round(pos[v * 3 + 2] * 500)}`; let n = key.get(k); if (n === undefined) { n = root.length; root.push(n); key.set(k, n); } return n; };
    const tri = [];
    for (let t = 0; t < idx.length; t += 3) { const a = id(idx[t]), b = id(idx[t + 1]), c = id(idx[t + 2]); root[find(b)] = find(a); root[find(c)] = find(a); tri.push(a); }
    const groups = new Map();
    for (let t = 0; t < tri.length; t++) { const r = find(tri[t]); if (!groups.has(r)) groups.set(r, []); groups.get(r).push(t * 3); }
    const P = (v, out) => out.set(pos[v * 3], pos[v * 3 + 1], pos[v * 3 + 2]), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), out = [];
    for (const ts of groups.values()) {
      let best = 0; const n = new THREE.Vector3();
      for (const t of ts) { P(idx[t], a); P(idx[t + 1], b); P(idx[t + 2], c); b.sub(a); c.sub(a); b.cross(c); const ar = b.length(); if (ar > best) { best = ar; n.copy(b).divideScalar(ar); } }       // the biggest triangle lies in the pane's face
      if (!best) continue;
      const u = Math.abs(n.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0).cross(n).normalize(), v = new THREE.Vector3().crossVectors(n, u).normalize();
      u.crossVectors(v, n);
      const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
      for (const t of ts) for (let k = 0; k < 3; k++) { P(idx[t + k], a); const q = [a.dot(u), a.dot(v), a.dot(n)]; for (let j = 0; j < 3; j++) { lo[j] = Math.min(lo[j], q[j]); hi[j] = Math.max(hi[j], q[j]); } }
      const w = hi[0] - lo[0], h = hi[1] - lo[1], th = hi[2] - lo[2];
      if (w < 0.15 || h < 0.15 || th > 0.12) continue;          // a sliver, or not a flat sheet
      const cen = new THREE.Vector3().addScaledVector(u, (lo[0] + hi[0]) / 2).addScaledVector(v, (lo[1] + hi[1]) / 2).addScaledVector(n, (lo[2] + hi[2]) / 2);
      out.push({ c: cen, n, w, h, th, tint, inward: null });
    }
    return out;
  }
  // A pane is a window if exactly one of its sides looks out at open sky (straight out or a little upward, past the
  // eaves). The other side is the room. Cabinet glass and shower glass have walls on both sides and stay ordinary glass.
  const UP = new THREE.Vector3(0, 1, 0);
  function outdoorSide(p) {
    const open = [1, -1].map((sg) => {
      const o = p.c.clone().addScaledVector(p.n, sg * (p.th / 2 + 0.05));
      return [0, 0.36, 0.84].some((rise) => !blocked(o, _a.copy(p.n).multiplyScalar(sg).addScaledVector(UP, rise).normalize(), 80));
    });
    if (open[0] !== open[1]) p.inward = p.n.clone().multiplyScalar(open[0] ? -1 : 1);
  }

  // Panes side by side in one wall (the lites of a door, a row of windows) become one rectangle around them all, dimmed
  // by how much of it is glass, so the light let in is the same. Fewer, bigger lights is the point: the path tracer
  // picks one light at random for every bounce, so each light added thins the samples of all the others.
  function joinPanes(list) {
    const rects = list.map((p) => {
      const n = p.inward, u = Math.abs(n.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0).cross(n).normalize(), v = new THREE.Vector3().crossVectors(n, u).normalize();
      u.crossVectors(v, n);
      const cu = p.c.dot(u), cv = p.c.dot(v);
      return { n, u, v, d: p.c.dot(n), th: p.th, tint: p.tint, glass: p.w * p.h, u0: cu - p.w / 2, u1: cu + p.w / 2, v0: cv - p.h / 2, v1: cv + p.h / 2 };
    });
    const GAP = 0.6;
    for (let merged = true; merged;) {
      merged = false;
      for (let i = 0; i < rects.length && !merged; i++) for (let j = i + 1; j < rects.length; j++) {
        const a = rects[i], b = rects[j];
        if (a.n.dot(b.n) < 0.99 || Math.abs(a.d - b.d) > 0.12 || b.u0 - a.u1 > GAP || a.u0 - b.u1 > GAP || b.v0 - a.v1 > GAP || a.v0 - b.v1 > GAP) continue;
        a.u0 = Math.min(a.u0, b.u0); a.u1 = Math.max(a.u1, b.u1); a.v0 = Math.min(a.v0, b.v0); a.v1 = Math.max(a.v1, b.v1); a.glass += b.glass;
        rects.splice(j, 1); merged = true; break;
      }
    }
    return rects.map((r) => ({ c: new THREE.Vector3().addScaledVector(r.u, (r.u0 + r.u1) / 2).addScaledVector(r.v, (r.v0 + r.v1) / 2).addScaledVector(r.n, r.d),
      n: r.n, inward: r.n, w: r.u1 - r.u0, h: r.v1 - r.v0, th: r.th, tint: r.tint, fill: Math.min(1, r.glass / ((r.u1 - r.u0) * (r.v1 - r.v0))), glass: r.glass }));
  }

  // ---- build the scene the path tracer sees
  function build() {
    const meshes = [], inst = [];
    tris = 0; skipped = 0; panes = []; glowOf.clear();
    glow = sun.visible && sun.intensity > 0 ? GLOW.day : GLOW.night;
    const planesOf = (m) => (m.clippingPlanes || []).filter((p) => p.constant < 1e5);
    let far = 0;
    const take = (o, m, which) => {
      const g = bake(o, planesOf(m), which); if (!g) return;
      tris += g.index.count / 3;
      const pm = new THREE.Mesh(g, photoMat(m)); pm.matrixAutoUpdate = false; meshes.push(pm);
      if (isGlass(m) && g.index.count <= 30000) panes.push(...findPanes(g, pm.material.color));
    };
    aimReach();
    drawn((o, m) => {
      if (o.isInstancedMesh) { const ks = kept(o); far += ks ? o.count - ks.length : 0; inst.push([o, m, ks]); }
      else if (keepsWhole(o)) take(o, m); else far++;
    });
    // Instanced trees: the few near the house first, the far woods (hundreds of copies each) only while the triangle
    // budget lasts. Whatever does not fit is left out and the panel says so.
    const cost = ([o, , ks]) => (ks ? ks.length : o.count) * (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
    inst.sort((a, b) => cost(a) - cost(b));
    for (const e of inst) { if (tris + cost(e) > MAX_TRIS) { skipped++; continue; } take(e[0], e[1], e[2]); }
    trimmed = far;
    for (const p of panes) outdoorSide(p);
    // double glazing is two sheets: one light per window, not two
    panes = panes.filter((p, i) => p.inward && !panes.some((q, j) => j < i && q.inward && Math.abs(q.n.dot(p.n)) > 0.99 && q.c.distanceTo(p.c) < 0.15));
    panes = joinPanes(panes);
    pscene = new THREE.Scene();
    for (const m of meshes) pscene.add(m);
    pscene.environment = skyLight();
  }
  // The lights, set for every photo (they depend on where the camera stands, the build does not).
  function setLights() {
    for (const L of plights) { pscene.remove(L); if (L.target) pscene.remove(L.target); }
    plights = []; portals = 0;
    const night = !(sun.visible && sun.intensity > 0);
    inside = blocked(camera.getWorldPosition(new THREE.Vector3()), UP, 40);
    if (!night) {
      psun = new THREE.DirectionalLight(sun.color, sun.intensity); pscene.add(psun, psun.target); plights.push(psun);
      aimSun(0, 0);
    } else psun = null;
    // the room lights that are on (night): the same point lights, where they are
    scene.traverse((o) => {
      if (!(o.isPointLight || o.isSpotLight) || o.intensity < 0.02) return;
      for (let p = o; p; p = p.parent) if (!p.visible) return;
      if (o.isSpotLight) {        // downlights (the splat bake places these)
        const L = new THREE.SpotLight(o.color, o.intensity, o.distance, o.angle, o.penumbra, o.decay); o.getWorldPosition(L.position);
        o.target.getWorldPosition(L.target.position); pscene.add(L, L.target); plights.push(L); return;
      }
      const L = new THREE.PointLight(o.color, o.intensity, o.distance, o.decay); o.getWorldPosition(L.position); pscene.add(L); plights.push(L);
    });
    // the room lights that are switched on (lights.js): real lights here, with real shadows, so no fences
    for (const L of roomLights()) { pscene.add(L); if (L.target) { L.target.updateMatrixWorld(); pscene.add(L.target); } plights.push(L); }
    if (inside && !night) {
      const eye = camera.getWorldPosition(new THREE.Vector3());
      // Only windows the camera has a clear line to, and of those the ones that fill most of its view (glass area over
      // distance squared): a window in another room would cost more noise here than the light it lends.
      const near = panes.map((p) => [p.c.distanceTo(eye), p]).filter(([d, p]) => d < PORTAL_REACH && !blocked(eye, _b.copy(p.c).addScaledVector(p.inward, 0.1).sub(eye).normalize(), d - 0.2))
        .sort((x, y) => y[1].glass / (y[0] * y[0]) - x[1].glass / (x[0] * x[0])).slice(0, MAX_PORTALS);
      for (const [, p] of near) {
        const L = new THREE.RectAreaLight(new THREE.Color().copy(skyMean).multiply(p.tint), p.fill, p.w, p.h);
        L.position.copy(p.c).addScaledVector(p.inward, p.th / 2 + 0.03); L.lookAt(_a.copy(L.position).add(p.inward));
        pscene.add(L); plights.push(L); portals++;
      }
    }
    pscene.background = scene.background;
    // under a roof by day the window lights stand in for the sky; at night a trace of sky keeps the outdoors from pitch black
    pscene.environmentIntensity = night ? (inside ? 0 : 0.03) : portals ? 0 : 1;
    pscene.updateMatrixWorld(true);
    plights.sort((a, b) => (a.uuid < b.uuid ? 1 : a.uuid > b.uuid ? -1 : 0));    // the order the path tracer keeps its lights in
  }
  // The sun as a small disc, not a point: every sample comes from a slightly different place on it, and the average
  // of many samples is a soft edged shadow that widens with distance, as outdoors.
  const _a = new THREE.Vector3(), _b = new THREE.Vector3();
  function aimSun(u, v) {
    if (!psun) return;
    _a.set(0, 1, 0).cross(sunDir).normalize(); _b.crossVectors(sunDir, _a);
    const r = Math.sqrt(u) * SUN_HALF_ANGLE, t = v * Math.PI * 2;
    psun.position.copy(sunDir).addScaledVector(_a, r * Math.cos(t)).addScaledVector(_b, r * Math.sin(t)).multiplyScalar(100);
    psun.target.position.set(0, 0, 0); psun.updateMatrixWorld(); psun.target.updateMatrixWorld();
  }

  // ---- exposure. The normal view lights rooms with lights that ignore walls; real daylight indoors is a tiny fraction
  // of outdoors. So, like a camera, the photo is exposed for what is in the frame, and the aim is the normal view itself:
  // just before the photo starts the normal frame is drawn once and its average brightness on screen is measured
  // (meterNormal). A few rows of the float picture are then read back and the exposure is found that puts them, through
  // the same tone curve, at that brightness. The Brightness slider moves it from there.
  const srgbLin = new Float32Array(256); for (let i = 0; i < 256; i++) { const c = i / 255; srgbLin[i] = c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }
  function meterNormal() {
    draw(); renderer.setRenderTarget(null);
    const gl = renderer.getContext(), w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, rows = Math.min(24, h), buf = new Uint8Array(w * 4);
    let sum = 0;
    for (let r = 0; r < rows; r++) {
      gl.readPixels(0, Math.floor((r + 0.5) * h / rows), w, 1, gl.RGBA, gl.UNSIGNED_BYTE, buf);
      for (let i = 0; i < buf.length; i += 4) sum += 0.2126 * srgbLin[buf[i]] + 0.7152 * srgbLin[buf[i + 1]] + 0.0722 * srgbLin[buf[i + 2]];
    }
    return sum / (rows * w);
  }
  const aces = (L) => { const v = L / 0.6; return Math.min(1, Math.max(0, (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.432951) + 0.238081))); };     // three.js's ACES fit, on a grey
  function meter() {
    const t = pt.target, w = t.width, h = t.height, rows = Math.min(24, h), buf = new Float32Array(w * 4), Ls = [];
    const CH = Math.max(8, Math.floor(w / 24));       // averaged in runs of pixels first: early on a pixel is black or a speck, a run of them is close to the truth
    for (let r = 0; r < rows; r++) {
      renderer.readRenderTargetPixels(t, 0, Math.floor((r + 0.5) * h / rows), w, 1, buf);
      for (let x = 0; x + CH <= w; x += CH) {
        let L = 0;
        for (let i = x * 4; i < (x + CH) * 4; i += 4) { const l = 0.2126 * buf[i] + 0.7152 * buf[i + 1] + 0.0722 * buf[i + 2]; if (l === l) L += Math.min(l, 8); }
        Ls.push(L / CH);
      }
    }
    if (!Ls.length) return;
    if (aim > 0) {             // halve the range (in stops) until the tone mapped average meets the normal view's
      let lo = Math.log2(0.25), hi = Math.log2(256);       // a daylit room really is a hundredth as bright as outdoors
      for (let i = 0; i < 20; i++) { const e = 2 ** ((lo + hi) / 2); let m = 0; for (const L of Ls) m += aces(L * e); if (m / Ls.length < aim) lo = (lo + hi) / 2; else hi = (lo + hi) / 2; }
      autoExp = 2 ** ((lo + hi) / 2);
    } else { let sum = 0; for (const L of Ls) sum += Math.log(Math.max(L, 1e-3)); autoExp = Math.min(48, Math.max(1, KEY / Math.exp(sum / Ls.length))); }
    applyExposure();
  }

  // The path tracer itself, made once. Its GPU program is the slow part of a first photo (several seconds to compile on
  // Windows and on phones), and nothing in it depends on the scene, so it is made and compiled ahead of time (warm).
  function makeTracer() {
    const warn = console.warn; console.warn = () => {};          // it announces its own deprecation in favour of WebGPU on every start
    try { pt = new PT.WebGLPathTracer(renderer); } finally { console.warn = warn; }
    // Enough for window light to reach a ceiling by way of the floor. A phone stops two bounces sooner: each bounce
    // costs about as much as the first hit, and the light left after four is a few percent of the picture.
    pt.bounces = touch || gentle ? 4 : 6; pt.transmissiveBounces = touch ? 5 : 8;
    pt.filterGlossyFactor = 0.5;                      // tames the bright specks shiny things throw onto matte ones
    pt.renderDelay = 0; pt.minSamples = 1; pt.fadeDuration = 0; pt.rasterizeScene = false; pt.dynamicLowRes = false;
    pt.textureSize.set(touch ? 512 : 1024, touch ? 512 : 1024);
    pt._generator.attributes = ['position', 'normal', 'tangent', 'color', 'uv'];      // no second uv set here; it would only be carried around
    // Speck clamp. A room by day is lit mostly by a few small bright things (the patch of floor the sun lands on, a
    // window), and a bounced ray finds one of them only now and then, with a sample worth many times white when it
    // does. Those rare hits are the specks that take thousands of samples to average out. So the bounced part of
    // each sample is capped a little above display white (CLAMP): what the camera sees directly (a sunlit patch,
    // the sky in a window) is untouched, and specks fade several times faster. The price is that bounced light is
    // a little dimmer near the brightest spots. The path tracer has no such setting, so three lines go into its
    // shader: remember what has been gathered when the path leaves the first solid surface, cap the rest at the end.
    const mat = pt._pathTracer.material, F = mat.fragmentShader;
    const k1 = 'bool isTransmissiveRay = ! surf.volumeParticle && dot( scatterRec.direction, surf.faceNormal * surfaceHit.side ) < 0.0;', k2 = 'gl_FragColor.a *= opacity;';
    const a1 = F.indexOf(k1), a2 = F.lastIndexOf(k2);
    if (a1 > 0 && a2 > a1 && !mat.uniforms.photoClamp) {
      mat.uniforms.photoClamp = clampU;
      mat.fragmentShader = 'uniform float photoClamp;\nbool photoSplit = false;\nvec3 photoDirect = vec3( 0.0 );\n' + F.slice(0, a1 + k1.length)
        + '\nif ( ! photoSplit && ! isTransmissiveRay ) { photoSplit = true; photoDirect = gl_FragColor.rgb; }\n' + F.slice(a1 + k1.length, a2)
        + 'if ( photoSplit ) gl_FragColor.rgb = photoDirect + min( gl_FragColor.rgb - photoDirect, vec3( photoClamp ) );\n'
        // a sample that came out as not-a-number or infinite (a phone GPU's lower precision can do it on a grazing hit)
        // would poison that pixel for good, since every later sample is averaged with it. It counts as black instead.
        + 'if ( any( isnan( gl_FragColor.rgb ) ) || any( isinf( gl_FragColor.rgb ) ) ) gl_FragColor.rgb = vec3( 0.0 );\n' + F.slice(a2);
      mat.needsUpdate = true;
    }
    // Textures: checked after the GPU copies them, and copied by hand where it did not (textureFallback below).
    const gpuSet = mat.textures.setTextures;
    const setTextures = (r, list, w, h) => {
      let dat = mat.uniforms.textures.value;
      if (dat.isDataArrayTexture) { mat.uniforms.textures.value = gpuTex; dat.dispose(); }      // back to the GPU copy for a new scene
      gpuSet(r, list, w, h);
      const empty = list.length ? emptyLayers(list.length) : 0;
      texInfo = { layers: list.length, empty, cpu: false };
      if (list.length && (forceCpuTex || empty >= Math.max(1, Math.ceil(list.length / 4)))) {
        if (!forceCpuTex) console.warn(`photo: ${empty} of ${list.length} textures came through empty on this GPU, copying them by hand`);
        dat = textureFallback(list, w, h); dat.setTextures = setTextures; mat.uniforms.textures.value = dat; texInfo.cpu = true;
      }
    };
    const gpuTex = mat.textures; gpuTex.setTextures = setTextures;
    pt.renderToCanvas = false; pt.synchronizeRenderSize = false;
    try { bvhWorker = bvhWorker || new BVHWorker(BVH_WORKER_URL); pt.setBVHWorker(bvhWorker); } catch (err) { bvhWorker = null; }
  }
  // Material textures. The path tracer copies every texture into one layered texture by drawing each into a layer,
  // and on some GPUs that copy comes out empty: every textured surface (cabinets, counters, floors) then renders black
  // while plain coloured ones keep their colour (Maxwell's kitchen, 11/28/2026). So after the copy each layer is read
  // back at a grid of points: a layer that is all zero, alpha included, was never written (a real texture is opaque
  // somewhere). If too many are, the layers are made on the CPU instead: each image is drawn to a 2D canvas at the
  // layer size and its pixels uploaded as plain data, which every device supports.
  function emptyLayers(n) {
    const gl = renderer.getContext(), wt = renderer.properties.get(pt._pathTracer.material.textures).__webglTexture;
    if (!wt) return n;
    const tex = pt._pathTracer.material.textures, w = tex.image.width, h = tex.image.height, prev = gl.getParameter(gl.FRAMEBUFFER_BINDING), fb = gl.createFramebuffer(), px = new Uint8Array(4);
    let empty = 0;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    try {
      for (let i = 0; i < n; i++) {
        gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, wt, 0, i);
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) { empty++; continue; }
        let any = false;
        for (let y = 0; y < 8 && !any; y++) for (let x = 0; x < 8 && !any; x++) {
          gl.readPixels(Math.floor((x + 0.5) * w / 8), Math.floor((y + 0.5) * h / 8), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
          any = px[0] || px[1] || px[2] || px[3];
        }
        if (!any) empty++;
      }
    } finally { gl.bindFramebuffer(gl.FRAMEBUFFER, prev); gl.deleteFramebuffer(fb); }
    return empty;
  }
  const toLinear = new Uint8Array(256).map((_, i) => { const c = i / 255; return Math.round(255 * (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)); });
  function textureFallback(list, w, h) {
    const data = new Uint8Array(w * h * 4 * list.length), cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const cx = cv.getContext('2d', { willReadFrequently: true });
    list.forEach((t, i) => {
      const img = t && t.image, o = i * w * h * 4;
      cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, w, h);
      // the same orientation the GPU copy gives: a texture uploaded upside down (flipY) is stored bottom row first
      if (t.flipY) cx.setTransform(1, 0, 0, -1, 0, h);
      try { cx.drawImage(img, 0, 0, w, h); } catch (err) { cx.fillStyle = '#fff'; cx.fillRect(0, 0, w, h); }
      const px = cx.getImageData(0, 0, w, h).data, lin = t.colorSpace === THREE.SRGBColorSpace;
      for (let y = 0; y < h; y++) {            // getImageData is top row first; layer row 0 is v = 0
        const src = y * w * 4, dst = o + y * w * 4;
        for (let x = 0; x < w * 4; x += 4) {
          data[dst + x] = lin ? toLinear[px[src + x]] : px[src + x]; data[dst + x + 1] = lin ? toLinear[px[src + x + 1]] : px[src + x + 1];
          data[dst + x + 2] = lin ? toLinear[px[src + x + 2]] : px[src + x + 2]; data[dst + x + 3] = px[src + x + 3];
        }
      }
    });
    const d = new THREE.DataArrayTexture(data, w, h, list.length);
    d.format = THREE.RGBAFormat; d.type = THREE.UnsignedByteType; d.minFilter = d.magFilter = THREE.LinearFilter; d.wrapS = d.wrapT = THREE.RepeatWrapping;
    d.generateMipmaps = false; d.needsUpdate = true;
    return d;
  }
  // A scene of one small triangle: something to compile the program against, and what a phone keeps loaded between photos.
  function tinyScene() {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0.01, 0, 0, 0, 0.01, 0], 3)); g.computeVertexNormals();
    const t = new THREE.Scene(); t.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial())); t.background = scene.background; return t;
  }
  // Compile ahead: once the walkthrough has loaded and gone quiet, the path tracer is made and its program compiled in
  // the background (the browser compiles on its own thread where it can), so pressing Photo skips that wait.
  function warm(force = false) {
    if (warming || pt || active || lost) return warming;
    if (gentle && !force) return null;
    if (!force && !renderer.extensions.has('KHR_parallel_shader_compile') || !renderer.extensions.get('EXT_color_buffer_float')) return null;     // without it the compile would freeze the walkthrough instead (force: tests)
    warming = (async () => {
      try {
        if (!PT) PT = await import('three-gpu-pathtracer');
        if (pt || active) return;
        makeTracer(); pt._pathTracer.setSize(16, 16); pt._lowResPathTracer.setSize(4, 4);
        pcam.copy(camera); pt.setScene(tinyScene(), pcam);
        // the program's switches (depth of field, sky picture, fog) set as a photo will have them, then compiled
        // and compiled with the renderer as a photo has it: drawing into the float target, with the photo's tone curve and
        // colour set on the renderer. Any difference makes a different program, and the photo would compile its own.
        // (Setting the switches starts the compile at once, so the renderer is put in that state first.)
        const pm = pt._pathTracer.material, tm = renderer.toneMapping, cs = renderer.outputColorSpace, rt = renderer.getRenderTarget();
        renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.setRenderTarget(pt._pathTracer._primaryTarget);
        let job; try { pm.onBeforeRender(); job = pt._pathTracer._compilePromise || pt._pathTracer.compileMaterial(); } finally { renderer.setRenderTarget(rt); renderer.toneMapping = tm; renderer.outputColorSpace = cs; }
        await job;
      } catch (err) { console.warn('photo: could not prepare ahead', err); }
    })();
    return warming;
  }
  // ---- open, frame by frame, save, close
  async function open() {
    if (active) return;
    if (lost) { toast('The graphics chip is restarting. Try Photo again in a moment'); return; }
    const gl = renderer.getContext();
    if (!renderer.capabilities.isWebGL2 && !(gl instanceof WebGL2RenderingContext) || !renderer.extensions.get('EXT_color_buffer_float')) { toast('Photo needs a graphics feature this device does not have'); return; }
    try { aim = draw ? meterNormal() : 0; } catch (err) { aim = 0; }
    active = true; ready = false; go = false; picking = false; shown = false; goBtn.hidden = false; goBtn.textContent = 'Render'; done = false; lastShown = -1; expAt = 0; stops = 0; slider.value = 0; frameMs = 0; lastT = 0;
    const mine = ++token;
    if (document.pointerLockElement) document.exitPointerLock();
    saved = { tm: renderer.toneMapping, exp: renderer.toneMappingExposure, cs: renderer.outputColorSpace, ac: renderer.autoClear };
    document.body.classList.add('photo'); shield.hidden = false; panel.hidden = false;
    say('Building the scene'); onOpen();
    try {
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 30)));      // let the panel paint before the page stalls on the build
      if (warming) await warming;
      if (!PT) PT = await import('three-gpu-pathtracer');
      if (mine !== token) return;
      sun.target.updateMatrixWorld(); sun.updateMatrixWorld();
      sunDir.setFromMatrixPosition(sun.matrixWorld).sub(_a.setFromMatrixPosition(sun.target.matrixWorld)).normalize();
      if (!pt) makeTracer();
      sizeUp(false);
      const s = signature();
      if (s !== sig || !pscene) {
        build(); setLights(); builds++;
        if (bvhWorker) {
          say('Building the scene');
          await pt.setSceneAsync(pscene, pcam, { onProgress: (f) => { if (mine === token) say(`Building the scene ${Math.round(f * 100)}%`); } });
        } else pt.setScene(pscene, pcam);
        if (mine !== token) return;
        // The generator keeps its own copies of every mesh so it can update a moving scene. Nothing moves during a photo
        // and the data is on the GPU now, so a fresh generator frees a few hundred megabytes of them.
        const gen = new PT.PathTracingSceneGenerator(); gen.attributes = pt._generator.attributes; if (bvhWorker) gen.setBVHWorker(bvhWorker); pt._generator = gen;
        for (const m of pscene.children) if (m.isMesh) m.geometry = new THREE.BufferGeometry();
        sig = s;
      } else { setLights(); pt.updateLights(); pt.updateEnvironment(); pt.setCamera(pcam); }
      // the canvas is the float picture through the same tone curve as the normal view
      renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.outputColorSpace = THREE.SRGBColorSpace; autoExp = 1; applyExposure();
      clampU.value = 1e9; clamped = false;
      sizeUp(true);
      if (mine !== token) return;
      ready = true;
      if (go) begin(); else say('Pick a size, then press Render');
    } catch (err) {
      console.error(err);
      if (mine === token) { close(); toast('The photo could not be made on this device'); }
    }
  }
  // Render pressed: before the scene is built it only marks the wish, and open() starts the picture once it is ready.
  function start() {
    if (!active) return;
    go = true; goBtn.hidden = true;
    if (ready) begin(); else say('Building the scene, then rendering');
  }
  function begin() {
    sizeUp(true); done = false; lastShown = -1; expAt = 0; clampU.value = 1e9; clamped = false; frameMs = 0; lastT = 0;
    try { renderGuides(); } catch (err) { console.warn('photo: no denoiser guides', err); guideA = null; }
    pt.reset(); say('Starting');
  }
  // The GPU was reset (a draw ran too long, or the driver gave up). Everything the path tracer drew into its own
  // targets is gone, the material textures included: carrying on would render textured surfaces black. So the photo
  // closes, the tracer is dropped to be made again from scratch, and this browser is remembered as needing a gentler
  // photo. three.js restores the walkthrough itself.
  renderer.domElement.addEventListener('webglcontextlost', () => {
    lost = true; gentle = true; try { localStorage.setItem('photoGentle', gpuName); } catch (err) { /* private window */ }
    const was = active && go;
    inflight = []; timings = []; timer = undefined; pt = null; pscene = null; sig = 0; snap = null; envTex = null; envFrom = null; warming = null; glassOf.clear();
    if (active) close();
    // A photo that was rendering starts again by itself once, gently; a second reset in a row leaves it closed, since
    // Chrome blocks WebGL for a page that keeps resetting the GPU.
    resumeAfterLoss = was && resumes < 1;
    if (resumeAfterLoss) toast('The graphics chip stopped responding. The photo will start again, more gently');
    else if (was) toast('The graphics chip stopped responding again, so the photo was closed. Try a smaller Size');
    console.warn('photo: WebGL context lost', was ? 'during a photo' : '');
  });
  renderer.domElement.addEventListener('webglcontextrestored', () => {
    lost = false;
    if (resumeAfterLoss) { resumeAfterLoss = false; resumes++; setTimeout(() => { if (!active) { open().then(() => { if (active) start(); }); } }, 1500); }
  });
  function dropFence() {
    const gl = renderer.getContext();
    try { for (const e of inflight) gl.deleteSync(e.fence); for (const e of timings) gl.deleteQuery(e.q); } catch (err) { /* lost context */ }
    inflight = []; timings = [];
  }
  // Picture size: a fixed size from the menu, or the canvas as it is when the photo starts, scaled down if it is more
  // pixels than the cap. Either way it is set here and nowhere else: resizing the window only changes how the picture
  // sits on the canvas (letterboxed), never the picture. Tiles split each sample over several frames so the page stays
  // responsive: more of them for bigger pictures, and more again if frames come slowly (frame()).
  function sizeUp(restart) {
    const gl = renderer.getContext(); lastW = gl.drawingBufferWidth; lastH = gl.drawingBufferHeight;
    if (SIZES[size]) [W, H] = SIZES[size];
    else { const k = Math.min(1, Math.sqrt(MAX_PIXELS / (lastW * lastH))); W = Math.max(16, Math.floor(lastW * k)); H = Math.max(16, Math.floor(lastH * k)); }
    pcam.copy(camera); pcam.aspect = W / H; pcam.updateProjectionMatrix(); pcam.updateMatrixWorld();
    if (!restart) return;
    pt._pathTracer.setSize(W, H); pt._lowResPathTracer.setSize(Math.max(1, Math.floor(W * 0.25)), Math.max(1, Math.floor(H * 0.25)));
    // Windows resets a GPU that spends about 2 s on one draw, and Chrome blocks WebGL for a page that causes that
    // twice (Erin's laptop, 11/28/2026: textures came back black after the first reset, then the site would not load).
    // So the first pass starts in small pieces, and frame() joins them while frames come back quickly.
    const per = touch ? 70e3 : gentle ? 20e3 : 60e3, n = Math.min(MAX_TILES, Math.max(2, Math.ceil(Math.sqrt(W * H / per)))); pt.tiles.set(n, n);
    minTiles = n; gpuMs = 0; timed = false; batch = 1; dropFence(); speed = { t: 0, s: 0, sps: 0 };
    redos = 0; shown = false;
    pt.setCamera(pcam);
  }
  // Sun jitter: one direction per whole pass, not per tile. Changed per tile, each square of the first pass got its own
  // hard shadow edge and its own sun, and those squares stood out until enough passes had averaged them (Maxwell on his
  // phone, 11/28/2026). The directions follow a Halton sequence, which covers the sun's disc more evenly than random.
  const halton = (i, b) => { let f = 1, r = 0; for (; i > 0; i = Math.floor(i / b)) { f /= b; r += f * (i % b); } return r; };
  // Failed squares. A tile that the GPU dropped (a phone can give up on a long draw) comes back pure black. After the
  // first passes the rendered picture is read back at a few rows, and a tile with nothing in it, while the rest of the
  // picture has light, is a failure: the whole pass is thrown away and done again with smaller tiles.
  function failedTile() {
    const t = pt.target, w = t.width, h = t.height, nx = pt.tiles.x, ny = pt.tiles.y, rowsPer = 4, buf = new Float32Array(w * 4);
    const tw = Math.ceil(w / nx), th = Math.ceil(h / ny);          // the path tracer's own tile sizes, so no pixel is counted in the wrong tile
    const sum = new Float64Array(nx * ny), bad = new Uint8Array(nx * ny);
    for (let ty = 0; ty < ny; ty++) for (let r = 0; r < rowsPer; r++) {
      const y = Math.min(h - 1, ty * th + Math.floor((r + 0.5) * th / rowsPer)); if (y >= h) continue;
      renderer.readRenderTargetPixels(t, 0, y, w, 1, buf);
      for (let x = 0; x < w; x++) {
        const v = buf[x * 4] + buf[x * 4 + 1] + buf[x * 4 + 2], k = ty * nx + Math.min(nx - 1, Math.floor(x / tw));
        if (!Number.isFinite(v)) bad[k] = 1; else sum[k] += v;
      }
    }
    const lit = [...sum].filter((v) => v > 0).length;
    return bad.some((b) => b) || (lit >= Math.ceil(nx * ny / 2) && lit < nx * ny);
  }
  // What the canvas shows. The path tracer would put its picture on the canvas after every tile, half way through a
  // pass. Where the GPU cannot blend float pictures (many phones) it then keeps a second copy, and the half done copy
  // mixes the new tiles with stale ones: squares that look wrong until enough passes have gone by (Maxwell, 11/28/2026).
  // So only whole passes are shown: when a pass completes its picture is copied aside, and the canvas is drawn from that
  // copy, once per pass or when Brightness moves (a canvas nobody draws on keeps its picture, so idle frames cost nothing).

  // ---- Denoiser. A path traced picture at a few dozen samples is the right picture plus grain, and most of the grain
  // is in the light, not in the surfaces: a wall's colour is known exactly, only how much light reaches each pixel is
  // still noisy. So the picture is divided by the surfaces' own colour (albedo, from an ordinary render of the same
  // view), the light that is left is smoothed with an edge aware filter (an a-trous wavelet: five passes at growing
  // spacing), and multiplied back. The filter stops at edges it can see in the guides: a change of surface direction,
  // a jump in distance, a change of colour, and a jump in brightness that the noise level cannot explain. So corners,
  // texture and shadow edges stay, the grain goes. The guides are drawn once per picture; the filter runs once per pass.
  const guideMats = new Map();
  function guideMat(m, kind) {
    const key = m.uuid + kind; let g = guideMats.get(key);
    if (g) return g;
    if (kind === 'a') {
      g = new THREE.MeshBasicMaterial({ color: m.color || 0xffffff, map: m.map || null, alphaMap: m.alphaMap || null, vertexColors: !!m.vertexColors,
        side: m.side, alphaTest: m.alphaTest || (m.alphaMap ? 0.5 : 0), clippingPlanes: m.clippingPlanes, toneMapped: false });
    } else {
      g = new THREE.MeshNormalMaterial({ side: m.side, clippingPlanes: m.clippingPlanes });
      g.onBeforeCompile = (sh) => {        // view space normal in rgb, distance from the camera in alpha
        sh.vertexShader = 'varying float vPhotoDepth;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n\tvPhotoDepth = - mvPosition.z;');
        sh.fragmentShader = 'varying float vPhotoDepth;\n' + sh.fragmentShader.replace('gl_FragColor = vec4( normalize( normal ) * 0.5 + 0.5, diffuseColor.a );', 'gl_FragColor = vec4( normalize( normal ), vPhotoDepth );')
          .replace(/#ifdef OPAQUE\s*gl_FragColor\.a = 1\.0;\s*#endif/, '');
      };
      g.customProgramCacheKey = () => 'photoGuideN';
    }
    guideMats.set(key, g);
    return g;
  }
  const denTarget = (w, h) => new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  function renderGuides() {
    if (!guideA || guideA.width !== W || guideA.height !== H) {
      for (const t of [guideA, guideN, den[0], den[1], denOut]) if (t) t.dispose();
      const mk = () => new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
      guideA = mk(); guideN = mk(); den = [denTarget(W, H), denTarget(W, H)]; denOut = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter });
    }
    // what the path tracer sees: the meshes it was given, less glass (the filter should see what is behind a window)
    const keep = new Set(); drawn((o, m) => { if (!isGlass(m)) keep.add(o); });
    const hidden = []; scene.traverse((o) => { if ((o.isMesh || o.isLine || o.isPoints || o.isSprite) && o.visible && !keep.has(o)) { o.visible = false; hidden.push(o); } });
    const mats = new Map(); for (const o of keep) mats.set(o, o.material);
    const bg = scene.background, fog = scene.fog, tm = renderer.toneMapping, was = renderer.getRenderTarget(), cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), sm = renderer.shadowMap.autoUpdate;
    scene.background = null; scene.fog = null; renderer.toneMapping = THREE.NoToneMapping; renderer.setClearColor(0x000000, 0); renderer.shadowMap.autoUpdate = false;
    try {
      for (const [kind, rt] of [['a', guideA], ['n', guideN]]) {
        for (const o of keep) { const m = mats.get(o); o.material = Array.isArray(m) ? m.map((x) => guideMat(x, kind)) : guideMat(m, kind); }
        renderer.setRenderTarget(rt); renderer.clear(); renderer.render(scene, pcam);
      }
    } finally {
      for (const [o, m] of mats) o.material = m;
      for (const o of hidden) o.visible = true;
      scene.background = bg; scene.fog = fog; renderer.toneMapping = tm; renderer.setClearColor(cc, ca); renderer.shadowMap.autoUpdate = sm; renderer.setRenderTarget(was);
    }
  }
  const denMat = new THREE.ShaderMaterial({
    uniforms: { tColor: { value: null }, tRaw: { value: null }, tAlb: { value: null }, tNor: { value: null }, texel: { value: new THREE.Vector2() }, stepW: { value: 1 }, sigL: { value: 1 }, mode: { value: 0 } },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4( position.xy, 0.0, 1.0 ); }',
    fragmentShader: `
      uniform sampler2D tColor, tRaw, tAlb, tNor; uniform vec2 texel; uniform float stepW, sigL, mode; varying vec2 vUv;
      float lum( vec3 c ) { return log( 1.0 + max( dot( c, vec3( 0.2126, 0.7152, 0.0722 ) ), 0.0 ) ); }
      void main() {
        vec4 a = texture2D( tAlb, vUv ); vec4 c = texture2D( tColor, vUv );
        vec3 alb = max( a.rgb, vec3( 0.03 ) );
        if ( mode < 0.5 ) { gl_FragColor = a.a < 0.5 ? c : vec4( c.rgb / alb, 1.0 ); return; }          // light only
        if ( mode > 1.5 ) { gl_FragColor = a.a < 0.5 ? texture2D( tRaw, vUv ) : vec4( c.rgb * alb, 1.0 ); return; }   // colour back on
        if ( a.a < 0.5 ) { gl_FragColor = c; return; }
        vec4 nz = texture2D( tNor, vUv ); float l = lum( c.rgb );
        vec3 sum = vec3( 0.0 ); float ws = 0.0;
        for ( int dy = -2; dy <= 2; dy ++ ) for ( int dx = -2; dx <= 2; dx ++ ) {
          vec2 uv = vUv + vec2( float( dx ), float( dy ) ) * stepW * texel;
          if ( uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0 ) continue;
          vec4 aq = texture2D( tAlb, uv ); if ( aq.a < 0.5 ) continue;
          vec4 nq = texture2D( tNor, uv ); vec3 cq = texture2D( tColor, uv ).rgb;
          float kx = dx == 0 ? 0.375 : ( abs( dx ) == 1 ? 0.25 : 0.0625 ), ky = dy == 0 ? 0.375 : ( abs( dy ) == 1 ? 0.25 : 0.0625 );
          float w = kx * ky;
          w *= pow( max( dot( nz.xyz, nq.xyz ), 0.0 ), 32.0 );                                   // same surface direction
          w *= exp( - abs( nz.w - nq.w ) / ( 0.02 * nz.w * stepW + 0.01 ) );                      // no jump in distance
          vec3 da = a.rgb - aq.rgb; w *= exp( - dot( da, da ) / 0.05 );                          // same surface colour
          w *= exp( - abs( l - lum( cq ) ) / sigL );                                              // brightness change bigger than the noise
          sum += cq * w; ws += w;
        }
        gl_FragColor = vec4( ws > 0.0 ? sum / ws : c.rgb, 1.0 );
      }`,
    depthTest: false, depthWrite: false, toneMapped: false,
  });
  const denQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), denMat), denCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  denQuad.frustumCulled = false;
  function denoise() {
    const was = renderer.getRenderTarget(), u = denMat.uniforms, spp = Math.max(1, Math.floor(pt.samples));
    u.tAlb.value = guideA.texture; u.tNor.value = guideN.texture; u.tRaw.value = snap.texture; u.texel.value.set(1 / W, 1 / H);
    const pass = (mode, src, dst, step) => { u.mode.value = mode; u.tColor.value = src; u.stepW.value = step; renderer.setRenderTarget(dst); renderer.render(denQuad, denCam); };
    pass(0, snap.texture, den[0], 1);
    let a = 0;
    for (let i = 0; i < 5; i++) { u.sigL.value = Math.max(0.12, 2.5 / Math.sqrt(spp)) / (1 + i * 0.5); pass(1, den[a].texture, den[1 - a], 1 << i); a = 1 - a; }
    pass(2, den[a].texture, denOut, 1);
    renderer.setRenderTarget(was);
    return denOut.texture;
  }
  function keepPass() {
    const q = pt._quad, was = renderer.getRenderTarget(), tw = pt.target.width, th = pt.target.height;
    if (!snap || snap.width !== tw || snap.height !== th) { if (snap) snap.dispose(); snap = new THREE.WebGLRenderTarget(tw, th, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter }); }
    q.material.map = pt.target.texture; q.material.opacity = 1; q.material.blending = THREE.NoBlending;
    renderer.setRenderTarget(snap); q.render(renderer); renderer.setRenderTarget(was);
    shown = true; dirty = true;
  }
  function showPass() {
    if (!shown || !dirty) return;
    const q = pt._quad, ac = renderer.autoClear, pr = renderer.getPixelRatio(), gl = renderer.getContext();
    const cw = gl.drawingBufferWidth, ch = gl.drawingBufferHeight, cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha();
    let vw = cw, vh = Math.round(cw * H / W); if (vh > ch) { vh = ch; vw = Math.round(ch * W / H); }      // the whole picture, as large as fits
    q.material.map = denoiseOn && guideA && guideA.width === W && guideA.height === H ? denoise() : snap.texture; q.material.opacity = 1; q.material.blending = THREE.NoBlending;
    renderer.setRenderTarget(null); renderer.setClearColor(0x000000, 1); renderer.clear();
    renderer.setViewport((cw - vw) / 2 / pr, (ch - vh) / 2 / pr, vw / pr, vh / pr);
    renderer.autoClear = false; q.render(renderer); renderer.autoClear = ac;
    renderer.setViewport(0, 0, cw / pr, ch / pr); renderer.setClearColor(cc, ca);
    dirty = false;
  }
  // Bookkeeping when a whole pass is done (n passes so far). True when the picture was started again.
  function passDone(n) {
    lastShown = n;
    if (n >= 1) keepPass();
    if (n >= 1 && n <= 2 && redos < 2 && failedTile()) {
      redos++; pt.tiles.set(Math.min(MAX_TILES, pt.tiles.x + 1), Math.min(MAX_TILES, pt.tiles.x + 1)); minTiles = pt.tiles.x; pt.reset(); lastShown = -1; clamped = false; clampU.value = 1e9;
      console.warn('photo: a tile came back empty, pass redone with', pt.tiles.x, 'x', pt.tiles.y, 'tiles'); return true;
    }
    // one pass in: enough to meter, so the speck clamp can be set, and the picture starts again with it on. The canvas
    // keeps showing that first pass until the clamped one is whole (no preview this time, so no flash of blur).
    if (n >= 1 && !clamped) {
      meter(); clamped = true; clampU.value = CLAMP / autoExp; pt.reset(); lastShown = -1; return true;
    }
    if ([2, 8, 24, 64, 160, 400].some((k) => n >= k && expAt < k)) { expAt = n; meter(); }      // meter early, then again as the noise settles (specks read as brightness at first)
    if (n >= MAX_SAMPLES) done = true;
    // Tile size from the GPU's own time per tile (the fences above), never from frame times: joining tiles on quick
    // frames is what crashed Erin's laptop a few passes in (11/28/2026), since a draw returns before the GPU works.
    // A tile is joined up only while the bigger one would still take well under TILE_MS; Windows resets at about
    // 2000 ms, so that is a wide margin. A browser that has lost the GPU before (gentle) never goes past its first size.
    if (!done && n >= 1 && timed) {
      const x = pt.tiles.x, grow = x > 1 ? (x / (x - 1)) ** 2 : 1;
      if (gpuMs > TILE_MS * 2 && x < MAX_TILES) { pt.tiles.set(x + 1, x + 1); gpuMs *= 1 / grow; }
      else if (x > (gentle ? minTiles : 1) && gpuMs * grow < TILE_MS) { pt.tiles.set(x - 1, x - 1); gpuMs *= grow; }
    }
    const note = skipped ? ' · far trees left out' : '';
    say(pt.isCompiling ? 'Compiling the renderer' : n < 1 || !clamped ? 'Starting' : done ? `Done, ${n} samples${note}` : `${n} of ${MAX_SAMPLES} samples${note}`);
    return false;
  }
  function frame() {
    if (!active || !ready) return;
    const gl = renderer.getContext();
    if (gl.drawingBufferWidth !== lastW || gl.drawingBufferHeight !== lastH) { lastW = gl.drawingBufferWidth; lastH = gl.drawingBufferHeight; dirty = true; }      // the window was resized: the same picture, placed again
    if (!go || picking) { showPass(); return; }      // waiting for Render, or the size menu is open: no samples
    const now = performance.now(); if (lastT) frameMs += ((now - lastT) - frameMs) * 0.2; lastT = now;
    // Feeding the GPU. Tiles go out in batches, a few batches may be in flight, and how much goes out depends on
    // how long the GPU really takes per tile. That time comes from a GPU timer query where the browser has one
    // (EXT_disjoint_timer_query_webgl2); a fence only says a batch is done, and Chrome reports that a few frames
    // late whatever the GPU did, so timing by fences alone kept a fast NVIDIA GPU at one tile per three frames and
    // 2% busy (Maxwell, 11/28/2026). Without a timer the tiles keep their first size (safe on any GPU) and the batch
    // follows the fences: it grows while fewer than MAX_INFLIGHT batches are waiting and shrinks when they pile up.
    if (timer === undefined) timer = gl.getExtension('EXT_disjoint_timer_query_webgl2') || null;
    while (inflight.length && gl.getSyncParameter(inflight[0].fence, gl.SYNC_STATUS) === gl.SIGNALED) gl.deleteSync(inflight.shift().fence);
    while (timings.length && gl.getQueryParameter(timings[0].q, gl.QUERY_RESULT_AVAILABLE)) {
      const e = timings.shift(), ns = gl.getQueryParameter(e.q, gl.QUERY_RESULT); gl.deleteQuery(e.q);
      if (!gl.getParameter(timer.GPU_DISJOINT_EXT) && ns > 0) { const ms = ns / 1e6 / e.n; gpuMs = timed ? gpuMs + (ms - gpuMs) * 0.3 : ms; timed = true; }
    }
    if (inflight.length >= MAX_INFLIGHT) { if (!timed) batch = Math.max(1, Math.floor(batch * 0.8)); showPass(); return; }
    if (timed) batch = Math.max(1, Math.min(MAX_BATCH, Math.floor(FRAME_GPU_MS / Math.max(0.05, gpuMs))));
    else if (inflight.length < MAX_INFLIGHT - 1) batch = Math.min(MAX_BATCH, Math.max(batch + 1, Math.ceil(batch * 1.25)));
    renderer.setRenderTarget(null);
    pt.pausePathTracing = done;
    let issued = 0, stopped = false;
    const q = timer && !done ? gl.createQuery() : null;
    if (q) gl.beginQuery(timer.TIME_ELAPSED_EXT, q);
    for (let i = 0; i < (done ? 1 : batch); i++) {
      const atPassStart = Math.abs(pt.samples - Math.round(pt.samples)) < 1e-6;
      if (!done && psun && atPassStart) {
        const k = Math.round(pt.samples);
        if (k === 0) aimSun(0, 0); else aimSun(halton(k, 2), halton(k, 3));       // the first pass (the one shown first) has the sun's centre
        try { pt._pathTracer.material.lights.updateFrom(plights, []); } catch (err) { /* a library change: hard shadows */ }
      }
      const before = pt.samples;
      pt.renderSample();
      if (pt.samples === before) break;
      issued++;
      // a whole pass done: its bookkeeping now, so a batch can hold several passes when one tile is the whole picture
      if (Math.floor(pt.samples) !== Math.floor(before) && Math.floor(pt.samples) !== lastShown) { if (passDone(Math.floor(pt.samples))) { stopped = true; break; } if (done) break; }
    }
    if (q) { gl.endQuery(timer.TIME_ELAPSED_EXT); if (issued) timings.push({ q, n: issued }); else gl.deleteQuery(q); }
    if (issued) { inflight.push({ fence: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0) }); gl.flush(); }
    if (now - speed.t > 1000) { if (speed.t) speed.sps = (pt.samples - speed.s) * 1000 / (now - speed.t); speed.t = now; speed.s = pt.samples; showSpeed(); }
    const n = Math.floor(pt.samples);
    if (!stopped && n !== lastShown) passDone(n);
    else if (n < 1) say(pt.isCompiling ? 'Compiling the renderer' : 'Starting');
    showPass();
  }
  // The canvas keeps no copy of a frame once the browser has shown it, so the picture is drawn again and read in the same breath.
  function save() {
    if (!ready || !shown) { toast('Wait for the first sample'); return null; }
    // drawn once at the picture's own size, read, and the canvas put back (the copy is taken when toBlob is called)
    const pr = renderer.getPixelRatio(), css = renderer.getSize(new THREE.Vector2());
    renderer.setPixelRatio(1); renderer.setSize(W, H, false); dirty = true; showPass();
    const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
    renderer.domElement.toBlob((blob) => {
      if (!blob) { toast('The picture could not be saved'); return; }
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `house-photo-${stamp}.png`;
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    }, 'image/png');
    renderer.setPixelRatio(pr); renderer.setSize(css.x, css.y, false); lastW = -1; dirty = true; showPass();
    return stamp;
  }
  function close() {
    if (!active) return;
    active = false; ready = false; token++; dropFence();
    if (saved) { renderer.toneMapping = saved.tm; renderer.toneMappingExposure = saved.exp; renderer.outputColorSpace = saved.cs; renderer.autoClear = saved.ac; saved = null; }
    renderer.setRenderTarget(null);
    document.body.classList.remove('photo'); shield.hidden = true; panel.hidden = true;
    // A phone has no memory to spare for a BVH and float targets nobody is looking at, so it keeps only the compiled
    // path tracer; a laptop keeps everything so the next photo of the same scene starts at once.
    if (touch && pt) {
      pt.setScene(tinyScene(), pcam); pt._pathTracer.setSize(16, 16); pt._lowResPathTracer.setSize(4, 4);
      pscene = null; sig = 0; if (snap) { snap.dispose(); snap = null; }
    }
    onClose();
  }

  return { open, close, frame, save, warm, start, get size() { return [W, H]; }, redraw() { dirty = true; showPass(); }, get active() { return active; }, get ready() { return ready; }, get started() { return go; },
    get samples() { return pt && ready ? pt.samples : 0; }, get info() { return { builds, tris, skipped, trimmed, meshes: pscene ? pscene.children.length : 0, panes: panes.length, portals, inside, exposure: renderer.toneMappingExposure, tiles: pt ? pt.tiles.x : 0, size: [W, H], textures: texInfo, gentle, gpu: gpuName, batch, gpuMs: Math.round(gpuMs * 10) / 10, timed, sps: speed.sps, inflight: inflight.length }; }, set cpuTextures(v) { forceCpuTex = !!v; }, set trim(v) { trim = !!v; }, set denoise(v) { denBox.checked = !!v; denBox.onchange(); },
    get tracer() { return pt; } };
}
