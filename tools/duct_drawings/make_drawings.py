#!/usr/bin/env python3
"""Estimator drawing set for the ductwork: black and white dimensioned plans, sections, schedules and a quantities
only bill of materials, generated from the model.

    python3 model/make_equipment.py && python3 model/make_bom.py
    python3 tools/duct_drawings/make_drawings.py out_dir        writes out_dir/duct-estimate-set.html
    node tools/duct_drawings/render.cjs out_dir                 prints it to out_dir/duct-estimate-set.pdf (11 x 17 in)

Everything drawn comes from site/models/equipment.json, house.json and bom.json, so the set follows the model. The
sheets go to contractors bidding the job: no owner names, no address, no prices, no part numbers for duct materials.
Rooms are named by location or use (hall bath, master bedroom), never by the model's numbers.
"""
import json, math, os, re, sys, html
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
E = json.load(open(os.environ.get("EQ_JSON") or os.path.join(ROOT, "site", "models", "equipment.json")))
H = json.load(open(os.path.join(ROOT, "site", "models", "house.json")))
B = json.load(open(os.path.join(ROOT, "site", "models", "bom.json")))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "out")
DATE = os.environ.get("SET_DATE", "December 3, 2026")
REV = os.environ.get("SET_REV", "D")

DU = {d["id"]: d for d in E["ducts"]}
IT = {i["id"]: i for i in E["items"]}
TR = E["trusses"]
HW, HD, T = 43.0833, 52.0, 0.5417
CEIL = TR["z0"]; DECK = CEIL + (TR["depth_in"] + TR["deck_in"]) / 12; ZT = CEIL + TR["depth_in"] / 24
YC, YC2 = 34.616, 34.616 + T
PN = 3.82 / 12
SYSTEM_CFM = 1368
def roof(y): return 9.0 + y * PN                     # underside of the north roof panel

# ------------------------------------------------------------------ names
ROOMS = {"Bedroom 1": "Master bedroom", "Bedroom 2": "North bedroom", "Bedroom 3": "West bedroom", "Bedroom 4 / study": "Study",
         "Bath 1": "Master bath", "Bath 2": "Hall bath", "Powder": "Powder room", "Closet 1": "Master closet",
         "Closet 2": "North bedroom closet", "Closet 3": "West bedroom closet", "Hall 1": "Main hall", "Hall 2": "Bedroom hall",
         "Utility": "Utility room", "Entry / family": "Family room", "Kitchen / dining": "Kitchen", "Living": "Living room",
         "Kitchen": "Kitchen", "Dining": "Dining", "Laundry": "Laundry", "Linen": "Linen", "Pantry": "Pantry", "Loft": "Loft"}
def room(n): return ROOMS.get(n, n)
def rename(s):
    for a, b in sorted(ROOMS.items(), key=lambda kv: -len(kv[0])):
        if a in ("Kitchen", "Dining", "Laundry", "Linen", "Pantry", "Loft", "Living"): continue
        s = re.sub(re.escape(a), b, s, flags=re.I)
    return s.replace("Bedrooms 2 and 3", "North and west bedrooms").replace("room room", "room").replace("Room room", "Room")

def ftin(v, half=False):
    neg = v < 0; v = abs(v)
    tot = round(v * 12 * (2 if half else 1)) / (2 if half else 1)
    f, i = int(tot // 12), tot - 12 * int(tot // 12)
    istr = f"{int(i)}" if abs(i - int(i)) < 1e-6 else f"{int(i)}½"
    return ("-" if neg else "") + f"{f}'-{istr}\""
def esc(s): return html.escape(str(s))

# ------------------------------------------------------------------ tags
S_ORDER = ["s_closet2", "s_closet3", "s_bed2", "s_bath2", "s_hall2a", "s_hall2b", "s_study", "s_study2", "s_bed3", "s_laundry", "s_living1", "s_living2",
           "s_closet1", "s_bath1", "s_loft", "s_family1", "s_family2", "s_bed1", "s_utility", "s_powder", "s_pantry", "s_kitchen1", "s_kitchen2", "s_kitchen3"]
S_TAG = {i: f"S{k + 1}" for k, i in enumerate([i for i in S_ORDER if i in DU])}
assert set(S_TAG) == {d["id"] for d in E["ducts"] if d["type"] == "supply" and d.get("cfm")}, "a supply run is missing from S_ORDER"
SCALE = SYSTEM_CFM / sum(DU[i]["cfm"] for i in S_TAG)
def cfm(i): return int(round(DU[i]["cfm"] * SCALE / 5.0) * 5)

# return grilles in a fixed order: (duct id, grille index)
R_LIST = [("return_main", 0), ("return_study_high", 0), ("return_study", 0), ("return_study", 1), ("return_bed2", 0), ("return_bed23", 0), ("return_bed23", 1),
          ("return_bed1", 0), ("return_bed1", 1)]
R_LIST = [(i, k) for i, k in R_LIST if i in DU and k < len(DU[i].get("grilles", []))]
R_TAG = {ik: f"R{n + 1}" for n, ik in enumerate(R_LIST)}
R_ROOM = {"return_main": "Main hall", "return_study_high": "Study", "return_study": "Study", "return_bed2": "North bedroom", "return_bed23": "West bedroom", "return_bed1": "Master bedroom"}
X_LIST = [("ex_bath1", "Master bath"), ("ex_bath2", "Hall bath"), ("ex_powder", "Powder room"), ("ex_litter", "Utility room")]
X_TAG = {i: f"E{n + 1}" for n, (i, _) in enumerate(X_LIST)}

COL = dict(supply="#cfe2ff", ret="#ffe0c2", exhaust="#d5efd0", outdoor="#ead7f7", equip="#e9e9e9", hl="#d40000")
def sysof(d):
    if d["type"] == "supply": return "supply"
    if d["type"] == "return": return "ret"
    if d["type"] == "erv": return "outdoor" if d["id"] != "erv_to_supply" else "exhaust"
    if d["id"].startswith("hpwh"): return "hpwh"
    return "exhaust"
SHEET_OF = dict(supply="supply", ret="ret", exhaust="vent", outdoor="vent", hpwh="vent")

# ------------------------------------------------------------------ svg canvas (coordinates in feet, output in points)
class Cv:
    def __init__(s, x0, y0, x1, y1, scale):          # scale: inches on paper per foot
        s.x0, s.y0, s.x1, s.y1, s.k = x0, y0, x1, y1, scale * 72
        s.w, s.h = (x1 - x0) * s.k, (y1 - y0) * s.k
        s.el = []
    def X(s, x): return round((x - s.x0) * s.k, 2)
    def Y(s, y): return round((y - s.y0) * s.k, 2)
    def P(s, pts): return " ".join(f"{s.X(x)},{s.Y(y)}" for x, y in pts)
    def line(s, a, b, w=0.5, c="#000", dash=None, cap="butt"):
        s.el.append(f'<line x1="{s.X(a[0])}" y1="{s.Y(a[1])}" x2="{s.X(b[0])}" y2="{s.Y(b[1])}" stroke="{c}" stroke-width="{w}"' + (f' stroke-dasharray="{dash}"' if dash else "") + f' stroke-linecap="{cap}"/>')
    def pl(s, pts, w=0.5, c="#000", fill="none", dash=None, join="miter", close=False, op=None):
        tag = "polygon" if close else "polyline"
        s.el.append(f'<{tag} points="{s.P(pts)}" fill="{fill}" stroke="{c}" stroke-width="{w}" stroke-linejoin="{join}"' + (f' stroke-dasharray="{dash}"' if dash else "") + (f' fill-opacity="{op}"' if op else "") + "/>")
    def rect(s, x0, y0, x1, y1, w=0.5, c="#000", fill="none", dash=None):
        s.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], w, c, fill, dash, close=True)
    def circ(s, x, y, r_ft, w=0.5, c="#000", fill="none", r_pt=None):
        r = r_pt if r_pt else r_ft * s.k
        s.el.append(f'<circle cx="{s.X(x)}" cy="{s.Y(y)}" r="{round(r, 2)}" fill="{fill}" stroke="{c}" stroke-width="{w}"/>')
    def text(s, x, y, t, size=6, anchor="middle", rot=0, weight="normal", c="#000", dx=0, dy=0, halo=True, style=""):
        X, Y = s.X(x) + dx, s.Y(y) + dy
        tr = f' transform="rotate({rot} {X} {Y})"' if rot else ""
        h = ' paint-order="stroke" stroke="#fff" stroke-width="2" stroke-linejoin="round"' if halo else ""
        s.el.append(f'<text x="{X}" y="{Y}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" fill="{c}"{h}{tr} style="{style}">{esc(t)}</text>')
    def tag(s, x, y, t, to=None, c="#000", size=5.6):
        """Tag bubble at (x, y) with an optional leader to the point `to`."""
        if to: s.line(to, (x, y), 0.35, c)
        w = 3.4 * len(t) + 5
        X, Y = s.X(x), s.Y(y)
        s.el.append(f'<rect x="{X - w / 2}" y="{Y - 4.6}" width="{w}" height="9.2" rx="4.6" fill="#fff" stroke="{c}" stroke-width="0.6"/>')
        s.el.append(f'<text x="{X}" y="{Y + 2}" font-size="{size}" text-anchor="middle" font-weight="bold" fill="{c}">{esc(t)}</text>')
    def note(s, x, y, lines, to=None, size=5.4, anchor="start", c="#000", weight="normal"):
        if isinstance(lines, str): lines = [lines]
        if to:
            s.line(to, (x, y), 0.35, c)
            s.circ(to[0], to[1], 0, 0, c, c, r_pt=1.0)
        for k, t in enumerate(lines):
            s.text(x, y, t, size, anchor, c=c, dx=(2 if anchor == "start" else -2 if anchor == "end" else 0), dy=k * (size + 1.2) + (size * 0.35 if to else 0), weight=weight)
    def dim(s, a, b, off, label=None, size=5.4, side=1, c="#000"):
        """Dimension between a and b (horizontal or vertical), dimension line `off` ft away."""
        hor = abs(a[1] - b[1]) < abs(a[0] - b[0])
        if hor:
            y = a[1] + off if abs(a[1] - b[1]) < 1e-6 else (max(a[1], b[1]) + off if off > 0 else min(a[1], b[1]) + off)
            p, q = (a[0], y), (b[0], y)
            s.line((a[0], a[1] + 0.15 * (1 if off > 0 else -1)), (a[0], y + 0.25 * (1 if off > 0 else -1)), 0.3, c); s.line((b[0], b[1] + 0.15 * (1 if off > 0 else -1)), (b[0], y + 0.25 * (1 if off > 0 else -1)), 0.3, c)
        else:
            x = a[0] + off if abs(a[0] - b[0]) < 1e-6 else (max(a[0], b[0]) + off if off > 0 else min(a[0], b[0]) + off)
            p, q = (x, a[1]), (x, b[1])
            s.line((a[0] + 0.15 * (1 if off > 0 else -1), a[1]), (x + 0.25 * (1 if off > 0 else -1), a[1]), 0.3, c); s.line((b[0] + 0.15 * (1 if off > 0 else -1), b[1]), (x + 0.25 * (1 if off > 0 else -1), b[1]), 0.3, c)
        s.line(p, q, 0.4, c)
        for e in (p, q):                               # architectural ticks
            X, Y = s.X(e[0]), s.Y(e[1])
            s.el.append(f'<line x1="{X - 2.2}" y1="{Y + 2.2}" x2="{X + 2.2}" y2="{Y - 2.2}" stroke="{c}" stroke-width="0.8"/>')
        lab = label if label is not None else ftin(math.dist(a, b) if (abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6) else (abs(a[0] - b[0]) if hor else abs(a[1] - b[1])))
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        if hor: s.text(mx, my, lab, size, dy=-2.2 * side if side > 0 else size + 1, c=c)
        else: s.text(mx, my, lab, size, rot=-90, dx=-2.2 * side if side > 0 else size + 1, c=c)
    def svg(s, extra=""):
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{s.w / 72:.3f}in" height="{s.h / 72:.3f}in" viewBox="0 0 {s.w:.1f} {s.h:.1f}" font-family="Arial, Helvetica, sans-serif" {extra}>' + "".join(s.el) + "</svg>"

