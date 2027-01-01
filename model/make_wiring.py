#!/usr/bin/env python3
"""PLANNED electrical wiring: one cable path per branch circuit, from the breaker panel to every box on it.

Reads site/models/equipment.json (after make_equipment.py) and the circuit list in tools/electrical/circuits.py,
then writes the paths back into equipment.json under "wiring" and the Cat6 home runs under "ethernet" (their own keys, so make_house.py never cuts plate holes
for them) plus a garage subpanel item. The walkthrough shows them in the Wiring layer.

Everything here is a plan to walk through with the electrician, not as built (owner, 12/22/2026): field routes win.
How a path is drawn:
  - Wall boxes: straight up inside their wall to the ceiling plane, across, and down to the next box.
  - The ceiling plane is the attic floor truss space (9 ft 5 in) wherever there is one, and the furring strip space
    over the drywall on the vaulted ceilings (the owner: furring strips along the ceiling only, 12/22/2026).
  - Attic and loft boxes drop through the deck into the same truss space.
  - Kitchen loads on the four slab conduits follow the conduit, then run behind the base cabinets (14 in up).
  - The range hood comes up the back of the oven tower and south between the shelves behind a furred drywall strip
    (owner, 12/21/2026).
  - The clerestory wall is 2x6 studs up to the low roof and a SIP only above it (owner, 12/21/2026): cables enter it over
    the powder room or the loft, run along it through the studs and climb or drop in its bays.
  - Nothing shows in a room (owner, 12/25/2026): hidden() says where a cable may run (walls, floor trusses, the roof's depth,
    never a door or window), and clear() sends any path that leaves those places back to the router. Only the attic, the
    garage and the last few inches to a machine are open. tools/wire_visible.mjs looks for leaks from every room.
  - Boxes on the SIP outside walls need a vertical chase in the panel; whether Insulspan cut any is not known yet.
Boxes on one circuit are chained nearest first, each leg turning once in plan (whichever way keeps more of it
in the truss space).
"""
import json, math, os, runpy, sys, tomllib
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EQ = os.path.join(ROOT, "site", "models", "equipment.json")
CFG = tomllib.load(open(os.path.join(HERE, "config.toml"), "rb"))
E = json.load(open(EQ))
items = {i["id"]: i for i in E["items"]}
CIRC = runpy.run_path(os.path.join(ROOT, "tools", "electrical", "circuits.py"), init_globals={})   # its __main__ block does not run
CIRC["check"]()
C = CIRC["C"]

# ------------------------------------------------------------------ geometry
CEIL = CFG["ceilings"]["flat_height"]
FLAT = CFG["ceilings"]["flat_rooms"]
TRUSS = E["trusses"]["regions"] + E["trusses"]["loft_regions"]
_R = CFG["roof"]
_PN, _PS = _R["north_pitch"] / 12, _R["south_pitch"] / 12
_HD = CFG["house"]["depth_y"]
_HW = 43.083
YC = _R["clerestory_wall_y"]
YC2 = YC + CFG["house"]["ext_wall_thickness"]
YM = round((YC + YC2) / 2, 3)              # middle of the clerestory wall's studs
H_LOW = _R["south_wall_height"] + (_HD - YC2) * _PS    # where the low roof meets the clerestory wall
DECK = CEIL + (E["trusses"]["depth_in"] + E["trusses"]["deck_in"]) / 12
Z_TRUSS = 9.165                            # cables lie on the trusses' bottom chords, so they pass under the round ducts in the same bays
Z_CLER = 9.235                             # through the clerestory wall, just over the plates at 9 ft 2 in
Z_LOW = round(14 / 12, 3)                  # behind the kitchen base cabinets
FURR = -0.08                               # over a vaulted ceiling's drywall. Its furring strips are not drawn (the drywall sits right on the roof panels), so neither is their gap
Z_GARAGE = 8.74                            # stapled under the garage trusses' bottom chords (no ceiling there)
WALL_IN = 0.2                              # a wall box's cable runs this far behind the box face, inside the wall
GAR_X0 = CFG["garage"]["rect"][0]


def z_east(y):
    """The breezeway and garage roof, an inch or two over its liner."""
    z0, fall = HOUSE["meta"]["breeze_ceiling"]
    return round(z0 - fall * y + 0.12, 3)


def inside(rects, x, y):
    return any(a - 0.02 <= x <= c + 0.02 and b - 0.02 <= y <= d + 0.02 for a, b, c, d in rects)


def in_cler(x, y):
    """Inside the clerestory wall. It is a 2x6 stud wall up to the low roof and a SIP only above it (owner, 12/21/2026),
    so cables can cross it, climb in its bays and run along it through the studs."""
    return x < _HW and YC - 0.01 <= y <= YC2 + 0.01


def plane(x, y):
    """Height a cable runs at over plan point x, y."""
    if in_cler(x, y):
        return Z_CLER                                # bored through the studs, just over the 9 ft 0 1/2 in top plates
    if x > GAR_X0:
        return Z_GARAGE
    if x > _HW:
        return z_east(y)
    if any(a - 0.5 <= x <= c + 0.5 and b - 0.5 <= y <= d + 0.5 for a, b, c, d in TRUSS + FLAT) and not (YC2 - 0.6 < y < YC2 + 0.6 and inside(TRUSS, x, y - 1) is False):
        return Z_TRUSS
    c = _R["north_wall_height"] + y * _PN if y <= YC2 else _R["south_wall_height"] + (_HD - y) * _PS
    return round(c - FURR, 3)


FRONT = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}
CEILING_BUILDERS = {"can_light", "ceiling_fan", "smoke_alarm", "ceiling_outlet"}
in_ceiling = lambda it: it.get("builder") in CEILING_BUILDERS or (it.get("builder") == "light_box" and not it.get("wall"))


# Lights on the attic's sloped ceiling: up the nearest wall that reaches the roof, then along the roof to the light.
ATTIC_RISE = {"attic_light_1": [21.0, 22.637], "attic_light_2": [32.6, 22.637], "attic_light_3": [11.976, 27.3]}


def attic_tail(it):
    (x, y), roof = ATTIC_RISE[it["id"]], lambda v: CFG["roof"]["north_wall_height"] + v * CFG["roof"]["north_pitch"] / 12 + 0.12
    return [[x, y, Z_TRUSS], [x, y, round(roof(y), 3)], [x, it["at"][1], round(roof(it["at"][1]), 3)] if x > 12.5 else [it["at"][0], y, round(roof(y), 3)], [it["at"][0], it["at"][1], round(roof(it["at"][1]), 3)]]


