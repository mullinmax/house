// Runs in the page (tools/lightshots/shots.mjs --views). Stands at many random spots in the house, day and night, and
// writes down what the walkthrough draws there: a 16 x 9 picture in linear light (before exposure) and the exposure the
// eye settles on. Also writes the house and its lights once, so check.py can trace the same rays in Blender.
// --query "dpr=1&n=300&seed=1&state=day|night|open&part=0&parts=1&noscene"
const Q = new URLSearchParams(QUERY), num = (k, d) => (Q.has(k) ? +Q.get(k) : d);
const N = num('n', 100), STATE = Q.get('state') || 'day', PART = num('part', 0), PARTS = num('parts', 1);
let seed = num('seed', 1) * 7919 + 17;
const rnd = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const b64 = (u8) => { let t = ''; for (let k = 0; k < u8.length; k += 8192) t += String.fromCharCode(...u8.subarray(k, k + 8192)); return btoa(t); };
const PW = 16, PH = 9, SS = 4;                     // picture, and samples a side in each of its pixels

// everything loaded and settled
for (let i = 0; i < 400 && !window.__allLoaded; i++) await sleep(250);
if (STATE === 'open') for (const o of W.operables) if (/^door\./.test((o.obj && o.obj.name) || '') && !['light', 'spin', 'shade'].includes(o.type)) { o.target = o.t = 1; W.applyOp(o); }
night(STATE === 'night'); if (STATE !== 'night') for (const g of L.groups.values()) L.setGroup(g.key, false, true);
await settle(4000);
L.refineEvery = 0; for (let i = 0; i < 1500 && L.gainPending; i++) { L.update(0.1, SUN()); await sleep(10); }
await settle(4000);

// ---- the solid house as a list of triangles, for picking spots here and for Blender
const solid = [];
const isGlass = (m) => !m || (m.transparent && m.opacity < 0.99) || m.depthWrite === false || m.colorWrite === false;
const swallow = (o) => { for (let q = o; q; q = q.parent) { const op = q.userData && q.userData._op; if (op && ['light', 'shade', 'spin'].includes(op.type)) return true; if (q.userData && q.userData.lightFixture) return true; } return false; };
for (const o of W.pickables) if (o.isMesh && (o.layers.mask & 1) && o.geometry && o.geometry.attributes.position && !isGlass([].concat(o.material)[0])) solid.push(o);

// ---- spots: rooms by area, plus one in four standing in or beside an opening, where the room boxes meet
const Z = L.zones, zones = Object.keys(Z).filter((k) => !['Outside', 'Attic'].includes(k));
const ray = new T.Raycaster(); ray.layers.set(0);
const clear = (p) => {                              // not inside a wall or a cabinet: nothing within 8 in, no back faces first
  for (const d of [[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, 1, 0]]) {
    ray.set(p, new T.Vector3(...d)); ray.near = 0; ray.far = 40;
    const h = ray.intersectObjects(solid, false)[0];
    if (!h) { if (d[1]) return false; continue; }
    if (h.distance < 0.2) return false;
    const n = h.face.normal.clone().transformDirection(h.object.matrixWorld);
    if (n.dot(ray.ray.direction) > 0.05) return false;
  }
  return true;
};
const area = zones.map((k) => Math.sqrt((Z[k][0][0][3] - Z[k][0][0][0]) * (Z[k][0][0][4] - Z[k][0][0][1]))), sum = area.reduce((a, b) => a + b);
const spots = [];
if (PART === 0 && Q.has('spot')) spots.push([...Q.get('spot').split(',').map(Number), ...(Q.get('aim') || '0,0').split(',').map(Number), 'asked']);
for (let tries = 0; spots.length < N && tries < N * 30; tries++) {
  let x, y, z = 5.6, why;
  if (rnd() < 0.25) {
    const p = L.portals[Math.floor(rnd() * L.portals.length)], a = (rnd() * 2 - 1) * (p.hw - 0.25), b = (rnd() * 2 - 1) * 0.5, nn = new T.Vector3(p.u.z, 0, -p.u.x);
    if (p.ops.length && p.open < 0.9) continue;
    const c = p.c.clone().addScaledVector(p.u, a).addScaledVector(nn, b); x = c.x / F; y = c.z / F; why = 'opening ' + p.name;
  } else {
    let r = rnd() * sum, i = 0; while (r > area[i] && i < zones.length - 1) r -= area[i++];
    const parts = Z[zones[i]], [b] = parts[parts.length > 1 && rnd() < 0.25 ? 1 : 0];
    x = b[0] + rnd() * (b[3] - b[0]); y = b[1] + rnd() * (b[4] - b[1]); if (b[2] > 5) z = b[2] + 5.6; why = zones[i];
  }
  const yaw = rnd() * 360 - 180, pitch = rnd() * 70 - 40;
  if (!clear(new T.Vector3(x * F, z * F, y * F))) continue;
  spots.push([x, y, z, yaw, pitch, why]);
}
// the room of each spot next to each other: fewer reflection pictures to retake
const mine = spots.map((s, i) => ({ s, i, zone: L.zoneAt(s[0], s[1], s[2]) })).filter((q) => q.i % PARTS === PART).sort((a, b) => (a.zone < b.zone ? -1 : a.zone > b.zone ? 1 : a.i - b.i));