# ------------------------------------------------------------------ plan background
def wall_polys(cut=4.0):
    out = []
    for r in H["records"]:
        if r["kind"] != "wall" or not (r["id"].startswith("wall.int") or r["id"].startswith("wall.fill")): continue
        for p in r["parts"]:
            if p[0] != "x": continue
            v = p[2]; pts = [(v[3 * k], v[3 * k + 1], v[3 * k + 2]) for k in range(len(v) // 3)]
            n = len(pts) // 2
            zb = min(q[2] for q in pts[:n]); zt_ = min(q[2] for q in pts[n:])
            if zb <= cut <= zt_: out.append([(q[0], q[1]) for q in pts[:n]])
    return out
def ext_openings():
    """Door and window openings in the exterior walls, as (wall, u0, u1, is_door)."""
    out = []
    for r in H["records"]:
        if r["id"] in ("wall.ext.N", "wall.ext.S", "wall.ext.W", "wall.ext.E"):
            for p in r["parts"]:
                if p[0] == "w" and p[1] == "Siding":
                    for h_ in p[7]:
                        if h_[2] < 8.5: out.append((r["id"][-1], h_[0], h_[1], h_[2] < 0.5))
    return out
WALLS = wall_polys(); OPEN = ext_openings()
FLAT = [[0.5, 10.95, 12.12, 22.41], [12.12, 10.95, 23.4, 15.03], [23.4, 10.95, 30.25, 15.03], [12.12, 15.03, 16.66, 22.86], [16.66, 15.03, 28.12, 22.86],
        [28.12, 15.49, 31.12, 22.86], [31.12, 15.49, 42.5, 22.86], [0.5, 22.86, 12.11, 29.03], [0.5, 29.03, 12.12, 34.62]]
def union_edges(rects, tol=0.06):
    """Outline of a union of rectangles: every edge piece that is not shared with a neighbouring rectangle."""
    segs = []
    def sub(iv, cuts):
        out = [iv]
        for c0, c1 in cuts:
            nxt = []
            for a, b in out:
                if c1 <= a or c0 >= b: nxt.append((a, b)); continue
                if c0 > a: nxt.append((a, c0))
                if c1 < b: nxt.append((c1, b))
            out = nxt
        return [(a, b) for a, b in out if b - a > 0.05]
    for i, (a, b, c, d) in enumerate(rects):
        for kind, fixed, lo, hi in (("h", b, a, c), ("h", d, a, c), ("v", a, b, d), ("v", c, b, d)):
            cuts = []
            for j, (a2, b2, c2, d2) in enumerate(rects):
                if i == j: continue
                if kind == "h" and (abs(fixed - b2) < tol or abs(fixed - d2) < tol or b2 < fixed < d2): cuts.append((a2, c2))
                if kind == "v" and (abs(fixed - a2) < tol or abs(fixed - c2) < tol or a2 < fixed < c2): cuts.append((b2, d2))
            for lo2, hi2 in sub((lo, hi), cuts):
                segs.append(((lo2, fixed), (hi2, fixed)) if kind == "h" else ((fixed, lo2), (fixed, hi2)))
    return segs
DECK_EDGES = union_edges(FLAT)

def plan_base(cv, trusses=True, rooms=True, room_size=5.2, deck=True, ymax=None):
    ymax = ymax or cv.y1
    if trusses:
        for (a, b, c, d), xs in zip(TR["regions"] + TR.get("loft_regions", []), TR["xs"]):
            for x in xs:
                if cv.x0 < x < cv.x1: cv.line((x, max(b, cv.y0)), (x, min(d, cv.y1)), 0.25, "#c8c8c8")
    # exterior walls with openings
    def band(wall, pts_fn, length):
        ops = sorted((u0, u1, door) for w_, u0, u1, door in OPEN if w_ == wall)
        pos = 0.0
        for u0, u1, door in ops + [(length, length, False)]:
            if u0 > pos: cv.pl(pts_fn(pos, u0), 0.5, "#000", "#8a8a8a", close=True)
            if u1 > u0:
                a, b = pts_fn(u0, u1)[0], pts_fn(u0, u1)[1]
                c_, d_ = pts_fn(u0, u1)[2], pts_fn(u0, u1)[3]
                if not door:
                    cv.line(a, b, 0.4); cv.line(d_, c_, 0.4)
                    cv.line(((a[0] + d_[0]) / 2, (a[1] + d_[1]) / 2), ((b[0] + c_[0]) / 2, (b[1] + c_[1]) / 2), 0.4)
            pos = max(pos, u1)
    band("N", lambda u0, u1: [(u0, 0), (u1, 0), (u1, T), (u0, T)], HW)
    band("S", lambda u0, u1: [(u0, HD - T), (u1, HD - T), (u1, HD), (u0, HD)], HW)
    band("W", lambda u0, u1: [(0, u0), (0, u1), (T, u1), (T, u0)], HD)
    band("E", lambda u0, u1: [(HW - T, u0), (HW - T, u1), (HW, u1), (HW, u0)], HD)
    for poly in WALLS:
        cv.pl(poly, 0.4, "#000", "#a8a8a8", close=True)
    if deck:
        for a, b in DECK_EDGES: cv.line(a, b, 0.7, "#555", dash="7 2 1.5 2")
    if rooms: plan_rooms(cv, room_size, ymax)
RLAB = {"Closet 3": (2.7, 6.6), "Bedroom 3": (9.6, 21.2), "Hall 2": (23.3, 14.3), "Bath 1": (40.2, 31.6), "Closet 1": (40.4, 21.9), "Utility": (8.6, 28.6), "Pantry": (3.2, 33.2), "Hall 1": (14.4, 31.0),
        "Powder": (9.3, 30.9), "Laundry": (22.0, 20.6), "Linen": (18.3, 17.2), "Bedroom 2": (11.0, 4.5), "Bedroom 4 / study": (26.5, 4.5), "Bath 2": (19.4, 4.5), "Bedroom 1": (37.0, 6.5)}
def plan_rooms(cv, room_size, ymax):
    if True:
        for r in H["meta"]["rooms"]:
            if r.get("upper") or r.get("outside") or r["name"] == "Garage": continue
            a, b, c, d = r["rect"]
            x, y = RLAB.get(r["name"], ((a + c) / 2, (b + d) / 2))
            if not (cv.x0 < x < cv.x1 and cv.y0 < y < ymax): continue
            cv.text(x, y, room(r["name"]).upper(), room_size, c="#777", style="letter-spacing:0.4px")

# ------------------------------------------------------------------ ducts in plan
def segs_xy(d):
    """Horizontal pieces of a duct as lists of (x, y) with the level of each piece, and its vertical risers."""
    pts = d["points"]; runs, risers = [], []
    cur = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.05:           # vertical
            if len(cur) > 1: runs.append(cur)
            if abs(b[2] - a[2]) > 0.3: risers.append((a, b))
            cur = [b]
        else: cur.append(b)
    if len(cur) > 1: runs.append(cur)
    return runs, risers
def level(z):
    return "truss" if CEIL - 0.05 <= z < DECK - 0.02 else ("deck" if z >= DECK - 0.02 else "wall")
def width_ft(d, vertical=False):
    s = d["size"]
    return s / 12 if isinstance(s, (int, float)) else s[0] / 12

def draw_duct(cv, d, color, ghost=False):
    runs, risers = segs_xy(d)
    w = width_ft(d) * cv.k
    edge = "#9a9a9a" if ghost else "#000"
    fill = "#f4f4f4" if ghost else color
    lw = 0.45 if ghost else 0.8
    for r in runs:
        zs = [p[2] for p in r]
        lev = level(sum(zs) / len(zs))
        pts = [(p[0], p[1]) for p in r]
        dash = "3.2 2" if lev == "truss" else None
        if w < 2.2:                                   # too thin for a double line
            cv.pl(pts, max(w, 1.0), edge, dash=dash)
            continue
        cv.pl(pts, w, edge, dash=dash)
        cv.pl(pts, max(w - 2 * lw, 0.4), fill if lev != "truss" or ghost else "#fff")
        if lev == "truss" and not ghost: cv.pl(pts, max(w - 2 * lw, 0.4), fill, op=0.45)
        if d.get("flex") and not ghost and w > 3: cv.pl(pts, 0.35, "#000", dash="1 1.6")
    for a, b in risers:
        s = d["size"]
        if isinstance(s, (int, float)):
            cv.circ(a[0], a[1], s / 24, lw, edge, fill)
            if not ghost: cv.line((a[0] - s / 34, a[1] + s / 34), (a[0] + s / 34, a[1] - s / 34), 0.5)
        else:
            wx, wy = s[0] / 24, s[1] / 24
            cv.rect(a[0] - wx, a[1] - wy, a[0] + wx, a[1] + wy, lw, edge, fill)
            if not ghost and min(s) >= 6: cv.line((a[0] - wx, a[1] + wy), (a[0] + wx, a[1] - wy), 0.4)

def grille_rect(g):
    x, y = g["at"][0], g["at"][1]; w, h = g["size"][0] / 12, g["size"][1] / 12
    wl = g.get("wall")
    if wl in ("N", "S"): return (x - w / 2, y - 0.14, x + w / 2, y + 0.14)
    if wl in ("E", "W"): return (x - 0.14, y - w / 2, x + 0.14, y + w / 2)
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
def draw_grille(cv, g, ghost=False, kind="supply"):
    a, b, c, d = grille_rect(g)
    if ghost: cv.rect(a, b, c, d, 0.4, "#9a9a9a", "#eee"); return
    cv.rect(a, b, c, d, 0.9, "#000", "#000" if g.get("wall") else "#fff")
    if not g.get("wall"):
        if kind == "supply": cv.line((a, b), (c, d), 0.5); cv.line((a, d), (c, b), 0.5)
        else: cv.line((a, d), (c, b), 0.5)

def draw_item_box(cv, i, label=None, fill="#e9e9e9", ghost=False):
    """Plan footprint of an equipment item (heat pump, ERV)."""
    x, y = i["at"][0], i["at"][1]; s = i["size"]
    if i["id"] == "heat_pump": box = (x - 21.7 / 12, y - 28 / 12, x, y + 28 / 12)
    elif i["id"] == "erv": box = (x, y - 21 / 24, x + 21.875 / 12, y + 21 / 24)
    else: box = (x - s[0] / 24, y - s[0] / 24, x + s[0] / 24, y + s[0] / 24)
    cv.rect(*box, 0.9 if not ghost else 0.4, "#000" if not ghost else "#9a9a9a", fill if not ghost else "#f4f4f4")
    if not ghost: cv.line((box[0], box[1]), (box[2], box[3]), 0.3, "#777"); cv.line((box[0], box[3]), (box[2], box[1]), 0.3, "#777")
    return box

def path_len(d): return sum(math.dist(a, b) for a, b in zip(d["points"], d["points"][1:]))
def bends(d):
    """90s and 45s along a run, from its corners (flex makes its own)."""
    p = d.get("raw") or d["points"]; n90 = n45 = 0
    for a, b, c in zip(p, p[1:], p[2:]):
        u = [b[k] - a[k] for k in range(3)]; v = [c[k] - b[k] for k in range(3)]
        lu, lv = math.hypot(*u), math.hypot(*v)
        if lu < 0.05 or lv < 0.05: continue
        ang = math.degrees(math.acos(max(-1, min(1, sum(u[k] * v[k] for k in range(3)) / lu / lv))))
        if ang > 60: n90 += 1
        elif ang > 20: n45 += 1
    return n90, n45
BOM_RUN = {r["id"]: r for r in B["runs"]}
def size_str(d):
    s = d["size"]
    return f'{s:g}" rd' if isinstance(s, (int, float)) else f'{s[0]:g} x {s[1]:g}'

# ============================================================ M-10 ERV hookup
def sheet_erv():
    cv = Cv(0, 0, 44, 35, 0.2)
    A = COL["exhaust"]; O = COL["outdoor"]
    def arrow(x0, y0, x1, y1, c="#000"):
        cv.line((x0, y0), (x1, y1), 1.4, c)
        X, Y = cv.X(x1), cv.Y(y1); d = 1 if x1 > x0 else -1
        cv.el.append(f'<polygon points="{X + 7 * d},{Y} {X - 1 * d},{Y - 4} {X - 1 * d},{Y + 4}" fill="{c}"/>')
    cv.text(22, 1.6, "ERV-1 SEEN FROM ABOVE, NORTH UP. TOP PORT MODEL. NOT TO SCALE.", 7, weight="bold")
    cv.text(22, 3.0, "Every port has the maker's label beside it. Connect by the labels, not by which side faces outdoors.", 6, c="#333")
    cv.rect(15, 10, 29, 24, 1.4, "#000", "#f1f1f1")
    cv.rect(13.8, 14, 15, 20, 0.9, "#000", "#bbb"); cv.text(22, 8.6, "CONTROL BOX is the WEST side (grey). Keep 3 in clear.", 5.8, weight="bold")
    cv.rect(15, 24, 29, 24.8, 0.9, "#000", "#555")
    cv.text(22, 26.3, "ACCESS DOOR is the SOUTH side (dark bar): filters and core.", 6, weight="bold")
    cv.text(22, 27.4, "Keep 13 in clear in front of it. It faces the makeup air run, about 21 in away.", 5.6, c="#333")
    for (px, py, fill, in_, left, ty, name, l2, l3) in [
        (17.76, 13.75, A, True, True, 12.0, "STALE AIR FROM BUILDING", '8" exhaust main from the north: E1 master bath,', "E2 hall bath, E3 powder, E4 litter box. Not insulated."),
        (18.88, 19.17, O, True, True, 21.6, "FRESH AIR FROM OUTDOORS", '8" INSULATED duct, up, then 45 degrees south west', "to the wall and the wye at hood WC-1."),
        (26.32, 12.58, A, False, False, 12.0, "FRESH AIR TO BUILDING", '8" north beside the exhaust main, into the TOP of', "the supply trunk past the plenum. Not insulated."),
        (25.12, 19.17, O, False, False, 21.6, "STALE AIR TO OUTDOORS", '8" INSULATED duct, up over the intake port,', "west to the wall, then north to hood WC-2.")]:
        tx = 13.0 if left else 30.6
        cv.line((px, py), (tx, ty), 0.8, "#000")
        cv.circ(px, py, 1.75, 1.2, "#000", fill)
        cv.text(px, py, "IN" if in_ else "OUT", 6.2, weight="bold", dy=2)
        an = "end" if left else "start"; tx += -0.4 if left else 0.4
        cv.text(tx, ty, name, 6.4, an, weight="bold", dy=-5); cv.text(tx, ty, l2, 5.6, an, dy=3); cv.text(tx, ty, l3, 5.6, an, dy=10)
    cv.text(22.2, 16.0, "WEST PAIR: both PULL air in", 5.6, weight="bold", c=COL["hl"]); cv.text(22.2, 17.0, "EAST PAIR: both PUSH air out", 5.6, weight="bold", c=COL["hl"])
    cv.text(22, 29.9, "North pair (toward the heat pump) are the two HOUSE ducts. South pair (by the door) are the two OUTDOOR ducts.", 6.2, weight="bold")
    cv.text(22, 31.2, "The two ports on the control box side are inlets, the two on the far side are outlets.", 6.2, weight="bold")
    cv.text(22, 32.7, "IN: air goes down into the unit. OUT: air comes up out of the unit. The paths cross in the core and never mix.", 5.6, c="#333")
    cv.line((40.5, 9.5), (40.5, 6.5), 1.2); cv.text(40.5, 5.6, "N", 7, weight="bold")
    notes = f"""<h3 class="hl">Why this sheet exists</h3>
<p>The most common ERV mistake is to treat one side of the unit as "outdoors" and the other as "house". Hooked up that way the unit becomes a one way fan: it pulls house air in both inlets and blows it outdoors, brings in no fresh air and puts the house under suction. Follow the port labels.</p>
<h3>Hookup</h3><ol>
<li>Stale air from building: the 8 in bathroom exhaust main. Fresh air to building: 8 in into the top of the supply trunk, about 2-1/2 ft past the plenum, on a round top takeoff. No added backdraft damper: the unit has its own motorized dampers. Fresh air from outdoors: hood WC-1. Stale air to outdoors: hood WC-2.</li>
<li>A 12 in piece of flex at every port. Tape or tie wrap only: <b>no screws into the ports</b>, there is a motorized damper inside each one.</li>
<li>6 to 8 in increaser at each port. Bends no tighter than a 3 in inside radius, nothing crushed.</li>
<li>The two outdoor ducts are insulated (R-8) with the vapor jacket unbroken and taped to the port collar and to the hood. Both are on the door side of the unit, one inlet and one outlet.</li>
<li>Hoods WC-1 and WC-2: quarter to half inch screen, <b>no backdraft flap and no fine insect mesh</b>. They are 10 ft 10 in apart.</li>
<li>Hang the unit low, level within 1/4 in, on its chains, ports up. 3 in clear at the control box, 13 in clear at the access door, a receptacle within 6 ft.</li>
<li>Maker's caution: no ERV duct directly above or within 2 ft of a furnace, its supply plenum or other heat producing appliance. See open questions on M-9.</li>
<li>The range hood never connects to the ERV. No ERV pickup in the kitchen.</li></ol>
<h3>Settings at first start</h3><ol>
<li>Installation type <b>T-3</b> on the unit's screen (exhaust ducted from rooms, fresh air into the supply duct).</li>
<li>Wire the interlock so the heat pump blower runs with the ERV (R, C, G, plus W and Y for the maker's synchronization). Low voltage only.</li>
<li>Run the auto balance with all ducts sealed, windows shut, range hood off and the <b>blower on</b>. Maximum about 190 to 210 CFM, minimum 80 CFM (the unit wants 75 or more in this setup).</li>
<li>Leave it on continuous minimum. Not standby, not an automatic mode: the bathrooms have no other exhaust.</li>
<li>Three bathroom boost timers wired and tried.</li></ol>
<h3>Checks before calling it done</h3><ol>
<li>Tissue or smoke test: every bathroom valve and the litter grille pull, WC-2 blows out, WC-1 pulls in.</li>
<li>Open the door: the core is in and is the ERV core, both filters are in.</li>
<li>Supply and exhaust airflow on the screen agree within about 10 percent.</li>
<li>Each bathroom valve set to 20 CFM with a flow hood, then locked.</li>
<li>House pressure with the ERV running is about neutral.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side">{notes}</div>'
    sheet("M-10", "ERV hookup and start up checks", body, "Not to scale")

# ------------------------------------------------------------------ sheets
SHEETS = []
def sheet(no, title, body, scale=""):
    SHEETS.append((no, title, scale, body))

LEGEND_SVG = None
def legend(kind):
    cv = Cv(0, 0, 9.2, 13.2, 0.25)
    y = 0.6
    def row(draw, label):
        nonlocal y
        draw(y); cv.text(3.4, y, label, 5.6, "start", dy=2, halo=False); y += 1.05
    c = COL[kind] if kind in COL else "#ddd"
    def duct(yy, lev):
        pts = [(0.3, yy), (3.0, yy)]
        w = 8 / 12 * cv.k
        cv.pl(pts, w, "#000", dash=("3.2 2" if lev == "truss" else None)); cv.pl(pts, w - 1.6, c if lev == "deck" else "#fff")
        if lev == "truss": cv.pl(pts, w - 1.6, c, op=0.45)
    row(lambda yy: duct(yy, "deck"), "Duct on or above the attic deck")
    row(lambda yy: duct(yy, "truss"), "Duct inside the floor trusses (below deck)")
    def ghost(yy):
        cv.pl([(0.3, yy), (3.0, yy)], 8 / 12 * cv.k, "#9a9a9a"); cv.pl([(0.3, yy), (3.0, yy)], 8 / 12 * cv.k - 0.9, "#f4f4f4")
    row(ghost, "Other systems, shown for reference")
    def flex(yy):
        duct(yy, "truss"); cv.pl([(0.3, yy), (3.0, yy)], 0.35, "#000", dash="1 1.6")
    row(flex, "Flex duct (dotted centerline)")
    row(lambda yy: (cv.circ(1.0, yy, 0.33, 0.8, "#000", c), cv.line((0.78, yy + 0.22), (1.22, yy - 0.22), 0.5), cv.rect(1.8, yy - 0.3, 2.8, yy + 0.3, 0.8, "#000", c), cv.line((1.8, yy + 0.3), (2.8, yy - 0.3), 0.4)), "Riser or drop (round, rectangular)")
    row(lambda yy: (cv.rect(0.5, yy - 0.3, 1.5, yy + 0.3, 0.9, "#000", "#fff"), cv.line((0.5, yy - 0.3), (1.5, yy + 0.3), 0.5), cv.line((0.5, yy + 0.3), (1.5, yy - 0.3), 0.5), cv.rect(1.9, yy - 0.14, 3.0, yy + 0.14, 0.9, "#000", "#000")), "Ceiling register, sidewall register")
    row(lambda yy: (cv.rect(0.5, yy - 0.3, 1.5, yy + 0.3, 0.9, "#000", "#fff"), cv.line((0.5, yy + 0.3), (1.5, yy - 0.3), 0.5)), "Ceiling return or exhaust grille")
    row(lambda yy: cv.tag(1.6, yy, "S12"), "Tag, see schedules on M-7")
    row(lambda yy: cv.line((0.3, yy), (3.0, yy), 0.7, "#555", dash="7 2 1.5 2"), "Edge of attic deck (flat 9 ft ceilings below)")
    row(lambda yy: [cv.line((0.6 + k * 0.67, yy - 0.4), (0.6 + k * 0.67, yy + 0.4), 0.25, "#b0b0b0") for k in range(4)], "Floor trusses, 16 in o.c., run north to south")
    row(lambda yy: (cv.rect(0.3, yy - 0.27, 3.0, yy + 0.27, 0.5, "#000", "#8a8a8a")), "Wall (cut at 4 ft above the floor)")
    return cv.svg()

def frame(no, title, scale, body):
    return f'''<section class="sheet"><div class="frame">
<div class="body">{body}</div>
<div class="tb"><div class="tb1"><b>DUCTWORK ESTIMATE SET</b><br>New single story residence, slab on grade, SIP walls and roof, conditioned attic</div>
<div class="tb2"><span>SHEET TITLE</span><b>{esc(title)}</b></div>
<div class="tb3"><span>SCALE (11 x 17 in sheet)</span>{esc(scale) or "None"}</div>
<div class="tb3"><span>ISSUED</span>{DATE}, rev {REV}<br>For estimating. Not for construction.</div>
<div class="tb4"><b>{no}</b></div></div></div></section>'''

def north_arrow(cv, x, y):
    X, Y = cv.X(x), cv.Y(y)
    cv.el.append(f'<g><circle cx="{X}" cy="{Y}" r="11" fill="#fff" stroke="#000" stroke-width="0.6"/><polygon points="{X},{Y - 10} {X - 4.5},{Y + 6} {X},{Y + 2.5} {X + 4.5},{Y + 6}" fill="#000"/><text x="{X}" y="{Y - 13}" font-size="7" font-weight="bold" text-anchor="middle">N</text></g>')

def ordinates(cv, xs, y_at, y_lab, caption=""):
    """Running dimensions from the outside face of the west wall: a tick and the distance at each x."""
    xs = sorted(set(round(x, 2) for x in list(xs) + [HW]))
    last = [-9, -9]
    cv.line((0, y_lab), (max(xs), y_lab), 0.35)
    cv.line((0, y_lab - 0.5), (0, y_lab + 0.5), 0.6)
    for x in xs:
        row = 0 if x - last[0] > 1.05 else 1
        if row == 1 and x - last[1] <= 1.05: row = 0
        last[row] = x
        cv.line((x, y_lab - 0.22), (x, y_lab + 0.22), 0.5)
        cv.text(x, y_lab + (-0.3 if row == 0 else 0.3), ftin(x), 4.6, "start" if row == 0 else "end", rot=-90, dx=1.6)
    cv.text(0, y_lab, "0", 4.8, "end", dx=-3, dy=1.8)
    cv.text(HW / 2, y_lab - 1.38, caption, 4.6, c="#444")

# ---- shared plan frame
PX0, PX1, PY0, PY1, PSC = -5.2, 45.6, -2.85, 35.8, 0.25
def new_plan():
    cv = Cv(PX0, PY0, PX1, PY1, PSC)
    return cv
def break_line(cv):
    cv.line((PX0 + 0.5, 35.62), (PX1 - 0.5, 35.62), 0.5, "#000", dash="10 3 2 3")
    cv.text(22, 35.62, "KITCHEN, DINING AND FAMILY ROOM CONTINUE SOUTH (VAULTED, NO DUCTS THERE EXCEPT THE RANGE HOOD, SEE M-3)", 4.6, dy=-2.5, c="#444")

def all_ducts(cv, focus):
    """Ghost everything that is not on this sheet, then draw this sheet's system."""
    order = sorted(E["ducts"], key=lambda d: (max(p[2] for p in d["points"])))
    for d in order:
        if SHEET_OF[sysof(d)] != focus:
            draw_duct(cv, d, None, ghost=True)
    for d in order:
        if SHEET_OF[sysof(d)] == focus:
            draw_duct(cv, d, COL.get(sysof(d), "#ddd"))

def equip(cv, ghost_erv=False):
    hp = draw_item_box(cv, IT["heat_pump"])
    cv.text((hp[0] + hp[2]) / 2, (hp[1] + hp[3]) / 2, "HP-1", 5.6, weight="bold", rot=-90, dx=2)
    ev = draw_item_box(cv, IT["erv"], ghost=ghost_erv)
    cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, "ERV-1", 5.0, weight="bold", dy=2, c="#000" if not ghost_erv else "#888")

def overall_dims(cv):
    plan_rooms(cv, 5.2, 35.0)

# ============================================================ M-1 supply
def sheet_supply():
    cv = new_plan(); plan_base(cv, rooms=False)
    all_ducts(cv, "supply"); equip(cv, ghost_erv=True)
    tr = DU["supply_trunk"]["points"]
    off = {  # tag offsets (dx, dy) in ft from the register
        "s_closet2": (-1.6, -1.2), "s_closet3": (-1.9, -1.0), "s_bed2": (0, -1.5), "s_bath2": (-1.5, -1.6), "s_hall2a": (1.5, 0.9), "s_hall2b": (1.6, 1.0),
        "s_study": (1.2, -1.5), "s_bed3": (1.9, 0.9), "s_laundry": (1.6, 0.9), "s_living1": (-1.2, 1.5), "s_living2": (-1.6, 1.3), "s_closet1": (-1.5, 1.2),
        "s_bath1": (-1.6, 0.9), "s_loft": (1.7, 0.6), "s_family1": (-1.7, -1.3), "s_family2": (1.7, -1.3), "s_bed1": (1.6, -1.5), "s_utility": (2.0, 0.2),
        "s_powder": (1.2, -1.2), "s_pantry": (1.9, 0.4), "s_kitchen1": (1.5, 1.0), "s_kitchen2": (1.5, 1.0), "s_kitchen3": (1.5, 1.0)}
    for i, tg in S_TAG.items():
        d = DU[i]; g = d["grilles"][0]
        draw_grille(cv, g)
        dx, dy = off.get(i, (1.5, 1.0))
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    # run labels on the longer runs
    lab = {"s_family1": (31.99, 27.5, -90), "s_family2": (37.32, 27.5, -90), "s_bath1": (34.66, 22.5, -90), "s_loft": (35.99, 20.8, -90), "s_living1": (26.66, 18.6, -90),
           "s_living2": (29.32, 19.8, -90), "s_powder": (6.3, 29.2, 0), "s_closet2": (4.7, 7.9, -90), "s_hall2a": (14.66, 15.6, -90)}
    for i, (x, y, rot) in lab.items():
        d = DU[i]
        cv.text(x, y, f'{d["size"]:g}" RD  {ftin(path_len(d))}', 4.6, rot=rot, dy=-4 if rot == 0 else 0, dx=-7 if rot else 0)
    # trunk and mains: sizes and leg dimensions
    XW, YN, XJ, YE, XE = tr[0][0], tr[1][1], tr[2][0], tr[3][1], tr[4][0]
    cv.text(16.0, YN, "18 x 16 SUPPLY TRUNK ON ATTIC DECK, NORTH LEG " + ftin(XJ - XW) + " ON CENTERLINE", 5.4, weight="bold", dy=2, halo=False)
    cv.text(XW, 18.5, "18 x 16, WEST LEG " + ftin(tr[0][1] - YN), 5.2, weight="bold", rot=-90, dx=2, halo=False)
    cv.text(35.6, YE, "18 x 16, EAST LEG " + ftin(XE - XJ), 5.2, weight="bold", dy=2, halo=False)
    cv.note(31.8, 13.4, ["jog " + ftin(YE - YN)], (XJ + 0.6, 14.0), 4.8, "start")
    sm = DU["supply_south_main"]["points"]
    cv.note(-1.0, 30.2, ['12 x 10 SOUTH MAIN', 'in truss bay, ' + ftin(abs(sm[2][1] - sm[1][1]))], (sm[1][0], 30.2), anchor="end")
    km = DU["supply_kitchen_main"]["points"]
    cv.note(13.3, 33.2, ['14 x 8 KITCHEN DUCT on deck', 'against clerestory wall, ' + ftin(km[1][0] - km[0][0]), 'three 8" stubs through wall'], (km[1][0] - 0.3, km[1][1]), anchor="start")
    cv.note(-1.0, 34.3, ['12 x 10 riser', 'truss bay up to deck'], (sm[2][0], sm[2][1]), anchor="end")
    sp = DU["supply_plenum"]["points"]
    cv.note(-1.0, 21.6, ['26 x 24 SUPPLY PLENUM', 'at heat pump discharge'], (sp[0][0] - 0.9, 21.5), anchor="end")
    cv.note(-1.0, 25.6, ['HP-1 heat pump on', '6-1/2" pad, by owner'], (IT["heat_pump"]["at"][0] - 1.7, 25.6), anchor="end")
    cv.note(26.0, 8.2, ["Study register: long throw", "bar type, aimed at window"], None, 4.8, "middle", c="#444")
    cv.note(19.2, 6.8, [S_TAG['s_bath2'] + ' hall bath: 6" drop to a 10 x 2-1/2', 'stack in the wall, LOW register'], (DU["s_bath2"]["points"][-1][0], 10.75), 4.8, "middle")
    # ordinates for register centrelines from the west wall
    xs = [DU[i]["grilles"][0]["at"][0] for i in S_TAG] + [XJ, XE]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO REGISTER CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    cv.text(22, 26.5, "LIVING ROOM IS VAULTED", 4.6, c="#999", dy=14)
    notes = f"""<h3>Supply notes</h3><ol>
<li>Design airflow {SYSTEM_CFM:,} CFM. One 18 x 16 in galvanized trunk on the attic deck, drawn at one size for its whole length. A bidder may offer a reduction on the east leg (about 520 CFM there) if the top stays wide enough to carry the 10 in return and the 6 in exhaust that ride on it.</li>
<li>Every branch has a takeoff with a manual volume damper, reachable from the attic.</li>
<li>Round branches are drawn as rigid pipe. Say in the bid if you price flex.</li>
<li><b class="hl">Truss rule:</b> anything crossing the floor trusses is round, 7 in maximum, through the web openings. Rectangular duct runs along a truss bay only. Runs that cross trusses: {S_TAG["s_living1"]} (2 trusses) and {S_TAG["s_powder"]} (5 trusses).</li>
<li>{S_TAG["s_closet2"]}, {S_TAG["s_closet3"]}, {S_TAG["s_bed2"]}, {S_TAG["s_study"]}, {S_TAG["s_bed1"]}: high sidewall registers through the attic wall into vaulted rooms, on short stubs off the trunk. {S_TAG["s_bath2"]}: low register on a wall stack. {S_TAG["s_kitchen1"]} to {S_TAG["s_kitchen3"]}: stubs through the clerestory wall into the kitchen.</li>
<li>{S_TAG["s_family1"]}, {S_TAG["s_family2"]}: 8 in runs about 19 ft long in one loft floor truss bay to sidewall registers in the family room.</li>
<li>{S_TAG["s_loft"]}: floor register in the loft. {S_TAG["s_living1"]}, {S_TAG["s_living2"]}: sidewall registers in the living room north wall, within the truss depth.</li>
<li>All ducts are inside the insulated shell, so supply duct insulation is not required by code. Wrap the kitchen duct and its three stubs (R-6) because makeup air enters there.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("supply")}{notes}</div>'
    sheet("M-1", "Supply air plan", body, '1/4" = 1\'-0"')

# ============================================================ M-2 return
def sheet_return():
    cv = new_plan(); plan_base(cv, rooms=False)
    all_ducts(cv, "ret"); equip(cv, ghost_erv=True)
    off = {("return_main", 0): (2.2, 0.0), ("return_study_high", 0): (-0.4, -1.6), ("return_study", 0): (0.6, -2.8), ("return_bed2", 0): (1.5, -1.6),
           ("return_bed23", 0): (0.9, 2.3), ("return_bed23", 1): (-1.6, 2.0), ("return_bed1", 0): (-1.0, -1.7), ("return_bed1", 1): (-0.6, -2.6)}
    for ik, tg in R_TAG.items():
        g = DU[ik[0]]["grilles"][ik[1]]
        draw_grille(cv, g, kind="return")
        dx, dy = off.get(ik, (1.5, 1.0))
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    tu = DU["transfer_utility"]["grilles"][0]
    draw_grille(cv, tu, kind="return"); cv.tag(tu["at"][0] + 1.6, tu["at"][1] + 1.5, "T1", (tu["at"][0], tu["at"][1]))
    b1 = DU["return_bed1"]["points"]
    cv.text(17, b1[5][1], '10" RD MASTER BEDROOM RETURN, RIDES ON TOP OF THE SUPPLY TRUNK', 5.2, weight="bold", dy=10.5)
    cv.note(44.6, 19.3, ['50 x 10 header box', 'over two wall stacks,', 'above the trunk'], (DU["return_bed1_head"]["points"][0][0] + 1.5, 15.6), anchor="end")
    cv.note(17.5, 20.2, ['6" flex STUDY LOW RETURN', 'through 14 trusses, ' + ftin(path_len(DU["return_study"]))], (17.5, 17.3), anchor="start")
    cv.note(9.6, 17.6, ['10" flex in one truss bay,', ftin(path_len(DU["return_bed23"])) + ', up into the bottom', 'of the main return trunk'], (7.99, 17.6), anchor="start")
    cv.note(-1.0, 12.6, ['6" flex branches cross', 'one truss each into the 10"'], (6.9, 12.9), anchor="end")
    md = DU["return_main_deck"]["points"]
    cv.note(13.2, 26.4, ['34 x 14 lined trunk on deck', '14 x 36 lined drop box', '34 x 20 grille, high on wall'], (9.0, 25.6), anchor="start")
    cv.note(-1.0, 24.0, ['14 x 24 RETURN PLENUM', 'along 18 x 36 filter rack'], (DU["return_plenum"]["points"][0][0], 24.4), anchor="end")
    cv.note(-1.0, 16.5, ['10" drops off the trunk top', 'to the deck, runs south', 'to the return plenum'], (b1[7][0], 16.5), anchor="end")
    cv.note(25.6, 7.4, ['R2: 22 x 4-1/2 high grille,', '20 x 4 flat boot into the 10" return'], (25.6, 10.4), 4.8, "middle")
    xs = [DU[i]["grilles"][k]["at"][0] for i, k in R_TAG] + [tu["at"][0]]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO GRILLE CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    notes = """<h3>Return notes</h3><ol>
<li><b>Main return (R1):</b> 34 x 20 in grille high on the main hall wall above the attic deck, over the utility room door. Lined 14 x 36 in drop box and lined 34 x 14 in trunk on the deck to the return plenum. 1 in acoustic liner. Three turns between grille and filter, on purpose, for quiet.</li>
<li><b>Closed rooms have ducted returns.</b> Low 14 x 8 in grilles (centerline 12 in above the floor) with a 12 x 2-1/2 in stack up a 2x4 stud bay: R3 to R8. Six return stacks in all.</li>
<li>Each north wall stack ends in a <b>stack head</b> on the top plate: a sheet metal box about 12 x 4 in with a round collar on its south face. See detail F on M-5.</li>
<li><b class="hl">Stacks pass through bearing top plates.</b> Each slot is about 12 in wide between trusses and gets a 16 ga strap across the plate. Framer and truss supplier to sign off before cutting.</li>
<li><b>Master bedroom:</b> two stacks rise the full wall height into a 50 x 10 in header box above the supply trunk, then one 10 in round rides on top of the trunk, drops to the deck and runs to the return plenum. It crosses no trusses.</li>
<li><b>Study:</b> R2 high grille with a flat boot into the master bedroom return, plus R3 low stack with a 6 in flex home run through 14 truss web openings.</li>
<li><b>T1:</b> utility room 12 x 12 in ceiling transfer grille, lined sleeve in one truss bay, 12 x 12 in grille in the attic deck.</li>
<li>Return flex is drawn R-6 insulated flex, pulled tight, supported every 4 ft.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("ret")}{notes}</div>'
    sheet("M-2", "Return air plan", body, '1/4" = 1\'-0"')

