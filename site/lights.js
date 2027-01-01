// Room lights for the normal (raster) view: every fixture is its own light that stays where it is, is switched like a
// door (E, a click or a tap on the fixture or on the room's wall switch), and lights only its own room.
//
// Why not three.js lights: each one is compiled into every shader (60 lights unrolled 60 times, in every material,
// every time one turns on or off), and a light without a shadow map shines straight through walls and ceilings. The
// old view kept six point lights and moved them to the six fixtures nearest the camera, so lights faded in and out as
// you walked and lit the attic through the ceiling (owner, 11/30/2026).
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
// Bounce: every room gets a few small cube pictures taken from fixed spots in it (probes), each boiled down to nine
// numbers of spherical harmonics in the light texture: the light its own walls throw back (a downlit room gets a lit
// ceiling), retaken with the bounce so far until it stops changing. tools/lightcheck compares it all with Blender.
// Every room keeps its own, so a room looks the same seen through a doorway as from inside it. They are retaken only
// when a light, a shade or the time of day changes, never because the camera moved (owner, 11/30/2026: the old probe
// followed the camera and the light shifted as he walked). Reflections (their own toggle): the probe of the room you
// are in becomes the environment map that floors, counters and glass reflect. The probe also meters the room like a
// camera for the exposure indoors, which eases over a second when you change rooms.
//
// Units: lux times LUX gives three.js irradiance. 1 lm of a cone light spreads over its solid angle; a flat source of
// flux lm shines lm / pi candela straight out of its face.
const F = 0.3048;
// A slim wafer is a flat glowing disc with no reflector: it shines in every direction below the ceiling, strongest
// straight out and fading with the cosine of the angle (the shader's cone from 90 degrees with a full width soft edge is
// within a few percent of that, and sends out the same total). Until 12/23/2026 wafers were 60 degree cones with a
// hard edge, like deep recessed cans: bright scallops on the walls, a dark band above them, and paint that looked
// brighter than its swatch in the scallop and nearly black above it.
const WAFER = { angle: 90, inner: 1 };
const LUX = 0.01;                  // 300 lux in a lit room reads as a bright wall at exposure 1
const W = 6;                       // texels per light row (see pack)
const MAX = 160;                   // rows in the texture: lights in the house plus every window
const WARM = 0xffc690;             // about 3000 K: the Hue wafers and A19s at their evening setting
// Exposure, the way eyes judge a room: they settle on how much light there is in the room, not on what they happen to
// look at. So the exposure comes from the room's light level (its lamps and windows, the light through its open doors,
// and how much its walls throw back), set so a white wall in average light comes out just under white and every other
// surface at its own shade: a paint colour reads like its swatch. It does not change as you look around the room.
// The old meter put the middle of each picture at a photographer's grey card (0.17), which is how a camera on auto turns
// a white room grey: white walls came out mid grey and a floor that reflects a tenth of the light came out black in the
// shade, a teal room came out pale, and the room's brightness pumped as the view turned (owner, 12/23/2026).
const EXPO_WHITE = 0.65;           // where a white wall in the room's average light lands, linear, before the tone curve (walls a lamp or
                                   // a window shines on directly get two or three times the average, and must not wash out)
const EXPO_REF = 1.5;              // an ordinary lit room (150 lux): rooms dimmer or brighter than this follow by EXPO_POWER
const EXPO_POWER = 0.85;           // at night: 1 would make every room equally bright, lit by one lamp or by ten
const EXPO_POWER_DAY = 0.95;       // by day eyes are wide awake to a room lit only through its windows: follow it nearly all the way
// The picture itself is still metered, as a guard: the bright end of the view (its 85th percentile) is kept between these
// two, so facing a sunlit wall or a big window stops down a little and a corner the estimate got wrong is not left black.
const METER_HI = 1.0, METER_LO = 0.2;
// A room lit through its windows is a few hundred times dimmer than the yard outside them. A camera exposed for the
// room burns the windows out to white; eyes do not, they adapt to each part of the view on its own. So when the camera
// is indoors by day, what lies outdoors is drawn at an exposure part of the way back to the outdoor one (OUT_ADAPT), and
// so is the sun's own patch on a floor or wall (SUN_ADAPT): both stay clearly brighter than the room without washing
// out. The probes that work out each room's bounce see the real, unscaled light.
const OUT_ADAPT = 0.62, SUN_ADAPT = 0.5;
// Eyes also get used to the colour of the light: under 3000 K lamps a white wall still reads as white, a little warm,
// not orange. A camera fixed on daylight shows the full orange, which is what made paint and the floor stain look
// redder than their swatches at night. This much of the lamps' tint is taken out (1 would make them pure white).
const WB_NIGHT = 0.75, WB_DAY = 0.3;
const NZ = 32;                     // zones, at most
const NPB = 40, PB_STEP = 12.5, PB_HALL = 6.5;    // bounce probes in all (a row each in their own small texture), and the most feet between two in a room and in a hall
const NPO = 80;                    // portals (door openings between rooms), one row each after the lights
const PROW = MAX;
const BOUNCE_GAIN = 1.8;           // a room's further bounces, on top of the first, until they have been worked out (refine)
const MAX_SHARE = 0.75;            // the most a room may throw back of the light that lands in it (gain 4)
const PROBE = 128;                 // cube face size of the reflection probe (and of the sky's environment, so materials never recompile)
const SHP = 32;                    // cube face size of a room's bounce probe: nine numbers come out of it, 32 px a face is plenty
// Shadow maps: every light gets a small cube of depth, six tiles in one atlas, drawn once from the house as it stands
// (doors, fixtures and glass left out). 16 bit depth: about 3 mm steps at 3 m, 2 cm at 8 m with this near plane.
const SH_TILE = 128, SH_COLS = 24, SH_SIZE = SH_TILE * SH_COLS, SH_G = 1.04, SH_NEAR = 0.08, SH_FAR = 30;
const SH_BLEND = 0.9;              // metres from an opening over which two rooms' bounce blend
const REFL_FADE = 2.5;             // metres past an opening over which the viewer's room's reflections fade out in the next room

// ---- plan feet geometry of the house (model/config.toml, house.json): ceilings and the rooms' fences
const NORTH = [9.1624, 0.5417, 0.318338];     // vaulted ceiling north of the clerestory wall: z = z0 + s (y - y0)
const SOUTH = [13.7971, 35.1577, -0.166667];  // kitchen, dining, family vault
const FLAT = [9.0, 0, 0];                     // flat 9 ft ceilings (attic over them)
// The garage roof liner follows the breezeway roof (config.toml porch.roof_on_pockets), so build() reads it from the model.
// It was typed in here once and went stale when that roof was lifted a foot on 11/22/2026: the liner then counted as
// outdoors, took the open sky's light and lit the whole garage from above (found 12/29/2026 by tools/lightcheck).
let GARAGE = [16.7951, 0, -0.18049];
const HOUSE = [0.333, 0.333, 42.75, 51.67];   // inside faces of the outside walls
const ROOFN = [9.62, 0.5417, 0.318338], ROOFS = [14.3, 35.1577, -0.166667];   // roof tops (with the outside lights' fence)

