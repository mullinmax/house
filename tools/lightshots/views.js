// The standard set: the two openings at night from both sides, the cove, the kitchen wafers, mixed switching, and day
// with every light on and off. Returns timings.
const out = {};
out.doors = door(/barn/i, true);
night(true);
out.settleNight = await settle();
await view('n_barn_from_dining', 24, 46, 5.6, 0, 0, true);
await view('n_barn_from_living', 24, 25, 5.6, 180, 0, true);
await view('n_hall_from_kitchen', 13, 43, 5.6, 5, 0, true);
await view('n_hall_from_hall', 14.4, 24.5, 5.6, 180, 0, true);
await view('n_barn_oblique', 31, 41, 5.6, 50);
await view('n_barn_threshold', 21.5, 37.5, 5.6, -30, -35);
await view('n_hall_threshold', 13, 37.5, 5.6, -20, -35);
await view('n_cove', 24, 33, 5.6, 0, 35);
await view('n_cove_clerestory', 24, 24.5, 5.6, 180, 40);
await view('n_kitchen_cans', 9, 46, 5.6, 60, 30, true);
await view('n_kitchen', 14, 49, 5.6, 40, -5, true);
await view('n_bed', 37, 12, 5.6, 20);
// one switch: what it costs, then the mixed state (living room dark, great room lit)
cam(24, 46, 5.6, 0);
out.switchCost = await costOf(() => { out.off = group(/^Living/i, false); });
await view('n_livingoff_barn_from_dining', 24, 46, 5.6, 0);
await view('n_livingoff_barn_from_living', 24, 25, 5.6, 180);
await view('n_livingoff_threshold', 21.5, 37.5, 5.6, -30, -35);
out.doorCost = await costOf(() => { door(/barn/i, false); });
door(/barn/i, true);
// day, every light on, then off
night(false); for (const g of L.groups.values()) L.setGroup(g.key, true, true);
out.settleDay = await settle();
await view('d_on_kitchen', 30, 48, 5.6, 75, 0, true);
await view('d_on_living', 24, 25, 5.6, 180);
await view('d_on_bed', 37, 12, 5.6, 20);
await view('d_on_barn_from_dining', 24, 46, 5.6, 0);
for (const g of L.groups.values()) L.setGroup(g.key, false, true);
out.settleDayOff = await settle();
await view('d_off_kitchen', 30, 48, 5.6, 75, 0, true);
await view('d_off_living', 24, 25, 5.6, 180);
await view('d_off_barn_from_dining', 24, 46, 5.6, 0);
await view('d_off_hall_from_kitchen', 13, 43, 5.6, 5);
out.times = TIMES; out.expo = EXPO; out.exposure = L.exposure;
return out;
