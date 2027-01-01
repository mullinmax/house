// The house itself (slab, walls, roof, windows, doors, cabinets, trim, loft, garage, porch) for the walkthrough.
// Built here in three.js from site/models/house.json, which model/make_house.py writes from model/config.toml.
// Every record has an id and an info card: static shapes are merged into one mesh per layer and material, and each
// mesh keeps a list of which triangles belong to which record, so a click can still tell them apart.
// Plan feet: x east, y south from the outside NW slab corner, z up from the slab. Three.js: (x, z, y) * 0.3048.
import * as THREE from 'three';

const F = 0.3048;
const V = (x, y, z) => new THREE.Vector3(x * F, z * F, y * F);

// ---------------------------------------------------------------- materials
const KIND_LABEL = {
  wall: 'Wall', window: 'Window', door: 'Door', cabinet: 'Kitchen cabinet', roof: 'Roof', ceiling: 'Ceiling', floor: 'Floor', slab: 'Slab',
  trim: 'Trim', fixture: 'Fixture', gutter: 'Roof drainage', stair: 'Stair', railing: 'Railing', appliance: 'Appliance', structure: 'Structure', furniture: 'Furniture',
};

function slabCanvas(m) {
  // stained concrete: clouded stain plus the saw cuts, drawn to plan scale (flipY off: canvas row 0 is plan y 0)
  const [W, D] = m.size, px = 2048, py = Math.round(px * D / W);
  const cv = document.createElement('canvas'); cv.width = px; cv.height = py;
  const g = cv.getContext('2d');
  g.fillStyle = m.color; g.fillRect(0, 0, px, py);
  const srgb = (h) => new THREE.Color(h).convertLinearToSRGB(), cut = srgb(m.cut_color || '#190C08');
  const cuts = () => {
    // saw cuts: both diagonals of a square grid with a point at cut_origin
    const s = m.cut_spacing, [ox, oy] = m.cut_origin, k = px / W;
    g.strokeStyle = `rgba(${Math.round(cut.r * 255)},${Math.round(cut.g * 255)},${Math.round(cut.b * 255)},0.55)`; g.lineWidth = Math.max(1, 0.012 * k);
    const L = W + D, step = s * Math.SQRT2;            // diamonds: lines at 45 degrees through points spaced s*sqrt2 apart
    g.beginPath();
    for (let t = -Math.ceil(L / step) - 1; t <= Math.ceil(L / step) + 1; t++) {
      const c = ox + oy + t * step;                     // x + y = c
      g.moveTo((c - 0) * k, 0); g.lineTo((c - D) * k, D * k);
      const d = ox - oy + t * step;                     // x - y = d
      g.moveTo(d * k, 0); g.lineTo((d + D) * k, D * k);
    }
    if (m.cut_pattern !== 'diamond') { g.beginPath(); for (let x = ox % s; x < W; x += s) { g.moveTo(x * k, 0); g.lineTo(x * k, D * k); } for (let y = oy % s; y < D; y += s) { g.moveTo(0, y * k); g.lineTo(W * k, y * k); } }
    g.stroke();
  };
  cuts();
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.anisotropy = 8;
  t.repeat.set(1 / (W * F), 1 / (D * F));
  // how much stain each spot took (tools/make_stained_concrete.py), coloured from pooled dark through the stain's own
  // colour to thin and light
  new THREE.ImageLoader().load(`models/textures/${m.stain_map}`, (img) => {
    g.drawImage(img, 0, 0, px, py);
    const px4 = g.getImageData(0, 0, px, py), a = px4.data, lut = new Uint8Array(768);
    const lo = srgb(m.color2), mid = srgb(m.color), hi = srgb(m.color3);
    for (let i = 0; i < 256; i++) {
      const c = i < 128 ? lo.clone().lerp(mid, i / 128) : mid.clone().lerp(hi, (i - 128) / 127);
      lut[i * 3] = c.r * 255; lut[i * 3 + 1] = c.g * 255; lut[i * 3 + 2] = c.b * 255;
    }
    for (let i = 0; i < a.length; i += 4) { const k = a[i] * 3; a[i] = lut[k]; a[i + 1] = lut[k + 1]; a[i + 2] = lut[k + 2]; }
    g.putImageData(px4, 0, 0); cuts(); t.needsUpdate = true;
  });
  return t;
}

