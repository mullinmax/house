// Appliances, mechanical equipment and HVAC ducts for the walkthrough.
// Everything is built here in three.js from site/models/equipment.json, so it can change without a new Blender export.
// Sizes in the JSON are inches, positions are plan feet (x east, y south from the NW slab corner, z up from the slab).
// Each item is anchored at the centre of its BACK face on its base, and "facing" is the compass direction its
// front faces (0 north, 90 east, 180 south, 270 west).
// The builders follow the makers' product photos (finish, handles, controls, proportions) at the spec sheet sizes.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { buildCar, buildWallConnector, vehicleMaterials } from './vehicles.js';
import { plantingBuilders } from './plantings.js';

const F = 0.3048, IN = 0.0254;
export const plan = (x, y, z = 0) => new THREE.Vector3(x * F, z * F, y * F);

// ---------------------------------------------------------------- materials
const M = {};
export function mat(name, color, rough = 0.5, metal = 0, extra = {}) {
  if (!M[name]) { M[name] = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...extra }); M[name].name = 'Equip ' + name; }
  return M[name];
}
// A canvas drawn once and used as a texture: control panels, logos, zone markings, brushed grain.
const TEX = {};
function canvasTex(key, w, h, draw) {
  if (!TEX[key]) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    draw(c.getContext('2d'), w, h);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    TEX[key] = t;
  }
  return TEX[key];
}
// brushed grain: every column is one shade, so the texture tiles and stretches along the grain without seams
function grain(key, horizontal = false) {
  const t = canvasTex('grain ' + key, 512, 4, (c, w, h) => {
    let v = 0.5, seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let x = 0; x < w; x++) {
      v = Math.min(1, Math.max(0, v + (rnd() - 0.5) * 0.6)); v += (0.5 - v) * 0.3;
      const s = Math.round(228 + v * 27); c.fillStyle = `rgb(${s},${s},${s})`; c.fillRect(x, 0, 1, h);
    }
  });
  if (horizontal && !TEX['grain h ' + key]) { const r = t.clone(); r.rotation = Math.PI / 2; r.center.set(0.5, 0.5); r.needsUpdate = true; TEX['grain h ' + key] = r; }
  const tex = horizontal ? TEX['grain h ' + key] : t;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  return tex;
}
const steel = () => mat('stainless', 0xd6d8da, 0.34, 0.72, { map: grain('steel') });
const steelH = () => mat('stainless handle', 0xd2d4d6, 0.24, 0.95);
const steelSide = () => mat('fridge side grey', 0x8d9093, 0.5, 0.35);
const darkSteel = () => mat('dark stainless', 0x55595c, 0.35, 0.8);
const graphite = () => mat('carbon graphite', 0x6c7077, 0.4, 0.45, { map: grain('graphite') });
const graphiteDark = () => mat('carbon graphite trim', 0x2c2e31, 0.45, 0.5);
const glass = () => mat('black glass', 0x08090a, 0.05, 0.4);
const smoked = () => mat('smoked glass', 0x0b1016, 0.04, 0.6);
const white = () => mat('enamel white', 0xeeeeea, 0.35, 0.05);
const whitePlastic = () => mat('white plastic', 0xe9e9e4, 0.5, 0);
const greyPlastic = () => mat('grey plastic', 0x8a8d90, 0.55, 0);
const darkPlastic = () => mat('dark plastic', 0x232527, 0.6, 0);
const blackMolded = () => mat('black molded', 0x161718, 0.5, 0.05);
const charcoal = () => mat('disposer charcoal', 0x3b3f44, 0.45, 0.35);
const tankGrey = () => mat('tank grey', 0x9a9c9c, 0.42, 0.55);
const chrome = () => mat('chrome', 0xd8dadc, 0.15, 1);
const galv = () => mat('galvanized', 0xb1b6ba, 0.42, 0.8);
const cabinetGrey = () => mat('unit cabinet', 0xa7a8a3, 0.5, 0.3);
const seam = () => mat('panel seam', 0x4b4d4c, 0.7, 0.2);
const pe = () => mat('PE pipe', 0x1a1a1a, 0.55, 0);
const foam = () => mat('foam insulation', 0x202020, 0.9, 0);
const brass = () => mat('brass', 0xb8933a, 0.3, 1);
const brushedNickel = () => mat('shower brushed nickel', 0xbdbcb6, 0.32, 1, { map: grain('nickel') });
const red = () => mat('red', 0xa3221d, 0.45, 0.1);
const blue = () => mat('blue', 0x1f5fa8, 0.45, 0.1);
const copper = () => mat('copper', 0xb8734a, 0.3, 1);
const pumpRed = () => mat('pump red', 0x8f1f1f, 0.4, 0.3);
const plywood = () => mat('plywood', 0xc9a978, 0.8, 0);
const rubber = () => mat('rubber', 0x111111, 0.85, 0);
// a lit screen or printed panel: the drawing is both the colour and the glow
function screenMat(key, w, h, draw, glow = 0.9, rough = 0.12) {
  if (!M[key]) {
    const t = canvasTex(key, w, h, draw);
    M[key] = new THREE.MeshStandardMaterial({ map: t, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: glow, roughness: rough, metalness: 0.2 });
    M[key].name = 'Equip ' + key;
  }
  return M[key];
}
// a logo or label with a clear background, laid a hair in front of a face
export function labelMat(key, w, h, draw) {
  if (!M[key]) {
    M[key] = new THREE.MeshStandardMaterial({ map: canvasTex(key, w, h, draw), transparent: true, alphaTest: 0.35, roughness: 0.5, metalness: 0.1,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    M[key].name = 'Equip ' + key;
  }
  return M[key];
}
const word = (text, color = '#fff', font = 'bold 44px Helvetica, Arial, sans-serif') => (c, w, h) => {
  c.fillStyle = color; c.font = font; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(text, w / 2, h / 2 + 2, w - 6);
};

// ducts get their own materials so the x-ray switch can change them without touching anything else
const DUCT = {
  supply: new THREE.MeshStandardMaterial({ color: 0xa9b8c6, roughness: 0.45, metalness: 0.6 }),
  return: new THREE.MeshStandardMaterial({ color: 0xc6aca9, roughness: 0.45, metalness: 0.6 }),
  transfer: new THREE.MeshStandardMaterial({ color: 0xc9c2a4, roughness: 0.6, metalness: 0.3 }),
  erv: new THREE.MeshStandardMaterial({ color: 0xb4c4a2, roughness: 0.6, metalness: 0.3 }),
  exhaust: new THREE.MeshStandardMaterial({ color: 0xbcb0c6, roughness: 0.5, metalness: 0.5 }),
  grille: new THREE.MeshStandardMaterial({ color: 0xf4f4f0, roughness: 0.5, metalness: 0.1 }),
  slot: new THREE.MeshStandardMaterial({ color: 0x55585a, roughness: 0.7, metalness: 0.2 }),
  flex_return: new THREE.MeshStandardMaterial({ color: 0x8f9396, roughness: 0.55, metalness: 0.35 }),    // uninsulated flex: silver grey jacket
};
const XRAY = { supply: 0x2f8be0, return: 0xe0503a, flex_return: 0xe0503a, transfer: 0xe0b23a, erv: 0x6cbf4a, exhaust: 0x9b59d0, grille: 0xffffff, slot: 0x222222 };
for (const [k, m] of Object.entries(DUCT)) m.name = 'Duct ' + k;

// ---------------------------------------------------------------- geometry helpers (inches, local frame)
// Local frame: +x to the right when facing the front, +y up, +z out of the front. Origin = back centre, bottom.
function add(g, geo, m, x, y, z) { const me = new THREE.Mesh(geo, m); me.position.set(x, y, z); g.add(me); return me; }
function box(g, w, h, d, m, x, y, z) {               // x, y, z = centre of the box
  return add(g, new THREE.BoxGeometry(w, h, d), m, x, y, z);
}
function cyl(g, r, h, m, x, y, z, axis = 'y', seg = 28, r2 = r) {
  const me = add(g, new THREE.CylinderGeometry(r, r2, h, seg), m, x, y, z);
  if (axis === 'x') me.rotation.z = Math.PI / 2;
  if (axis === 'z') me.rotation.x = Math.PI / 2;
  return me;
}
function ring(g, r, t, m, x, y, z, axis = 'z', seg = 40) {      // torus in the plane normal to axis
  const me = add(g, new THREE.TorusGeometry(r, t, 10, seg), m, x, y, z);
  if (axis === 'y') me.rotation.x = Math.PI / 2;
  if (axis === 'x') me.rotation.y = Math.PI / 2;
  return me;
}
function rrShape(w, h, r) {                           // rounded rectangle centred on the origin
  const s = new THREE.Shape(), x = -w / 2, y = -h / 2; r = Math.min(r, w / 2, h / 2);
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.absarc(x + w - r, y + r, r, -Math.PI / 2, 0);
  s.lineTo(x + w, y + h - r); s.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2);
  s.lineTo(x + r, y + h); s.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI);
  s.lineTo(x, y + r); s.absarc(x + r, y + r, r, Math.PI, 1.5 * Math.PI);
  return s;
}
function unitUV(geo) {                                // extrusions carry UVs in inches: stretch them to 0..1 like a box face
  geo.computeBoundingBox(); const b = geo.boundingBox, uv = geo.attributes.uv, p = geo.attributes.position, nrm = geo.attributes.normal;
  for (let i = 0; i < uv.count; i++) {
    const facesZ = Math.abs(nrm.getZ(i)) > 0.5;
    uv.setXY(i, facesZ ? (p.getX(i) - b.min.x) / (b.max.x - b.min.x || 1) : (p.getX(i) + p.getY(i) - b.min.x - b.min.y) / ((b.max.x - b.min.x) + (b.max.y - b.min.y) || 1),
      facesZ ? (p.getY(i) - b.min.y) / (b.max.y - b.min.y || 1) : (p.getZ(i) - b.min.z) / (b.max.z - b.min.z || 1));
  }
  return geo;
}
// a panel facing the front with rounded corners (doors, glass, badges): w x h, t thick, centred on x, y, z
function slab(g, w, h, t, m, x, y, z, r = 0.4) {
  const geo = unitUV(new THREE.ExtrudeGeometry(rrShape(w, h, r), { depth: t, bevelEnabled: false, curveSegments: 5 }));
  geo.translate(0, 0, -t / 2);
  return add(g, geo, m, x, y, z);
}
// a body with rounded vertical corners: w wide, h tall, d deep, centred on x, y, z
function column(g, w, h, d, m, x, y, z, r = 0.8) {
  const geo = unitUV(new THREE.ExtrudeGeometry(rrShape(w, d, r), { depth: h, bevelEnabled: false, curveSegments: 5 }));
  geo.translate(0, 0, -h / 2); geo.rotateX(-Math.PI / 2);
  return add(g, geo, m, x, y, z);
}
// a flat picture facing the front (or lying flat, facing up)
function plate(g, w, h, m, x, y, z, up = false) {
  const me = add(g, new THREE.PlaneGeometry(w, h), m, x, y, z);
  if (up) me.rotation.x = -Math.PI / 2;
  return me;
}
// a shallow dome facing the front, R across and bulge deep
function dome(g, R, bulge, m, x, y, z) {
  const geo = new THREE.SphereGeometry(R, 40, 8, 0, Math.PI * 2, 0, Math.PI / 2);
  geo.scale(1, bulge / R, 1); geo.rotateX(Math.PI / 2);
  return add(g, geo, m, x, y, z);
}
// a patch wrapped on a vertical cylinder of radius r: arc inches wide, h tall, centred at angle a (0 = front)
function wrap(g, r, arc, h, m, x, y, z, a = 0, seg = 10) {
  const th = arc / r;
  const geo = new THREE.CylinderGeometry(r, r, h, seg, 1, true, a - th / 2, th);
  return add(g, geo, m, x, y, z);
}
function bar(g, len, x, y, z, vertical, m = steelH(), r = 0.42, off = 1.5) {   // a stand-off bar handle on a front face at depth z
  if (vertical) {
    cyl(g, r, len, m, x, y, z + off, 'y', 14);
    for (const s of [-1, 1]) cyl(g, r * 0.8, off, m, x, y + s * (len / 2 - 1.4), z + off / 2, 'z', 10);
  } else {
    cyl(g, r, len, m, x, y, z + off, 'x', 14);
    for (const s of [-1, 1]) cyl(g, r * 0.8, off, m, x + s * (len / 2 - 1.4), y, z + off / 2, 'z', 10);
  }
}
// tube between two points (any frame), radius r
function tube(g, a, b, r, m, seg = 14) {
  const d = new THREE.Vector3().subVectors(b, a), len = d.length();
  if (len < 1e-6) return null;
  const me = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, seg), m);
  me.position.copy(a).addScaledVector(d, 0.5);
  me.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  g.add(me); return me;
}
const V = (x, y, z) => new THREE.Vector3(x, y, z);
// rectangular duct between two points, w across (horizontal), h vertical; for vertical runs w and h are both horizontal
function rectDuct(g, a, b, w, h, m) {
  const d = new THREE.Vector3().subVectors(b, a), len = d.length();
  if (len < 1e-6) return null;
  const me = new THREE.Mesh(new THREE.BoxGeometry(w, h, len), m);
  me.position.copy(a).addScaledVector(d, 0.5);
  const dir = d.clone().normalize();
  if (Math.abs(dir.y) > 0.99) { me.rotation.x = Math.PI / 2; }        // vertical riser
  else me.lookAt(me.position.clone().add(new THREE.Vector3(dir.x, 0, dir.z)));
  g.add(me); return me;
}
// Every builder makes many small meshes. They are merged into one mesh per material when the item is placed,
// so a detailed appliance costs a handful of draw calls.
function bake(g) {
  g.updateMatrixWorld(true);
  const by = new Map();
  g.traverse((o) => { if (o.isMesh) { if (!by.has(o.material)) by.set(o.material, []); by.get(o.material).push(o); } });
  const out = new THREE.Group();
  for (const [m, list] of by) {
    const geos = list.map((o) => {
      const ge = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
      for (const k of Object.keys(ge.attributes)) if (!['position', 'normal', 'uv'].includes(k)) ge.deleteAttribute(k);
      ge.applyMatrix4(o.matrixWorld);
      if (o.matrixWorld.determinant() < 0) {                       // a mirrored piece: restore the winding
        const p = ge.attributes.position.array, n = ge.attributes.normal.array, u = ge.attributes.uv.array;
        for (let i = 0; i < p.length / 9; i++) for (const [arr, k] of [[p, 3], [n, 3], [u, 2]]) for (let c = 0; c < k; c++) { const a = i * 3 * k + k + c, b = a + k; const t = arr[a]; arr[a] = arr[b]; arr[b] = t; }
      }
      return ge;
    });
    out.add(new THREE.Mesh(mergeGeometries(geos), m));
    for (const ge of geos) ge.dispose();
  }
  return out;
}

// ---------------------------------------------------------------- drawings for screens and markings
const ink = (c, s, lw = 1) => { c.strokeStyle = s; c.lineWidth = lw; };
function drawCombo(c, w, h) {                         // GE Profile UltraFast Combo touch panel
  c.fillStyle = '#060708'; c.fillRect(0, 0, w, h);
  const cx = w * 0.3, cy = h * 0.56, R = h * 0.3;
  const g = c.createLinearGradient(cx - R, 0, cx + R, 0); g.addColorStop(0, '#19b5e6'); g.addColorStop(1, '#e6198f');
  ink(c, g, 7); c.beginPath(); c.arc(cx, cy, R, 0, Math.PI * 2); c.stroke();
  c.fillStyle = '#fff'; c.textAlign = 'center'; c.textBaseline = 'middle';
  c.font = '15px Helvetica, Arial, sans-serif'; c.fillText('NORMAL', cx, cy - R * 0.5);
  c.font = 'bold 36px Helvetica, Arial, sans-serif'; c.fillText('1:55', cx, cy - R * 0.12);
  c.fillStyle = '#1773c9'; c.fillRect(cx - R * 0.7, cy + R * 0.22, R * 0.68, R * 0.26);
  c.fillStyle = '#d81b79'; c.fillRect(cx + R * 0.02, cy + R * 0.22, R * 0.68, R * 0.26);
  c.fillStyle = '#fff'; c.font = '12px Helvetica, Arial, sans-serif'; c.fillText('Wash', cx - R * 0.36, cy + R * 0.36); c.fillText('Sensor Dry', cx + R * 0.36, cy + R * 0.36);
  c.font = '11px Helvetica, Arial, sans-serif'; c.fillText('SELECT', cx, cy + R * 0.7);
  ink(c, '#fff', 3); c.beginPath(); c.arc(w * 0.1, h * 0.14, 11, -Math.PI * 0.35, Math.PI * 1.35); c.moveTo(w * 0.1, h * 0.14 - 14); c.lineTo(w * 0.1, h * 0.14 - 2); c.stroke();
  c.font = 'bold 13px Helvetica, Arial, sans-serif';
  ink(c, '#19b5e6', 2); c.strokeRect(w * 0.18, h * 0.08, w * 0.11, h * 0.12); c.fillText('WASH', w * 0.235, h * 0.142);
  ink(c, '#e6198f', 2); c.strokeRect(w * 0.31, h * 0.08, w * 0.11, h * 0.12); c.fillText('DRY', w * 0.365, h * 0.142);
  c.beginPath(); c.moveTo(w * 0.46, h * 0.09); c.lineTo(w * 0.495, h * 0.14); c.lineTo(w * 0.46, h * 0.19); c.fill(); c.fillRect(w * 0.505, h * 0.09, 5, h * 0.1); c.fillRect(w * 0.525, h * 0.09, 5, h * 0.1);
  c.font = '11px Helvetica, Arial, sans-serif'; c.fillStyle = '#e8e8e8';
  const L = ['NORMAL', 'DELICATES', 'TOWELS', 'BULKY Bedding', 'SANITIZE with Oxi', 'DOWNLOADED'], Rr = ['ACTIVE WEAR', 'QUICK CYCLE', 'WHITES', 'RINSE & DRY', 'ECO COOL', 'SELF CLEAN'];
  for (let i = 0; i < 6; i++) {
    const y = h * (0.3 + i * 0.105);
    c.textAlign = 'left'; c.fillText(L[i], w * 0.025, y); c.textAlign = 'right'; c.fillText(Rr[i], w * 0.575, y);
  }
  c.textAlign = 'left';
  for (const [i, t] of ['Menu', 'SOIL', 'TEMP', 'SPIN'].entries()) { const x = w * (0.025 + (i ? 0.13 + i * 0.09 : 0)); c.fillText(t, x, h * 0.93); c.fillRect(x, h * 0.965, c.measureText(t).width, 1.5); }
  ink(c, '#19b5e6', 2); c.beginPath(); c.moveTo(w * 0.63, h * 0.27); c.lineTo(w * 0.63, h * 0.82); c.stroke();
  ink(c, '#e6198f', 2); c.beginPath(); c.moveTo(w * 0.975, h * 0.27); c.lineTo(w * 0.975, h * 0.82); c.stroke();
  c.font = 'bold 11px Helvetica, Arial, sans-serif'; c.fillStyle = '#19b5e6'; c.fillText('Wash Options', w * 0.65, h * 0.28);
  c.fillStyle = '#e6198f'; c.textAlign = 'right'; c.fillText('Dry Options', w * 0.96, h * 0.28);
  c.font = '10px Helvetica, Arial, sans-serif'; c.fillStyle = '#e8e8e8';
  const A = ['Smart Dispense Detergent', 'Smart Dispense Softener', 'PreWash', 'More Water', 'Extra Rinse'], B = ['Timed Dry', 'Dewrinkle', 'Wash Complete', 'More Dry', 'Wrinkle Care'];
  for (let i = 0; i < 5; i++) { const y = h * (0.38 + i * 0.105); c.textAlign = 'left'; c.fillText(A[i], w * 0.65, y); c.textAlign = 'right'; c.fillText(B[i], w * 0.96, y); }
}
function drawOvenPanel(c, w, h) {                     // Frigidaire Gallery wall oven: black glass with a small lit display in the middle
  c.fillStyle = '#050607'; c.fillRect(0, 0, w, h);
  const dw = h * 1.75, dh = h * 0.62, x0 = (w - dw) / 2, y0 = (h - dh) / 2;
  c.fillStyle = '#1b2026'; c.fillRect(x0, y0, dw, dh);
  c.fillStyle = '#f4f6f8'; c.textAlign = 'center'; c.textBaseline = 'middle';
  c.font = `${Math.round(h * 0.36)}px Helvetica, Arial, sans-serif`; c.fillText('6:04', w / 2, h / 2 + 1);
  c.strokeStyle = '#d7dadd'; c.lineWidth = 1.5;
  for (const sx of [-1, 1]) for (const k of [-1, 0, 1]) { c.beginPath(); c.arc(w / 2 + sx * (dw / 2 + h * 0.3), h / 2 + k * h * 0.2, h * 0.055, 0, Math.PI * 2); c.stroke(); }
}
function drawCooktop(c, w, h) {                       // LG CBIH3013BE zone markings, seen from above with the front at the bottom
  c.fillStyle = '#0b0b0c'; c.fillRect(0, 0, w, h);
  const X = (px) => (px - 12) / 566 * w, Y = (py) => (py - 8) / 388 * h, S = w / 566;
  ink(c, '#85888b', 1.5);
  for (const [x, y, r] of [[122, 101, 58], [327, 138, 91], [128, 275, 67], [480, 262, 60]]) {
    c.beginPath(); c.arc(X(x), Y(y), r * S, 0, Math.PI * 2); c.stroke();
    for (const [dx, dy] of [[1, 0], [0, 1]]) { c.beginPath(); c.moveTo(X(x) - dx * 5 * S, Y(y) - dy * 5 * S); c.lineTo(X(x) + dx * 5 * S, Y(y) + dy * 5 * S); c.stroke(); }   // centre cross
  }
  c.textBaseline = 'middle'; c.textAlign = 'center';
  c.fillStyle = '#e2392c'; c.font = `bold ${Math.round(11 * S)}px Helvetica, Arial, sans-serif`;
  for (const x of [262, 296, 330, 364]) c.fillText('5', X(x), Y(308));                         // one power level per zone
  c.fillStyle = '#a4a7aa'; c.font = `${Math.round(6.5 * S)}px Helvetica, Arial, sans-serif`;
  for (let i = 0; i < 10; i++) c.fillText(String(i), X(250 + i * 11.4), Y(328));              // level row
  c.fillText('Boost', X(374), Y(328));
  ink(c, '#a4a7aa', 1);
  for (const x of [262, 296, 330, 364]) { c.beginPath(); c.moveTo(X(x - 9), Y(317)); c.lineTo(X(x + 9), Y(317)); c.stroke(); }
  for (const x of [256, 284, 340, 368]) { c.beginPath(); c.arc(X(x), Y(343), 3.2 * S, 0, Math.PI * 2); c.stroke(); }   // power, lock, timer, pause
  c.fillText('0:00', X(312), Y(343));
  c.fillStyle = '#b9bcbf'; c.textAlign = 'left';
  c.font = `bold ${Math.round(11 * S)}px Helvetica, Arial, sans-serif`; c.fillText('LG', X(30), Y(378));
  c.textAlign = 'right'; c.font = `${Math.round(7.5 * S)}px Helvetica, Arial, sans-serif`; c.fillText('ThinQ', X(562), Y(378));
  c.textAlign = 'left'; c.font = `${Math.round(5.5 * S)}px Helvetica, Arial, sans-serif`; c.fillText('INDUCTION', X(26), Y(22));
}
function drawDispenser(c, w, h) {                     // Frigidaire Gallery in-door display: silver panel, white temperatures
  const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, '#8f9499'); g.addColorStop(1, '#7c8186');
  c.fillStyle = g; c.fillRect(0, 0, w, h);
  c.fillStyle = '#ffffff'; c.textAlign = 'center'; c.textBaseline = 'middle';
  c.font = `${Math.round(h * 0.3)}px Helvetica, Arial, sans-serif`;
  c.fillText('0°', w * 0.3, h * 0.36); c.fillText('37°', w * 0.7, h * 0.36);
  c.font = `${Math.round(h * 0.085)}px Helvetica, Arial, sans-serif`;
  const L = ['Water', 'Cubes', 'Crush', 'Light', 'Lock'];
  for (let i = 0; i < 5; i++) c.fillText(L[i], w * (0.14 + i * 0.18), h * 0.78);
}
function drawBeverage(c, w, h) {                      // what shows through the glass door: lit shelves of cans
  const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, '#16222e'); g.addColorStop(1, '#070b10');
  c.fillStyle = g; c.fillRect(0, 0, w, h);
  const rows = 5, top = h * 0.09, rh = (h * 0.9) / rows;
  for (let r = 0; r < rows; r++) {
    const y1 = top + (r + 1) * rh - 6, ch = rh * 0.66, cw = w / 9.4;
    for (let k = 0; k < 9; k++) {
      const x = w * 0.02 + k * (cw + 1.2), redCan = r % 2 === 0;
      const cg = c.createLinearGradient(x, 0, x + cw, 0);
      cg.addColorStop(0, redCan ? '#4a0d10' : '#0d2450'); cg.addColorStop(0.45, redCan ? '#b3212a' : '#2a62c4'); cg.addColorStop(1, redCan ? '#3a0a0c' : '#0a1b3d');
      c.fillStyle = cg; c.fillRect(x, y1 - ch, cw, ch);
      c.fillStyle = '#9aa0a6'; c.fillRect(x + 1, y1 - ch - 2, cw - 2, 3);
    }
    c.fillStyle = '#c9cdd1'; c.fillRect(0, y1, w, 3);
    c.fillStyle = '#20262c'; c.fillRect(0, y1 + 3, w, 3);
  }
  c.fillStyle = '#0a0c0e'; c.fillRect(0, 0, w, top * 0.8);
  c.fillStyle = '#e9e9e9'; c.font = 'bold 15px Helvetica, Arial, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('Hisense', w / 2, top * 0.4);
}
function drawFan(c, w, h) {                           // round fan guard on the water heater's heat pump section
  c.fillStyle = '#8f9192'; c.fillRect(0, 0, w, h);
  c.fillStyle = '#17181a'; c.beginPath(); c.arc(w / 2, h / 2, w * 0.46, 0, Math.PI * 2); c.fill();
  ink(c, '#55585b', 3);
  for (const r of [0.12, 0.22, 0.32, 0.42]) { c.beginPath(); c.arc(w / 2, h / 2, w * r, 0, Math.PI * 2); c.stroke(); }
  for (let k = 0; k < 12; k++) { const a = k * Math.PI / 6; c.beginPath(); c.moveTo(w / 2 + Math.cos(a) * w * 0.06, h / 2 + Math.sin(a) * w * 0.06); c.lineTo(w / 2 + Math.cos(a + 0.5) * w * 0.44, h / 2 + Math.sin(a + 0.5) * w * 0.44); c.stroke(); }
}
function drawHeaterPanel(c, w, h) {
  c.fillStyle = '#131416'; c.fillRect(0, 0, w, h);
  c.fillStyle = '#24313a'; c.fillRect(w * 0.14, h * 0.1, w * 0.72, h * 0.3);
  c.fillStyle = '#9fd8ff'; c.font = 'bold 22px Helvetica, Arial, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('120°F', w / 2, h * 0.25);
  c.fillStyle = '#d9d9d9'; c.font = '9px Helvetica, Arial, sans-serif';
  for (const [i, t] of ['Energy Saver', 'Heat Pump', 'High Demand', 'Electric', 'Vacation'].entries()) c.fillText(t, w / 2, h * (0.5 + i * 0.09));
}
const roundBadge = (bg, fg, text, font) => (c, w, h) => {
  c.fillStyle = bg; c.beginPath(); c.arc(w / 2, h / 2, w / 2 - 1, 0, Math.PI * 2); c.fill();
  c.fillStyle = fg; c.font = font; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(text, w / 2, h / 2 + 1, w - 10);
};
function printMat(key, w, h, draw, rough = 0.12, metal = 0.3) {      // a printed, unlit surface (cooktop glass, fan guard)
  if (!M[key]) { M[key] = new THREE.MeshStandardMaterial({ map: canvasTex(key, w, h, draw), roughness: rough, metalness: metal }); M[key].name = 'Equip ' + key; }
  return M[key];
}