def feed(it):
    """Where the cable reaches an item: [x, y, z]."""
    x, y, z = it["at"]
    if it["id"] in ATTIC_RISE:
        return ATTIC_RISE[it["id"]] + [Z_TRUSS]           # the foot of the wall it climbs; attic_tail() goes on up to the light
    b = it.get("builder", "")
    if it["id"].startswith("shade_clerestory"):
        return [x, round(YC + 0.12, 3), round(z + 0.2, 3)]  # inside the wall behind the shade's valance, over the window's head
    if it["id"] == "kitchen_undercab":
        return [x, round(YC2 - 0.15, 3), z]               # in the wall behind the upper cabinets, level with the light under them
    if in_ceiling(it) or it.get("layer") == "fans":
        return [x, y, round(z + 0.15, 3)]                 # into the ceiling box above the fixture
    if it.get("layer") in ("electrical", "lighting", "lowvolt", "ethernet") and it.get("facing") in FRONT and b not in ("breaker_panel", "ceiling_ap"):
        fx, fy = FRONT[it["facing"]]
        zc = z + (it["size"][1] / 24 if b in ("outlet", "switch_plate", "data_jack") else 0)
        wi = -0.1 if it.get("surface") else WALL_IN      # a surface box: its cable comes down the face of the post
        return [round(x - fx * wi, 3), round(y - fy * wi, 3), round(zc, 3)]
    # equipment: floor standing gets its connection about 18 in up, the rest at its own height
    if abs(z - DECK) < 0.3:
        return [x, y, round(z + 0.6, 3)]                  # equipment standing on the attic deck: into its side
    return [x, y, round(z + 1.5, 3) if z < 0.5 else z]


def outside_wall(p):
    x, y = p[0], p[1]
    return x < 0.75 or y < 0.75 or y > _HD - 0.75 or (_HW - 0.85 < x < _HW + 0.3)


# Ways from the attic and loft truss space into the great room (kitchen, dining, entry): through the clerestory wall where
# truss space touches it, over the powder room / pantry on the west and over the loft on the east. That wall is 2x6 studs
# up to the low roof (13 ft 10 in) and SIP only above it (owner, 12/21/2026). So a crossing is a hole into a stud bay just
# over the 9 ft top plates; the cable then goes down the bay to a box, or up it to the great room ceiling's furring strips.
CLER_N = YC - 0.35
PORTALS = [9.2, 40.0]
CLIMB = {}                                 # crossing x: the stud bay to climb instead, when a register fills the crossing's own bay


def south_of(p):
    return p[1] > YM


def on_top(p):
    """A clerestory shade: on the living room face, just under the high roof."""
    return p[0] < _HW and abs(p[1] - YC) < 0.1 and p[2] > 18


def leg(a, b, zfun):
    if on_top(a) and on_top(b):                                    # shade to shade along the top of the wall
        zr = round(_R["north_wall_height"] + YC * _PN - FURR - 0.08, 3)
        return simplify([list(a), [a[0], a[1], zr], [b[0], b[1], zr], list(b)])
    if zfun is plane and a[0] < _HW and b[0] < _HW and south_of(a) != south_of(b):
        n, s_ = (b, a) if south_of(a) else (a, b)
        if in_cler(n[0], n[1]) and in_cler(s_[0], s_[1]):          # boxes on both faces of the wall: along it, through the studs
            path = leg1(n, s_, zfun)
        else:
            px = min(PORTALS, key=lambda x: abs(n[0] - x) + abs(s_[0] - x))
            bay = [px, YM, Z_CLER]
            path = leg1(n, [px, CLER_N, Z_TRUSS], zfun) if not in_cler(n[0], n[1]) else [n, [n[0], YM, n[2]], [n[0], YM, Z_CLER]]
            path = path + [[path[-1][0], path[-1][1], Z_CLER], bay]
            if s_[1] < YC2 + 0.15:                                 # a box on the kitchen face: along the wall and down its bay
                path += [[s_[0], YM, Z_CLER], [s_[0], YM, s_[2]], s_]
            else:                                                  # up the bay to the ceiling, then across it
                zc = zfun(px, YC2 + 0.1)
                cx = CLIMB.get(px, px)
                path += [[cx, YM, Z_CLER], [cx, YM, zc]] + leg1([cx, YC2 + 0.1, zc], s_, zfun)
        path = simplify([list(p) for p in path])
        return path[::-1] if south_of(a) else path
    return leg1(a, b, zfun)


def leg1(a, b, zfun):
    """a, b are [x, y, z]. Up from a to the plane, one turn in plan, down to b."""
    def run(order):
        (x0, y0), (x1, y1) = a[:2], b[:2]
        corner = (x1, y0) if order == "xy" else (x0, y1)
        pts, flat = [], 0.0
        for (p, q) in (((x0, y0), corner), (corner, (x1, y1))):
            L = math.dist(p, q)
            n = max(1, int(L / 0.5))
            for k in range(n + 1):
                t = k / n
                x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
                zz = zfun(x, y)
                flat += (L / n) if zz == Z_TRUSS and k else 0
                pts.append([round(x, 3), round(y, 3), round(zz, 3)])
        return pts, flat
    A, fa = run("xy")
    B, fb = run("yx")
    pts = A if fa >= fb else B
    out = [list(a)]
    for p in pts:                                    # a jump in height (truss space to a vaulted ceiling) is a straight rise there
        if abs(out[-1][2] - p[2]) > 0.3:
            out.append([out[-1][0], out[-1][1], p[2]] if (out[-1][0], out[-1][1]) == (p[0], p[1]) else [p[0], p[1], out[-1][2]])
        out.append(p)
    out.append(list(b))
    return out


def simplify(pts):
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 1e-3:
            clean.append(p)
    out = [clean[0]]
    for i in range(1, len(clean) - 1):
        p, q, r = out[-1], clean[i], clean[i + 1]
        u = [q[k] - p[k] for k in range(3)]
        v = [r[k] - q[k] for k in range(3)]
        cr = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        if math.hypot(*cr) > 1e-6 or sum(u[k] * v[k] for k in range(3)) < 0:
            out.append(q)
    out.append(clean[-1])
    return out


HOUSE = json.load(open(os.path.join(ROOT, "site", "models", "house.json")))
OPENINGS = []                                        # plan boxes of every door and window: x0, x1, y0, y1, z0, z1
for r in HOUSE["records"]:
    if r["kind"] in ("door", "window"):
        bs = [q for q in r.get("parts", []) if q[0] == "b"]
        for op in r.get("ops", []):
            bs += [q for q in op.get("parts", []) if q[0] == "b"]
        if bs:
            OPENINGS.append((min(q[2] for q in bs), max(q[3] for q in bs), min(q[4] for q in bs), max(q[5] for q in bs), min(q[6] for q in bs), max(q[7] for q in bs)))
# the cased openings and the barn door opening in the clerestory wall have no door leaf in them, so they are not in the records above
OPENINGS += [(x0, x1, YC, YC2, 0.0, head) for x0, x1, head in CFG["clerestory"]["passages"]]
# recessed medicine cabinets fill their part of the wall too (owner, 12/31/2026)
MEDCABS = [(r["hole"][0] - 0.2, r["hole"][1] + 0.2, *r["hole"][2:]) for r in HOUSE["records"] if r.get("hole")]
OPENINGS += MEDCABS
ROOMS = {r["name"]: r["rect"] for r in HOUSE["meta"]["rooms"]}


