// Splat mode (a test, off by default): a room drawn as a trained gaussian splat instead of meshes.
//
// The splat was trained (tools/splat) from renders of the room, one render per light group: daylight, the ceiling
// cans, the island pendants and so on. Light adds up, so every gaussian keeps one colour per group, and what is drawn
// is the sum of those colours, each times the group's weight. Turning a group on or off just eases its weight to 1 or
// 0, so lights fade in and out with nothing re-rendered.
//
// The walkthrough underneath is untouched: walking, collisions, doors and picking still use the normal meshes, which
// are still drawn first. The splat is then drawn over them. Inside the room it is solid and hides them; where it
// trained to be see-through (windows, and anything outside its bounds) the normal scene shows. So it is only drawn
// while the camera is inside its bounds.
//
// File format (HSPL v1, written by tools/splat/train.py export()): 'HSPL', u32 header length, JSON header, then arrays
// padded to 4 bytes: pos u16x3 (quantised in header bbox), scale u8x3 (log, scale_log range), rot u8x4 (x y z w),
// opacity u8, colour u8 x 3K (log, header color_max, times the group's scale).
import * as THREE from 'three';

const SORT_WORKER = `
let pos = null, n = 0;
onmessage = (e) => {
  const d = e.data;
  if (d.pos) { pos = d.pos; n = pos.length / 3; return; }
  const [fx, fy, fz, px, py, pz] = d.view, depth = new Float32Array(n);
  let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < n; i++) { const z = (pos[3 * i] - px) * fx + (pos[3 * i + 1] - py) * fy + (pos[3 * i + 2] - pz) * fz; depth[i] = z; if (z < lo) lo = z; if (z > hi) hi = z; }
  const B = 65536, count = new Uint32Array(B), key = new Uint32Array(n), k = (B - 1) / Math.max(1e-6, hi - lo);
  for (let i = 0; i < n; i++) { const b = (hi - depth[i]) * k | 0; key[i] = b; count[b]++; }      // far first
  for (let i = 1; i < B; i++) count[i] += count[i - 1];
  const order = new Uint32Array(n);
  for (let i = n - 1; i >= 0; i--) order[--count[key[i]]] = i;
  postMessage({ order, id: d.id }, [order.buffer]);
};`;

