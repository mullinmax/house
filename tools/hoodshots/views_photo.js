// Path traced (Photo mode) pictures of the hood box at night, every light on: the owner's screenshot angle and the close view.
// Shadow maps do not exist here, so this is the fair check for the corner spots.
night(true);
await settle();
const P = window.__photo, out = {};
for (const [name, x, y, z, yaw, pitch] of [['photo_main', 16, 46.8, 5.6, 90, 6], ['photo_close', 8.5, 47.0, 5.4, 90, 10]]) {
  cam(x, y, z, yaw, pitch); await tick(5);
  await P.open(); P.start();
  const t0 = performance.now();
  while ((P.samples < (window.SPP || 500)) && performance.now() - t0 < 9 * 60000) await sleep(1000);
  out[name] = { samples: P.samples, s: Math.round((performance.now() - t0) / 1000) };
  P.redraw();
  await window.__save(PRE + name, W.renderer.domElement.toDataURL('image/png'));
  P.close(); await tick(5);
}
return out;
