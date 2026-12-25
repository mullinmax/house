#!/usr/bin/env python3
"""Planned cables against ducts, solid truss ends and door headers: python3 tools/wire_clash.py  (from the repo root, after model/build.py)

Every power and ethernet cable in site/models/equipment.json is walked in short steps. It fails when a cable runs through a
duct or crosses a floor truss where that truss is solid (owner, 11/20/2026: nothing crosses a truss inside a solid end).
model/make_wiring.py uses the same tests to pick its routes. Doorways count too: no cable
runs through a header, or through an opening or the pocket its door slides into. Exit 1 if anything clashes.
"""
import json, math, os, sys

STEP = 0.1                       # ft between test points
SKIN = 0.012                     # ft a cable may press into a duct before it counts (flex and bundle slack)
BAY = 0.146                      # ft, half of a 2x4 bay's 3 1/2 in depth


class Space:
    def __init__(self, eq):
        self.segs = []
        for d in eq["ducts"]:
            s = d["size"]
            for a, b in zip(d["points"], d["points"][1:]):
                v = [b[k] - a[k] for k in range(3)]
                L2 = sum(c * c for c in v)
                if L2 < 1e-9:
                    continue
                if isinstance(s, (int, float)):
                    r, half = s / 24, None
                else:                            # rect: plan extents and height, the wide side across a level run
                    w, h = s[0] / 24, s[1] / 24
                    half = ((w, w, h) if abs(v[2]) < 0.1 * math.sqrt(L2) else (w, h, 0) if d.get("wide", "x") == "x" else (h, w, 0))
                    if not half[2]:              # a stack fills its stud bay front to back: no cable fits beside a 2 1/2 in stack
                        half = (max(half[0], BAY), max(half[1], BAY), 0)
                    r = max(half)
                lo = [min(a[k], b[k]) - r for k in range(3)]
                hi = [max(a[k], b[k]) + r for k in range(3)]
                self.segs.append((d["id"], a, v, L2, r, half, lo, hi))
            for g in d.get("grilles", ()):       # the boot behind each grille, a box about 5 in deep
                at, (w, h) = g["at"], [(v - 1) / 24 for v in g["size"][:2]]
                if not g.get("wall"):            # in the ceiling, longest side drawn east west
                    z = at[2] if at[2] < 9.9 else at[2] - 0.45
                    lo, hi = [at[0] - w, at[1] - h, z], [at[0] + w, at[1] + h, z + 0.45]
                elif g["wall"] == "S":
                    lo, hi = [at[0] - w, at[1] - 0.45, at[2] - h], [at[0] + w, at[1], at[2] + h]
                else:
                    continue
                c = [(lo[k] + hi[k]) / 2 for k in range(3)]
                self.segs.append((d["id"], c, [0.0, 0.0, 0.0], 1.0, max(w, h), tuple((hi[k] - lo[k]) / 2 for k in range(3)), lo, hi))
        self.bins = {}                           # 1 ft plan squares: the duct pieces near each
        for g in self.segs:
            for i in range(math.floor(g[6][0] - 0.1), math.floor(g[7][0] + 0.1) + 1):
                for j in range(math.floor(g[6][1] - 0.1), math.floor(g[7][1] + 0.1) + 1):
                    self.bins.setdefault((i, j), []).append(g)
        self.solid = [(x, y0, y1) for x, y0, y1 in eq["trusses"]["solid_ends"]]
        self.z0, self.z1 = eq["trusses"]["z0"], eq["trusses"]["z0"] + eq["trusses"]["depth_in"] / 12

    def duct_at(self, p, clear=0.0):             # clear: up to 0.1 ft
        for did, a, v, L2, r, half, lo, hi in self.bins.get((math.floor(p[0]), math.floor(p[1])), ()):
            if any(p[k] < lo[k] - clear or p[k] > hi[k] + clear for k in range(3)):
                continue
            t = max(0.0, min(1.0, sum((p[k] - a[k]) * v[k] for k in range(3)) / L2))
            c = [p[k] - a[k] - v[k] * t for k in range(3)]
            if half is None:
                if math.hypot(*c) < r + clear - SKIN:
                    return did
            elif all(abs(c[k]) < half[k] + clear - SKIN for k in range(3) if half[k]) and (half[2] or abs(c[2]) < 0.05):
                return did
        return None

    def truss_between(self, p, q):
        """A solid truss end the level step p to q crosses, or None."""
        if not (self.z0 < p[2] < self.z1 or self.z0 < q[2] < self.z1) or abs(p[0] - q[0]) < 1e-6:
            return None
        for x, y0, y1 in self.solid:
            if min(p[0], q[0]) < x < max(p[0], q[0]):
                t = (x - p[0]) / (q[0] - p[0])
                y, z = p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t
                if y0 < y < y1 and self.z0 < z < self.z1:
                    return f"solid truss end at x {x:.2f}"
        return None

    def clash(self, p, q, clear=0.0):
        t = self.truss_between(p, q)
        if t:
            return t, p
        lo, hi = [min(p[k], q[k]) - clear for k in range(3)], [max(p[k], q[k]) + clear for k in range(3)]
        if not any(all(lo[k] <= g[7][k] and hi[k] >= g[6][k] for k in range(3)) for g in self.segs):
            return None
        n = max(1, int(math.dist(p, q) / STEP))
        for k in range(n + 1):
            pt = [p[i] + (q[i] - p[i]) * k / n for i in range(3)]
            d = self.duct_at(pt, clear)
            if d:
                return d, pt
        return None


if __name__ == "__main__":
    eq = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "models", "equipment.json")))
    house = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "models", "house.json")))
    doors = []                               # plan boxes: each header, and under it the rough opening with any pocket
    for h in house["meta"]["framing"]["headers"]:
        x0, x1, y0, y1, z0, z1 = h["box"]
        doors.append((f"the header {h['name']}", (x0, x1, y0, y1, z0, z1)))
        r = h["ro"]
        doors.append((f"the doorway or pocket {h['name']}", (r[0], r[1], y0, y1, 0.0, z0) if h["axis"] == "x" else (x0, x1, r[0], r[1], 0.0, z0)))
    sp, found = Space(eq), {}
    for key in ("wiring", "ethernet"):
        for run in eq.get(key, []):
            for path in run.get("paths") or [run["points"]]:
                for p, q in zip(path, path[1:]):
                    c = sp.clash(p, q)
                    if c:
                        found.setdefault((run["circuit"], c[0]), c[1])
                    lo, hi = [min(p[k], q[k]) for k in range(3)], [max(p[k], q[k]) for k in range(3)]
                    for what, b in doors:        # every run is level or upright and square to the walls, so its box will do
                        if all(lo[k] < b[2 * k + 1] - 0.02 and hi[k] > b[2 * k] + 0.02 for k in range(3)) and hi[2] > 0.1:
                            found.setdefault((run["circuit"], what), [max(lo[k], b[2 * k]) for k in range(3)])
    for (cid, what), pt in sorted(found.items()):
        print(f"CLASH {cid} runs through {what} near x {pt[0]:.2f} y {pt[1]:.2f} z {pt[2]:.2f}")
    print(f"{len(found)} cable clashes with ducts, solid truss ends or doorways")
    sys.exit(1 if found else 0)
