// Quick check, no browser: everywhere a person can stand inside the house belongs to a room, and the ceilings the
// lighting code believes in are the ones the model is built with.   node tools/lightcheck/rooms.mjs
// (Standing in a wall opening used to count as outdoors and the picture slowly went dark; the garage ceiling's height was
// out of date and the sky lit it from above. Both 12/29/2026.)
import fs from 'fs';
const src = fs.readFileSync('site/lights.js', 'utf8'), meta = JSON.parse(fs.readFileSync('site/models/house.json', 'utf8')).meta;
const part = src.slice(src.indexOf('const NORTH ='), src.indexOf('// ---- the shader. Lights sit'));
if (!/function roomAt/.test(part)) { console.error('lights.js has changed shape: roomAt not found'); process.exit(1); }
const g = meta.breeze_ceiling, m = new Function('garage', part.replace(/let GARAGE = [^;]*;/, 'const GARAGE = garage;') + '; return { zoneTable, roomAt, HOUSE };')([g[0], 0, -g[1]]);
const Z = m.zoneTable(meta.rooms, meta.partitions), H = m.HOUSE, bad = [];
let n = 0;
for (let x = H[0] + 0.05; x < H[2]; x += 0.1) for (let y = H[1] + 0.05; y < H[3]; y += 0.1) for (const z of [2.5, 5.6, 6.5]) { n++; if (m.roomAt(Z, x, y, z) === 'Outside') bad.push([x, y, z]); }
for (let x = 63.2; x < 95; x += 0.2) for (let y = 15.1; y < 42.9; y += 0.2) { n++; if (m.roomAt(Z, x, y, 5) !== 'Garage') bad.push([x, y, 5]); }
for (const [x, y, z] of [[21, 70, 5.6], [-3, 20, 5.6], [50, 35, 5.6], [21, 26, 40]]) { n++; if (m.roomAt(Z, x, y, z) !== 'Outside') bad.push([x, y, z, 'should be outside']); }
if (bad.length) { console.error(`${bad.length} of ${n} spots are in the wrong place, such as`, bad.slice(0, 5)); process.exit(1); }
console.log(`all ${n} spots belong where they should`);