// ---------------------------------------------------------------- builders
// Each returns a THREE.Group in inches (local frame above). s = item.size = [w, h, d].
// Proportions, handles, controls and finishes follow the makers' product photos; overall sizes are the spec sheet sizes.
// Ceiling fan (owner, 11/19/2026). Local inches: origin at the canopy on the ceiling, everything hangs below it
// (negative y). size = [blade sweep, canopy to blade plane]; it.slope = ceiling rise per foot toward local +z (north).
// The blades are a separate "rotor" that buildEquipment keeps apart from the bake, so the walkthrough can spin them.
function ceilingFanGeneric(s, it) {
  const [sweep, drop] = s, g = new THREE.Group();
  const black = mat('fan matte black', 0x1b1c1d, 0.55, 0.25), oak = mat('fan blade oak', 0xb89468, 0.6, 0);
  const opal = mat('fan light opal', 0xf4f1ea, 0.4, 0, { emissive: 0xfff3dc, emissiveIntensity: 0.25 });
  const cnp = new THREE.Group(); cnp.rotation.x = Math.atan(-(it.slope || 0)); g.add(cnp);
  cyl(cnp, 2.9, 3.6, black, 0, -1.3, 0, 'y', 28, 2.6);                 // canopy, its top tucked half an inch into the ceiling
  const motorTop = -drop + 2.6;
  cyl(g, 0.5, Math.max(0.1, -2.6 - motorTop), black, 0, (motorTop - 2.6) / 2, 0, 'y', 12);   // downrod from the ball joint
  cyl(g, 1.2, 1.4, black, 0, -2.4, 0, 'y', 16);                         // ball joint
  cyl(g, 1.6, 1.0, black, 0, motorTop + 0.5, 0, 'y', 16);              // coupler
  cyl(g, 5.2, 2.6, black, 0, -drop + 1.3, 0, 'y', 36, 5.6);            // flat DC motor housing above the blades
  cyl(g, 5.6, 1.4, black, 0, -drop - 0.7, 0, 'y', 36, 4.6);             // and below them
  if (it.light) { cyl(g, 4.4, 0.8, black, 0, -drop - 1.7, 0, 'y', 32); cyl(g, 4.0, 0.5, opal, 0, -drop - 2.25, 0, 'y', 32); }
  const rotor = new THREE.Group(); rotor.name = 'rotor';
  const n = it.blades || 3, len = sweep / 2 - 5.2, bw = Math.min(5.5, 3.2 + sweep / 24);
  for (let k = 0; k < n; k++) {
    const arm = new THREE.Group(); arm.rotation.y = (k / n) * Math.PI * 2; rotor.add(arm);
    box(arm, 3.2, 0.5, 1.6, black, 5.6 + 1.2, 0, 0);                    // blade iron
    const b = box(arm, len, 0.3, bw, oak, 5.6 + len / 2, 0, 0); b.rotation.x = THREE.MathUtils.degToRad(12);   // pitched blade
  }
  rotor.userData.hub = [0, -drop, 0];
  g.userData.rotor = rotor;
  return g;
}