const VERT = /* glsl */`
precision highp float; precision highp int; precision highp sampler2DArray;
uniform sampler2D uCenter, uCovA, uCovB; uniform sampler2DArray uColor, uSH; uniform int uShGroup; uniform float uShScale;
uniform vec2 uView; uniform vec2 uFocal; uniform int uGroups; uniform float uW[8]; uniform float uS[8]; uniform float uLogM; uniform float uFade;
attribute uint splatIndex;
varying vec4 vColor; varying vec2 vPos;
ivec2 at(uint i) { return ivec2(int(i & 2047u), int(i >> 11)); }
void main() {
  vec4 c = texelFetch(uCenter, at(splatIndex), 0);
  vec4 cam = modelViewMatrix * vec4(c.xyz, 1.0);
  vec4 clip = projectionMatrix * cam;
  float lim = 1.2 * clip.w;
  if (cam.z > -0.05 || clip.x < -lim || clip.x > lim || clip.y < -lim || clip.y > lim) { gl_Position = vec4(0.0, 0.0, 2.0, 1.0); return; }
  vec4 a = texelFetch(uCovA, at(splatIndex), 0), b = texelFetch(uCovB, at(splatIndex), 0);
  mat3 V = mat3(a.x, a.y, a.z, a.y, a.w, b.x, a.z, b.x, b.y);
  // three.js camera space looks down -z; columns are the rows of d(screen pixels)/d(camera position)
  mat3 J = mat3(-uFocal.x / cam.z, 0.0, uFocal.x * cam.x / (cam.z * cam.z), 0.0, -uFocal.y / cam.z, uFocal.y * cam.y / (cam.z * cam.z), 0.0, 0.0, 0.0);
  mat3 Wm = transpose(mat3(modelViewMatrix));
  mat3 T = Wm * J;
  mat3 cov2d = transpose(T) * V * T;
  cov2d[0][0] += 0.3; cov2d[1][1] += 0.3;
  float mid = (cov2d[0][0] + cov2d[1][1]) / 2.0, radius = length(vec2((cov2d[0][0] - cov2d[1][1]) / 2.0, cov2d[0][1]));
  float l1 = mid + radius, l2 = max(mid - radius, 0.1);
  if (l2 < 0.0) { gl_Position = vec4(0.0, 0.0, 2.0, 1.0); return; }
  vec2 dv = vec2(cov2d[0][1], l1 - cov2d[0][0]);
  vec2 dir = dot(dv, dv) > 1e-12 ? normalize(dv) : vec2(1.0, 0.0);      // round splats have no main axis
  vec2 ax1 = min(sqrt(2.0 * l1), 1024.0) * dir, ax2 = min(sqrt(2.0 * l2), 1024.0) * vec2(dir.y, -dir.x);
  // colour: the sum of the groups' colours times their weights (linear light, before tone mapping)
  vec3 col = vec3(0.0);
  for (int g = 0; g < 8; g++) {
    if (g >= uGroups) break;
    if (uW[g] <= 0.0) continue;
    vec3 e = texelFetch(uColor, ivec3(at(splatIndex), g), 0).rgb;
    vec3 cg = uS[g] * (exp(e * uLogM) - 1.0);
    if (g == uShGroup) {          // first order spherical harmonics: shine that moves with the viewer (gsplat's basis)
      vec3 d = normalize(c.xyz - cameraPosition);
      vec3 Y = 0.4886025 * vec3(-d.y, d.z, -d.x);
      for (int j = 0; j < 3; j++) cg += Y[j] * (texelFetch(uSH, ivec3(at(splatIndex), j), 0).rgb * 255.0 - 128.0) * uShScale;
      cg = max(cg, 0.0);
    }
    col += uW[g] * cg;   // uW already holds the group's display gain
  }
  vColor = vec4(col, c.w * uFade);
  vPos = position.xy;
  vec2 ndc = clip.xy / clip.w;
  gl_Position = vec4(ndc + position.x * ax1 / uView * 2.0 + position.y * ax2 / uView * 2.0, clip.z / clip.w, 1.0);
}`;