STACKS = []                                          # plan boxes of the duct stacks inside walls: they fill their stud bay
for _d in E["ducts"]:
    for _a, _b in zip(_d["points"], _d["points"][1:]):
        if abs(_a[2] - _b[2]) > 1 and min(_a[2], _b[2]) < 8:
            _s = _d.get("size")
            _w = (max(_s) if isinstance(_s, (list, tuple)) else _s) / 24
            STACKS.append((_a[0] - _w, _a[0] + _w, _a[1] - 0.25, _a[1] + 0.25, min(_a[2], _b[2]), max(_a[2], _b[2])))


def blocked(p, q, boxes=None):
    """True when a level run from p to q passes through a door or window opening (with a little margin)."""
    x0, x1, y0, y1, z = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1]), p[2]
    return any(x0 <= b[1] + 0.1 and x1 >= b[0] - 0.1 and y0 <= b[3] + 0.1 and y1 >= b[2] - 0.1 and b[4] - 0.2 <= z <= b[5] + 0.2 for b in (OPENINGS + STACKS if boxes is None else boxes))


Z_STUD = 1.5                                         # bored through the studs about 18 in up, between boxes in one room


def wall_line(it):
    f = it.get("facing")
    return ("x", feed(it)[0]) if f in (90, 270) else ("y", feed(it)[1])


def stud_leg(da, db):
    """A run through the studs between two low wall boxes in one room, or None if a door, window, duct stack or SIP wall is in the way."""
    A, B = items[da], items[db]
    if A.get("room") != B.get("room") or A.get("room") not in ROOMS:
        return None
    if math.dist(feed(A)[:2], feed(B)[:2]) < 0.15 and A.get("facing") == B.get("facing"):
        return [feed(A), feed(B)]                            # one right above the other in the same bay
    for it in (A, B):
        if it.get("facing") not in FRONT or it.get("builder") in CEILING_BUILDERS or it["at"][2] > 4.5 or outside_wall(feed(it)):
            return None
    a, b = feed(A), feed(B)
    la, lb = wall_line(A), wall_line(B)
    if la[0] == lb[0]:
        if abs(la[1] - lb[1]) > 0.15:
            return None                                  # facing walls across the room
        corners = []
    else:
        cx = la[1] if la[0] == "x" else lb[1]
        cy = la[1] if la[0] == "y" else lb[1]
        corners = [[cx, cy, Z_STUD]]
        r = ROOMS[A["room"]]
        if not (r[0] - 0.6 <= cx <= r[2] + 0.6 and r[1] - 0.6 <= cy <= r[3] + 0.6):
            return None
    # straight across at the lower box's height; only when a window or the like is in the way there, low through the studs
    if blocked(a[:2] + [min(a[2], b[2])], b[:2] + [min(a[2], b[2])], MEDCABS):
        return None                                      # sconces either side of a medicine cabinet: each drops from above instead
    for z in (min(a[2], b[2]), Z_STUD):
        path = [a, [a[0], a[1], z]] + [[p[0], p[1], z] for p in corners] + [[b[0], b[1], z], b]
        if not any(blocked(p, q) or outside_wall(p) or outside_wall(q) for p, q in zip(path[1:-2], path[2:-1])):
            return path
    return None


def length(pts):
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


# ------------------------------------------------------------------ round the ducts
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
from wire_clash import Space
from wire_router import route
SPACE = Space(E)
IWALLS = [w["rect"] for w in HOUSE["meta"]["framing"]["walls"]]        # drywall face to drywall face
for _it in E["items"]:                               # the short wall over a door, where a closet light hangs: a cable drops into it from the attic
    if _it["builder"] == "closet_light":
        _x, _y = _it["at"][:2]
        IWALLS.append({0: (_x - 0.3, _x + 0.3, _y, _y + 0.396), 270: (_x, _x + 0.396, _y - 0.3, _y + 0.3)}[_it["facing"]])
CORES = [(a + 0.095 * (b - a < 0.7), b - 0.095 * (b - a < 0.7), c + 0.095 * (d - c < 0.7), d - 0.095 * (d - c < 0.7)) for a, b, c, d in IWALLS]


# Walls that go on up past the 9 ft ceilings to the roof (plan boxes): the bedroom wing's south wall, the master bedroom's west and
# south walls, the wall between the living room and loft and the attic, and the front hall's west wall.
TALL = [(0.5, 31.5, 10.61, 11.0), (30.25, 30.54, 10.9, 15.1), (30.25, 42.55, 14.98, 15.54), (11.6, 42.55, 22.36, 22.92), (11.61, 12.17, 22.87, 34.62)]
SKIN = 0.06                                          # a cable's middle stays this far inside a wall's drywall face


def in_tall(x, y):
    return any(a + SKIN <= x <= b - SKIN and c + SKIN <= y <= d - SKIN for a, b, c, d in TALL)


def in_shell(x, y):
    """Inside a SIP outside wall of the house."""
    return -0.01 <= x <= _HW and -0.01 <= y <= _HD and (x < 0.54 - SKIN or y < 0.54 - SKIN or x > _HW - 0.54 + SKIN or y > _HD - 0.54 + SKIN)


def in_opening(p):
    """In a door or window: anywhere between its trims, so a cable never crosses the glass or a pocket."""
    return any(b[0] < p[0] < b[1] and b[2] < p[1] < b[3] and b[4] - 0.05 < p[2] < b[5] + 0.02 for b in OPENINGS)


def hidden(p):
    """Inside a wall, the floor trusses, a ceiling or a roof, where a cable belongs and nobody sees it."""
    x, y, z = p
    if x > _HW:
        return x > GAR_X0 or z > z_east(y) - 0.1              # the garage has no inside finish
    if in_opening(p):
        return False
    if CEIL < z < DECK and in_bay(x, y):
        return True
    if in_shell(x, y) or in_tall(x, y) or (in_core(x, y) and z < DECK):
        return True
    if in_cler(x, y):
        if not YC + SKIN <= y <= YC2 - SKIN:
            return False
        return z < H_LOW + 1.7 or z > _R["north_wall_height"] + YC * _PN - 0.75      # not up through the SIP between the clerestory windows
    return -0.06 < z - _vault(x, y) < 0.8                     # in the roof's depth


def in_bay(x, y):
    """In the floor trusses' depth, and not a hair over the edge into a room open to the roof."""
    by_core = any(in_core(x + dx, y + dy) for dx, dy in ((0, 0), (0.06, 0), (-0.06, 0), (0, 0.06), (0, -0.06)))     # the sliver between a wall's studs and the ceiling's edge
    return _truss(x, y) and (inside(TRUSS + FLAT, x, y) or by_core or in_tall(x, y) or x < 0.6 or x > _HW - 0.6)


def in_core(x, y):
    """Between the drywall sheets of an interior wall, clear of both faces."""
    return any(a - 0.001 <= x <= b + 0.001 and c - 0.001 <= y <= d + 0.001 for a, b, c, d in CORES)


def _truss(x, y):
    if x > _HW or y > YC or in_cler(x, y):
        return False
    if x < 0.55 or x > _HW - 0.55:
        return any(b <= y <= d and (a < 1 if x < 1 else c > _HW - 1) for a, b, c, d in TRUSS + FLAT)
    # right at a wall between two truss areas counts; the far side of a wall that ends the trusses does not
    near = lambda m: any(a - m <= x <= c + m and b - m <= y <= d + m for a, b, c, d in TRUSS + FLAT)
    return near(0.12) or (near(0.5) and in_core(x, y))


