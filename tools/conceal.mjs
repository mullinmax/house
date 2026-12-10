// Which parts can never be seen: node tools/conceal.mjs  (from the repo root) writes site/models/conceal.json.
//
// Studs, SIP foam and OSB, and later pipes and wires, sit shut inside drywall, siding and the roof. The walkthrough
// skips drawing them (owner, 12/10/2026: "if you can't see it, don't render it"), which made indoor frames 10 to 15%
// faster on a GTX 1070 and matters more as plumbing and wiring arrive. What is shut in depends on the layer switches,
// so this works it out for every combination of the five layers that can close a space:
//   1 Drywall, 2 SIP panels (Extwalls), 4 Roof (the ceilings go with it), 8 Cabinets/fixtures/trim (Finish),
//   16 Doors and windows (Openings: their frames and jambs; the leaves and glass never close anything).
// A part's mask has bit c set when the part is hidden while exactly the layers in c (of those five) are on.
//
// How: the house's opaque surfaces on those layers are voxelized (1 in voxels, every voxel a triangle touches). For each
// combination, the open air is flood filled from outside the house and from every room, the loft and the attic. Door
// leaves, drawers and glass never count as closing anything, since they open or let you see through. A part is seen if any point on it lies in that open air,
// or has a straight line to it (checked exactly against the triangles) from right in front of its face. So a stud
// touching the back of the drywall stays hidden, and an outlet plate just proud of the drywall stays seen. Gaps under
// about an inch can count as closed. Everything comes back in the viewer while a slice is on, with No clip, and the
// ducts with Duct x-ray.
//   --res <in>   voxel size in inches (default 1)
//   --step <in>  spacing of the points checked on each part (default 2)
//   --report     list what is hidden by default (all four layers on)
import { register } from 'node:module';
register('./three_hooks.mjs', import.meta.url);
const fs = await import('node:fs');
const THREE = await import('three');
const el = () => ({ style: {}, getContext: () => new Proxy({}, { get: () => () => ({ addColorStop() {} }) }), addEventListener() {}, removeEventListener() {}, setAttribute() {} });
globalThis.document = { createElement: el, createElementNS: el };
const { buildHouse, fingerprint } = await import('../site/house.js');
const { buildEquipment } = await import('../site/equipment.js');
const { MeshBVH } = await import('three-mesh-bvh');
const { Worker, isMainThread, parentPort, workerData } = await import('node:worker_threads');
const os = await import('node:os');
// The checks run in worker threads (one per CPU), each over every Kth triangle; the main thread floods the air into
// shared memory between combinations. A worker runs this same file up to the voxels, then waits for combinations.
const K = isMainThread ? Math.max(1, Math.min(8, os.cpus().length)) : workerData.K, ME = isMainThread ? -1 : workerData.k;

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? Number(process.argv[i + 1]) : d; };
const IN = 0.0254, F = 0.3048, H = arg('--res', 1) * IN, STEP = arg('--step', 2) * IN, EPS = 0.001;
const t0 = Date.now(), lap = (s) => isMainThread && console.log(`${((Date.now() - t0) / 1000).toFixed(1)} s  ${s}`);

const houseText = fs.readFileSync('site/models/house.json', 'utf8'), equipText = fs.readFileSync('site/models/equipment.json', 'utf8');
const hd = JSON.parse(houseText), eq = JSON.parse(equipText);
const house = buildHouse(hd, { skip: new Set((eq.items || []).map((it) => it.id)), split: true });
const equip = buildEquipment(eq);
{ const extra = []; equip.root.traverse((o) => { if (o.userData.deckOverlay) extra.push(o); }); for (const o of extra) o.removeFromParent(); }
house.root.updateMatrixWorld(true); equip.root.updateMatrixWorld(true);