// it.style picks the owner's chosen fan (12/11/2026), after the maker's photos and spec sheets; no style = the old generic fan.
//   simple:  Minka Aire Simple (F786/F787): coal, slim motor, three slim propeller blades of coal ABS, 14 degrees
//   concept: Minka Aire Concept IV 54 (F465L-CL): coal, wide low drum with an etched opal light flush in its bottom, three coal metal paddles
//   dyno:    Minka Aire Dyno XL 60 (F1001-CL): coal, flat motor, five coal plywood blades 23.5 x 5.4 in, 12 degrees, etched lens 7 in across
//   koa:     Minka Aire Twist 52 (F678L-DK): a distressed koa egg shaped body drawn up into the downrod, three wide koa blades twisting out of its shoulder, flat LED lens underneath
//   barn:    Minka Aire Barn 65 (F864L-HBZ): heirloom bronze windmill, ten barnwood slats on bronze arms off a ring, clear ribbed glass light
const FAN_STYLE = {
  simple:  { body: 0x232425, blade: 0x26272a, bladeRough: 0.45, motorR: 3.6, motorH: 2.4, capR: 2.6, nb: 3, pitch: 14, prop: true },
  concept: { body: 0x232425, blade: 0x2a2b2d, bladeRough: 0.4, bladeMetal: 0.35, motorR: 7.2, motorH: 3.0, capR: 0, nb: 3, pitch: 14, paddle: [5.0, 6.4], lens: 6.2 },
  dyno:    { body: 0x232425, blade: 0x2b2c2e, bladeRough: 0.6, motorR: 5.4, motorH: 2.6, capR: 0, nb: 5, pitch: 12, paddle: [5.39, 5.39], bladeLen: 23.5, lens: 3.5 },
  koa:     { body: 0x7d5a40, bodyRough: 0.5, bodyMetal: 0.05, blade: 0x8b6646, bladeRough: 0.55, nb: 3, twist: true },   // Minka Aire Twist 52, distressed koa (owner 12/12/2026): see twistFan
  barn:    { body: 0x554a3c, bodyRough: 0.5, bodyMetal: 0.55, blade: 0xa89f91, bladeRough: 0.85, motorR: 4.6, motorH: 4.0, capR: 0, nb: 10, pitch: 26, slat: true, glass: true },
};
function bladeGeo(len, w0, w1, prop) {               // a flat blade in its own plane, root at x = 0, tip at x = len, rounded tip
  const sh = new THREE.Shape();
  if (prop) {                                         // propeller: narrow neck, widest a third out, tapering to a rounded tip, swept back
    sh.moveTo(0, -0.9); sh.bezierCurveTo(len * 0.25, -2.8, len * 0.45, -2.9, len * 0.8, -2.0);
    sh.quadraticCurveTo(len * 1.0, -1.4, len * 0.98, 0.2); sh.quadraticCurveTo(len * 0.9, 1.3, len * 0.6, 1.5);
    sh.bezierCurveTo(len * 0.35, 1.9, len * 0.15, 1.4, 0, 0.9); sh.lineTo(0, -0.9);
  } else {
    const r = Math.min(w1 / 2, 2.0);
    sh.moveTo(0, -w0 / 2); sh.lineTo(len - r, -w1 / 2); sh.quadraticCurveTo(len, -w1 / 2, len, -w1 / 2 + r);
    sh.lineTo(len, w1 / 2 - r); sh.quadraticCurveTo(len, w1 / 2, len - r, w1 / 2); sh.lineTo(0, w0 / 2); sh.lineTo(0, -w0 / 2);
  }
  const geo = new THREE.ExtrudeGeometry(sh, { depth: 0.28, bevelEnabled: false, curveSegments: 10 });
  geo.translate(0, 0, -0.14); geo.rotateX(-Math.PI / 2);    // shape's y becomes local z: the blade lies flat in the x-z plane
  return geo;
}
// Barn 65 (maker's photos): the ten slats hang in five pairs. Each pair shares one bronze bracket off the motor's side:
// two arched straps, one rising over and down onto the upper slat, one curving out and down onto the lower slat, each
// landing on a small dark bronze block screwed to the slat's top face. The two slats of a pair sit 18 degrees either side
// of the bracket (so all ten are evenly spaced in plan), all at one height. Sizes are read off the photos.
function paddleGeo(len) {                             // Barn slat: a pointed root, widening to about 6 in two thirds out, a round end
  const sh = new THREE.Shape();
  sh.moveTo(0, 0); sh.lineTo(2.2, -1.9); sh.bezierCurveTo(len * 0.45, -2.6, len * 0.75, -3.3, len * 0.9, -2.9);
  sh.quadraticCurveTo(len, -2.2, len, 0); sh.quadraticCurveTo(len, 2.2, len * 0.9, 2.9);
  sh.bezierCurveTo(len * 0.75, 3.3, len * 0.45, 2.6, 2.2, 1.9); sh.lineTo(0, 0);
  const geo = new THREE.ExtrudeGeometry(sh, { depth: 0.3, bevelEnabled: false, curveSegments: 12 });
  geo.translate(0, 0, -0.15); geo.rotateX(-Math.PI / 2);
  return geo;
}
function barnPair(arm, sweep, st, body, bl, pitch) {
  const a = Math.PI / 10, R = st.motorR, r0 = 6.8, len = sweep / 2 - r0, rb = 10.6;
  const blk = mat('fan bracket block barn', 0x2e241b, 0.6, 0.4);
  const P = (r, y, t) => new THREE.Vector3(r * Math.cos(t), y, -r * Math.sin(t));
  box(arm, 0.9, 2.2, 1.7, body, R + 0.2, 0.9, 0);                        // the bracket's foot on the housing's side (maker's close up)
  for (const [side, yb, path] of [
    // All ten slats turn in one plane (owner 12/12/2026, checked against the maker's side view): they only look layered
    // because each is pitched steeply and laps its neighbour. One wishbone bracket per pair, both straps alike.
    [1, 0, [[R - 0.2, 1.4, 0], [6.6, 2.5, 0.25], [9.0, 2.0, 0.65], [rb, 0.8, 1]]],
    [-1, 0, [[R - 0.2, 1.4, 0], [6.6, 2.5, 0.25], [9.0, 2.0, 0.65], [rb, 0.8, 1]]],
  ]) {
    const pts = path.map(([r, y, f]) => P(r, y, side * a * f));
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal');
    const strap = new THREE.Shape(); strap.moveTo(-0.16, -0.65); strap.lineTo(0.16, -0.65); strap.lineTo(0.16, 0.65); strap.lineTo(-0.16, 0.65); strap.lineTo(-0.16, -0.65);
    add(arm, new THREE.ExtrudeGeometry(strap, { steps: 24, bevelEnabled: false, extrudePath: curve }), body, 0, 0, 0);   // flat bronze strap, about 1 1/4 in wide
    const sub = new THREE.Group(); sub.rotation.y = side * a; sub.position.y = yb; arm.add(sub);
    const b = add(sub, paddleGeo(len), bl, r0, 0, 0); b.rotation.x = pitch;
    const blkM = cyl(b, 1.0, 0.5, blk, rb - r0, 0.15 + 0.2, 0, 'y', 6); blkM.scale.x = 1.5;   // the dark six sided boss on the slat's top face, under the strap's end
  }
}
function lathe(g, m, prof, y0, seg = 40) {             // a turned solid: prof = [[radius, height], ...] from the bottom up
  return add(g, new THREE.LatheGeometry(prof.map(([r, y]) => new THREE.Vector2(r, y)), seg), m, 0, y0, 0);
}
// Twist 52 blade (maker's photos): about 5 1/2 in wide for most of its length, leaving the body's shoulder steeply pitched
// and high, twisting flat as it runs out, swept back a little, narrowing to a rounded tip that turns up slightly.
function twistBladeGeo(r0, len) {
  const N = 22, T = 0.3, pos = [], L = [], Tr = [];
  for (let i = 0; i <= N; i++) {
    const q = i / N, x = r0 + q * len;
    let c = q < 0.3 ? 4.4 + (5.6 - 4.4) * (q / 0.3) : 5.6 - (5.6 - 3.4) * Math.pow((q - 0.3) / 0.7, 1.6);
    if (q > 0.9) c *= Math.sqrt(Math.max(0.02, 1 - Math.pow((q - 0.9) / 0.1, 2)));
    const pt = THREE.MathUtils.degToRad(40 - 31 * Math.pow(q, 0.6));
    const yc = 1.5 * Math.pow(1 - q, 3) + (q > 0.8 ? 0.9 * Math.pow((q - 0.8) / 0.2, 2) : 0), zc = -2.2 * q * q;
    L.push([x, yc + Math.sin(pt) * c / 2, zc + Math.cos(pt) * c / 2]); Tr.push([x, yc - Math.sin(pt) * c / 2, zc - Math.cos(pt) * c / 2]);
  }
  const dn = (p) => [p[0], p[1] - T, p[2]], tri = (a, b, c) => pos.push(...a, ...b, ...c);
  for (let i = 0; i < N; i++) {
    const l0 = L[i], l1 = L[i + 1], t0 = Tr[i], t1 = Tr[i + 1];
    tri(t0, l0, l1); tri(t0, l1, t1);                                   // top
    tri(dn(t0), dn(l1), dn(l0)); tri(dn(t0), dn(t1), dn(l1));           // underside
    tri(dn(l0), dn(l1), l1); tri(dn(l0), l1, l0);                       // leading edge
    tri(dn(t0), t1, dn(t1)); tri(dn(t0), t0, t1);                       // trailing edge
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.computeVertexNormals();
  return geo;
}
function twistFan(s, it, st) {
  const [sweep, drop] = s, g = new THREE.Group(), h = -drop;          // h = the blade plane
  const body = mat(`fan body ${it.style}`, st.body, st.bodyRough, st.bodyMetal), bl = mat(`fan blade ${it.style}`, st.blade, st.bladeRough, 0);
  const cnp = new THREE.Group(); cnp.rotation.x = Math.atan(-(it.slope || 0)); g.add(cnp);
  cyl(cnp, 2.6, 3.0, body, 0, -1.0, 0, 'y', 32, 3.0);                  // small canopy, tucked into the ceiling
  cyl(g, 0.45, Math.max(0.1, -2.4 - (h + 5.8)), body, 0, (h + 5.8 - 2.4) / 2, 0, 'y', 14);   // downrod
  cyl(g, 1.0, 1.2, body, 0, -2.4, 0, 'y', 16);
  // egg shaped body drawn up into the downrod, about 7 1/2 in across
  lathe(g, body, [[3.1, -2.7], [3.1, -2.5], [3.5, -1.9], [3.75, -0.8], [3.6, 0.3], [3.0, 1.6], [2.0, 2.9], [1.1, 4.0], [0.7, 5.0], [0.55, 6.0]], h);
  const ring = mat('fan lens ring dark', 0x2a1f18, 0.5, 0.3);
  const lens = mat('fan etched lens', 0xeeebe4, 0.5, 0, it.light ? { emissive: 0xfff3dc, emissiveIntensity: 0.3 } : {});
  cyl(g, 2.95, 0.3, ring, 0, h - 2.84, 0, 'y', 40); cyl(g, 2.5, 0.3, lens, 0, h - 2.97, 0, 'y', 40);   // flat LED lens in a dark ring
  const rotor = new THREE.Group(); rotor.name = 'rotor';
  const r0 = 1.9, geo = twistBladeGeo(r0, sweep / 2 - r0);
  for (let k = 0; k < st.nb; k++) { const arm = new THREE.Group(); arm.rotation.y = (k / st.nb) * Math.PI * 2; rotor.add(arm); add(arm, geo, bl, 0, 0, 0); }
  rotor.userData.hub = [0, h, 0];
  g.userData.rotor = rotor;
  return g;
}
function ceilingFan(s, it) {
  const [sweep, drop] = s, g = new THREE.Group(), st = FAN_STYLE[it.style];
  if (!st) return ceilingFanGeneric(s, it);
  if (st.twist) return twistFan(s, it, st);
  const body = mat(`fan body ${it.style}`, st.body, st.bodyRough ?? 0.5, st.bodyMetal ?? 0.25);
  const bl = mat(`fan blade ${it.style}`, st.blade, st.bladeRough, st.bladeMetal || 0);
  const cnp = new THREE.Group(); cnp.rotation.x = Math.atan(-(it.slope || 0)); g.add(cnp);
  cyl(cnp, 3.0, 3.4, body, 0, -1.2, 0, 'y', 32, 3.25);              // canopy (6.5 in across), tucked into the ceiling
  const mTop = -drop + st.motorH * 0.6, mBot = mTop - st.motorH;
  cyl(g, 0.38, Math.max(0.1, -2.6 - mTop), body, 0, (mTop - 2.6) / 2, 0, 'y', 12);   // 3/4 in downrod
  cyl(g, 1.1, 1.3, body, 0, -2.4, 0, 'y', 16);                          // ball
  cyl(g, 1.4, 1.0, body, 0, mTop + 0.5, 0, 'y', 16);                    // coupler
  if (st.prop) {                                                         // Simple: a slim can, rounded off below
    cyl(g, st.motorR * 0.8, st.motorH, body, 0, (mTop + mBot) / 2, 0, 'y', 32, st.motorR);
    const cap = add(g, new THREE.SphereGeometry(st.motorR, 32, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), body, 0, mBot, 0); cap.scale.y = 0.45;
    if (it.light) {                                                      // built in LED / light kit (owner 12/12/2026): a short collar and a 5 in etched glass under the cap
      const lz = mBot - st.motorR * 0.45 + 0.3;
      const etched = mat('fan kit etched glass', 0xf1eee6, 0.45, 0, { emissive: 0xfff0d8, emissiveIntensity: 0.3 });
      cyl(g, 2.7, 1.0, body, 0, lz - 0.5, 0, 'y', 28);
      cyl(g, 2.5, 1.6, etched, 0, lz - 1.8, 0, 'y', 28, 2.2);
    }
  } else if (st.glass) {                                                 // Barn: drum, a band, then the clear ribbed glass light under it
    // maker's close up: a stepped bell, a cone off the downrod, a short step, a flared shoulder, a straight drum the
    // brackets bolt to, then a wider band that holds a shallow frosted glass dome (no finial)
    const hb = (mTop + mBot) / 2 - st.motorH * 0.1;                      // the blade plane
    lathe(g, body, [[5.5, -2.9], [5.7, -2.7], [5.7, -1.7], [5.3, -1.5], [4.7, -1.4], [4.6, -1.2], [4.6, 2.2], [4.3, 2.6], [3.3, 3.4], [3.3, 4.0], [3.0, 4.3], [1.3, 6.2], [0.9, 6.6], [0.9, 7.6]], hb);
    const glass = mat('fan frosted dome', 0xf3eee2, 0.45, 0, it.light ? { emissive: 0xfff0d8, emissiveIntensity: 0.25 } : {});
    const dome = add(g, new THREE.SphereGeometry(4.7, 40, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), glass, 0, hb - 2.8, 0); dome.scale.y = 0.3;
  } else {                                                               // Concept IV and Dyno XL: a low drum with the light lens flush under it
    cyl(g, st.motorR * 0.92, st.motorH, body, 0, (mTop + mBot) / 2, 0, 'y', 48, st.motorR);
    const lens = mat('fan etched lens', 0xeeebe4, 0.5, 0, it.light ? { emissive: 0xfff3dc, emissiveIntensity: 0.3 } : {});
    cyl(g, st.lens, 0.5, lens, 0, mBot - 0.25, 0, 'y', 40, st.lens * 0.96);
  }
  const rotor = new THREE.Group(); rotor.name = 'rotor';
  const n = st.nb, pitch = THREE.MathUtils.degToRad(st.pitch);
  for (let k = 0; k < n; k++) {
    const arm = new THREE.Group(); arm.rotation.y = (k / n) * Math.PI * 2; rotor.add(arm);
    if (st.slat) {                                                       // Barn: see barnPair (two slats per bracket)
      if (k % 2 === 0) barnPair(arm, sweep, st, body, bl, pitch);
    } else if (st.prop) {
      const r0 = st.motorR - 0.6, len = sweep / 2 - r0;
      const b = add(arm, bladeGeo(len, 0, 0, true), bl, r0, 0, 0); b.rotation.x = pitch;
    } else {                                                             // paddles on a short iron from under the drum's rim
      const len = st.bladeLen || (sweep / 2 - st.motorR + 0.5), r0 = sweep / 2 - len;
      box(arm, Math.max(1.5, r0 - st.motorR + 2.5), 0.4, 1.4, body, st.motorR - 1.0 + Math.max(1.5, r0 - st.motorR + 2.5) / 2, 0, 0);
      const b = add(arm, bladeGeo(len, st.paddle[0], st.paddle[1], false), bl, r0, 0, 0); b.rotation.x = pitch;
    }
  }
  rotor.userData.hub = [0, (mTop + mBot) / 2 - st.motorH * 0.1, 0];
  g.userData.rotor = rotor;
  return g;
}
const BUILD = {
  // Hansgrohe ShowerSelect thermostatic trim for 2 functions, square (15763821, brushed nickel), on an iBox Universal Plus
  // rough. 155 mm square plate; two round on/off push buttons side by side in the upper half (rain head, handheld); the
  // thermostat below them: a round collar with the temperature scale and the 100 F safety stop, and a plain round knob.
  shower_thermostat(s) {
    const [W, H] = s, g = new THREE.Group(), bn = brushedNickel(), dk = mat('trim recess grey', 0x6d6f70, 0.45, 0.6);
    const plate = new THREE.ExtrudeGeometry(rrShape(W, H, 0.18), { depth: 0.32, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.06, bevelSegments: 3 });
    add(g, plate, bn, 0, H / 2, 0);
    for (const bx of [-0.72, 0.72]) {                                                     // the two Select buttons, slightly proud
      cyl(g, 0.62, 0.1, dk, bx, H / 2 + 1.05, 0.44, 'z', 40);
      cyl(g, 0.56, 0.3, bn, bx, H / 2 + 1.05, 0.6, 'z', 40);
      box(g, 0.34, 0.05, 0.02, dk, bx, H / 2 + 1.05, 0.76);                                // the printed outlet symbol
    }
    cyl(g, 1.18, 0.55, bn, 0, H / 2 - 1.05, 0.62, 'z', 48);                                // collar with the scale
    ring(g, 1.18, 0.05, dk, 0, H / 2 - 1.05, 0.9, 'z', 48);
    add(g, new THREE.LatheGeometry([[0, 0], [0.82, 0], [0.86, 0.1], [0.86, 1.55], [0.8, 1.68], [0, 1.72]].map(([r, y]) => new THREE.Vector2(r, y)), 48), bn, 0, H / 2 - 1.05, 0.9).rotation.x = Math.PI / 2;
    box(g, 0.12, 0.34, 0.05, mat('safety stop red', 0xb8352a, 0.4, 0.1), 0, H / 2 - 1.05 + 1.0, 0.92);   // 100 F stop mark
    return g;
  },
  // Hansgrohe Unica S 24 in wall bar (28632820) with its 63 in Techniflex hose, a round wall outlet under it, and the
  // Raindance Select S 120 3-jet handshower (04529820, 2.0 gpm), all brushed nickel. s = [w, h, d]; it.holder_in is the
  // slider's height above the item's base (the wall outlet sits at the base).
  hand_shower(s, it = {}) {
    const g = new THREE.Group(), bn = brushedNickel(), wh = mat('handshower face', 0xe9e9e6, 0.35, 0.05), hose = mat('shower hose', 0xc8cacc, 0.22, 0.9);
    const B0 = 4.0, B1 = B0 + 24, HZ = it.holder_in || 21;                                 // bar ends and holder height, inches up
    cyl(g, 0.85, 0.75, bn, 0, 0, 0.38, 'z', 40);                                          // wall outlet: round rose and the elbow
    cyl(g, 0.34, 0.9, bn, 0, -0.2, 0.9, 'y', 20);
    for (const by of [B0, B1]) {                                                            // bar brackets
      cyl(g, 0.7, 0.35, bn, 0, by, 0.18, 'z', 40);
      cyl(g, 0.35, 1.25, bn, 0, by, 0.95, 'z', 24);
    }
    cyl(g, 0.43, B1 - B0, bn, 0, (B0 + B1) / 2, 1.55, 'y', 28);                            // the 22 mm rod, about 1 1/2 in off the wall
    // slider and its tilted cradle
    cyl(g, 0.62, 1.6, bn, 0, HZ, 1.55, 'y', 32);
    const cr = new THREE.Group(); cr.position.set(0, HZ, 2.4); cr.rotation.x = 0.42; g.add(cr);
    cyl(cr, 0.7, 1.0, bn, 0, 0, 0.3, 'y', 32);
    box(cr, 0.6, 0.5, 0.9, bn, 0, -0.05, -0.35);
    // the handshower in the cradle: handle along its own +y, round head at the top, spray face toward +z
    const hs = new THREE.Group(); hs.position.set(0, HZ - 4.2, 2.55); hs.rotation.x = 0.42; g.add(hs);
    add(hs, new THREE.LatheGeometry([[0, 0], [0.5, 0], [0.55, 0.3], [0.52, 1.2], [0.5, 3.0], [0.56, 4.6], [0.66, 5.6], [0.7, 6.0], [0, 6.05]].map(([r, y]) => new THREE.Vector2(r, y)), 32), bn, 0, 0, 0);
    const head = new THREE.Group(); head.position.set(0, 6.0 + 2.2, 0); hs.add(head);
    add(head, new THREE.LatheGeometry([[0, -0.55], [2.2, -0.55], [2.375, -0.4], [2.375, 0.3], [2.25, 0.5], [0, 0.55]].map(([r, y]) => new THREE.Vector2(r, y)), 64), bn, 0, 0, 0).rotation.x = Math.PI / 2;
    cyl(head, 2.0, 0.06, wh, 0, 0, 0.56, 'z', 64);                                         // white silicone spray disc
    ring(head, 1.0, 0.05, bn, 0, 0, 0.6, 'z', 48);                                         // the three jet rings
    ring(head, 1.55, 0.04, bn, 0, 0, 0.6, 'z', 48);
    cyl(head, 0.62, 0.12, bn, 0, 2.3, 0.2, 'z', 32).scale.set(1, 1, 1);                    // Select button on the top edge
    // hose: from the wall outlet's elbow, down in a loose loop and up into the bottom of the handle
    g.updateMatrixWorld(true);
    const end = new THREE.Vector3(0, -0.3, 0).applyMatrix4(hs.matrixWorld.clone().premultiply(new THREE.Matrix4().copy(g.matrixWorld).invert()));
    const pts = [V(0, -0.6, 0.9), V(0.3, -5, 1.4), V(1.0, -13, 2.6), V(1.6, -17, 3.4), V(1.4, -14, 4.2), V(0.6, end.y - 9, end.z + 1.2), V(0.1, end.y - 3, end.z + 0.2), end];
    add(g, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 80, 0.33, 12), hose, 0, 0, 0);
    return g;
  },
  ceiling_fan: ceilingFan,
  inline_fan(s) {                  // EC mixed flow inline duct fan: black round body along the duct (local z, air out the front), collars (8 in unless given), mounting feet
    const [D, L, C = 8] = s, g = new THREE.Group(), R = D / 2, blk = mat('booster black', 0x202224, 0.5, 0.2);   // C: collar size, in
    cyl(g, R, L - 4.6, blk, 0, R, L / 2, 'z', 32);
    for (const z of [1.6, L - 1.6]) cyl(g, R - 0.7, 1.4, blk, 0, R, z + (z < L / 2 ? 0.7 : -0.7), 'z', 32, R - 1.6);
    for (const z of [0.5, L - 0.5]) cyl(g, C / 2 + 0.1, 1.0, galv(), 0, R, z, 'z', 24);
    ring(g, R + 0.1, 0.25, greyPlastic(), 0, R, L * 0.62, 'z', 36);
    box(g, 3.0, 1.4, 4.0, greyPlastic(), 0, D + 0.5, L * 0.45);              // terminal box on top
    box(g, 2.6, 2.0, 1.2, darkPlastic(), -R - 0.2, R, L * 0.7);              // speed control head on the room side
    return g;
  },
  zone_damper(s) {                 // 8 in round motorized damper: galvanized sleeve, bead rings, 24 V actuator on the side (room side, local -x)
    const [dia, L] = s, g = new THREE.Group(), r = dia / 2 + 0.15;
    cyl(g, r, L, galv(), 0, r, L / 2, 'z', 28);
    for (const z of [1.2, L - 1.2]) ring(g, r, 0.18, galv(), 0, r, z, 'z', 28);
    box(g, 2.4, 4.6, 3.6, mat('actuator grey', 0x5f6366, 0.5, 0.1), -r - 1.2, r, L / 2);
    box(g, 0.6, 1.2, 1.2, darkPlastic(), -r - 2.7, r + 1.0, L / 2);
    return g;
  },
  filter_box(s) {                  // inline duct filter box or media cabinet: galvanized box along local z with round collars each end, filter door on the side (local +x)
    const [dia, h, L, W] = s, g = new THREE.Group(), r = dia / 2 + 0.15, w = W || dia + 4, c = 2;
    box(g, w, h, L - 2 * c, galv(), 0, h / 2, L / 2);
    for (const z of [c / 2, L - c / 2]) cyl(g, r, c, galv(), 0, h / 2, z, 'z', 28);
    box(g, 0.3, h - 2, 2.2, mat('filter door', 0x4a4f52, 0.6, 0.3), w / 2 + 0.15, h / 2, L / 2);      // access door with the filter behind it
    box(g, 0.5, 0.8, 1.2, darkPlastic(), w / 2 + 0.45, h / 2, L / 2);                                 // latch
    return g;
  },
  hand_damper(s) {                 // round manual balancing damper: galvanized sleeve along local z, bead rings, quadrant and locking handle on top
    const [dia, L] = s, g = new THREE.Group(), r = dia / 2 + 0.12;
    cyl(g, r, L, galv(), 0, r, L / 2, 'z', 24);
    for (const z of [1.0, L - 1.0]) ring(g, r, 0.14, galv(), 0, r, z, 'z', 24);
    box(g, 2.2, 0.2, 1.6, galv(), 0, 2 * r + 0.1, L / 2);                              // quadrant plate
    box(g, 0.5, 0.45, 2.6, mat('damper handle', 0xc23b2a, 0.5, 0.1), 0.5, 2 * r + 0.42, L / 2);   // handle along the blade
    cyl(g, 0.32, 0.5, darkPlastic(), -0.6, 2 * r + 0.45, L / 2, 'y', 12);              // wing nut lock
    return g;
  },
  flow_regulator(s) {              // constant airflow regulator: galvanized sleeve along local z, bead rings, the white insert's rim and orange flap showing at the inlet, flow arrow label
    const [dia, L] = s, g = new THREE.Group(), r = dia / 2 + 0.12;
    cyl(g, r, L, galv(), 0, r, L / 2, 'z', 24);
    for (const z of [0.9, L - 0.9]) ring(g, r, 0.14, galv(), 0, r, z, 'z', 24);
    ring(g, r - 0.35, 0.22, whitePlastic(), 0, r, 0.15, 'z', 24);                            // insert rim at the inlet end
    box(g, dia * 0.55, 0.12, dia * 0.5, mat('regulator flap', 0xe0752a, 0.5, 0.05), 0, r, 0.6).rotation.x = 0.5;   // flap inside
    box(g, 2.6, 0.06, 1.2, whitePlastic(), 0, 2 * r + 0.03, L / 2);                        // label with the flow arrow
    box(g, 1.6, 0.08, 0.25, darkPlastic(), 0, 2 * r + 0.08, L / 2);
    return g;
  },
  litter_box(s, it = {}) {         // open, high sided cat litter box on a mat: grey plastic tub with a lower entry at the front, litter inside
    const [w, h, d] = s, g = new THREE.Group(), t = 0.35;
    const tub = mat('litter box grey', 0x8d969c, 0.55, 0.02), litter = mat('cat litter', 0xcbbfa6, 0.95, 0), matM = mat('litter mat', 0x3a3d40, 0.9, 0);
    const [mw, md] = it.mat || [w + 2, 16];
    box(g, mw, 0.3, md, matM, 0, 0.15, d + md / 2 - 1);                                  // mat in front, tucked 1 in under the box
    box(g, w, 0.4, d, tub, 0, 0.5, d / 2);                                               // floor
    box(g, w, h, t, tub, 0, 0.3 + h / 2, t / 2);                                         // back
    for (const x of [-w / 2 + t / 2, w / 2 - t / 2]) box(g, t, h, d, tub, x, 0.3 + h / 2, d / 2);   // sides
    const fh = 6;                                                                        // front wall is lower: the cat's way in
    box(g, w, fh, t, tub, 0, 0.3 + fh / 2, d - t / 2);
    for (const x of [-w / 2 + 3, w / 2 - 3]) box(g, 6 - t, h - fh, t, tub, x, 0.3 + fh + (h - fh) / 2, d - t / 2);   // front corners stay high
    box(g, w + 0.8, 0.5, 1.0, tub, 0, h + 0.3, 0.5);                                     // rolled rim on the back
    box(g, w - 2 * t, 0.2, d - 2 * t, litter, 0, 3.6, d / 2);                            // litter about 3 in deep
    return g;
  },
  // ---- electrical and low voltage (U-11 / U-12). Local frame: x along the wall, y up, z out of the wall; sizes in inches
  outlet(s, it = {}) {             // cover plate with a duplex face, a GFCI face with its test and reset buttons, a round 240 V face or a weatherproof in use cover
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, whitePlastic(), 0, h / 2, d / 2);
    if (it.wp) {                   // grey bubble cover over the GFCI
      box(g, w + 0.5, h + 0.6, 2.2, mat('in use cover', 0x9a9c9e, 0.5, 0), 0, h / 2, d + 1.1);
      return g;
    }
    if (it.volts === 240) { cyl(g, 1.05, 0.25, mat('receptacle face', 0xdedcd5, 0.5, 0), 0, h / 2, d + 0.12, 'z', 24); for (const x of [-0.45, 0.45]) box(g, 0.12, 0.5, 0.1, darkPlastic(), x, h / 2 + 0.25, d + 0.26); return g; }
    if (it.gfi) {
      box(g, 1.3, 2.6, 0.22, mat('receptacle face', 0xdedcd5, 0.5, 0), 0, h / 2, d + 0.11);
      for (const y of [h / 2 + 0.85, h / 2 - 0.85]) for (const x of [-0.22, 0.22]) box(g, 0.08, 0.32, 0.1, darkPlastic(), x, y, d + 0.25);
      box(g, 0.55, 0.22, 0.12, mat('gfci test', 0x3b3d40, 0.5, 0), 0, h / 2 + 0.12, d + 0.27);
      box(g, 0.55, 0.22, 0.12, whitePlastic(), 0, h / 2 - 0.15, d + 0.27);
      return g;
    }
    const n = it.gangs || 1;       // two gangs: a double duplex, four plugs
    for (let k = 0; k < n; k++) for (const y of [h / 2 + 0.75, h / 2 - 0.75]) {
      const cx = (k - (n - 1) / 2) * 1.81;
      box(g, 1.3, 1.05, 0.2, mat('receptacle face', 0xdedcd5, 0.5, 0), cx, y, d + 0.1);
      for (const x of [-0.22, 0.22]) box(g, 0.08, 0.32, 0.1, darkPlastic(), cx + x, y + 0.1, d + 0.22);
    }
    return g;
  },
  switch_plate(s, it = {}) {       // decora rockers, one per gang, 1.81 in apart; a smart paddle (Inovelli Blue) shows its thin LED bar on the left edge
    const [w, h, d] = s, g = new THREE.Group(), n = it.gangs || 1;
    box(g, w, h, d, whitePlastic(), 0, h / 2, d / 2);
    const bar = it.smart ? mat('switch led bar', 0x9fc6ff, 0.4, 0, { emissive: 0x5b8fd6, emissiveIntensity: 0.5 }) : null;
    for (let i = 0; i < n; i++) {
      const cx = (i - (n - 1) / 2) * 1.81;
      box(g, 1.3, 2.6, 0.3, mat('rocker', 0xf1f0ec, 0.45, 0), cx, h / 2, d + 0.15);
      if (bar) box(g, 0.08, 2.1, 0.04, bar, cx - 0.5, h / 2, d + 0.32);                 // LED bar just proud of the paddle face
    }
    return g;
  },
  // ---- lighting plan (owner, 11/29/2026)
  soft_panel(s) {                  // built in camera soft light: oak frame, deep opal diffuser glowing white (strip rows behind it)
    const [w, h, d] = s, g = new THREE.Group(), oak = mat('panel oak frame', 0xcbac84, 0.6, 0);
    const opal = mat('panel diffuser', 0xfbfaf6, 0.35, 0, { emissive: 0xfff8ee, emissiveIntensity: 0.55 });
    box(g, w - 0.3, h - 0.3, d - 0.25, darkPlastic(), 0, h / 2, (d - 0.25) / 2);                  // aluminium box on the wall, inside the oak
    for (const sx of [-1, 1]) box(g, 0.75, h, d, oak, sx * (w / 2 - 0.375), h / 2, d / 2);           // oak sides
    for (const sy of [0, 1]) box(g, w - 1.5, 0.75, d, oak, 0, sy ? h - 0.375 : 0.375, d / 2);        // oak top and bottom
    box(g, w - 1.5, h - 1.5, 0.12, opal, 0, h / 2, d - 0.2);                                       // diffuser, set back from the frame face
    return g;
  },
  cove(s, it = {}) {               // indirect light: a slim white ledge on the wall with a low upstand at its front edge, the LED strip in a corner channel behind it
    const [L, h, d] = s, g = new THREE.Group(), wht = mat('cove white', 0xf2efe8, 0.7, 0);
    const led = mat('cove led', 0xfff6e6, 0.4, 0, { emissive: 0xffe9c4, emissiveIntensity: 0.9 });
    box(g, L, 0.75, d, wht, 0, 0.375, d / 2);                                                      // shelf
    box(g, L, h - 0.75, 0.75, wht, 0, 0.75 + (h - 0.75) / 2, d - 0.375);                           // upstand at the front edge: hides the strip from below
    box(g, L, 0.75, 0.75, wht, 0, -0.375, 0.375);                                                  // cleat under the shelf, on the wall
    if (it.bar) {                  // lensed LED bars end to end on the shelf instead of the strip, each tipped its own way from straight up toward the room
      const n = it.bar.tilts.length, body = mat('light bar body', 0x9fa3a6, 0.45, 0.6);
      it.bar.tilts.forEach((tilt, i) => {
        const b = new THREE.Group(); b.position.set((i - (n - 1) / 2) * it.bar.pitch, 1.5, it.bar.out); b.rotation.x = THREE.MathUtils.degToRad(tilt); g.add(b);
        box(b, it.bar.len, 0.87, 0.87, body, 0, 0, 0);
        box(b, it.bar.len - 0.3, 0.1, 0.7, led, 0, 0.46, 0);
      });
      return g;
    }
    const ch = new THREE.Group(); ch.position.set(0, 0.75 + 0.3, 0.42); ch.rotation.x = Math.PI / 4; g.add(ch);
    box(ch, L - 1, 0.12, 0.6, led, 0, 0, 0);                                                       // strip in its corner channel, aimed up and out at 45 degrees
    return g;
  },
  closet_light(s) {                // slim enclosed LED bar on the wall over a closet door: white base, opal lens over its front, top and bottom
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, 0.7, whitePlastic(), 0, h / 2, 0.35);
    slab(g, w - 0.5, h - 0.5, d - 0.7, mat('closet light lens', 0xfbf8f1, 0.35, 0, { emissive: 0xfff3dc, emissiveIntensity: 0.4 }), 0, h / 2, 0.7 + (d - 0.7) / 2, 0.5);
    return g;
  },
  strip_light(s) {                 // under cabinet LED channel: aluminium with an opal lens on its underside
    const [L, h, d] = s, g = new THREE.Group();
    box(g, L, h, d, mat('channel aluminium', 0xc4c7ca, 0.4, 0.7), 0, h / 2, d / 2);
    box(g, L - 0.4, 0.06, d - 0.2, mat('strip lens', 0xfbf8f1, 0.35, 0, { emissive: 0xfff3dc, emissiveIntensity: 0.6 }), 0, -0.02, d / 2);
    return g;
  },
  sconce(s, it = {}) {             // wall sconce: small black back plate, short arm, linen drum shade over an E26 smart bulb
    const [w, h, d] = s, g = new THREE.Group(), blk = mat('sconce black', 0x1d1f21, 0.5, 0.4);
    if (it.style === 'alyssa') {
      // Capital Lighting Alyssa 651721AD, aged brass (master vanity, owner 12/12/2026): 20 1/2 in tall, 5 in wide, 5 in out.
      // A 5 in round plate in the middle, a short arm to a brass collar, and a faux alabaster glass cylinder (3 1/4 x 9 3/4 in)
      // above and below it with brass caps at the ends. Two E26 sockets. The glow sits at the collar (lights.js).
      const brass = mat('aged brass', 0xb08d57, 0.38, 1.0);
      const alab = mat('alabaster glass', 0xf4eee2, 0.35, 0, { emissive: 0xfff0d8, emissiveIntensity: 0.45 });
      const H = s[1], ZC = s[2] - 1.625, YC = H / 2, GL = (H - 1.0) / 2 - 0.25;
      cyl(g, 2.5, 0.75, brass, 0, YC, 0.375, 'z', 32);                                        // round plate over the box
      cyl(g, 0.4, ZC - 0.75, brass, 0, YC, 0.75 + (ZC - 0.75) / 2, 'z', 16);                   // arm out from the wall
      cyl(g, 1.75, 1.0, brass, 0, YC, ZC, 'y', 28);                                            // collar between the two glasses
      for (const sg of [1, -1]) {
        cyl(g, 1.625, GL, alab, 0, YC + sg * (0.5 + GL / 2), ZC, 'y', 32);                     // alabaster glass cylinder
        cyl(g, 1.72, 0.25, brass, 0, YC + sg * (0.5 + GL + 0.125), ZC, 'y', 32);               // brass end cap
      }
      return g;
    }
    if (it.style === 'bath') {
      // bathroom vanity light: satin brass (the bath hardware's brass), opal glass cylinders standing in cups on short arms.
      // The glass centre sits about 5 1/2 in up and 5 in out, where lights.js puts the sconce's light.
      const brass = it.finish === 'nickel' ? mat('bath nickel', 0xc6c7c6, 0.36, 0.45) : it.finish === 'hall_brass' ? mat('hall bath brass', 0xd2ae62, 0.34, 0.45) : mat('bath brass', 0xc9a465, 0.32, 1.0);   // nickel in the hall bath (owner 12/22/2026)
      const opal = mat('sconce opal glass', 0xf7f4ee, 0.25, 0, { emissive: 0xfff0d8, emissiveIntensity: 0.45 });
      const GZ = 4.8, GR = 1.9;
      const shades = [0];
      cyl(g, 2.4, 0.5, brass, 0, 2.9, 0.25, 'z', 32);                                          // round plate over the box
      for (const sx of shades) {
        cyl(g, 0.32, GZ - 0.5, brass, sx, 2.2, 0.5 + (GZ - 0.5) / 2, 'z', 16);                     // arm out from the wall
        cyl(g, 1.35, 0.8, brass, sx, 2.4, GZ, 'y', 28, 1.05);                                       // cup the glass stands in
        cyl(g, GR, 6.4, opal, sx, 2.8 + 3.2, GZ, 'y', 32);                                          // opal glass cylinder
        cyl(g, GR + 0.08, 0.25, brass, sx, 9.2 - 0.0, GZ, 'y', 32);                                 // thin brass rim on top
      }
      return g;
    }
    const shade = mat('sconce shade linen', 0xf1eadc, 0.8, 0, { emissive: 0xffe6c0, emissiveIntensity: 0.3 });
    box(g, 4.5, 4.5, 0.6, blk, 0, h * 0.35, 0.3);                                                  // back plate over the box
    box(g, 0.6, 0.6, d - w / 2, blk, 0, h * 0.35, (d - w / 2) / 2 + 0.6);                          // arm out from the wall
    cyl(g, w / 2, h * 0.62, shade, 0, h * 0.55, d - w / 2 + 0.6, 'y', 32, w / 2 * 0.92);           // drum shade
    return g;
  },
  porch_lantern(s) {               // outdoor wall lantern (Hue Lucca class): black box, frosted glass, top cap
    const [w, h, d] = s, g = new THREE.Group(), blk = mat('lantern black', 0x1a1b1d, 0.5, 0.4);
    const frost = mat('lantern glass', 0xf3efe6, 0.3, 0, { emissive: 0xffe6c0, emissiveIntensity: 0.35, transparent: true, opacity: 0.92 });
    box(g, w * 0.55, h * 0.45, 0.6, blk, 0, h * 0.5, 0.3);                                         // wall plate
    box(g, w, h * 0.66, d - 1.25, frost, 0, h * 0.45, 0.65 + (d - 1.25) / 2);                         // glass body
    box(g, w + 0.6, 0.8, d - 0.85, blk, 0, h * 0.82, 0.65 + (d - 0.85) / 2);                          // top cap
    box(g, w + 0.3, 0.5, d - 1.05, blk, 0, h * 0.06, 0.65 + (d - 1.05) / 2);                          // bottom rim
    return g;
  },
  roller_shade(s, it = {}) {       // motorized roller shade, outside mount: aluminium cassette at the head, fabric partly down, a hem bar
    const [w, h, d] = s, g = new THREE.Group(), drop = it.drop_in || 6;
    const cas = mat('shade cassette', 0xe6e4df, 0.5, 0.3);
    const fab = mat(it.blackout ? 'shade fabric blackout' : 'shade fabric', it.blackout ? 0xd9d4ca : 0xe9e4d8, 0.9, 0);
    box(g, w, h, d, cas, 0, h / 2, d / 2);
    // the fabric and hem bar are their own meshes (buildEquipment): E or a click lowers the shade to the sill (full_drop)
    // and raises it back. Fabric is one unit tall hanging from the roller, stretched to the drop; the hem rides its bottom.
    const fabric = new THREE.Group(), hem = new THREE.Group();
    box(fabric, w - 1.5, 1, 0.06, fab, 0, -0.5, d * 0.55);
    box(hem, w - 1.2, 0.6, 0.35, cas, 0, -0.3, d * 0.55);
    g.userData.shade = { fabric, hem, drop, full: it.full_drop || drop * 4 };
    return g;
  },
  boost_timer(s) {                 // ERV boost push button (Broan VBATHW class): white plate, one wide button, three small time lights above it
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, whitePlastic(), 0, h / 2, d / 2);
    box(g, 1.3, 1.9, 0.3, mat('rocker', 0xf1f0ec, 0.45, 0), 0, h / 2 - 0.45, d + 0.15);
    const led = mat('boost led', 0x8fd18a, 0.4, 0, { emissive: 0x3faa3a, emissiveIntensity: 0.35 });
    for (const x of [-0.45, 0, 0.45]) cyl(g, 0.12, 0.12, led, x, h / 2 + 1.0, d + 0.06, 'z', 10);
    return g;
  },
  data_jack(s) {                   // two network keystones, no coax: the house has none (owner, 11/19/2026)
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, whitePlastic(), 0, h / 2, d / 2);
    for (const y of [h / 2 + 0.7, h / 2 - 0.7]) box(g, 0.62, 0.5, 0.15, darkPlastic(), 0, y, d + 0.07);
    return g;
  },
  wifi_ap(s) {                     // in-wall Wi-Fi access point (PLANNED): a plain rounded plate with one small light
    const [w, h, d] = s, g = new THREE.Group();
    slab(g, w, h, d, whitePlastic(), 0, h / 2, d / 2, 0.4);
    box(g, 0.5, 0.1, 0.1, mat('ap led', 0x5b9be8, 0.4, 0, { emissive: 0x3f86e0, emissiveIntensity: 0.6 }), 0, h * 0.82, d + 0.02);
    return g;
  },
  ceiling_ap(s) {                  // round ceiling access point: the item's z is the ceiling
    const [dia, t] = s, g = new THREE.Group();
    cyl(g, dia / 2, t, whitePlastic(), 0, -t / 2, 0, 'y', 40);
    return g;
  },
  camera(s) {                      // small wall camera (PLANNED): base plate and a short barrel looking out
    const [w, h, d] = s, g = new THREE.Group();
    cyl(g, w / 2, 1, whitePlastic(), 0, h / 2, 0.5, 'z', 32);
    cyl(g, w * 0.34, d - 1, whitePlastic(), 0, h / 2, 1 + (d - 1) / 2, 'z', 32);
    cyl(g, w * 0.24, 0.12, darkPlastic(), 0, h / 2, d + 0.04, 'z', 24);
    return g;
  },
  starlink(s, it = {}) {           // Starlink dish on a steel post in the yard (PLANNED). Origin on the ground under it, tilted to the front
    const [w, l, t] = s, g = new THREE.Group(), tilt = new THREE.Group(), [h, dia] = it.post;
    const blk = mat('mount black', 0x1c1d1f, 0.55, 0.3);
    cyl(g, 5, 4, mat('post footing', 0x9a9994, 0.95, 0), 0, -1, 0, 'y', 28);                         // top of the concrete footing, 1 in proud
    cyl(g, dia / 2, h, blk, 0, h / 2, 0, 'y', 24);
    cyl(g, dia / 2 + 0.35, 5, greyPlastic(), 0, h - 3.5, 0, 'y', 24);                                // Starlink's pipe adapter
    tilt.position.y = h + 0.6; tilt.rotation.x = THREE.MathUtils.degToRad(it.tilt || 0); g.add(tilt);
    box(tilt, 3.6, 1.2, 6, greyPlastic(), 0, -0.5, 0);
    column(tilt, w, t - 0.5, l, greyPlastic(), 0, (t - 0.5) / 2, 0, 1.2);                               // body
    column(tilt, w - 0.1, 0.5, l - 0.1, mat('dish face', 0xe6e7e6, 0.45, 0), 0, t - 0.25, 0, 1.2);      // white face
    return g;
  },
  doorbell(s) {                    // wired video doorbell (PLANNED): a dark slim body, a lens and a round button
    const [w, h, d] = s, g = new THREE.Group();
    slab(g, w, h, d, darkPlastic(), 0, h / 2, d / 2, 0.4);
    cyl(g, 0.42, 0.12, greyPlastic(), 0, h * 0.78, d + 0.04, 'z', 24);
    cyl(g, 0.55, 0.12, whitePlastic(), 0, h * 0.25, d + 0.04, 'z', 24);
    return g;
  },
  smoke_alarm(s) {                 // round alarm under the ceiling: the item's z is the ceiling, the body hangs below it
    const [dia, t] = s, g = new THREE.Group();
    cyl(g, dia / 2, t, whitePlastic(), 0, -t / 2, 0, 'y', 32);
    cyl(g, dia * 0.28, 0.2, greyPlastic(), 0, -t - 0.1, 0, 'y', 24);
    return g;
  },
  smoke_alarm_wall(s) {            // the same alarm on a wall: the item's point is its centre on the wall face
    const [dia, t] = s, g = new THREE.Group();
    cyl(g, dia / 2, t, whitePlastic(), 0, 0, t / 2, 'z', 32);
    cyl(g, dia * 0.28, 0.2, greyPlastic(), 0, 0, t + 0.1, 'z', 24);
    return g;
  },
  can_light(s, it = {}) {          // slim LED wafer downlight: the item's z is the ceiling; tilted to the ceiling's slope like a fan canopy
    const [dia, t] = s, g = new THREE.Group(), tilt = new THREE.Group();
    tilt.rotation.x = Math.atan(-(it.slope || 0)); g.add(tilt);
    const lens = mat('wafer lens', 0xfbf8f1, 0.35, 0, { emissive: 0xfff3dc, emissiveIntensity: 0.35 });
    cyl(tilt, dia / 2, t, whitePlastic(), 0, 0.1 - t / 2, 0, 'y', 40);                 // flat trim ring, its top tucked 0.1 in into the drywall
    cyl(tilt, dia / 2 - 0.6, 0.12, lens, 0, 0.1 - t, 0, 'y', 40);                    // flat lens, 1/16 in proud of the trim so the faces never share a plane
    return g;
  },
  globe_pendant(s, it) {           // LUSA Lumo: the item's z is the ceiling. Brass canopy on the slope, black cord, brass rod and cap, frosted globe; the cord hangs plumb
    const g = new THREE.Group(), tilt = new THREE.Group(), R = it.globe / 2, top = -s[1] + it.globe, [cw, ct] = it.canopy;
    const metal = mat('vintage brass', 0x8d7a48, 0.42, 1), opal = mat('pendant opal', 0xf3f0ea, 0.45, 0);
    tilt.rotation.x = Math.atan(-(it.slope || 0)); g.add(tilt);
    cyl(tilt, cw / 2, ct, metal, 0, 0.05 - ct / 2, 0, 'y', 40);
    cyl(g, 0.3, 0.9, metal, 0, -ct - 0.35, 0, 'y', 16);                               // cord grip
    cyl(g, 0.1, -ct - top - it.rod, mat('pendant cord', 0x17171a, 0.8, 0), 0, (top + it.rod - ct) / 2, 0, 'y', 8);
    cyl(g, 0.3, it.rod, metal, 0, top + it.rod / 2, 0, 'y', 20);
    cyl(g, 1.2, 0.55, metal, 0, top - 0.2, 0, 'y', 40, 2.45);                         // shallow cap on the glass
    add(g, new THREE.SphereGeometry(R, 48, 32), opal, 0, top - R, 0);
    return g;
  },
  ceiling_outlet(s) {              // a surface box under the garage trusses with a duplex outlet facing down
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, greyPlastic(), 0, -h / 2, 0);
    for (const x of [-0.9, 0.9]) box(g, 1.2, 0.12, 1.3, whitePlastic(), x, -h - 0.06, 0);
    return g;
  },
  light_box(s, it = {}) {          // round box behind a light that another part of the model draws: over the ceiling, or in the wall (wall: true)
    const [dia, t] = s, g = new THREE.Group(), tilt = new THREE.Group(), m = mat('device box', 0x2f63b8, 0.6, 0);
    if (it.wall) { cyl(g, dia / 2, t, m, 0, 0, -0.7 - t / 2, 'z', 24); return g; }
    tilt.rotation.x = Math.atan(-(it.slope || 0)); g.add(tilt);
    cyl(tilt, dia / 2, t, m, 0, 0.7 + t / 2, 0, 'y', 24);
    return g;
  },
  floor_box(s) {                   // flush brass cover in the slab
    const [w, t, d] = s, g = new THREE.Group();
    box(g, w, t, d, brass(), 0, t / 2, 0);
    for (const x of [-0.8, 0.8]) box(g, 0.9, 0.05, 1.4, darkPlastic(), x, t + 0.02, 0);
    return g;
  },
  tv_mount(s, it = {}) {           // generic low profile wall bracket: plate on the wall and two hanging arms
    const [w, h, d] = s, g = new THREE.Group(), blk = mat('mount black', 0x1c1d1f, 0.55, 0.3);
    box(g, w, 3, 0.25, blk, 0, h - 1.5, 0.13);
    box(g, w, 3, 0.25, blk, 0, 1.5, 0.13);
    for (const x of [-w / 2 + 3, w / 2 - 3]) box(g, 1.4, h, d, blk, x, h / 2, d / 2);
    if (it.tv) {                   // a flat TV hung on it: thin black bezel, dark glass, centred on the bracket
      const [tw, th, td] = it.tv;
      box(g, tw, th, td, mat('tv body', 0x111213, 0.45, 0.2), 0, h / 2, d + td / 2);
      box(g, tw - 0.6, th - 0.6, 0.06, mat('tv screen', 0x050607, 0.12, 0.1), 0, h / 2, d + td + 0.03);
    }
    return g;
  },
  breaker_panel(s, it = {}) {      // flush load centre: painted steel cover and door on the wall face, the tub hidden in the stud bay
    const [w, h, d] = s, g = new THREE.Group();
    const paintG = mat('panel grey', 0xb9bcbd, 0.45, 0.3), seam = mat('panel seam', 0x5a5d60, 0.6, 0.2);
    box(g, w, h, d * 0.6, paintG, 0, h / 2, d * 0.3);                                // trim cover
    box(g, w - 3, h - 4, d * 0.4, paintG, 0, h / 2, d * 0.6 + d * 0.2);              // door
    box(g, w - 2.6, 0.12, 0.06, seam, 0, 2, d + 0.03); box(g, w - 2.6, 0.12, 0.06, seam, 0, h - 2, d + 0.03);
    box(g, 0.6, 2.2, 0.35, seam, w / 2 - 2.4, h / 2, d + 0.15);                       // latch
    box(g, 3.2, 2.0, 0.04, mat('panel label', 0xeeeeea, 0.8, 0), -w / 4, h - 5, d + 0.02);
    return g;
  },
  wall_box(s, it = {}) {           // a device on the wall: white cover plate, a receptacle face or a sensor dome
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, whitePlastic(), 0, h / 2, d / 2);
    if (it.sensor) cyl(g, w * 0.3, 0.4, greyPlastic(), 0, h / 2, d + 0.2, 'z', 20);
    else for (const x of [-w / 4, w / 4]) box(g, 1.3, 1.8, 0.25, greyPlastic(), x, h / 2, d + 0.12);
    return g;
  },
  wall_oven_double(s) {            // Frigidaire Gallery GCWD3067AF: stainless doors with wide black windows, flat bar handles, black glass control strip
    const [w, h, d] = s, g = new THREE.Group(), k = h / 50.75;
    const cz = d - 1.7, face = d - 0.2, dz = (cz + face) / 2, dt = face - cz;
    box(g, w - 1.37, h - 1.9, cz, darkSteel(), 0, h / 2, cz / 2);                              // chassis in the 28.5 in cutout
    box(g, w, 0.5 * k, dt, steel(), 0, 0.25 * k, dz);                                        // bottom trim
    const lower = [0.55 * k, 22.4 * k], upper = [23.15 * k, 45.1 * k], py0 = 45.6 * k;
    for (const [ya, yb] of [[lower[1], upper[0]], [upper[1], py0]]) box(g, w - 0.6, yb - ya, 0.6, darkPlastic(), 0, (ya + yb) / 2, cz + 0.3);   // vent gaps
    for (const [y0, y1] of [lower, upper]) {
      slab(g, w, y1 - y0, dt, steel(), 0, (y0 + y1) / 2, dz, 0.12);                            // door
      const gy0 = y0 + 2.05 * k, gh = 16.5 * k;
      slab(g, w - 4.4, gh + 0.3, 0.1, graphiteDark(), 0, gy0 + gh / 2, face + 0.02, 0.12);     // window trim
      slab(g, w - 4.6, gh, 0.14, glass(), 0, gy0 + gh / 2, face + 0.06, 0.1);                  // window
      slab(g, w - 4.7, 1.5, 0.7, steelH(), 0, y1 - 1.5 * k, face + 1.75, 0.3);                 // flat bar handle
      for (const sx of [-1, 1]) box(g, 1.2, 0.9, 1.5, steelH(), sx * (w / 2 - 3.6), y1 - 1.5 * k, face + 0.75);
    }
    plate(g, 4.2, 0.95, labelMat('frigidaire badge', 256, 60, (c, cw, ch) => {
      c.strokeStyle = '#4a4d50'; c.lineWidth = 3; c.strokeRect(3, 3, cw - 6, ch - 6);
      c.fillStyle = '#3a3d40'; c.font = 'bold 30px Helvetica, Arial, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('FRIGIDAIRE', cw / 2, ch / 2 + 2, cw - 16);
    }), 0, lower[0] + 1.05 * k, face + 0.02);
    const ph = h - py0;
    slab(g, w, ph, dt, steel(), 0, py0 + ph / 2, dz, 0.12);                                    // control panel frame
    slab(g, w - 2.2, ph - 1.5, 0.1, glass(), 0, py0 + ph / 2, face + 0.03, 0.1);
    plate(g, w - 2.6, ph - 1.9, screenMat('oven panel', 1024, 120, drawOvenPanel, 0.85), 0, py0 + ph / 2, face + 0.12);   // 1 mm in front of the glass
    return g;
  },
  cooktop_induction(s) {           // LG CBIH3013BE: frameless black glass, 10 in centre zone with three smaller zones around it, touch controls at the front
    const [w, , d] = s, g = new THREE.Group();
    box(g, w, 0.25, d, glass(), 0, 0.125, d / 2);                                            // glass on the counter
    plate(g, w - 0.1, d - 0.1, printMat('cooktop markings', 1024, 702, drawCooktop, 0.1, 0.35), 0, 0.29, d / 2, true);   // 1 mm over the glass so it never flickers
    box(g, 28.0, 3.4, 19.2, darkPlastic(), 0, -1.7, d / 2);                                  // body below the counter, inside the 28 1/2 x 19 5/8 in cutout
    return g;
  },
  fridge_french_door(s) {          // Frigidaire Gallery GRFC2353AF: two doors with flat bar handles, silver dispenser in the left door, bar handle on the freezer drawer
    const [w, h, d] = s, g = new THREE.Group();
    const dt = 4.9, zf = d - 2.3, cd = zf - dt, dzc = cd + dt / 2;                            // 30.8 in deep with handles, 28.5 without doors' handles, 23.6 case (spec sheet)
    box(g, w - 0.3, h - 2.0, cd, steelSide(), 0, 1.1 + (h - 2.0) / 2, cd / 2);                // case
    for (const x of [-1, 1]) {
      box(g, 4.2, 0.9, 3.4, darkPlastic(), x * (w / 2 - 2.4), h - 0.45, cd - 0.9);            // hinge covers
      cyl(g, 0.8, 1.2, darkPlastic(), x * (w / 2 - 2.2), 0.6, cd + 0.6, 'y', 10);             // front feet
    }
    const fy0 = 1.3, fy1 = 26.5, dy0 = 27.4, dy1 = h - 0.4;
    slab(g, w, fy1 - fy0, dt, steel(), 0, (fy0 + fy1) / 2, dzc, 0.3);                         // freezer drawer
    box(g, w - 0.5, dy0 - fy1, dt - 1.3, graphiteDark(), 0, (fy1 + dy0) / 2, cd + (dt - 1.3) / 2);   // shadow gap between drawer and doors
    const flat = (len, x, y, vertical) => {                                                   // flat bar handle on two posts
      const a = vertical ? [1.5, len, 0.6] : [len, 1.5, 0.6];
      slab(g, a[0], a[1], a[2], steelH(), x, y, zf + 2.0, 0.22);
      for (const k of [-1, 1]) {
        const o = k * (len / 2 - 2.2);
        box(g, 1.0, 1.0, 1.7, steelH(), x + (vertical ? 0 : o), y + (vertical ? o : 0), zf + 0.85);
      }
    };
    flat(32.5, 0, 23.9, false);
    const dw = w / 2 - 0.12;
    for (const sx of [-1, 1]) {
      slab(g, dw, dy1 - dy0, dt, steel(), sx * (dw / 2 + 0.12), (dy0 + dy1) / 2, dzc, 0.3);   // doors
      flat(28.7, sx * 2.4, 48.25, true);
    }
    const px = -10.6, py = 44.4;                                                              // dispenser, 9.4 x 16.4 in, silver throughout
    slab(g, 9.4, 16.4, 0.24, mat('dispenser bezel', 0x9a9fa4, 0.4, 0.55), px, py, zf + 0.1, 0.5);
    plate(g, 8.8, 4.6, screenMat('fridge dispenser', 256, 134, drawDispenser, 0.55), px, py + 5.6, zf + 0.26);   // 1 mm in front of the bezel
    slab(g, 8.2, 10.4, 0.1, mat('dispenser cavity', 0x6c7176, 0.45, 0.45), px, py - 2.6, zf + 0.2, 0.4);
    box(g, 2.6, 5.4, 0.5, mat('dispenser paddle', 0xb4b8bc, 0.35, 0.4), px, py - 2.2, zf + 0.4);
    cyl(g, 0.5, 1.2, greyPlastic(), px, py + 2.0, zf + 0.6, 'y', 10);                         // spout
    box(g, 8.2, 0.5, 1.0, greyPlastic(), px, py - 7.6, zf + 0.5);                             // drip tray
    plate(g, 3.1, 1.2, labelMat('frigidaire logo', 256, 100, word('FRIGIDAIRE', '#f4f5f6', 'bold 34px Helvetica, Arial, sans-serif')), 14.6, 66, zf + 0.02);
    return g;
  },
  dishwasher(s) {                  // Bosch 500 Series SHP65DM5N: flat stainless door with a recessed pocket handle, controls hidden on the top edge
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w - 0.4, h - 4.2, d - 1.4, darkSteel(), 0, 4.2 + (h - 4.2) / 2, (d - 1.4) / 2);
    const y0 = 4.4, y1 = h - 0.45;
    slab(g, w, y1 - y0, 1.3, steel(), 0, (y0 + y1) / 2, d - 0.65, 0.2);                      // door
    box(g, w - 0.2, 0.45, 1.3, glass(), 0, h - 0.225, d - 0.65);                             // top control strip
    slab(g, 17.6, 1.9, 0.08, graphiteDark(), 0, h - 3.2, d + 0.03, 0.9);                      // pocket handle recess
    slab(g, 17.0, 0.5, 0.2, steelH(), 0, h - 2.42, d + 0.1, 0.2);                             // its grip edge
    box(g, w - 0.6, 4.0, 0.5, blackMolded(), 0, 2.0, d - 3.0);                               // toe kick
    plate(g, 2.6, 0.6, labelMat('bosch logo', 192, 48, word('BOSCH', '#2f3235', 'bold 36px Helvetica, Arial, sans-serif')), -w / 2 + 2.3, h - 1.25, d + 0.02);
    box(g, 0.5, 0.05, 0.5, mat('info light', 0xd12f2f, 0.4, 0, { emissive: 0xc01f1f, emissiveIntensity: 0.8 }), w / 2 - 4, 0.03, d + 1.2);   // InfoLight on the floor
    return g;
  },
  disposal(s) {                    // InSinkErator Evolution Septic Assist: charcoal body, stainless mount, Bio-Charge bottle on the front
    const [w, h] = s, g = new THREE.Group(), r = w / 2, k = h / 12.63;
    const prof = [[0, 0], [3.2, 0], [4.1, 0.5], [4.5, 1.6], [4.5, 5.6], [4.3, 6.1], [4.3, 6.6], [4.5, 7.0], [4.5, 9.6], [3.9, 10.6], [2.7, 11.2], [2.5, 11.5], [0, 11.5]];
    add(g, new THREE.LatheGeometry(prof.map(([a, b]) => new THREE.Vector2(a / 4.5 * r, b * k)), 32), charcoal(), 0, 0, r);
    cyl(g, 4.34 / 4.5 * r, 0.3 * k, mat('disposer band', 0x9a9da0, 0.35, 0.8), 0, 6.35 * k, r, 'y', 32);
    cyl(g, 2.9, 0.45 * k, steelH(), 0, 11.72 * k, r); cyl(g, 2.2, 0.5 * k, steelH(), 0, 12.15 * k, r);     // quick lock mount
    cyl(g, 3.3, 0.16 * k, chrome(), 0, h - 0.08 * k, r);                                       // sink flange
    cyl(g, 0.8, 0.12, chrome(), 0, 8.6 * k, 2 * r + 0.02, 'z', 20);                           // badge
    box(g, 3.8, 1.3, 2.4, greyPlastic(), 0, 1.25 * k, 2 * r + 0.9);                            // bottle holder
    box(g, 3.0, 4.0, 1.8, mat('bio charge bottle', 0x3d8fd1, 0.3, 0, { transparent: true, opacity: 0.85 }), 0, 4.0 * k, 2 * r + 1.0);
    box(g, 3.04, 2.2, 1.84, mat('bio charge label', 0x4f9a3a, 0.5), 0, 3.5 * k, 2 * r + 1.0);
    cyl(g, 0.55, 0.9, whitePlastic(), 0, 6.3 * k, 2 * r + 1.0, 'y', 12);                       // bottle cap
    tube(g, V(r - 0.3, 7.8 * k, r), V(r + 2.6, 7.8 * k, r), 0.8, blackMolded());               // discharge elbow
    tube(g, V(r + 2.6, 7.8 * k, r), V(r + 3.2, 5.6 * k, r), 0.8, blackMolded());
    return g;
  },
  beverage_center(s) {             // Hisense HBC164N6SS: black cabinet, stainless framed glass door, bar handle, front vent
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w - 0.3, h - 0.3, d - 2.0, blackMolded(), 0, 0.3 + (h - 0.3) / 2, (d - 2.0) / 2);
    const y0 = 4.3, dh = h - y0;
    slab(g, w, dh, 1.9, steel(), 0, y0 + dh / 2, d - 0.95, 0.2);                             // door frame
    slab(g, w - 4.0, dh - 4.0, 0.1, smoked(), 0, y0 + dh / 2, d + 0.01, 0.2);                // glass edge
    plate(g, w - 4.4, dh - 4.4, screenMat('beverage inside', 256, 384, drawBeverage, 0.22, 0.05), 0, y0 + dh / 2, d + 0.1);   // 1 mm in front of the glass edge
    bar(g, 20, -w / 2 + 1.1, y0 + dh / 2, d, true, steelH(), 0.45, 1.6);
    box(g, w - 0.4, y0 - 0.5, 0.6, blackMolded(), 0, y0 / 2 + 0.1, d - 1.7);                 // front vent grille
    for (let k = 0; k < 5; k++) box(g, w - 2.4, 0.22, 0.25, mat('vent slat', 0x3c3f42, 0.6), 0, 1.0 + k * 0.62, d - 1.32);
    return g;
  },
  front_load_laundry(s) {          // GE Profile UltraFast Combo PFQ97HSPVDS, Carbon Graphite
    const [w, h, d] = s, g = new THREE.Group();
    const bd = d - 2.2, mh = 11.8, band = 1.4, yT = h - mh, z1 = bd + 0.35;
    box(g, w - 2.4, 0.6, bd - 3, blackMolded(), 0, 0.3, (bd - 3) / 2 + 1);                    // levelling feet zone
    column(g, w, yT - band - 0.6, bd, graphite(), 0, 0.6 + (yT - band - 0.6) / 2, bd / 2, 1.1);   // lower body
    box(g, w - 0.5, band, bd - 0.4, graphiteDark(), 0, yT - band / 2, (bd - 0.4) / 2);        // recessed band under the control module
    column(g, w, mh - 0.25, z1, graphite(), 0, yT + (mh - 0.25) / 2, z1 / 2, 1.3);            // dispenser and control module
    slab(g, w - 3.2, z1 - 3.6, 0.25, graphiteDark(), 0, 0, 0, 1.2).rotation.x = -Math.PI / 2; // raised top panel
    g.children[g.children.length - 1].position.set(0, h - 0.125, z1 / 2);
    // door: 25.8 in across, smoked glass bowl in a dark bezel
    const cy = 19.5, R = 12.9;
    cyl(g, R, 1.2, graphiteDark(), 0, cy, bd + 0.6, 'z', 48);
    ring(g, R - 0.25, 0.3, darkSteel(), 0, cy, bd + 1.2, 'z', 56);
    const bowl = printMat('combo door glass', 4, 64, (c, cw, ch) => {
      const gr = c.createLinearGradient(0, 0, 0, ch);
      gr.addColorStop(0, '#0e1c38'); gr.addColorStop(0.5, '#0a1428'); gr.addColorStop(0.62, '#010203'); gr.addColorStop(0.66, '#0a0c10'); gr.addColorStop(1, '#050607');
      c.fillStyle = gr; c.fillRect(0, 0, cw, ch);
    }, 0.04, 0.55);
    dome(g, R - 0.55, 1.0, bowl, 0, cy, bd + 1.2);
    // control module front: two dispenser drawers and a pocket handle on the left, glass touch panel on the right
    const sx = -3.86;
    box(g, 0.1, mh - 1.2, 0.06, graphiteDark(), sx, yT + mh / 2 - 0.1, z1 + 0.01);            // seam beside the drawers
    box(g, w / 2 + sx - 1.4 - 1.0, 0.1, 0.06, graphiteDark(), (-w / 2 + 0.8 + (-6.9)) / 2, yT + 4.9, z1 + 0.01);   // seam between the drawers
    slab(g, 1.7, 8.8, 0.08, glass(), -6.0, yT + 6.1, z1 + 0.03, 0.8);                         // pocket handle
    slab(g, 0.8, 7.9, 0.08, graphite(), -6.0, yT + 6.1, z1 + 0.08, 0.4);
    plate(g, 5.0, 1.25, labelMat('profile logo', 256, 64, (c, cw, ch) => {
      c.strokeStyle = '#e6e7e8'; c.lineWidth = 3; c.beginPath(); c.arc(30, ch / 2, 20, 0, Math.PI * 2); c.stroke();
      c.fillStyle = '#e6e7e8'; c.font = 'italic bold 20px Georgia, serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('GE', 30, ch / 2 + 1);
      c.font = '34px Helvetica, Arial, sans-serif'; c.textAlign = 'left'; c.fillText('Profile', 62, ch / 2 + 2);
    }), -10.6, yT + 9.2, z1 + 0.02);
    const pw = 12.6, pH = 7.1, pcx = sx + 0.35 + pw / 2, pcy = yT + 1.6 + pH / 2;
    slab(g, pw, pH, 0.12, glass(), pcx, pcy, z1 + 0.04, 0.45);
    plate(g, pw - 0.5, pH - 0.5, screenMat('combo panel', 768, 420, drawCombo, 0.9), pcx, pcy, z1 + 0.12);
    slab(g, 1.5, 1.5, 0.06, mat('combo badge', 0xe8e9ea, 0.4, 0.1), 11.2, 30.4, bd + 0.03, 0.25);   // FlexDispense badge
    slab(g, 5.2, 2.9, 0.06, graphiteDark(), 3.95, 2.2, bd + 0.02, 0.2);                       // lint filter door outline
    slab(g, 4.9, 2.6, 0.06, graphite(), 3.95, 2.2, bd + 0.05, 0.15);
    return g;
  },
  hpwh(s, it = {}) {               // Rheem ProTerra hybrid: grey tank, heat pump section on top with a fan guard and control panel, side water connections
    // flip puts the water connections on the other side (they face the preheat tank), with the relief valve opposite them
    const [dia, h] = s, g = new THREE.Group(), r = dia / 2, cz = r + 2, split = h - 15.5, sx = it.flip ? -1 : 1;
    cyl(g, r + 2, 2, galv(), 0, 1, cz, 'y', 40);                                             // 2" round drain pan (U-11 detail)
    cyl(g, r, h - 0.9, tankGrey(), 0, 0.6 + (h - 0.9) / 2, cz, 'y', 48);                      // tank and heat pump jacket
    cyl(g, r - 2.2, 0.3, blackMolded(), 0, h - 0.15, cz, 'y', 40);                            // top air intake
    cyl(g, r + 0.06, 0.3, seam(), 0, split, cz, 'y', 48);                                     // joint between the tank and the heat pump section
    cyl(g, r + 0.06, 1.3, mat('tank base ring', 0x55585a, 0.6, 0.3), 0, 1.2, cz, 'y', 48);
    wrap(g, r + 0.1, 5.2, 8, screenMat('hpwh panel', 128, 192, drawHeaterPanel, 0.6, 0.2), 0, h - 7.5, cz, 0);
    wrap(g, r + 0.1, 9.5, 9.5, printMat('hpwh fan', 128, 128, drawFan, 0.6, 0.2), 0, h - 7.5, cz, 0.95);
    wrap(g, r + 0.12, 2.8, 2.8, labelMat('rheem badge', 128, 128, roundBadge('#c8102e', '#fff', 'Rheem', 'italic bold 34px Georgia, serif')), 0, split - 4, cz, 0, 6);
    for (const y of [15, 38]) wrap(g, r + 0.08, 5.6, 7.6, mat('tank cover', 0x8a8c8c, 0.5, 0.5), 0, y, cz, 0);   // element access covers
    cyl(g, 0.5, 2.2, brass(), -4.6, 5.2, cz + r * 0.92 + 0.6, 'z', 12);                       // drain valve
    // side connections: cold in low, hot out high (brass unions); the piping itself is drawn as pipe runs
    for (const [y, m, zo] of [[9, blue(), -1.6], [split - 4, red(), 1.6]]) {
      cyl(g, 0.7, 2.8, brass(), -sx * (r + 1.2), y, cz + zo, 'x', 12);
      ring(g, 0.9, 0.25, m, -sx * (r + 2.2), y, cz + zo, 'x', 20);
    }
    cyl(g, 0.7, 2.6, brass(), sx * (r + 1.1), split - 3, cz, 'x', 12);                          // T&P relief valve and its drop
    cyl(g, 0.4, split - 9, copper(), sx * (r + 2.2), (split - 3 + 6) / 2, cz, 'y', 10);
    cyl(g, 0.35, h - 6, mat('condensate', 0xe9eef2, 0.4, 0, { transparent: true, opacity: 0.8 }), sx * (r - 1), (h - 6) / 2 + 2, cz - r * 0.75); // condensate line, on the wall side
    return g;
  },
  storage_tank(s) {                // plain electric tank used as the desuperheater preheat tank: white jacket, top connections, drain on the east side
    const [dia, h] = s, g = new THREE.Group(), r = dia / 2, cz = r + 2;
    cyl(g, r + 2, 2, galv(), 0, 1, cz, 'y', 40);                                             // round drain pan
    cyl(g, r, h - 0.9, mat('tank white', 0xe9e8e3, 0.55, 0.05), 0, 0.6 + (h - 0.9) / 2, cz, 'y', 48);
    cyl(g, r - 0.4, 0.4, mat('tank top', 0xd9d8d3, 0.6, 0.05), 0, h - 0.1, cz, 'y', 40);
    cyl(g, r + 0.06, 1.3, mat('tank base ring', 0x55585a, 0.6, 0.3), 0, 1.2, cz, 'y', 48);
    for (const y of [15, 42]) wrap(g, r + 0.08, 5.6, 7.6, mat('tank cover', 0xb9bab6, 0.5, 0.3), 0, y, cz, 0);   // element covers (not wired)
    wrap(g, r + 0.12, 2.8, 2.8, labelMat('rheem badge', 128, 128, roundBadge('#c8102e', '#fff', 'Rheem', 'italic bold 34px Georgia, serif')), 0, h - 10, cz, 0, 6);
    cyl(g, 0.5, 2.6, brass(), -(r + 1.0), 5.4, cz - 4.8, 'x', 12);                           // drain port, tee to the desuperheater supply
    for (const [x, m] of [[3.6, blue()], [-3.6, red()]]) {                                     // cold in, hot out on top: short nipples, the pipe runs carry on
      cyl(g, 0.7, 3, brass(), x, h + 1.5, cz, 'y', 12);
      ring(g, 0.9, 0.25, m, x, h + 2.2, cz, 'y', 20);
    }
    cyl(g, 0.7, 2.6, brass(), r + 1.1, h - 8, cz, 'x', 12);                                   // T&P relief valve and its drop, on the far side from the water heater
    cyl(g, 0.4, h - 14, copper(), r + 2.2, (h - 8 + 6) / 2, cz, 'y', 10);
    return g;
  },
  circ_pump(s) {                   // inline hot water recirculation pump on a vertical pipe (U-11): red volute, motor and box off the side
    const g = new THREE.Group();
    cyl(g, 1.0, 5.5, brass(), 0, 0, 0, 'y', 14);                                             // flanges and body on the pipe
    cyl(g, 2.1, 2.6, pumpRed(), 0, 0, 0, 'y', 24);                                           // volute
    cyl(g, 1.7, 4.2, pumpRed(), 0, 0, 2.6, 'z', 20);                                         // motor sticking out from the wall side
    box(g, 2.4, 2.0, 1.6, mat('pump box', 0x2c2c2c, 0.6, 0.1), 0, 2.0, 3.4);
    return g;
  },
  expansion_tank(s) {              // thermal expansion tank hanging under the cold line
    const [d, h] = s, g = new THREE.Group();
    cyl(g, 0.4, 3, brass(), 0, -1.5, 0, 'y', 10);
    cyl(g, d / 2, h, galv(), 0, -3 - h / 2, 0, 'y', 28);
    cyl(g, 0.4, 0.8, brass(), 0, -3 - h - 0.4, 0, 'y', 8);                                   // air valve
    return g;
  },
  pressure_tank(s) {               // well pressure tank, stand type: blue steel shell, domed top with the air valve, black base ring with a cut out for the pipe
    const [dia, h] = s, g = new THREE.Group(), r = dia / 2, cz = r + 1, base = 5;
    const shell = mat('pressure tank blue', 0x1d4f9c, 0.38, 0.35);
    cyl(g, r * 0.86, base, blackMolded(), 0, base / 2, cz, 'y', 40);                         // base ring
    cyl(g, r, h - base - r * 0.3, shell, 0, base + (h - base - r * 0.3) / 2, cz, 'y', 48);
    const top = new THREE.SphereGeometry(r, 40, 10, 0, Math.PI * 2, 0, Math.PI / 2); top.scale(1, 0.3, 1);
    add(g, top, shell, 0, h - r * 0.3, cz);
    cyl(g, r + 0.05, 1.4, mat('tank seam', 0x173f7d, 0.45, 0.3), 0, base + 1, cz, 'y', 48);
    cyl(g, 0.5, 1.6, brass(), 0, h + 0.4, cz, 'y', 10);                                        // air valve
    wrap(g, r + 0.06, 9, 5, labelMat('pressure tank label', 192, 96, (c, w, hh) => {
      c.fillStyle = '#f2f2ee'; c.fillRect(0, 0, w, hh); c.fillStyle = '#1d4f9c'; c.font = 'bold 26px Helvetica, Arial, sans-serif';
      c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('WELL TANK', w / 2, hh * 0.38); c.font = '15px Helvetica, Arial, sans-serif'; c.fillText('Pre-charge 38 PSI', w / 2, hh * 0.74);
    }), 0, h * 0.55, cz, 0, 8);
    return g;
  },
  tank_tee(s) {                    // tank tee at the pressure tank: brass body, pressure switch, gauge, relief valve and drain
    const g = new THREE.Group();
    cyl(g, 0.75, 10, brass(), 0, 0, 0, 'x', 12);
    box(g, 3.2, 3.6, 2.6, greyPlastic(), -1.5, 2.8, 0.2);                                     // pressure switch
    cyl(g, 1.2, 0.6, white(), 2.2, 2.2, 0.5, 'z', 20); cyl(g, 0.3, 1.5, brass(), 2.2, 1.0, 0, 'y', 8);   // gauge
    cyl(g, 0.45, 2.4, brass(), 3.8, -1.4, 0, 'y', 8);                                         // relief valve
    cyl(g, 0.4, 2, brass(), -4, -1.2, 0, 'y', 8);                                             // drain cock
    return g;
  },
  spin_down(s) {                   // flushable spin down sediment screen: black head, clear bowl, white mesh screen, flush valve at the bottom
    const [w, h, d] = s, g = new THREE.Group(), cz = d / 2 + 0.5;
    box(g, w, 0.4, 2, blackMolded(), 0, h - 2, 0.2);                                          // wall bracket
    box(g, w, 2.6, d - 1, blackMolded(), 0, h - 1.3, cz);
    cyl(g, 2.2, h - 4.2, mat('clear bowl', 0xd7e6ee, 0.1, 0, { transparent: true, opacity: 0.45 }), 0, (h - 2.6) / 2 + 0.8, cz, 'y', 28);
    cyl(g, 1.4, h - 5.4, whitePlastic(), 0, (h - 2.6) / 2 + 0.8, cz, 'y', 18);
    cyl(g, 0.5, 1.4, brass(), 0, 0.2, cz, 'y', 8);
    for (const sx of [-1, 1]) cyl(g, 0.6, 1.4, brass(), sx * (w / 2 + 0.4), h - 1.3, cz, 'x', 10);
    return g;
  },
  big_blue(s, it = {}) {           // 20 in whole house filter housing (4.5 in cartridge): wall bracket, black head with the ports and the pressure release, blue sump
    const [w, h, d] = s, g = new THREE.Group(), cz = d / 2 + 0.5, r = Math.min(w, d - 1) / 2 - 0.2;
    box(g, w * 0.8, 1.2, 0.5, galv(), 0, h - 2, 0.25);                                        // bracket
    box(g, w, 3.4, d - 1, blackMolded(), 0, h - 1.7, cz);
    cyl(g, 0.45, 0.8, mat('release button', 0xc7342b, 0.5, 0), 1.6, h + 0.4, cz, 'y', 10);
    const sump = mat(it.sump === 'grey' ? 'filter sump grey' : 'filter sump blue', it.sump === 'grey' ? 0x6f7478 : 0x2560b8, 0.35, 0.05);
    cyl(g, r, h - 3.4, sump, 0, (h - 3.4) / 2, cz, 'y', 32);
    for (let k = 0; k < 6; k++) cyl(g, r + 0.12, 0.35, sump, 0, 3 + k * (h - 8) / 5, cz, 'y', 32);    // ribs
    for (const sx of [-1, 1]) cyl(g, 0.6, 1.4, brass(), sx * (w / 2 + 0.4), h - 1.7, cz, 'x', 10);
    return g;
  },
  uv_system(s) {                   // UV sterilizer: vertical stainless chamber on two clamps, lamp cap and cord on top, controller box to the left
    const [w, h, d] = s, g = new THREE.Group(), cz = d / 2;
    for (const y of [6, h - 8]) box(g, 4.6, 1.2, cz, galv(), 0, y, cz / 2);
    cyl(g, 1.75, h - 4, steel(), 0, (h - 4) / 2 + 1, cz, 'y', 28);
    cyl(g, 1.2, 2.4, darkPlastic(), 0, h - 1.8, cz, 'y', 18);
    for (const y of [4.5, h - 6.5]) cyl(g, 0.6, 2.4, steel(), 2.6, y, cz, 'x', 10);              // inlet low, outlet high, both on the right
    box(g, 4.2, 7.5, 2.4, mat('uv controller', 0xdedfdc, 0.5, 0.05), -6.5, h * 0.62, 1.2);
    plate(g, 2.2, 1.0, screenMat('uv screen', 64, 32, (c, ww, hh) => { c.fillStyle = '#0e2a14'; c.fillRect(0, 0, ww, hh); c.fillStyle = '#5cff7a'; c.font = 'bold 18px Helvetica'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('365', ww / 2, hh / 2); }, 0.7), -6.5, h * 0.62 + 2, 2.45);
    cyl(g, 0.25, 8, blackMolded(), -3, h - 3.5, cz, 'x', 6);                                  // lamp cord
    return g;
  },
  condensate_pump(s) {             // mini condensate pump: low white reservoir on the left, taller pump head on the right, outlet nipple on top, cord
    const [w, h, d] = s, g = new THREE.Group(), body = whitePlastic();
    box(g, w / 2 - 0.2, h * 0.6, d, body, -w / 4, h * 0.3, d / 2);                         // reservoir
    box(g, w / 2 - 0.2, h, d, body, w / 4, h / 2, d / 2);                                   // pump head
    cyl(g, 0.6, 0.3, darkPlastic(), -w / 4, h * 0.6 + 0.15, d / 2, 'y', 18);                // inlet hole
    cyl(g, 0.25, 0.6, greyPlastic(), w / 4, h + 0.3, d / 2, 'y', 12);                      // outlet nipple
    box(g, 0.8, 0.5, 0.3, red(), w / 4, h * 0.7, d + 0.15);                                 // alarm switch tag
    cyl(g, 0.15, 6, blackMolded(), w / 2 + 3, 0.3, d / 2, 'x', 6);                          // cord
    return g;
  },
  washer_box(s) {                  // recessed washer outlet box: white flange, dark recess, red and blue quarter turn valves, 2 in drain in the middle
    const [w, h, d] = s, g = new THREE.Group(), white = whitePlastic();
    box(g, w, h, 0.15, white, 0, h / 2, 0.075);                                              // flange on the drywall
    box(g, w - 1.2, h - 1.2, 0.05, darkPlastic(), 0, h / 2, 0.17);                           // the recess, seen through the opening
        for (const [x, m] of [[-w / 4, red()], [w / 4, mat('blue handle', 0x2c62b0, 0.45, 0.1)]]) {
      cyl(g, 0.45, 0.2, chrome(), x, h - 2.4, 0.28, 'z', 14);                               // valve stem, flush: the washer stands 1/2 in off the wall
      box(g, 0.5, 2.2, 0.12, m, x, h - 2.4, 0.42);                                           // handle
    }
    cyl(g, 1.2, 0.2, blackMolded(), 0, 2.2, 0.25, 'z', 24);                                  // drain opening
    return g;
  },
  floor_drain(s) {                 // round floor drain: a low chrome ring and a slotted grate just proud of the slab
    const [d] = s, g = new THREE.Group();
    cyl(g, d / 2, 0.3, chrome(), 0, 0.15, d / 2, 'y', 32);
    cyl(g, d / 2 - 0.8, 0.12, darkPlastic(), 0, 0.33, d / 2, 'y', 28);
    for (let k = -2; k <= 2; k++) box(g, 0.35, 0.1, d - 2.4 - Math.abs(k) * 0.7, chrome(), k * 0.75, 0.42, d / 2);
    return g;
  },
  softener_cabinet(s) {            // cabinet softener, shown as a reserved spot: grey box, salt lid on top at the front, control head at the back
    const [w, h, d] = s, g = new THREE.Group();
    const body = mat('softener reserved', 0xc9cbc6, 0.6, 0, { transparent: true, opacity: 0.55, depthWrite: false });
    column(g, w, h - 2, d, body, 0, (h - 2) / 2, d / 2, 1.2);
    box(g, w - 2, 1.2, d * 0.55, mat('salt lid', 0x7d8287, 0.5, 0.05), 0, h - 1.4, d * 0.68);
    box(g, w * 0.6, 4, d * 0.32, blackMolded(), 0, h - 0.2, d * 0.2);
    plate(g, w * 0.7, 3, labelMat('softener tag', 192, 64, word('SPACE RESERVED', '#2b2e31', 'bold 22px Helvetica, Arial, sans-serif')), 0, h * 0.6, d + 0.05);
    return g;
  },
  robot_vacuum(s) {               // Roborock S7+ (black) on its auto empty dock, after the product photos: a flat base plate with chamfered front
    const [w, h, d] = s, g = new THREE.Group();     // corners and the dust port in it, a low pedestal across the back, and on it the dust bag tower
    const shell = mat('robot shell', 0x1e2022, 0.4, 0.15), top = mat('robot top', 0x2a2c2f, 0.25, 0.35);   // (back left) beside the clear cyclone
    const matte = mat('dock matte', 0x26282b, 0.7, 0.05), port = mat('dock port', 0x0c0d0e, 0.8, 0);       // canister (front right). The robot backs on.
    const clear = mat('dock canister', 0xb9c0c6, 0.08, 0, { transparent: true, opacity: 0.32, depthWrite: false });
    const metal = mat('dock contacts', 0xb8b9bb, 0.3, 0.9);
    // base plate, 0.7 in thick, its front corners cut off (shape y is minus local z, so it extrudes up after rotateX)
    const PT = 0.7, ps = new THREE.Shape(), cf = 2.6;
    [[-w / 2, 0], [w / 2, 0], [w / 2, -(d - cf)], [w / 2 - cf, -d], [-w / 2 + cf, -d], [-w / 2, -(d - cf)]].forEach(([x, y], k) => k ? ps.lineTo(x, y) : ps.moveTo(x, y));
    const pg = new THREE.ExtrudeGeometry(ps, { depth: PT, bevelEnabled: false }); pg.rotateX(-Math.PI / 2);
    add(g, pg, matte, 0, 0, 0);
    box(g, w - 4, 0.12, 0.8, matte, 0, PT + 0.06, d - 1.2);                                   // ramp lip
    box(g, 4.6, 0.06, 2.0, port, 0, PT + 0.03, 10.0);                                         // dust port the robot empties into
    for (let k = -2; k <= 2; k++) box(g, 0.12, 0.08, 1.8, matte, k * 0.9, PT + 0.05, 10.0);   // its grille
    for (const sx of [-1, 1]) box(g, 1.4, 0.1, 0.5, metal, sx * 3.4, PT + 0.05, 7.6);         // charging contacts
    // pedestal across the back
    const PD = 6.8, PH = 4.6;
    column(g, w - 0.4, PH - PT, PD, shell, 0, PT + (PH - PT) / 2, PD / 2, 1.0);
    box(g, w - 2.2, 1.4, 0.2, port, 0, PT + 1.4, PD + 0.02);                                  // dark band where the robot's back meets it
    // dust bag tower, back left, a lid on top
    const TW = 6.2, TDp = 6.0, tx = -(w / 2 - TW / 2 - 0.2), tz = TDp / 2 + 0.2;
    column(g, TW, h - PH - 0.5, TDp, shell, tx, PH + (h - PH - 0.5) / 2, tz, 2.6);
    column(g, TW - 0.3, 0.5, TDp - 0.3, top, tx, h - 0.25, tz, 2.4);
    cyl(g, 1.1, 0.08, port, tx, h + 0.02, tz, 'y', 24);                                       // lid catch
    // clear cyclone canister, front right, dark cap and collar, grey filter cone inside
    const cr = 2.75, cx = w / 2 - cr - 0.35, cz = PD - cr - 0.15, c0 = PH + 0.5, c1 = h - 0.8;
    cyl(g, cr + 0.1, 0.5, shell, cx, PH + 0.25, cz, 'y', 40);                                   // collar
    cyl(g, cr, c1 - c0, clear, cx, (c0 + c1) / 2, cz, 'y', 40);
    cyl(g, 1.3, (c1 - c0) * 0.7, mat('dock filter', 0x8a8e92, 0.6, 0.1), cx, c0 + (c1 - c0) * 0.55, cz, 'y', 24, 0.7);
    cyl(g, cr + 0.05, 0.8, top, cx, c1 + 0.4, cz, 'y', 40);                                   // cap
    // the robot, backed onto the plate: round body, top lid seam, laser turret toward the dock, bumper facing out
    const R = 6.95, RZ = PD + 0.2 + R, RB = PT + 0.15;
    cyl(g, R, 2.65, shell, 0, RB + 1.325, RZ, 'y', 56);
    cyl(g, R - 0.2, 0.15, top, 0, RB + 2.72, RZ, 'y', 56);
    ring(g, R - 2.0, 0.04, port, 0, RB + 2.8, RZ, 'y', 56);                                   // lid seam
    cyl(g, 1.65, 0.55, shell, 0, RB + 3.07, RZ - 2.6, 'y', 32);                               // laser turret
    cyl(g, 1.7, 0.08, top, 0, RB + 3.38, RZ - 2.6, 'y', 32);
    for (let k = -1; k <= 1; k++) cyl(g, 0.22, 0.06, metal, k * 0.75, RB + 2.82, RZ + 4.4, 'y', 12);   // three buttons at the front
    wrap(g, R + 0.1, 2 * R * 1.1, 1.9, port, 0, RB + 1.1, RZ, 0, 24);                        // front bumper
    // power cord out the back of the pedestal, up to the outlet
    const cord = [[2.5, 1.0, 0.3], [3.5, 6, 0.3], [4.5, 21, 0.3]].map((p) => new THREE.Vector3(...p));
    for (let i = 0; i < cord.length - 1; i++) tube(g, cord[i], cord[i + 1], 0.12, blackMolded(), 6);
    box(g, 1.2, 1.6, 0.9, blackMolded(), 4.5, 22.0, 0.5);                                     // plug in the outlet's lower receptacle
    return g;
  },
  stick_vacuum(s) {               // Dyson V8 class stick vacuum hanging on its wall dock: purple wand down to the floor head, clear bin, nickel cyclone,
    const [w, , d] = s, g = new THREE.Group();     // motor and grip at the top, battery in the dock's cradle, two tools on the dock, charger in an outlet to its left
    const nickel = mat('vacuum nickel', 0xa9adb1, 0.32, 0.75), purple = mat('vacuum purple', 0x6a2c8e, 0.38, 0.35);
    const iron = mat('vacuum iron', 0x3d4044, 0.45, 0.4), red = mat('vacuum red', 0xc4262e, 0.4, 0.05);
    const clear = mat('vacuum clear bin', 0xdfe6ea, 0.08, 0, { transparent: true, opacity: 0.28, depthWrite: false });
    const CZ = 5.2;                                                                           // wand and bin axis, in from the wall
    box(g, 3.4, 10, 0.6, darkPlastic(), 0, 42, 0.4);                                         // dock back plate
    box(g, 2.4, 1.2, 1.9, darkPlastic(), 0, 36.0, 1.65);                                     // cradle under the battery
    for (const sx of [-1, 1]) box(g, 1.6, 1, 0.7, darkPlastic(), sx * 2.4, 37.6, 1.05);       // tool clips
    cyl(g, 0.5, 11, greyPlastic(), -3.3, 31.5, 1.3, 'y', 12);                                 // crevice tool
    box(g, 1.8, 6, 1.6, greyPlastic(), 3.4, 34, 1.4);                                         // combination tool
    box(g, 2.6, 5.5, 2.2, iron, 0, 39.15, 2.1);                                               // battery pack
    cyl(g, 0.8, 4.3, iron, 0, 43.95, 2.0, 'y', 14);                                           // grip
    box(g, 0.5, 1.4, 0.8, red, 0, 43.2, 2.9);                                                 // trigger
    cyl(g, 1.6, 4.0, nickel, 0, 47.4, 3.4, 'z', 24);                                          // motor, across the top
    cyl(g, 1.65, 0.3, purple, 0, 47.4, 1.3, 'z', 24);                                         // rear filter cap
    cyl(g, 2.1, 2.3, purple, 0, 44.65, CZ, 'y', 24, 2.4);                                     // cyclone crown
    cyl(g, 2.4, 4.0, nickel, 0, 41.5, CZ, 'y', 28);                                           // cyclone shroud
    cyl(g, 2.4, 7.3, clear, 0, 35.85, CZ, 'y', 28);                                           // clear bin
    cyl(g, 1.3, 6.5, galv(), 0, 36.25, CZ, 'y', 16);                                          // dust shroud seen through the bin
    cyl(g, 2.45, 0.4, iron, 0, 32.2, CZ, 'y', 28);                                            // bin base
    box(g, 0.8, 1.6, 0.6, red, 0, 39.1, CZ + 2.55);                                           // bin release
    cyl(g, 0.75, 29.1, purple, 0, 17.85, CZ, 'y', 16);                                        // wand
    cyl(g, 0.95, 2.2, iron, 0, 3.7, CZ, 'y', 16);                                             // neck
    box(g, w, 2.4, 3.4, iron, 0, 2.25, 6.0);                                                  // floor head
    cyl(g, 1.05, w - 0.6, darkPlastic(), 0, 2.2, d - 1.2, 'x', 18);                            // brush bar
    for (const sx of [-1, 1]) cyl(g, 1.18, 0.25, purple, sx * (w / 2 - 0.3), 2.2, d - 1.2, 'x', 18);   // brush bar end caps
    // charger plugged into the outlet to its left, cord up to the dock. The outlet itself is the Electrical layer's
    // elec_outlet for the vacuum (make_equipment.py, VAC_OY), 18 in up
    const OX = -7;
    box(g, 1.6, 2.2, 1.2, blackMolded(), OX, 19.3, 0.96);                                      // charger
    const cord = [[OX, 20.4, 0.9], [OX, 24, 0.5], [OX + 1.8, 34.4, 0.5], [-1.2, 37.4, 0.5]].map((p) => new THREE.Vector3(...p));
    for (let i = 0; i < cord.length - 1; i++) tube(g, cord[i], cord[i + 1], 0.12, blackMolded(), 6);
    return g;
  },
  ro_unit(s) {                     // tankless under sink reverse osmosis: tall white box, filter caps on top, small status ring on the front
    const [w, h, d] = s, g = new THREE.Group();
    column(g, w, h - 1, d, whitePlastic(), 0, (h - 1) / 2, d / 2, 1.2);
    for (const z of [d * 0.25, d * 0.5, d * 0.75]) cyl(g, 1.6, 1, greyPlastic(), 0, h - 0.5, z, 'y', 18);
    ring(g, 1.3, 0.2, mat('ro ring', 0x3aa7e6, 0.3, 0, { emissive: 0x3aa7e6, emissiveIntensity: 0.6 }), 0, h * 0.7, d + 0.1, 'z', 24);
    return g;
  },
  mixing_valve(s) {                // thermostatic mixing valve on the hot riser, tempered water out the top
    const g = new THREE.Group();
    box(g, 2.6, 3.2, 2.2, brass(), 0, 0, 0);
    cyl(g, 1.1, 0.8, mat('valve knob', 0x2f6db5, 0.5, 0.1), 0, 0, 1.5, 'z', 18);
    return g;
  },
  geo_horizontal(s, it = {}) {
    // GeoComfort ZT 048 horizontal, end discharge: [A width, C height, B length] = 21.7 x 21.2 x 56 in.
    // Local: length along x. +x end = supply discharge, -x end = front (water and electrical connections).
    // As built here it is a left hand return: the return opening is on your left as you face the front end, which is the back
    // (z = 0) side. mirror: true on the item makes it the right hand return unit.
    const [w, h, len] = s, g = new THREE.Group();
    for (const x of [-len / 2 + 4, len / 2 - 4]) box(g, 4, 4, w + 2, rubber(), x, -2, w / 2);   // vibration isolation rails
    box(g, len + 8, 1.5, w + 10, plywood(), 0, -4.75, w / 2);                                // service platform
    box(g, len, h, w, cabinetGrey(), 0, h / 2, w / 2);
    // service side: three access panels with seams and pulls, corner posts, maker's badge
    for (const x of [-len / 2 + 0.6, -len / 2 + 19, 7, len / 2 - 0.6]) box(g, 0.25, h - 0.6, 0.12, seam(), x, h / 2, w + 0.03);
    for (const y of [0.4, h - 0.4]) box(g, len - 0.6, 0.25, 0.12, seam(), 0, y, w + 0.03);
    for (const x of [-len / 2 + 10, -6, 20]) {
      box(g, 4.6, 1.3, 0.35, darkPlastic(), x, h - 3.2, w + 0.18);                           // panel pulls
      for (const sx of [-1, 1]) for (const y of [1.6, h - 1.6]) cyl(g, 0.28, 0.14, galv(), x + sx * 7.2, y, w + 0.05, 'z', 8);   // panel screws
    }
    const badge = plate(g, 5.2, 5.2, labelMat('geocomfort badge', 160, 160, roundBadge('#f4f5f2', '#1f6b3a', 'GeoComfort', 'bold 24px Helvetica, Arial, sans-serif')), -len / 2 + 9.6, h * 0.5, w + 0.2);
    if (it.mirror) badge.scale.x = -1;                                                       // keep the lettering readable on a mirrored unit
    box(g, 9, 3.2, 0.06, mat('rating label', 0xe9e9e2, 0.6), 20, 5, w + 0.06);                // rating plate
    box(g, 36, 18, 2.4, galv(), -len / 2 + 2 + 18, h / 2, -1.2);                             // AFR1836A 18 x 36 filter rack on the return side
    box(g, 34.5, 16.5, 0.3, mat('filter media', 0xe8e6da, 0.9), -len / 2 + 2 + 18, h / 2, -2.45);
    box(g, 1.2, 13.7, 12.8, galv(), len / 2 + 0.6, h - 1.5 - 6.25, w / 2);                   // supply collar flange
    box(g, 9, 12.5, 11.6, galv(), len / 2 + 4.5, h - 1.5 - 6.25, w / 2);                     // 15 kW heater on the 11.6 x 12.5 supply opening
    box(g, 4, 5, 0.5, darkPlastic(), len / 2 + 4.5, h - 1.5 - 6.25, w / 2 + 6.05);
    for (const [y, m] of [[5.6, blue()], [17.6, red()]]) {                                   // source water in/out, hose kit and ball valves
      cyl(g, 1.25, 0.8, brass(), -len / 2 - 0.4, y, w * 0.3, 'x', 6);                         // FPT fitting on the cabinet
      cyl(g, 0.75, 9, rubber(), -len / 2 - 4.5, y, w * 0.3, 'x');
      cyl(g, 0.95, 2.6, brass(), -len / 2 - 10.3, y, w * 0.3, 'x');
      box(g, 0.6, 0.6, 3, m, -len / 2 - 10.3, y + 1.2, w * 0.3);
    }
    for (const y of [9.6, 13.6]) cyl(g, 0.8, 0.9, brass(), -len / 2 - 0.45, y, w * 0.3, 'x', 6);   // hot water generator ports, capped
    for (const y of [h - 3, h - 6.5]) cyl(g, 0.7, 0.2, darkPlastic(), -len / 2 - 0.1, y, w * 0.2, 'x', 12);   // electrical knockouts
    box(g, 0.4, 7, 5, darkPlastic(), -len / 2 - 0.2, h - 6, w * 0.72);                       // control box cover
    cyl(g, 0.5, 6, mat('condensate', 0xe9eef2, 0.4, 0, { transparent: true, opacity: 0.8 }), len / 2 - 6, 1.5, w + 3, 'z');   // condensate to the EZ-Trap
    return g;
  },
  flow_center(s) {                 // Geo-Flo NP series: black moulded canister, pumps and brass ports on the front, fill cap on top
    const [w, h, d] = s, g = new THREE.Group();
    column(g, w - 1, h, d - 1, blackMolded(), 0, h / 2, d / 2, 1.6);
    box(g, w - 3, 0.6, d - 3, blackMolded(), 0, h + 0.3, d / 2);                              // lid
    cyl(g, 2.3, 1.3, blackMolded(), 0, h + 1.2, d / 2, 'y', 8);                               // fill cap
    const fz = d - 0.5;
    for (const [x, y] of [[-2.9, h * 0.6], [2.9, h * 0.28]]) {                               // two circulators
      cyl(g, 2.5, 0.9, blackMolded(), x, y, fz + 0.45, 'z', 20);
      cyl(g, 2.05, 3.4, blackMolded(), x, y, fz + 2.5, 'z', 20);
      cyl(g, 1.35, 0.1, chrome(), x, y, fz + 4.22, 'z', 20);
      box(g, 2.4, 2.6, 2.6, blackMolded(), x + (x < 0 ? -2.6 : 2.6), y, fz + 2.2);            // terminal box
    }
    for (const x of [-3.2, 3.2]) { cyl(g, 1.15, 0.9, brass(), x, h - 2.4, fz + 0.4, 'z', 16); cyl(g, 0.75, 0.95, blackMolded(), x, h - 2.4, fz + 0.47, 'z', 16); }   // loop ports
    for (const [y, z] of [[20, 2.6], [8, 5.4]]) {                                             // loop ports on the side facing the manifolds, level with its two headers
      cyl(g, 1.15, 0.9, brass(), w / 2 - 0.05, y, z, 'x', 16); cyl(g, 0.75, 0.95, blackMolded(), w / 2 - 0.02, y, z, 'x', 16);
    }
    plate(g, 4.6, 2.3, labelMat('np series logo', 256, 128, (c, cw, ch) => {
      c.fillStyle = '#f2f2f2'; c.textAlign = 'center'; c.textBaseline = 'middle';
      c.font = 'bold 62px Helvetica, Arial, sans-serif'; c.fillText('NP', cw / 2, ch * 0.36);
      c.font = 'bold 30px Helvetica, Arial, sans-serif'; c.fillText('SERIES', cw / 2, ch * 0.78);
    }), 2.6, h * 0.62, fz + 0.03);
    return g;
  },
  pe_manifold(s, it) {
    // Pair of 1-1/4" PE headers, 5 x 3/4" circuits each with a 1" ball valve. The supply header sits on the wall and the return
    // header in front of it, so the supply legs pass behind the return header. Each leg ends at the bottom (y = 0), where the loop
    // pipe from the slab sleeve is fused on; those pipes are drawn as runs.
    const [w, h, d] = s, g = new THREE.Group();
    const R_H = 0.83, R_C = 0.525, n = 5;
    const rows = [{ y: h - 4, z: 2.6, m: blue(), lbl: 'supply' }, { y: h - 16, z: 5.4, m: red(), lbl: 'return' }];
    for (const [ri, row] of rows.entries()) {
      const z = row.z;
      cyl(g, R_H, w, pe(), 0, row.y, z, 'x');
      for (let k = 0; k < n; k++) {
        const x = -w / 2 + 3 + k * ((w - 6) / (n - 1)) + (ri ? 1.4 : 0);
        cyl(g, 0.9, 2.2, brass(), x, row.y - 2.2, z);                                       // valve body
        box(g, 3.2, 0.5, 0.7, row.m, x + 1.3, row.y - 2.0, z + 1.1);                         // lever
        cyl(g, R_C, row.y - 3.3, pe(), x, (row.y - 3.3) / 2, z);                             // circuit down to the slab
        cyl(g, R_C + 0.35, (row.y - 3.3) * 0.55, foam(), x, (row.y - 3.3) * 0.35, z);        // insulation
      }
      cyl(g, R_H, 6, pe(), w / 2 + 3, row.y, z, 'x');                                        // main out toward the flow center
    }
    for (const x of [-w / 4, w / 4]) box(g, 1.2, h, 1.6, mat('strut', 0x9fa3a6, 0.5, 0.7), x, h / 2, 0.8);   // unistrut
    for (const row of rows) for (const x of [-9, 9]) box(g, 1.4, 1.4, row.z, mat('strut', 0x9fa3a6, 0.5, 0.7), x, row.y, row.z / 2);   // header brackets
    return g;
  },
  erv(s, it = {}) {                // ERV (was drawn for the Panasonic Intelli-Balance 100): galvanized steel box, two white duct adapters on each end
    const [w, h, d] = s, g = new THREE.Group();
    if (it.hang) {                                                                           // hung level on four chains from the roof framing, hang = chain length in inches
      for (const x of [-w / 2 - 0.7, w / 2 + 0.7]) for (const z of [2.5, d - 2.5]) cyl(g, 0.16, it.hang, darkSteel(), x, h + it.hang / 2, z, 'y', 6);
    }
    box(g, w, h, d, galv(), 0, h / 2, d / 2);
    for (const z of [-1.0, d + 1.0]) for (const x of [-w / 4, w / 4]) {
      cyl(g, 3.0, 2.0, whitePlastic(), x, h / 2, z, 'z', 24);                                // 6 in adapters
      cyl(g, 3.6, 0.25, whitePlastic(), x, h / 2, z < 0 ? -0.12 : d + 0.12, 'z', 24);
    }
    box(g, 0.14, h - 1.6, d * 0.62, mat('erv access panel', 0xc3c7ca, 0.38, 0.8), w / 2 + 0.09, h / 2, d / 2);   // core and filter access panel
    for (const z of [d / 2 - d * 0.24, d / 2 + d * 0.24]) box(g, 0.3, 1.6, 1.0, darkPlastic(), w / 2 + 0.2, h / 2, z);   // latches
    box(g, 0.3, 3.2, 4.2, darkPlastic(), w / 2 + 0.15, h - 2.4, d - 3.2);                     // airflow dials
    box(g, 0.05, 2.6, 4.4, mat('rating label', 0xe9e9e2, 0.6), w / 2 + 0.16, 2.2, d / 2);
    for (const x of [-1, 1]) for (const z of [2.5, d - 2.5]) box(g, 1.4, 0.2, 2.2, galv(), x * (w / 2 + 0.7), h - 0.1, z);   // hanging brackets
    for (const x of [-w / 4, 0, w / 4]) for (const z of [d * 0.25, d * 0.75]) cyl(g, 0.22, 0.1, darkSteel(), x, h + 0.02, z, 'y', 8);   // cover screws
    return g;
  },
  erv_top(s, it = {}) {            // ERV with its four ports on top (Broan AI top port model): access door on the -x side, control box on the back
    const [w, h, d] = s, g = new THREE.Group();
    if (it.hang) for (const x of [-w / 2 + 0.8, w / 2 - 0.8]) for (const z of [0.8, d - 0.8]) cyl(g, 0.16, it.hang, darkSteel(), x, h + it.hang / 2, z, 'y', 6);   // chains
    box(g, w, h, d, galv(), 0, h / 2, d / 2);
    const PORT = { exhaust: 0xcfe6c4, fresh: 0xcfe6c4, outdoor: 0xdccdf0 };
    for (const [x, z, kind] of it.ports || []) {
      cyl(g, 3.0, 2.2, whitePlastic(), x, h + 1.1, z, 'y', 24);                              // 6 in ports
      cyl(g, 3.6, 0.25, mat('erv port ' + kind, PORT[kind] || 0xffffff, 0.6), x, h + 0.13, z, 'y', 24);
    }
    box(g, 0.14, h - 1.6, d * 0.8, mat('erv access panel', 0xc3c7ca, 0.38, 0.8), -w / 2 - 0.09, h / 2, d / 2);   // core and filter access door
    for (const z of [d * 0.25, d * 0.75]) box(g, 0.3, 1.6, 1.0, darkPlastic(), -w / 2 - 0.25, 3.0, z);           // latches
    box(g, 9, 6.5, 3, mat('erv control box', 0xd9dcde, 0.5, 0.3), -w / 2 + 6.5, h * 0.42, -1.5);                // control box with its screen
    box(g, 1.6, 1.6, 0.1, darkPlastic(), -w / 2 + 4, h * 0.42, -3.05);
    return g;
  },
  aav() {                           // air admittance valve on top of a 2 in drain riser
    const g = new THREE.Group();
    cyl(g, 1.3, 1.4, whitePlastic(), 0, 0.7, 0, 'y', 18);
    cyl(g, 1.55, 2.6, mat('aav grey', 0x6b6e70, 0.55, 0), 0, 2.7, 0, 'y', 18, 1.2);
    return g;
  },
  vent_terminal(s) {                // plumbing vent through a wall: a round flange, the pipe end standing proud, a screen in it
    const [w, , d] = s, g = new THREE.Group(), blk = mat('wall cap flange', 0x1d2222, 0.6, 0.3);
    cyl(g, w / 2, 0.4, blk, 0, w / 2, 0.2, 'z', 32);
    cyl(g, 2.0, d, blk, 0, w / 2, d / 2, 'z', 28);
    cyl(g, 1.6, 0.1, mat('louvre shadow', 0x111213, 0.8), 0, w / 2, d + 0.03, 'z', 24);
    return g;
  },
  wall_cap(s) {                    // range hood wall cap: square flange on the siding, a sloped hood over the damper, open at the bottom
    const [w, h, d] = s, g = new THREE.Group(), body = darkSteel();
    box(g, w, h, 0.5, mat('wall cap flange', 0x1d2222, 0.6, 0.3), 0, h / 2, 0.25);                       // flange against the siding
    box(g, w - 2, 1.0, d - 0.5, body, 0, h - 1.5, 0.5 + (d - 0.5) / 2);                                    // top of the hood
    for (const x of [-1, 1]) box(g, 0.4, h - 3, d - 0.5, body, x * (w / 2 - 1.2), (h - 3) / 2 + 1, 0.5 + (d - 0.5) / 2);   // sides
    box(g, w - 2, h - 3, 0.4, body, 0, (h - 3) / 2 + 1, d - 0.2);                                         // front
    box(g, w - 2.8, 0.3, d - 1.2, mat('louvre shadow', 0x111213, 0.8), 0, 1.2, 0.5 + (d - 0.5) / 2);     // open bottom, damper inside
    return g;
  },
  power_pack(s) {
    // Broan PM600SSV power pack (install guide p. 16 to 18, spec sheet): a stainless box with a flush faceplate underneath. One
    // hybrid baffle filter over the back of the faceplate; along the front edge two LED light modules at the ends and a black
    // glass key strip in the middle (Master, Fan, Lights, Auto / SmartSense, Wi-Fi), each key backlit; the SmartSense infrared eye
    // beside the keys; 8 in round damper collar on top. Key and light positions follow typical photos (ASSUMED).
    const [w, h, d] = s, g = new THREE.Group(), ss = mat('stainless', 0xc9ccce, 0.32, 0.9);
    const face = mat('brushed faceplate', 0xbfc2c4, 0.38, 0.85), dark = darkSteel();
    const FP = 0.3, FR = 3.6;                                                                            // faceplate thickness, front control strip depth
    box(g, w - 0.4, h - FP, d - 0.4, ss, 0, FP + (h - FP) / 2, d / 2);                                    // body
    box(g, w, FP, d, face, 0, FP / 2, d / 2);                                                             // faceplate
    const fw = w - 2.4, fd = d - FR - 1.0, fz = 0.6 + fd / 2;                                             // baffle filter over the back
    box(g, fw, 0.06, fd, mat('baffle frame', 0xd4d6d8, 0.3, 0.9), 0, -0.03, fz);
    for (let k = 0; k < 14; k++) {                                                                        // baffle blades, side to side
      const x = -fw / 2 + 0.9 + k * (fw - 1.8) / 13;
      box(g, 0.55, 0.12, fd - 0.8, k % 2 ? dark : mat('baffle blade', 0xaeb2b5, 0.35, 0.9), x, -0.09, fz);
    }
    box(g, 1.6, 0.1, 0.5, dark, 0, -0.08, 0.6 + fd - 0.6);                                                // filter pull tab
    const zc = d - FR / 2;                                                                                // front control strip centre
    const led = mat('hood led', 0xfff6e3, 0.3, 0, { emissive: 0xfff1d6, emissiveIntensity: 0.9 });
    for (const sx of [-1, 1]) {                                                                           // two LED light modules
      cyl(g, 1.25, 0.12, mat('led bezel', 0xa9acaf, 0.3, 0.9), sx * (w / 2 - 3.2), -0.04, zc, 'y', 24);
      cyl(g, 0.95, 0.06, led, sx * (w / 2 - 3.2), -0.1, zc, 'y', 24);
    }
    box(g, 7.2, 0.08, 1.15, mat('key glass', 0x0e0f10, 0.08, 0.2), -0.6, -0.04, zc);                      // key strip
    const key = mat('hood key', 0x2c3033, 0.3, 0.2), lit = mat('key backlight', 0xdfe9ff, 0.4, 0, { emissive: 0xbfd6ff, emissiveIntensity: 0.7 });
    for (let k = 0; k < 5; k++) {                                                                         // Master, Fan, Lights, Auto, Wi-Fi
      const x = -0.6 - 2.8 + k * 1.4;
      box(g, 0.9, 0.04, 0.7, key, x, -0.09, zc);
      box(g, 0.32, 0.03, 0.12, lit, x, -0.12, zc + 0.15);
    }
    cyl(g, 0.4, 0.2, mat('sensor eye', 0x101112, 0.1, 0.3), 4.2, -0.1, zc, 'y', 16);                      // SmartSense infrared eye
    cyl(g, 4, 2.0, ss, 0, h + 1.0, d / 2, 'y', 28);                                                       // 8 in round damper collar
    return g;
  },
  server_rack(s, it) {
    // Four post open frame 19 in rack on casters, standing on a plywood pad. it.gear = [[top U (1 = bottom), height U, kind, label]].
    // Rails are 19 in apart at the ears with 1.75 in per U; posts at the four corners, top and bottom frames, a cable bundle out the back to the deck.
    const [w, h, d] = s, g = new THREE.Group(), [pw, pt, pd] = it.pad || [0, 0, 0];
    const frame = mat('rack black', 0x1b1c1e, 0.55, 0.45), rail = mat('rack rail', 0x2a2c2f, 0.45, 0.6);
    const face = mat('gear face', 0x2b2e32, 0.5, 0.35), faceLight = mat('gear face light', 0x8d9296, 0.45, 0.5);
    const port = mat('rj45 port', 0x0b0c0d, 0.7, 0), cable = mat('patch cable blue', 0x2f6fd0, 0.6, 0);
    const led = mat('led green', 0x39ff6a, 0.4, 0, { emissive: 0x39ff6a, emissiveIntensity: 1.2 });
    if (pt) box(g, pw, pt, pd, plywood(), 0, pt / 2, d / 2);                                      // pad
    const z0 = pt, cast = 3, fh = h - cast, U = 1.75, units = it.units || 22, railH = units * U, base = z0 + cast + (fh - railH) / 2;
    for (const sx of [-1, 1]) for (const zz of [1, d - 1]) {                                        // casters
      cyl(g, 1.2, 1.0, rubber(), sx * (w / 2 - 2), z0 + 1.3, zz, 'x', 14);
      box(g, 1.6, 1.4, 1.6, darkSteel(), sx * (w / 2 - 2), z0 + cast - 0.7, zz);
    }
    for (const y of [z0 + cast + 1, z0 + h - 1]) {                                                 // bottom and top frames
      box(g, w, 2, 1.6, frame, 0, y, 0.8); box(g, w, 2, 1.6, frame, 0, y, d - 0.8);
      for (const sx of [-1, 1]) box(g, 1.6, 2, d, frame, sx * (w / 2 - 0.8), y, d / 2);
    }
    for (const sx of [-1, 1]) for (const zz of [3, d - 3]) {                                         // four posts with the 19 in rail flange
      box(g, 1.6, fh, 1.6, frame, sx * (w / 2 - 0.8), z0 + cast + fh / 2, zz < d / 2 ? 0.8 : d - 0.8);
      box(g, 0.75, railH, 2.4, rail, sx * 9.1, base + railH / 2, zz);
      box(g, (w / 2 - 0.8) - 9.1, 1.2, 0.8, frame, sx * ((w / 2 - 0.8 + 9.1) / 2), base + railH / 2, zz);
    }
    const front = d - 3 + 1.2 + 0.03;                                                             // ears sit just proud of the rail face
    for (const [top, n, kind] of it.gear || []) {
      const y0 = base + (top - n) * U, gh = n * U - 0.06, gd = { patch: 4, manager: 3, shelf: 16, switch: 12, router: 11, ups: 20, server: 26, nas: 25 }[kind] || 20;
      if (kind === 'shelf') {                                                                       // cantilever shelf with a small box and two mini PCs on it
        box(g, 19, 0.15, gd, faceLight, 0, y0 + 0.1, front - gd / 2);
        box(g, 7, 1.6, 6, mat('ont white', 0xe8e8e4, 0.5, 0), -5, y0 + 1.0, front - 4);
        for (const x of [2.5, 7.5]) box(g, 4.5, 1.9, 4.5, face, x, y0 + 1.15, front - 3.5);
        continue;
      }
      box(g, 17.2, gh, gd, face, 0, y0 + gh / 2, front - gd / 2);                                   // chassis between the rails
      box(g, 19, gh, 0.12, kind === 'manager' ? frame : kind === 'ups' || kind === 'nas' ? face : faceLight, 0, y0 + gh / 2, front + 0.06);   // ears and front panel
      if (kind === 'patch' || kind === 'switch') {
        for (let k = 0; k < 24; k++) {
          const x = -7.6 + (k % 12) * 1.1 + (k % 12 >= 6 ? 0.8 : 0), yy = y0 + gh / 2 + (k < 12 ? 0.32 : -0.32);
          box(g, 0.55, 0.45, 0.05, port, x, yy, front + 0.13);
          if (k % 3 !== 2) box(g, 0.3, 0.25, 1.2, cable, x, yy, front + 0.7);                      // patch cords between the panel and the switch
        }
        if (kind === 'switch') for (let k = 0; k < 6; k++) box(g, 0.15, 0.15, 0.04, led, 6.8 + k * 0.3, y0 + gh / 2, front + 0.13);
      } else if (kind === 'manager') {
        for (let k = 0; k < 5; k++) box(g, 0.6, gh * 0.8, 1.6, frame, -6 + k * 3, y0 + gh / 2, front + 0.8);
      } else {
        const bays = kind === 'nas' ? 4 : kind === 'server' ? 8 : 0;
        for (let k = 0; k < bays; k++) {
          const bw = kind === 'nas' ? 3.6 : 1.7, x = kind === 'nas' ? -6.3 + k * 4.0 : -7.4 + k * 1.95;
          box(g, bw - 0.2, gh * (kind === 'nas' ? 0.75 : 0.6), 0.06, mat('drive bay', 0x4c5155, 0.5, 0.4), x, y0 + gh / 2, front + 0.16);
          box(g, 0.12, 0.12, 0.04, led, x + bw / 2 - 0.4, y0 + gh * (kind === 'nas' ? 0.78 : 0.75), front + 0.2);
        }
        if (kind === 'router') for (let k = 0; k < 8; k++) box(g, 0.55, 0.45, 0.05, port, -2 + k * 0.8, y0 + gh / 2, front + 0.13);
        if (kind === 'ups') { box(g, 3.2, 1.2, 0.05, screenMat('ups screen', 128, 48, (c, cw, ch) => { c.fillStyle = '#0a2a3a'; c.fillRect(0, 0, cw, ch); word('230 W', '#7fe0ff', 'bold 26px Helvetica, Arial, sans-serif')(c, cw, ch); }, 0.8), 5, y0 + gh / 2, front + 0.15); }
        box(g, 0.14, 0.14, 0.04, led, -8.2, y0 + gh - 0.4, front + 0.16);
      }
    }
    box(g, 1.8, 0.6, 0.8, darkPlastic(), 9.5, base + 1, 2.5);                                         // rear: PDU end and power cord out to the receptacle
    // home run bundle: down the back right post, forward under the bottom shelf and down through the deck (it.hole = [across, forward from the back edge], in)
    const [hx, hz] = it.hole || [-3, 1.5], bx = w / 2 - 3.2, bz = 1.5, top = base + railH - 4, low = z0 + 1.6;
    cyl(g, 0.9, top - low, cable, bx, (top + low) / 2, bz, 'y', 12);
    box(g, 1.6, 1.6, hz - bz + 1.6, cable, bx, low, (hz + bz) / 2);
    box(g, Math.abs(bx - hx) + 1.6, 1.58, 1.58, cable, (bx + hx) / 2, low, hz);
    cyl(g, 1.0, low + 12, cable, hx, (low - 12) / 2, hz, 'y', 12);
    cyl(g, 1.3, 0.5, darkPlastic(), hx, z0 + 0.25, hz, 'y', 16);                                      // grommet in the deck
    return g;
  },
  tote_stacks(s, it) {
    // 27 gal hardware store totes, stacked: black base tapering toward the bottom, a rim with end handles, a yellow snap lid with a
    // raised centre the next tote sits on. it.stacks = [[dx, dy, facing, count]] in plan feet from the item's anchor; each stack's
    // origin is the centre of its back edge, like any item, so its front faces the aisle.
    const [w, h, d] = s, g = new THREE.Group();
    const black = mat('tote black', 0x18191a, 0.55, 0.02), yellow = mat('tote yellow', 0xf2c11a, 0.48, 0.02);
    const body = new THREE.CylinderGeometry(Math.SQRT1_2, Math.SQRT1_2 * 0.91, 1, 4, 1).rotateY(Math.PI / 4);
    const hb = h - 2.4;                                                   // base height under the rim
    for (const [dx, dy, f, n] of it.stacks) {
      const st = new THREE.Group();
      st.position.set(dx * 12, 0, dy * 12); st.rotation.y = THREE.MathUtils.degToRad(180 - f);
      for (let k = 0; k < n; k++) {
        const y = k * h;
        const b = add(st, body, black, 0, y + hb / 2, d / 2); b.scale.set(w - 0.9, hb, d - 0.9);
        box(st, w - 0.3, 0.9, d - 0.3, black, 0, y + hb + 0.15, d / 2);                       // rim
        for (const z of [-0.15, d + 0.15]) box(st, 8.5, 1.4, 1.1, black, 0, y + hb - 0.9, z < 0 ? 0.45 : d - 0.45);   // end handles
        box(st, w, 1.3, d, yellow, 0, y + hb + 0.6 + 0.65, d / 2);                            // lid
        box(st, w - 4.2, 0.5, d - 5.5, yellow, 0, y + h - 0.25 - 0.01, d / 2);                // raised centre
        for (const x of [-w / 2 - 0.12, w / 2 + 0.12]) for (const z of [d * 0.28, d * 0.72]) box(st, 0.5, 1.7, 2.6, yellow, x, y + hb + 0.35, z);   // snap tabs
      }
      g.add(st);
    }
    return g;
  },
  utility_sink(s) {
    // Steelton 522US13621 (A-11 laundry sink, plumbing fixture schedule item 9): 16 gauge stainless, one 36 x 21 x 14 in bowl, rolled
    // front rim, 8 in backsplash with an 8 in centre splash mount faucet (12 in swing spout), galvanized legs with side rails and bullet
    // feet. s = [overall width, height to the splash top, overall depth]. The rim is 36 in up. The faucet shanks go back through the
    // splash to the supply stops behind it; the sink stands 2 1/2 in off the wall so the supplies and the vent rise in that gap.
    const [W, H, D] = s, g = new THREE.Group(), RIM = 36, BW = 36, BD = 21, BH = 14, ST = 0.12;
    const st = steel(), z0 = 2.5, zc = z0 + BD / 2, x1 = W / 2;
    box(g, W, H - RIM, 1, st, 0, (H + RIM) / 2, 0.5);                                       // backsplash
    box(g, W, 0.6, 1.8, st, 0, H - 0.3, 0.9);                                                // splash top return
    box(g, W, 1.5, z0 - 1, st, 0, RIM - 0.75, 1 + (z0 - 1) / 2);                             // back deck
    for (const sx of [-1, 1]) box(g, x1 - BW / 2, 1.5, D - 1, st, sx * (x1 + BW / 2) / 2, RIM - 0.75, 1 + (D - 1) / 2);   // side decks
    box(g, BW, 1.5, D - z0 - BD, st, 0, RIM - 0.75, z0 + BD + (D - z0 - BD) / 2);           // front deck
    cyl(g, 0.75, W, st, 0, RIM - 0.75, D - 0.15, 'x', 16);                                   // rolled front rim
    box(g, BW, ST, BD, st, 0, RIM - BH, zc);                                                 // bowl bottom
    for (const sx of [-1, 1]) box(g, ST, BH, BD, st, sx * (BW / 2 + ST / 2), RIM - BH / 2, zc);
    for (const z of [z0 - ST / 2, z0 + BD + ST / 2]) box(g, BW, BH, ST, st, 0, RIM - BH / 2, z);
    ring(g, 1.75, 0.3, chrome(), 0, RIM - BH + 0.15, zc, 'y', 28);                           // drain basket rim
    cyl(g, 1.6, 0.1, mat('drain shadow', 0x2a2c2e, 0.6, 0.3), 0, RIM - BH + 0.12, zc, 'y', 24);
    cyl(g, 0.75, 5, chrome(), 0, RIM - BH - 2.5, zc, 'y', 16);                               // tailpiece down to the trap
    // legs and rails
    for (const sx of [-1, 1]) for (const z of [z0 + 1, z0 + BD - 1]) {
      cyl(g, 0.8, RIM - BH - 2.0, galv(), sx * (BW / 2 - 1), (RIM - BH) / 2 + 0.25, z, 'y', 16);
      cyl(g, 1.0, 1.6, galv(), sx * (BW / 2 - 1), 0.8, z, 'y', 16, 0.55);                   // adjustable bullet foot
      cyl(g, 1.3, 1.6, galv(), sx * (BW / 2 - 1), RIM - BH - 1.6, z, 'y', 16, 1.0);          // gusset under the bowl
    }
    for (const sx of [-1, 1]) cyl(g, 0.6, BD - 2, galv(), sx * (BW / 2 - 1), 9, zc, 'z', 12);   // side rails
    // splash mount faucet, 8 in centres: two valve bodies with lever handles, a cross bar, a swing spout reaching over the bowl
    const FY = RIM + 4.5;
    for (const sx of [-1, 1]) {
      cyl(g, 0.9, 2.2, chrome(), sx * 4, FY, 2.1, 'z', 18);
      cyl(g, 0.38, 2.0, chrome(), sx * 4, FY, -0.6, 'z', 12);                               // shank back through the splash
      box(g, 0.5, 3.2, 0.7, chrome(), sx * 4, FY + 1.8, 2.6);                               // lever
      box(g, 1.2, 0.35, 0.35, sx < 0 ? red() : blue(), sx * 4, FY + 3.35, 2.6);             // hot and cold marks
    }
    cyl(g, 0.6, 8, chrome(), 0, FY, 2.9, 'x', 14);
    cyl(g, 0.75, 2.6, chrome(), 0, FY + 1.3, 2.9, 'y', 16);
    tube(g, new THREE.Vector3(0, FY + 2.4, 2.9), new THREE.Vector3(0, FY + 2.4, 14.5), 0.45, chrome());
    tube(g, new THREE.Vector3(0, FY + 2.4, 14.5), new THREE.Vector3(0, FY + 0.6, 15.2), 0.45, chrome());
    // behind the sink: quarter turn stops on the supplies
    for (const sx of [-1, 1]) { box(g, 1.3, 1.6, 1.3, chrome(), sx * 4, 18, -1.25); cyl(g, 0.35, 1.6, chrome(), sx * 4 + sx * 1.3, 18, -1.25, 'x', 10); }
    return g;
  },
  linen_shelves(s, it) {
    // Open white oak shelves on side wall cleats, wall to wall in the laundry's west alcove where A-11 draws 3'-0" x 2'-0" B&W cabinets.
    // s = [width wall to wall, top shelf height, deep shelf depth]. it.shelves = [[top of shelf, depth, thickness]] in inches.
    // Stocked for scale: blankets in baskets and stacks low, the 37 in shelf left clear to fold on, bath towels, sheet sets, pillows up top.
    const [W, , ] = s, g = new THREE.Group();
    const oak = mat('shelf oak', 0xd8b78c, 0.5, 0, { map: grain('oak', true) });
    for (const [top, d, t] of it.shelves) {
      box(g, W, t, d, oak, 0, top - t / 2, 0.06 + d / 2);
      for (const sx of [-1, 1]) box(g, 0.75, 1.5, d - 1, oak, sx * (W / 2 - 0.375), top - t - 0.75, 0.06 + (d - 1) / 2);   // cleats
      box(g, W - 1.6, 1.5, 0.75, oak, 0, top - t - 0.75, 0.06 + 0.375);                    // back cleat
    }
    // folded linen: a soft block with rounded front fold, w wide (x), h tall, d deep (z), base centred on x, y, z
    const fab = (c) => mat('linen ' + c.toString(16), c, 0.95, 0);
    const fold = (w, h, d, c, x, y, z) => {
      const geo = new THREE.ExtrudeGeometry(rrShape(d, h, Math.min(h * 0.45, 1.4)), { depth: w, bevelEnabled: false, curveSegments: 6 });
      geo.translate(0, 0, -w / 2); geo.rotateY(Math.PI / 2);
      return add(g, geo, fab(c), x, y + h / 2, z);
    };
    let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5;
    const stack = (n, w, h, d, cols, x, y, z) => { for (let k = 0; k < n; k++) fold(w + rnd() * 0.5, h, d + rnd() * 0.4, cols[k % cols.length], x + rnd() * 0.6, y + k * h, z + rnd() * 0.5); };
    const S = Object.fromEntries(it.shelves.map(([top], i) => [i, top]));
    // bottom shelf: two woven baskets with throws rolled in them
    const wick = mat('basket weave', 0x9a7a52, 0.9, 0), wickD = mat('basket rim', 0x6e5436, 0.85, 0);
    for (const [x, c] of [[-9, 0x8f9a7a], [9, 0xa0583a]]) {
      box(g, 16, 9, 15, wick, x, S[0] + 4.5, 4 + 7.5); box(g, 16.4, 1, 15.4, wickD, x, S[0] + 9, 4 + 7.5);
      cyl(g, 3.6, 13.6, fab(c), x - 3.7, S[0] + 8.2, 11.5, 'z', 18); cyl(g, 3.5, 13.6, fab(c - 0x101010), x + 3.7, S[0] + 8.1, 11.5, 'z', 18);
    }
    // second shelf: folded blankets and quilts, three stacks
    stack(3, 11, 3.8, 15, [0xe8dfcc, 0x55585a, 0xcbb89a], -12.2, S[1], 9);
    stack(3, 11, 4.2, 15, [0x3b4a63, 0xe8dfcc, 0x8f9a7a], 0, S[1], 9);
    stack(2, 11, 4.6, 15, [0xa0583a, 0xd9d2c3], 12.2, S[1], 9);
    // folding shelf: kept clear, a few hand towels at the north end
    stack(3, 9, 1.5, 10, [0xf2efe8, 0xbfc4c6], 13, S[2], 6.5);
    // bath towels
    stack(5, 12, 2.4, 13, [0xf4f2ec, 0xeceae2], -12, S[3], 7.2);
    stack(5, 12, 2.4, 13, [0xf4f2ec, 0xeceae2], 0.2, S[3], 7.2);
    stack(4, 11, 2.4, 13, [0xb9bec0, 0xa9afb2], 12.3, S[3], 7.2);
    // sheet sets (fitted, flat and cases folded into one bundle)
    stack(3, 8.2, 3.0, 12, [0xffffff, 0xf3efe6], -13.4, S[4], 7);
    stack(3, 8.2, 3.0, 12, [0xc9d6e3, 0xbfcedd], -4.5, S[4], 7);
    stack(3, 8.2, 3.0, 12, [0xb7c2a6, 0xadb99b], 4.5, S[4], 7);
    stack(3, 8.2, 3.0, 12, [0xd8cfc0, 0xb9b9b5], 13.4, S[4], 7);
    // top shelf: spare pillows and a folded comforter
    for (const x of [-11.5, -1.5]) column(g, 9.5, 6.5, 13.5, fab(0xf6f4ef), x, S[5] + 3.25, 7.3, 3.0);
    stack(2, 12, 4.2, 13, [0xe9e3d6, 0xdcd5c4], 11.4, S[5], 7.2);
    return g;
  },
  chest_freezer(s, it) {
    // A plain white chest freezer: rounded white cabinet, lid hinged along the long back edge, recessed handle on the front edge,
    // thermostat dial and power light low on the front right, side vent. The lid is its own part so E or a tap lifts it.
    const [w, h, d] = s, g = new THREE.Group();
    const wht = mat('freezer white', 0xf1f1ee, 0.38, 0.05), liner = mat('freezer liner', 0xe2e4e3, 0.55, 0), gasket = mat('freezer gasket', 0x2a2b2c, 0.8, 0);
    const lidT = 2.6, bh = h - lidT, wall = 2.2;
    box(g, w - 1.2, 0.8, d - 1.2, blackMolded(), 0, 0.4, d / 2);                               // base and feet
    column(g, w, 1.4, d, gasket, 0, 1.5, d / 2, 0.9);                                          // dark band at the floor
    column(g, w, bh - 2.2, d, wht, 0, 2.2 + (bh - 2.2) / 2, d / 2, 0.9);                       // cabinet, solid below the cavity
    // the cavity: liner walls inside the top, floor 9 in down, so an open lid shows an inside
    const cav = 13;
    box(g, w - 2 * wall, 0.3, d - 2 * wall, liner, 0, bh - cav, d / 2);
    box(g, w - 2 * wall, cav - 0.2, 0.2, liner, 0, bh - cav / 2, wall + 0.1);
    box(g, w - 2 * wall, cav - 0.2, 0.2, liner, 0, bh - cav / 2, d - wall - 0.1);
    box(g, 0.2, cav - 0.2, d - 2 * wall, liner, -w / 2 + wall + 0.1, bh - cav / 2, d / 2);
    box(g, 0.2, cav - 0.2, d - 2 * wall, liner, w / 2 - wall - 0.1, bh - cav / 2, d / 2);
    const basket = mat('freezer basket', 0xdfe1e2, 0.4, 0.6);
    for (let k = 0; k < 5; k++) box(g, (w - 2 * wall) / 2 - 0.6, 0.25, 0.25, basket, -(w - 2 * wall) / 4 + 0.3 - 0.5 + 1, bh - 1.4 - k * 1.3, d - wall - 0.6);   // hanging wire basket, front rails
    box(g, 0.25, 6, d - 2 * wall - 1, basket, -0.4, bh - 4, d / 2);
    // thermostat dial, power light, side vent
    cyl(g, 1.1, 0.6, whitePlastic(), w / 2 - 3.2, 5.2, d + 0.3, 'z', 24);
    box(g, 0.3, 1.2, 0.4, greyPlastic(), w / 2 - 3.2, 5.2, d + 0.7);
    cyl(g, 0.22, 0.2, mat('freezer power led', 0x3fbf4a, 0.3, 0, { emissive: 0x3fbf4a, emissiveIntensity: 0.6 }), w / 2 - 5.6, 5.2, d + 0.1, 'z', 12);
    for (let k = 0; k < 6; k++) box(g, 0.3, 0.35, 8, mat('vent slat', 0x3c3f42, 0.6), w / 2 + 0.05, 4 + k * 0.9, d / 2);
    // lid: pivot on the back top edge, built around that line
    const lid = new THREE.Group(); lid.name = 'lid';
    column(lid, w, lidT - 0.6, d, wht, 0, 0.6 + (lidT - 0.6) / 2, d / 2, 0.9);
    box(lid, w - 1.4, 0.6, d - 1.4, gasket, 0, 0.3, d / 2);                                    // magnetic gasket under the lid
    box(lid, w - 2 * wall - 0.4, 0.4, d - 2 * wall - 0.4, liner, 0, 0.1, d / 2);               // lid liner, seen when it is up
    box(lid, 9, 0.9, 1.0, greyPlastic(), 0, 0.9, d + 0.3);                                     // handle lip on the front edge
    for (const x of [-w / 2 + 4, w / 2 - 4]) box(lid, 2.4, 1.6, 0.9, greyPlastic(), x, 0.2, -0.45);   // hinges on the back
    lid.userData.hub = [0, bh, 0];
    lid.userData.angle = -(it.lid_open || 80);
    g.userData.lid = lid;
    return g;
  },
  pantry_goods(s, it) {
    // Food and supplies on the pantry shelves, for scale. it.shelves: {wall, face, run [plan ft], depth, tops, kinds}. The item sits at the
    // pantry's northwest inside corner facing south, so local x = plan x and local z = plan y, in inches from that corner.
    const g = new THREE.Group(), X0 = it.at[0], Y0 = it.at[1];
    let seed = 23; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const paper = mat('flour bag paper', 0xf3efe4, 0.85, 0), kraft = mat('kraft paper', 0xb89466, 0.9, 0), card = mat('cardboard', 0xa9845a, 0.9, 0);
    const burlap = mat('rice bag', 0xd8c9a3, 0.95, 0), jarGlass = mat('jar glass', 0xdfeeee, 0.05, 0.1, { transparent: true, opacity: 0.32 });
    const tin = mat('can tin', 0xc9cccf, 0.3, 0.9), lidW = mat('jar lid wood', 0xb08a5c, 0.6, 0), towel = mat('paper towel', 0xfbfbf8, 0.95, 0);
    const binM = mat('pantry bin', 0xeceae4, 0.5, 0), potato = mat('potato', 0x9c7a4c, 0.9, 0), onion = mat('onion', 0xb98a52, 0.7, 0);
    const label = (text, bg, fg) => labelMat('pantry label ' + text + bg, 256, 128, (c, cw, ch) => {
      c.fillStyle = bg; c.fillRect(0, 0, cw, ch); word(text, fg, 'bold 46px Helvetica, Arial, sans-serif')(c, cw, ch);
    });
    const CANS = [0xb3262a, 0x2e6b3a, 0xd8a022, 0x24508f, 0xe0e0d8, 0x7a2f6b];
    const FILL = [0xe8d9a8, 0x8a4b2a, 0xf4f0e6, 0xd09a3c, 0x5a3a2a, 0x6f8f3a];
    const BOX = [[0xd23a2e, 'CEREAL'], [0x2f62a8, 'OATS'], [0xf0c330, 'CRACKERS'], [0x2d7a4a, 'PASTA'], [0x7a4a2a, 'GRANOLA']];
    // each maker puts one thing with its back-left-bottom near (x, 0, z) on the shelf and returns its width along the shelf
    const put = {
      bag25(sg, x, D) { const w = 15; box(sg, w, 5, Math.min(13, D - 1), paper, x + w / 2, 2.5, 0.5 + Math.min(13, D - 1) / 2); plate(sg, 8, 3, label('FLOUR 25 LB', '#f3efe4', '#1f3f78'), x + w / 2, 5.02, 0.5 + Math.min(13, D - 1) / 2, true); return w; },
      rice(sg, x, D) { const w = 12; box(sg, w, 4.5, Math.min(14, D - 1), burlap, x + w / 2, 2.25, 0.5 + Math.min(14, D - 1) / 2); plate(sg, 7, 2.6, label('RICE 20 LB', '#d8c9a3', '#7a2a1c'), x + w / 2, 4.52, 0.5 + Math.min(14, D - 1) / 2, true); return w; },
      water(sg, x, D) { const w = 16, dd = Math.min(10.5, D - 1); box(sg, w, 9.5, dd, mat('water case wrap', 0xcfe3ef, 0.2, 0, { transparent: true, opacity: 0.55 }), x + w / 2, 4.75, 0.5 + dd / 2);
        for (let i = 0; i < 6; i++) for (let j = 0; j < 4; j++) if (j === 3 || i === 0 || i === 5) cyl(sg, 1.25, 8.6, mat('water bottle', 0x9fc6de, 0.1, 0, { transparent: true, opacity: 0.6 }), x + 1.4 + i * 2.65, 4.3, 0.5 + 1.3 + j * (dd - 2.6) / 3, 'y', 10);
        return w; },
      potatoes(sg, x, D) { const w = 13, dd = Math.min(12, D - 1); box(sg, w, 7, dd, mat('basket weave', 0x9a7a52, 0.9, 0), x + w / 2, 3.5, 0.5 + dd / 2);
        for (let k = 0; k < 9; k++) { const m = new THREE.Mesh(new THREE.SphereGeometry(1.6, 10, 8), k % 3 ? potato : onion); m.scale.set(1.2, 0.85, 1); m.position.set(x + 2.2 + (k % 3) * 4.2 + rnd(), 7.3, 0.5 + 2.5 + Math.floor(k / 3) * (dd - 5) / 2); sg.add(m); }
        return w; },
      bin(sg, x, D) { const w = 10, dd = Math.min(14, D - 1); box(sg, w, 6.5, dd, binM, x + w / 2, 3.25, 0.5 + dd / 2);
        plate(sg, 5, 1.6, label(['SNACKS', 'BAKING', 'TEA'][Math.floor(rnd() * 3)], '#ffffff', '#333333'), x + w / 2, 4.2, 0.5 + dd + 0.02); return w; },
      can(sg, x, D) { const c = CANS[Math.floor(rnd() * CANS.length)], m = mat('can label ' + c.toString(16), c, 0.5, 0.1);
        const rows = Math.max(1, Math.floor((D - 1) / 3.3));
        for (let j = 0; j < rows; j++) { cyl(sg, 1.55, 4.0, m, x + 1.6, 2.2, D - 1.9 - j * 3.3, 'y', 18); cyl(sg, 1.5, 0.4, tin, x + 1.6, 0.2, D - 1.9 - j * 3.3, 'y', 18); cyl(sg, 1.5, 0.12, tin, x + 1.6, 4.26, D - 1.9 - j * 3.3, 'y', 18); }
        return 3.3; },
      jar(sg, x, D) { const r = 2.1, hh = 7 + Math.round(rnd() * 3), f = FILL[Math.floor(rnd() * FILL.length)];
        cyl(sg, r - 0.15, hh * 0.75, mat('jar fill ' + f.toString(16), f, 0.95, 0), x + r, hh * 0.375 + 0.05, D - r - 1, 'y', 20);
        cyl(sg, r, hh, jarGlass, x + r, hh / 2, D - r - 1, 'y', 20); cyl(sg, r + 0.05, 0.6, lidW, x + r, hh + 0.3, D - r - 1, 'y', 20);
        return 2 * r + 0.6; },
      flour(sg, x, D) { box(sg, 6, 10, 3.6, paper, x + 3, 5, D - 2.8); plate(sg, 4.6, 2, label('FLOUR', '#f3efe4', '#1f3f78'), x + 3, 5.5, D - 0.98); return 6.4; },
      sugar(sg, x, D) { box(sg, 5.5, 8.5, 3.4, paper, x + 2.75, 4.25, D - 2.7); plate(sg, 4.2, 1.8, label('SUGAR', '#ffffff', '#1d5fae'), x + 2.75, 5, D - 0.98); return 5.9; },
      box(sg, x, D) { const [c, t] = BOX[Math.floor(rnd() * BOX.length)], tall = t === 'PASTA' ? 8.5 : 11.5, wd = t === 'PASTA' ? 5.5 : 7.75;
        box(sg, wd, tall, 2.8, mat('food box ' + t, c, 0.6, 0), x + wd / 2, tall / 2, D - 2.4);
        plate(sg, wd - 1.4, 1.8, label(t, '#' + c.toString(16).padStart(6, '0'), '#ffffff'), x + wd / 2, tall * 0.62, D - 0.98); return wd + 0.5; },
      mixer(sg, x, D) { const w = 9, z = D / 2, red = mat('mixer red', 0xa8242a, 0.25, 0.2);
        box(sg, 8.5, 1.6, 13, red, x + w / 2, 0.8, z); box(sg, 4.5, 11, 4.5, red, x + w / 2, 6.5, z - 4.2);
        column(sg, 6.5, 4.5, 12.5, red, x + w / 2, 12.4, z + 0.5, 2.2); cyl(sg, 3.6, 6, chrome(), x + w / 2, 4.6, z + 3, 'y', 24, 2.8);
        return w + 2; },
      towels(sg, x, D) { const n = D > 11 ? 2 : 1;
        for (let i = 0; i < 3; i++) for (let j = 0; j < n; j++) cyl(sg, 2.7, 11, towel, x + 2.8 + i * 5.5, 5.5, D - 3 - j * 5.6, 'y', 18);
        return 17; },
      tp(sg, x, D) { const n = D > 11 ? 2 : 1; for (let i = 0; i < 3; i++) for (let j = 0; j < n; j++) for (let k = 0; k < 2; k++) cyl(sg, 2.3, 4.2, towel, x + 2.4 + i * 4.7, 2.1 + k * 4.25, D - 2.5 - j * 4.8, 'y', 16);
        return 14.5; },
    };
    const MIX = {
      bulk: ['bag25', 'rice', 'water', 'potatoes'], bins: ['bin', 'bin', 'bin', 'bin', 'bin', 'bin'], mixer: ['mixer', 'bin', 'jar', 'jar', 'jar'],
      baking: ['flour', 'flour', 'sugar', 'sugar', 'jar', 'jar', 'flour', 'jar'], cans: ['can'], jars: ['jar'], boxes: ['box'], paper: ['towels', 'tp', 'towels', 'tp'],
    };
    const IN_ = 12;
    for (const sh of it.shelves) {
      const [a0, a1] = sh.run, len = (a1 - a0) * IN_;
      sh.tops.forEach((top, i) => {
        const sg = new THREE.Group();
        if (sh.wall === 'N') { sg.position.set(((a0 - X0) * IN_), top, (sh.face - Y0) * IN_); }
        else if (sh.wall === 'W') { sg.position.set((sh.face - X0) * IN_, top, (a1 - Y0) * IN_); sg.rotation.y = Math.PI / 2; }
        else { sg.position.set((sh.face - X0) * IN_, top, (a0 - Y0) * IN_); sg.rotation.y = -Math.PI / 2; }
        g.add(sg);
        const list = MIX[sh.kinds[i]] || ['box'];
        let x = 1 + rnd() * 2, k = 0;
        while (true) {
          const kind = list[k % list.length];
          const probe = new THREE.Group(), w = put[kind](probe, x, sh.depth);
          if (x + w > len - 1) break;
          sg.add(...probe.children);
          x += w + 0.4 + (rnd() < 0.15 ? 4 + rnd() * 6 : rnd() * 0.8);     // a few gaps, as on a real shelf
          k++;
        }
      });
    }
    return g;
  },
  car(s, it) { return buildCar(it); },                 // Tesla Model Y and Honda Insight, in vehicles.js
  wall_connector(s) { return buildWallConnector(s); },
  plate_strap(s) {                 // flat galvanized strap across a cut top plate, nail heads in two rows each side of the middle (s = [length, width, thickness] in)
    const [L, w, t] = s, g = new THREE.Group(), nail = mat('nail head', 0x55595c, 0.5, 0.6);
    box(g, L, w, t, galv(), 0, w / 2, t / 2);
    for (const sg of [-1, 1]) for (let k = 0; k < 4; k++) for (const r of [0.4, 1.1]) box(g, 0.28, 0.28, 0.08, nail, sg * (L / 2 - 1.0 - k * 1.25), r, t + 0.04);
    return g;
  },
  generic(s) {
    const [w, h, d] = s, g = new THREE.Group();
    box(g, w, h, d, greyPlastic(), 0, h / 2, d / 2); return g;
  },
};

