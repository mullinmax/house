// Air mixing layer (12/6/2026): dots that ride the simulated air in the rooms that were run through CFD (tools/airflow),
// coloured by temperature (grey at 70 F, blue cooler, red warmer), with a short tail showing where each one is heading.
// The data is the steady OpenFOAM result of each room with its doors shut, averaged into 6 in boxes and packed by
// tools/airflow/make_web_grids.py into site/models/airflow/ (4 bytes a box, a few hundred kB in all). Nothing loads
// until the layer is first turned on. The air moves at SPEED times its real speed so the slow drift of a room reads.
const F = 0.3048;
const SPEED = 2;               // shown at twice real speed
const TAIL = 2.0;              // tail length in seconds of (shown) travel
const DENSITY = 0.15;          // dots per air box
const TMID = 70, TSPAN = 6;    // colour: TMID white, TMID - TSPAN full blue, TMID + TSPAN full red

export function createAirflow({ THREE, scene, base = 'models/airflow/' }) {
  const group = new THREE.Group(); group.name = 'air mixing'; group.visible = false; scene.add(group);
  let index = null, loading = null, on = false, season = 'heat';
  const rooms = [];            // { grid (per season), parts: { pos, life, n } }
  let lines = null, points = null, P = null, nTotal = 0;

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
    const g = r.grid[season];
    const c = g.air[(Math.random() * g.air.length) | 0], [nx, ny] = g.dims;
    const X = c % nx, Y = ((c / nx) | 0) % ny, Z = (c / (nx * ny)) | 0;
    r.pos[3 * i] = g.origin[0] + (X + Math.random()) * g.step;
    r.pos[3 * i + 1] = g.origin[1] + (Y + Math.random()) * g.step;
    r.pos[3 * i + 2] = g.origin[2] + (Z + Math.random()) * g.step;
    r.life[i] = (6 + Math.random() * 10) * (age ? Math.random() : 1);
  }

  const col = new THREE.Color();
  function tempColor(T) {        // grey at TMID (reads on white walls and dark floors alike), to blue below, red above
    const a = Math.max(-1, Math.min(1, (T - TMID) / TSPAN)), g = 0.5;
    if (a < 0) col.setRGB(g + a * (g - 0.1), g + a * (g - 0.4), g - a * 0.5);
    else col.setRGB(g + a * 0.5, g - a * 0.32, g - a * 0.4);
    return col;
  }

  function build() {
    nTotal = 0;
    for (const r of rooms) { const g0 = r.grid[season]; r.n = Math.max(300, Math.min(4000, Math.round(g0 ? g0.air.length * DENSITY : 300))); r.off = nTotal; nTotal += r.n; }
    for (const r of rooms) { r.pos = new Float32Array(3 * r.n); r.life = new Float32Array(r.n); }
    const lg = new THREE.BufferGeometry();
    lg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6 * nTotal), 3).setUsage(THREE.DynamicDrawUsage));
    lg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(8 * nTotal), 4).setUsage(THREE.DynamicDrawUsage));
    lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85, depthWrite: false }));
    const pg = new THREE.BufferGeometry();
    pg.setAttribute('position', lg.getAttribute('position'));
    pg.setAttribute('color', lg.getAttribute('color'));
    pg.setDrawRange(0, 0);
    // heads: every even vertex of the line buffer, drawn as round dots through an index
    const idx = new Uint32Array(nTotal); for (let i = 0; i < nTotal; i++) idx[i] = 2 * i;
    pg.setIndex(new THREE.BufferAttribute(idx, 1)); pg.setDrawRange(0, nTotal);
    points = new THREE.Points(pg, new THREE.PointsMaterial({ size: 4, sizeAttenuation: false, vertexColors: true, transparent: true, depthWrite: false }));
    for (const o of [lines, points]) { o.frustumCulled = false; o.renderOrder = 5; o.name = 'air mixing'; o.raycast = () => {}; group.add(o); }
    P = lg.getAttribute('position'); P.colors = lg.getAttribute('color');
    reseed();
  }

  function reseed() { for (const r of rooms) if (r.grid[season]) for (let i = 0; i < r.n; i++) spawn(r, i, true); else r.life.fill(-1); }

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
    return pending[s];
  }

  function update(dt) {
    if (!on || !P) return;
    dt = Math.min(dt, 0.05) * SPEED;
    const A = P.array, Cc = P.colors.array;
    for (const r of rooms) {
      const g = r.grid[season];
      for (let i = 0; i < r.n; i++) {
        const k = 6 * (r.off + i);
        if (!g) { for (let m = 0; m < 6; m++) A[k + m] = 0; P.colors.array[8 * (r.off + i) + 3] = 0; continue; }
        let x = r.pos[3 * i], y = r.pos[3 * i + 1], z = r.pos[3 * i + 2];
        let s = sample(g, x, y, z);
        r.life[i] -= dt;
        if (!s || r.life[i] <= 0) { spawn(r, i, false); x = r.pos[3 * i]; y = r.pos[3 * i + 1]; z = r.pos[3 * i + 2]; s = sample(g, x, y, z); if (!s) continue; }
        // midpoint step
        const mx = x + s.u * dt / 2, my = y + s.v * dt / 2, mz = z + s.w * dt / 2;
        const s2 = sample(g, mx, my, mz) || s;
        const u = s2.u, v = s2.v, w = s2.w, T = s2.T;
        x += u * dt; y += v * dt; z += w * dt;
        if (!sample(g, x, y, z)) { r.life[i] = 0; }
        r.pos[3 * i] = x; r.pos[3 * i + 1] = y; r.pos[3 * i + 2] = z;
        // world: plan (x, y, z) -> (x, z, y) metres
        const tl = TAIL;
        A[k] = x * F; A[k + 1] = z * F; A[k + 2] = y * F;
        A[k + 3] = (x - u * tl) * F; A[k + 4] = (z - w * tl) * F; A[k + 5] = (y - v * tl) * F;
        const c = tempColor(T);
        const fade = Math.min(1, r.life[i] / 1.5);              // fade out over the last moment of life
        const q = 8 * (r.off + i);
        Cc[q] = c.r; Cc[q + 1] = c.g; Cc[q + 2] = c.b; Cc[q + 3] = fade;
        Cc[q + 4] = c.r; Cc[q + 5] = c.g; Cc[q + 6] = c.b; Cc[q + 7] = 0;       // the tail fades to nothing
      }
    }
    P.needsUpdate = true; P.colors.needsUpdate = true;
  }

  return {
    group,
    get loaded() { return !!P; },
    get rooms() { return rooms; },
    async set(show, mode) {          // mode: 'heat', 'cool' or 'vent' (fan and ERV only)
      on = show; group.visible = show;
      const s = mode;
      if (show && !index) { season = s; loading = loading || load(); await loading; }
      if (s !== season) { await loadSeason(s); season = s; if (P) reseed(); }
    },
    update,
  };
}