// ---------------------------------------------------------------- what closes a space, and when
// Same rules as app.js applyToggles(): a house mesh shows when its layer is on, and one named like the roof (RE_ROOF,
// which takes in the ceilings) only with Roof on as well.
const RE_ROOF = /roof|seam|fascia|soffit|gutter|downspout|rafter|ceiling|loft floor|(?:^|[^a-z])ridge/i;
const BIT = { drywall: 1, extwalls: 2, finish: 8, openings: 16, '': 0 };
const NC = 32, ALL = NC - 1;
const supersets = (req) => { let m = 0; for (let c = 0; c < NC; c++) if ((c & req) === req) m |= 1 << c; return m >>> 0; };
function triangles(mesh, out = []) {
  const g = mesh.geometry, P = g.attributes.position, I = g.index, n = I ? I.count : P.count;
  const mats = mesh.isInstancedMesh ? Array.from({ length: mesh.count }, (_, k) => { const m = new THREE.Matrix4(); mesh.getMatrixAt(k, m); return m.premultiply(mesh.matrixWorld); }) : [mesh.matrixWorld];
  for (const M of mats) for (let t = 0; t < n; t += 3) {
    const k = (j) => (I ? I.getX(t + j) : t + j);
    out.push([0, 1, 2].map((j) => new THREE.Vector3().fromBufferAttribute(P, k(j)).applyMatrix4(M)));
  }
  return out;
}
const occluders = new Map();          // requirement bits -> triangles
const targets = [];                   // { key, tris }
for (const m of house.root.children) {
  if (!m.isMesh) continue;            // pivots (doors, drawers) neither close a space nor get hidden
  const u = m.userData, tris = triangles(m);
  // house pieces triangle by triangle (a SIP panel's faces hide while its edges in a window opening show)
  tris.forEach((t, ti) => targets.push({ kind: 'p', id: u.part[0], pi: `${u.part[1]}|${m.material.name}`, ti, nt: tris.length, tris: [t], name: m.name }));
  const mat = m.material;
  if (u.layer === 'furniture' && !u.tog) continue;    // Belongings: moved in, and on a switch of their own
  if (!((u.tog || '') in BIT) || mat.transparent || mat.opacity < 1 || mat.alphaTest > 0) continue;
  const req = BIT[u.tog || ''] | (RE_ROOF.test(m.name) ? 4 : 0);
  if (!occluders.has(req)) occluders.set(req, []);
  occluders.get(req).push(...tris);
}
const byItem = new Map();
equip.root.traverse((o) => {
  if (!o.isMesh || !o.userData.equipId) return;
  const id = o.userData.equipId;
  if (!byItem.has(id)) byItem.set(id, []);
  triangles(o, byItem.get(id));
});
for (const [id, tris] of byItem) targets.push({ kind: 'e', id, tris, name: id });
lap(`${targets.length} triangles and things to check, ${[...occluders.values()].reduce((s, l) => s + l.length, 0)} closing triangles in ${occluders.size} kinds`);

// ---------------------------------------------------------------- voxels
const box = new THREE.Box3();
for (const l of occluders.values()) for (const t of l) for (const p of t) box.expandByPoint(p);
box.expandByScalar(3 * H);
const O = box.min.clone(), NX = Math.ceil((box.max.x - O.x) / H), NY = Math.ceil((box.max.y - O.y) / H), NZ = Math.ceil((box.max.z - O.z) / H);
const N = NX * NY * NZ, SXY = NX * NY;
lap(`grid ${NX} x ${NY} x ${NZ} = ${(N / 1e6).toFixed(0)} M voxels of ${(H / IN).toFixed(2)} in`);
// bit c: something closing sits in this voxel with layer combination c (memory shared with the workers)
const solid = new Uint32Array(isMainThread ? new SharedArrayBuffer(N * 4) : workerData.solid);

