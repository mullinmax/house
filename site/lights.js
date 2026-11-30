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
// Bounce: every room gets a small cube picture taken from its middle (a probe), boiled down to nine numbers of
// spherical harmonics in the light texture: the light its own walls throw back (a downlit room gets a lit ceiling).
// Every room keeps its own, so a room looks the same seen through a doorway as from inside it. They are retaken only
// when a light, a shade or the time of day changes, never because the camera moved (Maxwell, 11/30/2026: the old probe
// followed the camera and the light shifted as he walked). Reflections (their own toggle): the probe of the room you
// are in becomes the environment map that floors, counters and glass reflect. The probe also meters the room like a
// camera for the exposure indoors, which eases over a second when you change rooms.
//
// Units: lux times LUX gives three.js irradiance. 1 lm of a cone light spreads over its solid angle; a flat source of
// flux lm shines lm / pi candela straight out of its face.
const F = 0.3048;
const LUX = 0.01;                  // 300 lux in a lit room reads as a bright wall at exposure 1
const W = 5;                       // texels per light row (see pack)
const MAX = 160;                   // rows in the texture: lights in the house plus every window
const WARM = 0xffc690;             // about 3000 K: the Hue wafers and A19s at their evening setting
const METER_KEY = 0.12;            // the meter reading that comes out as a normally exposed room (tuned by eye, kitchen and bedroom 1)
const NZ = 32;                     // zones with a bounce (spherical harmonics) row pair in the texture
const SHROW = MAX;                 // first of those rows
const NPO = 80;                    // portals (door openings between rooms), one row each after the bounce rows
const PROW = MAX + NZ * 2;
const BOUNCE_GAIN = 1.8;           // the room's further bounces, on top of the probe's one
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
const NP = 32;                     // zone boxes (parts) in the uniform array
const PARS = /* glsl */`
uniform highp sampler2D uLtex;
uniform vec2 uPR[${NZ}];           // per room: first portal row, rows (each opening is listed once from each side)
uniform float uPK;                 // the glow of each opening with the next room's bounce (0 with Bounce off)
uniform vec4 uZP[${NP * 3}];       // per part: min (w = zone index), max, ceiling plane
uniform vec2 uZR[${NP}];           // per zone: first row, rows
uniform int uNP;
uniform vec2 uOut;                 // the outside lights' rows
uniform vec4 uEnv[9];              // the house's shell: 3 boxes (min, max, roof plane)
uniform vec2 uTune;               // x: indoor bounce saturation kept, y: env specular left on rough surfaces
uniform vec4 uMix;                 // x: flat fill indoors, y: bounce (each room's harmonics), z: reflections in the probe's room, w: environment outdoors
uniform int uProbe;                // the probe's zone, -1 for none
bool lzIn(vec3 p, vec4 mn, vec4 mx, vec4 pl) {
  return all(greaterThanEqual(p, mn.xyz)) && all(lessThanEqual(p, mx.xyz)) && dot(pl.xyz, p) + pl.w >= 0.0;
}
vec4 lTx(int c, int i) { return texelFetch(uLtex, ivec2(c, i), 0); }
void lShade(int i, vec3 lwp, inout IncidentLight lgt, out vec3 lpo, vec3 aim) {
  vec4 t0 = lTx(0, i), t1 = lTx(1, i), t2 = lTx(2, i), t3 = lTx(3, i);
  vec3 lp = t0.xyz;
  if (t0.w > 1.5) {                         // flat source: the nearest point of its rectangle
    vec4 t4 = lTx(4, i);
    vec3 rel = lwp - lp, v = cross(t2.xyz, t4.xyz);
    // seen through an opening (aim = the opening's middle): the part of the rectangle on the line through it
    if (dot(aim, aim) > 0.0) { vec3 dd = aim - lwp; float den = dot(t2.xyz, dd); if (abs(den) > 1e-5) { float tt = dot(t2.xyz, lp - lwp) / den; if (tt > 0.0) rel = lwp + dd * tt - lp; } }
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
  lpo = lp;
}
// does the segment from a surface point to a light pass through portal q (a door opening's rectangle)? 0..1, soft by 2 cm
float lPortal(int q, vec3 lwp, vec3 lp) {
  vec4 c = lTx(0, ${PROW} + q), u = lTx(1, ${PROW} + q), v = lTx(2, ${PROW} + q);
  vec3 n = cross(u.xyz, v.xyz), d = lp - lwp;
  float den = dot(n, d);
  if (abs(den) < 1e-6) return 0.0;
  float t = dot(n, c.xyz - lwp) / den;
  if (t <= 0.0 || t >= 1.0) return 0.0;
  vec3 r = lwp + d * t - c.xyz;
  return (1.0 - smoothstep(u.w - 0.02, u.w, abs(dot(r, u.xyz)))) * (1.0 - smoothstep(v.w - 0.02, v.w, abs(dot(r, v.xyz))));
}
`;
const LOOP = /* glsl */`
// world position from this render's own view matrix (the probe's cube faces are renders too)
vec3 lwp = transpose(mat3(viewMatrix)) * (geometryPosition - viewMatrix[3].xyz);
bool lIndoor = lzIn(lwp, uEnv[0], uEnv[1], uEnv[2]) || lzIn(lwp, uEnv[3], uEnv[4], uEnv[5]) || lzIn(lwp, uEnv[6], uEnv[7], uEnv[8]);
bool lInProbe = false;
int lZone = -1, lFirst = -1;
// a wall face between two rooms sits in both rooms' boxes: it belongs to the room it faces (a step along its normal)
vec3 lwN = inverseTransformDirection(geometryNormal, viewMatrix);
vec3 lwq = lwp + lwN * 0.12;
{
  IncidentLight lgt; lgt.visible = true;
  vec3 lp;
  int lastZ = -1;
  for (int p = 0; p < ${NP}; p++) {
    if (p >= uNP) break;
    vec4 mn = uZP[p * 3];
    if (!lzIn(lwp, mn, uZP[p * 3 + 1], uZP[p * 3 + 2])) continue;
    int z = int(mn.w);
    if (z == lastZ) continue;               // both boxes of one zone: its lights once
    lastZ = z;
    if (lFirst < 0) lFirst = z;
    if (lZone < 0 && lzIn(lwq, mn, uZP[p * 3 + 1], uZP[p * 3 + 2])) lZone = z;
    #if defined( RE_Direct )
    int i0 = int(uZR[z].x), n = int(uZR[z].y);
    for (int i = 0; i < 64; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt, lp, vec3(0.0));
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
    #endif
  }
  if (lZone < 0) lZone = lFirst;
  lInProbe = lZone >= 0 && lZone == uProbe;
  // a surface in no room's box but inside the house (a jamb or a wall end in a thick wall between two rooms): the
  // nearest room within a foot lights it
  if (lZone < 0 && lIndoor) for (int p = 0; p < ${NP}; p++) {
    if (p >= uNP) break;
    vec4 mn = uZP[p * 3], mx = uZP[p * 3 + 1];
    if (!lzIn(lwp, mn - vec4(0.3), mx + vec4(0.3), uZP[p * 3 + 2] + vec4(0.0, 0.0, 0.0, 0.3))) continue;
    lZone = int(mn.w);
    #if defined( RE_Direct )
    int i0 = int(uZR[lZone].x), n = int(uZR[lZone].y);
    for (int i = 0; i < 64; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt, lp, vec3(0.0));
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
    #endif
    break;
  }
  // the next room's lights through each open doorway of this room: only along lines that pass through the opening
  #if defined( RE_Direct )
  if (lZone >= 0) for (int j = 0; j < 12; j++) {         // this room's openings only (rows sorted by room)
    if (j >= int(uPR[lZone].y)) break;
    int q = int(uPR[lZone].x) + j;
    vec4 pz = lTx(3, ${PROW} + q);
    int other = int(pz.x);
    if (pz.z < 0.01) continue;
    int i0 = int(uZR[other].x), n = int(uZR[other].y);
    for (int i = 0; i < 64; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt, lp, lTx(0, ${PROW} + q).xyz);
      float k = lPortal(q, lwp, lp) * pz.z;
      if (k <= 0.0) continue;
      lgt.color *= k;
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
    // the opening itself glows with the next room's bounce: light off that room's lit floor and walls (one more bounce
    // each time the probes are retaken), so a hall off a sunny kitchen is not black
    if (uPK > 0.0) {
      vec4 c = lTx(0, ${PROW} + q), u = lTx(1, ${PROW} + q), v = lTx(2, ${PROW} + q);
      vec3 n = cross(u.xyz, v.xyz) * pz.y;      // into the other room
      vec3 shc[9];
      for (int k = 0; k < 9; k++) shc[k] = texelFetch(uLtex, ivec2(k - (k / 5) * 5, ${SHROW} + other * 2 + k / 5), 0).rgb;
      vec3 E = max(shGetIrradianceAt(n, shc), vec3(0.0));
      vec3 rel = lwp - c.xyz;
      vec3 q0 = c.xyz + u.xyz * clamp(dot(rel, u.xyz), -u.w, u.w) + v.xyz * clamp(dot(rel, v.xyz), -v.w, v.w);
      vec3 L = q0 - lwp; float d2 = dot(L, L); L *= inversesqrt(max(d2, 1e-6));
      float area = 4.0 * u.w * v.w;
      float att = area / (d2 + area * 0.08 + 0.01) * max(dot(L, n), 0.0);
      lgt.color = E * (0.31831 * att * pz.z * uPK);
      lgt.direction = normalize((viewMatrix * vec4(L, 0.0)).xyz);
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
  }
  #endif
  #if defined( RE_Direct )
  if (!lIndoor) {
    int i0 = int(uOut.x), n = int(uOut.y);
    for (int i = 0; i < 16; i++) {
      if (i >= n) break;
      lShade(i0 + i, lwp, lgt, lp, vec3(0.0));
      RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
    }
  }
  #endif
}
`;
const MIX = /* glsl */`
{
  #if defined( RE_IndirectDiffuse )
  if (lIndoor) {
    // the flat fill is the sky's environment and the ambient, all or nothing
    irradiance *= uMix.x;
    iblIrradiance *= uMix.x;
    if (lZone >= 0 && uMix.y > 0.0) {      // this room's bounce
      vec3 shc[9];
      for (int k = 0; k < 9; k++) shc[k] = texelFetch(uLtex, ivec2(k - (k / 5) * 5, ${SHROW} + lZone * 2 + k / 5), 0).rgb;
      vec3 b = max(shGetIrradianceAt(inverseTransformDirection(geometryNormal, viewMatrix), shc), vec3(0.0)) * uMix.y;
      // a probe overstates colour bleed from one saturated surface (the red floor on a white ceiling): keep part of it
      b = mix(vec3(dot(b, vec3(0.2126, 0.7152, 0.0722))), b, uTune.x);
      iblIrradiance += b;
    }
  } else iblIrradiance *= uMix.w;
  #endif
  #if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
  radiance *= lIndoor ? (lInProbe ? uMix.z : 0.0) : uMix.w;
  #ifdef STANDARD
  // matte paint and plaster: the probe's split sum still gives a grazing sheen, damp it on rough surfaces
  radiance *= mix(1.0, uTune.y, smoothstep(0.55, 0.85, material.roughness));
  #endif
  #endif
}
`;