// brick pavers: a 90 degree herringbone (the default) or running bond, drawn in metres so the face UVs (metres) tile it.
// One canvas holds 4 x 4 pattern repeats with every brick a slightly different clay colour.
function brickCanvas(m) {
  const [L, W] = m.brick, per = 2 * L, reps = 4, S = per * reps;          // herringbone repeats every 2 brick lengths (L = 2W)
  const px = 1024, k = px / S, joint = Math.max(1, 0.012 * k);
  const cv = document.createElement('canvas'); cv.width = cv.height = px;
  const g = cv.getContext('2d');
  g.fillStyle = '#6b6156'; g.fillRect(0, 0, px, px);                     // sand in the joints
  let seed = 11; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const base = new THREE.Color(m.color);
  const brick = (x, y, w, h) => {
    const c = base.clone().offsetHSL((rnd() - 0.5) * 0.02, (rnd() - 0.5) * 0.12, (rnd() - 0.5) * 0.12);
    g.fillStyle = `#${c.getHexString()}`;
    for (const ox of [-px, 0, px]) for (const oy of [-px, 0, px])         // wrap round the edges so the canvas tiles
      g.fillRect(x * k + ox + joint / 2, y * k + oy + joint / 2, w * k - joint, h * k - joint);
  };
  const n = Math.round(S / W);
  if (m.pattern === 'herringbone') {
    // cells of W: H_k covers x [k, k+2], y [k, k+1]; V_k covers x [k, k+1], y [k+1, k+3]; the strip repeats every 4 cells down
    for (let s = -n; s < 2 * n; s += 4) for (let c = -n; c < 2 * n; c++) {
      const x = c * W, y = (c + s) * W;
      if (x > S + L || y > S + L || x < -L - W || y < -L - W) continue;
      brick(x, y, L, W); brick(x, y + W, W, L);
    }
  } else {
    for (let r = 0; r < n; r++) for (let c = -1; c < S / L + 1; c++) brick(c * L + (r % 2) * L / 2, r * W, L, W);
  }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8;
  t.repeat.set(1 / (S * F), 1 / (S * F));                                 // UVs are metres
  return t;
}

const texCache = {};
function tex(file, srgb, tile) {
  const key = `${file}|${tile}`;
  if (texCache[key]) return texCache[key];
  const t = new THREE.TextureLoader().load(`models/textures/${file}`);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4;
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.repeat.set(1 / tile, 1 / tile);                         // UVs are in metres, tile is metres per repeat
  return (texCache[key] = t);
}

function makeMaterials(defs) {
  const out = {};
  for (const [name, d] of Object.entries(defs)) {
    const p = { color: new THREE.Color(d.color), roughness: d.rough ?? 0.5, metalness: d.metal ?? 0, side: THREE.DoubleSide };
    if (d.opacity !== undefined && d.opacity < 1) Object.assign(p, { transparent: true, opacity: d.opacity, depthWrite: false });
    if (d.canvas === 'slab') { p.map = slabCanvas(d); p.color = new THREE.Color(0xffffff); }   // the canvas already holds the stain colour
    else if (d.canvas === 'brick') { p.map = brickCanvas(d); p.color = new THREE.Color(0xffffff); }
    else if (d.map) p.map = tex(d.map, true, d.tile || 1);
    if (d.rough_map) p.roughnessMap = tex(d.rough_map, false, d.tile || 1);
    if (d.normal) { p.normalMap = tex(d.normal, false, d.tile || 1); p.normalScale = new THREE.Vector2(d.normal_scale ?? 1, d.normal_scale ?? 1); }
    const m = new THREE.MeshStandardMaterial(p);
    m.name = name; m.userData.grain = d.grain || '';
    out[name] = m;
  }
  return out;
}