// Zones: the boxes a light may reach, [x0, y0, z0, x1, y1, z1] plan feet, each with its ceiling.
function zoneTable(rooms, partitions, nook) {
  const R = Object.fromEntries((rooms || []).map((r) => [r.name, r]));
  const rect = (n, z0 = -0.5, z1 = 21) => { const r = R[n]; return r ? [r.rect[0], r.rect[1], z0, r.rect[2], r.rect[3], z1] : null; };
  const Z = {};
  const add = (name, parts) => { const p = parts.filter((q) => q[0]); if (p.length) Z[name] = p; };
  for (const n of ['Bedroom 2', 'Bath 2', 'Bedroom 4 / study', 'Closet 2', 'Closet 3', 'Hall 1']) add(n, [[rect(n), NORTH]]);
  add('Bedroom 1', [[rect('Bedroom 1'), NORTH], [[30.25, 10.7, -0.5, 31.12, 15.03, 21], NORTH]]);
  for (const n of ['Bedroom 3', 'Hall 2', 'Linen', 'Laundry', 'Closet 1', 'Utility', 'Powder']) add(n, [[rect(n), FLAT]]);
  // The pantry's spice rack door closes 2 ft out in the kitchen, at the front of the cabinets: the passage behind it is
  // pantry (nook: from the door itself). It counted as kitchen, and with the door shut its lit walls lit the pantry
  // (tools/lightcheck, 12/29/2026).
  add('Pantry', [[rect('Pantry'), FLAT], [nook, FLAT]]);
  // The entry hall tree's alcove is cut out of the plan box of Bath 1 (the wall between them is y 32.77 to 33.12) but it is
  // open to the entry. It used to count as Bath 1: its back boards took the bath's bounce and none of the entry's light, so
  // they glowed behind a darker front at night and went black by day (owner, 12/23/2026). Both boxes stop mid wall once grown.
  const b1 = rect('Bath 1');
  if (b1) b1[4] = Math.min(b1[4], 32.744);
  add('Bath 1', [[b1, FLAT]]);
  const living = [[rect('Living'), NORTH], [[31.12, 22.87, 9.9, 42.5, 34.62, 21], NORTH]];      // the loft is open to the living room
  add('Living', living);
  add('Great', [[[0.5, 35.16, -0.5, 42.6, 51.5, 15], SOUTH], [[31.633, 33.144, -0.5, 42.0, 35.16, 9.2], FLAT]]);   // kitchen, dining, entry and family: one open room, and the hall tree's alcove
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
  // The plan's rects end now on a wall's centre, now on its face, so a grown box can come out of the far side of a wall
  // and claim the next room's corner: the last inches of the hall wall beside the pocket door were lit as the utility room
  // (a pale strip at night, black by day) and, on the door's north side, as the west bedroom (owner, 12/28/2026). So for the
  // shader (p[2]) a box ends at the middle of the wall it meets, as built (the powder room's and the pantry's north wall
  // stands 1/2 ft off the plan's edge). Of several walls along one edge the longest counts.
  for (const [k, parts] of Object.entries(Z)) {
    if (k === 'Outside' || k === 'Garage') continue;
    for (const p of parts) {
      const b = p[0]; if (b[2] > 5) continue;                                        // attic and loft: the walls listed are the ground floor's
      const c = p[2] = b.slice();
      for (const [e, a, dir] of [[0, 0, -1], [1, 1, -1], [3, 0, 1], [4, 1, 1]]) {      // edge, its axis, outward
        const o = b[e] - dir * 0.2;                                                    // the plan's own edge
        let mid = null, long = 0.45;
        for (const { built: w } of partitions || []) {                                 // x0, x1, y0, y1
          const f0 = w[a * 2], f1 = w[a * 2 + 1], s0 = w[2 - a * 2], s1 = w[3 - a * 2], q = 1 - a;
          if (f1 - f0 > 0.7 || s1 - s0 < f1 - f0) continue;                            // runs the other way
          if (o < f0 - 0.5 || o > f1 + 0.5 || Math.min(s1, b[3 + q] - 0.2) - Math.max(s0, b[q] + 0.2) <= long) continue;
          long = Math.min(s1, b[3 + q] - 0.2) - Math.max(s0, b[q] + 0.2); mid = (f0 + f1) / 2;
        }
        if (mid !== null) c[e] = mid;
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

// Which room someone standing at a point is in. zoneOf leaves the thickness of walls and openings to nobody, and answers
// Outside there: right for placing windows and doors, wrong for a viewer. Standing in the hall's opening to the kitchen
// counted as outdoors, so by day the exposure eased down to the yard's and the picture slowly went dark (owner,
// 12/29/2026). Inside the house's shell the answer is always a room: the nearest one.
function roomAt(Z, x, y, z) {
  const k = zoneOf(Z, x, y, z); if (k !== 'Outside') return k;
  const house = x > HOUSE[0] && x < HOUSE[2] && y > HOUSE[1] && y < HOUSE[3], pl = house ? (y < 34.9 ? NORTH : SOUTH) : GARAGE;
  if (!house && !(x > 63.1 && x < 95.1 && y > 15 && y < 43)) return k;
  if (z < -1 || z > pl[0] + pl[2] * (y - pl[1]) + 0.3) return k;
  let best = k, bd = Infinity;
  const off = (v, a, b) => Math.max(a - v, 0, v - b);
  for (const [n, parts] of Object.entries(Z)) {
    if (n === 'Outside') continue;
    for (const [b, c] of parts) {
      const d = Math.hypot(off(x, b[0] + 0.2, b[3] - 0.2), off(y, b[1] + 0.2, b[4] - 0.2), off(z, b[2], Math.min(b[5], c[0] + c[2] * (y - c[1]) + 0.3)));
      if (d < bd) { bd = d; best = n; }
    }
  }
  return best;
}

// ---- the shader. Lights sit in the texture sorted by zone. A pixel first finds the zone boxes it is in (a few dozen
// compares on uniforms, no texture reads), then walks only those zones' lights: one room's handful, not the house's.
// Outdoors (outside the house's shell) it walks the outside lights instead.
const NP = 32;                     // zone boxes (parts) in the uniform array
const PARS = /* glsl */`
uniform highp sampler2D uLtex;
uniform highp sampler2D uLbn;        // the bounce probes
uniform highp sampler2DShadow uLsh;  // every light's baked shadow cube, six tiles each, in one atlas
uniform vec2 uPR[${NZ}];           // per room: first portal row, rows (each opening is listed once from each side)
uniform vec4 uPB[${NZ}];           // per room: which bounce probe a point reads, as a row of uLbn: dot(xyz, point) + w, kept between
uniform vec2 uPBr[${NZ}];          // the room's first and last row
uniform vec4 uZP[${NP * 3}];       // per part: min (w = zone index), max, ceiling plane
uniform vec2 uZR[${NP}];           // per zone: first row, rows
uniform int uNP;
uniform vec2 uOut;                 // the outside lights' rows
uniform vec4 uEnv[9];              // the house's shell: 3 boxes (min, max, roof plane)
uniform vec2 uTune;               // x: indoor bounce saturation kept, y: env specular left on rough surfaces
uniform vec4 uMix;                 // x: flat fill indoors, y: bounce (each room's harmonics), z: reflections in the probe's room, w: environment outdoors
uniform int uProbe;                // the probe's zone, -1 for none
uniform vec2 uLoc;                 // local exposure seen from indoors by day: x scales everything outdoors, y the sun's light indoors
uniform float uSoft;               // 1: four shadow taps (soft edge), 0: one tap (while moving on a device that cannot keep up)
bool lzIn(vec3 p, vec4 mn, vec4 mx, vec4 pl) {
  return all(greaterThanEqual(p, mn.xyz)) && all(lessThanEqual(p, mx.xyz)) && dot(pl.xyz, p) + pl.w >= 0.0;
}
vec4 lTx(int c, int i) { return texelFetch(uLtex, ivec2(c, i), 0); }
// Is the light (first tile base) visible from a point? v runs from the light to the point (already nudged off its
// surface). The cube face is the axis v leans on most; each face is a ${SH_TILE} px tile drawn ${SH_G} wide so the
// hardware's 2 x 2 soft compare never reads the next tile.
float lShadow(float base, vec3 v) {
  vec3 a = abs(v); float m, f; vec2 q;
  if (a.x >= a.y && a.x >= a.z) { m = a.x; if (v.x > 0.0) { f = 0.0; q = vec2(v.z, v.y); } else { f = 1.0; q = vec2(-v.z, v.y); } }
  else if (a.y >= a.z) { m = a.y; if (v.y > 0.0) { f = 2.0; q = vec2(-v.x, -v.z); } else { f = 3.0; q = vec2(-v.x, v.z); } }
  else { m = a.z; if (v.z > 0.0) { f = 4.0; q = vec2(-v.x, v.y); } else { f = 5.0; q = vec2(v.x, v.y); } }
  float t = base + f, row = floor(t / ${SH_COLS}.0), col = t - row * ${SH_COLS}.0;
  vec2 uv = (vec2(col, row) + (q / (m * ${SH_G}) * 0.5 + 0.5)) * ${(SH_TILE / SH_SIZE).toFixed(8)};
  float md = max(m - 0.02, ${SH_NEAR});                                    // 2 cm toward the light
  float d = (${((SH_FAR + SH_NEAR) / (SH_FAR - SH_NEAR)).toFixed(8)} - ${((2 * SH_FAR * SH_NEAR) / (SH_FAR - SH_NEAR)).toFixed(8)} / md) * 0.5 + 0.5;
  // four soft compares half a texel apart: a three texel wide tent, so a shadow's edge is a soft band (about 10 cm at
  // 3 m), nearer what a 6 in wafer or a lamp shade throws than a knife edge
  if (uSoft < 0.5) return texture(uLsh, vec3(uv, d));
  const float e = ${(0.5 / SH_SIZE).toFixed(8)};
  return 0.25 * (texture(uLsh, vec3(uv + vec2(e, e), d)) + texture(uLsh, vec3(uv + vec2(-e, e), d)) + texture(uLsh, vec3(uv + vec2(e, -e), d)) + texture(uLsh, vec3(uv + vec2(-e, -e), d)));
}
// One light on a surface point: its colour there (falloff, cone and shadow in), or false when nothing arrives. k scales
// it (an opening that is partly open). L comes back pointing at the light.
bool lEval(int i, float k, bool own, vec3 lwp, vec3 lwN, out vec3 col, out vec3 L) {
  vec4 t0 = lTx(0, i), t1 = lTx(1, i);
  vec3 lp = t0.xyz;
  // Most lights tried at a pixel cannot reach it: a point light out of range or behind the surface is dropped here,
  // before the rest of its row is read (the same answer the full sum below would give).
  if (t0.w < 1.5 && t1.w > 0.0) { vec3 q = lp - lwp; if (dot(q, q) >= t1.w * t1.w || dot(lwN, q) <= 0.0) return false; }
  vec4 t2 = lTx(2, i), t3 = lTx(3, i);
  float att, dist;
  if (t0.w > 1.5) {                         // flat source: a window, a panel, a strip or a cove
    vec3 rel = lp - lwp;
    float d2 = dot(rel, rel), ce = -dot(rel, t2.xyz), cs = dot(rel, lwN);
    if (ce <= 1e-3 || (t1.w > 0.0 && d2 >= t1.w * t1.w)) return false;     // behind its face, or out of range
    vec3 hu = lTx(4, i).xyz, hv = cross(t2.xyz, hu) * t3.z; hu *= t3.y;
    if (cs + abs(dot(hu, lwN)) + abs(dot(hv, lwN)) <= 0.0) return false;   // all of it behind the surface
    dist = sqrt(d2);
    vec3 a = normalize(rel - hu - hv), b = normalize(rel + hu - hv), c = normalize(rel + hu + hv), d = normalize(rel - hu + hv);
    // each edge's share, all four at once (three.js's fit of the angle over its sine)
    vec4 x = vec4(dot(a, b), dot(b, c), dot(c, d), dot(d, a)), y = abs(x);
    vec4 v = (0.8543985 + (0.4965155 + 0.0145206 * y) * y) / (3.4175940 + (4.1616724 + y) * y);
    v = mix(0.5 * inversesqrt(max(1.0 - x * x, 1e-7)) - v, v, step(0.0, x));
    vec3 f = cross(a, b) * v.x + cross(b, c) * v.y + cross(c, d) * v.z + cross(d, a) * v.w;
    if (dot(f, rel) < 0.0) f = -f;
    float len = length(f), facing = dot(f, lwN);
    // (part of it may be below the surface's horizon: the sphere approximation three.js uses)
    float e = (len * len + facing) / (len + 1.0);
    if (facing <= 0.0 || e <= 0.0) return false;
    L = f / len;
    att = k * 0.7853982 * e * len / (t3.y * t3.z * max(facing, 1e-3 * len));
    if (t0.w > 2.5) att *= smoothstep(0.03, 0.22, -L.y);     // a cove: its lip hides the strip from anything below it
  } else {
    L = lp - lwp;
    float d2 = dot(L, L); dist = sqrt(d2);
    L /= max(dist, 1e-4);
    if (dot(lwN, L) <= 0.0) return false;   // faces away
    att = k / (d2 + t3.w);
    if (t0.w > 0.5) att *= smoothstep(t2.w, t3.x, dot(-L, t2.xyz));
    else {                                  // a drum shade: open top and bottom, only a little through the fabric
      float sd = lTx(4, i).w;
      if (sd > 0.0) att *= mix(sd, 1.0, smoothstep(0.3, 0.7, abs(L.y)));
    }
  }
  if (t1.w > 0.0) { float r = clamp(1.0 - pow(dist / t1.w, 4.0), 0.0, 1.0); att *= r * r; }
  if (att * max(t1.r, max(t1.g, t1.b)) < 2e-4) return false;     // outside the cone, or too far to matter
  float sb = lTx(5, i).x;
  if (sb >= 0.0) {
    // Step off the surface before asking: a shadow texel is about 1.6 cm wide per metre from the light, and on a wall
    // the light grazes, one texel spans a lot of depth (stripes down the wall otherwise). So the step grows with the
    // distance and with how much the light grazes.
    vec3 sv = lwp - t0.xyz;
    float sd = length(sv), sn = max(dot(lwN, -sv) / max(sd, 1e-4), 0.0);
    att *= lShadow(sb, sv + lwN * (0.012 + sd * 0.028 * sqrt(1.0 - sn * sn)));
    if (att <= 0.0) return false;
  } else if (!own) return false;            // no shadow map (a cove): its own room only
  col = t1.rgb * att;
  return true;
}
// A room's bounce on a surface facing n, between the two of its probes nearest the point. The nine numbers a colour are
// kept as seven texels multiplied out for this (Sloan's packing, "Stupid Spherical Harmonics Tricks"): seven reads, no loop.
#define L_SH(k) textureLod(uLbn, vec2((k + 0.5) / 7.0, row), 0.0)
vec3 lSH(int z, vec3 n, vec3 p) {
  vec4 pb = uPB[z];
  float row = clamp(dot(p, pb.xyz) + pb.w, uPBr[z].x, uPBr[z].y);
  vec4 a = vec4(n, 1.0), b = vec4(n.x * n.y, n.y * n.z, n.z * n.z, n.x * n.z);
  vec3 e = vec3(dot(L_SH(0.0), a), dot(L_SH(1.0), a), dot(L_SH(2.0), a)) + vec3(dot(L_SH(3.0), b), dot(L_SH(4.0), b), dot(L_SH(5.0), b));
  return max(e + L_SH(6.0).rgb * (n.x * n.x - n.y * n.y), vec3(0.0));
}
`;
const LOOP = /* glsl */`
// world position from this render's own view matrix (the probe's cube faces are renders too)
vec3 lwp = transpose(mat3(viewMatrix)) * (geometryPosition - viewMatrix[3].xyz);
bool lIndoor = lzIn(lwp, uEnv[0], uEnv[1], uEnv[2]) || lzIn(lwp, uEnv[3], uEnv[4], uEnv[5]) || lzIn(lwp, uEnv[6], uEnv[7], uEnv[8]);
bool lInProbe = false;
int lZone = -1;
vec3 lwN = inverseTransformDirection(geometryNormal, viewMatrix);
{
  // Which room's list of lights this point walks: the room it faces (a wall face between two rooms sits in both rooms'
  // boxes, so step along its normal), else the room it is in, else (a jamb inside a thick wall) the nearest room.
  // The list only saves work: what a light reaches is decided by its shadow map, not by the room's box.
  vec3 lwq = lwp + lwN * 0.12;
  int lFirst = -1;
  for (int p = 0; p < ${NP}; p++) {
    if (p >= uNP) break;
    vec4 mn = uZP[p * 3];
    if (!lzIn(lwp, mn, uZP[p * 3 + 1], uZP[p * 3 + 2])) continue;
    if (lFirst < 0) lFirst = int(mn.w);
    if (lzIn(lwq, mn, uZP[p * 3 + 1], uZP[p * 3 + 2])) { lZone = int(mn.w); break; }
  }
  if (lZone < 0) lZone = lFirst;
  if (lZone < 0 && lIndoor) for (int p = 0; p < ${NP}; p++) {
    if (p >= uNP) break;
    vec4 mn = uZP[p * 3], mx = uZP[p * 3 + 1];
    if (!lzIn(lwp, mn - vec4(0.3), mx + vec4(0.3), uZP[p * 3 + 2] + vec4(0.0, 0.0, 0.0, 0.3))) continue;
    lZone = int(mn.w);
    break;
  }
  lInProbe = lZone >= 0 && lZone == uProbe;
  #if defined( RE_Direct )
  {   // so far only the sun (or moon) has been added: its local exposure (see OUT_ADAPT)
    float lk = lIndoor ? uLoc.y : uLoc.x;
    reflectedLight.directDiffuse *= lk; reflectedLight.directSpecular *= lk;
  }
  // A glossy surface (floors, counters, steel) in the light's own room gets the full highlight; everything else the
  // diffuse part only: matte paint and drywall have no highlight worth its cost, and they are most of the picture.
  vec3 lCol, lL;
  #if defined( STANDARD )
  vec3 lDiffuse = BRDF_Lambert(material.diffuseContribution);
  bool lGloss = material.roughness < 0.55;
  IncidentLight lgt; lgt.visible = true;
  #define L_ONE(i, k, full) if (lEval(i, k, full, lwp, lwN, lCol, lL)) { if (full && lGloss) { lgt.color = lCol; lgt.direction = normalize((viewMatrix * vec4(lL, 0.0)).xyz); RE_Direct(lgt, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight); } else reflectedLight.directDiffuse += lCol * dot(lwN, lL) * lDiffuse; }
  #else
  vec3 lDiffuse = BRDF_Lambert(material.diffuseColor);
  #define L_ONE(i, k, full) if (lEval(i, k, full, lwp, lwN, lCol, lL)) reflectedLight.directDiffuse += lCol * dot(lwN, lL) * lDiffuse;
  #endif
  if (lZone >= 0) {
    int i0 = int(uZR[lZone].x), n = int(uZR[lZone].y);
    for (int i = 0; i < 64; i++) {
      if (i >= n) break;
      L_ONE(i0 + i, 1.0, true);
    }
    // the next rooms' lights, as far as the door between is open (each next room once, however many doors lead to it)
    for (int j = 0; j < 12; j++) {
      if (j >= int(uPR[lZone].y)) break;
      vec4 pz = lTx(3, ${PROW} + int(uPR[lZone].x) + j);
      if (pz.w < 0.01) continue;
      int o0 = int(uZR[int(pz.x)].x), on = int(uZR[int(pz.x)].y);
      for (int i = 0; i < 64; i++) {
        if (i >= on) break;
        L_ONE(o0 + i, pz.w, false);
      }
    }
  }
  if (!lIndoor) {
    int i0 = int(uOut.x), n = int(uOut.y);
    for (int i = 0; i < 16; i++) {
      if (i >= n) break;
      L_ONE(i0 + i, 1.0, true);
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
    if (lZone >= 0 && uMix.y > 0.0) {      // this room's bounce (uMix.y = 2: a probe is looking)
      vec3 b = lSH(lZone, lwN, lwp);
      // Near an opening the two rooms' bounce blend, half and half in the opening itself, so the floor and the jambs
      // carry no line where one room's light stops and the next room's starts.
      // Only for the eye: a probe sees the next room through the opening itself, and with the blend on as well a small
      // white closet took in the bedroom's light twice and ended up as bright as the bedroom.
      for (int j = 0; j < 12; j++) {
        if (j >= int(uPR[lZone].y) || uMix.y > 1.5) break;
        int q = ${PROW} + int(uPR[lZone].x) + j;
        vec4 pz = lTx(3, q);
        if (pz.z < 0.01) continue;
        vec4 c = lTx(0, q), u = lTx(1, q), v = lTx(2, q);
        vec3 rel = lwp - c.xyz;
        rel -= u.xyz * clamp(dot(rel, u.xyz), -u.w, u.w) + v.xyz * clamp(dot(rel, v.xyz), -v.w, v.w);
        // (in the opening a surface facing the next room sees only that room, one facing away only this one, a floor half
        // of each; it was half for all of them until 12/29/2026, and closets glowed beside an open door)
        float w = (0.5 + 0.5 * pz.y * dot(lwN, cross(u.xyz, v.xyz))) * pz.z * (1.0 - smoothstep(0.0, ${SH_BLEND.toFixed(2)}, length(rel)));
        if (w > 0.0) b = mix(b, lSH(int(pz.x), lwN, lwp), w);
      }
      b *= min(uMix.y, 1.0);
      // a probe overstates colour bleed from one saturated surface (the red floor on a white ceiling): keep part of it
      b = mix(vec3(dot(b, vec3(0.2126, 0.7152, 0.0722))), b, uTune.x);
      iblIrradiance += b;
    }
  } else { iblIrradiance *= uMix.w * uLoc.x; irradiance *= uLoc.x; }
  #endif
  #if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
  // Reflections come from the probe of the room the viewer stands in. They used to stop dead at that room's edge: a
  // glossy floor carried the room's reflection up to the doorway and none beyond it, a hard line across the floor
  // (owner, 12/23/2026). Past an opening they now fade out over the first ${REFL_FADE.toFixed(1)} m of the next room, as far as its
  // door is open.
  float lRf = lInProbe ? 1.0 : 0.0;
  if (lIndoor && !lInProbe && lZone >= 0 && uProbe >= 0 && uMix.z > 0.0) {
    for (int j = 0; j < 12; j++) {
      if (j >= int(uPR[lZone].y)) break;
      int q = ${PROW} + int(uPR[lZone].x) + j;
      vec4 pz = lTx(3, q);
      if (pz.z < 0.01 || int(pz.x) != uProbe) continue;
      vec4 c = lTx(0, q), u = lTx(1, q), v = lTx(2, q);
      vec3 rel = lwp - c.xyz;
      rel -= u.xyz * clamp(dot(rel, u.xyz), -u.w, u.w) + v.xyz * clamp(dot(rel, v.xyz), -v.w, v.w);
      lRf = max(lRf, min(pz.z * 2.0, 1.0) * (1.0 - smoothstep(0.0, ${REFL_FADE.toFixed(2)}, length(rel))));
    }
  }
  radiance *= lIndoor ? lRf * uMix.z : uMix.w * uLoc.x;
  #ifdef STANDARD
  // matte paint and plaster: the probe's split sum still gives a grazing sheen, damp it on rough surfaces
  radiance *= mix(1.0, uTune.y, smoothstep(0.55, 0.85, material.roughness));
  #endif
  #endif
}
`;

export function createLights({ THREE, scene, camera, renderer, toast = () => {}, clip = () => null }) {
  const tex = new THREE.DataTexture(new Float32Array(W * (MAX + NPO) * 4), W, MAX + NPO, THREE.RGBAFormat, THREE.FloatType);
  tex.needsUpdate = true;
  // the bounce probes: seven texels across (writeSH), a row a probe. Half floats, which every graphics chip can blend between rows
  // by itself, so a long room with several probes costs a pixel no more than a room with one.
  const shTex = new THREE.DataTexture(new Uint16Array(7 * NPB * 4), 7, NPB, THREE.RGBAFormat, THREE.HalfFloatType);
  shTex.minFilter = shTex.magFilter = THREE.LinearFilter; shTex.needsUpdate = true;
  const U = {
    uLtex: { value: tex }, uLbn: { value: shTex }, uLsh: { value: null }, uPR: { value: Array.from({ length: NZ }, () => new THREE.Vector2()) }, uPB: { value: Array.from({ length: NZ }, () => new THREE.Vector4()) }, uPBr: { value: Array.from({ length: NZ }, () => new THREE.Vector2()) },
    uZP: { value: Array.from({ length: NP * 3 }, () => new THREE.Vector4()) }, uZR: { value: Array.from({ length: NP }, () => new THREE.Vector2()) },
    uNP: { value: 0 }, uOut: { value: new THREE.Vector2() }, uProbe: { value: -1 }, uSoft: { value: 1 }, uLoc: { value: new THREE.Vector2(1, 1) },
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
    // The depth first pass (app.js) draws the same triangles twice with two different shaders and counts on both
    // landing on the very same depth. "invariant" makes the GPU promise that; without it a driver may round the two
    // differently and the surface shows specks.
    if (sh.vertexShader && !sh.vertexShader.includes('invariant gl_Position')) sh.vertexShader = sh.vertexShader.replace('void main() {', 'invariant gl_Position;\nvoid main() {');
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
  let dirty = true;
  const winSky = new THREE.Color(0xc4d4e8);
  const warmN = new THREE.Color(WARM); warmN.multiplyScalar(1 / (0.2126 * warmN.r + 0.7152 * warmN.g + 0.0722 * warmN.b));

  function makeZone(name) {
    const parts = Z[name] || Z.Outside, w = [];
    for (let i = 0; i < 2; i++) {
      const p = parts[i];
      if (!p) { w.push(null); continue; }
      const [mn, mx] = toWorldBox(p[2] || p[0]), [n, d] = toWorldPlane(p[1], parts.invert ? 0.0 : 0.25);
      w.push({ mn, mx, n, d });
    }
    return { name, parts: w, invert: !!parts.invert };
  }

  function addLight(L) {
    if (L.set) { L.key = L.set; L.label = L.setLabel; }      // a light switched on its own, or with only some of its room's (light_set in make_equipment.py)
    const l = { id: L.id, kind: L.kind, type: L.type || 'point', pos: L.pos, dir: L.dir || new THREE.Vector3(0, -1, 0), u: L.u || new THREE.Vector3(1, 0, 0),
      half: L.half || [0, 0], lm: L.lm || 600, color: new THREE.Color(L.color || WARM), angle: L.angle || 60, inner: L.inner ?? 0.35, range: L.range || 0,
      zone: makeZone(L.zone), zoneName: L.zone, key: L.key, level: 0, want: 0, window: !!L.window, shadeK: 1, area: L.area || 0, lum: 0.3, sun: 0, node: L.node || null, drum: L.drum || 0, tile: -1 };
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
  function build({ rooms, partitions, garageCeiling, items, manifestLights, lightsMoved, lightsRemoved, records }) {
    if (built) return;
    if (garageCeiling) GARAGE = [garageCeiling[0], 0, -garageCeiling[1]];
    // the pantry's door stands well in front of its wall: the passage up to its back is pantry (see zoneTable)
    let nook = null;
    for (const rec of records || []) for (const o of (/^door\.pantry/.test(rec.id) && rec.ops) || []) {
      const bs = (o.parts || []).filter((q) => q[0] === 'b'), y = Math.min(...bs.map((q) => q[4]));
      if (bs.length && y > 35.7) nook = [Math.min(...bs.map((q) => q[2])), 34.9, -0.5, Math.max(...bs.map((q) => q[3])) - 0.12, y + 0.03 - 0.2, Math.max(...bs.map((q) => q[7])) + 0.12];
    }
    Z = zoneTable(rooms, partitions, nook);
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
        // A slim wafer is fixed flat on the drywall with no gimbal, so on a vaulted ceiling it shines square off the slope
        // (9.5 degrees off plumb under the south vault, 17.7 under the north), not straight down (owner, 11/30/2026).
        const zone = zoneOf(Z, x, y, z - 1), sl = it.slope || 0;       // rise per foot toward north
        addLight({ id: it.id, kind: 'wafer', type: 'spot', pos: P(x, y, z - 0.08), dir: it.aim ? new THREE.Vector3(it.aim[0], it.aim[2], it.aim[1]).normalize() : new THREE.Vector3(0, -1, -sl).normalize(), ...(it.beam ? { angle: it.beam, inner: 0.25 } : WAFER), lm: it.lumens || lm * 0.85, zone, key: zone === 'Outside' ? 'Porch' : k, room: k, label: `${k} ceiling lights`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'ceiling_fan' && it.light) {
        const m = near(x, y, 1.5); if (m) used.add(m[0]);
        const zk = m ? m[1].p[2] : it.light_z || z - 2.6;     // a built in light (light_z: just under the blades) or the light kit
        addLight({ id: it.id, kind: 'fan kit', type: 'spot', pos: P(x, y, zk), angle: 80, inner: 0.15, lm: it.lumens || (m ? m[1].lm || 1600 : 1600), zone: zoneOf(Z, x, y, zk - 1), key: k, room: k, label: `${k} ceiling light`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'soft_panel') {
        // the diffuser faces the room (facing), centre 5 ft up; strip rows behind about 1,400 lm on the key, half on the fill
        const c = P(x, y, it.at[2] + it.size[1] / 24).addScaledVector(fr, 0.06);
        addLight({ id: it.id, kind: 'panel', type: 'rect', pos: c, dir: fr, u: new THREE.Vector3(0, 1, 0).cross(fr).normalize(), half: [it.size[0] / 24 * F, it.size[1] / 24 * F],
          lm: /key/.test(it.id) ? 1400 : 700, color: 0xfff0e0, zone: zoneOf(Z, x, y, 5), key: k, room: k, label: `${k} lights`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'cove') {
        // The strip sits in the corner of a slim ledge, aimed up and out at 45 degrees; the ledge's upstand cuts the light
        // off a little above level (the shader's cove type), so it washes the wall above and the whole sloped ceiling and
        // nothing below the ledge. The old one was a flat source tipped mostly up with no cut off: it lit the far wall
        // below its own height and little of the slope (owner, 11/30/2026: the light did not come out as expected).
        const dir = new THREE.Vector3(0, 1, 0).add(fr).normalize();
        const u = new THREE.Vector3(0, 1, 0).cross(fr).normalize();
        addLight({ id: it.id, kind: 'cove', type: 'rect', pos: P(x, y, z + 0.1).addScaledVector(fr, 0.02), dir, u, half: [it.size[0] / 24 * F, 0.01], lm: 2200, color: 0xffd2a6,
          zone: zoneOf(Z, x + fr.x * 1.5, y + fr.z * 1.5, z), key: k, room: k, label: `${k} lights`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'strip_light') {
        addLight({ id: it.id, kind: 'under cabinet', type: 'rect', pos: P(x, y, z - 0.02), dir: new THREE.Vector3(0, -1, 0), u: new THREE.Vector3(0, 1, 0).cross(fr).normalize(), half: [it.size[0] / 24 * F, 0.025],
          lm: it.lumens || 550, color: it.key ? 0xffe2c0 : 0xfff0dc, zone: zoneOf(Z, x, y, z), key: it.key || `${k} under cabinet`, room: k, label: it.label || 'Under cabinet lights' });
      } else if (it.builder === 'sconce' && it.style === 'bar') {       // a long opal tube: two points along it (shadow maps run out past 96 lights)
        const al = new THREE.Vector3(0, 1, 0).cross(fr).normalize();
        for (const k_ of [-1, 1]) addLight({ id: it.id, kind: 'sconce', type: 'point', drum: 0, pos: P(x, y, z + it.size[1] / 24).addScaledVector(fr, 0.27 * F).addScaledVector(al, k_ * it.size[0] / 48 * F), lm: 1050, zone: zoneOf(Z, x + fr.x, y + fr.z, z), key: k, room: k, label: `${k} lights`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'sconce') {
        // bathroom vanity sconces are bare opal glass, so they glow all round (no drum)
        const bath = it.style === 'bath' || it.style === 'alyssa';
        const up = it.style === 'alyssa' ? it.size[1] / 24 : bath ? 0.5 : 0.45;           // the Alyssa's collar is half way up its 20 1/2 in
        addLight({ id: it.id, kind: 'sconce', type: 'point', drum: bath ? 0 : 0.3, pos: P(x, y, z + up).addScaledVector(fr, (it.style === 'alyssa' ? 0.46 : 0.4) * F), lm: it.style === 'alyssa' ? 700 : bath ? 500 : 450, zone: zoneOf(Z, x + fr.x, y + fr.z, z), key: k, room: k, label: `${k} lights`, set: it.light_set, setLabel: it.light_set_label });
      } else if (it.builder === 'closet_light') {         // the lens glows into the closet from over the door
        addLight({ id: it.id, kind: 'sconce', type: 'point', drum: 0, pos: P(x, y, z + it.size[1] / 24).addScaledVector(fr, 0.35 * F), lm: it.lumens || 1000, zone: zoneOf(Z, x + fr.x, y + fr.z, z), key: k, room: k, label: 'Closet light' });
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
      } else addLight({ id, kind: 'wall light', type: 'point', pos: P(x, y, z), lm: 500, zone: 'Outside', key: x < 2 ? 'West door light' : 'Outside lights', room: 'Outside', label: x < 2 ? 'Light outside the west door' : 'Patio lights', node: name });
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
    setupZones(); placeProbes();
    buildPortals(records || []);
    // door leaves are left out of the shadow maps (an open or closed door never reshapes the light; closed, it shuts
    // the next room's lights out of this room instead)
    doorNames = new Set();
    for (const r of records || []) if (r.kind === 'door') for (const o of r.ops || []) doorNames.add(o.id);
    {   // a cube of six shadow tiles for every indoor light. Not the coves: a 13 ft strip is no point, and from one point
        // the window trim beside it threw long false shadows up the wall; high on the wall, nothing stands in their light
      let t = 0;
      for (const l of lights) { if (l.zone.invert || l.kind === 'cove') continue; if (t + 6 > SH_COLS * SH_COLS) { console.warn('lights: no shadow tile left for', l.id); continue; } l.tile = t; t += 6; }
    }
    built = true; dirty = true; touchAll(); bakeShadows(0);
    if (pendingNodes.length) { const p = pendingNodes; pendingNodes = []; adoptNodes(p); }
    console.log(`lights: ${lights.filter((l) => !l.window).length} fixtures in ${groups.size} switch groups, ${lights.filter((l) => l.window).length} windows`);
  }

  // ---- portals: the openings between rooms. A surface sees the next room's lights only along lines through the
  // opening, so kitchen light spills through the hall opening onto the hall floor and walls in the opening's shape
  // instead of stopping at the room's edge (owner, 11/30/2026: a sharp cutoff, like a screen over the hall). Doors
  // pass light as far as they are open.
  // Openings through the clerestory wall (model/config.toml passages: x0, x1, head): the pantry, hall 1 and the living
  // room (barn doors). The hall tree alcove is left out: it is part of the Great zone, not a way into Bath 1.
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
    // the hall turns its corner with no door or header: the east west leg and the leg down to the pocket door are two
    // zones but one space, so each must get the other's lights (the stretch by the linen shelves was dark, the owner 11/30/2026)
    addPortal([12.12, 16.2, 14.93, 15.13, 0, 9], [], 'hall corner');
    for (const [x0, x1, head] of PASSAGES) {
      // a passage with a door in it or just in front of it (the barn doors, the pantry's Murphy door) passes light as far
      // as that door is open; when the door's own leaf already made a portal through it, the passage adds nothing
      const ids = []; let y0 = CLER[0], y1 = CLER[1];
      for (const r of records) for (const o of (r.kind === 'door' && r.ops) || []) {
        const bs = (o.parts || []).filter((q) => q[0] === 'b'); if (!bs.length) continue;
        const lx0 = Math.min(...bs.map((q) => q[2])), lx1 = Math.max(...bs.map((q) => q[3])), ly = (Math.min(...bs.map((q) => q[4])) + Math.max(...bs.map((q) => q[5]))) / 2;
        if (lx1 > x0 && lx0 < x1 && Math.abs(ly - (CLER[0] + CLER[1]) / 2) < 3) { ids.push(o.id); if (ly - CLER[1] > 1) { y0 = Math.min(...bs.map((q) => q[4])); y1 = Math.max(...bs.map((q) => q[5])); } }      // (a door well in front of the wall is where the room ends)
      }
      if (ids.some((id) => portals.some((p) => p.name === id))) continue;
      addPortal([x0, x1, y0, y1, 0, head], ids, `passage ${x0}`);
    }
    if (portals.length * 2 > NPO) console.warn('lights: too many portals', portals.length);
    console.log(`lights: ${portals.length} openings between rooms`);
  }
  function packPortals() {
    const d = tex.image.data;
    let q = 0;
    for (const zi of zoneIdx.values()) {
      const start = q, first = new Map();
      for (const p of portals) {
        if ((p.za !== zi && p.zb !== zi) || q >= NPO) continue;
        const other = p.za === zi ? p.zb : p.za, sign = other === p.za ? 1 : -1, o = (PROW + q) * W * 4;
        // w: how far the next room's lights come through. Two doors into the same next room list its lights once, on
        // the first row, as open as the more open door.
        if (first.has(other)) { const f = first.get(other); d[f + 15] = Math.max(d[f + 15], p.open); }
        else first.set(other, o);
        d.set([p.c.x, p.c.y, p.c.z, 0, p.u.x, p.u.y, p.u.z, p.hw, 0, 1, 0, p.hh, other, sign, p.open, first.get(other) === o ? p.open : 0], o);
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
        // the height slice hides the fixture (its light still reaches the room). clone() copies the planes, so a copy
        // would never move with the slider, and equipment gets its planes only after this: share the live plane instead
        { const cp = clip(); if (cp) { c.clippingPlanes = cp; c.clipShadows = true; } }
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
  // A plate's paddles, left to right as you face it: each works its own lights, or the room's ceiling fan (owner, 12/29/2026).
  // One plate used to be one switch for the whole room, so every paddle on it looked like a copy of the next.
  function paddleOps(it, byId) {
    const n = it.paddles.length, SIDE = { 1: [''], 2: ['Left', 'Right'], 3: ['Left', 'Middle', 'Right'] }[n];
    const ops = it.paddles.map((q, i) => {
      const say = (on) => toast(`${n > 1 ? SIDE[i] + ' paddle: ' : ''}${q.label}, ${on ? 'on' : 'off'}`);
      const op = { type: 'light', paddle: q.label, side: SIDE[i], reach: 6 * F, group: null };
      if (q.fan) {
        let spin = null; if (byId[q.fan] && byId[q.fan].obj) byId[q.fan].obj.traverse((o) => { if (o.userData.operable === 'spin') spin = o; });      // the blades, not the fan's light
        const fan = () => spin && spin.userData._op;
        Object.defineProperty(op, 'target', { get: () => (fan() ? fan().target : 0), set: (v) => { if (fan()) { fan().target = v ? 1 : 0; say(v); } } });
        return op;
      }
      const sets = q.lights.map((k) => groups.get(k)).filter(Boolean);
      if (!sets.length) console.warn(`switch ${it.id}: no lights for "${q.label}"`);
      op.group = sets[0] || null;
      for (const g of sets) g.ops.push(op);
      Object.defineProperty(op, 'target', { get: () => (sets.length && sets.every((g) => g.on) ? 1 : 0), set: (v) => { for (const g of sets) setGroup(g.key, !!v, true); say(v); } });
      return op;
    });
    const a = THREE.MathUtils.degToRad(it.facing || 0), right = new THREE.Vector3(0, 1, 0).cross(new THREE.Vector3(Math.sin(a), 0, -Math.cos(a)));
    const mid = new THREE.Vector3(it.at[0] * F, 0, it.at[1] * F), PITCH = 1.81 / 12 * F;       // paddles sit 1.81 in apart (switch_plate in equipment.js)
    return { ops, at: (p) => ops[Math.min(n - 1, Math.max(0, Math.round(p.clone().sub(mid).dot(right) / PITCH + (n - 1) / 2)))] };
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
      if (it.paddles) { it.obj.userData._paddles = paddleOps(it, byId); it.obj.userData._op = it.obj.userData._paddles.ops[0]; continue; }
      const g = groups.get(it.room);
      const op = g ? lightOp(g) : { type: 'light', reach: 6 * F, group: null, get target() { return 0; }, set target(v) { toast('No light on this switch in the model yet'); } };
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
    dirty = true; touchAll(); bakeShadows();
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
  // the ceiling (owner, 11/30/2026: invisible when off, glowing all over when on, the west one only a wire). This one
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
    for (const l of g.lights) { l.want = on ? 1 : 0; touch(l.zoneName); }
    dirty = true;
    api.onChange && api.onChange(g, user);
  }
  function setNight(on) {
    night = on;
    for (const g of groups.values()) setGroup(g.key, on);
    dirty = true; touchAll();
  }

  // ---- the texture: lights that are on, grouped by zone; each zone's rows and boxes go in the uniforms
  const _v = new THREE.Vector3(), _bx = new THREE.Box3();
  let zoneIdx = new Map();         // zone name -> index (uZR), set up in build
  function setupZones() {
    // every room, lit or not: a closet with no fixture still gets its bounce and the light through its door
    // (the pantry goes first: its nook lies in the kitchen's box, and in the shader the first box that fits wins)
    const names = [...new Set([...(Z.Pantry ? ['Pantry'] : []), ...lights.filter((l) => !l.zone.invert).map((l) => l.zoneName), ...Object.keys(Z).filter((k) => k !== 'Outside')])];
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
  // that lit up as the owner walked toward it, 11/30/2026).
  // the solid angle a cone light's lumens spread over (pi for a wafer: the cosine falloff's total)
  const spotSolid = (l) => (l.angle >= 90 && l.inner >= 1 ? Math.PI : 2 * Math.PI * (1 - Math.cos(THREE.MathUtils.degToRad(l.angle * (1 - l.inner * 0.5)))));
  function pack() {
    const d = tex.image.data; let n = 0;
    const order = [...zoneIdx.keys(), 'Outside'];
    // white balance: part of the lamps' warm tint taken out, the brightness kept (see WB_NIGHT)
    const wa = night ? WB_NIGHT : WB_DAY, wr = 1 + (1 / warmN.r - 1) * wa, wg = 1 + (1 / warmN.g - 1) * wa, wb = 1 + (1 / warmN.b - 1) * wa;
    const wl = 1 / (0.2126 * warmN.r * wr + 0.7152 * warmN.g * wg + 0.0722 * warmN.b * wb);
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
        if (l.type === 'spot') I = l.lm / spotSolid(l);
        else if (l.type === 'rect') I = l.window ? l.lum * l.area : l.lm / Math.PI;
        else I = l.lm / (4 * Math.PI) * (l.drum ? 1.3 : 1);   // a drum sends the side light up and down
        I *= k * (l.window ? 1 : LUX);
        const type = l.type === 'spot' ? 1 : l.type === 'rect' ? (l.kind === 'cove' ? 3 : 2) : 0;
        const cosO = Math.cos(THREE.MathUtils.degToRad(l.angle)), cosI = Math.cos(THREE.MathUtils.degToRad(l.angle * (1 - l.inner)));
        const soft = 0.02;               // a bulb is not a point: close to it the light stops growing
        d.set([l.pos.x, l.pos.y, l.pos.z, type], o);
        if (l.window) d.set([c.r * I, c.g * I, c.b * I, l.range], o + 4);
        else d.set([c.r * I * wr * wl, c.g * I * wg * wl, c.b * I * wb * wl, l.range], o + 4);
        d.set([l.dir.x, l.dir.y, l.dir.z, cosO], o + 8);
        d.set([cosI, l.half[0], l.half[1], soft], o + 12);
        d.set([l.u.x, l.u.y, l.u.z, l.type === 'point' ? (l.drum || 0) : 0], o + 16);
        d.set([l.tile, 0, 0, 0], o + 20);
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

  // ---- shadow maps. Each indoor light sees the house from where it sits: six small depth pictures (a cube) in one
  // atlas, drawn once. A surface asks "does this light see me?" with one filtered lookup, so light stops at walls, comes
  // through a doorway in the doorway's shape and leaves real shadows behind furniture, with no per room cutouts.
  // Drawn from: everything solid that is switched on in Layers, except door leaves (a closed door instead turns the next
  // room's lights off for this room, see packPortals), light fixtures and lamp shades (they would swallow their own
  // light), shades and anything see-through. Redrawn when parts stream in or a layer is switched, never per frame.
  const shRT = new THREE.WebGLRenderTarget(SH_SIZE, SH_SIZE, { format: THREE.RedFormat, type: THREE.UnsignedByteType, depthBuffer: true, generateMipmaps: false,
    depthTexture: new THREE.DepthTexture(SH_SIZE, SH_SIZE, THREE.UnsignedShortType) });
  shRT.depthTexture.compareFunction = THREE.LessEqualCompare;
  shRT.depthTexture.minFilter = shRT.depthTexture.magFilter = THREE.LinearFilter;
  shRT.scissorTest = true;
  U.uLsh.value = shRT.depthTexture;
  // (slope scaled depth offset: a wall the light only grazes is drawn a little deeper, or its near depths spill over the
  // texels at an inside corner and notch the lit wall next to it)
  const shScene = new THREE.Scene(), shMat = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 });
  shMat.onBeforeCompile = () => {};
  const shCam = new THREE.PerspectiveCamera(THREE.MathUtils.radToDeg(2 * Math.atan(SH_G)), 1, SH_NEAR, SH_FAR);
  shCam.matrixAutoUpdate = false;
  // the six faces: forward, right, up (lShadow in the shader uses the same table)
  const FACES = [[[1, 0, 0], [0, 0, 1], [0, 1, 0]], [[-1, 0, 0], [0, 0, -1], [0, 1, 0]], [[0, 1, 0], [-1, 0, 0], [0, 0, -1]],
    [[0, -1, 0], [-1, 0, 0], [0, 0, 1]], [[0, 0, 1], [-1, 0, 0], [0, 1, 0]], [[0, 0, -1], [1, 0, 0], [0, 1, 0]]];
  let casterSrc = null, shAt = 0, shQueue = [], shFirst = true, doorNames = new Set();
  function bakeShadows(delay = 0.4) { shAt = performance.now() + delay * 1000; }
  function buildCasters() {
    for (const c of [...shScene.children]) { c.geometry.dispose(); shScene.remove(c); }
    const meshes = casterSrc ? casterSrc() : [];
    // the house, the garage and the porch between them, 1 m around (world metres)
    const inX = (x) => x > -1.5 && x < 96 * F, inZ = (z) => z > -1.5 && z < 53 * F;
    const cells = new Map(), v = new THREE.Vector3(), CELL = 4;
    let tris = 0;
    for (const o of meshes) {
      if (!o.isMesh || !(o.layers.mask & 1) || o.castShadow === false || !o.geometry || !o.geometry.attributes.position) continue;
      const m = [].concat(o.material)[0];
      if (!m || (m.transparent && m.opacity < 0.99) || m.depthWrite === false) continue;
      let skip = false;
      for (let q = o; q && !skip; q = q.parent) {
        const op = q.userData && q.userData._op;
        if (op && (op.type === 'light' || op.type === 'shade' || op.type === 'spin' || (op.obj === q && doorNames.has(q.name)))) skip = true;
        if (q.userData && q.userData.lightFixture) skip = true;
      }
      if (skip) continue;
      const P = o.geometry.attributes.position, I = o.geometry.index, e = o.matrixWorld.elements, n = I ? I.count : P.count;
      const w = new Float32Array(P.count * 3);
      for (let i = 0, k = 0; i < P.count; i++, k += 3) {
        const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
        w[k] = e[0] * x + e[4] * y + e[8] * z + e[12]; w[k + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; w[k + 2] = e[2] * x + e[6] * y + e[10] * z + e[14];
      }
      for (let t = 0; t + 2 < n; t += 3) {
        const a = (I ? I.getX(t) : t) * 3, b = (I ? I.getX(t + 1) : t + 1) * 3, c = (I ? I.getX(t + 2) : t + 2) * 3;
        const cx = (w[a] + w[b] + w[c]) / 3, cy = (w[a + 1] + w[b + 1] + w[c + 1]) / 3, cz = (w[a + 2] + w[b + 2] + w[c + 2]) / 3;
        if (!inX(cx) || !inZ(cz) || cy < -0.6 || cy > 8) continue;
        const key = Math.floor(cx / CELL) + ',' + Math.floor(cz / CELL);
        let cell = cells.get(key); if (!cell) cells.set(key, cell = []);
        cell.push(w[a], w[a + 1], w[a + 2], w[b], w[b + 1], w[b + 2], w[c], w[c + 1], w[c + 2]);
        tris++;
      }
    }
    for (const arr of cells.values()) {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(arr), 3)); g.computeBoundingSphere();
      const mesh = new THREE.Mesh(g, shMat); mesh.matrixAutoUpdate = false; shScene.add(mesh);
    }
    buildCasters.tris = tris;
  }
  function bakeLight(l) {
    const rt = renderer.getRenderTarget(), face = renderer.getActiveCubeFace(), mip = renderer.getActiveMipmapLevel(), ac = renderer.autoClear, sm = renderer.shadowMap.autoUpdate;
    renderer.autoClear = false; renderer.shadowMap.autoUpdate = false;
    for (let f = 0; f < 6; f++) {
      const t = l.tile + f, col = t % SH_COLS, row = Math.floor(t / SH_COLS), [D, R, Up] = FACES[f];
      shCam.matrixWorld.set(R[0], Up[0], -D[0], l.pos.x, R[1], Up[1], -D[1], l.pos.y, R[2], Up[2], -D[2], l.pos.z, 0, 0, 0, 1);
      shCam.matrixWorldInverse.copy(shCam.matrixWorld).invert();
      shRT.viewport.set(col * SH_TILE, row * SH_TILE, SH_TILE, SH_TILE); shRT.scissor.copy(shRT.viewport);
      renderer.setRenderTarget(shRT);
      renderer.clear(false, true, false);
      renderer.render(shScene, shCam);
    }
    renderer.setRenderTarget(rt, face, mip); renderer.autoClear = ac; renderer.shadowMap.autoUpdate = sm;
  }
  // a few lights' cubes a frame until all are drawn; the rooms are lit again as each group lands
  function shadowStep() {
    if (shFirst) {        // nothing drawn yet: every tile reads "lit"
      shFirst = false;
      const rt = renderer.getRenderTarget();
      shRT.viewport.set(0, 0, SH_SIZE, SH_SIZE); shRT.scissor.copy(shRT.viewport);
      renderer.setRenderTarget(shRT); renderer.clear(true, true, false); renderer.setRenderTarget(rt);
    }
    if (shAt && performance.now() >= shAt) {
      shAt = 0; buildCasters();
      if (!buildCasters.tris) return;      // nothing loaded yet
      shQueue = lights.filter((l) => l.tile >= 0);
    }
    if (!shQueue.length) return;
    // lights that are on first
    shQueue.sort((a, b) => (b.level > 0 || b.window ? 1 : 0) - (a.level > 0 || a.window ? 1 : 0));
    for (const l of shQueue.splice(0, api.shadowsPerFrame)) bakeLight(l);
    if (!shQueue.length) { touchAll(); console.log(`lights: shadow maps drawn for ${lights.filter((l) => l.tile >= 0).length} lights from ${buildCasters.tris} triangles`); }
  }

  // ---- the probes. Bounce: a 32 px cube from each room's middle, boiled down to nine numbers (spherical harmonics in
  // the texture's last rows). Only the rooms a change can reach are retaken: the switched light's room and the rooms
  // that see it through an open door, one room a frame. Reflections: a sharper cube of the room the camera is in, as the
  // environment map (its own toggle).
  const pmrem = new THREE.PMREMGenerator(renderer);
  const cubeRT = new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType, generateMipmaps: false });
  const cubeCam = new THREE.CubeCamera(0.05, 60, cubeRT);
  const shCubeRT = new THREE.WebGLCubeRenderTarget(SHP, { type: THREE.HalfFloatType, generateMipmaps: false });
  const shCubeCam = new THREE.CubeCamera(0.05, 60, shCubeRT);
  let envRT = null, skyCube = null, envIsSky = false, envZone = null, exposure = 1;
  const queue = new Set();         // rooms whose bounce is out of date
  // A PMREM of a black cube: every environment map here has this size and kind, so materials compile once and
  // swapping one map for another is only a texture bind.
  function newEnvRT() {
    const black = new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType });
    const rt = pmrem.fromCubemap(black.texture); black.dispose();
    return rt;
  }
  function envTarget() { return envRT || (envRT = newEnvRT()); }      // the sky's, and what the scene starts with
  // Each room's reflection picture is kept once made (the last ENV_KEEP rooms), so walking back through a doorway
  // shows it at once instead of drawing the house six more times in that frame. stale: redo now (a light in view of
  // this room changed). old: redo when next entered (something changed while you were elsewhere).
  const ENV_KEEP = 6, envSlots = new Map();
  let skyDone = false;
  const showEnv = (texture) => { if (scene.environment !== texture) scene.environment = texture; };
  const staleEnv = (zn) => { const e = envSlots.get(zn); if (e) e.stale = true; };
  function sceneChanged() { for (const e of envSlots.values()) e.old = true; }
  function setSky(equirect) {
    skyCube = skyCube || new THREE.WebGLCubeRenderTarget(PROBE, { type: THREE.HalfFloatType });
    skyCube.fromEquirectangularTexture(renderer, equirect);
    skyDone = false; envIsSky = false; envZone = null; touchAll();
  }
  function useSky() {
    if (envIsSky || !skyCube) return;
    if (!skyDone) { pmrem.fromCubemap(skyCube.texture, envTarget()); skyDone = true; }     // filtered once per sky, not on every step outdoors
    showEnv(envTarget().texture); envIsSky = true; envZone = null;
  }
  // where a room's probe stands: the middle of its first box, at eye height over its floor (under the ceiling)
  function probePoint(zn) {
    const p = Z[zn] && Z[zn][0]; if (!p) return null;
    const [b, pl] = p, x = (b[0] + b[3]) / 2, y = (b[1] + b[4]) / 2;
    const floor = b[2] < 1 ? 0 : b[2] + 1, ceil = pl[0] + pl[2] * (y - pl[1]);
    return new THREE.Vector3(x * F, Math.min(floor + 5, ceil - 1) * F, y * F);
  }
  // Where a room's bounce is measured: one spot in the middle of a small room, a row of them down a long one (or two up a tall one), blended
  // between. One picture stood for the whole 42 ft great room until 12/29/2026, so a patch of sun beside it lit every wall.
  const probes = new Map();        // zone name -> [positions]
  function placeProbes() {
    let first = 0;
    for (const [zn, zi] of zoneIdx) {
      const [b, pl] = Z[zn][0], mid = probePoint(zn), at = [];
      let axis = 0;
      // the living room is 19 ft tall with its windows and the loft up high: one low, one level with the loft
      if (zn === 'Living') { at.push(mid, mid.clone().setY(14.5 * F)); axis = 1; }
      // and the hall to the kitchen is a 19 ft shaft with a window at the top
      else if (zn === 'Hall 1') { for (const h of [5, 10, 15]) at.push(mid.clone().setY(h * F)); axis = 1; }
      else {
        const ax = b[3] - b[0] >= b[4] - b[1] ? 0 : 1, len = b[ax + 3] - b[ax], hall = Math.min(b[3] - b[0], b[4] - b[1]) < 5.2, n = Math.max(1, Math.ceil((len - 0.5) / (hall && len > 7 ? PB_HALL : PB_STEP)));
        axis = ax ? 2 : 0;
        for (let i = 0; i < n; i++) {
          const v = b[ax] + (i + 0.5) * len / n, y = ax ? v : (b[1] + b[4]) / 2, q = mid.clone(); if (ax) q.z = v * F; else q.x = v * F;
          q.y = Math.min(mid.y, (pl[0] + pl[2] * (y - pl[1]) - 1) * F); at.push(q);
        }
      }
      if (first + at.length > NPB) { console.warn('lights: too many bounce probes'); at.length = 1; }
      probes.set(zn, at); at.first = first; first += at.length;
      const c = ['x', 'y', 'z'][axis];
      const u = U.uPB.value[zi].set(0, 0, 0, (at.first + 0.5) / NPB), k = at.length < 2 ? 0 : 1 / (at[1][c] - at[0][c]) / NPB;
      u[c] = k; u.w -= at[0][c] * k;
      U.uPBr.value[zi].set((at.first + 0.5) / NPB, (at.first + at.length - 0.5) / NPB);
    }
  }
  // a room's light changed: its bounce, and that of every room that looks into it through an open door
  function touch(zn) {
    if (!zoneIdx.has(zn)) return;
    queue.add(zn);
    const zi = zoneIdx.get(zn);
    for (const p of portals) if (p.open > 0.01 && (p.za === zi || p.zb === zi)) queue.add(p.rooms[p.za === zi ? 1 : 0]);
    for (const q of queue) staleEnv(q);
  }
  function touchAll() { for (const zn of zoneIdx.keys()) queue.add(zn); for (const e of envSlots.values()) e.stale = true; }
  // the scene as a probe sees it, without fog: lit directly, or with the bounce worked out so far on every surface too
  // outdoors false: the yard and the sky are left black. The bounce needs that: daylight already comes in as each window's
  // own light, and a probe that also saw the bright yard through the glass counted it twice (rooms by day were lit up
  // to twice as bright as they should be, found 12/29/2026 by tools/lightcheck).
  function probeRender(cam, where, withBounce, outdoors) {
    const sceneEnvI = scene.environmentIntensity, fog = scene.fog;
    scene.environmentIntensity = 0; scene.fog = null;
    const before = U.uMix.value.clone(); U.uMix.value.set(fill ? 1 : 0, withBounce ? (outdoors ? 1 : 2) : 0, 0, 1);
    const pz = U.uProbe.value; U.uProbe.value = -1;
    const loc = U.uLoc.value.clone(), bgI = scene.backgroundIntensity; U.uLoc.value.set(outdoors ? 1 : 0, 1); scene.backgroundIntensity = outdoors ? 1 : 0;
    cam.position.copy(where); cam.updateMatrixWorld(true);
    const L0 = camera.layers.mask; cam.layers.mask = L0;
    for (const c of cam.children) c.layers.mask = L0;
    const sm = renderer.shadowMap.autoUpdate; renderer.shadowMap.autoUpdate = false;
    if (api.onProbe) api.onProbe(true);       // a probe stands in another room: the whole house is drawn for it (app.js, rooms in view)
    cam.update(renderer, scene);
    if (api.onProbe) api.onProbe(false);
    renderer.shadowMap.autoUpdate = sm;
    scene.environmentIntensity = sceneEnvI; scene.fog = fog;
    U.uMix.value.copy(before); U.uProbe.value = pz; U.uLoc.value.copy(loc); scene.backgroundIntensity = bgI;
  }
  function captureEnv(zn) {
    const where = probePoint(zn); if (!where) return;
    let e = envSlots.get(zn);
    if (!e) {
      if (envSlots.size >= ENV_KEEP) { const [k, oldest] = envSlots.entries().next().value; envSlots.delete(k); e = oldest; }     // reuse the room entered longest ago
      else e = { rt: newEnvRT() };
    }
    envSlots.delete(zn); envSlots.set(zn, e);
    probeRender(cubeCam, where, bounceOn, true);      // reflections show the room as it looks, shaded sides and all
    pmrem.fromCubemap(cubeRT.texture, e.rt); e.stale = false; e.old = false;
    showEnv(e.rt.texture); envIsSky = false; envZone = zn;
  }
  function recallEnv(zn) {
    const e = envSlots.get(zn); envSlots.delete(zn); envSlots.set(zn, e);
    showEnv(e.rt.texture); envIsSky = false; envZone = zn;
  }
  const _d = new THREE.Vector3(), SHB = new Float32Array(9);
  // The six small pictures are read back without holding up drawing: the copy is asked for now and collected a frame
  // or two later (a plain read makes the browser wait for the graphics chip, a hitch at every switch and door).
  let shReading = 0; const shSeq = new Map();
  // the room as one of its probes sees it, later: nine spherical harmonics of radiance
  function readSH(where, withBounce) {
    probeRender(shCubeCam, where, withBounce, false);
    const faces = [];
    for (let f = 0; f < 6; f++) faces.push(renderer.readRenderTargetPixelsAsync(shCubeRT, 0, 0, SHP, SHP, new Uint16Array(SHP * SHP * 4), f));
    return Promise.all(faces).then(projectSH);
  }
  function projectSH(bufs) {
    // spherical harmonics (three.js LightProbeGenerator's projection)
    const sh = new Float32Array(27); let wsum = 0;
    const px = 2 / SHP, h = THREE.DataUtils.fromHalfFloat;
    for (let f = 0; f < 6; f++) {
      const shBuf = bufs[f];
      for (let yy = 0; yy < SHP; yy++) for (let xx = 0; xx < SHP; xx++) {
        const i = (yy * SHP + xx) * 4;
        // a fixture's glowing lens or a bulb in view is a few very bright pixels: clamp them, the light they give is
        // already counted directly
        const r = Math.min(h(shBuf[i]), 4), g = Math.min(h(shBuf[i + 1]), 4), bl = Math.min(h(shBuf[i + 2]), 4);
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
      }
    }
    const norm = wsum ? (4 * Math.PI) / wsum : 0;
    for (let k = 0; k < 27; k++) sh[k] *= norm;
    return sh;
  }
  function writeSH(pi, sh, gain) {        // pi: the probe's row pair
    const d = shTex.image.data, h = (v) => THREE.DataUtils.toHalfFloat(THREE.MathUtils.clamp(v * gain, -60000, 60000));
    // light arriving on a surface from the picture's harmonics (the same sum as three.js's shGetIrradianceAt), by term
    const c0 = 0.886227, c1 = 1.023328, c2 = 0.858086, put = (t, i, v) => { d[(pi * 7 + t) * 4 + i] = h(v); };
    for (let c = 0; c < 3; c++) {
      const q = (k) => sh[k * 3 + c];
      put(c, 0, c1 * q(3)); put(c, 1, c1 * q(1)); put(c, 2, c1 * q(2)); put(c, 3, c0 * q(0) - 0.247708 * q(6));     // x, y, z, 1
      put(3 + c, 0, c2 * q(4)); put(3 + c, 1, c2 * q(5)); put(3 + c, 2, 0.743125 * q(6)); put(3 + c, 3, c2 * q(7));  // xy, yz, zz, xz
      put(6, c, 0.429043 * q(8));                                                                                    // xx - yy
    }
    shTex.needsUpdate = true;
  }
  // A probe's first picture shows the room lit once. Light keeps bouncing, inside the room and in and out of its open
  // doors: a hall with no lamp lives on what the walls of the next room throw through the opening. So the pictures are
  // taken again with the bounce so far on every surface, until a round changes a room by less than REFINE_TO: that is
  // all the bounces there are, whatever the paint. Until 12/29/2026 a fixed factor per room stood in for this. It left
  // out what comes in from next door, and the hall to the kitchen drew at half its light or less.
  // The refining is kept out of loading (owner, 12/23/2026: loading was half as slow again): the first picture is shown
  // at once with the factor the room had last time (kept in the browser) or a stand in, and the rounds follow one probe
  // at a time, the room you are in first, only when nothing else is waiting.
  const REFINE_TO = 0.03, REFINE_MAX = 6;
  const roomGain = new Map(), refine = new Map(), firstSH = new Map();       // refine: rooms still to refine -> rounds done
  try { for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem('roomGain2') || '{}'))) if (v >= 1 && v <= 1 / (1 - MAX_SHARE) + 0.01) roomGain.set(k, v); } catch (err) { /* private window or old data: work it out afresh */ }
  const lumOf = (shs) => shs.reduce((a, sh) => a + 0.2126 * sh[0] + 0.7152 * sh[1] + 0.0722 * sh[2], 0) / shs.length;
  let job = null, refineAt = 0, refining = false, gainLanded = false;
  // one picture a frame: a long room takes a few frames, then all its probes change together
  function startJob(zn, again) {
    if (!again) shSeq.set(zn, (shSeq.get(zn) || 0) + 1);
    job = { zn, again, seq: shSeq.get(zn), at: probes.get(zn), out: [] };
    if (again) refining = true; else shReading++;
  }
  function stepJob() {
    const j = job; j.out.push(readSH(j.at[j.out.length], j.again));
    if (j.out.length < j.at.length) return;
    job = null;
    Promise.all(j.out).then((shs) => (j.again ? landAgain(j, shs) : landFirst(j, shs))).catch(() => {}).then(() => { if (j.again) refining = false; else shReading--; });
  }
  function landFirst(j, shs) {
    if (shSeq.get(j.zn) !== j.seq) return;
    const gain = roomGain.get(j.zn) || BOUNCE_GAIN;
    shs.forEach((sh, i) => writeSH(j.at.first + i, sh, gain));
    const lum = lumOf(shs), zi = zoneIdx.get(j.zn);
    firstSH.set(j.zn, { lum, now: lum * gain, step: 0 }); gainLanded = true;
    // a dark room with its doors shut has nothing to work out
    if (lum > 1e-5 || portals.some((p) => p.open > 0.01 && (p.za === zi || p.zb === zi))) refine.set(j.zn, 0); else refine.delete(j.zn);
  }
  function landAgain(j, shs) {
    const last = firstSH.get(j.zn);
    if (shSeq.get(j.zn) !== j.seq || queue.has(j.zn) || !last) return;      // retaken meanwhile: listed again by its first picture
    const now = lumOf(shs), round = (refine.get(j.zn) || 0) + 1, change = Math.abs(now - last.now) / Math.max(now, last.now, 2e-3);      // (below that a room is as good as black)
    // The rounds close in on the answer by about the same share each time, so from the second on the rest of the way can
    // be guessed from the last two steps; the next round checks the guess.
    const step = now - last.now, share = round > 1 && last.step ? step / last.step : 0;
    const jump = change > REFINE_TO && share > 0.1 && share < 0.85 ? THREE.MathUtils.clamp(1 + step * share / (1 - share) / now, 0.5, 2) : 1;
    shs.forEach((sh, i) => writeSH(j.at.first + i, sh, jump));
    last.now = now * jump; last.step = jump === 1 ? step : 0; gainLanded = true;
    refine.delete(j.zn);
    if (change > REFINE_TO && round < REFINE_MAX) refine.set(j.zn, round);                  // to the back of the line
    else if (last.lum > 1e-5) {
      roomGain.set(j.zn, THREE.MathUtils.clamp(last.now / last.lum, 1, 1 / (1 - MAX_SHARE))); roomEStale = true;
      try { localStorage.setItem('roomGain2', JSON.stringify(Object.fromEntries(roomGain))); } catch (err) { /* private window */ }
    }
  }
  function refineStep(zone) {
    const now = performance.now();
    if (refining || shReading || now - refineAt < api.refineEvery) return;
    refineAt = now;
    startJob(zone && refine.has(zone) ? zone : refine.keys().next().value, true); stepJob();
  }

  // ---- the meter: the exposure follows the picture itself, like eyes or a camera on auto. A tiny copy of each frame's
  // linear image (before tone mapping) is read back without waiting on the GPU and its median brightness, weighted to the
  // middle, sets the exposure.
  // Lights on in daylight used to wash out (owner, 11/30/2026): the old meter read the room's probe and never went
  // below the daylight exposure.
  const MW = 32, MH = 18;
  const meterRT = new THREE.WebGLRenderTarget(MW, MH, { type: THREE.UnsignedByteType, depthBuffer: false, generateMipmaps: false });
  meterRT.texture.minFilter = meterRT.texture.magFilter = THREE.NearestFilter;
  const meterMat = new THREE.ShaderMaterial({
    uniforms: { tMap: { value: null } }, depthTest: false, depthWrite: false, toneMapped: false,
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    // each texel: the mean log2 luminance of 16 taps across its patch of the frame, packed into 8 bits (1/16 stop steps)
    fragmentShader: `uniform sampler2D tMap; varying vec2 vUv;
      void main() {
        float s = 0.0;
        for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
          vec3 c = texture2D(tMap, vUv + (vec2(float(i), float(j)) - 1.5) * vec2(${(1 / MW / 4).toFixed(6)}, ${(1 / MH / 4).toFixed(6)})).rgb;
          s += log2(clamp(max(dot(c, vec3(0.2126, 0.7152, 0.0722)), max(c.r, max(c.g, c.b)) * 0.8), 0.0005, 16.0));
        }
        gl_FragColor = vec4(vec3((s / 16.0 + 11.0) / 15.0), 1.0);
      }`,
  });
  meterMat.onBeforeCompile = () => {};
  const meterScene = new THREE.Scene(), meterCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  { const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), meterMat); q.frustumCulled = false; meterScene.add(q); }
  const meterBuf = new Uint8Array(MW * MH * 4);
  let meterBusy = false, meterN = 0, frameLum = 0, frameTop = 0, frameLumAt = 0;
  function meter(texture) {
    if (meterBusy || (meterN++ % api.meterEvery)) return;
    const rt = renderer.getRenderTarget(), ac = renderer.autoClear;
    meterMat.uniforms.tMap.value = texture;
    renderer.autoClear = false; renderer.setRenderTarget(meterRT); renderer.render(meterScene, meterCam);
    renderer.setRenderTarget(rt); renderer.autoClear = ac;
    meterBusy = true;
    renderer.readRenderTargetPixelsAsync(meterRT, 0, 0, MW, MH, meterBuf).then(() => {
      // The weighted median, not the mean: a window or a sunlit patch of floor in view is a small very bright part of
      // the picture, and a mean would stop the whole room down for it (a camera pointed at a window). Eyes expose for
      // what most of the view is, the room, and let the window run bright.
      const v = [];
      let ws = 0;
      for (let y = 0; y < MH; y++) for (let x = 0; x < MW; x++) {
        const dx = (x + 0.5) / MW - 0.5, dy = (y + 0.5) / MH - 0.5, w = Math.exp(-(dx * dx + dy * dy) * 3);
        v.push([meterBuf[(y * MW + x) * 4], w]); ws += w;
      }
      v.sort((a, b) => a[0] - b[0]);
      let acc = 0, med = -1, top = v[v.length - 1][0];
      for (const [b, w] of v) { acc += w; if (med < 0 && acc >= ws * 0.5) med = b; if (acc >= ws * 0.85) { top = b; break; } }
      frameLum = Math.pow(2, med / 255 * 15 - 11); frameTop = Math.pow(2, top / 255 * 15 - 11); frameLumAt = performance.now(); meterBusy = false;
    }, () => { meterBusy = false; });
  }

  // ---- how much light there is in each room: the average illuminance on its surfaces (three.js units, lux times LUX),
  // for the exposure. Light given off into the room by its fixtures and windows, plus what comes through its open doors
  // from the rooms next to it, spread over the room's surfaces and multiplied by the room's bounces (roomGain).
  const roomE = new Map();
  let roomEStale = true;
  function roomLight(zn) {
    if (roomEStale) {
      roomEStale = false;
      const own = new Map(), surf = new Map();
      for (const zn of zoneIdx.keys()) {
        let a = 0; for (const [b] of Z[zn] || []) a += (b[3] - b[0]) * (b[4] - b[1]) * F * F;
        surf.set(zn, 2 * a + 4 * Math.sqrt(a) * 2.7); own.set(zn, 0);
      }
      for (const l of lights) {
        if (l.zone.invert || !own.has(l.zoneName)) continue;
        const f = l.window ? Math.PI * l.lum * l.area * l.shadeK * (l.sun || 0) : fixturesOff ? 0 : l.lm * LUX * l.level;
        own.set(l.zoneName, own.get(l.zoneName) + f);
      }
      for (const zn of zoneIdx.keys()) roomE.set(zn, 0);
      for (let it = 0; it < 3; it++) {       // three steps: light reaches a hall two doors away from a window
        const next = new Map();
        for (const zn of zoneIdx.keys()) {
          let f = own.get(zn);
          const zi = zoneIdx.get(zn);
          for (const p of portals) if (p.open > 0.01 && (p.za === zi || p.zb === zi)) f += roomE.get(p.rooms[p.za === zi ? 1 : 0]) * p.hw * p.hh * 4 * p.open;
          next.set(zn, f / surf.get(zn) * (roomGain.get(zn) || BOUNCE_GAIN));
        }
        for (const [k, v] of next) roomE.set(k, v);
      }
    }
    return roomE.get(zn) || 0;
  }

  // ---- per frame
  let wasSun = null, wasState = '';
  let activeNow = false;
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
      for (const w of s.wins) if (w.shadeK !== k) { w.shadeK = k; dirty = true; touch(w.zoneName); }
    }
    activeNow = dirty || gainLanded; gainLanded = false;               // something about the lights changed since the last frame: the page must draw
    if (doorList && doorList.length !== doorN) { doorN = doorList.length; doorOps = new Map(doorList.filter((o) => o.obj && o.obj.name).map((o) => [o.obj.name, o])); }
    for (const p of portals) {
      if (!p.ops.length) continue;
      let o = 0, moving = false;
      for (const id of p.ops) { const op = doorOps.get(id); o = Math.max(o, op ? Math.min(1, op.t * 2) : 1); if (op && op.t !== op.target) moving = true; }
      if (o !== p.open) { p.open = o; dirty = true; p.stale = true; }
      // the two rooms' bounce again once the door has come to rest (each sees the other through it)
      if (p.stale && !moving) { p.stale = false; queue.add(p.rooms[0]); queue.add(p.rooms[1]); staleEnv(p.rooms[0]); staleEnv(p.rooms[1]); }
    }
    if (sunOn !== wasSun) { wasSun = sunOn; touchAll(); }
    const state = `${fill}|${bounceOn}|${openTop}`;
    if (state !== wasState) { wasState = state; touchAll(); }
    if (dirty) { dirty = false; roomEStale = true; pack(); sceneChanged(); }
    shadowStep();
    // which room the camera is in
    const p = camera.position, zone = roomAt(Z, p.x / F, p.z / F, p.y / F), inside = zone !== 'Outside' && !openTop && !outsideView;
    // one probe a frame, the camera's room first; none while a light is still fading or the shadow maps are being drawn
    const here = inside && zoneIdx.has(zone);
    if (bounceOn && !fading && !shQueue.length && !shAt && zoneIdx.size) {
      if (job) stepJob();
      else if (queue.size) {
        const zn = here && queue.has(zone) ? zone : queue.values().next().value;
        queue.delete(zn); startJob(zn, false); stepJob();
      } else if (here && reflectOn) {
        const e = envSlots.get(zone);
        if (!e || e.stale || (e.old && envZone !== zone)) captureEnv(zone);
        else if (envZone !== zone) recallEnv(zone);
        else if (refine.size) refineStep(zone);
      } else if (refine.size) refineStep(null);
    }
    if (!(inside && reflectOn && bounceOn && envZone === zone)) useSky();
    const reflHere = inside && reflectOn && bounceOn && envZone === zone && !envIsSky;
    U.uProbe.value = reflHere ? zoneIdx.get(zone) : -1;
    // outdoors keeps the sky's environment; indoors the flat fill, each room's bounce and, in this room, reflections
    U.uMix.value.set(fill ? 1 : 0, bounceOn ? 1 : 0, reflHere ? 1 : 0, envIsSky ? 1 : 0);
    scene.environmentIntensity = reflHere ? 1 : night ? 0.04 : 0.6;
    // Exposure. Outdoors it is fixed (a little up at night, eyes used to the dark). Indoors it follows the room's light
    // level (roomLight): a room with the lights on at noon is held down instead of washing out and a dim hall comes up.
    // Not all the way (EXPO_POWER): a dark room should still read darker than a bright one. Eyes take about half a
    // second to stop down for something bright and a couple of seconds to open up in the dark.
    let want = night && !inside ? 1.6 : 1;
    if (inside) {
      const E = roomLight(zone);
      want = (EXPO_WHITE * Math.PI / 0.86 / EXPO_REF) * Math.pow(EXPO_REF / Math.max(E, 1e-4), night ? EXPO_POWER : EXPO_POWER_DAY);
      if (frameTop > 0) want = Math.min(Math.max(want, METER_LO / frameTop), METER_HI / frameTop);
      want = THREE.MathUtils.clamp(want, night ? 0.5 : 0.3, night ? 10 : 200);
    }
    exposure += (want - exposure) * Math.min(1, dt / (want < exposure ? 0.4 : 1.5));
    // local exposure (see OUT_ADAPT): only from indoors by day; the sky behind the windows follows the yard
    const local = inside && !night && exposure > 1;
    U.uLoc.value.set(local ? Math.max(Math.pow(exposure, -OUT_ADAPT), 0.04) : 1, local ? Math.max(Math.pow(exposure, -SUN_ADAPT), 0.06) : 1);
    scene.backgroundIntensity = U.uLoc.value.x;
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
      else if (l.type === 'spot') L.intensity = (l.lm * LUX * l.level) / spotSolid(l);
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
    get fixturesOff() { return fixturesOff; }, set fixturesOff(v) { fixturesOff = !!v; dirty = true; touchAll(); },
    get exposure() { return exposure; }, get probeZone() { return envZone; }, get frameLum() { return frameLum; }, get frameTop() { return frameTop; },
    // work still queued: rooms whose bounce is out of date, shadow maps not drawn yet
    get pending() { return queue.size + shReading + shQueue.length + (shAt ? 1 : 0); },
    get fading() { return activeNow; },
    sceneChanged,
    invalidate() { dirty = true; touchAll(); },
    // the walkthrough's doors (operables, by their pivot's name = the door op's id), for how far each opening passes light
    setDoors(ops) { doorList = ops; },
    // the meshes shadows are drawn from (a function, so parts that stream in later are picked up), and "draw them again"
    setCasters(fn) { casterSrc = fn; bakeShadows(); },
    bakeShadows, meter, meterEvery: 3, shadowsPerFrame: 6,
    portals, roomGain, roomLight, get gainPending() { return refine.size + (refining ? 1 : 0); }, refineEvery: 250, probes, onProbe: null,
    get zones() { return Z; }, shell: { house: HOUSE, roofs: [[34.9, ROOFN], [Infinity, ROOFS]] },      // for app.js, rooms in view

    zoneAt: (x, y, z) => roomAt(Z, x, y, z), _cube: cubeRT, _shadow: shRT,
    skyColor: winSky,
    onChange: null,
  };
  // window brightness (lum on each window): sky radiance seen through clear double glazing, in three.js units like the
  // hemisphere light's sky (1.1 irradiance on an open roof is about 0.35 radiance)
  api.setWindowLum = (v) => { for (const l of lights) if (l.window) l.lum = v; dirty = true; touchAll(); };
  return api;
}
