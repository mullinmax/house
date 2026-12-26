// ?bench: where a frame's time goes on THIS device. Opened by hand (add ?bench to the address); nothing here runs
// otherwise. It stands in three places, draws the frame as usual and then with one thing taken away at a time, each
// with the graphics chip made to finish, and shows the milliseconds as text to copy. The difference between a line
// and "as drawn" is what that thing costs here. Reload the page afterwards to walk again.
const F = 0.3048, px = new Uint8Array(4);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// The panel goes up as soon as the page starts, so a phone shows something while the house loads, and anything that
// goes wrong is printed in it instead of vanishing.
let box = null, head = null, ta = null, btn = null, log = null;
export function show() {
  if (box) return;
  box = document.createElement('div');
  box.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.82);color:#fff;font:13px/1.45 ui-monospace,Menlo,monospace;padding:14px;overflow:auto;white-space:pre-wrap';
  head = document.createElement('div'); ta = document.createElement('textarea'); btn = document.createElement('button'); log = document.createElement('div');
  head.textContent = 'Speed test: loading the house. It starts by itself, keep this tab in front.';
  ta.readOnly = true; ta.style.cssText = 'width:100%;height:60vh;margin-top:10px;background:#111;color:#fff;border:1px solid #555;font:inherit;display:none';
  btn.textContent = 'Copy'; btn.style.cssText = 'margin-top:10px;padding:10px 22px;font:inherit;display:none';
  btn.onclick = async () => { ta.select(); try { await navigator.clipboard.writeText(ta.value); } catch (err) { document.execCommand('copy'); } btn.textContent = 'Copied'; };
  log.style.cssText = 'margin-top:10px;color:#fc8';
  box.append(head, ta, btn, log); document.body.appendChild(box);
  addEventListener('error', (e) => note(`error: ${e.message} (${String(e.filename).split('/').pop()}:${e.lineno})`));
  addEventListener('unhandledrejection', (e) => note(`error: ${e.reason && e.reason.message || e.reason}`));
}
let started = false;
setInterval(() => { if (!started && box) note(`waiting: parts loaded ${!!window.__allLoaded}, lights pending ${window.__walk ? window.__walk.lights.pending : 'page not ready'}`); }, 10000);
export function note(t) { if (log) log.textContent += t + '\n'; }
export function status(t) { if (head) head.textContent = t; }