# ============================================================ M-3 ventilation
def sheet_vent():
    cv = new_plan(); plan_base(cv, rooms=False)
    all_ducts(cv, "vent"); equip(cv)
    off = {"ex_bath1": (-1.8, 1.2), "ex_bath2": (-1.3, -1.6), "ex_powder": (2.3, 0.6), "ex_litter": (2.6, -0.9)}
    for i, tg in X_TAG.items():
        g = DU[i]["grilles"][0]
        draw_grille(cv, g, kind="exhaust")
        dx, dy = off[i]
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    for i in ("mua_fan", "mua_damper", "mua_filter", "mua_backdraft"):
        it = IT[i]; cv.rect(it["at"][0] - 0.45, it["at"][1] - 0.6, it["at"][0] + 0.45, it["at"][1] + 0.6, 0.8, "#000", "#fff")
    em = DU["ex_main"]["points"]; ew = DU["ex_main_w"]["points"]
    cv.text(13, ew[1][1], '8" RD EXHAUST MAIN, RIDES ON TOP OF THE SUPPLY TRUNK', 5.2, weight="bold", dy=-7)
    cv.text(34.5, em[3][1], '6" RD EXHAUST MAIN ON TRUNK TOP', 5.0, weight="bold", dy=-7)
    cv.note(44.6, 24.5, ['E1: 6" in one loft floor', 'truss bay, ' + ftin(path_len(DU["ex_bath1"])) + ',', 'then up onto the deck'], (39.99, 23.5), anchor="end")
    cv.note(23.4, 9.6, ['6" increases to 8" here'], (22.3, 11.5), 4.8, "start")
    cv.note(-1.0, 22.9, ['WC-2: 8" ERV exhaust hood'], (0, IT["erv"]["at"][1] - 6.7 if False else DU["erv_wall_1"]["points"][-1][1]), anchor="end")
    cv.note(-1.0, 33.7, ['WC-1: 12" shared intake hood,', '12 x 10 x 8 wye just inside'], (0, DU["fresh_air_shared"]["points"][0][1]), anchor="end")
    cv.note(-1.0, 27.4, ['8" insulated ERV exhaust', 'along the west wall, ' + ftin(path_len(DU["erv_wall_1"]))], (0.85, 27.4), anchor="end")
    cv.note(-1.0, 19.2, ['8" exhaust main and 8" fresh', 'air side by side over the', 'heat pump (fresh air east)'], (3.06, 22.0), anchor="end")
    cv.note(13.2, 31.6, ['10" MAKEUP AIR, insulated, ' + ftin(path_len(DU["mua"])), 'fan, damper, filter, backdraft damper in line', 'one elbow down into the kitchen duct', 'see enlarged plan M-4 and section C on M-6'], (8.2, 33.5), anchor="start")
    cv.note(13.2, 29.0, ['E3: 4" powder room exhaust, ' + ftin(path_len(DU["ex_powder"]))], (5.6, 32.2), anchor="start")
    cv.note(13.2, 21.4, ['E4: 4" litter box exhaust with a', '20 CFM constant airflow regulator'], (5.4, 23.15), anchor="start")
    cv.note(13.2, 26.6, ['Water heater air: two 8" insulated flex', 'ducts up to the deck, open ended.', 'Must not tie into any other duct.'], (8.2, 27.0), anchor="start")
    cv.note(13.2, 23.6, ['ERV-1: four ports on TOP. Which port is', 'which, and the duct to each: sheet M-10.'], (IT["erv"]["at"][0] + 0.9, IT["erv"]["at"][1] + 0.4), 5.0, "start", c=COL["hl"], weight="bold")
    xs = [DU[i]["grilles"][0]["at"][0] for i in X_TAG]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO GRILLE CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    notes = """<h3>Ventilation notes</h3><ol>
<li><b>ERV-1</b> (65 to 210 CFM class, top port model: four 6 in ports on top, hung level on chains just above the deck, access door to the south) is the whole house ventilator and the only bathroom exhaust. There are no bath fans.</li>
<li><b>Exhaust pickups:</b> E1 master bath, E2 hall bath, E3 powder room, E4 utility room (litter box). 20 CFM each all the time, more on boost. E1, E2 and E3 are <b>round adjustable exhaust valves</b> (metal, screw in center cone), not rectangular grilles: each bathroom is set to 20 CFM at its valve, from inside the room. E4 is a 6 x 6 filter grille with a 20 CFM constant airflow regulator in its duct.</li>
<li><b>Exhaust main:</b> 6 in from the master bath, 8 in from the hall bath to the ERV. It lies on top of the supply trunk and crosses no trusses.</li>
<li><b>Fresh air:</b> 8 in from the ERV, north over the heat pump beside the exhaust main, into the top of the supply trunk about 2-1/2 ft past the plenum (clear of the electric heater). No added backdraft damper: the ERV has motorized dampers at its ports. Blower interlock wire from ERV to heat pump.</li>
<li><b>Outdoor side:</b> 8 in exhaust to hood WC-2 and 8 in intake from the shared 12 in hood WC-1. Both insulated R-8 with the vapor jacket outside. The exhaust rises, passes over the intake port, and runs north along the west wall. The intake leaves the wye, runs a short way north and angles 45 degrees to its port. The two hoods are 10 ft 10 in apart. Slope the exhaust duct slightly down to its hood.</li>
<li><b>Range hood makeup air:</b> about 600 CFM. 10 in insulated duct from the shared hood, straight east above the kitchen duct: inline fan, motorized damper, 16 x 25 x 4 filter cabinet, backdraft damper, one elbow down into the top of the 14 x 8 kitchen duct. The hood's pressure switch opens the damper and starts the fan. It does not start the blower.</li>
<li><b>Range hood exhaust</b> (not in this plan area): 3-1/4 x 10 in duct, about 2 ft with one flat elbow, from the hood insert straight out the west wall of the kitchen to a wall cap about 7 ft above the floor.</li>
<li>Three boost timers (one per bathroom) and low voltage wiring are listed on M-9 as work to confirm.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("exhaust")}{notes}</div>'
    sheet("M-3", "Ventilation plan: ERV, bath exhaust, makeup air", body, '1/4" = 1\'-0"')

# ============================================================ M-4 enlarged mechanical area
def sheet_mech():
    cv = Cv(-6.5, 10.6, 19.6, 36.35, 0.375)
    plan_base(cv, rooms=False)
    order = sorted(E["ducts"], key=lambda d: (max(p[2] for p in d["points"])))
    for d in order: draw_duct(cv, d, COL.get(sysof(d), "#ddd"))
    hp = draw_item_box(cv, IT["heat_pump"]); cv.text((hp[0] + hp[2]) / 2, (hp[1] + hp[3]) / 2 + 0.6, "HP-1", 7, weight="bold")
    ev = draw_item_box(cv, IT["erv"], fill="#fff"); cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, "ERV-1", 6.4, weight="bold", dy=2)
    for d in E["ducts"]:
        for g in d.get("grilles", []):
            if cv.x0 < g["at"][0] < cv.x1 and cv.y0 < g["at"][1] < cv.y1: draw_grille(cv, g, kind="supply" if d["type"] == "supply" else "ret")
    names = {"mua_fan": "F-1 FAN", "mua_damper": "MD-1", "mua_filter": "FB-1 FILTER", "mua_backdraft": "BD-1"}
    lens = {"mua_fan": 20, "mua_damper": 12, "mua_filter": 9, "mua_backdraft": 8}; wid = {"mua_fan": 13.5, "mua_damper": 11, "mua_filter": 18, "mua_backdraft": 11}
    for k, (i, nm) in enumerate(names.items()):
        it = IT[i]; x, y = it["at"][0], it["at"][1]
        cv.rect(x - lens[i] / 24, y - wid[i] / 24, x + lens[i] / 24, y + wid[i] / 24, 0.9, "#000", "#fff")
        cv.note(x + 0.2, 32.75 - (k % 2) * 0.5, nm, (x, y - wid[i] / 24), 5.2, "middle", weight="bold")
    # dimensions
    W = T
    hpx0, hpx1, hpy0, hpy1 = hp
    cv.dim((W, hpy1 + 0.0), (hpx0, hpy1 + 0.0), 0.0001, None); cv.text((W + hpx0) / 2, hpy1, "SERVICE AISLE", 4.4, dy=7, c="#444")
    cv.dim((hpx1 + 1.6, hpy0), (hpx1 + 1.6, hpy1), 5.3, "HEAT PUMP 4'-8\"", side=-1)
    cv.dim((hpx1 + 1.6, hpy1), (hpx1 + 1.6, ev[1]), 5.3, None, side=-1)
    cv.dim((hpx1 + 1.6, ev[1]), (hpx1 + 1.6, ev[3]), 5.3, None, side=-1)
    ex_y = DU["erv_wall_1"]["points"][-1][1]; in_y = DU["fresh_air_shared"]["points"][0][1]
    cv.dim((0, ex_y), (0, in_y), -4.6, ftin(in_y - ex_y) + " HOOD TO HOOD")
    cv.text(-5.6, ex_y - 1.0, "WC-2 is " + ftin(ex_y), 4.8, "start", c="#444"); cv.text(-5.6, ex_y - 1.0, "from outside of north wall", 4.8, "start", dy=6.5, c="#444")
    mu = DU["mua"]["points"]
    cv.dim((0, in_y + 0.75), (mu[1][0], in_y + 0.75), 0.0001, None, side=-1) if False else None
    km = DU["supply_kitchen_main"]["points"]
    for k, x in enumerate([DU[f"s_kitchen{n}"]["points"][0][0] for n in (1, 2, 3)] + [mu[1][0]]):
        pass
    xs = [DU[f"s_kitchen{n}"]["points"][0][0] for n in (1, 2, 3)] + [mu[1][0], km[1][0]]
    cv.line((0, 36.0), (km[1][0], 36.0), 0.35)
    for x in [0] + xs:
        cv.line((x, 35.8), (x, 36.2), 0.5)
        if x: cv.text(x, 36.0, ftin(x), 5.0, dy=-3)
    cv.text(-0.3, 36.0, "0", 5, "end", dy=2)
    cv.text(13.0, 36.0, "from outside of west wall: kitchen stubs, makeup air drop, end of kitchen duct", 4.8, "start", dy=2, c="#444")
    rm = DU["return_main_deck"]["points"]
    cv.dim((rm[1][0], rm[0][1] + 17 / 12), (rm[0][0], rm[0][1] + 17 / 12), 0.45, None, side=-1)
    tr = DU["supply_trunk"]["points"]
    # labels
    def n(x, y, lines, to, anchor="start", **kw): cv.note(x, y, lines, to, 5.4, anchor, **kw)
    n(13.0, 12.9, ['18 x 16 SUPPLY TRUNK on deck,', 'north then east. On top of it:', '8" exhaust main (north side)', '10" master bedroom return (south side)'], (9.5, 12.0))
    n(13.0, 15.4, ['10" return comes off the trunk top,', 'down to the deck, south to the plenum'], (5.11, 15.6))
    n(13.0, 17.6, ['8" bottom takeoff to ' + S_TAG['s_bed3'] + ' in the truss bay'], (3.99, 15.2))
    n(13.0, 19.4, ['10" flex return from north and west', 'bedrooms, in one truss bay below deck'], (7.99, 19.0))
    n(-0.6, 20.4, ['26 x 24 SUPPLY PLENUM', '12 x 10 south main drops', 'off its west side into', 'the 2nd truss bay'], (2.3, 21.6), "end")
    n(13.0, 21.6, ['E4 litter box exhaust, 4", regulator CAR-1'], (5.4, 23.15))
    n(13.0, 23.4, ['R1 MAIN RETURN: 34 x 20 grille high on hall wall,', '14 x 36 lined drop box, 34 x 14 lined trunk'], (11.4, 24.3))
    n(13.0, 25.6, ['14 x 24 RETURN PLENUM on 18 x 36 filter rack', '(east side of heat pump)'], (5.4, 25.6))
    n(13.0, 27.3, ['T1 utility transfer: 12 x 12 ceiling grille, lined', 'sleeve in one bay, 12 x 12 deck grille'], (9.9, 27.3))
    n(13.0, 28.9, ['Water heater air, 8" insulated flex x 2 (open ends)'], (8.4, 28.6))
    n(13.0, 30.0, ['E3 powder exhaust 4" on deck, up into exhaust main'], (4.9, 30.3))
    n(-0.6, 24.6, ['Exhaust main 8" at ' + ftin(DU["ex_main_w"]["points"][5][2] - DECK), 'above deck, fresh air 8"', 'beside it (east) at ' + ftin(DU["erv_to_supply"]["points"][1][2] - DECK), 'over the heat pump'], (3.06, 24.8), "end")
    n(-0.6, 18.6, ['Fresh air drops onto the', 'trunk top and enters it', '2-1/2 ft past the plenum'], (DU["erv_to_supply"]["points"][-1][0], DU["erv_to_supply"]["points"][-1][1]), "end")
    n(-0.6, 28.4, ['8" insulated ERV exhaust', 'along wall to WC-2, ' + ftin(DU["erv_wall_1"]["points"][3][2] - DECK), 'above deck'], (1.0, 28.4), "end")
    n(-0.6, 31.6, ['8" insulated ERV intake', 'from the wye, north a short way,', 'then 45 degrees to the ERV'], (1.0, 33.3), "end")
    n(-0.6, 34.6, ['WC-1 12" intake hood', 'and 12 x 10 x 8 wye'], (0.3, in_y), "end")
    n(-0.6, ex_y - 0.3, ['WC-2 8" exhaust hood'], (0, ex_y), "end")
    n(13.0, 33.0, ['10" MAKEUP AIR drops into the top of the', '14 x 8 KITCHEN DUCT (on deck, against wall)'], (mu[1][0], 33.9))
    n(13.0, 34.9, [', '.join(S_TAG[f's_kitchen{k}'] for k in (1, 2, 3)) + ': 8" stubs through clerestory wall'], (10.66, 34.8))
    n(-0.6, 16.6, [S_TAG['s_utility'] + ' utility, ' + S_TAG['s_powder'] + ' powder (6")', 'and ' + S_TAG['s_pantry'] + ' pantry come off', 'the south main below deck'], None, "end", c="#444")
    plan_rooms(cv, 6.0, 36.0); north_arrow(cv, 18.4, 12.0)
    notes = f"""<h3>Mechanical area notes</h3><ol>
