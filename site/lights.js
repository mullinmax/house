// Room lights for the normal (raster) view: every fixture is its own light that stays where it is, is switched like a
// door (E, a click or a tap on the fixture or on the room's wall switch), and lights only its own room.
//
// Why not three.js lights: each one is compiled into every shader (60 lights unrolled 60 times, in every material,
// every time one turns on or off), and a light without a shadow map shines straight through walls and ceilings. The
// old view kept six point lights and moved them to the six fixtures nearest the camera, so lights faded in and out as
// you walked and lit the attic through the ceiling (Maxwell, 11/30/2026).
//
// Here the lights live in a small float texture, one row per light, and one shader loop (not unrolled) walks only the
// lights that are on. Each light carries a fence: one or two boxes (its room, or the open rooms it shares, like the
// kitchen, dining and family area) and a ceiling plane per box (a vaulted ceiling is a slope). A surface outside the
// fence gets nothing from that light. Walls are the fence's sides and a lit wall only lights the side facing the lamp,
// so nothing gets through to the next room, the attic or outdoors. The fence costs a few compares per light per pixel.
//
// Each light is shaped like its fixture: wafers and fan kits are downward cones, lamps and sconces glow all round,
// coves, the study panels, under cabinet strips and windows are flat glowing rectangles that shine from their face.
//
// Daylight: the sun stays the shadowed directional light; the sky comes in through each window as a soft rectangle of
// sky coloured light (a lowered shade dims it). The old flat fill (a sky light and an ambient that reach every surface,
// attic and closets included) is still there for outdoors; indoors it is behind the Fill toggle, off by default.
//
// Bounce and reflections: a small cube picture of the room around the camera (a probe), retaken when you step into
// another room or a light, a shade or the time of day changes, becomes the environment map. Its blurred mips are the
// light the room's own walls throw back (so a downlit room gets a lit ceiling) and its sharp mips are what floors,
// counters and glass reflect. The same picture meters the light, like a camera, for the exposure indoors.
//
// Units: lux times LUX gives three.js irradiance. 1 lm of a cone light spreads over its solid angle; a flat source of
// flux lm shines lm / pi candela straight out of its face.
const F = 0.3048;
const LUX = 0.01;                  // 300 lux in a lit room reads as a bright wall at exposure 1
const W = 5;                       // texels per light row (see pack)
const MAX = 160;                   // rows in the texture: lights in the house plus every window
const WARM = 0xffc690;             // about 3000 K: the Hue wafers and A19s at their evening setting
const METER_KEY = 0.12;            // the meter reading that comes out as a normally exposed room (tuned by eye, kitchen and bedroom 1)
const PROBE = 128;                 // cube face size of the room probe (and of the sky's environment, so materials never recompile)

// ---- plan feet geometry of the house (model/config.toml, house.json): ceilings and the rooms' fences
const NORTH = [9.1624, 0.5417, 0.318338];     // vaulted ceiling north of the clerestory wall: z = z0 + s (y - y0)
const SOUTH = [13.7971, 35.1577, -0.166667];  // kitchen, dining, family vault
const FLAT = [9.0, 0, 0];                     // flat 9 ft ceilings (attic over them)
const GARAGE = [13.1667, 14.0, -0.166667];    // garage roof liner
const HOUSE = [0.333, 0.333, 42.75, 51.67];   // inside faces of the outside walls
const ROOFN = [9.62, 0.5417, 0.318338], ROOFS = [14.3, 35.1577, -0.166667];   // roof tops (with the outside lights' fence)

// Zones: the boxes a light may reach, [x0, y0, z0, x1, y1, z1] plan feet, each with its ceiling.
function zoneTable(rooms) {
  const R = Object.fromEntries((rooms || []).map((r) => [r.name, r]));
  const rect = (n, z0 = -0.5, z1 = 21) => { const r = R[n]; return r ? [r.rect[0], r.rect[1], z0, r.rect[2], r.rect[3], z1] : null; };
  const Z = {};
  const add = (name, parts) => { const p = parts.filter((q) => q[0]); if (p.length) Z[name] = p; };
  for (const n of ['Bedroom 2', 'Bath 2', 'Bedroom 4 / study', 'Closet 2', 'Closet 3', 'Hall 1']) add(n, [[rect(n), NORTH]]);
  add('Bedroom 1', [[rect('Bedroom 1'), NORTH], [[30.25, 10.7, -0.5, 31.12, 15.03, 21], NORTH]]);
  for (const n of ['Bedroom 3', 'Hall 2', 'Linen', 'Laundry', 'Closet 1', 'Utility', 'Pantry', 'Powder', 'Bath 1']) add(n, [[rect(n), FLAT]]);
  const living = [[rect('Living'), NORTH], [[31.12, 22.87, 9.9, 42.5, 34.62, 21], NORTH]];      // the loft is open to the living room
  add('Living', living); add('Loft', living);
  add('Great', [[[0.5, 35.16, -0.5, 42.6, 51.5, 15], SOUTH]]);                                 // kitchen, dining, entry and family: one open room
  add('Attic', [[[0.5, 10.9, 9.0, 42.5, 22.87, 21], NORTH], [[0.5, 22.87, 9.0, 12.12, 34.62, 21], NORTH]]);
  add('Garage', [[rect('Garage', -1, 15), GARAGE]]);
  // outdoors: everything except the house (the inverted fence)
  Z.Outside = [[[HOUSE[0], HOUSE[1], -1, HOUSE[2], 34.9, 30], ROOFN], [[HOUSE[0], 34.9, -1, HOUSE[2], HOUSE[3], 30], ROOFS]];
  Z.Outside.invert = true;
  // Rect edges sit on wall centres or on wall faces; grow them 0.2 ft (under half a 2x4 wall: the next room's floor
  // stays outside) and snap edges near the outside walls out to the wall's inside face.
  for (const [k, parts] of Object.entries(Z)) {
    if (k === 'Outside') continue;
    for (const p of parts) {
      const b = p[0] = p[0].slice();
      b[0] -= 0.2; b[1] -= 0.2; b[3] += 0.2; b[4] += 0.2;
      if (k !== 'Garage') {
        if (b[0] < HOUSE[0] + 0.5) b[0] = HOUSE[0] - 0.05; if (b[1] < HOUSE[1] + 0.5) b[1] = HOUSE[1] - 0.05;
        if (b[3] > HOUSE[2] - 0.5) b[3] = HOUSE[2] + 0.05; if (b[4] > HOUSE[3] - 0.5) b[4] = HOUSE[3] + 0.05;
      }
    }
  }
  return Z;
}
// which zone a point (plan feet) is in, by the rooms' own rects (no margins)
function zoneOf(Z, x, y, z) {
  let best = null;
  for (const [k, parts] of Object.entries(Z)) {
    if (k === 'Outside') continue;
    for (const [b, pl] of parts) {
      if (x < b[0] + 0.2 || x > b[3] - 0.2 || y < b[1] + 0.2 || y > b[4] - 0.2 || z < b[2] || z > b[5]) continue;
      if (z > pl[0] + pl[2] * (y - pl[1]) + 0.3) continue;
      // the loft part of the living fence also matches a light on the loft; the smallest matching box is the room
      const vol = (b[3] - b[0]) * (b[4] - b[1]);
      if (!best || vol < best.vol) best = { k, vol };
    }
  }
  return best ? best.k : 'Outside';
}