// ---- pictures
const rt = new T.WebGLRenderTarget(PW * SS, PH * SS, { type: T.FloatType, depthBuffer: true }), buf = new Float32Array(PW * SS * PH * SS * 4);
const hidden = [];
function drawLinear() {
  hidden.length = 0;
  W.scene.traverse((o) => { if (!o.visible) return; const m = [].concat(o.material || [])[0]; if (o.isSprite || o.isLine || o.isPoints || (o.isMesh && m && m.transparent && m.opacity < 0.99)) { hidden.push(o); o.visible = false; } });
  const u = L.uniforms.uLoc.value, was = u.clone(), bg = W.scene.backgroundIntensity, tm = W.renderer.toneMapping;
  u.set(1, 1); W.scene.backgroundIntensity = 1;
  W.renderer.setRenderTarget(rt); W.renderer.clear(); W.renderer.render(W.scene, W.camera);
  W.renderer.readRenderTargetPixels(rt, 0, 0, PW * SS, PH * SS, buf); W.renderer.setRenderTarget(null);
  u.copy(was); W.scene.backgroundIntensity = bg; for (const o of hidden) o.visible = true;
  const out = [];
  for (let y = PH - 1; y >= 0; y--) for (let x = 0; x < PW; x++) {      // top row first
    const s = [0, 0, 0];
    for (let j = 0; j < SS; j++) for (let i = 0; i < SS; i++) { const o = ((y * SS + j) * PW * SS + x * SS + i) * 4; for (let c = 0; c < 3; c++) s[c] += buf[o + c]; }
    for (const v of s) out.push(+(v / SS / SS).toPrecision(4));
  }
  return out;
}
const res = [];
W.camera.aspect = PW / PH; W.camera.updateProjectionMatrix();
const t0 = performance.now();
L.meterEvery = 1;
for (const { s, i, zone } of mine) {
  cam(...s.slice(0, 5));
  // let the eye settle: a few long steps, with the meter reading the real picture each time
  for (let k = 0; k < 4; k++) { if (MANUAL) { W.frame(); } else { await raf(); await raf(); } await sleep(MANUAL ? 5 : 0); L.update(6, SUN()); }
  for (let k = 0; k < 200 && L.pending; k++) { L.update(0.5, SUN()); await sleep(5); }
  L.update(20, SUN());
  res.push({ i, spot: s, zone, exposure: L.exposure, loc: L.uniforms.uLoc.value.toArray(), refl: L.uniforms.uProbe.value, top: L.frameTop, m: W.camera.matrixWorld.toArray(), pm: W.camera.projectionMatrixInverse.toArray(), px: drawLinear() });
}
console.log(`lights: ${mine.length} spots in ${((performance.now() - t0) / 1000).toFixed(1)} s`);
await window.__write(`${STATE}_${PART}.json`, b64(new TextEncoder().encode(JSON.stringify(res))), true);