// ---------------------------------------------------------------- geometry sink
// One bucket per (group, material). Triangles are pushed in metres, flat shaded, with UVs in metres projected on the
// face's dominant plane; wood grain (the texture's v) runs along the piece's longest side.
class Bucket {
  constructor(mat) { this.mat = mat; this.pos = []; this.nor = []; this.uv = []; this.starts = []; this.recs = []; this.tris = 0; }
  mark(ri) { if (this.recs[this.recs.length - 1] !== ri) { this.starts.push(this.tris); this.recs.push(ri); } }
}
const _e1 = new THREE.Vector3(), _e2 = new THREE.Vector3(), _n = new THREE.Vector3();
function tri(bk, a, b, c, long) {
  _e1.subVectors(b, a); _e2.subVectors(c, a); _n.crossVectors(_e1, _e2);
  const len = _n.length(); if (len < 1e-12) return;
  _n.divideScalar(len);
  const ax = Math.abs(_n.x), ay = Math.abs(_n.y), az = Math.abs(_n.z);
  let uA, vA;                                          // axes (0 x, 1 y, 2 z) for u and v
  if (ay >= ax && ay >= az) { uA = 0; vA = 2; } else if (ax >= az) { uA = 2; vA = 1; } else { uA = 0; vA = 1; }
  if (long !== undefined && long !== vA && long === uA) { const t = uA; uA = vA; vA = t; }
  for (const p of [a, b, c]) {
    bk.pos.push(p.x, p.y, p.z); bk.nor.push(_n.x, _n.y, _n.z);
    bk.uv.push(p.getComponent(uA), p.getComponent(vA));
  }
  bk.tris++;
}
const HEX_FACES = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]];
function longAxis(pts) {
  const bb = new THREE.Box3().setFromPoints(pts), s = bb.getSize(new THREE.Vector3());
  return s.x >= s.y && s.x >= s.z ? 0 : s.y >= s.z ? 1 : 2;
}
// six sided solid: faces turned outward from the centroid, so corner order does not matter
function hexa(get, pts, mats, grainOf) {
  const c = new THREE.Vector3(); for (const p of pts) c.add(p); c.divideScalar(8);
  const long = longAxis(pts);
  HEX_FACES.forEach((f, i) => {
    if (mats[i] === null) return;            // a face left out: a wall end buried in the piece it butts into
    const bk = get(mats[i]);
    const q = f.map((k) => pts[k]);
    const fc = new THREE.Vector3(); for (const p of q) fc.add(p); fc.divideScalar(4);
    _e1.subVectors(q[1], q[0]); _e2.subVectors(q[2], q[0]); _n.crossVectors(_e1, _e2);
    if (_n.lengthSq() < 1e-14) { _e1.subVectors(q[2], q[0]); _e2.subVectors(q[3], q[0]); _n.crossVectors(_e1, _e2); }
    const flip = _n.dot(fc.sub(c)) < 0;
    const lg = grainOf(mats[i]) === 'vertical' ? 1 : grainOf(mats[i]) === 'long' ? long : undefined;
    if (flip) { tri(bk, q[0], q[2], q[1], lg); tri(bk, q[0], q[3], q[2], lg); }
    else { tri(bk, q[0], q[1], q[2], lg); tri(bk, q[0], q[2], q[3], lg); }
  });
}
function boxPts(x0, x1, y0, y1, z0, z1) {
  return [V(x0, y0, z0), V(x1, y0, z0), V(x1, y1, z0), V(x0, y1, z0), V(x0, y0, z1), V(x1, y0, z1), V(x1, y1, z1), V(x0, y1, z1)];
}
// wall panel with openings: split into vertical strips at every hole edge and top vertex, solid between the holes
function panel(get, mat, fr, v0, v1, zbot, top, holes, grainOf) {
  const [ox, oy, ux, uy, vx, vy] = fr;
  const P = (u, v, z) => V(ox + u * ux + v * vx, oy + u * uy + v * vy, z);
  const uLo = Math.min(...top.map((s) => s[0])), uHi = Math.max(...top.map((s) => s[2]));
  const cuts = new Set([uLo, uHi]);
  for (const s of top) { cuts.add(s[0]); cuts.add(s[2]); }
  for (const h of holes) { if (h[0] > uLo && h[0] < uHi) cuts.add(h[0]); if (h[1] > uLo && h[1] < uHi) cuts.add(h[1]); }
  const us = [...cuts].sort((a, b) => a - b);
  for (let i = 0; i < us.length - 1; i++) {
    const ua = us[i], ub = us[i + 1];
    if (ub - ua < 1e-4) continue;
    const um = (ua + ub) / 2;
    const seg = top.find((s) => s[0] <= um && um <= s[2]);
    if (!seg) continue;
    const zAt = (u) => seg[1] + (seg[3] - seg[1]) * (u - seg[0]) / ((seg[2] - seg[0]) || 1);
    const zta = zAt(ua), ztb = zAt(ub);
    // a hole's optional 5th value is its head at h[1]: the head then slopes from h[3] at h[0] (transoms under the roof)
    const hTop = (h, u) => (h.length > 4 ? h[3] + (h[4] - h[3]) * (u - h[0]) / ((h[1] - h[0]) || 1) : h[3]);
    const hs = holes.filter((h) => h[0] < um && h[1] > um).map((h) => [Math.max(h[2], zbot), hTop(h, ua), hTop(h, ub)]).sort((a, b) => a[0] - b[0]);
    let ca = zbot, cb = zbot;
    const piece = (za0, zb0, za1, zb1) => hexa(get, [P(ua, v0, za0), P(ub, v0, zb0), P(ub, v1, zb0), P(ua, v1, za0),
      P(ua, v0, za1), P(ub, v0, zb1), P(ub, v1, zb1), P(ua, v1, za1)], Array(6).fill(mat), grainOf);
    for (const [h0, ta, tb] of hs) {
      if (h0 > Math.max(ca, cb) + 1e-4) piece(ca, cb, Math.min(h0, zta), Math.min(h0, ztb));
      ca = Math.max(ca, ta); cb = Math.max(cb, tb);
    }
    // compare each end on its own: a sloped head can sit higher than the wall top at the strip's other end (loft W40-40*)
    if (ca < zta - 1e-4 && cb < ztb - 1e-4) piece(ca, cb, zta, ztb);
  }
}
function polygon(get, mat, pts) {
  const bk = get(mat), q = pts.map((p) => V(...p));
  for (let i = 1; i < q.length - 1; i++) { tri(bk, q[0], q[i], q[i + 1]); tri(bk, q[0], q[i + 1], q[i]); }
}
function cylinder(get, mat, cx, cy, z0, z1, r0, r1, seg = 20) {
  const bk = get(mat), b = [], t = [];
  for (let i = 0; i < seg; i++) {
    const a = (i / seg) * Math.PI * 2;
    b.push(V(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0, z0)); t.push(V(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1, z1));
  }
  const cb = V(cx, cy, z0), ct = V(cx, cy, z1);
  for (let i = 0; i < seg; i++) {
    const j = (i + 1) % seg;
    tri(bk, b[i], t[i], t[j]); tri(bk, b[i], t[j], b[j]);
    tri(bk, cb, b[i], b[j]); tri(bk, ct, t[j], t[i]);            // caps wound to face out (down, up), like the sides
  }
}
// a flat polygon pushed along a vector: one closed solid (caps triangulated, so a plate or a bracket is not a pile of fan slabs
// whose shared faces and seams draw as lines, the owner 11/27/2026). smooth = 1 shades the sides round (a pipe, a bolt head):
// a vertex normal is the mean of its two sides' normals where they meet at under 40 degrees.
const _sn = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
function triN(bk, a, b, c, ns, long) {
  _e1.subVectors(b, a); _e2.subVectors(c, a); _n.crossVectors(_e1, _e2);
  const len = _n.length(); if (len < 1e-12) return;
  _n.divideScalar(len);
  const ax = Math.abs(_n.x), ay = Math.abs(_n.y), az = Math.abs(_n.z);
  let uA, vA;
  if (ay >= ax && ay >= az) { uA = 0; vA = 2; } else if (ax >= az) { uA = 2; vA = 1; } else { uA = 0; vA = 1; }
  if (long !== undefined && long !== vA && long === uA) { const t = uA; uA = vA; vA = t; }
  [a, b, c].forEach((p, k) => {
    bk.pos.push(p.x, p.y, p.z); bk.nor.push(ns[k].x, ns[k].y, ns[k].z);
    bk.uv.push(p.getComponent(uA), p.getComponent(vA));
  });
  bk.tris++;
}
function prism(get, mat, flat, d, smooth, grainOf) {
  const bk = get(mat), D = V(...d), P = [];
  for (let i = 0; i + 2 < flat.length; i += 3) P.push(V(flat[i], flat[i + 1], flat[i + 2]));
  const n = P.length; if (n < 3) return;
  const Q = P.map((p) => p.clone().add(D));
  const N = new THREE.Vector3();                         // Newell normal: the ring runs counterclockwise about it
  for (let i = 0; i < n; i++) { const a = P[i], b = P[(i + 1) % n]; N.x += (a.y - b.y) * (a.z + b.z); N.y += (a.z - b.z) * (a.x + b.x); N.z += (a.x - b.x) * (a.y + b.y); }
  if (N.lengthSq() < 1e-20) return;
  N.normalize();
  const lg = grainOf(mat) === 'vertical' ? 1 : grainOf(mat) === 'long' ? longAxis(P.concat(Q)) : undefined;
  const t1 = (Math.abs(N.x) < 0.9 ? V(1, 0, 0) : V(0, 1, 0)).cross(N).normalize(), t2 = N.clone().cross(t1);
  const tris = THREE.ShapeUtils.triangulateShape(P.map((p) => new THREE.Vector2(p.dot(t1), p.dot(t2))), []);
  const up = D.dot(N) >= 0 ? 1 : -1;                     // the top cap (at Q) faces +N when d runs along +N
  const nb = N.clone().multiplyScalar(-up), nt = N.clone().multiplyScalar(up);
  const cap = (R, want, ccw) => {
    for (const [i, j, k] of tris) {
      const [a, b, c] = ccw ? [R[i], R[j], R[k]] : [R[i], R[k], R[j]];
      _e1.subVectors(b, a); _e2.subVectors(c, a);
      if (_e1.cross(_e2).dot(want) < 0) triN(bk, a, c, b, [want, want, want], lg); else triN(bk, a, b, c, [want, want, want], lg);
    }
  };
  cap(P, nb, true); cap(Q, nt, true);
  const fn = [];                                         // each side's outward normal
  for (let i = 0; i < n; i++) {
    const a = P[i], b = P[(i + 1) % n];
    const o = b.clone().sub(a).cross(N);                 // in plane, outward for a counterclockwise ring
    const f = b.clone().sub(a).cross(D); if (f.dot(o) < 0) f.negate();
    fn.push(f.lengthSq() > 1e-20 ? f.normalize() : o.normalize());
  }
  const vn = (i, side) => {                              // normal at ring vertex i for side `side` (i - 1 or i)
    if (!smooth) return fn[side];
    const pv = fn[(i - 1 + n) % n], nx = fn[i % n];
    return pv.dot(nx) > Math.cos(Math.PI * 40 / 180) ? pv.clone().add(nx).normalize() : fn[side];
  };
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n, a = P[i], b = P[j], c = Q[j], q = Q[i];
    const na = vn(i, i), nbv = vn(j, i);
    _e1.subVectors(b, a); _e2.subVectors(c, a); _n.crossVectors(_e1, _e2);
    if (_n.dot(fn[i]) >= 0) { triN(bk, a, b, c, [na, nbv, nbv], lg); triN(bk, a, c, q, [na, nbv, na], lg); }
    else { triN(bk, a, c, b, [na, nbv, nbv], lg); triN(bk, a, q, c, [na, na, nbv], lg); }
  }
}
// A panel screw (SIP screws layer, owner 12/10/2026): ['s', x, y, z, nx, ny, nz, tx, ty, tz, shank length, washer r, head r]
// (plan ft, n = unit outward normal, t = a unit tangent in the face). A silver washer, a black head on it and a shank running
// back through the panel into the framing, as three small prisms.
function screw(get, s, grainOf) {
  // plan ft throughout: prism() takes plan coordinates, like every other shape
  const c = [s[1], s[2], s[3]], n = [s[4], s[5], s[6]], t1 = [s[7], s[8], s[9]];
  const t2 = [n[1] * t1[2] - n[2] * t1[1], n[2] * t1[0] - n[0] * t1[2], n[0] * t1[1] - n[1] * t1[0]];
  const ring = (o, r, k, a0 = 0) => { const f = []; for (let i = 0; i < k; i++) { const a = a0 + (i / k) * Math.PI * 2, ca = Math.cos(a), sa = Math.sin(a); for (let j = 0; j < 3; j++) f.push(o[j] + r * (ca * t1[j] + sa * t2[j])); } return f; };
  const WT = 0.006, HT = 0.012, SH = 0.0075 * 1.414, at = (o, d) => o.map((v, j) => v + n[j] * d), along = (d) => n.map((v) => v * d);
  prism(get, 'Screw Washer', ring(c, s[11], 12), along(WT), 1, grainOf);
  prism(get, 'Screw Head', ring(at(c, WT), s[12], 6), along(HT), 0, grainOf);
  prism(get, 'Screw Head', ring(c, SH, 4, Math.PI / 4), along(-s[10]), 0, grainOf);
}
// A round tube along a path with its own radius at every point (a cabinet pull): ['t', material, [x, y, z, r, ...], [bx, by, bz], sides]
// (plan ft). b = the unit normal of the plane the path lies in. Shaded smooth; the ends are open, so they belong against a surface.
function tube(get, mat, flat, b, seg) {
  const bk = get(mat), B = V(...b).normalize(), C = [], R = [];   // V scales feet to metres: left at 0.3048 long, B squashed every tube to a third of its width
  for (let i = 0; i + 3 < flat.length; i += 4) { C.push(V(flat[i], flat[i + 1], flat[i + 2])); R.push(flat[i + 3] * F); }
  const n = C.length, P = [], N = [];
  for (let i = 0; i < n; i++) {
    const a = Math.max(0, i - 1), c = Math.min(n - 1, i + 1), T = C[c].clone().sub(C[a]), len = T.length(); T.divideScalar(len);
    const S = B.clone().cross(T).normalize(), k = (R[c] - R[a]) / len, p = [], q = [];
    for (let j = 0; j < seg; j++) {
      const t = (j / seg) * Math.PI * 2, d = S.clone().multiplyScalar(Math.cos(t)).addScaledVector(B, Math.sin(t));
      p.push(C[i].clone().addScaledVector(d, R[i])); q.push(d.addScaledVector(T, -k).normalize());
    }
    P.push(p); N.push(q);
  }
  const put = (a, b2, c, na, nb, nc) => {
    _e1.subVectors(b2, a); _e2.subVectors(c, a);
    if (_e1.cross(_e2).dot(_n.copy(na).add(nb).add(nc)) >= 0) triN(bk, a, b2, c, [na, nb, nc]); else triN(bk, a, c, b2, [na, nc, nb]);
  };
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < seg; j++) {
    const k = (j + 1) % seg;
    put(P[i][j], P[i + 1][j], P[i + 1][k], N[i][j], N[i + 1][j], N[i + 1][k]); put(P[i][j], P[i + 1][k], P[i][k], N[i][j], N[i + 1][k], N[i][k]);
  }
}
function shape(get, s, grainOf) {
  switch (s[0]) {
    case 'b': hexa(get, boxPts(...s.slice(2, 8)), Array(6).fill(s[1]), grainOf); break;
    case 'x': {
      const a = s[2], pts = []; for (let i = 0; i < 8; i++) pts.push(V(a[i * 3], a[i * 3 + 1], a[i * 3 + 2]));
      hexa(get, pts, s[3] || Array(6).fill(s[1]), grainOf); break;
    }
    case 'w': panel(get, s[1], s[2], s[3], s[4], s[5], s[6], s[7], grainOf); break;
    case 'q': polygon(get, s[1], s[2]); break;
    case 'c': cylinder(get, s[1], ...s.slice(2, 8)); break;
    case 'p': prism(get, s[1], s[2], s[3], s[4], grainOf); break;
    case 's': screw(get, s, grainOf); break;
    case 't': tube(get, s[1], s[2], s[3], s[4]); break;
    default: if (!shape.warned) { shape.warned = true; console.warn(`house.json has a shape kind this house.js does not know (${s[0]}): reload without the cache`); }
  }
}