export function createLights({ THREE, scene, camera, renderer, toast = () => {} }) {
  const tex = new THREE.DataTexture(new Float32Array(W * (MAX + NZ * 2 + NPO) * 4), W, MAX + NZ * 2 + NPO, THREE.RGBAFormat, THREE.FloatType);
  tex.needsUpdate = true;
  const U = {
    uLtex: { value: tex }, uPR: { value: Array.from({ length: NZ }, () => new THREE.Vector2()) }, uPK: { value: 1 },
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
  let Z = {}, built = false, night = false, fill = false, bounceOn = true, reflectOn = true, openTop = false, fixturesOff = false;
  const lights = [];               // every light: fixtures and windows
  const groups = new Map();        // switch group key -> { key, label, room, lights: [], on, ops: [] }
  const glow = [];                 // [material, light, base emissive intensity, on intensity]
  const shades = [];               // { op, windows: [] }
  let dirty = true, probeWhy = '';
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
    if (built) return;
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
    buildPortals(records || []);
    built = true; dirty = true; probeWhy = 'change';
    if (pendingNodes.length) { const p = pendingNodes; pendingNodes = []; adoptNodes(p); }
    console.log(`lights: ${lights.filter((l) => !l.window).length} fixtures in ${groups.size} switch groups, ${lights.filter((l) => l.window).length} windows`);
  }

  // ---- portals: the openings between rooms. A surface sees the next room's lights only along lines through the
  // opening, so kitchen light spills through the hall opening onto the hall floor and walls in the opening's shape
  // instead of stopping at the room's edge (Maxwell, 11/30/2026: a sharp cutoff, like a screen over the hall). Doors
  // pass light as far as they are open.
  // Openings through the clerestory wall (model/config.toml passages: x0, x1, head): the pantry, hall 1 and the living
  // room (barn doors). The mudroom cubby and coat cabinet openings are left out: they are alcoves, not ways into Bath 1
  // (which their plan box overlaps).
  const PASSAGES = [[0.743, 3.443, 6.67], [12.122, 16.206, 8.0], [20.914, 26.914, 7.71]];
  const CLER = [34.616, 35.158];
  const portals = [];
  let doorOps = new Map(), doorList = null, doorN = -1;
  function addPortal(b, ops, name) {     // b: plan feet x0, x1, y0, y1, z0, z1
    const dx = b[1] - b[0], dy = b[3] - b[2], alongX = dx > dy, cx = (b[0] + b[1]) / 2, cy = (b[2] + b[3]) / 2, cz = (b[4] + b[5]) / 2;
    const side = (s) => zoneOf(Z, alongX ? cx : cx + s * 1.2, alongX ? cy + s * 1.2 : cy, Math.min(cz, b[4] + 4));
    const za = side(1), zb = side(-1);
    if (za === zb || za === 'Outside' || zb === 'Outside' || !zoneIdx.has(za) || !zoneIdx.has(zb)) return;
    portals.push({ name, za: zoneIdx.get(za), zb: zoneIdx.get(zb), rooms: [za, zb], c: new THREE.Vector3(cx * F, cz * F, cy * F),
      // cross(u, up) points into za
      u: alongX ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 0, -1), hw: (alongX ? dx : dy) / 2 * F, hh: (b[5] - b[4]) / 2 * F, ops, open: ops.length ? 0 : 1 });
  }
  function buildPortals(records) {
    portals.length = 0;
    for (const r of records) {
      if (r.kind !== 'door' || !r.ops) continue;
      for (const o of r.ops) {
        const bs = (o.parts || []).filter((q) => q[0] === 'b'); if (!bs.length) continue;
        const b = [Math.min(...bs.map((q) => q[2])), Math.max(...bs.map((q) => q[3])), Math.min(...bs.map((q) => q[4])), Math.max(...bs.map((q) => q[5])), Math.min(...bs.map((q) => q[6])), Math.max(...bs.map((q) => q[7]))];
        addPortal(b, [o.id], o.id);
      }
    }
    for (const [x0, x1, head] of PASSAGES) {
      // a passage with a door in it or just in front of it (the barn doors, the pantry's Murphy door) passes light as far
      // as that door is open; when the door's own leaf already made a portal through it, the passage adds nothing
      const ids = [];
      for (const r of records) for (const o of (r.kind === 'door' && r.ops) || []) {
        const bs = (o.parts || []).filter((q) => q[0] === 'b'); if (!bs.length) continue;
        const lx0 = Math.min(...bs.map((q) => q[2])), lx1 = Math.max(...bs.map((q) => q[3])), ly = (Math.min(...bs.map((q) => q[4])) + Math.max(...bs.map((q) => q[5]))) / 2;
        if (lx1 > x0 && lx0 < x1 && Math.abs(ly - (CLER[0] + CLER[1]) / 2) < 3) ids.push(o.id);
      }
      if (ids.some((id) => portals.some((p) => p.name === id))) continue;
      addPortal([x0, x1, CLER[0], CLER[1], 0, head], ids, `passage ${x0}`);
    }
    if (portals.length * 2 > NPO) console.warn('lights: too many portals', portals.length);
    console.log(`lights: ${portals.length} openings between rooms`);
  }
  function packPortals() {
    const d = tex.image.data;
    let q = 0;
    for (const zi of zoneIdx.values()) {
      const start = q;
      for (const p of portals) {
        if ((p.za !== zi && p.zb !== zi) || q >= NPO) continue;
        const other = p.za === zi ? p.zb : p.za, sign = other === p.za ? 1 : -1;
        d.set([p.c.x, p.c.y, p.c.z, 0, p.u.x, p.u.y, p.u.z, p.hw, 0, 1, 0, p.hh, other, sign, p.open, 0], (PROW + q) * W * 4);
        q++;
      }
      if (zi < NZ) U.uPR.value[zi].set(start, q - start);
    }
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
  function adoptEquipment(equip, { clip = null } = {}) {
    const byId = equip.byId;
    buildPendants((equip.layers && equip.layers.lighting) || equip.root, clip);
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
    dirty = true; probeWhy = 'change';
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
      if (l.kind === 'pendant') continue;             // built here (buildPendants)
      node.traverse((o) => { if (o.isMesh) ownGlow(o, l, 2.2); });
      if (!node.userData._op) { const op = lightOp(l.group); l.group.ops.push(op); node.userData._op = op; }
    }
  }
  // Globe pendants (island and dining) are built here, not taken from the furniture export: the exported model was one
  // metallic mesh for globe, stem and canopy, shared by every copy, sat in the Belongings layer and stopped short of
  // the ceiling (Maxwell, 11/30/2026: invisible when off, glowing all over when on, the west one only a wire). This one
  // is an opal glass globe that glows when the light is on and stays white when off, a black cap, a cord and a canopy
  // on the ceiling. The furniture export's copies are dropped by app.js.
  const GLOBE = 0.14;              // globe radius, m (about an 11 in globe)
  function buildPendants(parent, clip) {
    const metal = new THREE.MeshStandardMaterial({ color: 0x1e1e1e, metalness: 0.6, roughness: 0.4, name: 'pendant metal' });
    const globeG = new THREE.SphereGeometry(GLOBE, 32, 20), capG = new THREE.CylinderGeometry(0.03, 0.045, 0.05, 24), canG = new THREE.CylinderGeometry(0.06, 0.06, 0.025, 24);
    const out = [];
    for (const l of lights) {
      if (l.kind !== 'pendant') continue;
      const opal = new THREE.MeshStandardMaterial({ color: 0xf3f0ea, roughness: 0.45, metalness: 0, emissive: WARM, emissiveIntensity: 0, name: `pendant opal (${l.id})` });
      glow.push([opal, l, 1.6]);
      const g = new THREE.Group(); g.name = l.id;
      const c = l.pos.clone();
      const globe = new THREE.Mesh(globeG, opal); globe.position.copy(c); globe.castShadow = false;
      const capY = c.y + GLOBE * 0.96 + 0.025;
      const cap = new THREE.Mesh(capG, metal); cap.position.set(c.x, capY, c.z);
      g.add(globe, cap);
      const zone = Z[l.zoneName] && Z[l.zoneName][0];
      if (zone) {
        const pl = zone[1], ceil = (pl[0] + pl[2] * (c.z / F - pl[1])) * F, len = ceil - (capY + 0.025);
        if (len > 0.02) {
          const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, len + 0.01, 8), metal); cord.position.set(c.x, capY + 0.025 + len / 2, c.z);
          const can = new THREE.Mesh(canG, metal); can.position.set(c.x, ceil - 0.0125, c.z);
          g.add(cord, can);
        }
      }
      g.traverse((o) => { if (!o.isMesh) return; o.userData.pass = true; o.receiveShadow = true; if (clip) for (const m of [o.material]) { m.clippingPlanes = clip; m.clipShadows = true; } });
      if (l.group) { const op = lightOp(l.group); l.group.ops.push(op); g.userData._op = op; }
      parent.add(g); out.push(g);
    }
    return out;
  }

  // ---- switching
  function setGroup(key, on, user = false) {
    const g = groups.get(key); if (!g) return;
    g.on = on;
    for (const l of g.lights) l.want = on ? 1 : 0;
    dirty = true;
    probeWhy = 'switch';
    api.onChange && api.onChange(g, user);
  }
  function setNight(on) {
    night = on;
    for (const g of groups.values()) setGroup(g.key, on);
    dirty = true; probeWhy = 'change';
  }

  // ---- the texture: lights that are on, grouped by zone; each zone's rows and boxes go in the uniforms
  const _v = new THREE.Vector3(), _bx = new THREE.Box3();
  let zoneIdx = new Map();         // zone name -> index (uZR), set up in build
  function setupZones() {
    // every room, lit or not: a closet with no fixture still gets its bounce and the light through its door
    const names = [...new Set([...lights.filter((l) => !l.zone.invert).map((l) => l.zoneName), ...Object.keys(Z).filter((k) => k !== 'Outside')])];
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
  // Every light that is on, in view or not: a pixel only walks its own room's rows, so lights out of view cost nothing,
  // and packing only what was in view when something last changed left rooms dark until the next change (the window
  // that lit up as Maxwell walked toward it, 11/30/2026).
  function pack() {
    const d = tex.image.data; let n = 0;
    const order = [...zoneIdx.keys(), 'Outside'];
    for (const zn of order) {
      const start = n, out = zn === 'Outside';
      const zl = lights.filter((l) => (out ? l.zone.invert : !l.zone.invert && l.zoneName === zn));
      for (const l of zl) {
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
    packPortals();
    tex.needsUpdate = true;
    pack.count = n;
    return n;
  }

  // ---- the probes: one per room, taken from the room's middle. Each gives the room's bounce (spherical harmonics in
  // the texture's last rows) and its meter reading; the camera's room also gives the reflections (environment map).
  const pmrem = new THREE.PMREMGenerator(renderer);
  const cubeRT = new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType, generateMipmaps: false });
  const cubeCam = new THREE.CubeCamera(0.05, 60, cubeRT);
  let envRT = null, skyCube = null, envIsSky = false, envZone = null, exposure = 1;
  const zoneMeter = new Map(), zoneShot = new Set();
  let queue = [];                  // zones whose probe is out of date, the camera's room first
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
    envIsSky = false; envZone = null; relight();
  }
  function useSky() {
    if (envIsSky || !skyCube) return;
    pmrem.fromCubemap(skyCube.texture, envTarget()); envIsSky = true; envZone = null;
  }
  // where a room's probe stands: the middle of its first box, at eye height over its floor (under the ceiling)
  function probePoint(zn) {
    const p = Z[zn] && Z[zn][0]; if (!p) return null;
    const [b, pl] = p, x = (b[0] + b[3]) / 2, y = (b[1] + b[4]) / 2;
    const floor = b[2] < 1 ? 0 : b[2] + 1, ceil = pl[0] + pl[2] * (y - pl[1]);
    return new THREE.Vector3(x * F, Math.min(floor + 5, ceil - 1) * F, y * F);
  }
  // every room's probe again (the camera's first, in update), twice: the second pass carries light one more opening on
  function relight() { const z = [...zoneIdx.keys()]; queue = [...z, ...z.map((n) => n + '\u0001')]; }
  const shBuf = new Uint16Array(PROBE * PROBE * 4), _d = new THREE.Vector3(), SHB = new Float32Array(9);
  function capture(zn, env) {
    const where = probePoint(zn); if (!where) return;
    const zi = zoneIdx.get(zn);
    const sceneEnvI = scene.environmentIntensity, fog = scene.fog;
    scene.environmentIntensity = 0;      // one bounce: the probe sees the room lit directly
    scene.fog = null;
    const before = U.uMix.value.clone(); U.uMix.value.set(fill ? 1 : 0, 0, 0, 1);
    cubeCam.position.copy(where); cubeCam.updateMatrixWorld(true);
    const L0 = camera.layers.mask; cubeCam.layers.mask = L0;
    for (const c of cubeCam.children) c.layers.mask = L0;
    const sm = renderer.shadowMap.autoUpdate; renderer.shadowMap.autoUpdate = false;
    cubeCam.update(renderer, scene);
    if (env) { pmrem.fromCubemap(cubeRT.texture, envTarget()); envIsSky = false; envZone = zn; }
    // spherical harmonics (three.js LightProbeGenerator's projection, every 4th pixel) and the meter: log average
    // luminance of every face but the floor, clamped, like a camera's averaging meter
    const sh = new Float32Array(27); let wsum = 0, msum = 0, mcnt = 0;
    const px = 2 / PROBE, h = THREE.DataUtils.fromHalfFloat;
    for (let f = 0; f < 6; f++) {
      renderer.readRenderTargetPixels(cubeRT, 0, 0, PROBE, PROBE, shBuf, f);
      for (let yy = 2; yy < PROBE; yy += 4) for (let xx = 2; xx < PROBE; xx += 4) {
        const i = (yy * PROBE + xx) * 4;
        let r = h(shBuf[i]), g = h(shBuf[i + 1]), bl = h(shBuf[i + 2]);
        if (!Number.isFinite(r + g + bl)) continue;
        const col = -1 + (xx + 0.5) * px, row = 1 - (yy + 0.5) * px;
        if (f === 0) _d.set(1, row, -col); else if (f === 1) _d.set(-1, row, col); else if (f === 2) _d.set(col, 1, -row);
        else if (f === 3) _d.set(col, -1, row); else if (f === 4) _d.set(col, row, 1); else _d.set(-col, row, -1);
        const l2 = _d.lengthSq(), w = 4 / (Math.sqrt(l2) * l2); wsum += w;
        _d.normalize();
        const { x, y, z } = _d;
        SHB[0] = 0.282095; SHB[1] = 0.488603 * y; SHB[2] = 0.488603 * z; SHB[3] = 0.488603 * x;
        SHB[4] = 1.092548 * x * y; SHB[5] = 1.092548 * y * z; SHB[6] = 0.315392 * (3 * z * z - 1); SHB[7] = 1.092548 * x * z; SHB[8] = 0.546274 * (x * x - y * y);
        for (let k = 0; k < 9; k++) { const q = SHB[k] * w; sh[k * 3] += q * r; sh[k * 3 + 1] += q * g; sh[k * 3 + 2] += q * bl; }
        if (f !== 3) { const lum = 0.2126 * r + 0.7152 * g + 0.0722 * bl; msum += Math.log(THREE.MathUtils.clamp(lum, 0.002, 4)); mcnt++; }
      }
    }
    // the probe sees the room lit once; light keeps bouncing between pale walls, floor and ceiling (about 1 / (1 - 0.45))
    const norm = wsum ? (4 * Math.PI) / wsum * BOUNCE_GAIN : 0, d = tex.image.data;
    for (let k = 0; k < 9; k++) {
      const o = ((SHROW + zi * 2 + Math.floor(k / 5)) * W + (k % 5)) * 4;
      d[o] = sh[k * 3] * norm; d[o + 1] = sh[k * 3 + 1] * norm; d[o + 2] = sh[k * 3 + 2] * norm; d[o + 3] = 0;
    }
    tex.needsUpdate = true;
    zoneMeter.set(zn, mcnt ? Math.exp(msum / mcnt) : 0.1); zoneShot.add(zn);
    renderer.shadowMap.autoUpdate = sm;
    scene.environmentIntensity = sceneEnvI; scene.fog = fog;
    U.uMix.value.copy(before);
  }

  // ---- per frame
  let lastZone = null, wasSun = null, wasState = '';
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
      for (const w of s.wins) if (w.shadeK !== k) { w.shadeK = k; dirty = true; probeWhy = 'shade'; }
    }
    if (doorList && doorList.length !== doorN) { doorN = doorList.length; doorOps = new Map(doorList.filter((o) => o.obj && o.obj.name).map((o) => [o.obj.name, o])); }
    for (const p of portals) {
      if (!p.ops.length) continue;
      let o = 0; for (const id of p.ops) { const op = doorOps.get(id); o = Math.max(o, op ? Math.min(1, op.t * 2) : 1); }
      if (o !== p.open) { p.open = o; dirty = true; probeWhy = 'door'; }
    }
    if (sunOn !== wasSun) { wasSun = sunOn; probeWhy = 'sun'; }
    const state = `${fill}|${bounceOn}|${openTop}`;
    if (state !== wasState) { wasState = state; probeWhy = 'state'; }
    if (probeWhy && !fading) { probeWhy = ''; relight(); }
    if (dirty) { dirty = false; pack(); }
    // which room the camera is in
    const p = camera.position, zone = zoneOf(Z, p.x / F, p.z / F, p.y / F), inside = zone !== 'Outside' && !openTop && !outsideView;
    if (zone !== lastZone) lastZone = zone;
    // one probe a frame, the camera's room first; none while a light is still fading
    if (bounceOn && !fading && zoneIdx.size) {
      const here = inside && zoneIdx.has(zone);
      const wantEnv = here && reflectOn && envZone !== zone;
      let zn = null;
      if (here && (queue.includes(zone) || wantEnv)) zn = zone;
      else if (queue.length) zn = queue[0];
      if (zn) { queue.splice(queue.indexOf(zn), 1); const name = zn.replace('\u0001', ''); capture(name, here && reflectOn && name === zone); }
    }
    if (!(inside && reflectOn && bounceOn && envZone === zone)) useSky();
    const reflHere = inside && reflectOn && bounceOn && envZone === zone && !envIsSky;
    U.uProbe.value = reflHere ? zoneIdx.get(zone) : -1;
    // outdoors keeps the sky's environment; indoors the flat fill, each room's bounce and, in this room, reflections
    U.uMix.value.set(fill ? 1 : 0, bounceOn ? 1 : 0, reflHere ? 1 : 0, envIsSky ? 1 : 0);
    U.uPK.value = bounceOn ? 1 : 0;
    scene.environmentIntensity = reflHere ? 1 : night ? 0.04 : 0.6;
    // exposure: indoors, the room's meter (its probe's log average), eased over a second like eyes adjusting
    let want = night && !inside ? 1.6 : 1;          // outdoors at night: eyes used to the dark
    // Mostly the whole house's level (log average of every room's meter), partly the room's own: a room seen through a
    // doorway keeps its brightness when you step into it, and a dark room still reads darker than a lit one (Maxwell,
    // 11/30/2026: the far side of the barn doors always looked darker).
    const m = inside && bounceOn ? zoneMeter.get(zone) : 0;
    if (m > 0) {
      let ls = 0, ln = 0; for (const [zn, v] of zoneMeter) if (v > 0.01 && zn !== 'Attic') { ls += Math.log(v); ln++; }     // lit rooms only: closets and the attic would drag it down
      const g = ln ? Math.exp(ls / ln) : m, mix = Math.pow(g, 0.7) * Math.pow(m, 0.3);
      want = THREE.MathUtils.clamp(METER_KEY / mix, night ? 0.8 : 1, night ? 2 : 12);
    }
    exposure += (want - exposure) * Math.min(1, dt / 1.0);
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
    get fill() { return fill; }, set fill(v) { fill = !!v; },
    // bounce (each room's probe) and reflections (the camera's room's probe as the environment map)
    get bounce() { return bounceOn; }, set bounce(v) { bounceOn = !!v; },
    get probe() { return bounceOn; }, set probe(v) { bounceOn = !!v; },
    get reflections() { return reflectOn; }, set reflections(v) { reflectOn = !!v; },
    get openTop() { return openTop; }, set openTop(v) { openTop = !!v; },
    get fixturesOff() { return fixturesOff; }, set fixturesOff(v) { fixturesOff = !!v; dirty = true; probeWhy = 'change'; },
    get exposure() { return exposure; }, get probeZone() { return envZone; }, meterOf: (zn) => zoneMeter.get(zn),
    get pending() { return queue.length; },
    invalidate() { probeWhy = 'change'; dirty = true; },
    // the walkthrough's doors (operables, by their pivot's name = the door op's id), for how far each opening passes light
    setDoors(ops) { doorList = ops; },
    portals,
    zoneAt: (x, y, z) => zoneOf(Z, x, y, z), _cube: cubeRT,
    skyColor: winSky,
    onChange: null,
  };
  // window brightness (lum on each window): sky radiance seen through clear double glazing, in three.js units like the
  // hemisphere light's sky (1.1 irradiance on an open roof is about 0.35 radiance)
  api.setWindowLum = (v) => { for (const l of lights) if (l.window) l.lum = v; dirty = true; probeWhy = 'change'; };
  return api;
}
