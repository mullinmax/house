// Visible cable check: node tools/wire_visible.mjs  (from the repo root, after model/build.py)
// Every planned power and ethernet cable belongs inside the walls, the floor trusses, the ceilings' roof depth or under the
// ground. This builds the house with site/house.js and the fixtures and ducts with site/equipment.js, walks every cable in short steps and looks at
// each step from a grid of points in the rooms, the attic, the breezeway, the garage and the yard. A step with a clear line of
// sight shows. A cable that goes through a cabinet drawer, an appliance or a register counts too. Cables that are open on purpose are listed in OPEN. Exit 1 if anything else shows.
//   --all   also list the ones open on purpose
import { register } from 'node:module';
register('./three_hooks.mjs', import.meta.url);
const fs = await import('node:fs');
const THREE = await import('three');
const { computeBoundsTree, acceleratedRaycast } = await import('three-mesh-bvh');
THREE.BufferGeometry.prototype.computeBoundsTree = computeBoundsTree;
THREE.Mesh.prototype.raycast = acceleratedRaycast;
const el = () => ({ style: {}, getContext: () => new Proxy({}, { get: () => () => ({ addColorStop() {} }) }), addEventListener() {}, removeEventListener() {}, setAttribute() {} });
globalThis.document = { createElement: el, createElementNS: el };
const { buildHouse } = await import('../site/house.js');
const { plan, buildEquipment } = await import('../site/equipment.js');


const ALL = process.argv.includes('--all');
const F = 0.3048, STEP = 0.2;
// Open on purpose: [what it is, test]. The test takes the cable's circuit and a plan point in feet.
const ATTIC_WALLS = [[0.5, 42.6, 22.3, 23], [0.5, 42.6, 14.95, 15.6], [11.55, 12.2, 22.8, 34.7], [0.5, 31.5, 10.6, 11.05]];
const OPEN = [
  ['garage walls and roof have no inside finish', (c, x) => x > 63.1],
  ['bare studs on the attic side of a wall', (c, x, y, z) => z > 10 && ATTIC_WALLS.some(([a, b, e, d]) => x > a && x < b && y > e && y < d)],
  ['under the server rack', (c, x, y, z) => z > 10 && z < 10.4 && x > 24.4 && x < 26.6 && y > 15.9 && y < 18.2],
  ['up the short post that holds the rack outlet', (c, x, y, z) => c === 'A1' && z > 10 && z < 12 && Math.hypot(x - 26.95, y - 16.3) < 0.35],
  ['last few inches to its box, light or machine', (c, x, y, z, ends) => ends.some((e) => Math.hypot(e[0] - x, e[1] - y, e[2] - z) < 0.75)],
  ['buried', (c, x, y, z) => z < -0.3],
];
const hd = JSON.parse(fs.readFileSync('site/models/house.json'));
const eq = JSON.parse(fs.readFileSync('site/models/equipment.json'));
const house = buildHouse(hd, { skip: new Set((eq.items || []).map((it) => it.id)) });
const { root } = buildEquipment({ ...eq, wiring: [], ethernet: [] });
house.root.updateMatrixWorld(true); root.updateMatrixWorld(true);
const meshes = [];
const grab = (o) => {
  if (!o.isMesh || !o.geometry.attributes.position || o.material?.transparent) return;      // glass hides nothing
  o.geometry.computeBoundsTree(); o.material = [].concat(o.material)[0].clone(); o.material.side = THREE.DoubleSide;
  o.userData.box = new THREE.Box3().setFromObject(o); meshes.push(o);
};
house.root.traverse(grab); root.traverse(grab);

// where to look from
const deck = hd.meta.rooms.find((r) => r.name === 'Loft').floor;
const rc = new THREE.Raycaster(); rc.firstHitOnly = true;
const all = new THREE.Box3();
const reach = (p, d, ft) => { rc.set(p, new THREE.Vector3(...d)); rc.far = ft * F; return rc.intersectObjects(meshes, false).length > 0; };
// inside a cabinet or over the ceiling: nobody looks from there
const shut = (p, name) => (name !== 'Attic' && reach(p, [0, 1, 0], 1) && !reach(p, [0, 1, 0], 0.02)) || (p.y < 2 * F && reach(p, [0, 1, 0], 2.2)) || [[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]].every((d) => reach(p, d, 1.6));
const views = [];
const inWall = (x, y) => hd.meta.framing.walls.some(({ rect: [a, b, c, d] }) => x > a - 0.1 && x < b + 0.1 && y > c - 0.1 && y < d + 0.1);
const spot = (name, rect, floor, heights, n) => {
  const [x0, y0, x1, y1] = rect;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const x = x0 + (x1 - x0) * (i + 0.5) / n, y = y0 + (y1 - y0) * (j + 0.5) / n;
    if (!inWall(x, y)) for (const h of heights) if (!shut(plan(x, y, floor + h), name)) views.push({ name, p: plan(x, y, floor + h) });
  }
};
for (const r of hd.meta.rooms) spot(r.name, r.rect, r.floor || 0, [1.2, 5, 7.5], 4);
spot('Living, up high', hd.meta.rooms.find((r) => r.name === 'Living').rect, 0, [11, 14], 3);
spot('Attic', [1, 15, 42, 22], deck, [0.8, 2.2], 8);
for (const [x, y] of [[-15, 10], [-15, 40], [20, -15], [55, 10], [55, 60], [20, 65], [80, 60], [80, 0], [110, 30]]) for (const h of [2, 5.6]) views.push({ name: 'Yard', p: plan(x, y, h) });

