"""Pictures of the worst spots: the walkthrough on the left, Blender on the right, both at the walkthrough's exposure.
python sheet.py DIR OUT.png [--top 24] [--state day] [--zone Pantry]"""
import json, glob, sys, os, numpy as np
from PIL import Image, ImageDraw
a = sys.argv[1:]; opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
R = []
for f in sorted(glob.glob(f"{a[0]}/*_check_*.json")):
    st = os.path.basename(f).split("_")[0]
    if opt("--state", st) != st: continue
    for s in json.load(open(f)):
        if opt("--zone", s["zone"]) != s["zone"]: continue
        w, b = (np.array(s[k]).reshape(9, 16, 3) * s["exposure"] for k in ("web", "ref")); R.append((float(np.median(abs(np.log2((w.mean(2) + .03) / (b.mean(2) + .03))))), st, s, w, b))
R.sort(key=lambda r: -r[0]); R = R[:opt("--top", 24)]; n = 3; W, H = 2 * 192 + 12, 108 + 18
im = Image.new("RGB", (n * W, (len(R) + n - 1) // n * H), (30, 30, 30)); d = ImageDraw.Draw(im)
tone = lambda x: Image.fromarray((np.clip(np.where(x < .0031, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055), 0, 1) * 255).astype("u1")).resize((192, 108), 0)
for k, (e, st, s, w, b) in enumerate(R):
    x, y = k % n * W, k // n * H; im.paste(tone(w), (x, y + 14)); im.paste(tone(b), (x + 194, y + 14)); d.text((x + 2, y + 1), f"{st} {s['zone']} {s['spot'][0]:.1f},{s['spot'][1]:.1f} off {e:.1f} stops, exposure {s['exposure']:.1f}", fill=(255, 255, 255))
im.save(a[1])
