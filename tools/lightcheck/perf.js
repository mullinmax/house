// Milliseconds a frame, day and night, in nine views, and how long the bounce takes to settle after the lights change.
const V = { kitchen: [9, 46, 5.6, 60, 0], great: [30, 48, 5.6, 75, 0], living: [24, 25, 5.6, 180, 0], bedroom: [37, 12, 5.6, 20, 0], hall: [14.4, 24.5, 5.6, 180, 0], bath: [36, 28, 5.6, 200, -10], garage: [79, 29, 5, 20, 10], outside: [62, 72, 6, 41, 0], study: [27, 6, 5.6, -100, 0] };
const med = () => { const t = [timeDraw(), timeDraw(), timeDraw(), timeDraw(), timeDraw()].sort((a, b) => a - b); return t[2]; }, out = {};
for (const on of [false, true]) {
  night(on); if (!on) for (const g of L.groups.values()) L.setGroup(g.key, false, true);
  const s = await settle(), t = performance.now(); for (let i = 0; i < 1200 && L.gainPending; i++) await tick(1);
  out[on ? 'nightSettle' : 'daySettle'] = { firstMs: s.ms, refinedMs: Math.round(performance.now() - t) + s.ms };
  for (const [k, v] of Object.entries(V)) { cam(...v); await tick(20); await settle(); out[(on ? 'n_' : 'd_') + k] = med(); }
}
return out;