Object.assign(BUILD, plantingBuilders);          // planted trees, the pad transformer and the gravel drive, in plantings.js

// ---------------------------------------------------------------- placement
function place(g, it) {
  const wrap = new THREE.Group();
  g.scale.set(it.mirror ? -IN : IN, IN, IN);
  wrap.add(g);
  const [x, y, z] = it.at;
  wrap.position.copy(plan(x, y, z || 0));
  wrap.rotation.y = THREE.MathUtils.degToRad(180 - (it.facing || 0));
  return wrap;
}

// polyline runs (pipes): points in plan feet, radius in inches
function buildRun(run) {
  const g = new THREE.Group();
  const m = run.mat === 'pe' ? pe() : run.mat === 'foam' ? foam() : run.mat === 'copper' ? copper() : run.mat === 'condensate' ? greyPlastic() : run.mat === 'pvc' ? whitePlastic() : run.mat === 'pex_hot' ? mat('PEX red', 0xc0322b, 0.5, 0) : run.mat === 'pex_cold' ? mat('PEX blue', 0x2c62b0, 0.5, 0) : run.mat === 'ent' ? mat('ENT blue', 0x2f6fd6, 0.55, 0) : run.mat === 'ser' ? mat('SER cable', 0x3b3d40, 0.7, 0) : run.mat === 'cat6' ? mat('Cat6 blue', 0x2f6fd6, 0.5, 0) : run.mat === 'nm14' ? mat('NM 14 white', 0xe9e6dc, 0.6, 0) : run.mat === 'nm12' ? mat('NM 12 yellow', 0xe6c428, 0.6, 0) : run.mat === 'nm10' ? mat('NM 10 orange', 0xe2761c, 0.6, 0) : run.mat === 'nm8' ? mat('NM 8 black', 0x252628, 0.6, 0) : pe();
  const r = (run.dia || 1.66) / 2 * IN;
  for (const line of run.paths || [run.points]) {    // a planned circuit is a tree: one polyline per branch
    const pts = line.map((p) => plan(p[0], p[1], p[2]));
    for (let i = 0; i < pts.length - 1; i++) tube(g, pts[i], pts[i + 1], r, m);
    for (let i = 1; i < pts.length - 1; i++) { const s = new THREE.Mesh(new THREE.SphereGeometry(r * 1.15, 12, 8), m); s.position.copy(pts[i]); g.add(s); }
  }
  return g;
}