export async function run() {
  show(); started = true;
  try { return await measure(); } catch (err) { note(`stopped: ${err && err.stack || err}`); status('The speed test stopped. Please copy or screenshot the orange text below.'); throw err; }
}
async function measure() {
  const W = window.__walk, T = window.__T, L = W.lights, R = W.renderer, C = W.post.composer, gl = R.getContext();
  const finish = () => gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
  function cam(x, y, z, yaw, pitch = 0) {
    W.setMode('walk'); W.setNoclip(true);
    W.camera.position.set(x * F, z * F, y * F);
    W.camera.quaternion.setFromEuler(new T.Euler(pitch * Math.PI / 180, yaw * Math.PI / 180, 0, 'YXZ'));
    W.camera.updateMatrixWorld(true);
  }
  // frames through the page's own loop body until fades, shadow maps and probes are done
  async function settle() { for (let i = 0; i < 400 && (i < 40 || L.pending > 0); i++) { W.frame(); await sleep(16); } }
  // milliseconds a frame over a short run. wait: the chip is made to finish every frame (the whole cost); without it
  // only the script's own time to hand a frame over is counted.
  function time(draw = W.render, wait = true) {
    draw(); draw(); finish();
    const t = performance.now(); for (let i = 0; i < 6; i++) { draw(); if (wait) finish(); }
    const ms = (performance.now() - t) / 6; finish();
    return ms;
  }
  function scale(s) { R.setPixelRatio(s); R.setSize(innerWidth, innerHeight); C.setPixelRatio(s); }
  status('Measuring this device. Keep this tab in front for about a minute.');
  R.setAnimationLoop(null);
  const dpr0 = W.getDpr(), q0 = W.quality, pre0 = W.pace.prepass;
  const sun = W.scene.children.find((o) => o.isDirectionalLight);
  const grey = new T.MeshBasicMaterial({ color: 0x888888 });
  const direct = () => { R.setRenderTarget(null); R.render(W.scene, W.camera); };       // the scene straight to the screen
  const layers0 = W.camera.layers.mask;
  const b0 = L.bounce, r0 = L.reflections;
  // a few frames of the page's own loop so a lighting switch takes hold (probes drawn) before it is timed
  async function calm() { for (let i = 0; i < 200 && (i < 4 || L.pending > 0); i++) { W.frame(); await sleep(16); } }
  // each: name, set up, put back, and optionally its own way to draw and whether the chip is waited for
  const VARIANTS = [
    ['as drawn', () => {}, () => {}],
    ['depth first ' + (pre0 ? 'off' : 'on'), () => W.setPrepass(!pre0), () => W.setPrepass(pre0)],
    ['half resolution', () => scale(dpr0 / 2), () => scale(dpr0)],
    ['no sun shadow', () => { if (sun) sun.castShadow = false; }, () => { if (sun) sun.castShadow = true; }],
    ['plain grey, no lighting', () => { W.scene.overrideMaterial = grey; }, () => { W.scene.overrideMaterial = null; }],
    ['plain grey at quarter resolution (shape only)', () => { W.scene.overrideMaterial = grey; scale(dpr0 / 4); }, () => { W.scene.overrideMaterial = null; scale(dpr0); }],
    ['script time only, as drawn (chip not waited for)', () => {}, () => {}, W.render, false],
    ['nothing drawn (post processing and fixed costs only)', () => { W.camera.layers.mask = 1 << 31; }, () => { W.camera.layers.mask = layers0; }],
    ['no post processing (scene straight to the screen)', () => {}, () => {}, direct],
    ['bounced light ' + (b0 ? 'off' : 'on'), async () => { L.bounce = !b0; await calm(); }, async () => { L.bounce = b0; await calm(); }],
    ['reflections ' + (r0 ? 'off' : 'on') + (b0 ? '' : ' (with bounced light on)'), async () => { L.bounce = true; L.reflections = !r0; await calm(); }, async () => { L.bounce = b0; L.reflections = r0; await calm(); }],
    ['hard shadow edges from the house lights', () => { L.uniforms.uSoft.value = 0; }, () => { L.uniforms.uSoft.value = 1; }],
  ];
  const VIEWS = [['kitchen, night, lights on', [9, 46, 5.6, 60, 0], true], ['living room, day', [24, 25, 5.6, 180, 0], false], ['outside, day', [62, 72, 6, 41, 0], false]];
  const cal = W.pace.calibration;
  const lines = [`house bench 6 | ${new Date().toISOString().slice(0, 16)}`,
    `chip: ${(() => { try { const e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); } catch (err) { return '?'; } })()}`,
    `screen: ${innerWidth}x${innerHeight} css, device ratio ${devicePixelRatio}, drawn at ${dpr0.toFixed(2)} (${R.domElement.width}x${R.domElement.height}) | quality ${q0} | depth first ${pre0 ? 'on' : 'off'} | bounced light ${b0 ? 'on' : 'off'} | reflections ${r0 ? 'on' : 'off'}${cal ? ` (${cal.on} vs ${cal.off} ms)` : ''}`];
  // An x-ray layer or the height slice switches the depth first pass off, which adds about half again to a lit frame:
  // say so, or the numbers read as a slowdown.
  W.render();
  const preRoot = W.scene.children.find((o) => o.name === 'depth first');
  if (pre0 && preRoot && !preRoot.visible) lines.push('NOTE: an x-ray layer or the height slice is on, so depth first is really off and lit frames are slower than normal. Switch those off (Layers) and run again for normal numbers.');
  const ROUNDS = 3;                 // every line is timed in each round, the rounds interleaved, so a phone warming up or a stray pause shows as spread instead of as a false difference
  let step = 0; const total = VIEWS.length * VARIANTS.length * ROUNDS;
  let objects = 0; W.scene.traverse(() => { objects++; });
  lines.push(`scene: ${objects} objects, ${R.info.memory.geometries} geometries, ${R.info.memory.textures} textures, ${R.info.programs.length} shaders`, 'each line: fastest of 3 rounds (slowest in brackets)');
  for (const [name, v, isNight] of VIEWS) {
    W.setNight(isNight);
    if (isNight) for (const g of L.groups.values()) L.setGroup(g.key, true, true);
    cam(...v); await settle();
    R.info.autoReset = false; R.info.reset(); W.render(); const calls = R.info.render.calls, tris = R.info.render.triangles; R.info.autoReset = true;
    lines.push('', `${name} (${calls} draws, ${tris} triangles)`);
    const got = VARIANTS.map(() => []);
    for (let r = 0; r < ROUNDS; r++) for (let k = 0; k < VARIANTS.length; k++) {
      const [, on, off, draw, wait] = VARIANTS[k];
      status(`Measuring this device: ${++step} of ${total}. Keep this tab in front.`);
      await on(); await sleep(20);
      try { got[k].push(time(draw || W.render, wait !== false)); } catch (err) { note(`${VARIANTS[k][0]}: ${err && err.message || err}`); }
      await off(); await sleep(0);
    }
    VARIANTS.forEach(([vn], k) => { const g = got[k]; lines.push(g.length ? `  ${Math.min(...g).toFixed(1).padStart(7)} ms (${Math.max(...g).toFixed(1)})  ${vn}` : `      n/a      ${vn}`); });
  }
  W.setNight(false);
  status('Done. Copy this and paste it back to Claude. Reload the page to walk again.');
  ta.value = lines.join('\n'); ta.style.display = 'block'; btn.style.display = 'inline-block';
  return ta.value;
}