function bucketMesh(bk, name) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(bk.pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(bk.nor, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(bk.uv, 2));
  g.computeBoundingBox(); g.computeBoundingSphere();
  const m = new THREE.Mesh(g, bk.mat);
  m.name = name;
  m.userData.house = true;
  m.userData.ranges = Int32Array.from(bk.starts);
  m.userData.rangeRecs = bk.recs.slice();
  return m;
}

// ---------------------------------------------------------------- view layers
// Which Layers checkbox a record answers to, so the finishes can come off and leave the framing (owner, 11/20/2026).
// '' = always shown (slab, floors, loft ladder and railing).
// Drywall is its own layer wherever it hangs: the room side of the SIP and clerestory walls, the ceilings and the range
// hood's drywall box all go off with the Drywall layer, whatever record they belong to (owner, 11/27/2026: the
// clerestory wall's drywall stayed up around the barn doors). tools/layer_check.mjs fails a PR if any slips out.
export const DRYWALL_MATS = new Set(['Drywall', 'Hood Plaster']);
// painted walls ([room_paint] in config.toml, e.g. the guest bath's sage) are drywall too: "Wall Paint <room>"
DRYWALL_MATS.has = function (m) { return Set.prototype.has.call(this, m) || /^Wall Paint /.test(m || ''); };
export const partToggle = (m, tog) => (DRYWALL_MATS.has(m) ? 'drywall' : tog);