// ducts: { type: supply|return|transfer|erv|exhaust, shape: rect|round, size: [w, h] or dia (in), points: [[x,y,z], ...] plan ft }
function buildDuct(dc) {
  const g = new THREE.Group();
  const m = DUCT[dc.type] || DUCT.supply;
  const src = dc.points.map((p) => p.slice()), boots = [];
  if (dc.shape === 'round' || typeof dc.size === 'number') {
    // A round duct is often taller than its wall register, and its end can reach past the drywall, so it showed around or through the
    // register from the room. Like a real register boot: the round stops about 5 in behind the register and a rectangular boot a
    // little smaller than the register carries on to its back.
    // A floor or ceiling register that the round meets straight up or down gets the same boot (the loft's 8 in round showed
    // around its 4 in wide floor register, 11/27/2026).
    for (const gr of dc.grilles || []) {
      const ax = !gr.wall ? 2 : /[NS]/.test(gr.wall) ? 1 : 0, [o1, o2] = [0, 1, 2].filter((k) => k !== ax), n = src.length;
      for (const [e, nb] of [[n - 1, n - 2], [0, 1]]) {
        const P = src[e], Q = src[nb];
        if (Math.abs(P[ax] - gr.at[ax]) > 0.6 || Math.abs(P[o1] - gr.at[o1]) > 0.05 || Math.abs(P[o2] - gr.at[o2]) > 0.05) continue;
        if (Math.abs(Q[o1] - P[o1]) > 0.01 || Math.abs(Q[o2] - P[o2]) > 0.01) continue;      // the end piece must run straight at the wall, floor or ceiling
        const sgn = Math.sign(Q[ax] - gr.at[ax]) || 1, room = Math.abs(Q[ax] - gr.at[ax]);
        const back = Math.min(5 / 12, room * 0.6);                                          // how far behind the register the round stops
        if ((P[ax] - gr.at[ax]) * sgn < back) P[ax] = gr.at[ax] + sgn * back;
        const A = P.slice(), B = P.slice(); B[ax] = gr.at[ax] + sgn * 0.3 / 12;
        boots.push([A, B, gr.size || [10, 6]]);
        break;
      }
    }
  }
  const pts = src.map((p) => plan(p[0], p[1], p[2]));
  for (const [A, B, sz] of boots) rectDuct(g, plan(A[0], A[1], A[2]), plan(B[0], B[1], B[2]), (sz[0] - 1) * IN, (sz[1] - 1) * IN, m);
  if (dc.shape === 'round' || typeof dc.size === 'number') {
    const r = (typeof dc.size === 'number' ? dc.size : dc.size[0]) / 2 * IN;
    const fm = dc.flex ? (DUCT['flex_' + dc.type] || m) : m;
    for (let i = 0; i < pts.length - 1; i++) tube(g, pts[i], pts[i + 1], dc.flex ? r * 0.94 : r, fm, 18);
    for (let i = 1; i < pts.length - 1; i++) { const s = new THREE.Mesh(new THREE.SphereGeometry(dc.flex ? r * 0.94 : r, 16, 10), fm); s.position.copy(pts[i]); g.add(s); }
    if (dc.flex) {                                  // flex duct: the wire helix shows as a rib every 3 in or so
      const rib = new THREE.TorusGeometry(r * 0.97, r * 0.06, 4, 16), z = new THREE.Vector3(0, 0, 1);
      for (let i = 0; i < pts.length - 1; i++) {
        const d = pts[i + 1].clone().sub(pts[i]), len = d.length(), n = Math.floor(len / (3 * IN));
        if (!n) continue;
        const q = new THREE.Quaternion().setFromUnitVectors(z, d.clone().normalize());
        for (let k = 1; k <= n; k++) { const me = new THREE.Mesh(rib, fm); me.position.copy(pts[i]).addScaledVector(d, k / (n + 1)); me.quaternion.copy(q); g.add(me); }
      }
    }
  } else {
    const [w, h] = dc.size.map((v) => v * IN);
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i].clone(), b = pts[i + 1].clone(), dir = b.clone().sub(a).normalize();
      // lengthen horizontal pieces by half the duct width so corners close
      if (Math.abs(dir.y) < 0.99) { a.addScaledVector(dir, i > 0 ? -w / 2 : 0); b.addScaledVector(dir, i < pts.length - 2 ? w / 2 : 0); }
      rectDuct(g, a, b, w, h, m);
    }
  }
  // registers and grilles: ceiling ones lie flat, wall ones face a compass side (N, S, E or W)
  for (const gr of dc.grilles || []) {
    const [x, y, z] = gr.at, [gw, gh] = (gr.size || [10, 6]).map((v) => v * IN), t = 0.7 * IN;
    const dims = !gr.wall ? [gw, t, gh] : /[NS]/.test(gr.wall) ? [gw, gh, t] : [t, gh, gw];
    const me = new THREE.Mesh(new THREE.BoxGeometry(...dims), DUCT.grille);
    me.position.copy(plan(x, y, z));
    g.add(me);
    const sl = new THREE.Mesh(new THREE.BoxGeometry(dims[0] * (dims[0] > t * 2 ? 0.86 : 1.5), dims[1] * (dims[1] > t * 2 ? 0.8 : 1.5), dims[2] * (dims[2] > t * 2 ? 0.86 : 1.5)), DUCT.slot);
    sl.position.copy(me.position); g.add(sl);
  }
  return g;
}

