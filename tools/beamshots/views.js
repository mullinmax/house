// Great room beam uplights mockup (12/6/2026): the kitchen / dining / family room at night, every light on, then only
// the beams (if the build has them), then by day. Two angles: from the south wall looking north up the beams, and from
// the family room corner looking southwest across the dining table.
const out = {};
night(true);
out.settleNight = await settle();
await view('n_all_south', 24, 50.6, 5.4, 0, 14);
await view('n_all_corner', 40.5, 37.5, 5.4, 125, 10);
await view('n_all_side', 41.5, 43.4, 5.4, 90, 12);
const hasBeams = [...L.groups.keys()].some((k) => /Beam/.test(k));
if (hasBeams) {
  for (const g of L.groups.values()) L.setGroup(g.key, /Beam/.test(g.key), true);
  out.settleBeams = await settle();
  await view('n_beams_south', 24, 50.6, 5.4, 0, 14);
  await view('n_beams_corner', 40.5, 37.5, 5.4, 125, 10);
  await view('n_beams_side', 41.5, 43.4, 5.4, 90, 12);
}
night(false); for (const g of L.groups.values()) L.setGroup(g.key, false, true);
out.settleDay = await settle();
await view('d_south', 24, 50.6, 5.4, 0, 14);
await view('d_corner', 40.5, 37.5, 5.4, 125, 10);
out.expo = EXPO;
return out;
