// Painted rooms, the great room floor, a hall and the yard, by day with the lights off and at night with them on:
// for judging paint colours, exposure and daylight. Add ?only=kitchen,master or ?skipday / ?skipnight through --query.
const out = {}, TOP = {};   // TOP: the bright end of each picture (85th percentile) after exposure
const V = [
 ['kitchen', 30, 48, 5.6, 75, 0], ['floor', 30, 44, 5.6, 60, -25], ['living', 24, 25, 5.6, 180, 0],
 ['laundry', 29, 19, 5.6, 90, 0], ['master', 37, 12, 5.6, 20, 0], ['west', 10, 13, 5.6, 120, 0],
 ['hallbath', 19.5, 9.5, 5.6, 0, 0], ['hall', 14.4, 24.5, 5.6, 180, -10], ['family', 38, 40, 5.6, 100, -8], ['out', 30, 85, 6, 10, 5],
];
const only = (new URLSearchParams(location.search).get("only") || "").split(",").filter(Boolean);
// the rooms' bounce gains are measured in idle time after loading (lights.js roomGain): wait for them, then let the rooms settle again
const gains = async () => { for (let i = 0; i < 400 && L.gainPending; i++) { await tick(1); await sleep(110); } await settle(); };
const VV = only.length ? V.filter((v) => only.includes(v[0])) : V;
if (!new URLSearchParams(location.search).has("skipday")) {
night(false); for (const g of L.groups.values()) L.setGroup(g.key, false, true);
out.settleDay = await settle(); await gains();
for (const v of VV) { await view('d_' + v[0], v[1], v[2], v[3], v[4], v[5]); TOP['d_' + v[0]] = +(L.frameTop * L.exposure).toFixed(2); }
}
if (!new URLSearchParams(location.search).has("skipnight")) {
night(true); out.settleNight = await settle(); await gains();
for (const v of VV) { await view('n_' + v[0], v[1], v[2], v[3], v[4], v[5]); TOP['n_' + v[0]] = +(L.frameTop * L.exposure).toFixed(2); }
}
out.top = TOP; out.E = {}; for (const z of L.roomGain.keys()) out.E[z] = +L.roomLight(z).toFixed(4); out.gain = Object.fromEntries([...L.roomGain].map(([k, v]) => [k, +v.toFixed(2)])); out.expo = EXPO; return out;