// ---------------------------------------------------------------- baked geometry removal
// The Blender model has generic appliance boxes (stainless fridge, oven fronts, washer, ...). Triangles of those
// materials whose centre falls inside an item's cull box are dropped at load, so the real models replace them.
// A box with by = [dx, dy] (plan ft) slides its triangles that far instead: pieces that only moved but were merged into
// per material meshes. The box has to hold whole pieces, so no triangle is left stretched between old and new.
export function cullBaked(roots, items) {
  const names = new Set(items.flatMap((it) => it.replaces_nodes || []));
  if (names.size) for (const r of roots) { const gone = []; r.traverse((o) => { if (names.has(o.name)) gone.push(o); }); for (const o of gone) o.removeFromParent(); }
  const boxes = [];
  for (const it of items) for (const c of it.cull || []) {
    const [x0, y0, z0, x1, y1, z1] = c.box;
    boxes.push({ b: new THREE.Box3(plan(Math.min(x0, x1), Math.min(y0, y1), Math.min(z0, z1)), plan(Math.max(x0, x1), Math.max(y0, y1), Math.max(z0, z1))), mats: new Set(c.materials), by: c.by && plan(c.by[0], c.by[1], 0) });
  }
  if (!boxes.length) return 0;
  let dropped = 0;
  const emptied = [];
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), ctr = new THREE.Vector3();
  for (const r of roots) r.traverse((o) => {
    if (!o.isMesh || o.isInstancedMesh || Array.isArray(o.material) || o.userData.house) return;
    const mn = o.material.name || '';
    const hits = boxes.filter((bx) => bx.mats.has(mn));
    if (!hits.length) return;
    let g = o.geometry; if (!g.boundingBox) g.computeBoundingBox();
    const wb = g.boundingBox.clone().applyMatrix4(o.matrixWorld);
    const near = hits.filter((bx) => bx.b.intersectsBox(wb));
    if (!near.length) return;
    const P = g.attributes.position, I = g.index;
    const n = I ? I.count : P.count, keep = [], slide = new Map();
    for (let k = 0; k < n; k += 3) {
      const ia = I ? I.getX(k) : k, ib = I ? I.getX(k + 1) : k + 1, ic = I ? I.getX(k + 2) : k + 2;
      a.fromBufferAttribute(P, ia).applyMatrix4(o.matrixWorld);
      b.fromBufferAttribute(P, ib).applyMatrix4(o.matrixWorld);
      c.fromBufferAttribute(P, ic).applyMatrix4(o.matrixWorld);
      ctr.copy(a).add(b).add(c).divideScalar(3);
      const inside = near.filter((bx) => bx.b.containsPoint(ctr));
      if (inside.some((bx) => !bx.by)) { dropped++; continue; }
      if (inside.length) for (const i of [ia, ib, ic]) slide.set(i, inside[0].by);
      keep.push(ia, ib, ic);
    }
    if (slide.size) {                                        // on its own copy: the export shares geometry between twins
      const inv = o.matrixWorld.clone().invert(), pos = new Float32Array(P.count * 3);     // floats: the export's are quantized to the old bounds
      for (let i = 0; i < P.count; i++) {
        a.fromBufferAttribute(P, i);
        if (slide.has(i)) a.applyMatrix4(o.matrixWorld).add(slide.get(i)).applyMatrix4(inv);
        a.toArray(pos, i * 3);
      }
      o.geometry = g = g.clone();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      g.computeBoundingBox(); g.computeBoundingSphere();
    }
    if (keep.length === n) return;
    if (!keep.length) { emptied.push(o); return; }           // nothing left of it
    g.setIndex(keep);
    g.computeBoundingBox(); g.computeBoundingSphere();
  });
  for (const o of emptied) o.removeFromParent();
  return dropped;
}

