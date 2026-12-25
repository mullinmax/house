"""Finds a way round ducts and solid truss ends for the planned cables (used by make_wiring.py where its plain route clashes).

A* over a 3 in plan grid with five places a cable can run:
  T  in the floor truss space, on the bottom chords (or through the clerestory wall's studs),
  W  inside an interior wall, through the studs just under its 9 ft plates,
  K  on the attic side of a wall, just over the deck,
  L  low inside an interior wall, through the studs about 5 in up (the only way under a duct stack that fills its bay),
  V  over the drywall of a vaulted ceiling, in the gap its furring strips make.
Cables change level only inside a wall. Each end may step a little along its wall first, to miss a stack in its own bay.
"""
import heapq, math

CELL, HOP, TURN = 0.25, 3.0, 0.8


def samples(path):
    return [[u[k] + (v[k] - u[k]) * t / 10 for k in range(3)] for u, v in zip(path, path[1:]) for t in range(11)]


def route(a, b, off, env, runs=()):
    """a, b: [x, y, z] ends (a may be None). runs: this circuit's cables so far; the new one may tee off anywhere along them. off: the circuit's bundle offset. env: sp (Space), plane, z_t, z_cler, z_w, z_l, z_k, in_truss, wall,
    clerestory, attic, vault_z, size (x, y). Returns a list of points or None."""
    sp, (W, H) = env.sp, env.size
    def axis(vals, o, top):
        g = {round(k * CELL + o, 3) for k in range(1, int(top / CELL))}
        g = {v for v in g if all(abs(v - w) > 0.06 for w in vals)} | {round(v, 3) for v in vals}
        return sorted(v for v in g if -0.3 < v < top + 0.3)
    legs = [(p, q) for r in runs for p, q in zip(r, r[1:])]
    vx = {b[0]} | ({a[0]} if a else set()) | {p[0] for p, q in legs if abs(p[0] - q[0]) < 0.01}
    vy = {b[1]} | ({a[1]} if a else set()) | {p[1] for p, q in legs if abs(p[1] - q[1]) < 0.01}
    # The middle of every stud wall is a grid line too, spread a little by bundle slot, so cables in a wall stay between its drywall.
    vx |= {round((c[0] + c[1]) / 2 + off[0] * 0.3, 3) for c in env.cores if c[1] - c[0] < 0.6}
    vy |= {round((c[2] + c[3]) / 2 + off[1] * 0.3, 3) for c in env.cores if c[3] - c[2] < 0.6}
    vy |= {round(sum(env.cler_y) / 2 + d + off[1] * 0.3, 3) for d in (-0.1, 0.1)}         # both halves of the clerestory wall
    xs, ys = axis(vx, off[0], W), axis(vy, off[1], H)
    ys = [y for y in ys if env.cler_y[0] + env.skin < y < env.cler_y[1] - env.skin or not env.cler_y[0] - 0.02 < y < env.cler_y[1] + 0.02]      # not in that wall's drywall
    zmemo, wmemo, cmemo = {}, {}, {}

    def wall_at(i, j):
        if (i, j) not in wmemo:
            wmemo[i, j] = env.wall(xs[i], ys[j]) or env.clerestory(xs[i], ys[j])
        return wmemo[i, j]

    def rise(i, j, top):
        """A wall a cable can go up in: past the attic deck only where the wall goes on up beside a vaulted room."""
        x, y = xs[i], ys[j]
        if env.clerestory(x, y):
            return top < env.z_low_roof + 1.7
        return env.shell(x, y) or env.tall(x, y) or (wall_at(i, j) and top < env.z_t + 0.6)

    def height(i, j, l):
        """Height of a cable at that spot on level l, or None where it can't be."""
        key = (i, j, l)
        if key in zmemo:
            return zmemo[key]
        x, y, z = xs[i], ys[j], None
        cl = env.clerestory(x, y)
        if l == "T":
            z = env.z_cler if cl else env.z_t if env.in_truss(x, y) else None
        elif l == "W":
            z = env.z_w if env.wall(x, y) else None
        elif l == "L":
            z = env.z_l if env.wall(x, y) and not cl else None
        elif l == "K":
            z = env.z_k if env.wall(x, y) and env.attic(x, y) and not cl else None
        elif cl:                                 # in the clerestory wall: level with the low ceiling on its south side, the high one on its north side
            z = env.z_south(y) if y > (env.cler_y[0] + env.cler_y[1]) / 2 else env.vault_z(x, y)
        elif not env.in_truss(x, y) or env.loft(x, y) or env.tall(x, y):
            z = env.z_south(y) if y > (env.cler_y[0] + env.cler_y[1]) / 2 else env.vault_z(x, y)
        if z is not None:
            z = round(z + off[2], 3)
            if sp.duct_at([x, y, z], 0.03):
                z = None
        zmemo[key] = z
        return z

    def climb(i, j, z, z2):
        if (i, j, z, z2) not in cmemo:
            cmemo[i, j, z, z2] = rise(i, j, z2) and sound([xs[i], ys[j], z], z2) and not sp.clash([xs[i], ys[j], z], [xs[i], ys[j], z2], 0.01)
        return cmemo[i, j, z, z2]

    def sound(q, z):
        """The upright from q to height z stays inside its wall: no window or door in the way."""
        n = max(1, int(abs(z - q[2]) / 0.2))
        return not any(env.opening([q[0], q[1], q[2] + (z - q[2]) * t / n]) for t in range(1, n + 1))

    def ends(p):
        """Cells this end can start from: {(i, j, level): (cost, points from the end to the cell)}."""
        out = {}
        box = p[2] < 9.0
        reach = 0 if any(abs(p[2] - (z or 99)) < 0.1 for z in (env.z_t + off[2], env.z_cler + off[2])) else HOP
        edge = lambda x, y: x < 0.55 or y < 0.55 or x > W - 0.55 or y > H - 0.55
        if reach and edge(p[0], p[1]):
            reach = 5.0                                        # round a window
        if box and not (env.face(p[0], p[1]) or edge(p[0], p[1])):
            reach = 0
        i0, j0 = min(range(len(xs)), key=lambda i: abs(xs[i] - p[0])), min(range(len(ys)), key=lambda j: abs(ys[j] - p[1]))
        near = lambda vs, v, d: [k for k in range(len(vs)) if abs(vs[k] - v) <= d + 0.002]
        rows, cols = ({j0} | set(near(ys, p[1], 0.3) if reach else ())), ({i0} | set(near(xs, p[0], 0.3) if reach else ()))
        spots = {(i, j) for j in rows for i in [i0] + near(xs, p[0], reach)} | {(i, j) for i in cols for j in [j0] + near(ys, p[1], reach)}
        for i, j in sorted(spots):
            q = [xs[i], ys[j], p[2]]
            d, path = abs(q[0] - p[0]) + abs(q[1] - p[1]), [p, q]
            if d > 0.06:
                for c in ([p[0], q[1], p[2]], [q[0], p[1], p[2]]):          # step into the wall, then along it, or the other way round
                    path = [p, c, q]
                    if sp.clash(p, c) or sp.clash(c, q) or env.exposed(p, c, (p,)) or env.exposed(c, q, (p,)):
                        continue
                    if not box or all(math.dist(m, p) < 0.7 or env.wall(m[0], m[1]) or edge(m[0], m[1]) for m in samples(path)) and not (
                            env.blocked(p, c) or env.blocked(c, q)):
                        break
                else:
                    continue
            for l in "TWLKV":
                z = height(i, j, l)
                if z is None or not (abs(z - p[2]) < 1.5 or rise(i, j, max(z, p[2])) or edge(q[0], q[1])) or not sound(q, z) or env.exposed(q, [q[0], q[1], z], (p,)) or sp.clash(q, [q[0], q[1], z], 0.01):
                    continue
                out[(i, j, l)] = (d * 3 + abs(z - p[2]), path + [[q[0], q[1], z]])
        return out

    A, B = ends(a) if a else {}, ends(b)
    for p, q in legs:                                          # tee points, where a run passes a grid point on its level
        lo, hi = [min(p[k], q[k]) - 0.01 for k in range(3)], [max(p[k], q[k]) + 0.01 for k in range(3)]
        for i in [i for i, x in enumerate(xs) if lo[0] <= x <= hi[0]]:
            for j in [j for j, y in enumerate(ys) if lo[1] <= y <= hi[1]]:
                for l in "TWLKV":
                    z = height(i, j, l)
                    if z is not None and lo[2] <= z <= hi[2] and A.get((i, j, l), (1,))[0] > 0:
                        A[(i, j, l)] = (0.0, [[xs[i], ys[j], z]])
    if not A or not B:
        return None
    h = lambda i, j: max(0.0, abs(xs[i] - b[0]) + abs(ys[j] - b[1]) - HOP)
    heap, best, prev = [], {}, {}
    for (i, j, l), (c, _) in A.items():
        s = (i, j, l, 0)
        best[s] = c
        heapq.heappush(heap, (c + h(i, j), c, s))
    goal, gcost = None, 1e9
    while heap:
        f, c, s = heapq.heappop(heap)
        if f >= gcost:
            break
        if c > best[s] + 1e-9:
            continue
        i, j, l, dr = s
        if (i, j, l) in B and c + B[(i, j, l)][0] < gcost:
            goal, gcost = s, c + B[(i, j, l)][0]
        z = height(i, j, l)
        steps = []
        for di, dj, nd in ((1, 0, 1), (-1, 0, 1), (0, 1, 2), (0, -1, 2)):
            i2, j2 = i + di, j + dj
            if not (0 <= i2 < len(xs) and 0 <= j2 < len(ys)):
                continue
            z2 = height(i2, j2, l)
            if z2 is None or abs(z2 - z) > 0.35 or (di and l == "T" and sp.truss_between([xs[i], ys[j], z], [xs[i2], ys[j2], z2])):
                continue
            steps.append(((i2, j2, l, nd), (abs(xs[i2] - xs[i]) + abs(ys[j2] - ys[j])) * (1.15 if l in "WLK" else 1) + (TURN if dr and nd != dr else 0)))
        if wall_at(i, j):
            for l2 in "TWLKV":
                z2 = height(i, j, l2) if l2 != l else None
                if z2 is not None and climb(i, j, min(z, z2), max(z, z2)):
                    steps.append(((i, j, l2, 0), abs(z2 - z) + 0.5))
        for s2, dc in steps:
            c2 = c + dc
            if c2 < best.get(s2, 1e9) - 1e-9:
                best[s2], prev[s2] = c2, s
                heapq.heappush(heap, (c2 + h(s2[0], s2[1]), c2, s2))
    if goal is None:
        return None
    mid, s = [], goal
    while s is not None:
        mid.append([xs[s[0]], ys[s[1]], height(*s[:3])])
        first, s = s, prev.get(s)
    return A[first[:3]][1] + mid[::-1] + B[goal[:3]][1][::-1]
