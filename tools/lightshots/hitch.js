// Hitches: what walking back into a room and flipping a switch cost. Run with shots.mjs --views tools/lightshots/hitch.js --size 400x225
const out = {};
const R = W.renderer; let draws = 0; const r0 = R.render.bind(R); R.render = (...a) => { draws++; return r0(...a); };
const gl = R.getContext(), p4 = new Uint8Array(4);
night(true); for (const g of L.groups.values()) L.setGroup(g.key, true, true);
const K = [9, 46, 5.6, 60, 0], LV = [24, 25, 5.6, 180, 0], BR = [70, 20, 5.6, 200, 0];
const snap = async (name, v) => { cam(...v); await tick(3); await settle(); await window.__save(PRE + name, await shot()); };
await snap('k1', K);
await snap('l1', LV);
// walking back into a room already seen: how many scene draws and how long the first frame takes
cam(...K); draws = 0; let t = performance.now(); W.frame(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p4); out.reenter = { draws, ms: Math.round(performance.now() - t) };
draws = 0; t = performance.now(); W.frame(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p4); out.steady = { draws, ms: Math.round(performance.now() - t) };
await snap('k2', K);
// a switch: frames and worst frame until the light has caught up
const g0 = [...L.groups.values()].find((g) => /kitchen|great/i.test(g.key)) || [...L.groups.values()][0];
out.group = g0.key;
out.switch = await costOf(() => L.setGroup(g0.key, false, true));
await snap('k3', K);
night(false);
await snap('d_living', LV);
await snap('d_bed', BR);
out.t_bed = timeDraw(3);
night(true); await snap('n_bed', BR); out.t_bed_night = timeDraw(3);
cam(...K); await tick(3); await settle(); out.t_kitchen_night = timeDraw(3);
return out;