// ---- the house for Blender
if (PART === 0 && !Q.has('noscene')) {
  const mats = new Map(), meshes = []; let off = 0, first = true;
  const put = async (arr) => { const u = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength), o = off; for (let i = 0; i < u.length; i += 6e6) { await window.__write(`${STATE}_scene.bin`, b64(u.subarray(i, i + 6e6)), first); first = false; } off += u.length; return [o, arr.length]; };
  // picture textures by file name; the ones made in the page (or unpacked from the model file) are saved next to the scene
  const drawn = new Map(), jobs = [];
  const tex = (t) => {
    if (!t || !t.image) return null; t.updateMatrix();
    const M = Array.from(t.matrix.elements), src = t.image.src ? t.image.src.split('/').pop().split('?')[0] : '';
    if (/\.(jpg|png|webp)$/.test(src) && !t.image.src.startsWith('blob')) return { f: src, m: M, flipY: t.flipY };
    const id = t.source.uuid;
    if (!drawn.has(id)) { drawn.set(id, `${STATE}_tex${drawn.size}.png`); jobs.push([drawn.get(id), t.image]); }
    return { f: drawn.get(id), m: M, flipY: t.flipY };
  };
  const matKey = (m) => { if (!mats.has(m)) mats.set(m, { i: mats.size, name: m.name, color: m.color ? m.color.toArray() : [1, 1, 1], rough: m.roughness ?? 1, metal: m.metalness ?? 0, map: tex(m.map), glow: m.emissive ? m.emissive.toArray().map((c) => c * m.emissiveIntensity) : [0, 0, 0] }); return mats.get(m).i; };
  const by = new Map(), v = new T.Vector3();         // one mesh per material and kind
  const add = (o, mw, kind) => {
    const g = o.geometry, P = g.attributes.position, U = g.attributes.uv, I = g.index, all = [].concat(o.material);
    const groups = Array.isArray(o.material) && g.groups.length ? g.groups : [{ start: 0, count: Infinity, materialIndex: 0 }];
    for (const gr of groups) {
      const m = all[gr.materialIndex || 0]; if (isGlass(m) || m.visible === false) continue;
      const k = matKey(m) + '|' + kind; let e = by.get(k); if (!e) by.set(k, e = { m: matKey(m), kind, pos: [], uv: [] });
      const end = Math.min(I ? I.count : P.count, gr.start + gr.count);
      for (let q = gr.start; q < end; q++) { const a = I ? I.getX(q) : q; v.fromBufferAttribute(P, a).applyMatrix4(mw); e.pos.push(v.x, v.y, v.z); e.uv.push(U ? U.getX(a) : 0, U ? U.getY(a) : 0); }
    }
  };
  // the walkthrough lets light through an open door as if its leaf were not there (a door never reshapes the light), so
  // Blender leaves open leaves out too: the check is after bugs, not that shortcut
  const openLeaf = (o) => { for (let q = o; q; q = q.parent) { const op = q.userData && q.userData._op; if (op && /^door\./.test((op.obj && op.obj.name) || '') && op.t > 0.5) return true; } return false; };
  for (const o of solid) { o.updateMatrixWorld(true); add(o, o.matrixWorld, swallow(o) || o.castShadow === false || openLeaf(o) ? 'ghost' : 'solid'); }
  for (const e of by.values()) meshes.push({ m: e.m, kind: e.kind, pos: await put(new Float32Array(e.pos)), uv: await put(new Float32Array(e.uv)) });
  for (const [name, img] of jobs) {
    const cv = new OffscreenCanvas(img.width, img.height), g = cv.getContext('2d');
    try { if (img.data) g.putImageData(new ImageData(new Uint8ClampedArray(img.data.buffer, img.data.byteOffset, img.width * img.height * 4), img.width, img.height), 0, 0); else g.drawImage(img, 0, 0); } catch (e) { console.log('lights: warn, texture not saved', name, e.message); continue; }
    const u = new Uint8Array(await (await cv.convertToBlob()).arrayBuffer()); for (let i = 0; i < u.length; i += 6e6) await window.__write(name, b64(u.subarray(i, i + 6e6)), i === 0);
  }
  const sun = []; W.scene.traverse((o) => { if (o.isDirectionalLight && o.visible) sun.push({ dir: o.position.clone().sub(o.target.position).normalize().toArray(), color: o.color.toArray(), i: o.intensity }); });
  // the lights exactly as the shader gets them: the texture's own rows
  const d = L.uniforms.uLtex.value.image.data, rows = [], names = [...new Set(L.lights.map((l) => l.zoneName))], UR = L.uniforms.uZR.value;
  const push = (r) => { for (let i = r.x; i < r.x + r.y; i++) rows.push(Array.from(d.subarray(i * 24, i * 24 + 24))); };
  UR.forEach(push); push(L.uniforms.uOut.value);
  await window.__write(`${STATE}_scene.json`, b64(new TextEncoder().encode(JSON.stringify({ materials: [...mats.values()], meshes, sun, lights: rows }))), true);
}
return { spots: res.length, solid: solid.length, state: STATE };