// triangle / box overlap (Akenine-Moller), box centre c and half size h
const _v = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()], _e = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()], _n = new THREE.Vector3();
function triBox(tri, cx, cy, cz, h) {
  const v0 = _v[0].set(tri[0].x - cx, tri[0].y - cy, tri[0].z - cz), v1 = _v[1].set(tri[1].x - cx, tri[1].y - cy, tri[1].z - cz), v2 = _v[2].set(tri[2].x - cx, tri[2].y - cy, tri[2].z - cz);
  const e0 = _e[0].subVectors(v1, v0), e1 = _e[1].subVectors(v2, v1), e2 = _e[2].subVectors(v0, v2);
  for (const e of [e0, e1, e2]) {
    // axes a = (1,0,0) x e, (0,1,0) x e, (0,0,1) x e
    for (let k = 0; k < 3; k++) {
      const ax = k === 0 ? 0 : k === 1 ? e.z : -e.y, ay = k === 0 ? -e.z : k === 1 ? 0 : e.x, az = k === 0 ? e.y : k === 1 ? -e.x : 0;
      const p0 = v0.x * ax + v0.y * ay + v0.z * az, p1 = v1.x * ax + v1.y * ay + v1.z * az, p2 = v2.x * ax + v2.y * ay + v2.z * az;
      const r = h * (Math.abs(ax) + Math.abs(ay) + Math.abs(az));
      if (Math.min(p0, p1, p2) > r + 1e-12 || Math.max(p0, p1, p2) < -r - 1e-12) return false;
    }
  }
  if (Math.min(v0.x, v1.x, v2.x) > h || Math.max(v0.x, v1.x, v2.x) < -h) return false;
  if (Math.min(v0.y, v1.y, v2.y) > h || Math.max(v0.y, v1.y, v2.y) < -h) return false;
  if (Math.min(v0.z, v1.z, v2.z) > h || Math.max(v0.z, v1.z, v2.z) < -h) return false;
  _n.crossVectors(e0, e1);
  const d = _n.dot(v0), r = h * (Math.abs(_n.x) + Math.abs(_n.y) + Math.abs(_n.z));
  return Math.abs(d) <= r + 1e-12;
}
const vi = (x, a) => Math.floor((x - a) / H);
function rasterize(tri, bits) {
  const lo = [0, 1, 2].map((k) => Math.max(0, vi(Math.min(tri[0].getComponent(k), tri[1].getComponent(k), tri[2].getComponent(k)), O.getComponent(k))));
  const hi = [NX - 1, NY - 1, NZ - 1].map((m, k) => Math.min(m, vi(Math.max(tri[0].getComponent(k), tri[1].getComponent(k), tri[2].getComponent(k)), O.getComponent(k))));
  // walk the columns along the triangle's steepest axis, testing only the voxels its plane passes through there
  const n = new THREE.Vector3().subVectors(tri[1], tri[0]).cross(new THREE.Vector3().subVectors(tri[2], tri[0]));
  if (n.lengthSq() < 1e-20) return;
  const a = [Math.abs(n.x), Math.abs(n.y), Math.abs(n.z)], k = a[0] >= a[1] && a[0] >= a[2] ? 0 : a[1] >= a[2] ? 1 : 2, u = (k + 1) % 3, w = (k + 2) % 3;
  const nk = n.getComponent(k), nu = n.getComponent(u), nw = n.getComponent(w), D = n.dot(tri[0]);
  const idx = [0, 0, 0], h2 = H / 2;
  for (let i = lo[u]; i <= hi[u]; i++) for (let j = lo[w]; j <= hi[w]; j++) {
    const u0 = O.getComponent(u) + i * H, w0 = O.getComponent(w) + j * H;
    let dmin = Infinity, dmax = -Infinity;
    for (const [du, dw] of [[0, 0], [H, 0], [0, H], [H, H]]) { const d = (D - nu * (u0 + du) - nw * (w0 + dw)) / nk; dmin = Math.min(dmin, d); dmax = Math.max(dmax, d); }
    const k0 = Math.max(lo[k], vi(dmin, O.getComponent(k))), k1 = Math.min(hi[k], vi(dmax, O.getComponent(k)));
    for (let m = k0; m <= k1; m++) {
      idx[u] = i; idx[w] = j; idx[k] = m;
      const c = [0, 1, 2].map((q) => O.getComponent(q) + (idx[q] + 0.5) * H);
      if (triBox(tri, c[0], c[1], c[2], h2)) solid[idx[0] + NX * (idx[1] + NY * idx[2])] |= bits;
    }
  }
}
if (isMainThread) for (const [req, tris] of occluders) { const bits = supersets(req); for (const t of tris) rasterize(t, bits); }
lap('closing surfaces voxelized');

