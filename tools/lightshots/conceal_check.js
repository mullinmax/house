// Hidden parts check (thread "Skip drawing hidden layers", 12/10/2026). Run with shots.mjs --views.
// Per view, three states: old = everything drawn in the old order (main before this change); cover = covering surfaces
// drawn first; hide = covering first and the parts conceal.json says are shut in left out. Saves a picture of cover and
// hide for a pixel diff (they must match) and times all three.
const covers = []; W.scene.traverse((o) => { if (o.isMesh && o.renderOrder === -1) covers.push(o); });
function state(s) {
  W.setConceal(s === 'hide');
  W.scene.traverse((o) => { if (o.isMesh && o.renderOrder === -1 && s === 'old') o.renderOrder = 0; });
  if (s !== 'old') for (const o of covers) o.renderOrder = -1;
}
const VIEWS = { kitchen: [9, 46, 5.6, 60, 0], living: [24, 25, 5.6, 180, 0], bedroom: [37, 12, 5.6, 20, 0], hall: [14.4, 24.5, 5.6, 180, 0],
  study: [27, 6, 5.6, 160, -10], attic: [21, 26, 13.5, 90, -15], outside_se: [62, 72, 6, 41, 0], overhead: [21, 70, 55, 0, -45] };
const res = { coverMeshes: covers.length, concealedMeshes: W.concealed.length, combo: W.setConceal(true) };
for (const [name, v] of Object.entries(VIEWS)) {
  cam(...v); W.setNoclip(false); W.camera.position.y = v[2] * F; W.camera.updateMatrixWorld(true);
  await tick(3); await settle();
  res[name] = {};
  for (const s of ['old', 'cover', 'hide', 'old2']) {
    state(s === 'old2' ? 'old' : s); await tick(2);
    if (s === 'cover' || s === 'hide') await window.__save(PRE + name + '_' + s, await shot());
    if (GPU) { const t = []; for (let r = 0; r < 3; r++) t.push(timeDraw()); t.sort((a, b) => a - b); res[name][s] = t[1]; }
  }
}
state('hide');
return res;
