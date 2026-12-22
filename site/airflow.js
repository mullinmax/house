// Air mixing layer (12/6/2026): dots that ride the simulated air in the rooms that were run through CFD (tools/airflow),
// coloured by temperature (grey at 70 F, blue cooler, red warmer), each drawn as a short trail of where it has been.
// The data is the steady OpenFOAM result of each room with its doors shut, averaged into 6 in boxes and packed by
// tools/airflow/make_web_grids.py into site/models/airflow/ (4 bytes a box, a few hundred kB in all). Nothing loads
// until the layer is first turned on. The air moves at SPEED times its real speed so the slow drift of a room reads.
const F = 0.3048;
const SPEED = 2;               // shown at twice real speed
const TAIL = 4.0;              // trail length in seconds of (shown) travel (long enough that a turn reads as a curve)
const K = 12;                  // points along each trail
const FADE_IN = 1.5, FADE_OUT = 1.5;   // seconds (shown) a dot takes to fade in after it is born and out before it goes
const DENSITY = 0.15;          // dots per air box
// Supply grilles (12/7/2026, owner: "bias particles to spawn in the supply registers so it looks like they're actually
// feeding air"): this share of the dots that are reborn start on a supply grille face (picked by CFM, index.json 'sup'),
// so each register shows a stream of new air leaving it. They fade in fast (the jet would carry a slow fade a few feet
// before it showed) and live longer, so the stream reads all the way into the room. The rest start anywhere in the air.
const SUP_SHARE = 0.4, SUP_FADE_IN = 0.2, SUP_LIFE = [10, 20];
const TMID = 70, TSPAN = 6;
// Ceiling fans (12/7/2026): a room whose fan is spinning shows its fan on run (<season>_fan in index.json) instead.
const FAN_ROOM = { fan_bed1: 'master', fan_bed2: 'north_bed', fan_bed3: 'west_bed', fan_study: 'study', fan_living: 'living', fan_family: 'great' };    // colour: TMID white, TMID - TSPAN full blue, TMID + TSPAN full red