// exact line checks: one BVH per requirement kind, the combination decides which apply
const bvhs = new Map();
for (const [req, tris] of occluders) {
  const pos = new Float32Array(tris.length * 9);
  tris.forEach((t, i) => t.forEach((p, j) => p.toArray(pos, i * 9 + j * 3)));
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  bvhs.set(req, new MeshBVH(g));
}
const _ray = new THREE.Ray(), _d = new THREE.Vector3();
function blocked(c, q, x, y, z) {
  _d.set(x - q.x, y - q.y, z - q.z); const L = _d.length(); _d.divideScalar(L); _ray.set(q, _d);
  for (const [req, b] of bvhs) if ((c & req) === req && b.raycastFirst(_ray, THREE.DoubleSide, 0, L)) return true;
  return false;
}

// ---------------------------------------------------------------- open air, per combination
const seeds = [];
const W = (x, y, z) => new THREE.Vector3(x * F, z * F, y * F);
for (const R of hd.meta.rooms || []) { const [a, b, c2, d] = R.rect, z = (R.floor || 0); for (const dz of [2, 5]) seeds.push(W((a + c2) / 2, (b + d) / 2, z + dz)); }
{ const o = (hd.meta.outline || {}).house || [0, 0, 43, 52], at = (hd.meta.floors || {}).attic || 10; for (const fx of [0.25, 0.5, 0.75]) for (const fy of [0.25, 0.5, 0.75]) seeds.push(W(o[0] + (o[2] - o[0]) * fx, o[1] + (o[3] - o[1]) * fy, at + 2)); }
const reach = new Uint8Array(isMainThread ? new SharedArrayBuffer(N) : workerData.reach), queue = isMainThread ? new Int32Array(N) : null;
function flood(c) {
  reach.fill(0); let qh = 0, qt = 0;
  const bit = (1 << c) >>> 0, push = (v) => { if (!reach[v] && !(solid[v] & bit)) { reach[v] = 1; queue[qt++] = v; } };
  for (let z = 0; z < NZ; z++) for (let y = 0; y < NY; y++) for (let x = 0; x < NX; x++) if (x === 0 || y === 0 || z === 0 || x === NX - 1 || y === NY - 1 || z === NZ - 1) push(x + NX * (y + NY * z));
  for (const s of seeds) { const x = vi(s.x, O.x), y = vi(s.y, O.y), z = vi(s.z, O.z); if (x >= 0 && y >= 0 && z >= 0 && x < NX && y < NY && z < NZ) push(x + NX * (y + NY * z)); }
  while (qh < qt) {
    const v = queue[qh++], x = v % NX, y = ((v - x) / NX) % NY, z = (v - x - NX * y) / SXY;
    if (x > 0) push(v - 1); if (x < NX - 1) push(v + 1);
    if (y > 0) push(v - NX); if (y < NY - 1) push(v + NX);
    if (z > 0) push(v - SXY); if (z < NZ - 1) push(v + SXY);
  }
  return qt;
}

