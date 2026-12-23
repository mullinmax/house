// Where a frame's time goes (thread "Speed up walkthrough frame rate", 12/22/2026). Run with shots.mjs --views, on a real GPU.
// For each view, day and night: the frame as drawn, then the same frame with one thing taken away at a time, so the
// difference is that thing's cost. cpu = milliseconds of JavaScript to submit a frame (the GPU not waited for),
// gpu = milliseconds a frame with the GPU made to finish. Nothing here changes the site; it only measures.
const R = W.renderer, C = W.post.composer, gl = R.getContext();
const VIEWS = { kitchen: [9, 46, 5.6, 60, 0], great: [30, 48, 5.6, 75, 0], living: [24, 25, 5.6, 180, 0], bedroom: [37, 12, 5.6, 20, 0],
  hall: [14.4, 24.5, 5.6, 180, 0], master_bath: [8, 10, 5.6, 200, -10], outside_se: [62, 72, 6, 41, 0], overhead: [21, 70, 55, 0, -45] };
function scale(s) { R.setPixelRatio(s); R.setSize(innerWidth, innerHeight); C.setPixelRatio(s); }
function cpuDraw(n = 30) { const px = new Uint8Array(4); W.render(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); const t = performance.now(); for (let i = 0; i < n; i++) W.render(); const ms = (performance.now() - t) / n; gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); return Math.round(ms * 100) / 100; }
function med() { const t = [timeDraw(), timeDraw(), timeDraw()].sort((a, b) => a - b); return t[1]; }
const basic = new T.MeshBasicMaterial({ color: 0x888888 });
// each variant: [name, set up, put back]
const sun = W.scene.children.find((o) => o.isDirectionalLight);
const VARIANTS = [
  ['base', () => {}, () => {}],
  ['no_depth_first', () => W.setPrepass && W.setPrepass(false), () => W.setPrepass && W.setPrepass(true)],
  ['medium_no_ao', () => W.setQuality('medium'), () => W.setQuality('high')],
  ['low_no_msaa_no_sunshadow', () => W.setQuality('low'), () => W.setQuality('high')],
  ['scale_0.75', () => scale(0.75), () => scale(1)],
  ['scale_1.5', () => scale(1.5), () => scale(1)],
  ['no_bounce_no_reflections', () => { L.bounce = false; L.reflections = false; }, () => { L.bounce = true; L.reflections = true; }],
  ['flat_grey_material', () => { W.scene.overrideMaterial = basic; }, () => { W.scene.overrideMaterial = null; }],
  ['no_sun_shadow', () => { sun.castShadow = false; }, () => { sun.castShadow = true; }],
];
const res = { size: [innerWidth, innerHeight], views: {} };
if (!GPU) for (const k of Object.keys(VIEWS).slice(1)) delete VIEWS[k];      // software GL: one view, to check the script runs
for (const isNight of GPU ? [false, true] : [true]) {
  night(isNight);
  if (isNight) for (const g of L.groups.values()) L.setGroup(g.key, true, true);
  await settle();
  for (const [name, v] of Object.entries(VIEWS)) {
    cam(...v); await tick(3); await settle();
    const key = (isNight ? 'n_' : 'd_') + name, out = res.views[key] = {};
    for (const [vn, on, off] of VARIANTS) {
      on(); await tick(GPU ? 20 : 2); await settle();
      out[vn] = { gpu: med(), cpu: cpuDraw(GPU ? 30 : 2) };
      off(); await tick(GPU ? 10 : 2);
    }
    await settle();
    R.info.autoReset = false; R.info.reset(); W.render(); out.calls = R.info.render.calls; out.tris = R.info.render.triangles; R.info.autoReset = true;
    // the rest of the loop besides drawing: walking, lights.update, prompt raycast
    const t = performance.now(); for (let i = 0; i < 20; i++) W.frame(); out.frame_js = Math.round((performance.now() - t) / 20 * 100) / 100;
    await window.__save(PRE + key, await shot());
  }
}
night(false);
return res;