// ---- the shader. Lights sit in the texture sorted by zone. A pixel first finds the zone boxes it is in (a few dozen
// compares on uniforms, no texture reads), then walks only those zones' lights: one room's handful, not the house's.
// Outdoors (outside the house's shell) it walks the outside lights instead.
const NP = 24;                     // zone boxes (parts) in the uniform array
const PARS = /* glsl */`
uniform highp sampler2D uLtex;
uniform mat4 uViewInv;
uniform vec4 uZP[${NP * 3}];       // per part: min (w = zone index), max, ceiling plane
uniform vec2 uZR[${NP}];           // per zone: first row, rows
uniform int uNP;
uniform vec2 uOut;                 // the outside lights' rows
uniform vec4 uEnv[9];              // the house's shell: 3 boxes (min, max, roof plane)
uniform vec2 uTune;               // x: indoor bounce saturation kept, y: env specular left on rough surfaces
uniform vec4 uMix;                 // x: flat fill indoors, y: environment in the probe's room, z: elsewhere indoors, w: outdoors
uniform int uProbe;                // the probe's zone, -1 for none
bool lzIn(vec3 p, vec4 mn, vec4 mx, vec4 pl) {
  return all(greaterThanEqual(p, mn.xyz)) && all(lessThanEqual(p, mx.xyz)) && dot(pl.xyz, p) + pl.w >= 0.0;
}
vec4 lTx(int c, int i) { return texelFetch(uLtex, ivec2(c, i), 0); }
void lShade(int i, vec3 lwp, inout IncidentLight lgt) {
  vec4 t0 = lTx(0, i), t1 = lTx(1, i), t2 = lTx(2, i), t3 = lTx(3, i);
  vec3 lp = t0.xyz;
  if (t0.w > 1.5) {                         // flat source: the nearest point of its rectangle
    vec4 t4 = lTx(4, i);
    vec3 rel = lwp - lp, v = cross(t2.xyz, t4.xyz);
    lp += t4.xyz * clamp(dot(rel, t4.xyz), -t3.y, t3.y) + v * clamp(dot(rel, v), -t3.z, t3.z);
  }
  vec3 L = lp - lwp;
  float d2 = dot(L, L), dist = sqrt(d2);
  L /= max(dist, 1e-4);
  float att = 1.0 / (d2 + t3.w);
  if (t1.w > 0.0) { float r = clamp(1.0 - pow(dist / t1.w, 4.0), 0.0, 1.0); att *= r * r; }
  float ce = dot(-L, t2.xyz);
  if (t0.w > 1.5) att *= max(ce, 0.0);
  else if (t0.w > 0.5) att *= smoothstep(t2.w, t3.x, ce);
  else {                                    // a drum shade: open top and bottom, only a little through the fabric
    float sd = lTx(4, i).w;
    if (sd > 0.0) att *= mix(sd, 1.0, smoothstep(0.3, 0.7, abs(L.y)));
  }
  lgt.color = t1.rgb * att;
  lgt.direction = normalize((viewMatrix * vec4(L, 0.0)).xyz);
}
`;
const LOOP = /* glsl */`
vec3 lwp = (uViewInv * vec4(geometryPosition, 1.0)).xyz;
bool lIndoor = lzIn(lwp, uEnv[0], uEnv[1], uEnv[2]) || lzIn(lwp, uEnv[3], uEnv[4], uEnv[5]) || lzIn(lwp, uEnv[6], uEnv[7], uEnv[8]);
bool lInProbe = false;
{
  IncidentLight lgt; lgt.visible = true;
  int lastZ = -1;
  for (int p = 0; p < ${NP}; p++) {
    if (p >= uNP) break;
    vec4 mn = uZP[p * 3];
    if (!lzIn(lwp, mn, uZP[p * 3 + 1], uZP[p * 3 + 2])) continue;
    int z = int(mn.w);
    if (z == lastZ) continue;               // both boxes of one zone: its lights once
    lastZ = z;
    if (z == uProbe) lInProbe = true;
    #if defined( RE_Direct )
    int i0 = int(uZR[z].x), n = int(uZR[z].y);
    for (int i = 0; i < 64; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt);
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
    #endif
  }
  #if defined( RE_Direct )
  if (!lIndoor) {
    int i0 = int(uOut.x), n = int(uOut.y);
    for (int i = 0; i < 16; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt);
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
  }
  #endif
}
`;
const MIX = /* glsl */`
{
  float envK = lIndoor ? (lInProbe ? uMix.y : uMix.z) : uMix.w;
  #if defined( RE_IndirectDiffuse )
  irradiance *= lIndoor ? uMix.x : 1.0;
  iblIrradiance *= envK;
  // a 128 px probe overstates colour bleed from one saturated surface (the red floor on a white ceiling), so indoor
  // bounce keeps only part of its tint
  if (lIndoor) iblIrradiance = mix(vec3(dot(iblIrradiance, vec3(0.2126, 0.7152, 0.0722))), iblIrradiance, uTune.x);
  #endif
  #if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
  radiance *= envK;
  #ifdef STANDARD
  // matte paint and plaster: the probe's split sum still gives a grazing sheen, damp it on rough surfaces
  radiance *= mix(1.0, uTune.y, smoothstep(0.55, 0.85, material.roughness));
  #endif
  #endif
}
`;