export function createAirflow({ THREE, scene, base = 'models/airflow/', clip = () => null }) {
  const group = new THREE.Group(); group.name = 'air mixing'; group.visible = false; scene.add(group);
  let index = null, loading = null, on = false, season = 'heat';
  const rooms = [];            // { grid (per season, and '<season>_fan'), parts: { pos, life, n } }
  const fansOn = new Set();    // rooms whose ceiling fan is on
  const gridOf = (r) => (fansOn.has(r.id) && r.grid[season + '_fan']) || r.grid[season];
  let lines = null, P = null, nTotal = 0;

  function decode(meta, buf, vmax) {   // bit mask of air boxes, then u, v, w (signed, square root scale) and T for those boxes
    const [nx, ny, nz] = meta.dims, N = nx * ny * nz, mb = Math.ceil(N / 8), bytes = new Uint8Array(buf);
    const air = [];
    for (let i = 0; i < N; i++) if (bytes[i >> 3] & (1 << (i & 7))) air.push(i);
    const n = air.length, b = new Int8Array(buf, mb, 3 * n), t = new Uint8Array(buf, mb + 3 * n, n);
    const u = new Float32Array(N), v = new Float32Array(N), w = new Float32Array(N), T = new Float32Array(N).fill(NaN);
    const sq = (q) => Math.sign(q) * (q / 127) * (q / 127) * vmax;
    for (let k = 0; k < n; k++) { const i = air[k]; u[i] = sq(b[k]); v[i] = sq(b[n + k]); w[i] = sq(b[2 * n + k]); T[i] = 50 + (t[k] - 1) / 4; }
    return { ...meta, u, v, w, T, air: Uint32Array.from(air), N };
  }

  // trilinear sample at plan feet (x, y, z): velocity in ft/s and temperature, or null outside the air
  const out = { u: 0, v: 0, w: 0, T: 0 };
  function sample(g, x, y, z) {
    const s = g.step, [nx, ny, nz] = g.dims;
    const fx = (x - g.origin[0]) / s - 0.5, fy = (y - g.origin[1]) / s - 0.5, fz = (z - g.origin[2]) / s - 0.5;
    const cx = Math.round(fx), cy = Math.round(fy), cz = Math.round(fz);
    if (cx < 0 || cy < 0 || cz < 0 || cx >= nx || cy >= ny || cz >= nz) return null;
    if (Number.isNaN(g.T[(cz * ny + cy) * nx + cx])) return null;   // the box it is in is not air
    const x0 = Math.floor(fx), y0 = Math.floor(fy), z0 = Math.floor(fz);
    let su = 0, sv = 0, sw = 0, sT = 0, wt = 0, wT = 0;
    for (let k = 0; k < 2; k++) for (let j = 0; j < 2; j++) for (let i = 0; i < 2; i++) {
      const X = x0 + i, Y = y0 + j, Z = z0 + k;
      if (X < 0 || Y < 0 || Z < 0 || X >= nx || Y >= ny || Z >= nz) continue;
      const c = (Z * ny + Y) * nx + X;
      const wgt = (i ? fx - x0 : 1 - (fx - x0)) * (j ? fy - y0 : 1 - (fy - y0)) * (k ? fz - z0 : 1 - (fz - z0));
      wt += wgt;
      if (Number.isNaN(g.T[c])) continue;          // a wall box: still air
      su += wgt * g.u[c]; sv += wgt * g.v[c]; sw += wgt * g.w[c]; sT += wgt * g.T[c]; wT += wgt;
    }
    if (!wT) return null;
    out.u = su / wt; out.v = sv / wt; out.w = sw / wt; out.T = sT / wT;
    return out;
  }

  function spawn(r, i, age) {
    const g = gridOf(r);
    r.fin[i] = FADE_IN;
    if (!age && g.sup && g.sup.length && Math.random() < SUP_SHARE && spawnSupply(r, i, g)) return;
    const c = g.air[(Math.random() * g.air.length) | 0], [nx, ny] = g.dims;
    const X = c % nx, Y = ((c / nx) | 0) % ny, Z = (c / (nx * ny)) | 0;
    r.pos[3 * i] = g.origin[0] + (X + Math.random()) * g.step;
    r.pos[3 * i + 1] = g.origin[1] + (Y + Math.random()) * g.step;
    r.pos[3 * i + 2] = g.origin[2] + (Z + Math.random()) * g.step;
    r.life[i] = (6 + Math.random() * 10) * (age ? Math.random() : 1);
    r.born[i] = r.life[i];
  }
  // a dot on a random spot of a supply grille (bigger grilles more often), stepped into the room along the jet until
  // it is in the air. False when the grille has no air in front of it on this grid (then it starts anywhere instead).
  function spawnSupply(r, i, g) {
    let tot = 0; for (const q of g.sup) tot += q.cfm;
    let pick = Math.random() * tot, q = g.sup[0];
    for (const e of g.sup) { q = e; if ((pick -= e.cfm) < 0) break; }
    const p = [0, 0, 0];
    for (let a = 0; a < 3; a++) p[a] = q.at[a] + (2 * Math.random() - 1) * 0.8 * q.half[a];
    for (let k = 1; k <= 10; k++) {
      const d = 0.08 * k, x = p[0] + q.dir[0] * d, y = p[1] + q.dir[1] * d, z = p[2] + q.dir[2] * d;
      if (sample(g, x, y, z)) {
        r.pos[3 * i] = x; r.pos[3 * i + 1] = y; r.pos[3 * i + 2] = z;
        r.life[i] = r.born[i] = SUP_LIFE[0] + Math.random() * (SUP_LIFE[1] - SUP_LIFE[0]);
        r.fin[i] = SUP_FADE_IN;
        return true;
      }
    }
    return false;
  }

  const col = new THREE.Color();
  function tempColor(T) {        // grey at TMID (reads on white walls and dark floors alike), to blue below, red above
    const a = Math.max(-1, Math.min(1, (T - TMID) / TSPAN)), g = 0.5;
    if (a < 0) col.setRGB(g + a * (g - 0.1), g + a * (g - 0.4), g - a * 0.5);
    else col.setRGB(g + a * 0.5, g - a * 0.32, g - a * 0.4);
    return col;
  }

  // Each dot leaves a trail of the places it has been (one point every TAIL / K seconds of shown travel), so a turn shows
  // as a curve; the dot itself is not drawn (owner, 12/6/2026: "just the trail moving around"). Every trail takes a new
  // point at the same moment, so the history is one ring of K segment slots shared by all dots, laid out slot by slot:
  // taking a point rewrites one block (that slot's segment for every dot, newest point to the one before) and uploads
  // only that block. Slot uRing is the oldest; its segment would join the oldest point to the newest, so the shader hides
  // it. The vertex shader fades each point by its age (uFrac counts the time since the last point), so the tail end
  // slides out smoothly. A second, small line set joins each dot's current spot to its newest point, every frame.
  const U = { uRing: { value: 0 }, uFrac: { value: 0 } };
  let ring = 0, since = 0, full = false, trail = null, head = null, TP = null, TC = null, last = null;
  function build() {
    nTotal = 0;
    for (const r of rooms) { const g0 = r.grid[season]; r.n = Math.max(300, Math.min(4000, Math.round(g0 ? g0.air.length * DENSITY : 300))); r.off = nTotal; nTotal += r.n; }
    for (const r of rooms) { r.pos = new Float32Array(3 * r.n); r.life = new Float32Array(r.n); r.born = new Float32Array(r.n); r.fin = new Float32Array(r.n); }
    const N = nTotal, tg = new THREE.BufferGeometry();
    tg.setAttribute('position', TP = new THREE.BufferAttribute(new Float32Array(3 * 2 * K * N), 3).setUsage(THREE.DynamicDrawUsage));
    tg.setAttribute('color', TC = new THREE.BufferAttribute(new Float32Array(4 * 2 * K * N), 4).setUsage(THREE.DynamicDrawUsage));
    const sl = new Float32Array(2 * K * N);      // which ring slot each vertex's point was taken in
    for (let j = 0; j < K; j++) for (let i = 0; i < N; i++) { const v = 2 * (j * N + i); sl[v] = j; sl[v + 1] = (j - 1 + K) % K; }
    tg.setAttribute('aSlot', new THREE.BufferAttribute(sl, 1));
    const sg = new Float32Array(2 * K * N); for (let j = 0; j < K; j++) sg.fill(j, 2 * j * N, 2 * (j + 1) * N);
    tg.setAttribute('aSeg', new THREE.BufferAttribute(sg, 1));
    const tm = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false });
    tm.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, U);
      sh.vertexShader = 'attribute float aSlot, aSeg;\nuniform float uRing, uFrac;\n' + sh.vertexShader.replace('#include <color_vertex>', `#include <color_vertex>
        vColor.a *= aSeg == uRing ? 0.0 : max(0.0, 1.0 - (mod(uRing - aSlot - 1.0 + ${K}.0, ${K}.0) + uFrac) / ${K}.0);`);
    };
    tm.customProgramCacheKey = () => 'airTrail' + K;
    trail = new THREE.LineSegments(tg, tm);
    const hg = new THREE.BufferGeometry();
    hg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6 * N), 3).setUsage(THREE.DynamicDrawUsage));
    hg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(8 * N), 4).setUsage(THREE.DynamicDrawUsage));
    head = new THREE.LineSegments(hg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false }));
    const cp = clip();     // the height slice hides air above the cut, like the rest of the house
    for (const o of [trail, head]) {
      if (cp) o.material.clippingPlanes = cp;
      o.frustumCulled = false; o.renderOrder = 5; o.name = 'air mixing'; o.raycast = () => {}; group.add(o);
    }
    P = hg.getAttribute('position'); P.colors = hg.getAttribute('color');
    last = new Float32Array(7 * N);          // each dot's newest trail point: x, y, z (world), r, g, b, a
    reseed();
  }
  // a dot is (re)born: its newest point is where it starts, invisible, so no line jumps across the room. Its old trail
  // stays where it was and fades out with age.
  function resetTrail(r, i) {
    const q = 7 * (r.off + i);
    last[q] = r.pos[3 * i] * F; last[q + 1] = r.pos[3 * i + 2] * F; last[q + 2] = r.pos[3 * i + 1] * F; last[q + 6] = 0;
  }

  function reseed() {
    for (const r of rooms) if (r.grid[season]) for (let i = 0; i < r.n; i++) { spawn(r, i, true); resetTrail(r, i); } else r.life.fill(-1);
    TC.array.fill(0); full = true;          // the whole trail buffer goes up on the next frame
  }

  // index first, then only the season on show (about 0.8 MB a season); the others load when first picked
  async function load() {
    index = await (await fetch(base + 'index.json', { cache: 'no-cache' })).json();
    for (const e of index.rooms) rooms.push({ id: e.id, name: e.name, meta: e, grid: {} });
    await loadSeason(season);
    build();
  }
  const pending = {};
  function loadSeason(s) {
    if (!pending[s]) pending[s] = Promise.all(rooms.map(async (r) => {
      const m = r.meta[s]; if (!m) return;
      const buf = await (await fetch(base + m.file, { cache: 'no-cache' })).arrayBuffer();
      r.grid[s] = decode(m, buf, index.vmax);
    }));
    return Promise.all([pending[s], ...[...fansOn].map((id) => loadFan(id, s))]);
  }
  // one room's fan on grid for a season (about 50 kB), fetched the first time that fan runs with the layer on
  const pendingFan = {};
  function loadFan(id, s) {
    const r = rooms.find((q) => q.id === id), k = s + '_fan', m = r && r.meta[k];
    if (!m) return Promise.resolve();
    return (pendingFan[id + k] = pendingFan[id + k] || (async () => {
      const buf = await (await fetch(base + m.file, { cache: 'no-cache' })).arrayBuffer();
      r.grid[k] = decode(m, buf, index.vmax);
    })());
  }

  function update(dt) {
    if (!on || !P) return;
    dt = Math.min(dt, 0.05) * SPEED;
    const A = P.array, C = P.colors.array, N = nTotal, step = TAIL / K, TA = TP.array, TCa = TC.array;
    since += dt;
    const turn = since >= step;               // time for every trail to take a new point
    if (turn) { since %= step; ring = (ring + 1) % K; }
    const blk = ((ring - 1 + K) % K) * N;     // the newest slot's block of segments
    const fr = 1 - (since / step) / K;        // the newest point's fade
    for (const r of rooms) {
      const g = gridOf(r);
      for (let i = 0; i < r.n; i++) {
        const p = r.off + i, k = 6 * p, q = 8 * p, L = 7 * p;
        if (!g) { C[q + 3] = C[q + 7] = 0; if (turn) { const v = 2 * (blk + p); TCa[4 * v + 3] = TCa[4 * v + 7] = 0; } continue; }
        let x = r.pos[3 * i], y = r.pos[3 * i + 1], z = r.pos[3 * i + 2];
        let s = sample(g, x, y, z);
        r.life[i] -= dt;
        if (!s || r.life[i] <= 0) {
          spawn(r, i, false); resetTrail(r, i);
          x = r.pos[3 * i]; y = r.pos[3 * i + 1]; z = r.pos[3 * i + 2]; s = sample(g, x, y, z); if (!s) continue;
        }
        // midpoint steps, each under a quarter box, so a fast dot can never hop over a wall one box thick (the
        // master bath's shower and water closet walls are 3.5 to 5.5 in)
        const nsub = Math.min(8, Math.ceil(Math.hypot(s.u, s.v, s.w) * dt / (0.25 * g.step)) || 1), h = dt / nsub;
        let T2 = s.T;                         // sample() hands back one shared object, so keep just the temperature
        for (let j = 0; j < nsub; j++) {
          const s1 = j ? sample(g, x, y, z) : s; if (!s1) break;
          const mx = x + s1.u * h / 2, my = y + s1.v * h / 2, mz = z + s1.w * h / 2;
          const sm = sample(g, mx, my, mz);
          // about to leave the air (into a grille or a wall box): stop there and fade out quickly rather than vanish
          if (!sm) { r.life[i] = Math.min(r.life[i], FADE_OUT / 2); break; }
          const nx = x + sm.u * h, ny = y + sm.v * h, nz = z + sm.w * h;
          T2 = sm.T;
          if (!sample(g, nx, ny, nz)) { r.life[i] = Math.min(r.life[i], FADE_OUT / 2); break; }
          x = nx; y = ny; z = nz;
        }
        r.pos[3 * i] = x; r.pos[3 * i + 1] = y; r.pos[3 * i + 2] = z;
        // world: plan (x, y, z) -> (x, z, y) metres
        const wx = x * F, wy = z * F, wz = y * F;
        const c = tempColor(T2), a = Math.min(1, r.life[i] / FADE_OUT, (r.born[i] - r.life[i]) / r.fin[i]);   // fades in when born, out at the end
        if (turn) {        // a new trail point here, joined to the one before
          const v = 2 * (blk + p);
          TA[3 * v] = wx; TA[3 * v + 1] = wy; TA[3 * v + 2] = wz;
          TA[3 * v + 3] = last[L]; TA[3 * v + 4] = last[L + 1]; TA[3 * v + 5] = last[L + 2];
          TCa[4 * v] = c.r; TCa[4 * v + 1] = c.g; TCa[4 * v + 2] = c.b; TCa[4 * v + 3] = a;
          TCa[4 * v + 4] = last[L + 3]; TCa[4 * v + 5] = last[L + 4]; TCa[4 * v + 6] = last[L + 5]; TCa[4 * v + 7] = last[L + 6];
          last[L] = wx; last[L + 1] = wy; last[L + 2] = wz; last[L + 3] = c.r; last[L + 4] = c.g; last[L + 5] = c.b; last[L + 6] = a;
        }
        // the dot's current spot to its newest point
        A[k] = wx; A[k + 1] = wy; A[k + 2] = wz; A[k + 3] = last[L]; A[k + 4] = last[L + 1]; A[k + 5] = last[L + 2];
        C[q] = c.r; C[q + 1] = c.g; C[q + 2] = c.b; C[q + 3] = a;
        C[q + 4] = last[L + 3]; C[q + 5] = last[L + 4]; C[q + 6] = last[L + 5]; C[q + 7] = last[L + 6] * fr;
      }
    }
    if (full) { TP.clearUpdateRanges(); TC.clearUpdateRanges(); TP.needsUpdate = TC.needsUpdate = true; full = false; }
    else if (turn) {
      TP.clearUpdateRanges(); TP.addUpdateRange(6 * blk, 6 * N); TP.needsUpdate = true;
      TC.clearUpdateRanges(); TC.addUpdateRange(8 * blk, 8 * N); TC.needsUpdate = true;
    }
    U.uRing.value = ring; U.uFrac.value = since / step;
    P.needsUpdate = true; P.colors.needsUpdate = true;
  }

  return {
    group,
    get on() { return on; },
    get loaded() { return !!P; },
    get rooms() { return rooms; },
    async set(show, mode) {          // mode: 'heat', 'cool' or 'vent' (fan and ERV only)
      on = show; group.visible = show;
      const s = mode;
      if (show && !index) { season = s; loading = loading || load(); await loading; }
      if (s !== season) { await loadSeason(s); season = s; if (P) reseed(); }
    },
    update,
    // a ceiling fan started or stopped (equipment id, e.g. fan_bed1). The dots carry on where they are and simply
    // follow the other run's air, so the change shows as the room's air turning over.
    fan(id, spinning) {
      const room = FAN_ROOM[id]; if (!room || fansOn.has(room) === !!spinning) return;
      if (spinning) fansOn.add(room); else fansOn.delete(room);
      if (spinning && index) loadFan(room, season).catch((e) => console.error(e));
    },
  };
}
