"""Reads what check.py wrote and lists the spots whose lighting is wrong.  python report.py DIR [--top 25] [--json out.json]
Two tests per spot: LIGHT, the drawn light against Blender's on the same pixels; and EXPOSURE, how bright the true
picture would come out on screen at the exposure the walkthrough settled on."""
import json, glob, sys, math, os, collections, numpy as np
a = sys.argv[1:]; opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
Y = np.array([.2126, .7152, .0722]); HOUSE = (.3, .3, 42.8, 51.7); FLOOR = .03      # FLOOR: on screen, too dark to tell apart
rows, pix, skipped = [], [], collections.Counter()
for f in sorted(glob.glob(f"{a[0]}/*_check_*.json")):
    st = os.path.basename(f).split("_")[0]
    for s in json.load(open(f)):
        w = np.array(s["web"]).reshape(-1, 3) @ Y; b = np.array(s["ref"]).reshape(-1, 3) @ Y; ok = []
        for k, h in enumerate(s["hits"]):
            good = bool(h) and h[0] == "solid" and ((HOUSE[0] < h[2] < HOUSE[2] and HOUSE[1] < h[3] < HOUSE[3]) or 63.1 < h[2] < 95.1 and 15 < h[3] < 43) and h[7] < .5 and h[6] > .3
            ok.append(good)
        ok = np.array(ok)
        if ok.sum() < 30: skipped[st] += 1; continue
        e = s["exposure"]; err = np.log2((w * e + FLOOR) / (b * e + FLOOR))       # stops, on screen
        med = float(np.median(b[ok]) * e)
        for k in np.flatnonzero(ok): pix.append((st, s["i"], s["zone"], *s["hits"][k][1:6], float(w[k] * e), float(b[k] * e), float(err[k])))
        rows.append(dict(state=st, i=s["i"], spot=s["spot"], zone=s["zone"], exposure=e, true=med, drawn=float(np.median(w[ok]) * e), err=float(np.median(err[ok])), worst=float(np.percentile(abs(err[ok]), 90)), n=int(ok.sum())))
def link(r): x, y, z, yaw, p = r["spot"][:5]; return f"?v=n&p={x:.2f},{y:.2f},{z:.1f}&a={yaw:.0f},{p:.0f}" + ("&night" if r["state"] == "night" else "")
for st in sorted({r["state"] for r in rows}):
    R = [r for r in rows if r["state"] == st]; E = np.array([p[-1] for p in pix if p[0] == st])
    print(f"== {st}: {len(R)} spots ({skipped[st]} skipped), {len(E)} pixels. pixel error, stops: median {np.median(E):+.2f}, middle half {np.percentile(E, 25):+.2f}..{np.percentile(E, 75):+.2f}, beyond 1 stop {np.mean(abs(E) > 1) * 100:.0f}%, beyond 2 {np.mean(abs(E) > 2) * 100:.0f}%")
    bad = [r for r in R if r["true"] < .06 or r["true"] > 3]; print(f"   exposure: {len(bad)} spots where the true picture would be too dark or washed out")
    for r in sorted(bad, key=lambda r: r["true"])[:opt("--top", 25)]: print(f"     {r['zone']:20s} exposure {r['exposure']:6.2f} true median on screen {r['true']:.3f}  {r['spot'][5]:28s} {link(r)}")
    print("   light: worst spots (median error, 90th percentile, stops)")
    for r in sorted(R, key=lambda r: -abs(r["err"]) - .5 * r["worst"])[:opt("--top", 25) // 2]: print(f"     {r['zone']:20s} {r['err']:+.2f} {r['worst']:.2f}  drawn {r['drawn']:.3f} true {r['true']:.3f}  {link(r)}")
if "--json" in a: json.dump(dict(rows=rows, pix=pix), open(opt("--json", "x"), "w"))
