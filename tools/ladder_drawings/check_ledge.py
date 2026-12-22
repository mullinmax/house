"""Fit check of the north wall stair and ledge (ledge_geom.py): pip install manifold3d numpy, then python3 check_ledge.py. Exits 1 on a finding.
1. no two parts overlap, unless one is made to go inside the other (a pipe in its fitting); nothing enters the walls, slab or loft floor
2. every bolt passes through each part it joins and no other, its head and nut bear on the outer two and hit nothing
3. no two bolts cross each other
4. every part is held, by bolts or fittings, back to a wall, the slab or the loft floor; bolted plates have 2 bolts or a second hold
"""
import sys
from collections import Counter, defaultdict
import numpy as np
from manifold3d import Manifold, Mesh
import ledge_geom as G


def solid(ring, d):
    ring, d = np.array(ring, float), np.array(d, float)
    n = len(ring)
    c0 = ring.mean(axis=0)
    # fans from the outline's centre are wrong for concave outlines, so triangulate through CrossSection-free ear clipping
    nrm = np.zeros(3)
    for i in range(n):
        nrm += np.cross(ring[i] - c0, ring[(i + 1) % n] - c0)
    if nrm @ d < 0:
        ring = ring[::-1]; nrm = -nrm
    nrm /= np.linalg.norm(nrm)
    idx, tris = list(range(n)), []
    while len(idx) > 3:
        best = None
        for j in range(len(idx)):
            a, b, c = idx[j - 1], idx[j], idx[(j + 1) % len(idx)]
            pa, pb, pc = ring[a], ring[b], ring[c]
            if np.cross(pb - pa, pc - pb) @ nrm <= 1e-9:
                continue
            if any(all(np.cross(q - p, ring[o] - p) @ nrm > -1e-9 for p, q in ((pa, pb), (pb, pc), (pc, pa))) for o in idx if o not in (a, b, c)):
                continue
            best = j
            break
        if best is None:
            best = 0
        tris.append((idx[best - 1], idx[best], idx[(best + 1) % len(idx)]))
        idx.pop(best)
    tris.append(tuple(idx))
    f = [(a, c, b) for a, b, c in tris] + [(a + n, b + n, c + n) for a, b, c in tris]
    for i in range(n):
        j = (i + 1) % n
        f += [(i, j, j + n), (i, j + n, i + n)]
    m = Manifold(Mesh(np.vstack([ring, ring + d]).astype(np.float32), np.array(f, np.uint32)))
    assert m.volume() > 0, "bad solid"
    return m


def rod(p0, p1, r, n=24):
    return solid(G.ring3(p0, p1, r, n), [q - p for p, q in zip(p0, p1)])


def shape(s):
    return solid(s[1], s[2]) if s[0] == "prism" else rod(s[1], s[2], s[3])


def boxes_hit(a, b, pad=0.0):
    return all(a[i] - pad < b[i + 3] and b[i] - pad < a[i + 3] for i in range(3))


def main():
    parts, bolts = G.build()
    P, nest = {}, {}
    for p in parts:
        assert p["name"] not in P, p["name"]
        m = shape(p["solids"][0])
        for s in p["solids"][1:]:
            m = m + shape(s)
        P[p["name"]], nest[p["name"]] = m, p["nest"]
    B = lambda u0, u1, n0, n1, z0, z1: Manifold.cube((u1 - u0, n1 - n0, z1 - z0)).translate((u0, n0, z0))
    ground = dict(slab=B(-60, 160, 0, 141, -6, 0), wall_n=B(-60, 160, -6, 0, 0, 200), wall_e=B(G.UW, G.UW + 6.7, 0, 141, 0, G.FL - 0.75), loft=B(G.UW, 200, 0, 141, G.FL - 11, G.FL), wall_s=B(-60, 200, G.N_CLER, G.N_CLER + 5, 0, 220))
    A = {**P, **ground}
    bb = {k: m.bounding_box() for k, m in A.items()}
    bad = []
    vol = lambda x, y: (x ^ y).volume()
    names = list(P)
    for i, a in enumerate(names):
        for b in names[i + 1:] + list(ground):
            if boxes_hit(bb[a], bb[b]) and b not in nest[a] and a not in nest.get(b, ()):
                v = vol(A[a], A[b])
                if v > 1e-4:
                    bad.append(f"overlap {a} / {b}: {v:.3f} cu in")
    shanks = []
    for i, b in enumerate(bolts):
        tag = f"bolt {'+'.join(b['joins'])} at {tuple(round(x, 1) for x in b['p0'])}"
        sh = rod(b["p0"], b["p1"], b["r"])
        bx = sh.bounding_box()
        for k in A:
            if not boxes_hit(bx, bb[k]):
                v = 0
            else:
                v = vol(sh, A[k])
            if k in b["joins"] and v < 1e-3:
                bad.append(f"{tag}: misses {k}")
            if k not in b["joins"] and v > 1e-4 and not (k in ("loft", "wall_e") and {"loft", "wall_e"} & set(b["joins"])):
                bad.append(f"{tag}: runs through {k}")
        ends = [rod(p0, p1, r, n) for p0, p1, r, n in G.bolt_ends(b)]
        d = np.array(b["p1"], float) - np.array(b["p0"], float); d /= np.linalg.norm(d)
        for j, (e, k, s) in enumerate(zip(ends, [b["joins"][0], b["joins"][-1]], (1, -1))):
            for q in A:
                if boxes_hit(e.bounding_box(), bb[q]) and vol(e, A[q]) > 1e-4:
                    bad.append(f"{tag}: {'nut' if j else 'head'} cuts into {q}")
            if vol(e.translate(tuple(d * s * 0.1)), A[k]) < 1e-3:
                bad.append(f"{tag}: {'nut' if j else 'head'} does not bear on {k}")
        shanks.append((tag, sh + ends[0] + (ends[1] if len(ends) > 1 else Manifold())))
    for i, (ta, a) in enumerate(shanks):
        for tb, b in shanks[i + 1:]:
            if boxes_hit(a.bounding_box(), b.bounding_box()) and vol(a, b) > 1e-5:
                bad.append(f"bolts cross: {ta} / {tb}")
    adj, count = defaultdict(set), Counter()
    for b in bolts:
        for k in b["joins"]:
            count[k] += 1
        for x, y in zip(b["joins"], b["joins"][1:]):
            adj[x].add(y); adj[y].add(x)
    for k, ns in nest.items():
        for o in ns:
            if vol(A[k], A[o]) < 1e-3:
                bad.append(f"{k} does not reach its fitting {o}")
            adj[k].add(o); adj[o].add(k)
    seen, todo = set(ground), list(ground)
    while todo:
        for o in adj[todo.pop()] - seen:
            seen.add(o); todo.append(o)
    bad += [f"{k} is not attached to anything that reaches a wall or floor" for k in P if k not in seen]
    bad += [f"{k} hangs on one bolt" for k in P if count[k] + len(adj[k] & {o for o in P if o in nest[k] or k in nest[o]}) < 2]
    for x in bad:
        print("  ", x)
    print(f"{len(P)} parts, {len(bolts)} bolts and screws, {len(bad)} findings")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