// points on a part: each triangle's corners and edge middles (pulled 1 mm in), centre and a grid about STEP apart,
// each just off the face on both sides
function samples(t) {
  if (t.pts) return t.pts;
  const pts = [], a = new THREE.Vector3(), b = new THREE.Vector3(), n = new THREE.Vector3(), cen = new THREE.Vector3();
  for (const [p0, p1, p2] of t.tris) {
    a.subVectors(p1, p0); b.subVectors(p2, p0); n.crossVectors(a, b); const area = n.length() / 2; if (area < 1e-10) continue; n.normalize();
    cen.copy(p0).add(p1).add(p2).divideScalar(3);
    // both sides: the house's materials are all double sided
    const add = (p) => pts.push(p.x + n.x * EPS, p.y + n.y * EPS, p.z + n.z * EPS, n.x, n.y, n.z, p.x - n.x * EPS, p.y - n.y * EPS, p.z - n.z * EPS, -n.x, -n.y, -n.z);
    add(cen);
    for (const p of [p0, p1, p2, p0.clone().add(p1).multiplyScalar(0.5), p1.clone().add(p2).multiplyScalar(0.5), p2.clone().add(p0).multiplyScalar(0.5)]) { const d = cen.clone().sub(p), L = d.length(); add(L > EPS ? p.clone().addScaledVector(d, EPS / L) : p); }
    const k = Math.min(4000, Math.ceil(Math.sqrt(area / (STEP * STEP))));
    if (k > 1) for (let i = 0; i < k; i++) for (let j = 0; j < k - i; j++) {
      const u = (i + 1 / 3) / k, v = (j + 1 / 3) / k; if (u + v >= 1) continue;
      add(p0.clone().addScaledVector(a, u).addScaledVector(b, v));
    }
  }
  return (t.pts = Float32Array.from(pts));
}
// open air up to 2 voxels away, nearest first: a face within an inch of a closing surface (the side of a siding batten,
// the edge of a tread) sits in voxels marked closed, and the open air beside it can start a voxel further out
const NEAR = [];
for (let dz = -2; dz <= 2; dz++) for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) if (dx || dy || dz) NEAR.push([dx, dy, dz]);
NEAR.sort((a, b) => (a[0] ** 2 + a[1] ** 2 + a[2] ** 2) - (b[0] ** 2 + b[1] ** 2 + b[2] ** 2));
const q = new THREE.Vector3(), WHY = process.argv.includes('--why') ? new RegExp(process.argv[process.argv.indexOf('--why') + 1]) : null;
const ft = (i, P) => `(${(P[i] / F).toFixed(2)}, ${(P[i + 2] / F).toFixed(2)}, ${(P[i + 1] / F).toFixed(2)}) ft`;
function seen(t, c) {
  const P = samples(t), why = WHY && c === ALL && WHY.test(`${t.id} ${t.pi || ''}`) ? (s) => console.log(`  ${t.id} ${t.pi || ''}: ${s}`) : null;
  for (let i = 0; i < P.length; i += 6) {
    const x = vi(P[i], O.x), y = vi(P[i + 1], O.y), z = vi(P[i + 2], O.z);
    if (x < 1 || y < 1 || z < 1 || x >= NX - 1 || y >= NY - 1 || z >= NZ - 1) { if (why) why(`outside the grid at ${ft(i, P)}`); return true; }
    const v = x + NX * (y + NY * z);
    if (reach[v]) { if (why) why(`in open air at ${ft(i, P)}`); return true; }
  }
  // nothing sits in open air: is there a clear line from right in front of a face to open air within two voxels?
  for (let i = 0; i < P.length; i += 6) {
    const x = vi(P[i], O.x), y = vi(P[i + 1], O.y), z = vi(P[i + 2], O.z);
    q.set(P[i], P[i + 1], P[i + 2]);
    if (x < 2 || y < 2 || z < 2 || x >= NX - 2 || y >= NY - 2 || z >= NZ - 2) return true;
    let tries = 0;
    for (const [dx, dy, dz] of NEAR) {
      const u = x + dx + NX * (y + dy + NY * (z + dz));
      if (!reach[u]) continue;
      const ex = O.x + (x + dx + 0.5) * H, ey = O.y + (y + dy + 0.5) * H, ez = O.z + (z + dz + 0.5) * H;
      // only air on this side of the face: a line back through the part itself meets the part first, and that
      // point has samples of its own
      if ((ex - q.x) * P[i + 3] + (ey - q.y) * P[i + 4] + (ez - q.z) * P[i + 5] <= 0) continue;
      if (!blocked(c, q, ex, ey, ez)) { if (why) why(`clear line from ${ft(i, P)}`); return true; }
      if (++tries >= 16) break;
    }
  }
  return false;
}

