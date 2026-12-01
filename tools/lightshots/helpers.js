// Runs in the page (shots.mjs). Works on builds with __walk.frame (driven frame by frame, for slow software GL) and on
// older ones without it (the page's own loop keeps running).
const W = window.__walk, T = window.__T, F = 0.3048, L = W.lights;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const raf = () => new Promise((r) => requestAnimationFrame(r));
const MANUAL = !!W.frame && !GPU;
if (MANUAL) W.renderer.setAnimationLoop(null);
let NIGHT = false;
const SUN = () => ({ sunOn: !NIGHT });
const busy = () => L.pending > 0;
// camera in plan feet; yaw 0 looks north, 90 west, 180 south, -90 east; pitch up is positive
function cam(x, y, z, yaw, pitch = 0) {
  W.setMode('walk'); W.setNoclip(true);
  W.camera.position.set(x * F, z * F, y * F);
  W.camera.quaternion.setFromEuler(new T.Euler(pitch * Math.PI / 180, yaw * Math.PI / 180, 0, 'YXZ'));
  W.camera.updateMatrixWorld(true);
}
async function tick(n = 1) { for (let i = 0; i < n; i++) { if (MANUAL) { W.frame(); await sleep(0); } else await raf(); } }
// wait until fades, shadow maps and probes are done; returns frames and seconds it took
async function settle(max = 2000) {
  const t = performance.now(); let n = 0;
  await tick(3);
  if (MANUAL) { for (let i = 0; i < 6; i++) L.update(0.1, SUN()); while (busy() && n++ < max) { L.update(0.1, SUN()); await sleep(0); } }
  else while (busy() && n++ < max) await raf();
  await tick(3);
  return { frames: n, ms: Math.round(performance.now() - t) };
}
function night(on) { NIGHT = on; W.setNight(on); }
async function shot() {
  if (L.meter) { L.meterEvery = 1; for (let i = 0; i < (MANUAL ? 4 : 90); i++) { if (MANUAL) { W.frame(); await sleep(60); } else await raf(); } L.meterEvery = 3; }
  else if (MANUAL) { await tick(1); for (let i = 0; i < 60; i++) L.update(0.1, SUN()); W.renderer.toneMappingExposure = L.exposure; }
  else await tick(90);
  W.render();
  return W.renderer.domElement.toDataURL('image/png');
}
function door(re, open) { const out = []; for (const o of W.operables) { const n = (o.obj && o.obj.name) || ''; if (re.test(n) && o.type !== 'light' && o.type !== 'spin' && o.type !== 'shade') { o.target = open ? 1 : 0; o.t = o.target; W.applyOp(o); out.push(n); } } return out; }
function group(re, on) { const out = []; for (const g of L.groups.values()) if (re.test(g.key)) { L.setGroup(g.key, on, true); out.push(g.key); } return out; }
// milliseconds per frame, the GPU made to finish each one
function timeDraw(n = GPU ? 60 : 2) {
  const gl = W.renderer.getContext(), px = new Uint8Array(4);
  const one = () => { W.render(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); };
  one(); one();
  const t = performance.now(); for (let i = 0; i < n; i++) one();
  return Math.round((performance.now() - t) / n * 100) / 100;
}
const TIMES = {}, EXPO = {};
async function view(name, x, y, z, yaw, pitch = 0, time = false) { cam(x, y, z, yaw, pitch); await tick(3); await window.__save(PRE + name, await shot()); EXPO[name] = [+(L.exposure || 0).toFixed(3), +(L.frameLum || 0).toFixed(4)]; if (time) TIMES[name] = timeDraw(); }
// what a change costs after the fact: wall clock and frames until the lighting has caught up, and the slowest frame
async function costOf(change) {
  const gl = W.renderer.getContext(), px = new Uint8Array(4);
  await settle(); change();
  const t0 = performance.now(); let n = 0, worst = 0, last = t0;
  for (let i = 0; i < 30 || busy(); i++) {
    if (MANUAL) { W.frame(); await sleep(0); } else await raf();
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const now = performance.now(); worst = Math.max(worst, now - last); last = now; n++;
    if (n > 3000) break;
  }
  return { frames: n, ms: Math.round(performance.now() - t0), worstFrameMs: Math.round(worst) };
}