def _vault(x, y):
    return (_R["north_wall_height"] + y * _PN if y <= YC2 else _R["south_wall_height"] + (_HD - y) * _PS) - FURR


ROUTER = SimpleNamespace(cler_y=(YC, YC2), skin=SKIN, sp=SPACE, size=(_HW, _HD), z_t=Z_TRUSS, z_cler=Z_CLER, z_w=8.7, z_l=0.45, z_k=DECK + 0.3, in_truss=in_bay, clerestory=lambda x, y: in_cler(x, y) and YC + SKIN <= y <= YC2 - SKIN,
    wall=in_core, cores=CORES, blocked=lambda p, q: blocked(p, q, OPENINGS),
    face=lambda x, y: any(a - 0.65 <= x <= b + 0.65 and c - 0.65 <= y <= d + 0.65 for a, b, c, d in IWALLS),
    attic=lambda x, y: inside([(a - 0.3, b - 0.3, c + 0.3, d + 0.3) for a, b, c, d in TRUSS], x, y), vault_z=_vault,
    vaulted_beside=lambda x, y: any(not _truss(x + dx, y + dy) for dx, dy in ((0.9, 0), (-0.9, 0), (0, 0.9), (0, -0.9))),
    tall=in_tall, shell=in_shell, opening=in_opening, exposed=lambda u, v, ends: shows(u, v, ends), z_low_roof=H_LOW, z_south=lambda y: _R["south_wall_height"] + (_HD - y) * _PS - FURR,
    loft=lambda x, y: inside(E["trusses"]["loft_regions"], x, y))


def bundled(p, off):
    """A point moved to its circuit's slot in the bundle. Along a wall it keeps the full spread; across one, or beside a door, there is room for a quarter of it."""
    x, y = p[0], p[1]
    if x > GAR_X0:
        return [x + off[0] * 0.5, y + off[1] * 0.5, p[2] + off[2]]
    wall = lambda u, v: in_shell(u, v) or in_core(u, v) or in_tall(u, v) or (in_cler(u, v) and YC + SKIN <= v <= YC2 - SKIN)
    door = lambda u, v: any(b[0] < u < b[1] and b[2] < v < b[3] for b in OPENINGS)
    fx, fy = (0.25 if wall(x, y) and (not wall(u, v) or door(u, v) and not door(x, y)) else 1.0 for u, v in ((x + off[0], y), (x, y + off[1])))
    return [x + off[0] * fx, y + off[1] * fy, p[2] + off[2]]


UNROUTED, MOVED = [], set()                          # MOVED: circuits with a box so close to a duct that its cable stops beside it


def on_run(p, runs):
    """Distance along the first run that passes through p, as (run, ft), or None."""
    for r, run in enumerate(runs):
        far = 0.0
        for u, v in zip(run, run[1:]):
            L = math.dist(u, v)
            if L > 1e-6 and math.dist(u, p) + math.dist(p, v) < L + 0.002:
                return r, far + math.dist(u, p)
            far += L
    return None


def beside(p, cid):
    """The end itself, or the nearest clear spot within 8 in along the wall or ceiling when a duct sits right on it."""
    if not SPACE.duct_at(p, 0.03):
        return p
    along = [(1, 0), (0, 1)] if p[2] > 9 else [(b - a > d - c, b - a <= d - c) for a, b, c, d in IWALLS if a - 0.25 <= p[0] <= b + 0.25 and c - 0.25 <= p[1] <= d + 0.25][:1]
    for k in range(1, 15):
        for dx, dy in [(s * k * u, s * k * v) for u, v in along for s in (1, -1)]:
            q = [p[0] + dx * 0.05, p[1] + dy * 0.05, p[2]]
            if not SPACE.duct_at(q, 0.03) and (p[2] > 9 or ROUTER.face(q[0], q[1])):
                MOVED.add(cid)
                return q
    return p


def shows(u, v, ends=()):
    """True where the step from u to v leaves the walls, floors and ceilings, more than END away from the path's ends."""
    n = max(1, int(math.dist(u, v) / 0.1))
    at = [[u[k] + (v[k] - u[k]) * t / n for k in range(3)] for t in range(n + 1)]
    return any(not hidden(p) and all(math.dist(p, e) > END for e in ends) for p in at)


END = 0.7                                            # ft of cable that may show where it comes out of a wall or ceiling to its box or machine


def exposed(q):
    """Index of the first step of a cable path that leaves the walls, floors and ceilings, not counting its last bit at each end."""
    return next((k for k, (u, v) in enumerate(zip(q, q[1:])) if shows(u, v, (q[0], q[-1]))), None)


def clear(paths, off, cid):
    """Any path that runs through a duct or a solid truss end is routed again to the same box, from its old start or from
    the nearest point on the circuit's cables so far. paths[0] is the way from the panel (or rack); it keeps the part before the
    clash and loses any tail nothing tees off."""
    def bad(q):
        return next((k for k, (u, v) in enumerate(zip(q, q[1:])) if SPACE.clash(u, v) or cid not in SLAB and shows(u, v, (q[0], q[-1]))), None)
    if all(bad(q) is None for q in paths):
        return paths
    k, out = bad(paths[0]), []
    if k is not None and len(paths) > 1:
        u, v = paths[0][k], paths[0][k + 1]
        n = max(1, int(math.dist(u, v) / 0.1))
        at = lambda t: [u[i] + (v[i] - u[i]) * t / n for i in range(3)]
        t = next((t for t in range(1, n + 1) if SPACE.clash(at(t - 1), at(t), 0.05) or not hidden(at(t))), n)
        out.append(paths[0][:k + 1] + ([at(t - 2)] if t > 2 else []))
    for q in paths[len(out):]:
        joined = not out or on_run(q[0], out)
        if bad(q) is None and joined:
            out.append(q)
            continue
        if q[-1][0] < _HW + 0.4:
            new = route(q[0] if joined else None, beside(q[-1], cid), off, ROUTER, out)
        else:                                                  # breezeway: out through the east wall on the clerestory line, past the solid truss ends
            y = 35.0 + off[1] * 0.3
            new = route(q[0] if joined else None, [_HW - 0.2, y, Z_CLER + off[2]], off, ROUTER, out)
            up = lambda v: z_east(v) + off[2]
            new = new and new + [[_HW - 0.2, y, up(y)], [q[-1][0], y, up(y)], [q[-1][0], q[-1][1], up(q[-1][1])], q[-1]]
        if not new:
            UNROUTED.append((cid, [round(v, 1) for v in q[0]], [round(v, 1) for v in q[-1]]))
        out.append(simplify(new) if new else q)
    if len(out) > 1:                                           # trim the unused end of the first run
        used = max((far for r, far in (on_run(q[0], out[:1]) or (0, 0) for q in out[1:])), default=0)
        cut, far = [out[0][0]], 0.0
        for u, v in zip(out[0], out[0][1:]):
            L = math.dist(u, v)
            if far + L >= used - 0.002:
                t = min(1.0, (used - far) / L) if L else 1.0
                cut.append([u[i] + (v[i] - u[i]) * t for i in range(3)])
                break
            cut.append(v)
            far += L
        if used:
            out[0] = cut
    return out