<li><b>HP-1:</b> 4 ton nominal horizontal water to air geothermal heat pump (GeoComfort GZT048), right hand return, with a bolt on 15 kW electric heater and an 18 x 36 in filter rack for 2 in filters. Furnished and set by the owner on a 6-1/2 in pad. Supply out the north end, return and filter on the east side, water connections on the south end, 2 ft service aisle along the west wall. Cabinet 21.7 W x 21.2 H x 56 L in. Supply opening 11.6 x 12.5 in.</li>
<li><b class="hl">OPEN: discharge side.</b> The supplier's quote calls the heater package "side discharge". This layout uses the end discharge. Confirm how the heater bolts on before making the supply plenum.</li>
<li><b class="hl">OPEN: unit size.</b> The unit is 4 ton and the ducts are drawn for {SYSTEM_CFM:,} CFM. An independent load check points to 2.5 to 3 tons. Not resolved. Bid the ducts as drawn and note anything you would change if the airflow drops.</li>
<li>Canvas connectors at the supply and return collars.</li>
<li><b>ERV-1</b> is the top port model. It hangs level on chains south of the heat pump (2 ft clear of the heat pump's controls end), underside about {ftin(IT["erv"]["at"][2] - DECK)} above the deck, control box on its west side, access door facing south (13 in clear needed, about 21 in to the makeup air run). House ports on the north side, outdoor ports on the south. All four ducts leave from the top. <b class="hl">Which port is which: M-10.</b></li>
<li>Roof underside is about {ftin(roof(25.2) - DECK)} above the deck at the heat pump and {ftin(roof(12.0) - DECK)} at the north leg of the trunk.</li>
<li>Not drawn, by owner or others: geothermal piping and flow center, secondary drain pan and float switch, condensate line, electrical.</li></ol>
<h3>Color key (this sheet)</h3><div class="key"><span style="background:{COL['supply']}"></span>Supply <span style="background:{COL['ret']}"></span>Return <span style="background:{COL['exhaust']}"></span>Exhaust and fresh air <span style="background:{COL['outdoor']}"></span>Outdoor air, insulated</div>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side">{notes}</div>'
    sheet("M-4", "Enlarged plan: heat pump, ERV and makeup air", body, '3/8" = 1\'-0"')

# ============================================================ sections
def hatch_wall(cv, x0, z0, x1, z1): cv.rect(x0, -z1, x1, -z0, 0.5, "#000", "#8a8a8a")
class Sec(Cv):
    """Section canvas: horizontal = plan y (or x), vertical = height, drawn with z up."""
    def __init__(s, h0, z0, h1, z1, scale): super().__init__(h0, -z1, h1, -z0, scale)
def zdim(cv, h, z0, z1, off, label=None, side=1):
    cv.dim((h, -z0), (h, -z1), off, label if label else ftin(z1 - z0), side=side)
def level_mark(cv, h, z, label, anchor="start"):
    cv.line((h - 0.5, -z), (h + 0.5, -z), 0.5)
    cv.text(h + (0.65 if anchor == "start" else -0.65), -z, label, 5.2, anchor, dy=1.8)
def rnd(cv, h, z, dia, fill, lw=0.8, dash=None):
    cv.circ(h, -z, dia / 24, lw, "#000", fill)
def box(cv, h0, z0, h1, z1, fill="#fff", lw=0.8, dash=None, c="#000"):
    cv.rect(h0, -z1, h1, -z0, lw, c, fill, dash)
def truss_band_long(cv, h0, h1):
    """Floor truss seen from the side (section parallel to the trusses): chords and webs."""
    box(cv, h0, CEIL, h1, CEIL + 1.5 / 12, "#ddd", 0.4); box(cv, h0, DECK - 0.0625 - 1.5 / 12, h1, DECK - 0.0625, "#ddd", 0.4)
    box(cv, h0, DECK - 0.0625, h1, DECK, "#bbb", 0.4)
    h = h0 + 0.3; up = True
    while h + 0.8125 <= h1:
        a = (h, -(CEIL + 1.5 / 12)) if up else (h, -(DECK - 0.0625 - 1.5 / 12))
        b = (h + 0.8125, -(DECK - 0.0625 - 1.5 / 12)) if up else (h + 0.8125, -(CEIL + 1.5 / 12))
        cv.line(a, b, 0.5, "#999"); h += 0.8125; up = not up
def truss_cut(cv, h0, h1):
    """Floor trusses cut across (section across the trusses): chord pairs at 16 in o.c."""
    box(cv, h0, DECK - 0.0625, h1, DECK, "#bbb", 0.4)
    cv.line((h0, -CEIL), (h1, -CEIL), 0.6)
    for xs in TR["xs"][7:8]:
        pass
    x = TR["grid_x0"]
    while x < h1:
        if x > h0:
            box(cv, x - 1.25 / 12, CEIL, x + 1.25 / 12, CEIL + 1.5 / 12, "#999", 0.3); box(cv, x - 1.25 / 12, DECK - 0.0625 - 1.5 / 12, x + 1.25 / 12, DECK - 0.0625, "#999", 0.3)
            cv.line((x, -(CEIL + 1.5 / 12)), (x, -(DECK - 0.0625 - 1.5 / 12)), 0.3, "#999")
        x += TR["spacing_in"] / 12
def roof_line(cv, y0, y1):
    th = 0.896
    cv.pl([(y0, -roof(y0)), (y1, -roof(y1)), (y1, -(roof(y1) + th)), (y0, -(roof(y0) + th))], 0.6, "#000", "#d0d0d0", close=True)

def sec_title(cv, h, z, name, sub):
    cv.text(h, -z, name, 7.5, "start", weight="bold"); cv.text(h, -z, sub, 5.4, "start", dy=8, c="#333")

def section_trunk():
    """A: north to south through the north leg of the trunk at the north bedroom register, looking east."""
    cv = Sec(-2.6, -1.3, 20.5, 16.0, 0.375)
    tr = DU["supply_trunk"]["points"]; YN = tr[1][1]; ZTRC = tr[0][2]
    # shell
    hatch_wall(cv, 0, 0, T, 9.0); roof_line(cv, -1.0, 20.5)
    cv.line((-2.6, 0), (20.5, 0), 1.0); cv.text(-2.3, 0, "FINISHED FLOOR (SLAB) 0'-0\"", 5, "start", dy=7)
    hatch_wall(cv, 10.66, 0, 10.95, roof(10.8))                               # attic wall (bedroom hall north wall carried up)
    truss_band_long(cv, 10.95, 20.5)
    # trunk and what rides on it
    box(cv, YN - 0.75, ZTRC - 8 / 12, YN + 0.75, ZTRC + 8 / 12, COL["supply"])
    cv.text(YN, -(ZTRC), "18 x 16", 5.4, weight="bold", dy=2)
    em = DU["ex_main_w"]["points"][2]; rb = DU["return_bed1"]["points"][5]
    rnd(cv, em[1], em[2], 8, COL["exhaust"]); rnd(cv, rb[1], rb[2], 10, COL["ret"])
    # register stub through the wall
    sb = DU["s_bed2"]["points"]; g = DU["s_bed2"]["grilles"][0]
    box(cv, sb[1][1], sb[0][2] - 0.25, YN - 0.75, sb[0][2] + 0.25, COL["supply"])
    box(cv, g["at"][1] - 0.12, g["at"][2] - 0.25, g["at"][1] + 0.02, g["at"][2] + 0.25, "#000")
    # return stack, head and flex in the truss bay
    box(cv, 10.72, 0.67, 10.9, CEIL + 0.03, COL["ret"], 0.6)
    box(cv, 10.56, 0.67, 10.66, 1.33, "#000")
    box(cv, 10.70, CEIL, 11.03, CEIL + 0.78, COL["ret"], 0.7)
    box(cv, 11.03, ZT - 5 / 12, 20.5, ZT + 5 / 12, COL["ret"], 0.7, dash="3.2 2")
    cv.text(16, -ZT, '10" FLEX RETURN IN TRUSS BAY', 4.8, dy=1.8)
    # room labels and notes
    cv.text(5.2, -4.5, "NORTH BEDROOM (VAULTED)", 5.6, c="#777"); cv.text(15.8, -4.5, "WEST BEDROOM (9 FT CEILING)", 5.6, c="#777")
    cv.text(17.6, -11.7, "CONDITIONED ATTIC", 5.6, c="#777")
    cv.line((10.95, -CEIL), (20.5, -CEIL), 0.6)
    cv.note(7.4, -9.5, ["High sidewall register on a short", "stub straight off the trunk"], (g["at"][1], -g["at"][2] - 0.25), 5.2, "end")
    cv.note(15.2, -13.2, ['10" master bedroom return on trunk top'], (rb[1] + 0.2, -rb[2] - 0.3), 5.2, "start")
    cv.note(8.3, -10.5, ['8" exhaust main on trunk top'], (em[1], -em[2] - 0.33), 5.2, "end")
    cv.note(6.6, -2.7, ["Low return grille 14 x 8,", "12 x 2-1/2 stack in 2x4 wall", "(R5 shown, R3 to R8 similar)"], (10.6, -1.0), 5.2, "end")
    cv.note(13.2, -7.6, ["Stack head on the top plate,", "round collar faces south.", "Plate strapped, see detail F"], (10.9, -(CEIL + 0.5)), 5.2, "start")
    # heights
    zdim(cv, 19.6, 0, CEIL, 0.0001, "9'-0\" CEILING"); zdim(cv, 18.6, CEIL, DECK, 0.0001, "1'-0⅝\"")
    cv.text(20.3, -DECK, "ATTIC DECK " + ftin(DECK, True) + " ABOVE SLAB", 5, "end", dy=-3.5)
    zdim(cv, 8.6, 0, g["at"][2], 0.0001, ftin(g["at"][2]) + " TO REGISTER CL")
    zdim(cv, 9.6, 0, 1.0, 0.0001, "1'-0\"")
    zdim(cv, YN + 2.2, DECK, roof(YN + 2.2), 0.0001, ftin(roof(YN + 2.2) - DECK) + " CLEAR")
    cv.dim((10.95, -DECK - 0.0), (YN - 0.75, -DECK), 1.35, ftin(YN - 0.75 - 10.95), side=-1)
    cv.dim((YN - 0.75, -DECK), (YN + 0.75, -DECK), 1.35, "1'-6\"", side=-1)
    cv.dim((0, 0), (10.95, 0), 1.0, ftin(10.95) + " OUTSIDE OF N. WALL TO ATTIC FACE OF WALL", side=-1)
    zdim(cv, -1.6, 0, 9.0, 0.0001, "9'-0\" N. WALL")
    sec_title(cv, -2.4, 15.6, "A  SECTION AT THE NORTH TRUNK, LOOKING EAST", 'Scale 3/8" = 1\'-0". Cut north to south through register S3 and return R5.')
    return cv

def section_west():
    """B: north to south along the heat pump and ERV, looking west at the wall."""
    cv = Sec(9.0, 7.6, 40.0, 21.6, 0.375)
    roof_line(cv, 9.0, YC2)
    box(cv, YC, CEIL, YC2, roof(YC2), "#8a8a8a", 0.5)                               # clerestory wall
    cv.pl([(YC2, -13.81), (37.5, -(13.81 - 2.34 * 2 / 12))], 0.6)                   # low roof beyond
    hatch_wall(cv, 10.66, 7.6, 10.95, roof(10.8))
    truss_band_long(cv, 10.95, YC)
    cv.line((10.95, -CEIL), (YC, -CEIL), 0.6)
    for y in (22.41, 22.9, 29.03):                                                   # room walls below
        cv.line((y, -7.6), (y, -CEIL), 0.4, "#888")
    for y, nm in ((16.5, "WEST BEDROOM"), (25.9, "UTILITY ROOM"), (31.8, "PANTRY"), (36.4, "KITCHEN")):
        cv.text(y, -8.2, nm, 5.2, c="#777")
    hp = IT["heat_pump"]; hy, hz = hp["at"][1], hp["at"][2]
    box(cv, hy - 28 / 12, DECK, hy + 28 / 12, hz, "#bbb", 0.5)                       # pad
    box(cv, hy - 28 / 12, hz, hy + 28 / 12, hz + 21.2 / 12, COL["equip"], 1.0); cv.text(hy, -(hz + 0.8), "HP-1", 7, weight="bold")
    sp = DU["supply_plenum"]["points"]; box(cv, sp[1][1], DECK, sp[0][1], DECK + 2.0, COL["supply"]); cv.text((sp[0][1] + sp[1][1]) / 2, -(DECK + 1.0), "26x24", 4.6, dy=10)
    tr = DU["supply_trunk"]["points"]; box(cv, tr[1][1] - 0.75, tr[0][2] - 8 / 12, tr[0][1], tr[0][2] + 8 / 12, COL["supply"])
    cv.text(16.4, -tr[0][2], "18 x 16 SUPPLY TRUNK", 5.2, weight="bold", dy=2)
    def run(pts, col, dash=None, op=None):
        cv.pl([(y, -z) for y, z in pts], 8 / 12 * cv.k, "#000", dash=dash); cv.pl([(y, -z) for y, z in pts], 8 / 12 * cv.k - 1.6, col, op=op)
    ev = IT["erv"]; ey, ez = ev["at"][1] - ev["size"][0] / 24, ev["at"][2]; eh, ed = ev["size"][1] / 12, ev["size"][0] / 12
    w1 = DU["erv_wall_1"]["points"]; w0 = DU["erv_wall_0"]["points"]; fs = DU["erv_to_supply"]["points"]; ew = DU["ex_main_w"]["points"]
    fa = DU["fresh_air_shared"]["points"][0]
    run([(w1[2][1], w1[2][2]), (w1[3][1], w1[3][2])], COL["outdoor"], dash="3.2 2", op=0.5)      # exhaust along the wall, beyond
    run([(w0[2][1], w0[2][2]), (w0[3][1], w0[3][2])], COL["outdoor"], dash="3.2 2", op=0.5)      # intake along the wall, beyond
    run([(ew[2][1] - 0.33, ew[2][2])] + [(p[1], p[2]) for p in ew[3:]], COL["exhaust"])          # stale air main into port 1
    run([(p[1], p[2]) for p in fs], COL["exhaust"])                                              # fresh air, stacked above, to the trunk top
    run([(w0[0][1], w0[0][2]), (w0[1][1], w0[1][2]), (w0[2][1], w0[2][2])], COL["outdoor"])                            # risers off the two outdoor ports
    run([(w1[0][1], w1[0][2]), (w1[1][1], w1[1][2])], COL["outdoor"])
    box(cv, ey, ez, ey + ed, ez + eh, "#fff", 1.0); cv.text(ey + ed / 2, -(ez + 0.7), "ERV-1", 6.4, weight="bold")
    for k in range(2): cv.line((ey + 0.15 + k * (ed - 0.3), -(ez + eh)), (ey + 0.15 + k * (ed - 0.3), -(roof(ey + 0.15 + k * (ed - 0.3)))), 0.4, "#555", dash="2 1.5")
    rnd(cv, w1[4][1], w1[4][2], 8, "#fff", 1.2); cv.circ(w1[4][1], -w1[4][2], 0.62, 0.6, "#000")
    rnd(cv, fa[1], fa[2], 12, "#fff", 1.2); cv.circ(fa[1], -fa[2], 0.71, 0.6, "#000"); rnd(cv, fa[1], fa[2], 10, COL["outdoor"], 0.8)
    km = DU["supply_kitchen_main"]["points"][0]; box(cv, km[1] - 7 / 12, km[2] - 4 / 12, km[1] + 7 / 12, km[2] + 4 / 12, COL["supply"])
    # notes
    cv.note(20.0, -20.6, ['WC-2: 8" ERV exhaust hood'], (w1[4][1], -w1[4][2] - 0.6), 5.2, "middle")
    cv.note(31.0, -20.9, ['WC-1: 12" shared intake hood,', '10" makeup air runs east from it (toward viewer)'], (fa[1], -fa[2] - 0.7), 5.2, "end")
    cv.note(24.6, -17.6, ['8" fresh air to the supply trunk,', 'beside and above the 8" exhaust main'], (25.4, -fs[2][2] - 0.33), 5.2, "middle")
    cv.note(15.0, -15.6, ['Fresh air enters the trunk top', ftin(sp[1][1] - fs[-1][1]) + ' past the plenum'], (fs[-1][1], -(fs[-2][2] + 0.33)), 5.2, "middle")
    cv.note(35.6, -16.4, ['Outdoor ducts (insulated):', 'exhaust runs north on the', 'west wall beyond, intake', 'angles south to hood WC-1'], (w1[1][1] + 0.3, -(w1[1][2] - 0.2)), 5.0, "start")
    cv.text(km[1] + 7 / 12, -(km[2] + 0.62), "14 x 8 KITCHEN DUCT", 4.6, "end")
    cv.text(12.4, -18.2, "CONDITIONED ATTIC, LOOKING AT THE WEST WALL", 5.6, "start", c="#777")
    cv.text(11.2, -DECK, "ATTIC DECK " + ftin(DECK, True) + " ABOVE SLAB", 5, "start", dy=-3)
    zdim(cv, w1[4][1] - 1.3, DECK, w1[4][2], 0.0001, ftin(w1[4][2] - DECK) + " TO CL")
    zdim(cv, 33.05, DECK, fa[2], 0.0001, ftin(fa[2] - DECK) + " TO CL")
    zdim(cv, 27.9, DECK, ew[5][2], 0.0001, ftin(ew[5][2] - DECK) + " TO CL")
    cv.text(12.4, -17.7, "Deck to roof underside at the supply plenum: " + ftin(roof(19.4) - DECK), 5.0, "start", c="#777")
    cv.dim((hy + 28 / 12, -(DECK + 0.9)), (ey, -(DECK + 0.9)), -0.0001, "2'-0\"")
    cv.dim((w1[4][1], -19.2), (fa[1], -19.2), 0.0001, ftin(fa[1] - w1[4][1]) + " HOOD TO HOOD")
    sec_title(cv, 9.2, 21.2, "B  SECTION AT THE HEAT PUMP AND ERV, LOOKING WEST", 'Scale 3/8" = 1\'-0". Cut north to south through the mechanical area. Wall hoods and the two wall runs (dashed) are on the west wall beyond.')
    return cv

def section_mua():
    """C: west to east along the makeup air run, looking north."""
    cv = Sec(-3.4, 8.0, 14.2, 17.3, 0.375)
    # shell
    box(cv, 0, 8.0, T, 16.3, "#8a8a8a", 0.5)
    truss_cut(cv, T, 12.12); box(cv, 12.12, 8.0, 12.5, 16.3, "#a8a8a8", 0.5)
    for x in (5.6,): cv.line((x, -8.0), (x, -CEIL), 0.4, "#888")
    cv.text(3.0, -8.4, "PANTRY", 5.2, c="#777"); cv.text(8.8, -8.4, "POWDER ROOM", 5.2, c="#777"); cv.text(13.4, -8.4, "HALL", 5.2, c="#777")
    sm = DU["supply_south_main"]["points"]; box(cv, sm[1][0] - 0.5, ZT - 5 / 12, sm[1][0] + 0.5, ZT + 5 / 12, COL["supply"]); cv.line((sm[1][0] - 0.5, -(ZT - 5 / 12)), (sm[1][0] + 0.5, -(ZT + 5 / 12)), 0.4)
    km = DU["supply_kitchen_main"]["points"]; box(cv, km[0][0] - 0.5, km[0][2] - 4 / 12, km[1][0], km[0][2] + 4 / 12, COL["supply"])
    for n in (1, 2, 3):
        x = DU[f"s_kitchen{n}"]["points"][0][0]; rnd(cv, x, km[0][2], 8, "#fff", 0.6); cv.text(x, -(km[0][2]), S_TAG[f"s_kitchen{n}"], 4.6, weight="bold", dy=1.6)
    w0 = DU["erv_wall_0"]["points"]
    # shared hood, stub, wye, makeup air run
    fa = DU["fresh_air_shared"]["points"]; mu = DU["mua"]["points"]; z = mu[0][2]
    box(cv, -0.8, z - 0.71, 0, z + 0.71, "#fff", 1.0); cv.pl([(-0.8, -(z + 0.71)), (-0.1, -(z + 0.71)), (-0.8, -(z - 0.5))], 0.5)
    box(cv, 0, z - 0.5, 1.15, z + 0.5, COL["outdoor"])
    cv.pl([(1.15, -(z + 0.5)), (1.9, -(z + 5 / 12)), (1.9, -(z - 5 / 12)), (1.15, -(z - 0.5))], 0.8, "#000", COL["outdoor"], close=True)
    pts = [(1.9, z), (mu[1][0], z), (mu[2][0], mu[2][2])]
    cv.pl([(x, -zz) for x, zz in pts], 10 / 12 * cv.k, "#000"); cv.pl([(x, -zz) for x, zz in pts], 10 / 12 * cv.k - 1.6, COL["outdoor"])
    parts = [("mua_fan", 20, 13.5, "F-1", "inline fan"), ("mua_damper", 12, 11.5, "MD-1", "motorized damper"), ("mua_filter", 9, 27, "FB-1", "filter cabinet"), ("mua_backdraft", 8, 11.5, "BD-1", "backdraft damper")]
    for i, ln, ht, tg, nm in parts:
        x = IT[i]["at"][0]
        box(cv, x - ln / 24, z - ht / 24, x + ln / 24, z + ht / 24, "#fff", 1.0)
        cv.text(x, -z, tg, 5.6, weight="bold", dy=2)
        cv.note(x, -(15.75 if i != "mua_filter" else 16.05), [nm], (x, -(z + ht / 24)), 5.2, "middle")
    # dimensions
    cv.line((0, -11.5), (mu[1][0], -11.5), 0.35)
    for x in [0] + [IT[i]["at"][0] for i, *_ in parts] + [mu[1][0]]:
        cv.line((x, -11.35), (x, -11.65), 0.5)
        if x: cv.text(x, -11.5, ftin(x), 5.0, dy=-3)
    cv.text(-0.3, -11.5, "0 (outside of wall)", 5, "end", dy=2)
    zdim(cv, -1.9, DECK, z, 0.0001, ftin(z - DECK) + " TO CL")
    zdim(cv, 13.4, DECK, w0[1][2], 0.0001, ftin(w0[1][2] - DECK)) if False else None
    cv.text(-3.2, -DECK, "ATTIC DECK", 5, "start", dy=-3)
    cv.note(-0.6, -9.4, ['12 x 10 south main', 'in the 2nd truss bay'], (sm[1][0] - 0.4, -ZT), 5.2, "end")
    cv.circ(w0[-1][0], -z, 4 / 12, 0.9, "#000", "#fff"); cv.circ(w0[-1][0], -z, 0, 0, "#000", "#000", r_pt=1.2)
    cv.note(4.4, -12.4, ['8" insulated ERV intake leaves the', 'wye here and runs north to the ERV'], (w0[-1][0], -(z - 0.33)), 5.2, "start")
    cv.note(12.0, -13.2, ['One 10" elbow down into the', 'top of the 14 x 8 kitchen duct'], (mu[1][0] + 0.2, -12.2), 5.2, "start") if False else None
    cv.text(mu[1][0] + 0.6, -12.6, 'One 10" elbow, drop into', 5.2, "start"); cv.text(mu[1][0] + 0.6, -12.6, 'the top of the kitchen duct', 5.2, "start", dy=7)
    cv.note(-1.2, -15.9, ['WC-1: 12" intake hood', '12 x 10 x 8 wye inside'], (-0.4, -(z + 0.71)), 5.2, "end")
    cv.text(6.9, -(km[0][2]) , "14 x 8 KITCHEN DUCT ON DECK", 4.8, dy=1.6) if False else None
    cv.text(8.7, -(km[0][2] - 0.62), "14 x 8 KITCHEN DUCT ON DECK, AGAINST THE CLERESTORY WALL", 4.6, "middle") if False else None
    sec_title(cv, -3.2, 17.1, "C  SECTION ALONG THE MAKEUP AIR RUN, LOOKING NORTH", 'Scale 3/8" = 1\'-0". Cut west to east just north of the clerestory wall. Floor trusses are cut across (16 in o.c.).')
    return cv

def section_return():
    """D: west to east through the main return, looking north."""
    cv = Sec(-3.4, 7.2, 18.2, 16.0, 0.375)
    box(cv, 0, 7.2, T, 15.2, "#8a8a8a", 0.5)
    truss_cut(cv, T, 12.12)
    box(cv, 12.12, 0, 12.5, DECK + 0.02, "#a8a8a8", 0.5)                          # hall wall below the grille
    g = DU["return_main"]["grilles"][0]; gz0, gz1 = g["at"][2] - g["size"][1] / 24, g["at"][2] + g["size"][1] / 24
    box(cv, 12.12, gz1, 12.5, 15.2, "#a8a8a8", 0.5)
    box(cv, 12.42, gz0, 12.56, gz1, "#000")
    cv.text(15.4, -9.0, "MAIN HALL (VAULTED)", 5.2, c="#777"); cv.text(6.5, -8.0, "UTILITY ROOM", 5.2, c="#777")
    hp = IT["heat_pump"]; hx, hz = hp["at"][0], hp["at"][2]
    box(cv, hx - 21.7 / 12, DECK, hx, hz, "#bbb", 0.5); box(cv, hx - 21.7 / 12, hz, hx, hz + 21.2 / 12, COL["equip"], 1.0); cv.text(hx - 0.9, -(hz + 0.8), "HP-1", 6.4, weight="bold")
    rp = DU["return_plenum"]["points"][0]; box(cv, rp[0] - 7 / 12, DECK, rp[0] + 7 / 12, DECK + 2.0, COL["ret"]); cv.text(rp[0], -(DECK + 1.0), "RETURN", 4.4, rot=-90, dx=1.5);
    md = DU["return_main_deck"]["points"]; box(cv, md[1][0], md[0][2] - 7 / 12, md[0][0], md[0][2] + 7 / 12, COL["ret"])
    cv.rect(md[1][0] + 0.05, -(md[0][2] + 7 / 12 - 0.083), md[0][0], -(md[0][2] - 7 / 12 + 0.083), 0.3, "#555", "none", dash="2 1.5")
    cv.text((md[0][0] + md[1][0]) / 2, -md[0][2], "34 x 14 LINED TRUNK", 5.2, weight="bold", dy=2)
    rr = DU["return_main_riser"]["points"]; box(cv, rr[0][0] - 7 / 12, DECK + 0.02, rr[0][0] + 7 / 12 + 0.02, rr[0][2], COL["ret"])
    cv.rect(rr[0][0] - 7 / 12 + 0.083, -(rr[0][2] - 0.083), rr[0][0] + 7 / 12 - 0.06, -(DECK + 0.1), 0.3, "#555", "none", dash="2 1.5")
    box(cv, rr[0][0] + 7 / 12, gz0, 12.42, gz1, COL["ret"])
    # air path
    pth = [(13.6, g["at"][2]), (11.2, g["at"][2]), (11.0, md[0][2] + 0.1), (6.2, md[0][2]), (5.2, md[0][2] + 0.6), (4.45, md[0][2] + 0.6)]
    cv.pl([(x, -z) for x, z in pth], 0.9, COL["hl"], dash="4 2")
    X, Y = cv.X(4.45), cv.Y(-(md[0][2] + 0.6)); cv.el.append(f'<polygon points="{X - 5},{Y} {X + 1},{Y - 2.6} {X + 1},{Y + 2.6}" fill="{COL["hl"]}"/>')
    # ducts over the heat pump and beyond
    ew = DU["ex_main_w"]["points"][5]; fs = DU["erv_to_supply"]["points"][1]
    rnd(cv, ew[0], ew[2], 8, COL["exhaust"]); rnd(cv, fs[0], fs[2], 8, COL["exhaust"])
    w1 = DU["erv_wall_1"]["points"][3]; rnd(cv, w1[0], w1[2], 8, COL["outdoor"])
    b23 = DU["return_bed23"]["points"][-1]; rnd(cv, b23[0], ZT, 10, COL["ret"], dash="3 2")
    cv.pl([(b23[0] - 5 / 12, -(ZT + 0.2)), (b23[0] - 5 / 12, -(DECK + 0.03))], 0.6); cv.pl([(b23[0] + 5 / 12, -(ZT + 0.2)), (b23[0] + 5 / 12, -(DECK + 0.03))], 0.6)
    # notes and heights
    cv.note(15.6, -14.6, ["R1: 34 x 20 return grille", "on the main hall wall"], (12.56, -(gz1 - 0.3)), 5.2, "middle")
    cv.note(11.2, -14.9, ["14 x 36 lined drop box", "on the deck behind the wall"], (rr[0][0], -(rr[0][2] - 0.4)), 5.2, "middle")
    cv.note(2.2, -8.75, ["14 x 24 return plenum", "on the 18 x 36 filter rack"], (rp[0], -(DECK + 0.3)), 5.2, "middle")
    cv.note(7.0, -15.2, ['8" fresh air (upper, east) beside the 8"', 'exhaust main (lower), above the heat pump'], (fs[0] + 0.33, -fs[2]), 5.2, "middle")
    cv.note(-1.2, -13.6, ['8" insulated ERV', 'exhaust on the wall'], (w1[0] - 0.33, -w1[2]), 5.2, "end")
    cv.note(8.4, -8.3, ['10" and 6" flex returns come up', 'through the deck into the trunk bottom'], (b23[0] + 0.3, -(ZT + 0.2)), 5.2, "start")
    zdim(cv, 13.5, DECK, gz0, 0.0001, ftin(gz0 - DECK)); zdim(cv, 13.5, gz0, gz1, 0.0001, "1'-8\"")
    zdim(cv, 17.2, 7.2, DECK, 0.0001, None) if False else None
    cv.text(14.3, -DECK, "ATTIC DECK " + ftin(DECK, True) + " ABOVE SLAB", 5, "start", dy=-3)
    cv.dim((md[1][0], -DECK), (md[0][0], -DECK), 0.75, None, side=-1) if False else None
    cv.dim((T, -(hz + 21.2 / 12 + 0.0)), (hx - 21.7 / 12, -(hz + 21.2 / 12)), -0.0001, "2'-0\" AISLE") if False else None
    cv.dim((T, -DECK), (hx - 21.7 / 12, -DECK), -0.5, "2'-0\" AISLE")
    sec_title(cv, -3.2, 15.8, "D  SECTION AT THE MAIN RETURN, LOOKING NORTH", 'Scale 3/8" = 1\'-0". Cut west to east through the hall grille, drop box, lined trunk, return plenum and heat pump. Red dashes: air path, three turns.')
    return cv

def detail_truss():
    cv = Sec(-1.6, -0.75, 4.2, 1.9, 1.0)
    d = TR["depth_in"] / 12
    box(cv, -1.2, 0, 3.9, 1.5 / 12, "#ddd", 0.6); box(cv, -1.2, d - 1.5 / 12, 3.9, d, "#ddd", 0.6)
    box(cv, -1.2, d, 3.9, d + 0.0625, "#bbb", 0.4)
    h = -1.2 + 0.1; up = True; tri = []
    while h < 3.9:
        a = (h, 1.5 / 12) if up else (h, d - 1.5 / 12); b = (h + 0.8125, d - 1.5 / 12) if up else (h + 0.8125, 1.5 / 12)
        cv.pl([(a[0] - 0.03, -a[1]), (b[0] - 0.03, -b[1]), (b[0] + 0.03, -b[1]), (a[0] + 0.03, -a[1])], 0.5, "#000", "#ddd", close=True)
        tri.append((a, b)); h += 0.8125; up = not up
    cx = tri[2][1][0]                                   # under an apex... centre of a downward base triangle
    cz = 1.5 / 12 + 0.32
    cv.circ(tri[3][0][0] if False else tri[2][0][0] + 0.8125, -(1.5 / 12 + 3.7 / 12), 3.5 / 12, 1.0, COL["hl"], "#fff")
    cv.text(tri[2][0][0] + 0.8125, -(1.5 / 12 + 3.7 / 12), '7" MAX', 5.6, weight="bold", dy=2, c=COL["hl"])
    zdim(cv, -1.35, 0, d, 0.0001, '11⅞"')
    cv.dim((tri[2][0][0], -0.0), (tri[2][0][0] + 1.625, 0), 0.22, '19½" inside base', side=-1)
    cv.note(2.6, -1.72, ['Web opening measured on site:', '19-1/2 base, 13 legs, 8-1/2 high.', 'A 7.4 in circle fits.'], None, 5.2, "start") if False else None
    sec_title(cv, -1.5, 1.82, "E  FLOOR TRUSS WEB OPENING", 'Scale 1" = 1\'-0". 11-7/8 in open web trusses, 16 in o.c., 2-1/2 in chords.')
    return cv

def detail_stack():
    cv = Sec(8.9, -0.6, 15.4, 11.3, 0.5)
    cv.line((8.9, 0), (15.4, 0), 1.0)
    box(cv, 10.66, 0, 10.71, CEIL, "#eee", 0.4); box(cv, 10.90, 0, 10.95, CEIL, "#eee", 0.4)      # drywall
    box(cv, 10.71, CEIL - 0.25, 10.90, CEIL, "#c9a26b", 0.5)                                        # double top plate
    box(cv, 10.71, 0, 10.90, 0.125, "#c9a26b", 0.5)
    box(cv, 10.66, CEIL, 10.95, 10.6, "#a8a8a8", 0.4)                                               # wall above (vaulted room side)
    truss_band_long(cv, 10.95, 13.6); cv.line((10.95, -CEIL), (13.6, -CEIL), 0.6)
    box(cv, 10.74, 0.67, 10.87, CEIL + 0.02, COL["ret"], 0.8)                                       # stack through the plate
    box(cv, 10.72, CEIL, 11.05, CEIL + 0.8, COL["ret"], 0.9)                                        # head
    box(cv, 11.05, ZT - 0.25, 13.6, ZT + 0.25, COL["ret"], 0.8, dash="3.2 2")
    box(cv, 10.56, 0.67, 10.66, 1.33, "#000")
    cv.rect(10.69, -(CEIL + 0.03), 10.92, -(CEIL - 0.28), 1.0, COL["hl"], "none")
    cv.note(12.0, -8.2, ["Slot through the double top plate,", "about 12 in wide between trusses.", "16 ga strap across the plate each side."], (10.92, -(CEIL - 0.12)), 5.2, "start", c=COL["hl"])
    cv.note(12.0, -10.5, ["Stack head: about 12 x 4 in box", "on the plate, 8 to 11 in tall,", "round collar on its south face"], (10.95, -(CEIL + 0.7)), 5.2, "start")
    cv.note(12.3, -9.2, ['6" or 10" round in the truss bay'], None, 5.2, "start") if False else None
    cv.note(12.0, -4.6, ["12 x 2-1/2 in stack in the", "2x4 stud bay, about 8 ft"], (10.87, -4.6), 5.2, "start")
    cv.note(12.0, -1.6, ["14 x 8 in grille with a wall stack boot,", "centerline 12 in above the floor"], (10.66, -1.0), 5.2, "start")
    cv.text(9.7, -5.0, "ROOM", 5.2, c="#777"); cv.text(12.6, -6.4, "HALL OR ROOM", 5.2, c="#777") if False else None
    zdim(cv, 9.9, 0, 1.0, 0.0001, "1'-0\""); zdim(cv, 9.3, 0, CEIL, 0.0001, "9'-0\"")
    sec_title(cv, 9.0, 11.1, "F  LOW RETURN STACK", 'Scale 1/2" = 1\'-0". Typical of R3 to R6. R7 and R8 rise to a header box.')
    return cv

def sheet_sections():
    a, b, c, d, e, f = section_trunk(), section_west(), section_mua(), section_return(), detail_truss(), detail_stack()
    cap = '<p class="cap"><b class="hl">Truss rule.</b> Web triangle measured on site: 19-1/2 in base, 13 in legs, 8-1/2 in high. A 7.4 in circle fits, so round duct across the trusses is 7 in maximum (6 in passes easily). Need more air: add a second run. Truss supplier to confirm before 7 in is used.</p>'
    body = f'<div class="secs"><div class="row">{a.svg()}<div class="col">{e.svg()}{cap}{f.svg()}</div></div></div>'
    sheet("M-5", "Section A, truss and return stack details", body, "As noted")
    body = f'<div class="secs"><div class="row">{b.svg()}</div><div class="row">{c.svg()}{d.svg()}</div></div>'
    sheet("M-6", "Sections B, C and D", body, "As noted")

def mount(g, d):
    wl = g.get("wall"); z = g["at"][2]
    if not wl:
        if z > DECK - 0.1: return "Floor (loft)", "in loft floor"
        return "Ceiling", "9'-0\" ceiling"
    if z < 3: return "Low sidewall", f"CL {ftin(z)} AFF"
    return "High sidewall", f"CL {ftin(z)} AFF"
def where(d):
    runs, risers = segs_xy(d); lv = Counter()
    for r in runs:
        for a, b in zip(r, r[1:]): lv[level((a[2] + b[2]) / 2)] += math.dist(a, b)
    out = []
    if lv["deck"] > 0.3: out.append("on deck")
    if lv["truss"] > 0.3: out.append("in trusses")
    if any(min(a[2], b[2]) < CEIL - 1 for a, b in risers): out.append("wall stack")
    return ", ".join(out) or "stub"
SRC = {"supply_trunk": "Trunk", "supply_south_main": "South main", "supply_kitchen_main": "Kitchen duct"}
def tbl(head, rows, cls=""):
    return f'<table class="{cls}"><thead><tr>' + "".join(f"<th>{h_}</th>" for h_ in head) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>"

def sheet_schedules():
    rows = []
    for i, tg in S_TAG.items():
        d = DU[i]; g = d["grilles"][0]; m, hgt = mount(g, d); n90, n45 = bends(d); br = BOM_RUN.get(i, {})
        stack = "1" if i == "s_bath2" else ""
        rows.append([f"<b>{tg}</b>", room(d["room"]), cfm(i), f'{g["size"][0]:g} x {g["size"][1]:g}', m, hgt, size_str(d), SRC.get(d["parent"], d["parent"]), ftin(path_len(d)), n90 or "", n45 or "",
                     br.get("crosses") or "", stack, where(d), ftin(g["at"][0]), ftin(g["at"][1])])
    sup = tbl(["Tag", "Room", "CFM", "Register", "Mounting", "Height", "Branch", "From", "Length", "90s", "45s", "Truss<br>crossings", "Wall<br>stacks", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    rows = []
    RDUCT = {("return_main", 0): ("34 x 14 lined trunk + drop box", "return_main_deck", 0, "on deck"), ("return_study_high", 0): ("20 x 4 flat boot", "return_study_high", 0, "above trunk"),
             ("return_study", 0): ('6" flex', "return_study", 1, "in trusses"), ("return_study", 1): ('6" flex', "return_study2", 1, "in trusses"),
             ("return_bed2", 0): ('6" flex to 10" flex', "return_bed2", 1, "in trusses"), ("return_bed23", 0): ('10" flex', "return_bed23", 1, "in trusses"),
             ("return_bed23", 1): ('6" flex to 10" flex', "return_bed3b", 1, "in trusses"), ("return_bed1", 0): ('50 x 10 header, 10" rd', "return_bed1", 1, "on trunk top"),
             ("return_bed1", 1): ('into the same header', None, 1, "on trunk top")}
    for ik, tg in R_TAG.items():
        g = DU[ik[0]]["grilles"][ik[1]]; m, hgt = mount(g, DU[ik[0]]); ds, did, stk, wh = RDUCT[ik]
        L = ftin(path_len(DU[did])) if did else ""; cr = (BOM_RUN.get(did, {}).get("crosses") or "") if did else ""
        if did in ("return_bed2", "return_bed3b"): cr = 1
        rows.append([f"<b>{tg}</b>", R_ROOM[ik[0]], f'{g["size"][0]:g} x {g["size"][1]:g}', m, hgt, ds, L, cr, stk or "", wh, ftin(g["at"][0]), ftin(g["at"][1])])
    tu = DU["transfer_utility"]["grilles"][0]
    rows.append(["<b>T1</b>", "Utility room", "12 x 12 (2)", "Ceiling + deck", "9'-0\" ceiling", "12 x 12 lined sleeve", "1'-0\"", "", "", "one truss bay", ftin(tu["at"][0]), ftin(tu["at"][1])])
    ret = tbl(["Tag", "Room", "Grille", "Mounting", "Height", "Duct", "Length", "Truss<br>crossings", "Wall<br>stacks", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    rows = []
    XD = {"ex_bath1": ('6" round valve', '6" rd', "in one truss bay, then on trunk top", "80 boost"), "ex_bath2": ('6" round valve', '6" rd', "stub through the attic wall", "80 boost"),
          "ex_powder": ('4" round valve', '4" rd', "up through deck, on deck, up to main", "30 boost"), "ex_litter": ("6 x 6 filter grille", '4" rd', "up through one bay, regulator", "20 fixed")}
    for i, rm in X_LIST:
        d = DU[i]; g = d["grilles"][0]; m, hgt = mount(g, d); gs, ds, wh, bo = XD[i]; n90, n45 = bends(d)
        rows.append([f"<b>{X_TAG[i]}</b>", rm, "20", bo, gs, m, hgt, ds, ftin(path_len(d)), n90 or "", wh, ftin(g["at"][0]), ftin(g["at"][1])])
    exh = tbl(["Tag", "Room", "CFM", "CFM", "Grille", "Mounting", "Height", "Branch", "Length", "90s", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    # mains
    def main_row(name, ids, size, note):
        L = sum(path_len(DU[i]) for i in ids); n90 = sum(bends(DU[i])[0] for i in ids); n45 = sum(bends(DU[i])[1] for i in ids)
        return [name, size, ftin(L), n90 or "", n45 or "", note]
    mains = [main_row("Supply trunk", ["supply_trunk"], "18 x 16", "On the attic deck. 20 branch takeoffs. Carries the 10 in return and the exhaust main on its top"),
             main_row("Supply plenum", ["supply_plenum"], "26 x 24", "At the heat pump discharge, canvas connector. Takes the 8 in fresh air from the ERV in its top"),
             main_row("South supply main", ["supply_south_main"], "12 x 10", "Drops off the plenum, runs in the second truss bay from the west wall. Three takeoffs"),
             main_row("Kitchen riser and duct", ["supply_kitchen_riser", "supply_kitchen_main"], "12 x 10, 14 x 8", "Up through the deck, then on the deck against the clerestory wall. Three 8 in stubs, makeup air into its top. Wrapped R-6"),
             main_row("Main return", ["return_main", "return_main_riser", "return_main_deck"], "34 x 20, 14 x 36, 34 x 14", "Grille collar, lined drop box and lined trunk on the deck. 1 in acoustic liner"),
             main_row("Return plenum", ["return_plenum"], "14 x 24", "On the deck along the 18 x 36 filter rack"),
             main_row("Master bedroom return", ["return_bed1"], '10" rd', "Header box over two stacks, then on top of the supply trunk, down to the deck, to the return plenum. No trusses crossed"),
             main_row("Bath exhaust main, east part", ["ex_main"], '6" rd', "From the master bath riser, on top of the supply trunk to the hall bath"),
             main_row("Bath exhaust main, west part", ["ex_main_w"], '8" rd', "On top of the supply trunk, then over the heat pump into the ERV"),
             main_row("ERV fresh air to supply plenum", ["erv_to_supply"], '8" rd', "Over the heat pump, down into the plenum top. Backdraft damper"),
             main_row("ERV exhaust to outdoors", ["erv_wall_1"], '8" rd insulated', "Along the west wall to hood WC-2. R-8, vapor jacket outside"),
             main_row("ERV intake from outdoors", ["erv_wall_0"], '8" rd insulated', "From the wye at hood WC-1. R-8, vapor jacket outside"),
             main_row("Makeup air", ["fresh_air_shared", "mua"], '12" stub, 10" rd insulated', "Fan, motorized damper, filter cabinet and backdraft damper in line. R-8, vapor jacket outside"),
             main_row("Range hood exhaust", ["ex_hood"], "3-1/4 x 10", "Hood insert straight out the west wall of the kitchen. Galvanized, smooth, wall cap with damper"),
             main_row("Water heater air (2)", ["hpwh_intake", "hpwh_exhaust"], '8" insulated flex', "Utility room up through one truss bay to open ends on the deck. Not tied to any duct")]
    mn = tbl(["Main or trunk", "Size", "Length", "90s", "45s", "Notes"], mains, "sched")
    body = f'''<div class="cols2"><div><h3>Supply registers and branches</h3>{sup}
<p class="cap">CFM is the design airflow at {SYSTEM_CFM:,} CFM total, rounded to 5. Length is the branch from its takeoff to the boot, measured along the duct centerline. AFF = above the finished floor (slab). Positions are to the register centerline from the outside faces of the west and north walls.</p>
<h3>Bathroom and utility exhaust (to ERV-1)</h3>{exh}<p class="cap">First CFM column is continuous, second is boost.</p></div>
<div><h3>Return grilles and ducts</h3>{ret}<h3>Mains, trunks and equipment ducts</h3>{mn}
<p class="cap">Lengths are centerline lengths from the model with no waste added. Elbows are counted from the corners drawn. Flex bends are not counted.</p></div></div>'''
    sheet("M-7", "Schedules", body)

# ============================================================ bill of materials
def bom_rows(title):
    for s in B["sections"]:
        if s["title"] == title: return s["rows"]
    return []
def sheet_bom():
    # round pipe and flex, in feet
    feet = defaultdict(float)
    for r in bom_rows("Buy separately: round duct, flex and fittings"):
        m = re.match(r"([\d.]+) in (round pipe|flex duct)", r["item"]); f = re.search(r"([\d.]+) ft in the model", r.get("where", ""))
        if m and f:
            ins = "insulated" in r["spec"] or "insulated" in r["item"]
            kind = "flex, R-6 insulated" if m.group(2) == "flex duct" else ("rigid, insulated R-8 (outdoor air)" if ins else "rigid")
            feet[(float(m.group(1)), kind)] += float(f.group(1))
    hp = sum(path_len(DU[i]) for i in ("hpwh_intake", "hpwh_exhaust"))
    pipe = [[f'{s:g} in round', k, f"{ft:.0f}", f"{ft * 1.1:.0f}"] for (s, k), ft in sorted(feet.items())]
    pipe.append(["8 in round", "insulated flex, water heater air (maker's kit)", f"{hp:.0f}", f"{hp * 1.1:.0f}"])
    fit = [[rename(r["item"]), r["qty"], rename(r.get("spec", "") or r.get("note", ""))] for r in bom_rows("Buy separately: round duct, flex and fittings") if not re.search(r"round pipe|flex duct", r["item"])]
    rect, stacks, heads = [], Counter(), 0
    for r in bom_rows("Buy separately: rectangular duct, plenums and stacks"):
        if r["item"].startswith("Wall stack"):
            m = re.search(r"(\d+) ft total", r["where"]); w = "10" if r["item"].startswith("Wall stack 10 ") else "12"
            stacks[w] += r["qty"]; stacks[w + "ft"] += int(m.group(1)); continue
        if r["item"].startswith("Stack head"): heads = r["qty"]; continue
        m = re.match(r"([\d./ x-]+) in (.*)", r["item"]); f = re.match(r"([\d.]+) ft, (\d+) turns", r["where"])
        rect.append([m.group(1) + " in", rename(m.group(2)).capitalize(), ftin(float(f.group(1))), f.group(2) if f.group(2) != "0" else "", rename(r.get("note", ""))])
    rect.append(["12 x 2-1/2 in", "Return wall stacks in 2x4 stud bays (fit to the bay, 11-5/8 to 12-1/8 in)", f'{stacks["12ft"]} ft', "", f'{stacks["12"]} stacks: four about 8 ft, two about 12 ft'])
    rect.append(["10 x 2-1/2 in", "Supply wall stack, hall bath", f'{stacks["10ft"]} ft', "", "1 stack"])
    rect.append(["about 12 x 4 in", "Stack heads with a side round collar", f"{heads} ea", "", "On the top plate over each north wall stack"])
    reg = [[rename(r["item"]), r["qty"]] for r in bom_rows("Buy separately: boots, registers and grilles")]
    half = (len(reg) + 1) // 2
    seal = [[r["item"], f'{r["qty"]} {r["unit"]}', rename(r.get("spec", "") or r.get("where", ""))] for r in bom_rows("Buy separately: sealing, hanging and insulation")]
    acc = [["Canvas (flexible) duct connectors at the heat pump", 2, "Supply and return"],
           ["ERV, 65 to 210 CFM class, top port model, four 6 in ports", 1, "Owner furnished. Hung level on chains. Port map on M-10"],
           ["6 to 8 in increasers at the ERV ports", 4, "Taped, no screws into the ports"],
           ["12 in flex connectors at the ERV ports", 4, "Two insulated (outdoor side), two plain"],
           ["8 in round top takeoff on rectangular duct", 1, "ERV fresh air into the top of the supply trunk"],
           ["8 in wall hood, 1/4 in screen, no backdraft flap", 1, "WC-2, ERV exhaust, west wall"],
           ["12 in intake wall hood, louvred, 1/4 in screen, no flap", 1, "WC-1, shared ERV and makeup air intake, west wall"],
           ["12 x 10 x 8 in wye", 1, "Just inside WC-1"],
           ["10 in inline mixed flow fan, about 600 CFM at 0.4 in w.c.", 1, "F-1, makeup air, on isolation hangers, speed control"],
           ["10 in motorized makeup air damper with hood pressure switch kit", 1, "MD-1, 24 V"],
           ["16 x 25 x 4 in media filter cabinet, 10 in round collars", 1, "FB-1, MERV 13"],
           ["10 in spring backdraft damper, low leakage", 1, "BD-1, before the kitchen duct"],
           ["10 in round top takeoff on rectangular duct", 1, "Makeup air into the 14 x 8 kitchen duct"],
           ["4 in constant airflow regulator, 20 CFM", 1, "CAR-1, litter box exhaust"],
           ["Boost timers, 20/40/60 minute, low voltage to the ERV", 3, "One per bathroom. Confirm who wires them"],
           ["Blower interlock wire, ERV to heat pump", 1, "Low voltage"],
           ["3-1/4 x 10 in range hood wall cap with damper", 1, "WC-3, west wall of the kitchen"],
           ["R-6 duct wrap for the kitchen duct and three stubs", "about 12 ft", "Against sweating when makeup air runs in summer"]]
    body = f'''<div class="cols3"><div><h3>Round duct, in feet</h3>{tbl(["Size", "Type", "Measured ft", "With 10%"], pipe, "sched")}
<p class="cap">Round supply and exhaust branches are counted as rigid pipe. If you price flex for branches, the footage is the same.</p>
<h3>Round fittings</h3>{tbl(["Item", "Qty", "Where or note"], fit, "sched")}
<h3>Sealing, hanging, insulation (estimated)</h3>{tbl(["Item", "Qty", "Basis"], seal, "sched")}</div>
<div><h3>Rectangular duct, plenums and wall stacks (shop made)</h3>{tbl(["Size", "Piece", "Length", "Turns", "Notes"], rect, "sched")}
<h3>Ventilation and makeup air parts</h3>{tbl(["Item", "Qty", "Where or note"], acc, "sched")}</div>
<div><h3>Boots, registers and grilles</h3>{tbl(["Item", "Qty"], reg, "sched")}
<p class="cap">Sidewall supply registers in door walls and high walls: long throw bar type with adjustable blades. Grille sizes are the duct openings.</p>
<h3>Basis of this list</h3><ul class="plain"><li>Counted from the same model the drawings come from. Quantities only: no part numbers, no prices.</li>
<li>Pipe and flex are measured centerline feet; the last column adds 10 percent.</li>
<li>A corner over 60 degrees counts as a 90, 20 to 60 degrees as a 45.</li>
<li>Hangers: rigid round every 5 ft, flex and rectangular every 4 ft.</li>
<li>Heat pump, heater, filter rack and thermostat are furnished and set by the owner and are not listed.</li>
<li>Materials can be bought by either side. Say in the bid which you assume.</li></ul></div></div>'''
    sheet("M-8", "Bill of materials, quantities only", body)

# ============================================================ labor notes
def sheet_labor():
    n_s = len(S_TAG); cross = [(S_TAG[i], BOM_RUN[i]["crosses"]) for i in S_TAG if BOM_RUN.get(i, {}).get("crosses")]
    walls = [["West exterior wall (6-1/2 in SIP)", "3", "12 in shared intake (WC-1), 8 in ERV exhaust (WC-2), 3-1/4 x 10 in range hood (WC-3). Sleeve, foam cut back and sealed, flashed to the wrap. SIP maker to confirm hole positions"],
             ["Attic wall into vaulted north rooms and master bedroom", "7", f"Supply stubs {S_TAG['s_closet2']}, {S_TAG['s_closet3']}, {S_TAG['s_bed2']}, {S_TAG['s_study']}, {S_TAG['s_bed1']}; hall bath exhaust E2; study high return R2"],
             ["Clerestory wall into the kitchen", "3", "8 in stubs " + ", ".join(S_TAG[f"s_kitchen{k}"] for k in (1, 2, 3))],
             ["Living room north wall, in the truss depth", "2", f"Sidewall registers {S_TAG['s_living1']}, {S_TAG['s_living2']}"],
             ["Family room wall, in the loft floor depth", "2", f"Sidewall registers {S_TAG['s_family1']}, {S_TAG['s_family2']}"],
             ["Main hall wall above the deck", "1", "34 x 20 in return grille R1"],
             ["Bearing top plates, for wall stacks", "7", "Six return stacks and the hall bath supply stack. Slot, then strap the plate"],
             ["Attic deck (3/4 in), duct up or down through it", "about 24", "Trunk drops into truss bays, risers, flex returns into the return trunk, exhaust risers, water heater air, transfer grille"],
             ["9 ft ceilings, register and grille openings", "16", "Ceiling supply registers, exhaust grilles and the utility transfer grille"]]
    hts = [["Attic deck above the slab", ftin(DECK, True)], ["Flat ceilings below the attic", "9'-0\""], ["Truss space, clear between chords", '8-7/8"'],
           ["Roof underside above deck at the north trunk", ftin(roof(12.0) - DECK)], ["Roof underside above deck at the heat pump", ftin(roof(25.2) - DECK)],
           ["Roof underside above deck at the clerestory wall", ftin(roof(YC) - DECK)], ["High sidewall registers, centerline above slab", "11'-0\""],
           ["Kitchen registers, centerline above slab", ftin(DU["s_kitchen1"]["grilles"][0]["at"][2])], ["Living and family room registers, centerline", ftin(DU["s_family1"]["grilles"][0]["at"][2])],
           ["Low return grilles, centerline above slab", "1'-0\""], ["Main return grille, centerline above slab", ftin(DU["return_main"]["grilles"][0]["at"][2])],
           ["Wall hood WC-1 centerline above slab (outside work)", ftin(DU["fresh_air_shared"]["points"][0][2])], ["Wall hood WC-2 centerline above slab", ftin(DU["erv_wall_1"]["points"][-1][2])]]
    body = f'''<div class="cols3"><div>
<h3>Scope to price</h3><ul class="plain">
<li>Fabricate and install all supply, return, exhaust, fresh air and makeup air ductwork shown on M-1 to M-6, sealed and supported.</li>
<li>Set registers, grilles, boots, dampers and the three wall hoods.</li>
<li>Hang the ERV and connect its four ducts. Install the makeup air fan, motorized damper, filter cabinet and backdraft damper.</li>
<li>Connect the supply plenum and return plenum to the owner's heat pump with canvas connectors.</li>
<li>Air balance at the end: set each branch damper to the schedule airflow and each bathroom exhaust to 20 CFM continuous.</li>
<li>Price the mechanical permit as a separate line.</li></ul>
<h3>By the owner or others</h3><ul class="plain">
<li>Heat pump, electric heater, filter rack and thermostat: furnished, set and piped by the owner. Geothermal loop and flow center are in.</li>
<li>Electrical power, and low voltage wiring unless you include it (say which).</li>
<li>Strapping the top plates at wall stacks, if the framer does it (say which you assume).</li>
<li>Drywall, paint and exterior siding repair around hoods.</li>
<li>Water heater air ducts (maker's kit).</li>
<li>Secondary drain pan, float switch and condensate line at the heat pump.</li></ul>
<h3>Access and working conditions</h3><ul class="plain">
<li>New construction. Framed and roofed, no drywall yet, so walls, truss bays and the attic are open.</li>
<li>The attic is inside the insulated shell (conditioned). No blown insulation to work in.</li>
<li>Attic access is from the loft through a door, by a ships ladder from the main floor. Long trunk sections will not make that turn: plan to pass material up through open framing or build the trunk in shorter pieces.</li>
<li>The attic deck is walkable 3/4 in decking on floor trusses. Headroom is lowest along the north side, where the trunk runs, and standing height in the south half.</li>
<li>Nothing may sit on the deck in the tall south part of the attic except what is drawn. The owner keeps it for storage and a walkway.</li>
<li>Work at the vaulted walls ({S_TAG["s_family1"]}, {S_TAG["s_family2"]}, {S_TAG["s_kitchen1"]} to {S_TAG["s_kitchen3"]}, R1) is 9 to 12 ft above the floor: ladder or staging from the room side for the register, duct from the attic or loft floor side.</li>
<li>Wall hoods are 12 ft 9 in to 13 ft 11 in above the slab on the west wall: ladder or lift outside.</li></ul></div>
<div><h3>Count of runs and terminals</h3>{tbl(["Item", "Count"], [["Supply registers and branches", n_s], ["Return grilles", len(R_TAG)], ["Return wall stacks", 6], ["Supply wall stacks", 1], ["Transfer grilles (utility room, ceiling and deck)", 2],
      ["Exhaust grilles to the ERV", 4], ["Wall hoods", 3], ["Branch takeoffs with dampers", n_s - 1], ["Truss web crossings, supply (" + ", ".join(f"{t}: {c}" for t, c in cross) + ")", sum(c for _, c in cross)],
      ["Truss web crossings, return flex (R3: 14, R4: 1, R6: 1)", 16], ["Inline devices on the makeup air duct", 4]], "sched")}
<h3>Penetrations</h3>{tbl(["Through", "Count", "What"], walls, "sched")}
<h3>Key heights</h3>{tbl(["What", "Height"], hts, "sched")}</div>
<div><h3 class="hl">Open questions. Not resolved, please price as drawn and comment</h3><ol>
<li><b>Unit size.</b> The heat pump is 4 ton nominal and the ducts are drawn for {SYSTEM_CFM:,} CFM. An independent load check points to 2.5 to 3 tons. Tell us what you would change in the ducts if the airflow were lower.</li>
<li><b>Discharge side.</b> The supplier's quote describes the heater package as side discharge. The layout uses the end discharge, straight north into the plenum. To be confirmed before the plenum is made.</li>
<li><b>7 in round through truss webs.</b> Measured to fit. The truss supplier has not confirmed it in writing. {S_TAG["s_living1"]} and {S_TAG["s_living2"]} are 7 in; only {S_TAG["s_living1"]} crosses trusses.</li>
<li><b>Wall stacks through bearing top plates.</b> Framer and truss supplier sign off pending.</li>
<li><b>ERV ducts over the heat pump.</b> The ERV maker says no ERV duct directly above or within 2 ft of a furnace, its supply plenum or other heat producing appliance. Here two 8 in ducts cross about 10 in over the heat pump cabinet (not a furnace, the electric heater is at the far end) and the fresh air enters the trunk 2-1/2 ft past the plenum. Use rigid metal duct over the unit and at the trunk. Comment if you see a problem.</li>
<li><b>Fresh air into the supply trunk.</b> If the ERV cannot push against the supply pressure (about 0.1 in w.c.), the fallback is the return plenum.</li>
<li><b>Utility room transfer grille</b> opens to the attic, which has no return opening of its own. Comment if you want a different path.</li>
<li><b>Condensate route and secondary drain pan</b> at the heat pump are not drawn.</li>
<li><b>Roof clearance over the study high return boot</b> is tight. Check on site.</li></ol>
<h3>What we would like in the bid</h3><ul class="plain">
<li>Labor for the ductwork as drawn, and separately materials if you supply them.</li>
<li>Whether you price rigid or flex for the round branches.</li>
<li>Any run you would build differently, and why.</li>
<li>Air balancing, permit and low voltage wiring as separate lines.</li>
<li>Lead time, and how long on site.</li></ul>
<h3>Design basis</h3><ul class="plain">
<li>Estimated total external static 0.42 to 0.49 in w.c. including a 2 in MERV 13 filter (owner's Manual D style check, not a stamped design).</li>
<li>With every damper open the registers receive 87 to 135 percent of schedule airflow; all reach it once the easy runs are throttled, at about 0.09 in w.c. in the supply plenum.</li>
<li>With bedroom doors shut the ducted returns bring back 65 to 93 percent of each room's supply, and no room goes over 1 Pa.</li></ul></div></div>'''
    sheet("M-9", "Labor notes: scope, access, penetrations, open questions", body)

# ============================================================ cover
def sheet_cover():
    cv = Cv(-8, -5, 51, 57, 0.125)
    plan_base(cv, trusses=False, room_size=4.2)
    for d in E["ducts"]:
        runs, risers = segs_xy(d)
        for r in runs: cv.pl([(p[0], p[1]) for p in r], max(width_ft(d) * cv.k, 0.8), {"supply": "#5b8fd6", "ret": "#e08a2e", "exhaust": "#4f9f45", "outdoor": "#9a5fc4", "hpwh": "#999"}[sysof(d)])
    draw_item_box(cv, IT["heat_pump"]); draw_item_box(cv, IT["erv"], fill="#fff")
    cv.rect(PX0 + 0.3, PY0 + 2.0, PX1 - 0.3, PY1, 0.7, COL["hl"], "none", dash="5 3"); cv.text(44, 37.6, "AREA OF PLANS M-1 TO M-3", 5.2, "end", c=COL["hl"], dy=6)
    cv.rect(-6.3, 9.6, 19.6, 36.4, 0.7, COL["hl"], "none", dash="2 2"); cv.text(-6.0, 9.6, "M-4", 5.2, "start", c=COL["hl"], dy=-3)
    cv.dim((0, 0), (HW, 0), -2.2, "43'-1\""); cv.dim((0, 0), (0, HD), -2.4, "52'-0\"")
    for nm, a, b in (("A", (8.5, -1.2), (8.5, 20)), ("B", (3.6, 9.5), (3.6, 37.2)), ("C", (-2.5, 33.3), (13.5, 33.3)), ("D", (-2.5, 24.8), (17.5, 24.8))):
        cv.line(a, b, 0.6, "#000", dash="8 2 2 2"); cv.tag(a[0], a[1], nm); cv.tag(b[0], b[1], nm)
    hd = DU["ex_hood"]["points"]; cv.note(8, 47, ["Range hood, 3-1/4 x 10", "duct out the west wall"], (hd[0][0], hd[0][1]), 5, "start")
    north_arrow(cv, 47.5, 0.5)
    key = f'<div class="key"><span style="background:#5b8fd6"></span>Supply <span style="background:#e08a2e"></span>Return <span style="background:#4f9f45"></span>Exhaust and fresh air <span style="background:#9a5fc4"></span>Outdoor air</div>'
    idx = [["M-0", "Cover, system summary, key plan"], ["M-1", "Supply air plan"], ["M-2", "Return air plan"], ["M-3", "Ventilation plan: ERV, bath exhaust, makeup air"], ["M-4", "Enlarged plan: heat pump, ERV and makeup air"],
           ["M-5", "Section A, truss and return stack details"], ["M-6", "Sections B, C and D"], ["M-7", "Schedules"], ["M-8", "Bill of materials, quantities only"], ["M-9", "Labor notes: scope, access, penetrations, open questions"], ["M-10", "ERV hookup and start up checks"]]
    n8 = sum(1 for i in S_TAG if DU[i]["size"] == 8); n7 = sum(1 for i in S_TAG if DU[i]["size"] == 7); n6 = sum(1 for i in S_TAG if DU[i]["size"] == 6)
    body = f'''<div class="cover"><div class="cl"><h1>Ductwork estimate set</h1>
<p class="lead">Heating, cooling and ventilation ductwork for a new single story house on a slab, about 2,240 sq ft plus a loft. SIP walls and roof. Every duct is inside the insulated shell, in a conditioned attic and in open web floor trusses.</p>
<p class="lead">These sheets are for pricing the ductwork installation. They show what goes where, how long each run is, what it passes through and how high it is. They are not stamped construction documents, and the owner welcomes the installer's input.</p>
<h3>The system in one minute</h3><ul class="plain">
<li><b>Heat pump:</b> 4 ton nominal horizontal geothermal unit in the attic, furnished and set by the owner. {SYSTEM_CFM:,} CFM design.</li>
<li><b>Supply:</b> one 18 x 16 in trunk on the attic deck, about {path_len(DU["supply_trunk"]):.0f} ft with three turns, plus a 12 x 10 in main in a truss bay to a 14 x 8 in kitchen duct. {len(S_TAG)} registers: {n8} on 8 in branches, {n7} on 7 in, {n6} on 6 in, one 10 x 6 in.</li>
<li><b>Return:</b> one large lined hall return, plus ducted returns from the three bedrooms and the study through six wall stacks.</li>
<li><b>Ventilation:</b> one ERV does the fresh air and all bathroom exhaust. No bath fans.</li>
<li><b>Range hood makeup air:</b> 10 in duct with a fan, motorized damper and filter into the kitchen supply duct.</li>
<li><b>Three holes in the outside walls</b>, all on the west side.</li></ul>
<h3 class="hl">Two things to know first</h3><ul class="plain">
<li><b>Truss rule.</b> Ducts that cross the floor trusses go through the web openings: round only, 7 in maximum. Rectangular duct runs along a truss bay, never across.</li>
<li><b>Open questions</b> are listed on M-9, including the unit size (4 ton installed against a 2.5 to 3 ton load check) and the discharge side of the heater package. Price as drawn.</li></ul>
<h3>Sheet index</h3>{tbl(["Sheet", "Title"], idx, "sched idx")}
<h3>Conventions</h3><ul class="plain"><li>Plan north is up. Dimensions are feet and inches, to duct centerlines, from the outside faces of the west and north walls.</li>
<li>Heights are above the finished slab (AFF) unless they say above the attic deck. The deck is {ftin(DECK, True)} above the slab.</li>
<li>Drawings are black and white. Color only marks which system a duct belongs to, and red marks cautions.</li>
<li>Sheets are 11 x 17 in. Scales are true at that size.</li></ul></div>
<div class="cr">{cv.svg()}<p class="cap"><b>Key plan</b>, 1/8" = 1'-0". Section cuts A to D are on M-5 and M-6.</p>{key}</div></div>'''
    sheet("M-0", "Cover, system summary, key plan", body, 'Key plan 1/8" = 1\'-0"')

CSS = """
@page { size: 17in 11in; margin: 0 }
* { box-sizing: border-box }
body { margin: 0; font-family: Arial, Helvetica, sans-serif; color: #000; -webkit-print-color-adjust: exact; print-color-adjust: exact }
.sheet { width: 17in; height: 11in; padding: 0.3in; page-break-after: always; overflow: hidden }
.frame { width: 100%; height: 100%; border: 1.5pt solid #000; display: flex; flex-direction: column }
.body { flex: 1; min-height: 0; display: flex; padding: 0.04in 0.06in; overflow: hidden }
.tb { height: 0.52in; border-top: 1.5pt solid #000; display: flex; font-size: 7pt; line-height: 1.25 }
.tb > div { padding: 0.05in 0.1in; border-right: 0.75pt solid #000 }
.tb span { display: block; font-size: 5pt; color: #444; letter-spacing: 0.4px }
.tb1 { flex: 2.2 } .tb2 { flex: 2.2 } .tb2 b { font-size: 10pt } .tb3 { flex: 1.3 }
.tb4 { width: 1.1in; border-right: none !important; text-align: center } .tb4 b { font-size: 22pt; line-height: 0.42in }
.plan { flex: none } .plan svg { display: block }
.side { flex: 1; min-width: 0; padding-left: 0.12in; border-left: 0.75pt solid #000; font-size: 6.6pt; line-height: 1.3 }
h3 { font-size: 7.6pt; margin: 0.07in 0 0.03in; text-transform: uppercase; letter-spacing: 0.3px; border-bottom: 0.75pt solid #000; padding-bottom: 1pt }
h3:first-child { margin-top: 0 }
ol, ul { margin: 0; padding-left: 0.16in } li { margin-bottom: 2pt }
ul.plain { list-style: square }
.hl { color: #d40000 } h3.hl { border-color: #d40000 }
table { border-collapse: collapse; width: 100%; font-size: 6.2pt; line-height: 1.2 }
th, td { border: 0.5pt solid #000; padding: 1.4pt 2.6pt; text-align: left; vertical-align: top }
th { background: #e6e6e6; font-size: 5.6pt; text-transform: uppercase; letter-spacing: 0.2px }
.cap { font-size: 6pt; color: #333; margin: 2pt 0 0 }
.cols2 { display: grid; grid-template-columns: 1.12fr 1fr; gap: 0.16in; width: 100%; font-size: 6.6pt }
.cols3 { display: grid; grid-template-columns: 1fr 1.12fr 1fr; gap: 0.16in; width: 100%; font-size: 6.6pt; line-height: 1.3 }
.secs { width: 100%; display: flex; flex-direction: column; gap: 0.06in }
.secs .row { display: flex; gap: 0.15in; align-items: flex-start } .secs .col { display: flex; flex-direction: column; gap: 0.06in }
.secs .cap { max-width: 4.2in; font-size: 6.8pt; line-height: 1.3 }
.cover { display: flex; gap: 0.25in; width: 100% } .cl { flex: 1; font-size: 7.6pt; line-height: 1.35 } .cr { flex: none }
.cover h1 { font-size: 22pt; margin: 0 0 0.08in; letter-spacing: 0.5px } .lead { font-size: 8.6pt; margin: 0 0 0.07in }
.cover h3 { font-size: 8.4pt } .cover table { font-size: 7.2pt } .idx { width: 70% }
.key { font-size: 6.6pt; margin-top: 3pt } .key span { display: inline-block; width: 16pt; height: 6pt; border: 0.5pt solid #000; margin: 0 3pt 0 8pt; vertical-align: middle }
"""

def compare():
    """Plan and two sections of the makeup air and ERV corner, for before and after pictures (COMPARE=name)."""
    cv = Cv(-3.2, 20.2, 13.6, 36.4, 0.5)
    plan_base(cv, room_size=6.0)
    for d in sorted(E["ducts"], key=lambda d: (max(p[2] for p in d["points"]))): draw_duct(cv, d, COL.get(sysof(d), "#ddd"))
    hp = draw_item_box(cv, IT["heat_pump"]); cv.text((hp[0] + hp[2]) / 2, (hp[1] + hp[3]) / 2, "HEAT PUMP", 6.5, weight="bold", rot=-90, dx=2)
    ev = draw_item_box(cv, IT["erv"], fill="#fff"); cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, "ERV", 7, weight="bold", dy=2)
    cv.dim((hp[2] + 0.3, hp[3]), (hp[2] + 0.3, ev[1]), 0.5, None, side=-1, c=COL["hl"])
    for i, nm in (("mua_fan", "FAN"), ("mua_damper", "DAMPER"), ("mua_filter", "FILTER"), ("mua_backdraft", "BACKDRAFT")):
        it = IT[i]; x, y = it["at"][0], it["at"][1]
        cv.rect(x - 0.5, y - 0.55, x + 0.5, y + 0.55, 0.9, "#000", "#fff"); cv.text(x, y, nm, 4.6, weight="bold", dy=1.6)
    mu = DU["mua"]; n90, n45 = bends(mu)
    cv.text(5.2, 21.0, f"Makeup air: {path_len(mu) + 0.7:.1f} ft, {n90 + n45} turns", 8, "start", weight="bold", c="#6a2c9a")
    cv.note(-0.6, DU["fresh_air_shared"]["points"][0][1], ["shared", "intake hood"], None, 5.6, "end"); cv.note(-0.6, DU["erv_wall_1"]["points"][-1][1], ["ERV exhaust", "hood"], None, 5.6, "end")
    cv.text(8, 35.6, "kitchen supply duct and registers", 5.6, c="#1b4f9c")
    open(os.path.join(OUT, f"cmp-{os.environ['COMPARE']}.html"), "w").write(
        f'<div class="pair"><div>{cv.svg()}<p>Plan (north up)</p></div><div>{section_mua().svg()}<p></p>{section_west().svg()}</div></div>')

def main():
    if os.environ.get("COMPARE"): return compare()
    sheet_cover(); sheet_supply(); sheet_return(); sheet_vent(); sheet_mech(); sheet_sections(); sheet_schedules(); sheet_bom(); sheet_labor(); sheet_erv()
    os.makedirs(OUT, exist_ok=True)
    doc = "<!doctype html><html><head><meta charset='utf-8'><title>Ductwork estimate set</title><style>" + CSS + "</style></head><body>" + "".join(frame(*s) for s in SHEETS) + "</body></html>"
    assert "—" not in doc and "–" not in doc, "no long dashes in the set"
    p = os.path.join(OUT, "duct-estimate-set.html"); open(p, "w").write(doc)
    print("wrote", p, len(SHEETS), "sheets")
main()