const FRAG = /* glsl */`
precision highp float;
varying vec4 vColor; varying vec2 vPos;
void main() {
  float A = -dot(vPos, vPos);
  if (A < -4.0) discard;
  float alpha = vColor.a * exp(A);
  if (alpha < 1.0 / 255.0) discard;
  gl_FragColor = vec4(vColor.rgb, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

export function parseHSPL(buf) {
  const dv = new DataView(buf);
  if (String.fromCharCode(...new Uint8Array(buf, 0, 4)) !== 'HSPL') throw new Error('not a splat file');
  const hl = dv.getUint32(4, true), hdr = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
  const N = hdr.count, K = hdr.groups.length;
  let off = 8 + hl;
  const take = (T, len) => { const a = new T(buf, off, len); off += a.byteLength; off += (4 - (off % 4)) % 4; return a; };
  const out = { hdr, N, K, pos: take(Uint16Array, N * 3), scale: take(Uint8Array, N * 3), rot: take(Uint8Array, N * 4), op: take(Uint8Array, N), col: take(Uint8Array, N * 3 * K) };
  if (hdr.sh_day) out.sh = take(Int8Array, N * 9);
  return out;
}

export function createSplat({ renderer, camera, toast = () => {} }) {
  const scene = new THREE.Scene();
  let mesh = null, data = null, worker = null, sortId = 0, sorting = false, lastView = null, bounds = null;
  const weights = [], target = [], gain = [];
  let fade = 0, wantFade = 0;

  function build(d) {
    data = d;
    const { N, K, hdr } = d, TW = 2048, TH = Math.ceil(N / TW);
    const center = new Float32Array(TW * TH * 4), covA = new Float32Array(TW * TH * 4), covB = new Float32Array(TW * TH * 4), col = new Uint8Array(TW * TH * 4 * K);
    const [lo, hi] = hdr.bbox, [s0, s1] = hdr.scale_log, pos = new Float32Array(N * 3);
    const q = new THREE.Quaternion(), M = new THREE.Matrix3(), S = new THREE.Matrix3(), R = new THREE.Matrix4();
    for (let i = 0; i < N; i++) {
      for (let c = 0; c < 3; c++) pos[3 * i + c] = center[4 * i + c] = lo[c] + (d.pos[3 * i + c] / 65535) * (hi[c] - lo[c]);
      center[4 * i + 3] = d.op[i] / 255;
      const sx = Math.exp(s0 + (d.scale[3 * i] / 255) * (s1 - s0)), sy = Math.exp(s0 + (d.scale[3 * i + 1] / 255) * (s1 - s0)), sz = Math.exp(s0 + (d.scale[3 * i + 2] / 255) * (s1 - s0));
      q.set((d.rot[4 * i] - 127.5) / 127.5, (d.rot[4 * i + 1] - 127.5) / 127.5, (d.rot[4 * i + 2] - 127.5) / 127.5, (d.rot[4 * i + 3] - 127.5) / 127.5).normalize();
      M.setFromMatrix4(R.makeRotationFromQuaternion(q)); S.set(sx, 0, 0, 0, sy, 0, 0, 0, sz); M.multiply(S);
      const m = M.elements;          // column major: covariance = M M^T
      const r = (a, b) => m[a] * m[b] + m[a + 3] * m[b + 3] + m[a + 6] * m[b + 6];
      covA[4 * i] = r(0, 0); covA[4 * i + 1] = r(0, 1); covA[4 * i + 2] = r(0, 2); covA[4 * i + 3] = r(1, 1);
      covB[4 * i] = r(1, 2); covB[4 * i + 1] = r(2, 2);
      for (let g = 0; g < K; g++) for (let c = 0; c < 3; c++) col[(g * TW * TH + i) * 4 + c] = d.col[i * 3 * K + g * 3 + c];
    }
    const sh = new Uint8Array(TW * TH * 4 * 3);
    if (d.sh) for (let i = 0; i < N; i++) for (let j = 0; j < 3; j++) for (let c = 0; c < 3; c++) sh[(j * TW * TH + i) * 4 + c] = d.sh[i * 9 + j * 3 + c] + 128;
    const st = new THREE.DataArrayTexture(sh, TW, TH, 3); st.format = THREE.RGBAFormat; st.type = THREE.UnsignedByteType; st.needsUpdate = true;
    const tex = (a) => { const t = new THREE.DataTexture(a, TW, TH, THREE.RGBAFormat, THREE.FloatType); t.needsUpdate = true; return t; };
    const ct = new THREE.DataArrayTexture(col, TW, TH, K); ct.format = THREE.RGBAFormat; ct.type = THREE.UnsignedByteType; ct.needsUpdate = true;
    const geo = new THREE.InstancedBufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-2, -2, 0, 2, -2, 0, 2, 2, 0, -2, 2, 0]), 3));
    geo.setIndex([0, 1, 2, 0, 2, 3]);
    const idx = new THREE.InstancedBufferAttribute(new Uint32Array(N), 1); idx.gpuType = THREE.UnsignedIntType; idx.setUsage(THREE.DynamicDrawUsage);
    for (let i = 0; i < N; i++) idx.array[i] = i;
    geo.setAttribute('splatIndex', idx); geo.instanceCount = N;
    // display gain: daylight was baked with the walkthrough's own day lights, so it matches as is; the lamps were baked
    // in real lumens, far brighter in these units, so each lamp group is brought to about daylight's brightness
    const day = hdr.groups.findIndex((g) => g.id === 'day'), sDay = day >= 0 ? hdr.groups[day].scale : 1;
    for (let g = 0; g < K; g++) { weights[g] = target[g] = 0; gain[g] = g === day ? 1 : 1.2 * sDay / Math.max(1e-6, hdr.groups[g].scale); }
    const mat = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,   // the quad may come out mirrored
      blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
      toneMapped: true,
      uniforms: { uCenter: { value: tex(center) }, uCovA: { value: tex(covA) }, uCovB: { value: tex(covB) }, uColor: { value: ct }, uSH: { value: st }, uShGroup: { value: hdr.sh_day ? hdr.sh_day.group : -1 }, uShScale: { value: hdr.sh_day ? hdr.sh_day.scale : 0 }, uView: { value: new THREE.Vector2() }, uFocal: { value: new THREE.Vector2() },
        uGroups: { value: K }, uW: { value: new Array(8).fill(0) }, uS: { value: Array.from({ length: 8 }, (_, g) => (hdr.groups[g] ? hdr.groups[g].scale : 0)) }, uLogM: { value: Math.log1p(hdr.color_max) }, uFade: { value: 0 } },
    });
    mesh = new THREE.Mesh(geo, mat); mesh.frustumCulled = false; scene.add(mesh);
    const [bmin, bmax] = hdr.bounds; bounds = new THREE.Box3(new THREE.Vector3(...bmin), new THREE.Vector3(...bmax));
    worker = new Worker(URL.createObjectURL(new Blob([SORT_WORKER], { type: 'text/javascript' })));
    worker.postMessage({ pos });
    worker.onmessage = (e) => { if (e.data.id !== sortId) { sorting = false; return; } idx.array.set(e.data.order); idx.needsUpdate = true; sorting = false; };
  }

  const _f = new THREE.Vector3();
  function sort(force) {
    if (!worker || sorting) return;
    camera.getWorldDirection(_f); const p = camera.position;
    const v = [_f.x, _f.y, _f.z, p.x, p.y, p.z];
    if (!force && lastView && Math.abs(v[0] - lastView[0]) + Math.abs(v[1] - lastView[1]) + Math.abs(v[2] - lastView[2]) < 0.01 && Math.hypot(v[3] - lastView[3], v[4] - lastView[4], v[5] - lastView[5]) < 0.05) return;
    lastView = v; sorting = true; worker.postMessage({ view: v, id: ++sortId });
  }

  const api = {
    active: false, loaded: false, loading: null, get groups() { return data ? data.hdr.groups : []; }, get bounds() { return bounds; }, get count() { return data ? data.N : 0; },
    async load(url) {
      if (api.loading) return api.loading;
      api.loading = (async () => {
        toast('Loading the splat', 2000);
        const r = await fetch(url); if (!r.ok) throw new Error(`${url}: ${r.status}`);
        // .gz: gunzipped here (GitHub Pages sends it as is), which roughly halves the download
        const buf = /\.gz$/.test(url) ? await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer() : await r.arrayBuffer();
        build(parseHSPL(buf)); api.loaded = true;
      })();
      api.loading.catch(() => { api.loading = null; });
      return api.loading;
    },
    set(g, on) { target[g] = on ? 1 : 0; },
    gain,
    isOn(g) { return target[g] > 0; },
    inside() { return !!bounds && bounds.containsPoint(camera.position); },
    // ease the weights and the fade, then draw over whatever is on the canvas
    draw() {
      const now = performance.now(), dt = Math.min(0.1, (now - (api.t || now)) / 1000); api.t = now;
      if (!mesh) return;
      const k = Math.min(1, dt / 0.35);
      wantFade = api.active && api.inside() ? 1 : 0;
      fade += Math.sign(wantFade - fade) * Math.min(Math.abs(wantFade - fade), dt / 0.3);
      for (let g = 0; g < weights.length; g++) weights[g] += (target[g] - weights[g]) * (Math.abs(target[g] - weights[g]) < 0.002 ? 1 : k);
      if (fade <= 0) return;
      const u = mesh.material.uniforms, size = renderer.getDrawingBufferSize(new THREE.Vector2());
      for (let g = 0; g < 8; g++) u.uW.value[g] = (weights[g] || 0) * (gain[g] || 0);
      u.uFade.value = fade; u.uView.value.copy(size);
      u.uFocal.value.set(size.y / 2 / Math.tan(camera.fov * Math.PI / 360), size.y / 2 / Math.tan(camera.fov * Math.PI / 360));
      sort(false);
      const ac = renderer.autoClear; renderer.autoClear = false;
      renderer.setRenderTarget(null); renderer.render(scene, camera); renderer.autoClear = ac;
    },
    get mesh() { return mesh; },
    settle() { fade = api.active && api.inside() ? 1 : 0; for (let g = 0; g < weights.length; g++) weights[g] = target[g]; sort(true); },      // skip the fades (tests, screenshots)
    get sorted() { return !sorting; },
    get fading() { return fade > 0 && fade < 1 || weights.some((w, g) => Math.abs(w - target[g]) > 0.002); },
  };
  return api;
}