// ---------------------------------------------------------------- open web floor trusses
// data.trusses = { regions: [[x0, y0, x1, y1], ...] plan ft, z0 ft (ceiling), depth_in, spacing_in, deck_in }
// Trusses span north-south (an assumption until the truss drawings exist): 2x4 flat chords, W pattern webs.
function buildTrusses(t) {
  const g = new THREE.Group(); g.name = 'Floor trusses';
  if (!t) return g;
  const wood = mat('truss lumber', 0xd9bf8f, 0.8), deckM = mat('attic deck', 0xc9a978, 0.85);
  const geos = [];
  const D = t.depth_in / 12, CH = 1.5 / 12, CW = (t.chord_w_in || 3.5) / 12, WW = (t.web_in || 1.5) / 12, PITCH = (t.web_pitch_in || 0) / 24, sp = t.spacing_in / 12, z0 = t.z0;
  const push = (geo, m4) => { geo.applyMatrix4(m4); geos.push(geo); };
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), one = new THREE.Vector3(1, 1, 1);
  // Held just inside each region and above the ceiling drywall, so no truss face lands on a wall, the ceiling or the
  // loft edge (coplanar faces showed the chords and webs through the drywall).
  const E = 0.05, zb = 0.07, zt = 0.01;
  [...t.regions, ...(t.loft_regions || [])].forEach(([rx0, ry0, rx1, ry1], ri) => {
    const x0 = rx0 + E, x1 = rx1 - E, y0 = ry0 + E, y1 = ry1 - E;
    const L = y1 - y0, xs = [];
    if (t.xs) xs.push(...t.xs[ri]);                // the truss positions worked out by make_equipment.py (measured grid plus extras)
    else if (t.grid_x0 != null) {                       // one grid across the house: trusses run continuous over the walls, so the bays line up
      for (let k = Math.ceil((x0 + CW / 2 - t.grid_x0) / sp - 1e-6); t.grid_x0 + k * sp <= x1 - CW / 2 + 1e-6; k++) xs.push(t.grid_x0 + k * sp);
    } else {
      const n = Math.max(1, Math.round((x1 - x0) / sp));
      for (let i = 0; i <= n; i++) xs.push(Math.min(x1 - CW / 2, Math.max(x0 + CW / 2, x0 + i * (x1 - x0) / n)));
    }
    for (const x of xs) {
      for (const zc of [z0 + zb + CH / 2, z0 + D - zt - CH / 2]) {                         // bottom and top chords
        m4.makeTranslation(...plan(x, y0 + L / 2, zc).toArray());
        push(new THREE.BoxGeometry(CW * F, CH * F, L * F), m4.clone());
      }
      // a solid trimmable end where the truss bears on a wall (measured, 11/20/2026): a block between the chords, webs start past it
      let w0 = y0, w1 = y1;
      for (const [ex, ey0, ey1] of t.solid_ends || []) {
        if (Math.abs(ex - x) > 0.01 || ey1 <= y0 || ey0 >= y1) continue;
        const atN = ey0 <= y0 + 0.2, atS = ey1 >= y1 - 0.2;            // only an end that reaches this region's edge
        if (!atN && !atS) continue;
        const e0 = atN ? y0 : Math.max(ey0, y0), e1 = atN ? Math.min(ey1, y1) : y1, hz = D - zb - zt - 2 * CH - 0.006;
        m4.makeTranslation(...plan(x, (e0 + e1) / 2, z0 + zb + CH + hz / 2).toArray());
        push(new THREE.BoxGeometry(CW * 0.9 * F, hz * F, (e1 - e0) * F), m4.clone());
        if (atN) w0 = Math.max(w0, e1); else w1 = Math.min(w1, e0);
      }
      const WL = w1 - w0, lo = z0 + zb + CH, hi = z0 + D - zt - CH;
      // webs zigzag between the chords. With a measured pitch and a first peak (web_y0) they sit on one grid per bearing wall,
      // so the triangles line up from truss to truss as built (owner, 11/20/2026); otherwise they are spread evenly
      const own = (t.web_y0 || []).find((w) => Math.abs(w[0] - x) < 0.01 && w[2] < ry1), rg = (t.web_y0_region || [])[ri];
      const o = PITCH && (own || (rg != null ? [x, rg] : null));
      const nodes = [];
      if (o) { for (let k = Math.ceil((w0 - o[1]) / PITCH - 1e-6); o[1] + k * PITCH <= w1 + 1e-6; k++) nodes.push([o[1] + k * PITCH, k % 2 === 0 ? hi : lo]); }
      else { const panels = Math.max(2, Math.round(WL / (PITCH || D * 1.5))), pl = WL / panels; for (let k = 0; k <= panels; k++) nodes.push([w0 + k * pl, k % 2 ? hi : lo]); }
      for (let k = 0; WL > 0.3 && k + 1 < nodes.length; k++) {
        const a = plan(x, nodes[k][0], nodes[k][1]), b = plan(x, nodes[k + 1][0], nodes[k + 1][1]);
        const d = b.clone().sub(a), len = d.length();
        q.setFromUnitVectors(new THREE.Vector3(0, 0, 1), d.clone().normalize());
        m4.compose(a.clone().addScaledVector(d, 0.5), q, one);
        push(new THREE.BoxGeometry(WW * F, WW * F, len), m4.clone());
      }
    }
  });
  if (geos.length) {
    const me = new THREE.Mesh(mergeGeometries(geos), wood); me.name = 'Open web floor trusses';
    me.userData.pass = true; me.userData.equipId = t.id; g.add(me);
  }
  const dt = (t.deck_in || 0.75) / 12, decks = [];
  for (const [x0, y0, x1, y1] of t.regions) {
    m4.makeTranslation(...plan((x0 + x1) / 2, (y0 + y1) / 2, z0 + D + dt / 2).toArray());
    const geo = new THREE.BoxGeometry((x1 - x0) * F, dt * F, (y1 - y0) * F); geo.applyMatrix4(m4); decks.push(geo);
  }
  if (decks.length) { const me = new THREE.Mesh(mergeGeometries(decks), deckM); me.name = 'Attic deck on trusses'; me.userData.equipId = t.id; me.userData.deckOverlay = true; g.add(me); }
  const lofts = [];                                                   // the loft's finished floor rides up with its trusses
  for (const [x0, y0, x1, y1] of t.loft_regions || []) {
    m4.makeTranslation(...plan((x0 + x1) / 2, (y0 + y1) / 2, z0 + D + dt / 2).toArray());
    const geo = new THREE.BoxGeometry((x1 - x0) * F, dt * F, (y1 - y0) * F); geo.applyMatrix4(m4); lofts.push(geo);
  }
  if (lofts.length) { const me = new THREE.Mesh(mergeGeometries(lofts), mat('loft floor oak', 0xcbac84, 0.6)); me.name = 'Loft floor on trusses'; me.userData.equipId = t.id; me.userData.deckOverlay = true; g.add(me); }
  return g;
}