# ------------------------------------------------------------------ start points
PNL = items["breaker_panel"]
PNL_WALL_Y = 15.262
PNL_TOP = 72 / 12
PNL_BOT = PNL["at"][2]
conduit = {r["id"]: r["points"] for r in E["runs"] if r["id"].startswith("panel_conduit_")}
SLAB = {"K1": 1, "K2": 2, "K3": 4, "K5": 3, "K6": 4, "K7": 4}      # 240 V alone in its conduit; the 120 V kitchen circuits share the sink's (owner, 12/28/2026)

GSP = dict(id="garage_subpanel", name="Garage subpanel", category="Electrical", system="electrical.power", room="Garage", layer="electrical",
           builder="breaker_panel", size=[14.25, 28.0, 0.9], at=[round(GAR_X0 + 0.55, 3), 33.0, 3.5], facing=90,
           info=dict(model="100 A subpanel, surface on the garage west wall (PLANNED, ASSUMED size and spot)",
                     specs=[["Fed by", "G0, 100 A two pole in the house panel, through the breezeway roof"],
                            ["Feeds", "EV charger (60 A), garage outlets and lights, door openers"],
                            ["Off grid", "The owner plans the battery and inverter for the whole house in the garage (12/22/2026). Leave wall space here and run a spare large conduit to the house panel"]],
                     notes=["PLANNED for the electrician walkthrough, not as built."]))
E["items"] = [i for i in E["items"] if i["id"] != "garage_subpanel"] + [GSP]
items["garage_subpanel"] = GSP

MAT = {"14 AWG": ("nm14", 0.42, "14/2 NM-B (white sheath)"), "12 AWG": ("nm12", 0.48, "12/2 NM-B (yellow sheath)"),
       "10 AWG": ("nm10", 0.55, "10/2 or 10/3 NM-B (orange sheath)"), "8 AWG": ("nm8", 0.7, "8/3 NM-B (black sheath)"),
       "6 AWG": ("nm8", 0.8, "6/3 NM-B (black sheath)"), "2 AWG Al SER (ASSUMED)": ("ser", 1.2, "2-2-2-4 aluminum SER (ASSUMED)")}


# ------------------------------------------------------------------ trunks
# Home runs share trunks, the way an electrician bundles them (owner, 12/22/2026: bundle parallel runs, use the structure):
#   riser   up out of the panel into the truss bay over it,
#   trunk   east and west along the bottom chords at y 18.55, through the open webs. That line is south of every solid
#           truss end (they stop by y 17.5), like the service feed and the study's cable conduit beside it,
#   branch  north or south inside one truss bay (parallel to the trusses, nothing to cross) to the wall where the
#           cable leaves the truss space.
# Past the branch each circuit hops room to room through the ceiling and wires each room's boxes in order around
# its walls.
TRUNK_Y = 18.55
G0X = E["trusses"]["grid_x0"]
BAYS = [round(G0X + (k + 0.5) * 16 / 12, 3) for k in range(32)]
PNL_BAY = min(BAYS, key=lambda b: abs(b - PNL["at"][0]))
PORTALS[:] = [min(BAYS, key=lambda b: abs(b - x)) for x in PORTALS]


def y_span(x):
    """North and south limits of the truss space along a bay."""
    if x > 31.1:
        return 15.75, 34.3
    if 12.1 < x < 31.1:
        return 11.3, 22.4
    return 11.3, 34.3


WALL_B_Y = 22.637                                    # wall B, between the west bedroom and the utility room
Z_WALL_B = 8.7                                       # in its studs, under the 9 ft plates


def trunk(target, start=None, ty0=None, off=0.0):
    """Start point (the panel, or the rack for ethernet) to the branch end nearest the target point."""
    ty0 = ty0 or TRUNK_Y
    tx, ty = target[0], target[1]
    if tx > _HW:                                     # porch and garage loads leave through the east wall over the loft
        tx, ty = 41.9, 30.0
    if ty > YM:                                      # great room: branch to the nearer clerestory crossing
        tx = min(PORTALS, key=lambda x: abs(x - target[0]))
        ty = 34.3
    bx = min(BAYS, key=lambda b: abs(b - tx))
    lo, hi = y_span(bx)
    by = min(max(ty, lo), hi)
    if start is None:
        top = [PNL["at"][0], PNL_WALL_Y, PNL_TOP]
        pts = [top, [top[0], PNL_WALL_Y, Z_TRUSS], [PNL_BAY, PNL_WALL_Y, Z_TRUSS], [PNL_BAY, ty0, Z_TRUSS]]
    else:
        pts = [start, [start[0], start[1], Z_TRUSS], [start[0], ty0, Z_TRUSS]]
    if tx < 8.6 and ty < YC - 0.5:
        # The 10 in return at x 8 and the supply main at x 2.7 fill the truss depth, so nothing passes under or over them:
        # cables for the west side drop into wall B's studs, go under both and come back up in their own bay.
        if bx in (BAYS[1], BAYS[5]):                 # those two bays hold the ducts themselves
            bx = BAYS[0] if bx == BAYS[1] else BAYS[4]
        pts += [[BAYS[6], ty0, Z_TRUSS]]
        x9 = pts[-1][0]
        pts += [[x9, WALL_B_Y, Z_TRUSS], [x9, WALL_B_Y, Z_WALL_B], [bx, WALL_B_Y, Z_WALL_B], [bx, WALL_B_Y, Z_TRUSS], [bx, by, Z_TRUSS]]
    else:
        pts += [[bx + off, pts[-1][1], Z_TRUSS], [bx + off, by, Z_TRUSS]]
    return simplify(pts)


WEST_LOW, SOUTH_LOW = 0.34, _HD - 0.34               # the kitchen's low wiring line: in the outside walls behind the base cabinets


def low(x, y):
    return Z_LOW


def low_leg(a, b):
    """Kitchen: from a to the wall behind the base cabinets, along it and out to b, so nothing crosses a drawer or a machine."""
    near_w = lambda p: p[0] - WEST_LOW < SOUTH_LOW - p[1]
    wall = lambda p: [WEST_LOW, p[1], Z_LOW] if near_w(p) else [p[0], SOUTH_LOW, Z_LOW]
    turn = [[WEST_LOW, SOUTH_LOW, Z_LOW]] if near_w(a) != near_w(b) else []
    return simplify([a, [a[0], a[1], Z_LOW], wall(a)] + turn + [wall(b), [b[0], b[1], Z_LOW], b])


def under_girder(q):
    """Garage: a drop on the south wall passes under the girder that carries the trusses."""
    out = [q[0]]
    for u, v in zip(q, q[1:]):
        if v[0] > GAR_X0 and v[1] > 42.05 and out[-1][2] - v[2] > 0.5:
            while len(out) > 1 and out[-1][1] > 41.95:
                out.pop()                                     # it came down the bay: stop short of the girder
            out += [[v[0], 41.95, u[2]], [v[0], 41.95, 8.0], [v[0], v[1], 8.0]]
        out.append(v)
    return out