// Covering surfaces draw before everything else, so the depth test throws away what lies behind them (studs, foam,
// pipes, the far side of a wall) before it is lit. Measured on a GTX 1070 at 1080p (12/10/2026): indoor frames 15 to
// 23% faster. Only draw order changes, never what is seen.
export const COVER_MATS = new Set(['Drywall', 'Hood Plaster', 'Siding', 'Standing Seam', 'Roof Liner', 'Tile Wall', 'Attic Deck']);
COVER_MATS.has = function (m) { return Set.prototype.has.call(this, m) || /^Wall Paint /.test(m || ''); };

// A fingerprint of a model file's text: conceal.json names the house.json and equipment.json it was worked out from,
// and is ignored if either has changed since (FNV-1a, 32 bit).
export function fingerprint(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  return (h >>> 0).toString(16).padStart(8, '0');
}

export function toggleOf(r) {
  if (r.tog) return r.tog;
  if (r.layer === 'framing') return 'framing';
  if (r.kind === 'wall') return r.layer === 'shell' ? 'extwalls' : 'drywall';
  if (r.kind === 'door' || r.kind === 'window') return 'openings';
  if (r.kind === 'fixture' && r.layer === 'shell') return 'extwalls';     // wall lights, outlets and hose bibs on the siding
  if (r.kind === 'structure') return 'framing';
  if (['floor', 'stair', 'railing'].includes(r.kind)) return 'finish';    // attic deck, loft floor, ladder and railing: not built yet
  if (['cabinet', 'trim', 'fixture', 'appliance'].includes(r.kind) && r.layer !== 'shell' && r.layer !== 'roof') return 'finish';
  return '';
}