// The box in the wall behind an outlet, switch or jack plate (owner, 12/22/2026): blue nail on box for power, orange for low
// voltage, seen with the drywall off, from the bare attic side of a wall, or in a slice. Local frame as the plate's: z 0 is
// the finished wall face, and the box front sits behind the drywall; its back is 2 3/4 in from the face, like the real box.
// Sizes are common new work boxes, ASSUMED until the rough in.
const BOXED = { outlet: 1, switch_plate: 1, data_jack: 1, boost_timer: 1 };
function deviceBox(g, it) {
  const [w, h] = it.size, wide = Math.min(2.25 + ((it.gangs || 1) - 1) * 1.81, Math.max(w - 0.3, 2.2)), tall = Math.min(3.7, h - 0.3);
  const front = it.surface ? 2.0 : -0.7, deep = 2.0, low = it.builder === 'data_jack';
  box(g, wide, tall, deep, low ? mat('low voltage box', 0xd9772b, 0.6, 0) : mat('device box', 0x2f63b8, 0.6, 0), 0, h / 2, front - deep / 2);
}

// ---------------------------------------------------------------- build everything
// Returns one group per layer plus byId, the semantic record behind every clickable thing.
export function buildEquipment(data) {
  const root = new THREE.Group(); root.name = 'Equipment';
  const layers = { appliances: new THREE.Group(), vehicles: new THREE.Group(), storage: new THREE.Group(), mechanical: new THREE.Group(), ducts: new THREE.Group(), fans: new THREE.Group(), lighting: new THREE.Group(), electrical: new THREE.Group(), lowvolt: new THREE.Group(), wiring: new THREE.Group(), ethernet: new THREE.Group(), plantings: new THREE.Group(), site: new THREE.Group(), trusses: buildTrusses(data.trusses) };
  for (const [k, g] of Object.entries(layers)) { g.name = g.name || k; root.add(g); }
  const byId = {};
  for (const it of data.items || []) {
    const fn = BUILD[it.builder] || BUILD.generic;
    const built = fn(it.size, it), rotor = built.userData.rotor;
    if (it.surface) for (const c of built.children) c.position.z += 2.0;      // plate on a box that sits on the face of a post
    if (BOXED[it.builder]) deviceBox(built, it);
    if (it.deck_post) box(built, 3.5, it.deck_post, 1.5, mat('post lumber', 0xc9a26b, 0.8, 0), 0, it.deck_post / 2 - (it.post_below || 0), -0.75);   // a short 2x4 post standing on the deck, post_below inches below the plate
    const obj = place(bake(built), it);
    if (rotor) {                     // a ceiling fan's blades stay their own mesh so they can turn (E or a tap, like a door)
      const r = bake(rotor); r.name = it.id + ' blades'; r.position.set(...rotor.userData.hub);
      r.userData.operable = 'spin'; obj.children[0].add(r);
    }
    const sh = built.userData.shade;
    if (sh) {                        // a roller shade's fabric and hem bar: their own meshes, rolled up and down by E or a click
      const roll = new THREE.Group(); roll.name = it.id + ' roll';
      Object.assign(roll.userData, { operable: 'shade', drop: sh.drop, full: sh.full, blackout: !!it.blackout });
      const f = bake(sh.fabric); f.name = it.id + ' fabric'; f.scale.y = sh.drop; f.userData.shadeFabric = true;
      const h = bake(sh.hem); h.name = it.id + ' hem'; h.position.y = -sh.drop; h.userData.shadeHem = true;
      roll.add(f, h); obj.children[0].add(roll);
    }
    const lid = built.userData.lid;
    if (lid) {                       // a chest freezer lid: its own mesh, swung about its back edge (local x) by E or a tap
      const l = bake(lid); l.name = it.id + ' lid'; l.position.set(...lid.userData.hub);
      Object.assign(l.userData, { operable: 'swing', axis: 'x', open_angle: lid.userData.angle }); obj.children[0].add(l);
    }
    obj.name = it.id;
    obj.traverse((o) => { o.userData.equipId = it.id; if (['fans', 'lighting', 'electrical', 'lowvolt', 'ethernet', 'plantings'].includes(it.layer) || it.builder === 'drive') o.userData.pass = true; });
    (layers[it.layer] || layers.mechanical).add(obj);
    byId[it.id] = { ...it, obj };
  }
  for (const run of data.runs || []) {
    const g = buildRun(run); g.name = run.id;
    g.traverse((o) => { o.userData.equipId = run.info_of || run.id; o.userData.pass = true; });
    layers.mechanical.add(g);
    if (!run.info_of) byId[run.id] = { ...run, obj: g };
  }
  // PLANNED cables (model/make_wiring.py): power circuits and Cat6 home runs, each its own layer under Wiring (owner,
  // 12/22/2026), both off by default. The planned jacks, access points and cameras are items on the ethernet layer.
  for (const [key, runs] of [['wiring', data.wiring], ['ethernet', data.ethernet]]) for (const run of runs || []) {
    const g = buildRun(run); g.name = run.id;
    g.traverse((o) => { o.userData.equipId = run.id; o.userData.pass = true; });
    g.userData.cable = true; g.userData.circuit = run.circuit;         // steps aside for its x-ray copy
    layers[key].add(g);
    byId[run.id] = { ...run, obj: g };
  }
  for (const dc of data.ducts || []) {
    const g = buildDuct(dc); g.name = dc.id;
    g.traverse((o) => { o.userData.equipId = dc.info_of || dc.id; o.userData.pass = true; o.userData.duct = true; o.renderOrder = 5; });
    layers.ducts.add(g);
    if (!dc.info_of) byId[dc.id] = { ...dc, obj: g };
  }
  if (data.trusses) byId[data.trusses.id] = { ...data.trusses, obj: layers.trusses };
  root.updateMatrixWorld(true);
  return { root, layers, byId };
}

export function equipMaterials() { return [...Object.values(M), ...vehicleMaterials(), ...Object.values(DUCT)]; }

// Duct x-ray: the ducts show through the house, but they still hide each other by depth, so the nearer duct is always
// the one on top. They draw after everything else (renderOrder in the transparent list), and a marker drawn just before
// them clears the depth buffer, so the house no longer hides them while duct to duct depth testing stays on. With depth
// testing off, as before, whichever duct three.js happened to sort last won, and runs crossed over and under at random.
const XRAY_ORDER = 1000;
const xrayMarker = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0, 0, 0, 0, 0, 0], 3)),
  new THREE.MeshBasicMaterial({ transparent: true, colorWrite: false, depthWrite: false, depthTest: false }));
xrayMarker.name = 'Duct x-ray depth clear'; xrayMarker.frustumCulled = false; xrayMarker.renderOrder = XRAY_ORDER - 1; xrayMarker.visible = false;
xrayMarker.raycast = () => {}; xrayMarker.userData.pass = true;
// gl.clear only clears depth while depth writes are on, and three.js leaves the mask as the last drawn material set it.
// After a material with depthWrite off (glass, faded walls) the clear silently did nothing, so turn writes on first.
xrayMarker.onBeforeRender = (renderer) => { renderer.state.buffers.depth.setMask(true); renderer.clearDepth(); };
export function setDuctXray(on, ducts) {
  if (ducts && xrayMarker.parent !== ducts) ducts.add(xrayMarker);
  xrayMarker.visible = on;
  for (const [k, m] of Object.entries(DUCT)) {
    if (m.userData.base === undefined) m.userData.base = m.color.getHex();
    m.color.setHex(on ? XRAY[k] : m.userData.base);
    // opaque colour, but in the transparent list so it comes after glass and the faded walls
    m.depthTest = true; m.depthWrite = true; m.transparent = on; m.opacity = 1;
    m.emissive.setHex(on ? XRAY[k] : 0x000000); m.emissiveIntensity = on ? 0.45 : 0;
    m.needsUpdate = true;
  }
  if (ducts) ducts.traverse((o) => { if (o !== xrayMarker && o !== ducts) o.renderOrder = on ? XRAY_ORDER : 5; });
}

// Electric and Ethernet x-ray (owner, 12/22/2026). Each circuit or network drop gets its own colour, and its cable, every
// box it feeds and a tag (breaker name, or drop name) show through the walls, the same way Duct x-ray does: a second depth
// clear after the ducts, then the cables test depth only against each other. The two share that clear, so with both on
// they still hide each other by depth. The x-ray parts are built the first time each is switched on, as their own meshes
// (the batching merges the normal cables by sheath colour, which can't be recoloured one circuit at a time), and the
// normal cables step aside while it is on.
const WIRE_ORDER = XRAY_ORDER + 10;
const wireMarker = xrayMarker.clone(); wireMarker.name = 'Wiring x-ray depth clear'; wireMarker.renderOrder = WIRE_ORDER - 1;
wireMarker.onBeforeRender = xrayMarker.onBeforeRender; wireMarker.raycast = () => {}; wireMarker.visible = false;
export function circuitColour(i, n) {       // evenly spread hues, alternating light and deep so neighbours differ
  return new THREE.Color().setHSL(((i * 0.618034) % 1), 0.85, i % 2 ? 0.45 : 0.6).getHex();
}
function tagSprite(text, hex) {
  const c = document.createElement('canvas'); c.width = 96; c.height = 48;
  const g = c.getContext('2d');
  g.fillStyle = '#' + new THREE.Color(hex).getHexString(); g.beginPath(); g.roundRect(2, 2, 92, 44, 10); g.fill();
  g.fillStyle = new THREE.Color(hex).getHSL({}).l > 0.5 ? '#111' : '#fff'; g.font = 'bold 30px system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText(text, 48, 26);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthTest: true, depthWrite: false, toneMapped: false }));
  s.scale.set(0.3, 0.15, 1); return s;
}
function buildWireXray(runs, byId, name) {
  const g = new THREE.Group(); g.name = name;
  runs.forEach((run, i) => {
    const hex = circuitColour(i, runs.length);
    const m = new THREE.MeshStandardMaterial({ name: `${name} ${run.circuit}`, color: hex, emissive: hex, emissiveIntensity: 0.55, roughness: 0.6, transparent: true, opacity: 1, toneMapped: true });
    const r = Math.max(run.dia || 0.5, 1.1) / 2 * IN;
    const add = (o) => { o.userData.equipId = run.id; o.userData.pass = true; o.userData.wireX = true; o.userData.circuit = run.circuit; o.renderOrder = WIRE_ORDER; o.castShadow = false; g.add(o); };
    const sub = new THREE.Group(); buildRunInto(sub, run.paths || [run.points], r, m); for (const o of [...sub.children]) add(o);
    for (const d of run.devices || []) {
      const it = byId[d], at = it && (it.at || (it.x !== undefined && [it.x, it.y, it.z || 0])); if (!at) continue;
      const box = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.1, 0.1), m);
      box.position.copy(plan(at[0], at[1], (at[2] || 0) + (BOXED[it.builder] ? it.size[1] / 24 : 0))); add(box);      // an outlet's height is its plate's bottom edge
      const tag = tagSprite(run.circuit, hex); tag.position.copy(box.position).add(new THREE.Vector3(0, 0.14, 0));
      tag.userData.pass = true; tag.userData.circuit = run.circuit; tag.raycast = () => {}; tag.renderOrder = WIRE_ORDER + 1; g.add(tag);
    }
  });
  return g;
}
function buildRunInto(g, lines, r, m) {
  for (const line of lines) {
    const pts = line.map((p) => plan(p[0], p[1], p[2]));
    for (let i = 0; i < pts.length - 1; i++) tube(g, pts[i], pts[i + 1], r, m);
    for (let i = 1; i < pts.length - 1; i++) { const s = new THREE.Mesh(new THREE.SphereGeometry(r * 1.15, 12, 8), m); s.position.copy(pts[i]); g.add(s); }
  }
}
// The x-ray group for a cable layer ('wiring' or 'ethernet'), built on first use, for the viewer to show or hide.
const wireX = {};
export function wireXray(equip, data, key) {
  if (!wireX[key]) equip.layers[key].add(wireX[key] = buildWireXray(data[key] || [], equip.byId, key === 'wiring' ? 'Electric x-ray' : 'Ethernet x-ray'));
  return wireX[key];
}
export function setWireClear(equip, on) {     // the depth clear both cable x-rays share
  if (wireMarker.parent !== equip.root) equip.root.add(wireMarker);
  wireMarker.visible = on;
}

// ---------------------------------------------------------------- info card
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// The card leads with what matters day to day: what it is, the model, the price, sizes and specs, and a way to the
// product. Where a fact came from, what was assumed and why it sits where it does are kept, folded away under
// "Notes and sources" (owner, 11/17/2026).
export function infoHTML(it) {
  const inf = it.info || {};
  const specs = (inf.specs || []).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  const notes = (inf.notes || []).map((n) => `<li>${esc(n)}</li>`).join('');
  const linkList = (inf.links || []).map(([t, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`);
  // a bought product with no link on file yet: offer a web search for its model
  if (!linkList.length && inf.model && !it.kind && it.builder) linkList.push(`<a href="https://www.google.com/search?q=${encodeURIComponent(inf.model.split(',')[0])}" target="_blank" rel="noopener">Search the web for this model</a>`);
  const links = linkList.join(' · ');
  const place = inf.placement ? `<p class="place"><b>Placement.</b> ${esc(inf.placement)}</p>` : '';
  return `<div class="eyebrow">${esc(it.category || it.system || '')}</div>
    <h2>${esc(it.name)}</h2>
    ${inf.model ? `<p class="model">${esc(inf.model)}</p>` : ''}
    ${inf.price === 'private' ? `<p class="price"><a href="https://github.com/mullinmax/house-notes/blob/main/costs.md" target="_blank" rel="noopener">Price in the private notes</a></p>` : inf.price ? `<p class="price">${esc(inf.price)}</p>` : ''}
    ${specs ? `<dl>${specs}</dl>` : ''}
    ${links ? `<p class="links">${links}</p>` : ''}
    ${notes || place ? `<details><summary>Notes and sources</summary>${place}${notes ? `<ul>${notes}</ul>` : ''}</details>` : ''}`;
}