export function createLights({ THREE, scene, camera, renderer, toast = () => {} }) {
  const tex = new THREE.DataTexture(new Float32Array(W * MAX * 4), W, MAX, THREE.RGBAFormat, THREE.FloatType);
  tex.needsUpdate = true;
  const U = {
    uLtex: { value: tex }, uViewInv: { value: new THREE.Matrix4() },
    uZP: { value: Array.from({ length: NP * 3 }, () => new THREE.Vector4()) }, uZR: { value: Array.from({ length: NP }, () => new THREE.Vector2()) },
    uNP: { value: 0 }, uOut: { value: new THREE.Vector2() }, uProbe: { value: -1 },
    uEnv: { value: Array.from({ length: 9 }, () => new THREE.Vector4()) },
    uMix: { value: new THREE.Vector4(0, 0, 0, 1) },
    uTune: { value: new THREE.Vector2(0.4, 0.15) },
  };
  const toWorldBox = (b) => [new THREE.Vector3(b[0] * F, b[2] * F, b[1] * F), new THREE.Vector3(b[3] * F, b[5] * F, b[4] * F)];
  // plan ceiling z <= z0 + s (y - y0) as a world plane n.p + d >= 0, a little above the ceiling
  const toWorldPlane = (pl, lift = 0.25) => {
    const n = new THREE.Vector3(0, -1, pl[2]), l = n.length();
    return [n.divideScalar(l), (F * (pl[0] + lift - pl[2] * pl[1])) / l];
  };

  // patch every lit material: three.js calls this for any material without its own onBeforeCompile; materials that
  // have one (the slice cap) call it themselves
  function patch(sh) {
    if (!sh.fragmentShader.includes('#include <lights_fragment_begin>')) return;
    Object.assign(sh.uniforms, U);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <lights_pars_begin>', '#include <lights_pars_begin>\n' + PARS)
      .replace('#include <lights_fragment_maps>', '#include <lights_fragment_maps>\n' + MIX)
      .replace('#include <lights_fragment_begin>', '#include <lights_fragment_begin>\n' + LOOP);
  }
  THREE.Material.prototype.onBeforeCompile = patch;

  // ---- state
  let Z = {}, built = false, night = false, fill = false, probeOn = true, openTop = false, fixturesOff = false;
  const lights = [];               // every light: fixtures and windows
  const groups = new Map();        // switch group key -> { key, label, room, lights: [], on, ops: [] }
  const glow = [];                 // [material, light, base emissive intensity, on intensity]
  const shades = [];               // { op, windows: [] }
  let dirty = true, probeDirty = true, probeZone = null, probeWhy = '';
  const winSky = new THREE.Color(0xc4d4e8);

  function makeZone(name) {
    const parts = Z[name] || Z.Outside, w = [];
    for (let i = 0; i < 2; i++) {
      const p = parts[i];
      if (!p) { w.push(null); continue; }
      const [mn, mx] = toWorldBox(p[0]), [n, d] = toWorldPlane(p[1], parts.invert ? 0.0 : 0.25);
      w.push({ mn, mx, n, d });
    }
    return { name, parts: w, invert: !!parts.invert };
  }

  function addLight(L) {
    const l = { id: L.id, kind: L.kind, type: L.type || 'point', pos: L.pos, dir: L.dir || new THREE.Vector3(0, -1, 0), u: L.u || new THREE.Vector3(1, 0, 0),
      half: L.half || [0, 0], lm: L.lm || 600, color: new THREE.Color(L.color || WARM), angle: L.angle || 60, inner: L.inner ?? 0.35, range: L.range || 0,
      zone: makeZone(L.zone), zoneName: L.zone, key: L.key, level: 0, want: 0, window: !!L.window, shadeK: 1, area: L.area || 0, lum: 0.3, sun: 0, node: L.node || null, drum: L.drum || 0 };
    // normalise the colour to unit luminance so lumens mean the same for any tint
    const lum = 0.2126 * l.color.r + 0.7152 * l.color.g + 0.0722 * l.color.b; l.color.multiplyScalar(1 / Math.max(lum, 1e-3));
    lights.push(l);
    if (l.key) {
      let g = groups.get(l.key);
      if (!g) groups.set(l.key, g = { key: l.key, label: L.label || l.key, room: L.room, lights: [], on: false, ops: [] });
      g.lights.push(l); l.group = g;
    }
    return l;
  }

  // ---- build from the model's data (plan feet)
  function build({ rooms, items, manifestLights, lightsMoved, lightsRemoved, records }) {
    Z = zoneTable(rooms);
    {   // the house's inside, for the flat fill and the probe's reach: the two halves under the roof, and the garage
      const parts = [[[HOUSE[0], HOUSE[1], -1, HOUSE[2], 34.9, 30], NORTH], [[HOUSE[0], 34.9, -1, HOUSE[2], HOUSE[3], 30], SOUTH], [[63.1, 15, -1, 95.1, 43, 20], GARAGE]];
      // (shell planes lift 0.6 ft: the roof's underside sits above the vaulted drywall)
      parts.forEach(([b, pl], i) => {
        const [mn, mx] = toWorldBox(b), [n, d] = toWorldPlane(pl, 0.6);
        U.uEnv.value[i * 3].set(mn.x, mn.y, mn.z, 1); U.uEnv.value[i * 3 + 1].set(mx.x, mx.y, mx.z, 0); U.uEnv.value[i * 3 + 2].set(n.x, n.y, n.z, d);
      });
    }
    const P = (x, y, z) => new THREE.Vector3(x * F, z * F, y * F);
    const front = (deg) => { const a = THREE.MathUtils.degToRad(deg || 0); return new THREE.Vector3(Math.sin(a), 0, -Math.cos(a)); };
    const roomKey = { 'Great room': 'Dining', Entry: 'Entry / family', Family: 'Entry / family', 'Bath 1 shower': 'Bath 1', 'Bath 1 toilet': 'Bath 1', Hall: 'Hall 1' };
    const keyOf = (room) => roomKey[room] || room;
    const gone = new Set(lightsRemoved || []);
    const lmOf = {};          // lumens and kind of the exported lights, by where they ended up
    for (const L of manifestLights || []) {
      if (gone.has(L.name)) continue;
      const mv = lightsMoved && lightsMoved[L.name];
      const p = mv ? mv : [L.pos[0] / F, -L.pos[1] / F, L.pos[2] / F];
      lmOf[L.name] = { p, lm: L.intensity_lm, room: L.room };
    }
    const near = (x, y, r = 1.0) => Object.entries(lmOf).find(([, q]) => Math.hypot(q.p[0] - x, q.p[1] - y) < r);
    const used = new Set();
    for (const it of items || []) {
      const [x, y, z] = it.at, fr = front(it.facing);
      const k = it.room === 'Great room' ? (x < 20 ? 'Kitchen' : 'Dining') : keyOf(it.room);     // the two great room wafers: one by the island, one over the table
      if (it.builder === 'can_light') {
        const m = near(x, y); if (m) used.add(m[0]);
        const lm = m ? Math.min(m[1].lm || 800, 2500) : 800;
        // a wafer is 1/16 in under the drywall, pointing straight down (a sloped ceiling tilts it a little; the cone hides that)
        const zone = zoneOf(Z, x, y, z - 1);
        addLight({ id: it.id, kind: 'wafer', type: 'spot', pos: P(x, y, z - 0.08), angle: 60, inner: 0.25, lm: lm * 0.85, zone, key: zone === 'Outside' ? 'Porch' : k, room: k, label: `${k} ceiling lights` });
      } else if (it.builder === 'ceiling_fan' && it.light) {
        const m = near(x, y, 1.5); if (m) used.add(m[0]);
        const zk = m ? m[1].p[2] : z - 2.6;
        addLight({ id: it.id, kind: 'fan kit', type: 'spot', pos: P(x, y, zk), angle: 80, inner: 0.15, lm: m ? m[1].lm || 1600 : 1600, zone: zoneOf(Z, x, y, zk - 1), key: k, room: k, label: `${k} ceiling light` });
      } else if (it.builder === 'soft_panel') {
        // the diffuser faces the room (facing), centre 5 ft up; strip rows behind about 1,400 lm on the key, half on the fill
        const c = P(x, y, it.at[2] + it.size[1] / 24).addScaledVector(fr, 0.06);
        addLight({ id: it.id, kind: 'panel', type: 'rect', pos: c, dir: fr, u: new THREE.Vector3(0, 1, 0).cross(fr).normalize(), half: [it.size[0] / 24 * F, it.size[1] / 24 * F],
          lm: /key/.test(it.id) ? 1400 : 700, color: 0xfff0e0, zone: zoneOf(Z, x, y, 5), key: k, room: k, label: `${k} lights` });
      } else if (it.builder === 'cove') {
        // strip on a ledge, aimed up the slope and into the room: a long flat source tipped up
        const dir = new THREE.Vector3(0, 1, 0).addScaledVector(fr, 0.55).normalize();
        const u = new THREE.Vector3(0, 1, 0).cross(fr).normalize();
        addLight({ id: it.id, kind: 'cove', type: 'rect', pos: P(x, y, z + 0.4).addScaledVector(fr, 0.1), dir, u, half: [it.size[0] / 24 * F, 0.06], lm: 2200, color: 0xffd2a6,
          zone: zoneOf(Z, x + fr.x * 1.5, y + fr.z * 1.5, z), key: k, room: k, label: `${k} lights` });
      } else if (it.builder === 'strip_light') {
        addLight({ id: it.id, kind: 'under cabinet', type: 'rect', pos: P(x, y, z - 0.02), dir: new THREE.Vector3(0, -1, 0), u: new THREE.Vector3(0, 1, 0).cross(fr).normalize(), half: [it.size[0] / 24 * F, 0.025],
          lm: 550, color: 0xfff0dc, zone: zoneOf(Z, x, y, z), key: `${k} under cabinet`, room: k, label: 'Under cabinet lights' });
      } else if (it.builder === 'sconce') {
        addLight({ id: it.id, kind: 'sconce', type: 'point', drum: 0.3, pos: P(x, y, z + 0.45).addScaledVector(fr, 0.4 * F), lm: 450, zone: zoneOf(Z, x + fr.x, y + fr.z, z), key: k, room: k, label: `${k} lights` });
      } else if (it.builder === 'porch_lantern') {
        addLight({ id: it.id, kind: 'lantern', type: 'point', pos: P(x, y, z + 0.45).addScaledVector(fr, 0.35 * F), lm: 450, zone: 'Outside', key: 'Porch', room: 'Porch', label: 'Front door lights', outside: true });
      }
    }
    // lamps from the furniture export, and the outside wall lights
    for (const [name, q] of Object.entries(lmOf)) {
      if (used.has(name) || /^Light /.test(name)) continue;
      const [x, y, z] = q.p, lamp = q.room === 'lamp', zone = q.room === 'exterior' ? 'Outside' : zoneOf(Z, x, y, z);
      const id = name.replace(/ bulb$/, '');
      if (lamp) {
        const pend = /pendant/.test(id), floor = /floor|nook/.test(id);
        addLight({ id, kind: pend ? 'pendant' : 'lamp', type: 'point', drum: pend ? 0 : 0.35, pos: P(x, y, z), lm: pend ? 650 : floor ? 1100 : 550, zone,
          key: pend ? (/island/.test(id) ? 'Kitchen pendants:island' : 'Dining') : `lamp:${id}`, room: zone, label: pend ? (/island/.test(id) ? 'Island pendants' : 'Dining lights') : 'Lamp', node: id });
      } else addLight({ id, kind: 'wall light', type: 'point', pos: P(x, y, z), lm: 500, zone: 'Outside', key: 'Outside lights', room: 'Outside', label: 'Outside wall lights', node: name });
    }
    // windows: sky light through each pane, from its inside face
    for (const r of records || []) {
      if (r.kind !== 'window' && r.kind !== 'door') continue;
      for (const p of r.parts || []) {
        if (p[1] !== 'Glass') continue;
        let b;
        if (p[0] === 'b') b = p.slice(2, 8);
        else if (p[0] === 'x') { const v = p[2], xs = [], ys = [], zs = []; for (let i = 0; i < v.length; i += 3) { xs.push(v[i]); ys.push(v[i + 1]); zs.push(v[i + 2]); } b = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys), Math.min(...zs), Math.max(...zs)]; }
        else continue;
        const dx = b[1] - b[0], dy = b[3] - b[2], cx = (b[0] + b[1]) / 2, cy = (b[2] + b[3]) / 2, cz = (b[4] + b[5]) / 2;
        const alongX = dx > dy;                  // the pane runs along x: it faces north or south
        let n = null, zone = null;
        for (const s of [1, -1]) {
          const qx = alongX ? cx : cx + s * 1.2, qy = alongX ? cy + s * 1.2 : cy, zz = zoneOf(Z, qx, qy, cz);
          if (zz !== 'Outside') { n = alongX ? [0, s] : [s, 0]; zone = zz; break; }
        }
        if (!n) continue;
        const dir = new THREE.Vector3(n[0], 0, n[1]), w = (alongX ? dx : dy) * F, h = (b[5] - b[4]) * F;
        const lw = addLight({ id: r.id, kind: 'window', type: 'rect', pos: P(cx, cy, cz).addScaledVector(dir, 0.05), dir, u: new THREE.Vector3(0, 1, 0).cross(dir).normalize(),
          half: [w / 2, h / 2], area: w * h, zone, window: true, color: winSky.getHex() });
        lw.planX = [b[0], b[1]]; lw.planY = [b[2], b[3]]; lw.planZ = [b[4], b[5]];
      }
    }
    setupZones();
    built = true; dirty = true; probeDirty = true;
    if (pendingNodes.length) { const p = pendingNodes; pendingNodes = []; adoptNodes(p); }
    console.log(`lights: ${lights.filter((l) => !l.window).length} fixtures in ${groups.size} switch groups, ${lights.filter((l) => l.window).length} windows`);
  }

  // ---- objects in the scene that belong to a light: the fixture's glowing parts get their own material (so one
  // lamp glows, not every lamp of that kind), and the fixture becomes a switch you can click
  const glowMat = new Map();
  function ownGlow(mesh, l, onI) {
    const mats = [].concat(mesh.material), out = [];
    for (const m of mats) {
      if (!m || !m.emissive || (m.emissive.r + m.emissive.g + m.emissive.b === 0 && !/shade|glass|bulb|diffuser|lens|opal/i.test((m.name || '') + ' ' + mesh.name))) { out.push(m); continue; }
      const key = m.uuid + '|' + l.key;
      let c = glowMat.get(key);
      if (!c) {
        c = m.clone(); c.name = m.name + ' (' + l.key + ')';
        if (c.emissive.r + c.emissive.g + c.emissive.b === 0) c.emissive.set(WARM);
        glowMat.set(key, c); glow.push([c, l, onI]);
        c.emissiveIntensity = 0;
      }
      out.push(c);
    }
    mesh.material = Array.isArray(mesh.material) ? out : out[0];
  }
  function lightOp(g) {
    return { type: 'light', reach: 30 * F, group: g, get target() { return g.on ? 1 : 0; }, set target(v) { setGroup(g.key, !!v, true); } };
  }
  // equipment.js items (wafers, fan kits, panels, coves, sconces, lanterns, strips; wall switches; shades)
  function adoptEquipment(equip) {
    const byId = equip.byId;
    for (const l of lights) {
      const it = l.id && byId[l.id];
      if (!it || !it.obj || l.window) continue;
      const onI = { wafer: 6, 'fan kit': 3, panel: 3, cove: 6, 'under cabinet': 5, sconce: 1.6, lantern: 2.5 }[l.kind] || 3;
      it.obj.traverse((o) => { if (o.isMesh) ownGlow(o, l, onI); });
      if (l.group) { const op = lightOp(l.group); l.group.ops.push(op); it.obj.userData._op = op; }
    }
    // wall switches: the room's lights (not its plug in lamps or the under cabinet strip)
    for (const it of Object.values(byId)) {
      if (it.builder !== 'switch_plate' || !it.obj) continue;
      const room = it.room;
      const g = groups.get(room) || [...groups.values()].find((q) => q.room === room && !/lamp:|under cabinet|pendants/.test(q.key));
      const op = g ? lightOp(g) : { type: 'light', reach: 6 * F, group: null, get target() { return 0; }, set target(v) { toast(room === 'Attic' ? 'No light on this switch yet: the attic has no fixture in the plan' : 'No light on this switch in the model yet'); } };
      if (g) g.ops.push(op);
      op.reach = 6 * F;
      it.obj.userData._op = op;
    }
    // shades: their fabric rolls down over the window; a lowered one dims that window's light
    for (const it of Object.values(byId)) {
      if (it.builder !== 'roller_shade' || !it.obj) continue;
      let roll = null; it.obj.traverse((o) => { if (o.userData.operable === 'shade') roll = o; });
      if (!roll) continue;
      const x = it.at[0], half = it.size[0] / 24, onNorth = it.facing === 180;
      const wins = lights.filter((l) => l.window && Math.abs(it.at[1] - (l.planY[0] + l.planY[1]) / 2) < 1.5 && l.planX[0] < x + half && l.planX[1] > x - half && Math.abs(it.at[2] - l.planZ[1]) < 2.5);
      roll.userData.blackout = !!it.blackout;
      shades.push({ obj: roll, wins, blackout: !!it.blackout, item: it, north: onNorth });
    }
    dirty = true; probeDirty = true;
  }
  // glTF nodes from the furniture export: lamps and pendants, by name
  let pendingNodes = [];
  function adoptNodes(nodes) {
    if (!built) { pendingNodes.push(...nodes); return; }      // parts that came in before the lights were built
    for (const node of nodes) {
      if (node.userData._lightDone) continue;
      let l = null;
      for (let p = node; p && !l; p = p.parent) { const n = (p.name || '').replace(/_\d+$/, ''); l = lights.find((q) => q.node && (q.node === n || q.node === n.replace(/ bulb$/, ''))); }
      if (!l) {     // nearest lamp within 0.6 m of the node's middle
        const bb = new THREE.Box3().setFromObject(node); if (bb.isEmpty()) continue;
        const c = bb.getCenter(new THREE.Vector3());
        let best = 0.6; for (const q of lights) if (q.node && q.pos.distanceTo(c) < best) { best = q.pos.distanceTo(c); l = q; }
      }
      if (!l || !l.group) continue;
      node.traverse((o) => { o.userData._lightDone = true; });
      if (l.kind === 'pendant') fixPendant(node, l);
      else node.traverse((o) => { if (o.isMesh) ownGlow(o, l, 2.2); });
      if (!node.userData._op) { const op = lightOp(l.group); l.group.ops.push(op); node.userData._op = op; }
    }
  }
  // The exported globe pendant is one "glass" mesh (globe, stem and canopy together, exported fully metallic, so it
  // vanished in a dark room) and a small glowing bulb. The glass is split: the globe becomes frosted opal that glows
  // softly when the light is on, the stem and canopy plain dark metal. Only the bulb is bright. Its stem stopped short
  // of the vaulted ceiling, so a cord and a canopy run up to the ceiling (Maxwell, 11/30/2026: they floated in midair).
  const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3();
  function fixPendant(node, l) {
    node.updateMatrixWorld(true);
    const meshes = []; node.traverse((o) => { if (o.isMesh) meshes.push(o); });
    const bulb = meshes.find((m) => m.material && m.material.emissive && m.material.emissive.getHex() !== 0);
    const centre = bulb ? new THREE.Box3().setFromObject(bulb).getCenter(new THREE.Vector3()) : l.pos.clone();
    if (bulb) ownGlow(bulb, l, 8);
    const metal = new THREE.MeshStandardMaterial({ color: 0x1e1e1e, metalness: 0.7, roughness: 0.35, name: 'pendant stem' });
    let top = centre.y, clip = null;
    for (const m of meshes) {
      if (m === bulb) continue;
      const g = m.geometry, P = g.attributes.position, idx = g.index ? g.index.array : null, n = idx ? idx.length : P.count;
      clip = clip || m.material.clippingPlanes;
      // globe: everything below the neck, the first height above the widest point where the glass is thinner than a
      // fifth of its width (a profile of the widest vertex in 1 cm slices)
      const bb = new THREE.Box3().setFromObject(m), r = Math.max(bb.max.x - bb.min.x, bb.max.z - bb.min.z) / 2;
      const cx = (bb.min.x + bb.max.x) / 2, cz = (bb.min.z + bb.max.z) / 2, nb = Math.ceil((bb.max.y - bb.min.y) / 0.01) + 1;
      const prof = new Float32Array(nb).fill(-1);
      for (let i = 0; i < P.count; i++) {
        _a.fromBufferAttribute(P, i).applyMatrix4(m.matrixWorld);
        const k = Math.floor((_a.y - bb.min.y) / 0.01); prof[k] = Math.max(prof[k], Math.hypot(_a.x - cx, _a.z - cz));
      }
      let kw = 0; for (let k = 0; k < nb; k++) if (prof[k] > prof[kw]) kw = k;
      let kn = nb; for (let k = kw; k < nb; k++) if (prof[k] >= 0 && prof[k] < r * 0.2) { kn = k; break; }
      const neck = bb.min.y + kn * 0.01;
      top = Math.max(top, bb.max.y);
      const globe = [], rest = [];
      for (let t = 0; t < n; t += 3) {
        const a = idx ? idx[t] : t, b = idx ? idx[t + 1] : t + 1, c = idx ? idx[t + 2] : t + 2;
        _a.fromBufferAttribute(P, a).applyMatrix4(m.matrixWorld); _b.fromBufferAttribute(P, b).applyMatrix4(m.matrixWorld); _c.fromBufferAttribute(P, c).applyMatrix4(m.matrixWorld);
        _a.add(_b).add(_c).multiplyScalar(1 / 3);
        (_a.y < neck ? globe : rest).push(a, b, c);
      }
      const opal = m.material.clone();
      Object.assign(opal, { metalness: 0, roughness: 0.4, transparent: true, opacity: 0.82, depthWrite: false, name: 'pendant opal' });
      opal.color.set(0xf4f1ea); opal.emissive.set(WARM); opal.emissiveIntensity = 0;
      glow.push([opal, l, 0.9]);
      if (rest.length) {
        const g2 = g.clone(); g2.setIndex(rest); g.setIndex(globe); g.computeBoundingSphere(); g2.computeBoundingSphere();
        const sm = new THREE.Mesh(g2, Object.assign(metal.clone(), { clippingPlanes: m.material.clippingPlanes, clipShadows: true }));
        sm.name = m.name + ' stem'; sm.position.copy(m.position); sm.quaternion.copy(m.quaternion); sm.scale.copy(m.scale);
        m.parent.add(sm); sm.updateMatrixWorld(true); sm.userData._lightDone = true;
      }
      m.material = opal; m.castShadow = false;
    }
    // cord and canopy up to the ceiling over it
    const pz = l.pos;
    const zone = Z[l.zoneName] && Z[l.zoneName][0];
    if (zone) {
      const pl = zone[1], yPlan = pz.z / F, ceil = (pl[0] + pl[2] * (yPlan - pl[1])) * F;
      const len = ceil - top;
      if (len > 0.02) {
        const cm = Object.assign(metal.clone(), { clippingPlanes: clip, clipShadows: true });
        const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, len + 0.01, 8), cm);
        cord.position.set(centre.x, top + len / 2, centre.z);
        const can = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.025, 24), cm);
        can.position.set(centre.x, ceil - 0.0125, centre.z);
        for (const o of [cord, can]) { o.name = l.id + ' cord'; o.userData._lightDone = true; o.userData.pass = true; o.updateMatrixWorld(true); node.attach(o); }
      }
    }
  }

  // ---- switching
  function setGroup(key, on, user = false) {
    const g = groups.get(key); if (!g) return;
    g.on = on;
    for (const l of g.lights) l.want = on ? 1 : 0;
    dirty = true;
    if (user) probeWhy = 'switch';
    api.onChange && api.onChange(g, user);
  }
  function setNight(on) {
    night = on;
    for (const g of groups.values()) setGroup(g.key, on);
    dirty = true; probeDirty = true;
  }

  // ---- the texture: lights that are on, grouped by zone; each zone's rows and boxes go in the uniforms
  const _v = new THREE.Vector3(), _bx = new THREE.Box3(), _fr = new THREE.Frustum(), _pm = new THREE.Matrix4();
  let zoneIdx = new Map();         // zone name -> index (uZR), set up in build
  function setupZones() {
    const names = [...new Set(lights.filter((l) => !l.zone.invert).map((l) => l.zoneName))];
    zoneIdx = new Map(names.map((n, i) => [n, i]));
    let p = 0;
    for (const n of names) for (const part of makeZone(n).parts) {
      if (!part || p >= NP) continue;
      const i = zoneIdx.get(n);
      U.uZP.value[p * 3].set(part.mn.x, part.mn.y, part.mn.z, i); U.uZP.value[p * 3 + 1].set(part.mx.x, part.mx.y, part.mx.z, 0);
      U.uZP.value[p * 3 + 2].set(part.n.x, part.n.y, part.n.z, part.d); p++;
    }
    U.uNP.value = p;
    if (names.length > NP || p >= NP) console.warn('lights: too many zones for the shader', names.length, p);
  }
  function pack(all = false) {
    const d = tex.image.data; let n = 0;
    _fr.setFromProjectionMatrix(_pm.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const order = [...zoneIdx.keys(), 'Outside'];
    for (const zn of order) {
      const start = n, out = zn === 'Outside';
      // a zone whose boxes are all out of view changes nothing on screen (the probe packs everything)
      const zl = lights.filter((l) => (out ? l.zone.invert : !l.zone.invert && l.zoneName === zn));
      let vis = all || out || !zl.length;
      if (!vis) for (const p of zl[0].zone.parts) if (p && _fr.intersectsBox(_bx.set(p.mn, p.mx))) { vis = true; break; }
      if (vis) for (const l of zl) {
        let k = l.level;
        if (l.window) k = l.shadeK * (l.sun || 0);
        else if (fixturesOff) k = 0;
        if (k <= 1e-3 || n >= MAX || n - start >= (out ? 16 : 64)) continue;
        const o = n * W * 4, c = l.color;
        let I;
        if (l.type === 'spot') { const om = 2 * Math.PI * (1 - Math.cos(THREE.MathUtils.degToRad(l.angle * (1 - l.inner * 0.5)))); I = l.lm / om; }
        else if (l.type === 'rect') I = l.window ? l.lum * l.area : l.lm / Math.PI;
        else I = l.lm / (4 * Math.PI) * (l.drum ? 1.3 : 1);   // a drum sends the side light up and down
        I *= k * (l.window ? 1 : LUX);
        const type = l.type === 'spot' ? 1 : l.type === 'rect' ? 2 : 0;
        const cosO = Math.cos(THREE.MathUtils.degToRad(l.angle)), cosI = Math.cos(THREE.MathUtils.degToRad(l.angle * (1 - l.inner)));
        const soft = l.type === 'rect' ? (4 * l.half[0] * l.half[1]) / Math.PI * 0.25 + 0.01 : 0.02;
        d.set([l.pos.x, l.pos.y, l.pos.z, type], o);
        d.set([c.r * I, c.g * I, c.b * I, l.range], o + 4);
        d.set([l.dir.x, l.dir.y, l.dir.z, cosO], o + 8);
        d.set([cosI, l.half[0], l.half[1], soft], o + 12);
        d.set([l.u.x, l.u.y, l.u.z, l.type === 'point' ? (l.drum || 0) : 0], o + 16);
        n++;
      }
      if (out) U.uOut.value.set(start, n - start);
      else U.uZR.value[zoneIdx.get(zn)].set(start, n - start);
    }
    tex.needsUpdate = true;
    pack.count = n;
    return n;
  }

  // ---- the probe: environment map of the room around the camera (bounce and reflections), and the light meter
  const pmrem = new THREE.PMREMGenerator(renderer);
  const cubeRT = new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType, generateMipmaps: false });
  const cubeCam = new THREE.CubeCamera(0.05, 60, cubeRT);
  let envRT = null, skyCube = null, envIsSky = false, meter = 1, exposure = 1;
  function envTarget() {
    if (!envRT) {       // a PMREM of a black cube, so every material compiles once with an environment map of this size
      const black = new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType });
      envRT = pmrem.fromCubemap(black.texture); black.dispose();
    }
    return envRT;
  }
  function setSky(equirect) {
    skyCube = skyCube || new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType });
    skyCube.fromEquirectangularTexture(renderer, equirect);
    envIsSky = false; probeDirty = true;
  }
  function useSky() {
    if (envIsSky || !skyCube) return;
    pmrem.fromCubemap(skyCube.texture, envTarget()); envIsSky = true;
  }
  const meterBuf = new Uint16Array(PROBE * PROBE * 4);
  function capture(where, zoneName) {
    const sceneEnvI = scene.environmentIntensity, bg = scene.background, fog = scene.fog;
    scene.environmentIntensity = 0;      // one bounce: the probe sees the room lit directly
    scene.fog = null;
    const before = U.uMix.value.clone(); U.uMix.value.set(fill ? 1 : 0, 0, 0, 1);
    pack(true);
    cubeCam.position.copy(where); cubeCam.updateMatrixWorld(true);
    const L0 = camera.layers.mask; cubeCam.layers.mask = camera.layers.mask;
    for (const c of cubeCam.children) c.layers.mask = L0;
    const sm = renderer.shadowMap.autoUpdate; renderer.shadowMap.autoUpdate = false;
    cubeCam.update(renderer, scene);
    pmrem.fromCubemap(cubeRT.texture, envTarget()); envIsSky = false;
    // light meter: log average luminance of the probe's faces but the floor (every 4th pixel; black night windows and
    // a window's bright sky clamped), like a camera's averaging meter
    let sum = 0, cnt = 0;
    for (let f = 0; f < 6; f++) {
      if (f === 3) continue;                  // not the floor under your feet (three.js face 3 looks down)
      renderer.readRenderTargetPixels(cubeRT, 0, 0, PROBE, PROBE, meterBuf, f);
      for (let y = 2; y < PROBE; y += 4) for (let x = 2; x < PROBE; x += 4) {
        const i = (y * PROBE + x) * 4;
        const lum = 0.2126 * THREE.DataUtils.fromHalfFloat(meterBuf[i]) + 0.7152 * THREE.DataUtils.fromHalfFloat(meterBuf[i + 1]) + 0.0722 * THREE.DataUtils.fromHalfFloat(meterBuf[i + 2]);
        if (Number.isFinite(lum)) { sum += Math.log(THREE.MathUtils.clamp(lum, 0.002, 4)); cnt++; }
      }
    }
    meter = cnt ? Math.exp(sum / cnt) : 0.1;
    renderer.shadowMap.autoUpdate = sm;
    scene.environmentIntensity = sceneEnvI; scene.background = bg; scene.fog = fog;
    U.uMix.value.copy(before); dirty = true;
    probeZone = zoneName; U.uProbe.value = zoneIdx.has(zoneName) ? zoneIdx.get(zoneName) : -1;
  }

  // ---- per frame
  let lastZone = null, settle = 0, probeAt = new THREE.Vector3(), wasSun = null;
  function update(dt, { sunOn = !night, sunLevel = 1, outsideView = false } = {}) {
    if (!built) return;
    // fades (0.2 s), windows follow the sun
    let fading = false;
    for (const l of lights) {
      if (l.window) { const s = sunOn ? sunLevel : 0; if (l.sun !== s) { l.sun = s; dirty = true; } continue; }
      if (l.level !== l.want) { l.level = l.want > l.level ? Math.min(l.want, l.level + dt / 0.2) : Math.max(l.want, l.level - dt / 0.2); dirty = true; fading = true; }
    }
    for (const [m, l, onI] of glow) { const v = fixturesOff ? 0 : l.level * onI; if (m.emissiveIntensity !== v) m.emissiveIntensity = v; }
    for (const s of shades) {
      const t = s.obj.userData._op ? s.obj.userData._op.t : 0, k = 1 - t * (s.blackout ? 0.97 : 0.85);
      for (const w of s.wins) if (w.shadeK !== k) { w.shadeK = k; dirty = true; if (!fading) probeWhy = 'shade'; }
    }
    U.uViewInv.value.copy(camera.matrixWorld);
    // which room the camera is in
    const p = camera.position, zone = zoneOf(Z, p.x / F, p.z / F, p.y / F), inside = zone !== 'Outside' && !openTop && !outsideView;
    if (zone !== lastZone) { lastZone = zone; probeDirty = true; settle = 0.15; }
    if (sunOn !== wasSun) { wasSun = sunOn; probeDirty = true; }
    if (probeWhy && !fading) { probeDirty = true; probeWhy = ''; }
    if (probeOn && inside && camera.position.distanceTo(probeAt) > 2.5) { probeDirty = true; settle = Math.max(settle, 0.4); }
    settle -= dt;
    if (inside && probeOn) {
      if (probeDirty && settle <= 0 && !fading) {
        probeDirty = false; probeAt.copy(camera.position);
        capture(camera.position, zone);
      }
      U.uMix.value.set(fill ? 1 : 0, 1, 0.35, 0);
      scene.environmentIntensity = 1;
    } else {
      useSky(); probeZone = null; U.uProbe.value = -1;
      U.uMix.value.set(fill ? 1 : 0, fill ? 1 : 0, fill ? 1 : 0, 1);
      scene.environmentIntensity = night ? 0.04 : 0.6;
      meter = 0;
    }
    // exposure: indoors, a camera's meter (the probe's log average), eased over half a second
    let want = 1;
    if (inside && probeOn && meter > 0) want = THREE.MathUtils.clamp(METER_KEY / meter, night ? 0.8 : 1, night ? 2 : 12);
    exposure += (want - exposure) * Math.min(1, dt / 0.5);
    if (dirty) { dirty = false; pack(); }
    return exposure;
  }

  // ---- three.js lights for Photo mode's path tracer (it traces real shadows, so no fences)
  function forPhoto() {
    const out = [];
    for (const l of lights) {
      if (l.window || l.level < 0.02 || fixturesOff) continue;
      const c = l.color.clone();
      let L;
      if (l.type === 'spot') { L = new THREE.SpotLight(c, 1, 0, THREE.MathUtils.degToRad(l.angle), l.inner, 2); L.target.position.copy(l.pos).add(l.dir); }
      else if (l.type === 'rect') { L = new THREE.RectAreaLight(c, 1, l.half[0] * 2, l.half[1] * 2); L.position.copy(l.pos); L.lookAt(_v.copy(l.pos).add(l.dir)); }
      else L = new THREE.PointLight(c, 1, 0, 2);
      L.position.copy(l.pos);
      // same lumens as the normal view, in the same units
      if (l.type === 'rect') L.intensity = (l.lm * LUX * l.level) / (Math.PI * l.half[0] * l.half[1] * 4);
      else if (l.type === 'spot') L.intensity = (l.lm * LUX * l.level) / (2 * Math.PI * (1 - Math.cos(THREE.MathUtils.degToRad(l.angle * (1 - l.inner * 0.5)))));
      else L.intensity = (l.lm * LUX * l.level) / (4 * Math.PI);
      out.push(L);
    }
    return out;
  }

  const api = {
    patch, build, adoptEquipment, adoptNodes, setGroup, setNight, update, setSky, forPhoto, uniforms: U, lights, groups, shades,
    envTexture: () => envTarget().texture,
    isOn: (key) => !!(groups.get(key) && groups.get(key).on),
    get fill() { return fill; }, set fill(v) { fill = !!v; dirty = true; probeDirty = true; },
    get probe() { return probeOn; }, set probe(v) { probeOn = !!v; probeDirty = true; },
    get openTop() { return openTop; }, set openTop(v) { if (openTop !== !!v) { openTop = !!v; probeDirty = true; } },
    get fixturesOff() { return fixturesOff; }, set fixturesOff(v) { fixturesOff = !!v; dirty = true; },
    get exposure() { return exposure; }, get meter() { return meter; }, get probeZone() { return probeZone; },
    invalidate() { probeDirty = true; dirty = true; },
    zoneAt: (x, y, z) => zoneOf(Z, x, y, z), _cube: cubeRT,
    skyColor: winSky,
    onChange: null,
  };
  // window brightness (lum on each window): sky radiance seen through clear double glazing, in three.js units like the
  // hemisphere light's sky (1.1 irradiance on an open roof is about 0.35 radiance)
  api.setWindowLum = (v) => { for (const l of lights) if (l.window) l.lum = v; dirty = true; probeDirty = true; };
  return api;
}