const sees = (v, q) => {
  const d = new THREE.Vector3().subVectors(q, v), L = d.length(); if (L > 45 * F) return false;
  rc.set(v, d.multiplyScalar(1 / L)); rc.far = L - 0.02 * F;
  for (const m of meshes) { all.copy(m.userData.box); if (rc.ray.intersectsBox(all) && rc.intersectObject(m, false).length) return false; }
  return true;
};
const found = new Map();
for (const run of [...eq.wiring, ...eq.ethernet]) for (const [k, path] of (run.paths || [run.points]).entries()) for (let i = 1; i < path.length; i++) {
  const a = path[i - 1], b = path[i], L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), n = Math.max(1, Math.round(L / STEP));
  for (let s = 0; s < n; s++) {
    const t = (s + 0.5) / n, p = a.map((c, m) => c + (b[m] - c) * t), q = plan(...p);
    const order = views.filter((v) => v.p.distanceTo(q) < 45 * F).sort((u, v) => u.p.distanceToSquared(q) - v.p.distanceToSquared(q)).slice(0, 90);
    const v = order.find((w) => sees(w.p, q)); if (!v) continue;
    const open = OPEN.find(([, test]) => test(run.circuit, ...p, [path[0], path[path.length - 1]]));
    const key = `${open ? 'open    ' : 'SHOWS   '} ${run.id} | ${v.name}`, e = found.get(key) || { ft: 0, lo: [...p], hi: [...p], why: open && open[0] };
    e.ft += L / n; for (let c = 0; c < 3; c++) { e.lo[c] = Math.min(e.lo[c], p[c]); e.hi[c] = Math.max(e.hi[c], p[c]); } found.set(key, e);
  }
}
// and no cable goes through a cabinet drawer, an appliance or a register (its own last few inches aside)
const SOLID = /cabinet\.|appliances|ducts/;
const tag = (o) => { const n = []; for (let p = o; p; p = p.parent) if (p.name) n.push(p.name); return n.join(' < '); };
rc.firstHitOnly = false;
const solid = meshes.filter((m) => SOLID.test(tag(m)));
for (const run of [...eq.wiring, ...eq.ethernet]) for (const path of run.paths || [run.points]) for (let i = 1; i < path.length; i++) {
  const a = plan(...path[i - 1]), b = plan(...path[i]), L = a.distanceTo(b); if (L < 1e-4) continue;
  rc.set(a, b.sub(a).normalize()); rc.far = L;
  for (const h of rc.intersectObjects(solid, false)) {
    const p = [h.point.x / F, h.point.z / F, h.point.y / F];
    if ([path[0], path[path.length - 1]].some((e) => Math.hypot(e[0] - p[0], e[1] - p[1], e[2] - p[2]) < 0.75)) continue;
    found.set(`THROUGH  ${run.id} | ${tag(h.object)}`, { ft: 0, lo: p, hi: p });
  }
}
let bad = 0;
const r2 = (v) => +v.toFixed(2);
for (const [k, e] of [...found].sort()) {
  if (!e.why) bad++; else if (!ALL) continue;
  console.log(`${k}: ${e.ft.toFixed(1)} ft, x ${r2(e.lo[0])} to ${r2(e.hi[0])}, y ${r2(e.lo[1])} to ${r2(e.hi[1])}, z ${r2(e.lo[2])} to ${r2(e.hi[2])}${e.why ? ' (' + e.why + ')' : ''}`);
}
console.log(bad ? `${bad} places where a cable shows or goes through something` : 'no cable shows in a room, the attic or outside, or goes through a cabinet drawer, appliance or register');
process.exit(bad ? 1 : 0);