if (isMainThread && process.argv.includes('--probe')) {        // debugging: --probe x y z (plan ft) prints the voxels along plan y and z there
  const [px, py, pz] = process.argv.slice(process.argv.indexOf('--probe') + 1, process.argv.indexOf('--probe') + 4).map(Number);
  flood(ALL);
  for (const [name, axis] of [['x (east)', 'x'], ['y (south)', 'z'], ['z (up)', 'y']]) {
    let line = '';
    for (let k = -30; k <= 30; k++) {
      const P = new THREE.Vector3(px * F, pz * F, py * F); P[axis] += k * H;
      const v = vi(P.x, O.x) + NX * (vi(P.y, O.y) + NY * vi(P.z, O.z));
      line += reach[v] ? 'o' : solid[v] & (1 << 31) ? '#' : '.';
    }
    console.log(`along ${name}: ${line}   (o open air, # closing surface, . shut in)`);
  }
  if (process.argv.includes('--trace')) {     // and the shortest open path from that point out to a room or the outside
    const dist = new Uint32Array(N), start = vi(px * F, O.x) + NX * (vi(pz * F, O.y) + NY * vi(py * F, O.z));
    const seedSet = new Set(seeds.map((s) => vi(s.x, O.x) + NX * (vi(s.y, O.y) + NY * vi(s.z, O.z))));
    let qh = 0, qt = 0, end = -1; dist[start] = 1; queue[qt++] = start;
    while (qh < qt && end < 0) {
      const v = queue[qh++], x = v % NX, y = ((v - x) / NX) % NY, z = (v - x - NX * y) / SXY;
      if (seedSet.has(v) || x === 0 || y === 0 || z === 0 || x === NX - 1 || y === NY - 1 || z === NZ - 1) { end = v; break; }
      for (const u of [v - 1, v + 1, v - NX, v + NX, v - SXY, v + SXY]) if (!dist[u] && !(solid[u] & (1 << 31))) { dist[u] = dist[v] + 1; queue[qt++] = u; }
    }
    const P = (v) => { const x = v % NX, y = ((v - x) / NX) % NY, z = (v - x - NX * y) / SXY; return `(${((O.x + (x + 0.5) * H) / F).toFixed(2)}, ${((O.z + (z + 0.5) * H) / F).toFixed(2)}, ${((O.y + (y + 0.5) * H) / F).toFixed(2)})`; };
    const path = [];
    for (let v = end; v >= 0 && dist[v] > 1;) { path.push(v); let nx = -1; for (const u of [v - 1, v + 1, v - NX, v + NX, v - SXY, v + SXY]) if (dist[u] === dist[v] - 1) { nx = u; break; } v = nx; }
    path.reverse();
    console.log(`path of ${path.length} voxels; every 6th:`);
    for (let i = 0; i < path.length; i += 6) console.log('  ', P(path[i]));
  }
  process.exit(0);
}