// ---------------------------------------------------------------- build
// skip: placeholder appliances to leave out (the equipment layer has the real ones).
// Returns { root, byId }: root holds the meshes, moving parts (glTF style "operable" pivots) and Spawn_<Room> nodes.
// conceal: site/models/conceal.json (tools/conceal.mjs), what is shut inside other layers, by record id, then
// "<part index>|<material>": one mask for the whole piece or one per triangle. A mask's bit c is set when the layer
// combination c hides it. Hidden triangles go in meshes of their own with userData.conceal = mask (app.js leaves
// them undrawn while that combination is on).
// split: one mesh per record part, with userData.part = [record id, part index] (tools/conceal.mjs works part by part).
export function buildHouse(data, { skip = new Set(), conceal = null, split = false } = {}) {
  const mats = makeMaterials(data.materials);
  const grainOf = (m) => (mats[m] && mats[m].userData.grain) || '';
  const root = new THREE.Group(); root.name = 'house';
  const recs = [], byId = {};
  const LAYER_NAME = { roof: 'Roof', ceiling: 'ceiling', shell: 'House shell', interior: 'House interior', furniture: 'House furniture' };
  const buckets = new Map();
  let ri = -1;
  const getter = (group, tog, hide = 0, part = null) => (m) => {
    const t = partToggle(m, tog), key = `${group}|${t}|${m}|${hide}|${part ? part.join(':') : ''}`;
    let bk = buckets.get(key);
    if (!bk) { bk = new Bucket(mats[m] || mats.Drywall); bk.group = group; bk.tog = t; bk.hide = hide; bk.part = part; buckets.set(key, bk); }
    bk.mark(ri);
    return bk;
  };
  const opBuckets = [];
  for (const r of data.records) {
    if (r.placeholder_for && skip.has(r.placeholder_for)) continue;
    ri = recs.length;
    const rec = { ...r, category: KIND_LABEL[r.kind] || r.kind, box: new THREE.Box3() };
    delete rec.parts; delete rec.ops;
    recs.push(rec); byId[r.id] = rec;
    const tog = toggleOf(r);
    const hid = conceal && conceal.parts && conceal.parts[r.id], get = getter(r.layer, tog);
    (r.parts || []).forEach((s, pi) => {
      if (!hid && !split) { shape(get, s, grainOf); return; }
      // built on the side, then dealt out triangle by triangle: a SIP panel's broad faces hide behind the siding and
      // drywall while its edges in a window opening show
      const tmp = new Map();
      shape((m) => { let b = tmp.get(m); if (!b) tmp.set(m, b = new Bucket(null)); return b; }, s, grainOf);
      for (const [m, b] of tmp) {
        const h = hid && hid[`${pi}|${m}`];
        for (let t = 0; t < b.tris; t++) {
          const d = getter(r.layer, tog, (Array.isArray(h) ? h[t] : h) || 0, split ? [r.id, pi] : null)(m);
          for (let k = t * 9; k < t * 9 + 9; k++) { d.pos.push(b.pos[k]); d.nor.push(b.nor[k]); }
          for (let k = t * 6; k < t * 6 + 6; k++) d.uv.push(b.uv[k]);
          d.tris++;
        }
      }
    });
    for (const o of r.ops || []) {
      const local = new Map();
      const getL = (m) => { let bk = local.get(m); if (!bk) { bk = new Bucket(mats[m] || mats.Drywall); local.set(m, bk); } bk.mark(ri); return bk; };
      for (const s of o.parts) shape(getL, s, grainOf);
      opBuckets.push({ o, r, local, ri });
    }
  }
  for (const bk of buckets.values()) {
    if (!bk.tris) continue;
    const m = bucketMesh(bk, `${LAYER_NAME[bk.group] || 'House'} ${bk.mat.name}`);
    m.userData.layer = bk.group;
    if (bk.tog) m.userData.tog = bk.tog;
    if (bk.hide) m.userData.conceal = bk.hide;
    if (bk.part) m.userData.part = bk.part;
    if (COVER_MATS.has(bk.mat.name)) m.renderOrder = -1;
    root.add(m);
  }
  // moving parts: a pivot node carrying the same extras the Blender export wrote (slide in Blender metres, Z up)
  for (const { o, r, local, ri: k } of opBuckets) {
    const piv = new THREE.Group(); piv.name = o.id;
    piv.position.copy(V(...o.pivot));
    const u = { operable: o.type };
    if (o.angle !== undefined) { u.open_angle = o.angle; u.axis = 'z'; }
    if (o.slide) u.slide = [o.slide[0] * F, -o.slide[1] * F, o.slide[2] * F];
    if (o.type === 'overhead') { u.door_h = o.height * F; u.inward = [o.inward[0], 0, o.inward[1]]; }
    Object.assign(piv.userData, u);
    for (const bk of local.values()) {
      if (!bk.tris) continue;
      const m = bucketMesh(bk, `${r.name} ${bk.mat.name}`);
      m.geometry.translate(-piv.position.x, -piv.position.y, -piv.position.z);
      m.userData.equipId = r.id; m.userData.layer = r.layer;
      const tg = partToggle(bk.mat.name, toggleOf(r)); if (tg) m.userData.tog = tg;
      piv.add(m);
    }
    root.add(piv);
  }
  // record bounds for the selection box and "go to"
  root.updateMatrixWorld(true);
  const p = new THREE.Vector3();
  root.traverse((m) => {
    if (!m.isMesh) return;
    const P = m.geometry.attributes.position, st = m.userData.ranges, rr = m.userData.rangeRecs;
    for (let s = 0; s < st.length; s++) {
      const box = recs[rr[s]].box, t0 = st[s], t1 = s + 1 < st.length ? st[s + 1] : P.count / 3;
      for (let v = t0 * 3; v < t1 * 3; v++) box.expandByPoint(p.fromBufferAttribute(P, v).applyMatrix4(m.matrixWorld));
    }
  });
  for (const [name, s] of Object.entries(data.spawns || {})) {
    const e = new THREE.Object3D(); e.name = `Spawn_${name}`;
    e.position.copy(V(s.pos[0], s.pos[1], s.pos[2]));
    e.userData.look = [s.look[0] * F, -s.look[1] * F, s.look[2] * F];      // Blender world point, as the viewer expects
    root.add(e);
  }
  return { root, byId, recs, materials: mats };
}

// Which record a ray hit: meshes merged from many records keep sorted triangle starts.
export function houseRecordAt(hit, house) {
  const u = hit.object.userData;
  if (!u.house || !house) return null;
  if (u.equipId) return house.byId[u.equipId] || null;
  const st = u.ranges; if (!st || hit.faceIndex === undefined || hit.faceIndex === null) return null;
  let lo = 0, hi = st.length - 1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (st[mid] <= hit.faceIndex) lo = mid; else hi = mid - 1; }
  return house.recs[u.rangeRecs[lo]] || null;
}
