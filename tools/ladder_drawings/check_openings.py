"""Guard openings of the north wall stair and ledge (ledge_geom.py): pip install numpy scipy, then python3 check_openings.py. Exits 1 on a finding.
Finds the biggest ball that can be pushed through each kind of opening, from the walking side to the open side, on a 1/8 in grid of
distances to every part. Limits, IRC R312.1.3 (R311.7.5.1 for the risers): 6 in through the triangle of tread, riser and bottom rail,
4 3/8 in between the pickets beside the stair, 4 in everywhere else. The ball has to stop short of the limit by MARGIN.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy import ndimage
import ledge_geom as G

H, MARGIN = 0.125, 0.1
OUT = G.NG + 2.5                                   # a ball centred here, south of the rail, is through


def solids():
    out = [("box", np.array([G.UW, 0, G.FL - 11]), np.array([G.UW + 60, G.N_CLER, G.FL]), 0.0)]      # the loft floor
    for p in G.build()[0]:
        for s in p["solids"]:
            if s[0] == "cyl":
                out.append(("cyl", np.array(s[1], float), np.array(s[2], float), s[3]))
            elif p["mat"] == G.OAK:                # treads, lips, deck and oak tops are boxes; no opening is bounded by the steel plates
                a = np.array(s[1], float)
                a = np.vstack([a, a + np.array(s[2], float)])
                out.append(("box", a.min(axis=0), a.max(axis=0), 0.0))
    return out


def ball(lo, hi, axis, above=None, below=None):
    """biggest ball diameter that gets from the low to the high end of the window along axis, its centre kept inside the window and
    between two lines above(u) and below(u)"""
    ax = [np.arange(a, b + H / 2, H) for a, b in zip(lo, hi)]
    X = np.stack(np.meshgrid(*ax, indexing="ij"), -1).astype(np.float32)
    D = np.full(X.shape[:3], 99.0, np.float32)
    for kind, a, b, r in solids():
        mn, mx = np.minimum(a, b) - r - 4, np.maximum(a, b) + r + 4
        if any(mx[i] < lo[i] or mn[i] > hi[i] for i in range(3)):
            continue
        a, b = a.astype(np.float32), b.astype(np.float32)
        if kind == "cyl":
            d = b - a
            t = np.clip(((X - a) @ d) / (d @ d), 0, 1)
            q = np.linalg.norm(X - a - t[..., None] * d, axis=-1) - r
        else:
            q = np.linalg.norm(np.maximum(np.maximum(a - X, X - b), 0), axis=-1)
        np.minimum(D, q, out=D)
    if above:
        D[X[..., 2] < above(X[..., 0])] = -1
    if below:
        D[X[..., 2] > below(X[..., 0])] = -1
    D = np.moveaxis(D, axis, 0)
    r0, r1 = 0.2, 6.0
    while r1 - r0 > 0.01:
        r = (r0 + r1) / 2
        lab, _ = ndimage.label(D >= r)
        if (set(np.unique(lab[0])) & set(np.unique(lab[-1]))) - {0}:
            r0 = r
        else:
            r1 = r
    return 2 * r0


def rail(u):
    return G.zn(u) + G.BR_UP


def hand(u):
    return G.zn(u) + G.HR - 2


def windows():
    """(name, limit, window low, window high, axis, above, below)"""
    out = []
    n0 = G.N1 - 2.5
    for k in (1, 2, 7, G.NR - 1):                  # treads 2 to NR - 2 are alike
        u, z = (k - 1) * G.GO, k * G.RI
        out.append((f"under the stair's bottom rail, tread {k}", 6.0, (max(u - 1, G.U_FP), n0, z), (min(u + 12, G.U_NW), OUT, z + 14), 1, None, rail))
    out.append(("under the stair's bottom rail, at the ledge", 6.0, (G.UE, n0, G.FL), (G.U_NW, OUT, G.FL + 8), 1, None, rail))
    out.append(("between the stair's pickets", 4.375, (40, n0, 60), (50, OUT, 90), 1, rail, hand))
    out.append(("between the stair's pickets, at the newel", 4.375, (92, n0, 118), (G.U_NW, OUT, 156), 1, rail, hand))
    out.append(("ledge guard", 4.0, (G.U_NW, n0, G.FL), (G.U_LR, OUT, G.G_TOP - 1), 1, None, None))
    out.append(("loft guard", 4.0, (G.U_LR - 2.5, G.NG, G.FL), (G.U_LR + 2.5, G.NG + 37, G.G_TOP - 1), 0, None, None))
    out.append(("loft guard, at the clerestory wall", 4.0, (G.U_LR - 2.5, G.NG + 68, G.FL), (G.U_LR + 2.5, G.N_CLER, G.G_TOP - 1), 0, None, None))
    u = 6 * G.GO
    out.append(("open risers", 4.0, (u + 2, 6, 7 * G.RI), (u + G.TD + G.RT + 4, 14, 8 * G.RI - G.TT), 0, None, None))
    return out


def run(w):
    return ball(*w[2:])


def main():
    ws = windows()
    bad = 0
    with ProcessPoolExecutor(3) as ex:
        for w, d in zip(ws, ex.map(run, ws)):
            ok = d <= w[1] - MARGIN
            bad += not ok
            print(f"{'ok ' if ok else 'BAD'} {d:5.2f} in ball, limit {w[1]:g}: {w[0]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