// combinations with the most layers on first: seen with layers c on means seen with any fewer of them; hidden means
// hidden with any more
const order = [...Array(NC).keys()].sort((a, b) => popc(b) - popc(a) || b - a);
function popc(c) { let n = 0; while (c) { n += c & 1; c >>= 1; } return n; }
const mine = targets.filter((t, i) => i % K === ME);
for (const t of mine) { t.vis = 0; t.hid = 0; }
if (!isMainThread) {
  parentPort.on('message', (m) => {
    if (m.c !== undefined) {
      const c = m.c; let h = 0, n = 0;
      for (const t of mine) {
        if ((((t.vis | t.hid) >>> c) & 1)) continue;
        n++;
        if (seen(t, c)) { for (let s = 0; s < NC; s++) if ((s & c) === s) t.vis = (t.vis | (1 << s)) >>> 0; }
        else { h++; for (let s = 0; s < NC; s++) if ((s & c) === c) t.hid = (t.hid | (1 << s)) >>> 0; }
      }
      let open = 0; for (const t of mine) open = (open | ~(t.vis | t.hid)) >>> 0;
      parentPort.postMessage({ h, n, open });
    } else if (m.done) {
      let triAll = 0; const res = [];
      for (const t of mine) { triAll += t.tris.length; if (t.hid) res.push({ kind: t.kind, id: t.id, pi: t.pi, ti: t.ti, nt: t.nt, hid: t.hid, n: t.tris.length, name: t.name }); }
      parentPort.postMessage({ triAll, res }); process.exit(0);
    }
  });
} else {
  const workers = [...Array(K).keys()].map((k) => new Worker(new URL(import.meta.url), { argv: process.argv.slice(2), workerData: { k, K, solid: solid.buffer, reach: reach.buffer } }));
  const waiting = new Map();
  for (const w of workers) { w.on('message', (m) => waiting.get(w)(m)); w.on('error', (e) => { console.error(e); process.exit(1); }); }
  const ask = (msg) => Promise.all(workers.map((w) => new Promise((res) => { waiting.set(w, res); w.postMessage(msg); })));
  let open = 0xffffffff;
  for (const c of order) {
    if (!((open >>> c) & 1)) continue;
    const n = flood(c);
    const r = await ask({ c });
    open = r.reduce((o, x) => (o | x.open) >>> 0, 0);
    lap(`layers ${c.toString(2).padStart(5, '0')} (openings finish roof sip drywall): ${(n / 1e6).toFixed(1)} M voxels of open air, ${r.reduce((a, x) => a + x.h, 0)} of ${r.reduce((a, x) => a + x.n, 0)} undecided hidden`);
  }
  const done = await ask({ done: true });
  var results = done.flatMap((d) => d.res), TRI_ALL = done.reduce((a, d) => a + d.triAll, 0);
}
if (!isMainThread) await new Promise(() => {});      // a worker lives on its messages

// ---------------------------------------------------------------- write
const out = { note: 'written by tools/conceal.mjs; parts shut inside other layers, per combination of layers (see there)', house: fingerprint(houseText), equipment: fingerprint(equipText), bits: ['drywall', 'extwalls', 'roof', 'finish', 'openings'], res_in: H / IN, parts: {}, items: {} };
let tri = 0, items = 0;
const triAll = TRI_ALL, pieces = new Map();
for (const t of results) {
  if ((t.hid >>> ALL) & 1) tri += t.n;
  if (t.kind === 'p') { const k = t.id + '\n' + t.pi; if (!pieces.has(k)) pieces.set(k, new Array(t.nt).fill(0)); pieces.get(k)[t.ti] = t.hid; }
  else if (t.hid) { out.items[t.id] = t.hid; if ((t.hid >>> ALL) & 1) items++; }
}
for (const [k, masks] of pieces) {
  if (!masks.some((m) => m)) continue;
  const [id, pi] = k.split('\n');
  (out.parts[id] ||= {})[pi] = masks.every((m) => m === masks[0]) ? masks[0] : masks;
}
const nh = Object.values(out.parts).reduce((n, o) => n + Object.keys(o).length, 0) + items;
fs.writeFileSync('site/models/conceal.json', JSON.stringify(out));
lap(`hidden with every layer on: ${tri} of ${triAll} triangles (${nh} pieces and things hide in some combination); wrote site/models/conceal.json`);
if (process.argv.includes('--report')) {
  const by = new Map();
  for (const t of results) if ((t.hid >>> ALL) & 1) { const k = (t.kind === 'p' ? t.id.replace(/[._]\d+$/, '') + ' | ' + t.name : t.id); by.set(k, (by.get(k) || 0) + t.n); }
  console.log('hidden triangles with every layer on, by record and material:');
  for (const [k, v] of [...by].sort((a, b) => b[1] - a[1]).slice(0, 60)) console.log(String(v).padStart(7), k);
}