def est(p, q, zfun):
    """Quick cable length estimate for a ceiling (or behind the cabinet) leg, used to pick the tree."""
    if on_top(p) and on_top(q):
        return abs(p[0] - q[0]) + 1
    if (on_top(p) and in_cler(q[0], q[1])) or (on_top(q) and in_cler(p[0], p[1])):
        return 60 + abs(p[0] - q[0])                  # from the shades down to the studs is all SIP
    if zfun is plane and p[0] < _HW and q[0] < _HW and south_of(p) != south_of(q):
        px = min(PORTALS, key=lambda x: abs(p[0] - x) + abs(q[0] - x))
        h = abs(p[0] - px) + abs(q[0] - px) + abs(p[1] - q[1])
    else:
        h = abs(p[0] - q[0]) + abs(p[1] - q[1])
    zp, zq = zfun(p[0], p[1]), zfun(q[0], q[1])
    if zfun is plane and in_cler(p[0], p[1]) != in_cler(q[0], q[1]):
        w = p if in_cler(p[0], p[1]) else q
        o = q if w is p else p
        side = YC2 + 0.6 if south_of(o) else YC - 0.6
        up = min(plane(w[0], side), plane(o[0], side) if plane(o[0], o[1]) == Z_TRUSS else 99)      # the ceiling beside the wall where the cable meets it
        h += abs(up - Z_TRUSS) * (1 if south_of(o) else 2)            # climbing out to a vaulted ceiling; to the high one it is a chase through the SIP, so avoid it
    return h + abs(zp - p[2]) + abs(zq - q[2])


def tree(root, devs, zfun):
    """Shortest cable tree (Prim) from the root point over every box: a box may feed two or three others, as real
    wiring does, so nothing doubles back. Low boxes in one room link through the studs when no door or window is in the way."""
    pt = {d: feed(items[d]) for d in devs}
    def cost(u, v):
        if u is not None:
            sl = stud_leg(u, v)
            if sl:
                return length(sl) * 0.9, sl
        a = root if u is None else pt[u]
        return est(a, pt[v], zfun), None
    best = {d: cost(None, d) + (None,) for d in devs}          # (cost, stud path, parent)
    paths, order = [], []
    while best:
        d = min(best, key=lambda k: best[k][0])
        c, sl, par = best.pop(d)
        a = root if par is None else pt[par]
        paths.append(sl or (low_leg if zfun is low and pt[d][1] > 46.5 or zfun is low and pt[d][0] < 1 else lambda p, q: leg(p, q, zfun))(a, pt[d]))
        order.append(d)
        for o in best:
            c2, sl2 = cost(d, o)
            if c2 < best[o][0]:
                best[o] = (c2, sl2, d)
    return paths, order


def home(devs):
    """Trunk to the branch end nearest the cheapest box, then the tree from there."""
    entry = min(devs, key=lambda d: length(trunk(feed(items[d]))) + est(trunk(feed(items[d]))[-1], feed(items[d]), plane))
    tr = trunk(feed(items[entry]))
    paths, order = tree(tr[-1], devs, plane)
    return [tr] + paths, order


