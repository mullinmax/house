// What in-wall parts cost the GPU (thread "Skip drawing hidden layers", 12/10/2026). Run with shots.mjs --views.
// States per view: A as is; B in-wall batches (framing lumber, headers, posts, OSB, EPS) not drawn; C as is but the
// covering surfaces (drywall, wall paint, siding, roof) drawn first so the depth test throws away what is behind them;
// S a stress case with 5 more copies of the in-wall batches (about what plumbing and wiring could add), then S with C.
const B = W.batches, INWALL = /^(Lumber|Header|Barn Post|OSB|EPS Foam)$/, COVER = /^(Drywall|Hood Plaster|Wall Paint .*|Siding|Standing Seam|Roof Liner|Ceiling.*)$/;
const all = [...B.values()].filter((b) => b.mesh);
const inwall = all.filter((b) => INWALL.test(b.mat.name || '')), cover = all.filter((b) => COVER.test(b.mat.name || ''));
const info = { inwall: inwall.map((b) => [b.mat.name, b.mesh.geometry.drawRange.count / 3]), cover: cover.map((b) => b.mat.name) };
const vis0 = inwall.map((b) => b.mesh.visible), ro0 = cover.map((b) => b.mesh.renderOrder);
const extra = [];
for (let k = 0; k < 5; k++) for (const b of inwall) {
  const m = b.mat.clone(); m.polygonOffset = true; m.polygonOffsetFactor = 1; m.polygonOffsetUnits = k + 1;
  const e = new T.Mesh(b.mesh.geometry, m); e.matrixAutoUpdate = false; e.raycast = () => {}; e.visible = false; e.castShadow = b.mesh.castShadow; e.receiveShadow = true;
  b.mesh.parent.add(e); extra.push(e);
}
function state(s) {
  inwall.forEach((b, i) => { b.mesh.visible = s.includes('B') ? false : vis0[i]; });
  cover.forEach((b, i) => { b.mesh.renderOrder = s.includes('C') ? -1 : ro0[i]; });
  for (const e of extra) e.visible = s.includes('S');
}
const STATES = ['A', 'B', 'C', 'BC', 'S', 'SC', 'A'];
const VIEWS = { kitchen: [9, 46, 5.6, 60, 0], living: [24, 25, 5.6, 180, 0], bedroom: [37, 12, 5.6, 20, 0], hall: [14.4, 24.5, 5.6, 180, 0],
  study: [27, 6, 5.6, 160, -10], outside_se: [62, 72, 6, 41, 0], overhead: [21, 70, 55, 0, -45] };
const res = {};
for (const [name, v] of Object.entries(VIEWS)) {
  cam(...v); await tick(3); await settle();
  res[name] = {};
  for (const s of STATES) {
    state(s); await tick(2);
    const t = []; for (let r = 0; r < 3; r++) t.push(timeDraw()); t.sort((a, b) => a - b);
    res[name][s === 'A' && res[name].A ? 'A2' : s] = t[1];
    W.renderer.info.reset();
  }
  state('A'); await window.__save(PRE + name, await shot());
  W.render(); res[name].calls = W.renderer.info.render.calls; res[name].tris = W.renderer.info.render.triangles;
}
state('A');
return { info, res };