wiring, totals = [], {}
for k_c, ci in enumerate(C):
    cid, devs = ci["id"], [d for d in ci["devices"] if d in items]
    if not devs and cid in ("M3", "M4"):
        devs = ["heat_pump"]                                   # the strip heater sits in the heat pump's supply
    notes = ["PLANNED route for the walkthrough with the electrician (owner, 12/22/2026). Field routes win; check every box once rough in is done."]
    if cid == "G0":
        top = [PNL["at"][0] + 0.25, PNL_WALL_Y, PNL_TOP]
        y = 33.0                                               # in the loft's east wall, south of its window, and in the breezeway roof
        pts = [top, [top[0], top[1], Z_TRUSS], [top[0], 21.6, Z_TRUSS], [41.0, 21.6, Z_TRUSS], [41.0, y, Z_TRUSS], [_HW - 0.25, y, Z_TRUSS],
               [_HW - 0.25, y, z_east(y) + 0.3], [GAR_X0 + 0.4, y, z_east(y) + 0.3], [GAR_X0 + 0.4, y, 3.5 + 28 / 12]]
        order = ["garage_subpanel"]
        paths = [pts]
        notes.append("Up from the panel into the truss space, east over the master closet, south into the loft floor trusses, up inside the east wall "
                     "and out into the breezeway roof (about 11 ft 3 in, inside its 16 in depth, ASSUMED) and along it to the garage, down to the subpanel. "
                     "Run it in a 2 in conduit with a spare beside it for the future whole house inverter feeder.")
    elif cid in ("GA", "GB", "GC", "GD"):
        g = GSP["at"]
        paths, order = tree([g[0] + 0.15, g[1], g[2] + 28 / 12], devs, plane)
        paths = [under_girder(q) for q in paths]
    elif cid in SLAB:
        cp = conduit[f"panel_conduit_{SLAB[cid]}"]
        pts = [list(p) for p in reversed(cp)]                        # panel bottom, under the slab, up at the stub
        stub = pts[-1]
        if cid == "K5":                                    # the island: along the back of the drinks fridge, never through it
            bx, by, ry = 11.6, items["beverage"]["at"][1], 46.06       # behind it, its middle, and past its south side
            back = lambda y: [bx, y, Z_LOW]
            e, w = feed(items["elec_outlet_10"]), feed(items["elec_outlet_11"])
            order = ["beverage", "elec_outlet_10", "elec_outlet_11"]
            more = [[stub, [stub[0], stub[1], Z_LOW], back(stub[1]), back(by), [items["beverage"]["at"][0], by, Z_LOW]],
                    [back(by), back(ry), [e[0], ry, Z_LOW], [e[0], ry, e[2]], e],
                    [stub, [stub[0], stub[1], Z_LOW], [w[0], stub[1], Z_LOW], [w[0], w[1], Z_LOW], w]]
        else:
            more, order = tree(stub, devs, low)
        paths = [pts] + more
        notes.append(f"Shares slab conduit {SLAB[cid]} (already in the slab) as individual THWN wires, not jacketed cable (the conduit counts as a wet place, and jacketed cables would not fit two to a 1 in conduit), to a box in the cabinet, then cable behind the base cabinets.")
    else:
        paths, order = home([d for d in devs if d != "hood_insert"])
    if cid == "A1":                                                # the wall it climbs starts a foot from the panel: straight there, not round by the trunk line
        f, s = feed(items["server_rack_outlet"]), paths[0][0]
        paths = [[s, [s[0], s[1], Z_TRUSS], [s[0], f[1], Z_TRUSS], [f[0], f[1], Z_TRUSS], f]]
    if "elec_outlet_40" in devs:                                   # west bedroom north wall: straight down its own bay from above, not sideways through the studs under the return stacks
        f = feed(items["elec_outlet_40"])
        k = next(k for k, q in enumerate(paths) if math.dist(q[-1], f) < 0.01)
        paths[k] = [paths[0][-1], [f[0], paths[0][-1][1], Z_TRUSS], [f[0], f[1], Z_TRUSS], f]
    paths += [attic_tail(items[d]) for d in devs if d in ATTIC_RISE]
    paths = [simplify(q) for q in paths]
    # Every circuit leaves the panel top and climbs the same bay, so the cables would sit exactly on top of each other and
    # flicker. Spread them about an inch apart, the way a bundle really fans out (drawing only, under 1 1/2 in).
    # Each circuit keeps one slot in the bundle: a different offset across an east west run (oy), across a north south run
    # (ox) and in height (oz), so the cables lie side by side in the trunks instead of on top of each other.
    ox, oy, oz = ((k_c % 13) - 6) * 0.035, (((k_c * 5) % 13) - 6) * 0.035, ((k_c // 13) - 1) * 0.03
    ox, oz = ox + {"K10": 0.006, "X1": 0.006}.get(cid, 0), oz + {"P1": 0.003}.get(cid, 0)      # a hair off a stud face and another cable, so nothing flickers
    if cid == "K5":
        ox = oy = 0.0                                          # alone in its conduit, and an inch or two is all it has beside the drinks fridge
    paths = [[bundled(p, (ox, oy, oz)) for p in q] for q in paths]
    if cid not in ("GA", "GB", "GC", "GD"):
        paths[0][0][2] += (k_c % 5) * 0.006                    # cut to slightly different lengths in the panel, so their ends don't sit on one plane
    paths = clear(paths, (ox, oy, oz), cid)
    if "hood_insert" in devs:
        # The hood hangs on the kitchen lights (owner, 12/28/2026): from the switch box beside the hood up inside the wall, then south
        # between the shelves behind the furred drywall and into the power pack beside its duct. It has to fit behind the drywall, so no bundle offset.
        hood, sw = items["hood_insert"]["at"], bundled(feed(items["elec_switch_24"]), (ox, oy, oz))
        y1, z = hood[1] - 0.8, 6.55                            # the power pack's north end; between the shelves (5.69 to 7.15)
        paths.append([sw, [sw[0], sw[1], z], [0.535, sw[1], z], [0.535, y1, z], [0.8, y1, z], [0.8, y1, round(hood[2] + 0.8, 3)]])
        order = order + ["hood_insert"]
        notes.append("Range hood (owner, 12/28/2026): fed from the kitchen lights' switch box beside it, up the wall and south between the lower and upper shelf, where the drywall stops about 3/4 in off its "
                     "normal face so a thin furring strip hides the cable. 4 A, wired in directly: a hood on a cord and plug needs a circuit of its own (NEC 422.16).")
    crossings = {round(p[0], 1) for pts in paths for p in pts for q in pts if cid not in SLAB and abs(p[0] - q[0]) < 0.01 and p[1] <= CLER_N + 0.3 and YC < q[1] < YC2 and 9 < q[2] < 10}
    if crossings:
        notes.append("Passes from the attic truss space into the clerestory wall just over its 9 ft top plates. That wall is 2x6 studs up to the low roof (owner, 12/21/2026), "
                     "so this is a hole into an open stud bay, not a cut through a SIP. What closes the truss ends there (rim board or blocking) is not known yet.")
    sip = [d for d in order if H_LOW < items[d]["at"][2] < 18 and YC - 0.1 < items[d]["at"][1] < YC2 + 0.1 and items[d]["at"][0] < _HW]
    if sip:
        notes.append(f"{len(sip)} device(s) on the clerestory wall sit above the low roof (13 ft 10 in), where that wall is a SIP: come up the stud bay below, then a short chase or the back of the trim.")
    ext = [items[d]["name"] for d in order if outside_wall(feed(items[d])) and not in_ceiling(items[d])]
    if ext:
        notes.append(f"{len(ext)} box(es) on a SIP outside wall need a vertical chase in the panel (not known yet whether Insulspan cut any; the owner checks 12/22/2026).")
    if any(items[d]["builder"] == "switch_plate" for d in devs):
        notes.append(f"Every switch on it: a deep box with a neutral, and {'14' if ci['amps'] == 15 else '12'}/3 cable between switches that share lights.")
    if any(items[d]["builder"] == "ceiling_fan" for d in devs):
        notes.append("The ceiling fan gets unswitched power (Bond radio control): no dimmer or wall switch in its feed.")
    if cid in MOVED:
        notes.append("One box on this circuit sits right against a duct (in the wall or over the ceiling), so its cable stops just beside the duct. Expect to shift that box or light a few inches.")
    L = sum(length(q) for q in paths) * 1.15 + 3                                    # slack, loops at boxes and the panel
    m, dia, cable = MAT[ci["wire"]]
    totals[cable] = totals.get(cable, 0) + L
    wiring.append(dict(id=f"wire_{cid}", name=f"Circuit {cid}: {ci['name']}", category="Wiring (planned)", system="electrical.wiring", layer="wiring",
        mat=m, dia=dia, points=[[round(v, 3) for v in p] for p in paths[0]], paths=[[[round(v, 3) for v in p] for p in q] for q in paths], circuit=cid, devices=devs, title=ci["name"], amps=ci["amps"], poles=ci["poles"], protection=ci["protection"], panel=ci["panel"], spaces=ci["spaces"],
        info=dict(model=f"{cable if cid not in SLAB else ci['wire'] + ' THWN wires in the slab conduit, then cable'}, {ci['amps']} A {'two pole' if ci['poles'] == 2 else 'single pole'} breaker" + (f", {ci['protection']}" if ci["protection"] != "-" else ""),
            specs=[["Breaker", f"{cid}, {ci['amps']} A, {'240 V' if ci['poles'] == 2 else '120 V'}"], ["Where", f"{CIRC['PANELS'][ci['panel']]['name']}, space {' and '.join(map(str, ci['spaces']))} (ASSUMED)"], ["Wire", ci["wire"] + " copper" if "Al" not in ci["wire"] else ci["wire"]],
                   ["Protection", ci["protection"] if ci["protection"] != "-" else "Standard breaker"],
                   ["On battery later", {"keep": "Always on", "later": "Normal", "shed": "Turn off on battery (big load)"}[ci["backup"]]],
                   ["Feeds", ", ".join(dict.fromkeys(items[d]["name"].split(",")[0] for d in order))],
                   ["Route", ci["route"]], ["Length", f"About {L:.0f} ft of cable"]],
            notes=notes + ([ci["note"]] if ci["note"] else []))))
E["wiring"] = wiring

# ------------------------------------------------------------------ ethernet
# Cat6 home runs from the attic rack, drawn like the power circuits but on their own trunk line and in other bays: low
# voltage cable stays apart from power (NEC 800.133 wants 2 in; the trunks here are over a foot apart) and crosses it square.
NET = runpy.run_path(os.path.join(ROOT, "tools", "electrical", "network.py"))["DROPS"]
_rk = items["server_rack"]
RACK = [round(_rk["at"][0] + _rk["hole"][0] / 12, 3), round(_rk["at"][1] + _rk["hole"][1] / 12, 3), DECK + 0.2]   # under the rack, down through the deck (site/equipment.js draws the bundle to here)
NET_Y = 19.95
PWR_PORTALS, PORTALS[:] = PORTALS[:], [BAYS[7], BAYS[30]]   # one bay over from the power crossings
CLIMB[BAYS[7]] = 7.94                                # the kitchen's third register sits in the crossing's bay
E["items"] = [i for i in E["items"] if not i["id"].startswith("net_")]
if "starlink_psu" in items:
    NET = NET + [dict(tag="SL", name="Starlink power supply and the yard post's spare", cables=2, item="starlink_psu", note="One for Starlink, one carries the spare Cat6 from the yard post on to the rack.")]
network, net_total = [], 0.0
for k_n, dr in enumerate(NET):
    if "item" in dr:
        did = dr["item"]
    else:
        did = "net_" + dr["tag"].lower()
        it = dict(id=did, name=dr["name"], category="Ethernet (planned)", system="low_voltage", layer="ethernet",
                  **{k: dr[k] for k in ("room", "builder", "size", "at", "facing", "sensor") if k in dr},
                  info=dict(model="PLANNED", specs=[["Cable", f"{dr['tag']}, {dr['cables']} x Cat6"]] + ([["Power", "Over the network cable (PoE)"]] if dr.get("poe") else []),
                            notes=[q for q in (dr.get("note"), "Spot, height and size are ASSUMED until the owner confirms them.") if q]))
        E["items"].append(it)
        items[did] = it
    f, stub = feed(items[did]), []
    if dr.get("room") in ("Outside", "Porch") and items[did]["at"][0] < _HW + 1:       # up inside the wall, then straight out to the device
        f, stub = [min(max(f[0], 0.2), _HW - 0.2), f[1], f[2]], [[items[did]["at"][0], f[1], f[2]]]
    if items[did]["builder"] == "ceiling_ap":
        f = [f[0], f[1], f[2] + 0.15]
    if items[did]["at"][0] > _HW + 1:              # garage: the loft floor, out in the breezeway roof beside the feeder
        y = 31.8                                   # like the feeder: up inside the loft's east wall, then the breezeway roof
        ex = [GAR_X0 + 0.4, y, z_east(y)]
        tr = trunk([41.0, y], RACK, NET_Y)
        paths = [tr + [[_HW - 0.25, y, Z_TRUSS], [_HW - 0.25, y, z_east(y)], ex], under_girder(leg(ex, f, plane))]
    else:
        tr = trunk(f, RACK, NET_Y, 0.4 if f[1] < YC else 0.0)
        paths = [tr, leg(tr[-1], f, plane) + stub]
    ox, oy, oz = ((k_n % 7) - 3) * 0.035, (((k_n * 3) % 7) - 3) * 0.035, ((k_n // 7) - 1) * 0.03
    paths = clear([[bundled(p, (ox, oy, oz)) for p in simplify(q)] for q in paths], (ox, oy, oz), dr["tag"])
    L = sum(length(q) for q in paths) * 1.1 + 10                                     # slack at the rack and the box
    net_total += L * dr["cables"]
    notes = ["PLANNED route, not as built. Pulled by the owner, separate from the electrician's work.", "Keep it a couple of inches off power cables and cross them square."]
    if outside_wall(f):
        notes.append("Ends on a SIP outside wall: " + ("drill straight through from the attic." if f[2] > DECK and f[1] < YC else "needs a vertical chase in the panel."))
    if L > 295:
        notes.append("Close to or over the 328 ft limit for one ethernet run.")
    network.append(dict(id="wire_" + dr["tag"], name=f"Ethernet {dr['tag']}: {dr['name']}", category="Ethernet (planned)", system="low_voltage", layer="ethernet",
        mat="cat6", dia=0.25 if dr["cables"] == 1 else 0.36, points=[[round(v, 3) for v in p] for p in paths[0]],
        paths=[[[round(v, 3) for v in p] for p in q] for q in paths], circuit=dr["tag"], devices=[did],
        info=dict(model=f"{dr['cables']} x Cat6 to the attic rack",
                  specs=[["To", dr["name"]], ["Cables", str(dr["cables"])]] + ([["Power", "PoE from the switch in the rack"]] if dr.get("poe") else []) + [["Length", f"About {L:.0f} ft each"]],
                  notes=notes)))
# Starlink's own cable (PLANNED, owner 12/22/2026): from the dish's post under the west yard to its power supply in the utility
# room. The Cat6 from there to the rack is drop SL above, routed like every other one.
if "starlink" in E:
    q = [[[round(v, 3) for v in p] for p in E["starlink"][k]] for k in ("buried", "inside")]
    network.append(dict(id="wire_SLC", name="Starlink cable: post in the yard to the utility room", category="Ethernet (planned)", system="low_voltage", layer="ethernet",
        mat="nm8", dia=0.35, points=q[0], paths=q, circuit="SLC", devices=["starlink_dish", "starlink_psu"],
        info=dict(model="Starlink's own cable, in buried conduit (PLANNED)", specs=[["Length", f"About {E['starlink']['length_ft']} ft with slack, of the 45 m (147 ft) cable"], ["Power", "Carries the dish's power"]],
                  notes=["PLANNED route, not as built.", "Inside, it goes up a chase in the west wall (or in conduit up the outside if there is none), over the ceiling and down inside the utility room's north wall.", "Seal the conduit where it comes through the insulated wall panel, and slope it down toward the yard."])))
    # A spare Cat6 in the same conduit for a cellular receiver on the post (owner, 12/22/2026), ending beside the power supply.
    q2 = [[[round(p[0] + 0.04, 3), round(p[1] + 0.04, 3), p[2]] for p in r] for r in q]
    q2[1] = q2[1][:-3] + [[p[0] - 0.4, p[1], p[2]] for p in q2[1][-3:]]
    net_total += E["starlink"]["length_ft"]
    network.append(dict(id="wire_SLX", name="Spare Cat6: post in the yard to the utility room", category="Ethernet (planned)", system="low_voltage", layer="ethernet",
        mat="cat6", dia=0.25, points=q2[0], paths=q2, circuit="SLX", devices=["starlink_dish", "starlink_psu"],
        info=dict(model="1 x outdoor rated Cat6, in the Starlink conduit (PLANNED)", specs=[["Length", f"About {E['starlink']['length_ft']} ft with slack"], ["For", "A cellular receiver on the same post, if that wins over Starlink"]],
                  notes=["PLANNED route, not as built.", "Use outdoor (wet rated) cable: buried conduit fills with water. Put a surge protector where it comes into the utility room; drop SL carries it on to the rack."])))
PORTALS[:] = PWR_PORTALS
CLIMB.clear()
E["ethernet"] = network
E["panels"] = CIRC["PANELS"]
E.setdefault("meta", {})["ethernet_total_ft"] = round(net_total)
E.setdefault("meta", {})["wiring_totals_ft"] = {k: round(v) for k, v in sorted(totals.items())}
json.dump(E, open(EQ, "w"), separators=(",", ":"))
for u in UNROUTED:
    print("make_wiring: no clear way for", *u)
