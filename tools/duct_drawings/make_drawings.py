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
DATE = os.environ.get("SET_DATE", "December 30, 2026")
REV = os.environ.get("SET_REV", "T")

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
           "s_closet1", "s_bath1", "s_loft", "s_family1", "s_family2", "s_bed1", "s_bed1b", "s_utility", "s_powder", "s_pantry", "s_kitchen1", "s_kitchen2", "s_kitchen3"]
S_TAG = {i: f"S{k + 1}" for k, i in enumerate([i for i in S_ORDER if i in DU])}
assert set(S_TAG) == {d["id"] for d in E["ducts"] if d["type"] == "supply" and d.get("cfm")}, "a supply run is missing from S_ORDER"
SCALE = SYSTEM_CFM / sum(DU[i]["cfm"] for i in S_TAG)
def cfm(i): return int(round(DU[i]["cfm"] * SCALE / 5.0) * 5)

# return grilles in a fixed order: (duct id, grille index)
R_LIST = [("return_main", 0), ("return_study_high", 0), ("return_bed2", 0), ("return_bed23", 0), ("return_bed23", 1), ("return_bed1_head", 0)]
R_LIST = [(i, k) for i, k in R_LIST if i in DU and k < len(DU[i].get("grilles", []))]
R_TAG = {ik: f"R{n + 1}" for n, ik in enumerate(R_LIST)}
R_ROOM = {"return_main": "Main hall", "return_study_high": "Study", "return_study": "Study", "return_bed2": "North bedroom", "return_bed23": "West bedroom", "return_bed1": "Master bedroom", "return_bed1_head": "Master bedroom"}
X_LIST = [("ex_bath1", "Master bath"), ("ex_bath2", "Hall bath"), ("ex_powder", "Powder room"), ("ex_litter", "Utility room"), ("ex_bath1_wc", "Master bath")]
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
def lead_len(i):
    """The drop out of the trunk and the flat oval under the deck, drawn as their own pieces."""
    return sum(path_len(DU[k]) for k in (i + "_drop", i + "_oval") if k in DU)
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
    cv = Cv(0, 0, 44, 30, 0.2)
    A = COL["exhaust"]; O = COL["outdoor"]
    def arrow(x0, y0, x1, y1, c="#000"):
        cv.line((x0, y0), (x1, y1), 1.4, c)
        X, Y = cv.X(x1), cv.Y(y1); d = 1 if x1 > x0 else -1
        cv.el.append(f'<polygon points="{X + 7 * d},{Y} {X - 1 * d},{Y - 4} {X - 1 * d},{Y + 4}" fill="{c}"/>')
    cv.text(22, 1.6, "WHAT THE ERV DOES IN THIS HOUSE. AIRFLOW DIAGRAM, NOT A PORT LAYOUT.", 7, weight="bold")
    cv.text(10, 5.2, "INSIDE THE HOUSE", 6.4, weight="bold", c="#555"); cv.text(34, 5.2, "OUTDOORS (WEST WALL)", 6.4, weight="bold", c="#555")
    cv.rect(17.5, 8, 26.5, 21, 1.4, "#000", "#f1f1f1"); cv.text(22, 14.0, "ERV-1", 9, weight="bold"); cv.text(22, 15.6, "heat and moisture", 5.6, c="#555"); cv.text(22, 16.6, "exchange core", 5.6, c="#555")
    for (x0, x1, y, fill, into, left, name, l2, l3) in [
        (9.5, 17.5, 10.8, A, True, True, "STALE AIR FROM THE HOUSE", '8" exhaust main: master bath, hall bath,', "powder room, utility room (litter box)"),
        (9.5, 17.5, 18.2, A, False, True, "FRESH AIR TO THE HOUSE", '8" into the top of the supply trunk,', "so it reaches every room"),
        (26.5, 34.5, 10.8, O, False, False, "STALE AIR TO OUTDOORS", '8" insulated duct to wall hood WC-2', "(the north hood)"),
        (26.5, 34.5, 18.2, O, True, False, "FRESH AIR FROM OUTDOORS", '8" insulated duct from wall hood WC-1', "(shared with the range hood makeup air)")]:
        cv.rect(x0, y - 1.1, x1, y + 1.1, 1.0, "#000", fill)
        toward_right = (left and into) or (not left and not into)
        if toward_right: arrow(x0 + 0.8, y, x1 - 1.0, y)
        else: arrow(x1 - 0.8, y, x0 + 1.0, y)
        tx = x0 - 0.4 if left else x1 + 0.4; an = "end" if left else "start"
        cv.text(tx, y, name, 6.4, an, weight="bold", dy=-5); cv.text(tx, y, l2, 5.6, an, dy=3); cv.text(tx, y, l3, 5.6, an, dy=10)
    cv.text(22, 24.6, "Which port does which job is on the unit's own labels and in the maker's manual.", 6.2, weight="bold")
    cv.text(22, 26.0, "The plan on M-4 shows one arrangement that fits the space. Adjust it on site as you see fit.", 6.0, c="#333")
    notes = f"""<h3>The idea</h3>
<p>One ERV does all the fresh air and all the bathroom exhaust. There are no bath fans. It runs all the time on low and steps up when someone presses a bathroom timer.</p>
<h3>How we would like it to run</h3><ul class="plain">
<li>Continuous low speed, about 100 CFM: about 20 CFM from each of the three bathrooms, 20 more from the master toilet room and 20 from the utility room.</li>
<li>Boost from a timer in each bathroom.</li>
<li>Fresh air goes into the supply trunk (the maker calls this installation type T-3), with the heat pump blower wired to run along with the ERV.</li>
<li>Each bathroom is set at its own round exhaust valve, from inside the room.</li>
<li>The range hood has its own makeup air and is not connected to the ERV.</li></ul>
<h3>From the maker's manual, in case it helps</h3><ul class="plain">
<li>The ports have motorized dampers inside, so the manual asks for tape or ties at the collars and no screws, and says no extra backdraft damper is needed.</li>
<li>The two outdoor ducts are insulated with the vapor jacket sealed at both ends. The exhaust duct falls slightly toward its hood so any condensation runs outdoors.</li>
<li>Wall hoods with a coarse screen, no flap and no fine mesh.</li>
<li>About 13 in clear at the access door and 3 in at the control box.</li>
<li>The manual cautions against ERV ducts within 2 ft of a furnace or its supply plenum. Here two ducts pass over the geothermal unit, which has no burner or flue. We have left them as drawn. Route them differently if you prefer.</li></ul>
<h3>Your call</h3>
<p>You know this work better than these drawings do. If you would connect, place or set up the ERV differently, please go ahead and tell us what you changed.</p>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side">{notes}</div>'
    sheet("M-10", "ERV: what we are trying to do", body, "Diagram")

# ============================================================ M-11 equipment
def sheet_equipment():
    geo = [["Heat pump", "GeoComfort GZT048J11RM1CCS", "4 ton nominal, two stage, compact horizontal water to air unit. Right hand return, discharge can be changed on site (end, or side opposite the return). R-454B. Factory desuperheater with pump. 208-230 V single phase. Cabinet 21.7 W x 21.2 H x 56 L in", "Ordered 11/25/2026, about 2 weeks to ship"],
           ["Electric heater", "AXCH151MB", "15 kW, bolts onto the discharge", "Ordered with the unit"],
           ["Filter rack", "AFR1836A", "18 x 36 in, for 2 in filters, on the return (east) side", "Ordered with the unit"],
           ["Filters", "AHEF1836C", "18 x 36 x 2 in, MERV 13, two", "Ordered with the unit"],
           ["Condensate trap", "ACDT1A (EZ-Trap)", "Needs 6-1/2 in of height, so the unit sits on a pad", "Ordered with the unit"],
           ["Condensate pump", "Mini pump with safety switch, for example Sauermann Si-30", "Lifts condensate from the EZ-Trap into a 3/8 in tube to the washer box in the laundry south wall (M-4). Needs a 120 V outlet by the unit", "Not bought yet"],
           ["Thermostat", "Sensi Touch, ATSWE42D", "Wi-Fi, black", "Ordered with the unit"],
           ["Flow center", "Geo-Flo NP2, GF-1272", "Non pressurized. In the utility room on the west wall, about 9 ft below the heat pump (the supplier confirmed that height is fine)", "On site"],
           ["Ground loop", "3/4 in HDPE", "Five loops of 600 ft each, closed loop", "On site, installed by the owner"],
           ["Mains and manifolds", "1-1/4 in mains, MPE532PS manifolds", "Manifolds piped reverse return, on the utility room west wall", "On site"],
           ["Hose kit, unit to piping", "1 in, to be confirmed", "Between the heat pump and the 1-1/4 in risers from the flow center", "Not settled yet"]]
    perf = [["Cooling, full load", "48,700 Btuh"], ["Heating, full load", "36,900 Btuh"], ["Cooling, part load", "38,000 Btuh"], ["Heating, part load", "29,300 Btuh"],
            ["Design airflow", "1,368 CFM"], ["Supply opening", "11.6 x 12.5 in"]]
    vent = [["ERV", "Broan AI Series 210, top ports, B210E75RT", "65 to 210 CFM, four 6 in ports on top, self balancing, digital control on the unit", "NOT PURCHASED YET"],
            ["Bath boost timers", "Broan VBATHW (3)", "20/40/60 minute, one per bathroom", "Not purchased yet"],
            ["Makeup air damper", "Broan MD10TU", "10 in motorized, with a pressure switch kit for the hood", "Not purchased yet"],
            ["Makeup air fan", "10 in inline mixed flow", "About 600 CFM at 0.4 in w.c., with a speed control", "Not purchased yet"],
            ["Airflow regulator", "4 in, 20 CFM constant airflow", "Litter box exhaust", "Not purchased yet"]]
    sp = DU["supply_plenum"]["points"]; rp = DU["return_plenum"]["points"]; rmd = DU["return_main_deck"]["points"]
    hp_, ev_ = IT["heat_pump"], IT["erv"]
    dims = [["Heat pump HP-1", "21.7 W x 21.2 H x 56 L", "On a 6-1/2 in pad on the attic deck. Long way north to south. 2 ft service aisle on the west, 2 ft 6 in clear at the south (controls) end"],
            ["Heat pump supply opening", "11.6 x 12.5", "North end of the cabinet. The 15 kW heater bolts on here"],
            ["Heat pump return, filter rack", "18 x 36, for 2 in filters", "East side, on the north (coil) half of the cabinet"],
            ["Supply plenum", f"26 W x 24 H x {ftin(abs(sp[0][1] - sp[1][1]))} long", "On the deck at the discharge. Trunk leaves north, 12 x 10 main drops off its west side"],
            ["Supply trunk", "18 x 16", f"On the deck, about {path_len(DU['supply_trunk']):.0f} ft"],
            ["Return plenum", f"14 W x 24 H x {ftin(abs(rp[0][1] - rp[1][1]))} long", "On the deck along the filter rack"],
            ["Main return trunk", f"34 x 14, lined, {ftin(abs(rmd[0][0] - rmd[1][0]))} long", "On the deck, from the drop box west into the return plenum"],
            ["Main return drop box and grille", "14 x 36 box, 34 x 20 grille", "Lined box on the deck behind the main hall wall"],
            ["ERV-1", "21 W x 21-7/8 D x 19-1/2 H", f"Hung on chains, underside {ftin(ev_['at'][2] - DECK)} above the deck. Four 6 in ports on top. 13 in clear at the door (south), 3 in at the control box (west)"],
            ["Makeup air fan F-1", "About 13-1/2 dia x 20 long", f"10 in collars. Centerline {ftin(DU['mua']['points'][0][2] - DECK)} above the deck"],
            ["Makeup air damper MD-1", "10 dia x about 12 long", "In line, just east of the fan"],
            ["Shared intake hood WC-1", "12 in collar, about 17 x 17 face", f"West wall, centerline {ftin(DU['mua']['points'][0][2])} above the slab"],
            ["ERV exhaust hood WC-2", "8 in collar", "West wall, " + ftin(DU["fresh_air_shared"]["points"][0][1] - DU["erv_wall_1"]["points"][-1][1]) + " north of WC-1"],
            ["Flow center", "About 13 W x 22 H x 11 D", "Utility room west wall. Approximate, from the maker's sheet"],
            ["Attic deck to roof underside", f"{ftin(roof(25.2) - DECK)} at the heat pump", f"{ftin(roof(12.0) - DECK)} at the north leg of the trunk, {ftin(roof(33.7) - DECK)} at the makeup air run"]]
    body = f"""<div class="cols2"><div><h3>Geothermal equipment: ordered or on site</h3>
<p class="cap">The owner bought all of this and is installing it. It is listed so you know what the ductwork connects to, and for the geothermal permit if you are willing to pull it.</p>
{tbl(["Item", "Model", "What it is", "Status"], geo, "sched")}
<h3>Heat pump ratings (maker's ground loop figures)</h3>{tbl(["Rating", "Value"], perf, "sched")}</div>
<div><h3>Ventilation equipment: chosen, not purchased yet</h3>
<p class="cap"><b style="color:{COL['hl']}">The ERV has not been purchased.</b> The model below is what the drawings are based on. If you can supply it, or prefer an equal you know well, price it either way and say which.</p>
{tbl(["Item", "Model", "What it is", "Status"], vent, "sched")}
<h3>Who does what</h3><ul class="plain">
<li><b>Owner:</b> ground loop, flow center, piping to the heat pump, setting the heat pump on its pad, condensate line, electrical.</li>
<li><b>Ductwork bid:</b> supply and return plenums at the heat pump, all ductwork, hanging and connecting the ERV, the makeup air fan and damper.</li>
<li><b>Open to either:</b> buying the ERV and the other ventilation parts. Tell us which you prefer.</li></ul>
<h3>Permits</h3>
<p>We would like you to pull the mechanical permit. If you are willing to pull the geothermal permit as well, we can send the loop field layout and the supplier's design summary.</p>
<h3>Sizes, in inches unless noted</h3>
<p class="cap">Cabinet sizes are from the makers' literature. Sheet metal sizes are as drawn. Positions are dimensioned on M-4 and the sections.</p>
{tbl(["Item", "Size", "Where and clearances"], dims, "sched")}</div></div>"""
    sheet("M-11", "Equipment: what is ordered, sizes", body)

# ============================================================ M-12 rooms and loads
LOAD = dict(heat=35394, sens=37665, lat=3363, total=41028)      # design basis: the load calculation on the mechanical plan
def sheet_rooms():
    import subprocess, tomllib
    flat = tomllib.load(open(os.path.join(ROOT, "model", "config.toml"), "rb"))["ceilings"]["flat_rooms"]
    rooms = [r for r in H["meta"]["rooms"] if not r.get("outside") and r["name"] != "Garage"]
    kd = [r for r in rooms if r["name"] in ("Kitchen", "Dining")]
    rooms = [r for r in rooms if r["name"] not in ("Kitchen", "Dining")] + [dict(name="Kitchen / dining", rect=[min(r["rect"][0] for r in kd), kd[0]["rect"][1], max(r["rect"][2] for r in kd), kd[0]["rect"][3]])]
    tot = sum(DU[i]["cfm"] for i in S_TAG)
    cv = Cv(-3.5, -3.0, 46.5, 54.6, 0.125)
    plan_base(cv, trusses=False, rooms=False)
    rows = []; sums = [0, 0, 0, 0, 0]
    for r in sorted(rooms, key=lambda r: (r.get("upper", False), r["rect"][1], r["rect"][0])):
        a, b, c, d = r["rect"]; w, l = c - a, d - b; area = w * l
        nm = "Kitchen and dining" if r["name"] == "Kitchen / dining" else room(r["name"])
        sup = [i for i in S_TAG if DU[i].get("room") == r["name"]]
        q = sum(DU[i]["cfm"] for i in sup); qb = sum(cfm(i) for i in sup)
        cx, cy = (a + c) / 2, (b + d) / 2
        if r.get("upper"): ceil = "Vaulted, loft floor " + ftin(r["floor"]) + " up"
        elif r["name"] == "Bath 1": ceil = "Flat, under the loft"
        elif any(f[0] - 0.2 <= cx <= f[2] + 0.2 and f[1] - 0.2 <= cy <= f[3] + 0.2 for f in flat): ceil = "Flat 9 ft"
        else: ceil = "Vaulted"
        ext = [n for n, t in (("N", b < 1), ("W", a < 1), ("E", c > 42), ("S", d > 51)) if t]
        rets = [R_TAG[k] for k in R_LIST if R_ROOM.get(k if isinstance(k, str) else k[0]) == nm] if nm != "Main hall" else [R_TAG[k] for k in R_LIST if R_ROOM.get(k if isinstance(k, str) else k[0]) == "Main hall"]
        exs = [X_TAG[i] for i, n_ in X_LIST if n_ == nm]
        hb, cb = LOAD["heat"] * q / tot, LOAD["sens"] * q / tot
        rows.append([f"<b>{nm}</b>", f"{w:.0f} x {l:.0f}", f"{area:.0f}", ceil, " ".join(ext) or "none", ", ".join(S_TAG[i] for i in sup) or "none", q or "", qb or "",
                     ", ".join(rets) or ("open" if nm in ("Living room", "Kitchen and dining", "Family room", "Loft", "Main hall", "Bedroom hall") else "under door"), ", ".join(exs)])
        if not r.get("upper"): sums[0] += area
        sums[1] += q; sums[2] += qb; sums[3] += hb; sums[4] += cb
        if not r.get("upper"):
            small = min(w, l) < 6.5
            cv.text(cx, cy, nm.upper(), 3.6 if small else 4.6, weight="bold", dy=-4 if not small else -3)
            cv.text(cx, cy, f"{w:.0f}' x {l:.0f}'", 3.6 if small else 4.4, dy=2); cv.text(cx, cy, f"{area:.0f} sq ft", 3.6 if small else 4.4, dy=8 if not small else 7, c="#444")
    lf = [r for r in rooms if r.get("upper")][0]; a, b, c, d = lf["rect"]
    cv.text((a + c) / 2, d - 1.2, f"LOFT ABOVE: {c - a:.0f}' x {d - b:.0f}'", 4.0, c=COL["hl"])
    cv.dim((0, 0), (HW, 0), -1.6, "43'-1\" OUT TO OUT"); cv.dim((0, 0), (0, HD), -1.8, "52'-0\" OUT TO OUT"); north_arrow(cv, 44.6, -1.0)
    rows.append(["<b>Total</b>", "", f"<b>{sums[0]:,.0f}</b>", "", "", "", f"<b>{sums[1]}</b>", f"<b>{sums[2]}</b>", "", ""])
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "duct_balance.py")], capture_output=True, text=True).stdout
    st = [re.split(r"\s{2,}", ln.strip()) for ln in out.splitlines() if re.match(r"\s+(Dampers open|Supplies balanced|Supplies and returns)", ln)]
    assert len(st) == 3, "duct_balance.py summary not found"
    lo, hi = st[0], st[2]
    whole = [["Heating load", f"{LOAD['heat']:,} Btuh", "about 31,500 Btuh"], ["Cooling load, sensible", f"{LOAD['sens']:,} Btuh", ""], ["Cooling load, latent", f"{LOAD['lat']:,} Btuh", ""],
             ["Cooling load, total", f"{LOAD['total']:,} Btuh", "about 26,500 Btuh"], ["Size by that load", "4.2 tons nominal", "2.5 to 3 tons"], ["System airflow", f"{SYSTEM_CFM:,} CFM", ""]]
    ductd = [["System airflow at the blower", f"{SYSTEM_CFM:,} CFM"], ["Room airflows added up", f"{tot:,} CFM (each room is sized for the larger of its heating and cooling airflow)"],
             ["Balancing targets", f"Room airflow x {SCALE:.2f}, so they add up to {SYSTEM_CFM:,} CFM. Column 'Balanced CFM'"],
             ["Supply trunk velocity", f"About {SYSTEM_CFM / (18 * 16 / 144):.0f} ft per minute in the 18 x 16"], ["Branch velocities", "Under about 350 ft per minute at the registers' branch ducts"],
             ["Filter, 2 in MERV 13, 18 x 36", f"About {lo[1]} in w.c."], ["Supply side", f"About {lo[2]} to {hi[2]} in w.c."], ["Return side", f"About {lo[3]} to {hi[3]} in w.c."],
             ["Total external static", f"About {lo[4]} to {hi[4]} in w.c. (dampers open, to fully balanced)"]]
    RL = json.load(open(os.path.join(ROOT, "tools", "duct_drawings", "room_loads.json")))
    def d3(o, n): return [f"{round(o, -2):,.0f}", f"{round(n, -2):,.0f}", (f"{round(n, -2) - round(o, -2):+,.0f}" if round(n, -2) != round(o, -2) else "0")]
    cmp_rows = [[f"<b>{o['room']}</b>", f"{o['floor']:.0f}"] + d3(o["heat_orig"], o["heat_new"]) + d3(o["cool_orig"], o["cool_new"]) + [o["cfm_orig"], f"{o['cfm_new']:.0f}", (f"{o['cfm_new'] - o['cfm_orig']:+.0f}" if round(o['cfm_new'] - o['cfm_orig']) else "0")]
                for o in sorted(RL["rooms"], key=lambda o: -o["cfm_orig"])]
    t_ = RL["totals"]
    if t_.get("rack_heat"): cmp_rows.append(["<b>Attic rack</b> (computers and server, on the main return)", "", "", "", "", "", f"{round(t_['rack_heat'], -2):,.0f}", "", "", "", ""])
    cmp_rows.append(["<b>Total</b>", f"<b>{sum(o['floor'] for o in RL['rooms']):,.0f}</b>"] + [f"<b>{x}</b>" for x in d3(t_["heat_orig"], t_["heat_new"]) + d3(t_["cool_orig"], t_["cool_new"])] + [f"<b>{t_['cfm_orig']}</b>", f"<b>{t_['cfm_new']:.0f}</b>", f"<b>{t_['cfm_new'] - t_['cfm_orig']:+.0f}</b>"])
    cmp_head = '<table class="sched"><thead><tr><th rowspan="2">Room</th><th rowspan="2">Sq ft</th><th colspan="3">Heating, Btuh</th><th colspan="3">Cooling, sensible, Btuh</th><th colspan="3">Airflow, CFM</th></tr><tr>' + "<th>Original</th><th>New</th><th>Delta</th>" * 3 + "</tr></thead><tbody>"
    cmp_tbl = cmp_head + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cmp_rows) + "</tbody></table>"
    body = f"""<div class="rooms"><div>{cv.svg()}<p class="cap">Room sizes are inside dimensions, rounded to the foot, from the owner's 3D model. Good for a feel of the house, not for cutting material.</p></div>
<div><h3>Rooms: size and airflow</h3>
{tbl(["Room", "Size, ft", "Sq ft", "Ceiling", "Outside walls", "Supply", "Design CFM", "Balanced CFM", "Return", "Exhaust"], rows, "sched")}
<p class="cap">Return: R tags are ducted returns (M-2), "under door" rooms return through a 1 in undercut, "open" rooms are open to the main return. Kitchen and dining is one open room. Design CFM is the room airflow on the mechanical plan. Balanced CFM is that airflow scaled to the blower.</p>
<div class="cols2" style="grid-template-columns:1fr 1fr"><div><h3>Whole house loads (Manual J)</h3>
{tbl(["", "Design basis", "Owner's second check"], whole, "sched")}
<p class="cap">Design basis is the load calculation on the mechanical plan, and the duct sizes and room airflows follow it. A second check by the owner came out lower, mainly on cooling. The heat pump is ordered at 4 tons (48,700 Btuh cooling, 36,900 Btuh heating at full load, two stage), so nothing here is a question for the bid.</p></div>
<div><h3>Duct design summary (Manual D)</h3>
{tbl(["Item", "Value"], ductd, "sched")}
<p class="cap">Static pressures are the owner's estimate from the duct lengths and fittings as drawn, with flex counted at 1.5 times its length. Each run's size, length and airflow is in the schedules on M-7.</p></div></div>
<h3>Room loads compared: original, new and delta</h3>
{cmp_tbl}
<p class="cap"><b>Original</b> is the load calculation on the mechanical plan. It gives whole house totals and an airflow for each room, not a load for each room, so the original room loads here are the house totals shared out by each room's airflow. <b>New</b> is the owner's own room by room check: each room's walls, roof, glass, slab edge, air leakage and ventilation, plus people and appliances for cooling. The study's computers live in the attic rack in front of the main return, so their heat (1,000 W worst case, about 3,400 Btuh) is its own line: it counts in the house total but no room's airflow is sized for it. The study keeps 3 monitors (150 W) and one person. With the computers in the study instead, the study would need about 245 CFM. New airflow is the 1,368 CFM blower shared out by the larger of each room's heating and cooling share, the same way the original was done, so it also adds up to more than the blower. Attic and clerestory wall areas are counted with the rooms below them. The ducts as drawn follow the original. This table is here so you can see where the two differ.</p></div></div>"""
    sheet("M-12", "Rooms: sizes, airflow and loads", body, 'Plan 1/8" = 1\'-0"')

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
        "s_closet2": (-1.6, -1.2), "s_closet3": (-1.9, -1.0), "s_bed2": (0, 1.6), "s_bath2": (-1.5, -1.6), "s_hall2a": (1.5, 0.9), "s_hall2b": (1.6, 1.0),
        "s_study": (1.2, 1.6), "s_bed3": (1.9, 0.9), "s_laundry": (1.6, 0.9), "s_living1": (-1.2, 1.5), "s_living2": (-1.6, 1.3), "s_closet1": (-1.5, 1.2),
        "s_bath1": (-1.6, 0.9), "s_loft": (1.7, 0.6), "s_family1": (-1.7, -1.3), "s_family2": (1.7, -1.3), "s_bed1": (-1.6, 2.2), "s_bed1b": (1.2, 1.5), "s_utility": (2.0, 0.2),
        "s_powder": (1.2, -1.2), "s_pantry": (1.9, 0.4), "s_kitchen1": (1.4, -0.05), "s_kitchen2": (1.4, -0.05), "s_kitchen3": (1.4, -0.05)}
    for i, tg in S_TAG.items():
        d = DU[i]; g = d["grilles"][0]
        draw_grille(cv, g)
        dx, dy = off.get(i, (1.5, 1.0))
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    # run labels on the longer runs
    lab = {"s_family1": (31.99, 27.5, -90), "s_family2": (37.32, 27.5, -90), "s_bath1": (34.66, 22.5, -90), "s_loft": (35.99, 20.8, -90), "s_living1": (23.99, 18.6, -90),
           "s_living2": (26.66, 18.6, -90), "s_powder": (6.3, 29.2, 0), "s_closet2": (4.7, 7.9, -90), "s_hall2a": (14.66, 15.6, -90)}
    for i, (x, y, rot) in lab.items():
        d = DU[i]
        cv.text(x, y, f'{d["size"]:g}" RD  {ftin(path_len(d) + lead_len(i))}', 4.6, rot=rot, dy=-4 if rot == 0 else 0, dx=-7 if rot else 0)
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
    cv.note(19.2, 6.8, [S_TAG['s_bath2'] + ' hall bath: 6" drop to a 10 x 2-1/2', 'stack in the wall, LOW register'], (DU["s_bath2"]["points"][-1][0], 10.75), 4.8, "middle")
    # ordinates for register centrelines from the west wall
    xs = [DU[i]["grilles"][0]["at"][0] for i in S_TAG] + [XJ, XE]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO REGISTER CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    cv.text(22, 26.5, "LIVING ROOM IS VAULTED", 4.6, c="#999", dy=14)
    notes = f"""<h3>Supply notes</h3><ol>
<li>Design airflow {SYSTEM_CFM:,} CFM. One 18 x 16 in galvanized trunk on the attic deck, drawn at one size for its whole length. A bidder may offer a reduction on the east leg (about 520 CFM there) if the top stays wide enough to carry the 10 in return and the 6 in exhaust that ride on it.</li>
<li>Every branch has a takeoff with a manual volume damper, reachable from the attic.</li>
<li>Round branches are drawn as rigid pipe. Flex is fine with us where you prefer it.</li>
<li><b class="hl">Truss rule:</b> anything crossing the floor trusses is round, 7 in maximum, through the web openings (7 in measured on site to fit). Rectangular duct runs along a truss bay only. Runs that cross trusses: {S_TAG["s_powder"]} (5 trusses).</li>
<li>{S_TAG["s_closet2"]}, {S_TAG["s_closet3"]}: high sidewall registers through the attic wall into the closets, on short stubs off the trunk. <b>{S_TAG["s_bed2"]}, {S_TAG["s_study"]}, {S_TAG["s_bed1"]}, {S_TAG["s_bed1b"]}: LOW 12 x 6 in sidewall registers</b> (centerline 12 in above the floor, level blades) on 12 x 2-1/2 in wall stacks. North bedroom and study: an 8 in bottom takeoff into the truss bay to a stack head over the stack. Master bedroom: two 12 x 6 in side takeoffs off the trunk's north face, each straight down its own stack. {S_TAG["s_bath2"]}: low register on a 10 x 2-1/2 in wall stack. {S_TAG["s_kitchen1"]} to {S_TAG["s_kitchen3"]}: stubs through the clerestory wall into the kitchen.</li>
<li>{S_TAG["s_family1"]}, {S_TAG["s_family2"]}: 8 in runs about 19 ft long in one loft floor truss bay to sidewall registers in the family room.</li>
<li>{S_TAG["s_loft"]}: low sidewall register on the loft north wall, on a 14 x 3-1/4 in stack in the wall. {S_TAG["s_living1"]}, {S_TAG["s_living2"]}: sidewall registers in the living room north wall, within the truss depth.</li>
<li>All ducts are inside the insulated shell, so supply duct insulation is not required by code.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("supply")}{notes}</div>'
    sheet("M-1", "Supply air plan", body, '1/4" = 1\'-0"')

# ============================================================ M-2 return
def sheet_return():
    cv = new_plan(); plan_base(cv, rooms=False)
    all_ducts(cv, "ret"); equip(cv, ghost_erv=True)
    off = {("return_main", 0): (2.2, 0.0), ("return_study_high", 0): (-0.4, -1.6), ("return_bed2", 0): (1.5, -1.6),
           ("return_bed23", 0): (0.9, 2.3), ("return_bed23", 1): (-1.6, 2.0), ("return_bed1_head", 0): (-1.6, -1.7)}
    for ik, tg in R_TAG.items():
        g = DU[ik[0]]["grilles"][ik[1]]
        draw_grille(cv, g, kind="return")
        dx, dy = off.get(ik, (1.5, 1.0))
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    r2 = DU["return_study_high"]["grilles"][0]["at"]
    cv.note(r2[0] + 4.3, r2[1] - 3.6, ["CHECK ON SITE: the roof is close", "over the R2 and R3 return boots"], (r2[0] + 0.3, r2[1] - 0.2), 5.2, "start", c=COL["hl"], weight="bold")
    b1 = DU["return_bed1"]["points"]
    cv.text(17, b1[5][1], '10" RD MASTER BEDROOM RETURN, RIDES ON TOP OF THE SUPPLY TRUNK', 5.2, weight="bold", dy=10.5)
    cv.note(44.6, 19.3, ['30 x 8 HIGH grille into a', '50 x 10 header box', 'above the trunk'], (DU["return_bed1_head"]["points"][0][0] + 1.5, 15.6), anchor="end")
    cv.note(9.6, 17.6, ['10" flex in one truss bay,', ftin(path_len(DU["return_bed23"])) + ', up into the bottom', 'of the main return trunk'], (7.99, 17.6), anchor="start")
    cv.note(-1.0, 12.6, ['6" flex branch crosses', 'one truss into the 10"'], (6.9, 12.9), anchor="end")
    md = DU["return_main_deck"]["points"]
    cv.note(13.2, 26.4, ['34 x 14 lined trunk on deck', '14 x 36 lined drop box', '34 x 20 grille, high on wall'], (9.0, 25.6), anchor="start")
    cv.note(-1.0, 24.0, ['14 x 24 RETURN PLENUM', 'along 18 x 36 filter rack'], (DU["return_plenum"]["points"][0][0], 24.4), anchor="end")
    cv.note(-1.0, 16.5, ['10" drops off the trunk top', 'to the deck, runs south', 'to the return plenum'], (b1[7][0], 16.5), anchor="end")
    cv.note(25.6, 7.4, [R_TAG[("return_study_high", 0)] + ': 22 x 4-1/2 high grille,', '20 x 4 flat boot into the 10" return'], (25.6, 10.4), 4.8, "middle")
    cv.note(8.5, 7.4, [R_TAG[("return_bed2", 0)] + ': 22 x 4-1/2 high grille,', '20 x 4 flat boot into the 10" return'], (8.5, 10.4), 4.8, "middle")
    xs = [DU[i]["grilles"][k]["at"][0] for i, k in R_TAG]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO GRILLE CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    notes = """<h3>Return notes</h3><ol>
<li><b>Main return (R1):</b> 34 x 20 in grille high on the main hall wall above the attic deck, over the utility room door. Lined 14 x 36 in drop box and lined 34 x 14 in trunk on the deck to the return plenum. 1 in acoustic liner. Three turns between grille and filter, on purpose, for quiet.</li>
<li><b>Closed rooms have ducted returns.</b> North bedroom, study and master bedroom: <b>HIGH</b> return grilles at the top of the attic wall (their supplies are low). West bedroom (9 ft ceiling): two low 14 x 8 in grilles (centerline 12 in above the floor) on 12 x 2-1/2 in stacks up 2x4 stud bays, the only return stacks.</li>
<li>Each west bedroom stack ends in a <b>stack head</b> on the top plate: a sheet metal box about 12 x 4 in with a round collar on its south face. See detail F on M-5.</li>
<li><b class="hl">Stacks pass through bearing top plates.</b> Each slot is about 12 in wide between trusses and gets a 16 ga strap across the plate. The owner is working out the plate cuts and straps with the framer.</li>
<li><b>Master bedroom:</b> a 30 x 8 in high grille into a 50 x 10 in header box above the supply trunk, then one 10 in round rides on top of the trunk, drops to the deck and runs to the return plenum. It crosses no trusses.</li>
<li><b>Study and north bedroom:</b> each one 22 x 4-1/2 in high grille with a flat 20 x 4 in boot over the exhaust main into the side of the master bedroom return. No stacks, no trusses.</li>
<li>The utility room has no return or transfer grille, on purpose: the litter box exhaust keeps it slightly under suction.</li>
<li>Return flex is drawn R-6 insulated flex, pulled tight, supported every 4 ft.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("ret")}{notes}</div>'
    sheet("M-2", "Return air plan", body, '1/4" = 1\'-0"')

# ============================================================ M-3 ventilation
def sheet_vent():
    cv = new_plan(); plan_base(cv, rooms=False)
    all_ducts(cv, "vent"); equip(cv)
    off = {"ex_bath1": (-1.8, 1.2), "ex_bath2": (-1.3, -1.6), "ex_powder": (2.3, 0.6), "ex_litter": (2.6, -0.9), "ex_bath1_wc": (-1.6, 1.0)}
    for i, tg in X_TAG.items():
        g = DU[i]["grilles"][0]
        draw_grille(cv, g, kind="exhaust")
        dx, dy = off[i]
        cv.tag(g["at"][0] + dx, g["at"][1] + dy, tg, (g["at"][0], g["at"][1]))
    for i in ("mua_fan", "mua_damper"):
        it = IT[i]; cv.rect(it["at"][0] - 0.45, it["at"][1] - 0.6, it["at"][0] + 0.45, it["at"][1] + 0.6, 0.8, "#000", "#fff")
    em = DU["ex_main"]["points"]; ew = DU["ex_main_w"]["points"]
    cv.text(14.5, em[5][1], '6" RD EXHAUST MAIN, RIDES ON TOP OF THE SUPPLY TRUNK', 5.2, weight="bold", dy=-7)
    cv.text(34.5, em[3][1], '6" RD EXHAUST MAIN ON TRUNK TOP', 5.0, weight="bold", dy=-7)
    cv.note(44.6, 24.5, ['E1: 6" in one loft floor', 'truss bay, ' + ftin(path_len(DU["ex_bath1"])) + ',', 'then up onto the deck'], (39.99, 23.5), anchor="end")
    cv.note(30.4, 26.2, ['E5: 4" master toilet room, ' + ftin(path_len(DU["ex_bath1_wc"])), 'tees off the 6" main, down the', 'trunk face, south in one bay'], (33.62, 26.2), anchor="end")
    cv.note(9.6, 9.6, ['6" increases to 8" here, west', 'of the return boot over it'], (ew[0][0], 11.5), 4.8, "start")
    vt = IT["vent_terminal"]["at"]; cv.rect(-0.35, vt[1] - 0.15, 0.55, vt[1] + 0.15, 0.6, "#777", "#fff")
    cv.note(-1.0, 17.2, ['3" plumbing vent out the wall', '(by the plumber)'], (-0.35, vt[1]), anchor="end", c="#777")
    cv.note(-1.0, 22.9, ['WC-2: 8" ERV exhaust hood'], (0, IT["erv"]["at"][1] - 6.7 if False else DU["erv_wall_1"]["points"][-1][1]), anchor="end")
    cv.note(-1.0, 33.7, ['WC-1: 12" shared intake hood,', '12 x 10 x 8 wye just inside'], (0, DU["fresh_air_shared"]["points"][0][1]), anchor="end")
    cv.note(-1.0, 27.4, ['8" insulated ERV exhaust', 'along the west wall, ' + ftin(path_len(DU["erv_wall_1"]))], (0.85, 27.4), anchor="end")
    cv.note(-1.0, 19.2, ['8" exhaust main and 8" fresh', 'air side by side over the', 'heat pump (fresh air east)'], (3.06, 22.0), anchor="end")
    cv.note(13.2, 31.6, ['10" MAKEUP AIR, insulated, ' + ftin(path_len(DU["mua"])), 'fan and damper on the east run, then north past', 'the ERV and down into the top of the return trunk', 'see enlarged plan M-4 and section C on M-6'], (6.4, 31.6), anchor="start")
    cv.note(13.2, 29.0, ['E3: 4" powder room exhaust, ' + ftin(path_len(DU["ex_powder"]))], (5.6, 32.2), anchor="start")
    cv.note(13.2, 21.4, ['E4: 4" litter box exhaust with a', '20 CFM constant airflow regulator'], (5.4, 23.15), anchor="start")
    cv.note(13.2, 26.6, ['Water heater air: two 8" insulated flex', 'ducts up to the deck, open ended.', 'Not connected to any other duct.'], (8.2, 27.0), anchor="start")
    cv.note(13.2, 23.6, ['ERV-1: top port model.', 'What it does: sheet M-10.'], (IT["erv"]["at"][0] + 0.9, IT["erv"]["at"][1] + 0.4), 5.0, "start")
    xs = [DU[i]["grilles"][0]["at"][0] for i in X_TAG]
    ordinates(cv, xs, 0, -1.2, "RUNNING DIMENSIONS FROM THE OUTSIDE OF THE WEST WALL TO GRILLE CENTERLINES. NORTH TO SOUTH POSITIONS ARE IN THE SCHEDULE, M-7. HOUSE IS 43'-1\" x 52'-0\" OUT TO OUT.")
    overall_dims(cv); break_line(cv); north_arrow(cv, 44.6, -1.6)
    notes = """<h3>Ventilation notes</h3><ol>
<li><b>ERV-1</b> (65 to 210 CFM class, top port model: four 6 in ports on top, hung level on chains just above the deck, access door to the south) is the whole house ventilator and the only bathroom exhaust. There are no bath fans.</li>
<li><b>Exhaust pickups:</b> E1 master bath shower, E2 hall bath, E3 powder room, E4 utility room (litter box), E5 master toilet room. 20 CFM each all the time, more on boost. E1, E2, E3 and E5 are <b>round adjustable exhaust valves</b> (metal, screw in center cone), not rectangular grilles: each bathroom is set to 20 CFM at its valve, from inside the room. E4 is a 6 x 6 filter grille with a 20 CFM constant airflow regulator in its duct.</li>
<li><b>Exhaust main:</b> 6 in from the master bath to just past the north bedroom return boot, 8 in from there to the ERV. The 6 in passes under both 20 x 4 in return boots with about 1/4 in to spare. It lies on top of the supply trunk and crosses no trusses.</li>
<li><b>Fresh air:</b> 8 in from the ERV, north over the heat pump beside the exhaust main, into the top of the supply trunk about 2-1/2 ft past the plenum (clear of the electric heater). No added backdraft damper: the ERV has motorized dampers at its ports. Blower interlock wire from ERV to heat pump.</li>
<li><b>Outdoor side:</b> 8 in exhaust to hood WC-2 and 8 in intake from the shared 12 in hood WC-1. Both insulated R-8 with the vapor jacket outside. The exhaust rises, passes over the intake port, and runs north along the west wall. The intake leaves the wye and angles 45 degrees to its port. The two hoods are 12 ft 6 in apart. The exhaust duct falls slightly toward its hood so any condensation runs outdoors.</li>
<li><b>Range hood makeup air:</b> about 600 CFM, into the return side so the heat pump filters and conditions it. 10 in insulated duct from the shared hood, east along the clerestory wall with an inline fan and a motorized damper, then north past the east side of the ERV and down into the top of the 34 x 14 return trunk just before the return plenum. The hood's pressure switch opens the damper and starts the fan. The blower already runs with the ERV. The owner's controls ask for heating or cooling while it runs in cold or hot weather.</li>
<li><b>Range hood exhaust</b> (not in this plan area): 3-1/4 x 10 in duct, about 2 ft with one flat elbow, from the hood insert straight out the west wall of the kitchen to a wall cap about 7 ft above the floor.</li>
<li>Three boost timers (one per bathroom) and the low voltage wiring: include them if you do that work, or tell us and the owner will arrange it.</li></ol>"""
    body = f'<div class="plan">{cv.svg()}</div><div class="side"><h3>Legend</h3>{legend("exhaust")}{notes}</div>'
    sheet("M-3", "Ventilation plan: ERV, bath exhaust, makeup air", body, '1/4" = 1\'-0"')

# ============================================================ M-4 enlarged mechanical area
def sheet_mech():
    cv = Cv(-6.5, 10.6, 19.6, 36.35, 0.375)
    plan_base(cv, rooms=False)
    order = sorted(E["ducts"], key=lambda d: (max(p[2] for p in d["points"])))
    for d in order: draw_duct(cv, d, COL.get(sysof(d), "#ddd"))
    hp = draw_item_box(cv, IT["heat_pump"]); cv.text((hp[0] + hp[2]) / 2, (hp[1] + hp[3]) / 2 + 0.6, "HP-1", 7, weight="bold")
    cv.text((hp[0] + hp[2]) / 2 - 0.25, (hp[1] + hp[3]) / 2 - 0.9, '21.7" W x 56" L x 21.2" H', 4.6, rot=-90); cv.text((hp[0] + hp[2]) / 2 + 0.25, (hp[1] + hp[3]) / 2 - 0.9, 'on a 6-1/2" pad', 4.6, rot=-90)
    ev = draw_item_box(cv, IT["erv"], fill="#fff"); cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, "ERV-1", 6.4, weight="bold", dy=-3)
    cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, '21" x 21-7/8"', 4.4, dy=4); cv.text((ev[0] + ev[2]) / 2, (ev[1] + ev[3]) / 2, '19-1/2" high', 4.4, dy=10)
    RN = {r["id"]: r for r in E["runs"]}
    cl = [(min(p[0], cv.x1 - 0.2), p[1]) for p in RN["hp_cond_line"]["points"]]
    cv.pl([cl[0]] + [q for a, q in zip(cl, cl[1:]) if q != a], 1.1, "#0a7d74", dash="3,1.5")
    cp = IT["condensate_pump"]; cv.rect(cp["at"][0] - 0.33, cp["at"][1] - 0.25, cp["at"][0], cp["at"][1] + 0.25, 0.8, "#0a7d74", "#fff")
    cv.note(-0.6, 26.5, ['CP-1 condensate pump beside the', 'EZ-Trap, 3/8" line to washer box'], (cp["at"][0] - 0.33, cp["at"][1]), anchor="end", c="#0a7d74")
    cv.note(cv.x1 - 0.3, 20.5, ['3/8" condensate line under the', 'roof, on to the washer box in the', 'laundry south wall at ' + ftin(RN["hp_cond_drop"]["points"][0][0])], (cv.x1 - 0.3, 22.15), anchor="end", c="#0a7d74")
    for d in E["ducts"]:
        for g in d.get("grilles", []):
            if cv.x0 < g["at"][0] < cv.x1 and cv.y0 < g["at"][1] < cv.y1: draw_grille(cv, g, kind="supply" if d["type"] == "supply" else "ret")
    names = {"mua_fan": "F-1 FAN", "mua_damper": "MD-1"}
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
    xs = [DU[f"s_kitchen{n}"]["points"][0][0] for n in (1, 2, 3)] + [km[1][0]]
    cv.line((0, 36.0), (km[1][0], 36.0), 0.35)
    for x in [0] + xs:
        cv.line((x, 35.8), (x, 36.2), 0.5)
        if x: cv.text(x, 36.0, ftin(x), 5.0, dy=-3)
    cv.text(-0.3, 36.0, "0", 5, "end", dy=2)
    cv.text(13.0, 36.0, "from outside of west wall: kitchen stubs, end of kitchen duct", 4.8, "start", dy=2, c="#444")
    rm = DU["return_main_deck"]["points"]
    cv.dim((rm[1][0], rm[0][1] + 17 / 12), (rm[0][0], rm[0][1] + 17 / 12), 0.45, None, side=-1)
    tr = DU["supply_trunk"]["points"]
    # labels
    def n(x, y, lines, to, anchor="start", **kw): cv.note(x, y, lines, to, 5.4, anchor, **kw)
    n(13.0, 12.9, ['18 x 16 SUPPLY TRUNK on deck,', 'north then east. On top of it:', 'exhaust main (north side), 6" then 8"', '10" master bedroom return (south side)'], (9.5, 12.0))
    n(13.0, 15.4, ['10" return comes off the trunk top,', 'down to the deck, south to the plenum'], (5.11, 15.6))
    n(13.0, 17.6, ['8" bottom takeoff to ' + S_TAG['s_bed3'] + ' in the truss bay'], (3.99, 15.2))
    n(13.0, 19.4, ['10" flex return from north and west', 'bedrooms, in one truss bay below deck'], (7.99, 19.0))
    n(-0.6, 20.4, ['26 x 24 SUPPLY PLENUM', '12 x 10 south main drops', 'off its west side into', 'the 2nd truss bay'], (2.3, 21.6), "end")
    n(13.0, 21.6, ['E4 litter box exhaust, 4", regulator CAR-1'], (5.4, 23.15))
    n(13.0, 23.4, ['R1 MAIN RETURN: 34 x 20 grille high on hall wall,', '14 x 36 lined drop box, 34 x 14 lined trunk'], (11.4, 24.3))
    n(13.0, 25.6, ['14 x 24 RETURN PLENUM, ' + ftin(abs(DU["return_plenum"]["points"][0][1] - DU["return_plenum"]["points"][1][1])) + ' long, on 18 x 36 filter rack', '(east side of heat pump)'], (5.4, 25.6))
    n(13.0, 28.9, ['Water heater air, 8" insulated flex x 2 (open ends)'], (8.4, 28.6))
    n(13.0, 30.0, ['E3 powder exhaust 4" on deck, up into exhaust main'], (4.9, 30.3))
    n(-0.6, 24.6, ['Exhaust main 8" at ' + ftin(DU["ex_main_w"]["points"][5][2] - DECK), 'above deck, fresh air 8"', 'beside it (east) at ' + ftin(DU["erv_to_supply"]["points"][1][2] - DECK), 'over the heat pump'], (3.06, 24.8), "end")
    n(-0.6, 18.6, ['Fresh air drops onto the', 'trunk top and enters it', '2-1/2 ft past the plenum'], (DU["erv_to_supply"]["points"][-1][0], DU["erv_to_supply"]["points"][-1][1]), "end")
    n(-0.6, 28.4, ['8" insulated ERV exhaust', 'along wall to WC-2, ' + ftin(DU["erv_wall_1"]["points"][-1][2] - DECK), 'above deck'], (1.0, 28.4), "end")
    n(-0.6, 31.6, ['8" insulated ERV intake', 'from the wye, 45 degrees', 'to the ERV'], (1.0, 33.3), "end")
    n(-0.6, 34.6, ['WC-1 12" intake hood', 'and 12 x 10 x 8 wye'], (0.3, in_y), "end")
    n(-0.6, 22.9, ['WC-2 8" exhaust hood'], (0, ex_y), "end")
    n(13.0, 32.6, ['10" MAKEUP AIR, ' + ftin(mu[1][2] - DECK) + ' above deck: fan and damper', 'on the east run, then north past the ERV.', 'F-1 about 13-1/2" dia x 20" long. MD-1 10" dia x 12" long.'], (mu[1][0], mu[1][1]))
    n(13.0, 27.1, ['10" MAKEUP AIR drops into the top of the', '34 x 14 return trunk, ' + ftin(mu[2][0]) + ' from the west wall'], (mu[2][0], mu[2][1]))
    n(13.0, 34.4, ['14 x 8 KITCHEN DUCT on deck, against the wall'], (9.6, 34.0))
    n(13.0, 34.9, [', '.join(S_TAG[f's_kitchen{k}'] for k in (1, 2, 3)) + ': 8" stubs through clerestory wall'], (10.66, 34.8))
    n(-0.6, 16.6, [S_TAG['s_utility'] + ' utility, ' + S_TAG['s_powder'] + ' powder (6")', 'and ' + S_TAG['s_pantry'] + ' pantry come off', 'the south main below deck'], None, "end", c="#444")
    plan_rooms(cv, 6.0, 36.0); north_arrow(cv, 18.4, 12.0)
    notes = f"""<h3>Mechanical area notes</h3><ol>
<li><b>HP-1:</b> 4 ton nominal horizontal water to air geothermal heat pump (GeoComfort GZT048), right hand return, with a bolt on 15 kW electric heater and an 18 x 36 in filter rack for 2 in filters. Furnished and set by the owner on a 6-1/2 in pad. Supply out the north end, return and filter on the east side, water connections on the south end, 2 ft service aisle along the west wall. Cabinet 21.7 W x 21.2 H x 56 L in. Supply opening 11.6 x 12.5 in.</li>
<li>The unit is ordered. Its discharge can be changed on site (out the end, or out the side opposite the return). The layout uses the end, straight north into the plenum. If it ends up on the side, the plenum changes to suit.</li>
<li>Canvas connectors at the supply and return collars.</li>
<li><b>ERV-1</b> is the top port model. It hangs level on chains south of the heat pump (2 ft 6 in clear of the heat pump's controls end, kept open for service), underside about {ftin(IT["erv"]["at"][2] - DECK)} above the deck, control box on its west side, access door facing south (13 in clear needed, about 14-1/2 in to the makeup air fan). House ports on the north side, outdoor ports on the south. All four ducts leave from the top. What each one does: M-10.</li>
<li>Roof underside is about {ftin(roof(25.2) - DECK)} above the deck at the heat pump and {ftin(roof(12.0) - DECK)} at the north leg of the trunk.</li>
<li><b>CP-1:</b> mini condensate pump with a safety switch on the deck beside the EZ-Trap. No gravity route reaches the laundry, so a 3/8 in tube crosses the aisle on the deck, runs north along the foot of the west wall, climbs that wall just north of the ERV exhaust duct, follows the attic ceiling to the laundry's south wall, and drops inside that wall to a recessed washer outlet box (air gap over the standpipe). Needs a 120 V outlet by the unit. By the owner.</li>\n<li>Not drawn, by owner or others: geothermal piping and flow center, secondary drain pan and float switch, electrical.</li></ol>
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
    em = DU["ex_main"]["points"][-1]; rb = DU["return_bed1"]["points"][5]
    rnd(cv, em[1], em[2], 6, COL["exhaust"]); rnd(cv, rb[1], rb[2], 10, COL["ret"])
    # low supply: 8 in bottom takeoff into the truss bay, stack head, wall stack, low register (as built layout, 12/2026)
    sb = DU["s_bed2"]["points"]; g = DU["s_bed2"]["grilles"][0]
    box(cv, sb[0][1] - 4 / 12, DECK, sb[0][1] + 4 / 12, ZTRC - 8 / 12, COL["supply"], 0.7)
    box(cv, sb[2][1], ZT - 4 / 12, sb[0][1] + 4 / 12, ZT + 4 / 12, COL["supply"], 0.7)
    box(cv, 10.72, 0.75, 10.9, CEIL + 0.03, COL["supply"], 0.6)
    box(cv, 10.70, CEIL, 11.03, CEIL + 0.86, COL["supply"], 0.7)
    box(cv, 10.56, 0.75, 10.66, 1.25, "#000")
    # high return grille and flat boot into the 10 in return on the trunk top
    rg = DU["return_bed2"]["grilles"][0]; rp = DU["return_bed2"]["points"]
    box(cv, rg["at"][1] - 0.12, rg["at"][2] - 2.25 / 12, rg["at"][1] + 0.02, rg["at"][2] + 2.25 / 12, "#000")
    box(cv, 10.95, rp[0][2] - 2 / 12, rp[-1][1], rp[0][2] + 2 / 12, COL["ret"], 0.7)
    # room labels and notes
    cv.text(5.2, -4.5, "NORTH BEDROOM (VAULTED)", 5.6, c="#777"); cv.text(15.8, -4.5, "WEST BEDROOM (9 FT CEILING)", 5.6, c="#777")
    cv.text(17.6, -11.7, "CONDITIONED ATTIC", 5.6, c="#777")
    cv.line((10.95, -CEIL), (20.5, -CEIL), 0.6)
    cv.note(7.4, -9.5, ["High return grille 22 x 4-1/2, flat 20 x 4", "boot over the exhaust main into the 10\" return"], (rg["at"][1], -rg["at"][2]), 5.2, "end")
    cv.note(15.2, -13.2, ['10" master bedroom return on trunk top'], (rb[1] + 0.2, -rb[2] - 0.3), 5.2, "start")
    cv.note(8.3, -10.5, ['6" exhaust main on trunk top'], (em[1], -em[2] - 0.25), 5.2, "end")
    cv.note(6.6, -2.7, ["LOW supply register 12 x 6, level blades,", "12 x 2-1/2 stack in 2x4 wall", "(north bedroom shown, study similar)"], (10.6, -1.0), 5.2, "end")
    cv.note(13.2, -7.6, ["Stack head on the top plate, 8\" bottom", "takeoff from the trunk in the truss bay.", "Plate strapped, see detail F"], (10.9, -(CEIL + 0.5)), 5.2, "start")
    # heights
    zdim(cv, 19.6, 0, CEIL, 0.0001, "9'-0\" CEILING"); zdim(cv, 18.6, CEIL, DECK, 0.0001, "1'-0⅝\"")
    cv.text(20.3, -DECK, "ATTIC DECK " + ftin(DECK, True) + " ABOVE SLAB", 5, "end", dy=-3.5)
    zdim(cv, 8.6, 0, rg["at"][2], 0.0001, ftin(rg["at"][2]) + " TO GRILLE CL")
    zdim(cv, 9.6, 0, 1.0, 0.0001, "1'-0\"")
    zdim(cv, YN + 2.2, DECK, roof(YN + 2.2), 0.0001, ftin(roof(YN + 2.2) - DECK) + " CLEAR")
    cv.dim((10.95, -DECK - 0.0), (YN - 0.75, -DECK), 1.35, ftin(YN - 0.75 - 10.95), side=-1)
    cv.dim((YN - 0.75, -DECK), (YN + 0.75, -DECK), 1.35, "1'-6\"", side=-1)
    cv.dim((0, 0), (10.95, 0), 1.0, ftin(10.95) + " OUTSIDE OF N. WALL TO ATTIC FACE OF WALL", side=-1)
    zdim(cv, -1.6, 0, 9.0, 0.0001, "9'-0\" N. WALL")
    sec_title(cv, -2.4, 15.6, "A  SECTION AT THE NORTH TRUNK, LOOKING EAST", 'Scale 3/8" = 1\'-0". Cut north to south through the north bedroom low supply ' + S_TAG["s_bed2"] + ' and high return ' + R_TAG[("return_bed2", 0)] + '.')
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
    rnd(cv, w1[-1][1], w1[-1][2], 8, "#fff", 1.2); cv.circ(w1[-1][1], -w1[-1][2], 0.62, 0.6, "#000")
    rnd(cv, fa[1], fa[2], 12, "#fff", 1.2); cv.circ(fa[1], -fa[2], 0.71, 0.6, "#000"); rnd(cv, fa[1], fa[2], 10, COL["outdoor"], 0.8)
    km = DU["supply_kitchen_main"]["points"][0]; box(cv, km[1] - 7 / 12, km[2] - 4 / 12, km[1] + 7 / 12, km[2] + 4 / 12, COL["supply"])
    # notes
    cv.note(20.0, -20.6, ['WC-2: 8" ERV exhaust hood'], (w1[-1][1], -w1[-1][2] - 0.6), 5.2, "middle")
    cv.note(31.0, -20.9, ['WC-1: 12" shared intake hood,', '10" makeup air runs east from it (toward viewer)'], (fa[1], -fa[2] - 0.7), 5.2, "end")
    cv.note(24.6, -17.6, ['8" fresh air to the supply trunk,', 'beside and above the 8" exhaust main'], (25.4, -fs[2][2] - 0.33), 5.2, "middle")
    cv.note(15.0, -15.6, ['Fresh air enters the trunk top', ftin(sp[1][1] - fs[-1][1]) + ' past the plenum'], (fs[-1][1], -(fs[-2][2] + 0.33)), 5.2, "middle")
    cv.note(35.6, -16.4, ['Outdoor ducts (insulated):', 'exhaust runs north on the', 'west wall beyond, intake', 'angles south to hood WC-1'], (w1[1][1] + 0.3, -(w1[1][2] - 0.2)), 5.0, "start")
    cv.text(km[1] + 7 / 12, -(km[2] + 0.62), "14 x 8 KITCHEN DUCT", 4.6, "end")
    cv.text(12.4, -18.2, "CONDITIONED ATTIC, LOOKING AT THE WEST WALL", 5.6, "start", c="#777")
    cv.text(11.2, -DECK, "ATTIC DECK " + ftin(DECK, True) + " ABOVE SLAB", 5, "start", dy=-3)
    zdim(cv, w1[-1][1] - 1.3, DECK, w1[-1][2], 0.0001, ftin(w1[-1][2] - DECK) + " TO CL")
    zdim(cv, 33.05, DECK, fa[2], 0.0001, ftin(fa[2] - DECK) + " TO CL")
    zdim(cv, 27.9, DECK, ew[5][2], 0.0001, ftin(ew[5][2] - DECK) + " TO CL")
    cv.text(12.4, -17.7, "Deck to roof underside at the supply plenum: " + ftin(roof(19.4) - DECK), 5.0, "start", c="#777")
    cv.dim((hy + 28 / 12, -(DECK + 0.9)), (ey, -(DECK + 0.9)), -0.0001, ftin(ey - hy - 28 / 12))
    cv.dim((w1[-1][1], -19.2), (fa[1], -19.2), 0.0001, ftin(fa[1] - w1[-1][1]) + " HOOD TO HOOD")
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
    pts = [(1.9, z), (mu[1][0], z)]
    cv.pl([(x, -zz) for x, zz in pts], 10 / 12 * cv.k, "#000"); cv.pl([(x, -zz) for x, zz in pts], 10 / 12 * cv.k - 1.6, COL["outdoor"])
    parts = [("mua_fan", 20, 13.5, "F-1", "inline fan"), ("mua_damper", 12, 11.5, "MD-1", "motorized damper")]
    cv.circ(mu[1][0], -z, 5 / 12, 0.9, "#000", COL["outdoor"]); cv.circ(mu[1][0], -z, 0, 0, "#000", "#000", r_pt=1.2)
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
    cv.note(mu[1][0] + 1.0, -15.4, ['10" elbow: turns north here (away from', 'viewer), runs ' + ftin(mu[1][1] - mu[2][1]) + ' level and drops into', 'the top of the return trunk. See M-4.'], (mu[1][0] + 0.3, -(z + 0.3)), 5.2, "start")
    cv.note(-1.2, -15.9, ['WC-1: 12" intake hood', '12 x 10 x 8 wye inside'], (-0.4, -(z + 0.71)), 5.2, "end")
    cv.text(6.9, -(km[0][2]) , "14 x 8 KITCHEN DUCT ON DECK", 4.8, dy=1.6) if False else None
    cv.text(8.7, -(km[0][2] - 0.62), "14 x 8 KITCHEN DUCT ON DECK, AGAINST THE CLERESTORY WALL", 4.6, "middle") if False else None
    sec_title(cv, -3.2, 17.1, "C  SECTION ALONG THE MAKEUP AIR RUN, LOOKING NORTH", 'Scale 3/8" = 1\'-0". Cut west to east just north of the clerestory wall. Floor trusses are cut across (16 in o.c.).')
    return cv

def section_return():
    """D: west to east through the main return, looking north."""
    cv = Sec(-3.4, 7.2, 18.2, 17.6, 0.375)
    box(cv, 0, 7.2, T, 16.8, "#8a8a8a", 0.5)
    truss_cut(cv, T, 12.12)
    box(cv, 12.12, 0, 12.5, DECK + 0.02, "#a8a8a8", 0.5)                          # hall wall below the grille
    g = DU["return_main"]["grilles"][0]; gz0, gz1 = g["at"][2] - g["size"][1] / 24, g["at"][2] + g["size"][1] / 24
    box(cv, 12.12, gz1, 12.5, 16.8, "#a8a8a8", 0.5)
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
    w1 = DU["erv_wall_1"]["points"][-2]; rnd(cv, w1[0], w1[2], 8, COL["outdoor"])
    b23 = DU["return_bed23"]["points"][-1]; rnd(cv, b23[0], ZT, 10, COL["ret"], dash="3 2")
    cv.pl([(b23[0] - 5 / 12, -(ZT + 0.2)), (b23[0] - 5 / 12, -(DECK + 0.03))], 0.6); cv.pl([(b23[0] + 5 / 12, -(ZT + 0.2)), (b23[0] + 5 / 12, -(DECK + 0.03))], 0.6)
    # notes and heights
    cv.note(15.8, -16.3, ["R1: 34 x 20 return grille", "on the main hall wall"], (12.56, -(gz1 - 0.3)), 5.2, "middle")
    cv.note(9.6, -16.4, ["14 x 36 lined drop box", "on the deck behind the wall"], (rr[0][0], -(rr[0][2] - 0.4)), 5.2, "middle")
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
    sec_title(cv, -3.2, 17.4, "D  SECTION AT THE MAIN RETURN, LOOKING NORTH", 'Scale 3/8" = 1\'-0". Cut west to east through the hall grille, drop box, lined trunk, return plenum and heat pump. Red dashes: air path, three turns.')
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
    cv.note(12.0, -1.6, ["14 x 8 return grille or 12 x 6 supply register", "on a wall stack boot, centerline 12 in up"], (10.66, -1.0), 5.2, "start")
    cv.text(9.7, -5.0, "ROOM", 5.2, c="#777"); cv.text(12.6, -6.4, "HALL OR ROOM", 5.2, c="#777") if False else None
    zdim(cv, 9.9, 0, 1.0, 0.0001, "1'-0\""); zdim(cv, 9.3, 0, CEIL, 0.0001, "9'-0\"")
    sec_title(cv, 9.0, 11.1, "F  WALL STACK", 'Scale 1/2" = 1\'-0". West bedroom returns, north bedroom and study supplies.')
    return cv

def sheet_sections():
    a, b, c, d, e, f = section_trunk(), section_west(), section_mua(), section_return(), detail_truss(), detail_stack()
    cap = '<p class="cap"><b class="hl">Truss rule.</b> Web triangle measured on site: 19-1/2 in base, 13 in legs, 8-1/2 in high. A 7.4 in circle fits, so round duct across the trusses is 7 in maximum (6 in passes easily). Need more air: add a second run. Truss supplier to confirm before 7 in is used.</p>'
    body = f'<div class="secs"><div class="row">{a.svg()}<div class="col">{e.svg()}{cap}{f.svg()}</div></div></div>'
    sheet("M-5", "Section A, truss and wall stack details", body, "As noted")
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
        lead = lead_len(i)
        if lead: n90, n45 = 1, 0
        if i == "s_loft": m, hgt = "Low sidewall, loft", "CL 1'-0\" above loft floor"
        stack = "1" if i in ("s_bath2", "s_bed2", "s_study", "s_bed1", "s_bed1b") else ""
        rows.append([f"<b>{tg}</b>", room(d["room"]), cfm(i), f'{g["size"][0]:g} x {g["size"][1]:g}', m, hgt, size_str(d), SRC.get(d["parent"], d["parent"]), ftin(path_len(d) + lead), n90 or "", n45 or "",
                     br.get("crosses") or "", stack, where(d), ftin(g["at"][0]), ftin(g["at"][1])])
    sup = tbl(["Tag", "Room", "CFM", "Register", "Mounting", "Height", "Branch", "From", "Length", "90s", "45s", "Truss<br>crossings", "Wall<br>stacks", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    rows = []
    RDUCT = {("return_main", 0): ("34 x 14 lined trunk + drop box", "return_main_deck", 0, "on deck"), ("return_study_high", 0): ("20 x 4 flat boot", "return_study_high", 0, "above trunk"),
             ("return_bed2", 0): ("20 x 4 flat boot", "return_bed2", 0, "above trunk"), ("return_bed23", 0): ('10" flex', "return_bed23", 1, "in trusses"),
             ("return_bed23", 1): ('6" flex to 10" flex', "return_bed3b", 1, "in trusses"), ("return_bed1_head", 0): ('50 x 10 header, 10" rd', "return_bed1", 0, "on trunk top")}
    for ik, tg in R_TAG.items():
        g = DU[ik[0]]["grilles"][ik[1]]; m, hgt = mount(g, DU[ik[0]]); ds, did, stk, wh = RDUCT[ik]
        L = ftin(path_len(DU[did])) if did else ""; cr = (BOM_RUN.get(did, {}).get("crosses") or "") if did else ""
        if did == "return_bed3b": cr = 1
        rows.append([f"<b>{tg}</b>", R_ROOM[ik[0]], f'{g["size"][0]:g} x {g["size"][1]:g}', m, hgt, ds, L, cr, stk or "", wh, ftin(g["at"][0]), ftin(g["at"][1])])
    ret = tbl(["Tag", "Room", "Grille", "Mounting", "Height", "Duct", "Length", "Truss<br>crossings", "Wall<br>stacks", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    rows = []
    XD = {"ex_bath1": ('6" round valve', '6" rd', "in one truss bay, then on trunk top", "45-50 boost"), "ex_bath2": ('6" round valve', '6" rd', "stub through the attic wall", "45-50 boost"),
          "ex_powder": ('4" round valve', '4" rd', "up through deck, on deck, up to main", "45-50 boost"), "ex_litter": ("6 x 6 filter grille", '4" rd', "up through one bay, regulator", "20 fixed"),
          "ex_bath1_wc": ('4" round valve', '4" rd', "tee off main, down trunk face, one truss bay", "45-50 boost")}
    for i, rm in X_LIST:
        d = DU[i]; g = d["grilles"][0]; m, hgt = mount(g, d); gs, ds, wh, bo = XD[i]; n90, n45 = bends(d)
        rows.append([f"<b>{X_TAG[i]}</b>", rm, "20", bo, gs, m, hgt, ds, ftin(path_len(d)), n90 or "", wh, ftin(g["at"][0]), ftin(g["at"][1])])
    exh = tbl(["Tag", "Room", "CFM", "CFM", "Grille", "Mounting", "Height", "Branch", "Length", "90s", "Runs", "From W.<br>wall", "From N.<br>wall"], rows, "sched")
    # mains
    def main_row(name, ids, size, note):
        L = sum(path_len(DU[i]) for i in ids); n90 = sum(bends(DU[i])[0] for i in ids); n45 = sum(bends(DU[i])[1] for i in ids)
        return [name, size, ftin(L), n90 or "", n45 or "", note]
    mains = [main_row("Supply trunk", ["supply_trunk"], "18 x 16", f"On the attic deck. {sum(d.get('parent') == 'supply_trunk' and bool(d.get('cfm')) for d in E['ducts'])} branch takeoffs. Carries the 10 in return and the exhaust main on its top"),
             main_row("Supply plenum", ["supply_plenum"], "26 x 24", "At the heat pump discharge, canvas connector"),
             main_row("South supply main", ["supply_south_main"], "12 x 10", "Drops off the plenum, runs in the second truss bay from the west wall. Three takeoffs"),
             main_row("Kitchen riser and duct", ["supply_kitchen_riser", "supply_kitchen_main"], "12 x 10, 14 x 8", "Up through the deck, then on the deck against the clerestory wall. Three 8 in stubs"),
             main_row("Main return", ["return_main", "return_main_riser", "return_main_deck"], "34 x 20, 14 x 36, 34 x 14", "Grille collar, lined drop box and lined trunk on the deck. 1 in acoustic liner"),
             main_row("Return plenum", ["return_plenum"], "14 x 24", "On the deck along the 18 x 36 filter rack"),
             main_row("Master bedroom return", ["return_bed1"], '10" rd', "Header box behind the high grille, then on top of the supply trunk, down to the deck, to the return plenum. No trusses crossed"),
             main_row("Bath exhaust main, east part", ["ex_main"], '6" rd', "From the master bath riser, on top of the supply trunk, to just past the north bedroom return boot"),
             main_row("Bath exhaust main, west part", ["ex_main_w"], '8" rd', "On top of the supply trunk, then over the heat pump into the ERV"),
             main_row("ERV fresh air to supply trunk", ["erv_to_supply"], '8" rd', "Over the heat pump, down into the top of the supply trunk about 2-1/2 ft past the plenum"),
             main_row("ERV exhaust to outdoors", ["erv_wall_1"], '8" rd insulated', "Along the west wall to hood WC-2. R-8, vapor jacket outside"),
             main_row("ERV intake from outdoors", ["erv_wall_0"], '8" rd insulated', "From the wye at hood WC-1. R-8, vapor jacket outside"),
             main_row("Makeup air", ["fresh_air_shared", "mua"], '12" stub, 10" rd insulated', "Fan and motorized damper in line, into the top of the return trunk. R-8, vapor jacket outside"),
             main_row("Range hood exhaust", ["ex_hood"], "3-1/4 x 10", "Hood insert straight out the west wall of the kitchen. Galvanized, smooth, wall cap with damper"),
             main_row("Water heater air (2)", ["hpwh_intake", "hpwh_exhaust"], '8" insulated flex', "Utility room up through one truss bay to open ends on the deck. Not tied to any duct")]
    mn = tbl(["Main or trunk", "Size", "Length", "90s", "45s", "Notes"], mains, "sched")
    body = f'''<div class="cols2"><div><h3>Supply registers and branches</h3>{sup}
<p class="cap">CFM is the design airflow at {SYSTEM_CFM:,} CFM total, rounded to 5. Length is the branch from its takeoff to the boot, measured along the duct centerline. {S_TAG['s_living2']}, {S_TAG['s_loft']}, {S_TAG['s_family1']} and {S_TAG['s_family2']} start as a short flat oval strapped up under the deck (M-8). AFF = above the finished floor (slab). Positions are to the register centerline from the outside faces of the west and north walls.</p>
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
    rect.append(["12 x 2-1/2 in", "Wall stacks in 2x4 stud bays (fit to the bay, 11-5/8 to 12-1/8 in)", f'{stacks["12ft"]} ft', "", f'{stacks["12"]} stacks: low supplies in the north bedroom, study and master bedroom (two), and the two west bedroom returns'])
    rect.append(["10 x 2-1/2 in", "Supply wall stack, hall bath", f'{stacks["10ft"]} ft', "", "1 stack"])
    rect.append(["about 12 x 4 in", "Stack heads with a side round collar", f"{heads} ea", "", "On the top plate over the north bedroom, study and west bedroom stacks"])
    reg = [[rename(r["item"]), r["qty"]] for r in bom_rows("Buy separately: boots, registers and grilles")]
    half = (len(reg) + 1) // 2
    seal = [[r["item"], f'{r["qty"]} {r["unit"]}', rename(r.get("spec", "") or r.get("where", ""))] for r in bom_rows("Buy separately: sealing, hanging and insulation")]
    acc = [["Canvas (flexible) duct connectors at the heat pump", 2, "Supply and return"],
           ["ERV, 65 to 210 CFM class, top port model, four 6 in ports", 1, "Not purchased yet, see M-11. Hung level on chains. What it does: M-10"],
           ["6 to 8 in increasers at the ERV ports", 4, "Taped, no screws into the ports"],
           ["12 in flex connectors at the ERV ports", 4, "Two insulated (outdoor side), two plain"],
           ["8 in round top takeoff on rectangular duct", 1, "ERV fresh air into the top of the supply trunk"],
           ["8 in wall hood, 1/4 in screen, no backdraft flap", 1, "WC-2, ERV exhaust, west wall"],
           ["12 in intake wall hood, louvred, 1/4 in screen, no flap", 1, "WC-1, shared ERV and makeup air intake, west wall"],
           ["12 x 10 x 8 in wye", 1, "Just inside WC-1"],
           ["10 in inline mixed flow fan, about 600 CFM at 0.4 in w.c.", 1, "F-1, makeup air, on isolation hangers, speed control"],
           ["10 in motorized makeup air damper with hood pressure switch kit", 1, "MD-1, 24 V"],
           ["10 in round top takeoff on rectangular duct", 1, "Makeup air into the 34 x 14 return trunk"],
           ["4 in constant airflow regulator, 20 CFM", 1, "CAR-1, litter box exhaust"],
           ["Boost timers, 20/40/60 minute, low voltage to the ERV", 3, "One per bathroom. Confirm who wires them"],
           ["Blower interlock wire, ERV to heat pump", 1, "Low voltage"],
           ["3-1/4 x 10 in range hood wall cap with damper", 1, "WC-3, west wall of the kitchen"]]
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
    walls = [["West exterior wall (6-1/2 in SIP)", "3", "12 in shared intake (WC-1), 8 in ERV exhaust (WC-2), 3-1/4 x 10 in range hood (WC-3). Sleeve, foam cut back and sealed, flashed to the wrap. Hole positions can shift a little to suit"],
             ["Attic wall into vaulted north rooms and master bedroom", "6", f"Supply stubs {S_TAG['s_closet2']}, {S_TAG['s_closet3']}; hall bath exhaust E2; high returns {R_TAG[('return_study_high', 0)]}, {R_TAG[('return_bed2', 0)]}, {R_TAG[('return_bed1_head', 0)]}"],
             ["Clerestory wall into the kitchen", "3", "8 in stubs " + ", ".join(S_TAG[f"s_kitchen{k}"] for k in (1, 2, 3))],
             ["Living room north wall, in the truss depth", "2", f"Sidewall registers {S_TAG['s_living1']}, {S_TAG['s_living2']}"],
             ["Family room wall, in the loft floor depth", "2", f"Sidewall registers {S_TAG['s_family1']}, {S_TAG['s_family2']}"],
             ["Main hall wall above the deck", "1", "34 x 20 in return grille R1"],
             ["Bearing top plates, for wall stacks", "7", "Low supply stacks (north bedroom, study, two master bedroom), two west bedroom return stacks and the hall bath supply stack. Slot, then strap the plate"],
             ["Attic deck (3/4 in), duct up or down through it", "about 22", "Trunk drops into truss bays, risers, flex returns into the return trunk, exhaust risers, water heater air"],
             ["9 ft ceilings, register and grille openings", str(sum(1 for i in list(S_TAG) + [x[0] for x in X_LIST] for g in DU[i]["grilles"] if not g.get("wall"))), "Ceiling supply registers and exhaust grilles"]]
    hts = [["Attic deck above the slab", ftin(DECK, True)], ["Flat ceilings below the attic", "9'-0\""], ["Truss space, clear between chords", '8-7/8"'],
           ["Roof underside above deck at the north trunk", ftin(roof(12.0) - DECK)], ["Roof underside above deck at the heat pump", ftin(roof(25.2) - DECK)],
           ["Roof underside above deck at the clerestory wall", ftin(roof(YC) - DECK)], ["High sidewall registers, centerline above slab", "11'-0\""],
           ["Kitchen registers, centerline above slab", ftin(DU["s_kitchen1"]["grilles"][0]["at"][2])], ["Living and family room registers, centerline", ftin(DU["s_family1"]["grilles"][0]["at"][2])],
           ["Low return grilles and low supply registers, centerline above slab", "1'-0\""], ["Main return grille, centerline above slab", ftin(DU["return_main"]["grilles"][0]["at"][2])],
           ["Wall hood WC-1 centerline above slab (outside work)", ftin(DU["fresh_air_shared"]["points"][0][2])], ["Wall hood WC-2 centerline above slab", ftin(DU["erv_wall_1"]["points"][-1][2])]]
    body = f'''<div class="cols3"><div>
<h3>Scope as we picture it</h3><ul class="plain">
<li>The supply, return, exhaust, fresh air and makeup air ductwork shown on M-1 to M-6, sealed and supported.</li>
<li>Registers, grilles, boots, dampers and the three wall hoods.</li>
<li>Hanging the ERV and connecting its four ducts. The makeup air fan and motorized damper.</li>
<li>Supply and return plenums connected to the owner's heat pump.</li>
<li>Air balance at the end, to the schedule airflows and about 20 CFM continuous at each bathroom.</li>
<li><b>Permits:</b> we would like you to pull the mechanical permit. If you are also willing to pull the permit for the geothermal unit, that would be a great help, and we can give you drawings of the geothermal system for it.</li>
<li>If you would split the work differently, tell us how.</li></ul>
<h3>By the owner or others</h3><ul class="plain">
<li>Heat pump, electric heater, filter rack and thermostat: furnished, set and piped by the owner. Geothermal loop and flow center are in.</li>
<li>Electrical power, and low voltage wiring unless you include it (say which).</li>
<li>Cutting and strapping the top plates at wall stacks: the owner is arranging this with the framer.</li>
<li>Drywall, paint and exterior siding repair around hoods.</li>
<li>Water heater air ducts (maker's kit).</li>
<li>Secondary drain pan and float switch at the heat pump, condensate pump CP-1 and its line to the washer box in the laundry (M-4).</li></ul>
<h3>Access and working conditions</h3><ul class="plain">
<li>New construction. Framed and roofed, no drywall yet, so walls, truss bays and the attic are open.</li>
<li>The attic is inside the insulated shell (conditioned). No blown insulation to work in.</li>
<li>Attic access is from the loft through a door, up the loft stair from the main floor. Long trunk sections will not make that turn: plan to pass material up through open framing or build the trunk in shorter pieces.</li>
<li>The attic deck is walkable 3/4 in decking on floor trusses. Headroom is lowest along the north side, where the trunk runs, and standing height in the south half.</li>
<li>We would like to keep the tall south part of the attic clear for storage and a walkway, which is why the drawn routes stay out of it.</li>
<li>Work at the vaulted walls ({S_TAG["s_family1"]}, {S_TAG["s_family2"]}, {S_TAG["s_kitchen1"]} to {S_TAG["s_kitchen3"]}, R1) is 9 to 15 ft above the floor: ladder or staging from the room side for the register, duct from the attic or loft floor side.</li>
<li>Wall hoods WC-1 and WC-2 are {ftin(DU['fresh_air_shared']['points'][0][2])} and {ftin(DU['erv_wall_1']['points'][-1][2])} above the slab on the west wall: ladder or lift outside. The range hood cap WC-3 is at {ftin(DU['ex_hood']['points'][-1][2])}.</li></ul></div>
<div><h3>Count of runs and terminals</h3>{tbl(["Item", "Count"], [["Supply registers and branches", n_s], ["Return grilles", len(R_TAG)], ["Return wall stacks", 2], ["Supply wall stacks", 5], 
      ["Exhaust pickups to the ERV", 5], ["Wall hoods", 3], ["Branch takeoffs with dampers", n_s - 1], ["Truss web crossings, supply (" + ", ".join(f"{t}: {c}" for t, c in cross) + ")", sum(c for _, c in cross)],
      ["Truss web crossings, return flex (" + R_TAG[("return_bed23", 1)] + ": 1)", 1], ["Inline devices on the makeup air duct", 2]], "sched")}
<h3>Penetrations</h3>{tbl(["Through", "Count", "What"], walls, "sched")}
<h3>Key heights</h3>{tbl(["What", "Height"], hts, "sched")}</div>
<div><h3 class="hl">About these drawings</h3>
<p>This set was generated with AI assistance from the owner's 3D model of the house. It is here to show the design the owner has in mind: what goes where, how long each run is and what it passes through. You are the expert. Where you would size, route or build something differently, please say so, or simply bid it your way.</p>
<h3>Good to know</h3><ul class="plain">
<li>The heat pump is 4 ton and is on order, right hand return. Its discharge can be changed on site; it is drawn out the north end.</li>
<li>A 7 in round duct fits through the truss web openings. The owner measured it on site.</li>
<li>Return stacks through the top plates: the owner is working this out with the framer.</li>
<li>The utility room has no return or transfer grille, on purpose.</li>
<li>One thing to check on site is tagged in red on M-2: the roof is about 1 in over the two flat high return boots (study R2 and north bedroom R3), and the bath exhaust main passes about 1/4 in under them.</li></ul>
<h3>Bidding</h3>
<p>Bid it however suits you. These would help us compare bids, where they apply:</p><ul class="plain">
<li>Labor, and materials if you supply them.</li>
<li>Rigid or flex for the round branches.</li>
<li>Anything you would build differently.</li>
<li>Whether balancing, permits and low voltage wiring are included.</li>
<li>Lead time, and roughly how long on site.</li></ul>
<h3>Design basis</h3><ul class="plain">
<li>Estimated total external static 0.40 to 0.47 in w.c. including a 2 in MERV 13 filter (owner's Manual D style check, not a stamped design).</li>
<li>With every damper open the registers receive 85 to 130 percent of schedule airflow; all reach it once the easy runs are throttled, at about 0.09 in w.c. in the supply plenum.</li>
<li>With bedroom doors shut the ducted returns bring back 72 to 82 percent of each room's supply, and no room goes over 1 Pa.</li></ul></div></div>'''
    sheet("M-9", "Labor notes: scope, access, penetrations", body)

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
           ["M-5", "Section A, truss and wall stack details"], ["M-6", "Sections B, C and D"], ["M-7", "Schedules"], ["M-8", "Bill of materials, quantities only"], ["M-9", "Labor notes: scope, access, penetrations"], ["M-10", "ERV: what we are trying to do"], ["M-11", "Equipment: what is ordered, sizes"], ["M-12", "Rooms: sizes, airflow and loads"], ["M-13", "Revision history"]]
    n8 = sum(1 for i in S_TAG if DU[i]["size"] == 8); n7 = sum(1 for i in S_TAG if DU[i]["size"] == 7); n6 = sum(1 for i in S_TAG if DU[i]["size"] == 6)
    body = f'''<div class="cover"><div class="cl"><h1>Ductwork estimate set</h1>
<p class="lead">Heating, cooling and ventilation ductwork for a new single story house on a slab, about 2,240 sq ft plus a loft. SIP walls and roof. Every duct is inside the insulated shell, in a conditioned attic and in open web floor trusses.</p>
<p class="lead">These sheets are for pricing the ductwork installation. They show what goes where, how long each run is, what it passes through and how high it is. They were generated with AI assistance from the owner's 3D model and are not stamped construction documents. They show the design the owner has in mind. You are the expert, so please suggest anything you would do differently and bid it the way that suits you.</p>
<h3>The system in one minute</h3><ul class="plain">
<li><b>Heat pump:</b> 4 ton nominal horizontal geothermal unit in the attic, furnished and set by the owner. {SYSTEM_CFM:,} CFM design.</li>
<li><b>Supply:</b> one 18 x 16 in trunk on the attic deck, about {path_len(DU["supply_trunk"]):.0f} ft with three turns, plus a 12 x 10 in main in a truss bay to a 14 x 8 in kitchen duct. {len(S_TAG)} registers: {n8} on 8 in branches, {n7} on 7 in, {n6} on 6 in, one 10 x 6 in.</li>
<li><b>Return:</b> one large lined hall return, plus ducted returns from the three bedrooms and the study: high grilles where the supply is low (north bedroom, study, master bedroom), two low stacks in the west bedroom.</li>
<li><b>Ventilation:</b> one ERV does the fresh air and all bathroom exhaust. No bath fans.</li>
<li><b>Range hood makeup air:</b> 10 in duct with a fan and a motorized damper into the return trunk at the heat pump, so it is filtered and conditioned.</li>
<li><b>Three holes in the outside walls</b>, all on the west side.</li></ul>
<h3 class="hl">Two things to know first</h3><ul class="plain">
<li><b>Truss rule.</b> Ducts that cross the floor trusses go through the web openings: round only, 7 in maximum (measured on site). Rectangular duct runs along a truss bay.</li>
<li><b>Permits.</b> We would like the installer to pull the mechanical permit, and the geothermal unit's permit too if you are willing. See M-9.</li></ul>
<h3>Sheet index</h3>{tbl(["Sheet", "Title"], idx, "sched idx")}
<h3>Conventions</h3><ul class="plain"><li>Plan north is up. Dimensions are feet and inches, to duct centerlines, from the outside faces of the west and north walls.</li>
<li>Heights are above the finished slab (AFF) unless they say above the attic deck. The deck is {ftin(DECK, True)} above the slab.</li>
<li>Drawings are black and white. Color only marks which system a duct belongs to, and red marks cautions.</li>
<li>Sheets are 11 x 17 in. Scales are true at that size.</li></ul></div>
<div class="cr">{cv.svg()}<p class="cap"><b>Key plan</b>, 1/8" = 1'-0". Section cuts A to D are on M-5 and M-6.</p>{key}</div></div>'''
    sheet("M-0", "Cover, system summary, key plan", body, 'Key plan 1/8" = 1\'-0"')

# ============================================================ M-13 revision history (every revision; K and later in detail)
# Rev J (December 4, 2026) went out to bidders. Keep this list current with every revision after it, newest last.
REVJ_S = ["s_closet2", "s_closet3", "s_bed2", "s_bath2", "s_hall2a", "s_hall2b", "s_study", "s_bed3", "s_laundry", "s_living1", "s_living2", "s_closet1",
          "s_bath1", "s_loft", "s_family1", "s_family2", "s_bed1", "s_utility", "s_powder", "s_pantry", "s_kitchen1", "s_kitchen2", "s_kitchen3"]
REVJ_R = {"R1": "return_main", "R2": "return_study_high", "R3": "study low return (removed)", "R4": "north bedroom low return (now high)", "R5": "return_bed23", "R6": "return_bed23 #2",
          "R7": "master bedroom low return (removed)", "R8": "master bedroom low return (removed)"}
def sheet_changes():
    J = {i: f"S{k + 1}" for k, i in enumerate(REVJ_S)}
    def s_(i): return S_TAG[i]
    def r_(i, k=0): return R_TAG[(i, k)]
    rows = [
        ["K", "Heat pump condensate", "M-4, M-9, M-11", "CP-1 added: a mini condensate pump with a safety switch on the deck beside the condensate trap (needs a 120 V outlet by the unit). 3/8 in tube up over the unit, east under the roof on the attic side of the clerestory wall, down that wall to a recessed washer outlet box in the laundry south wall (about 42 in up), with an air gap. Pump is not bought yet."],
        ["K", "Study load", "M-12", "The owner's computers move to the attic rack. Only three monitors and one person stay in the study. M-12 now carries an attic rack line, about 3,400 Btuh on the main return. The study's own load drops to about 74 CFM, but its supply stays at the design airflow. No duct change."],
        ["L", "North bedroom: supply LOW, return HIGH", "M-1, M-2, M-5, M-7", f"Supply {s_('s_bed2')} (was {J['s_bed2']}): was a 12 x 6 high register on a 6 in stub through the attic wall. It is now an 8 in bottom takeoff from the trunk into the truss bay, a stack head, a 12 x 2-1/2 wall stack, and a 12 x 6 LOW register with level blades, centerline 12 in above the floor. "
              f"Return {r_('return_bed2')} (was R4): was a low 14 x 8 grille on a wall stack, with a 6 in flex into the west bedroom 10 in. It is now a 22 x 4-1/2 HIGH grille with a flat 20 x 4 boot into the master bedroom return on the trunk top, the same as the study's."],
        ["L", "Study: supply LOW, one high return", "M-1, M-2, M-5, M-7", f"Supply {s_('s_study')} (was {J['s_study']}): was a 14 x 6 high register on a stub. It is now an 8 in bottom takeoff into the truss bay, a stack head, a wall stack, and a 12 x 6 LOW register. "
              f"The low return (was R3: a 14 x 8 grille, a wall stack and a 6 in flex through 14 truss web openings) is removed. The high return {r_('return_study_high')} (unchanged) is now the study's only return."],
        ["L", "Master bedroom: supply LOW, return HIGH", "M-1, M-2, M-7, M-9", f"Supply (was {J['s_bed1']}, one 8 in stub to a 14 x 8 high register): now {s_('s_bed1')} and {s_('s_bed1b')}. Each is a 12 x 6 side takeoff off the trunk's north face straight down its own wall stack to a 12 x 6 LOW register, about 69 CFM each. "
              f"Returns (were R7 and R8, low 14 x 8 grilles on two stacks into the 50 x 10 header box): now one 30 x 8 HIGH grille {r_('return_bed1_head')} on the same header box. The 10 in return on the trunk top is unchanged."],
        ["L", "Stack and crossing count", "M-8, M-9", "Return wall stacks drop from 6 to 2 (the west bedroom). Supply wall stacks go from 1 to 5. Top plate slots stay at 7, and each one is still strapped. Return flex truss crossings drop from 16 to 1. Static pressure and balance are unchanged (about 0.47 in)."],
        ["L", "Master toilet room exhaust", "M-3, M-7", f"New pickup {X_TAG['ex_bath1_wc']}: a 4 in round exhaust valve in the toilet room ceiling. Its 4 in round tees into the top of the 6 in exhaust main, goes over the 10 in return, down the trunk's south face and through the deck, then about 14 ft south in one loft floor truss bay. Nothing runs on the deck and no trusses are crossed. "
              "The ERV continuous setting goes from about 80 to 100 CFM (five pickups at 20). Boost is still limited by the unit."],
        ["L", "Master closet supply", "M-1, M-7", f"{s_('s_closet1')} shares its truss bay with {X_TAG['ex_bath1_wc']}: its duct moves 2 in west and its 10 x 6 ceiling register turns to 6 x 10. Same location."],
        ["L", "Tag numbers", "all", "Tags were renumbered. Supply tags from the master bedroom on shift by one because there is a second master bedroom register. Return tags: R1 and R2 are unchanged, " + f"north bedroom is now {r_('return_bed2')}, west bedroom {r_('return_bed23')} and {r_('return_bed23', 1)}, master bedroom {r_('return_bed1_head')}."],
        ["M", "Master closet supply moves east", "M-1, M-7", f"{s_('s_closet1')} moves from over the west wall shelving to the closet's east bay, over its open floor by the exterior wall (about 5-1/2 ft east, 4 in south). "
              "It gets its own truss bay: a 6 in bottom takeoff off the trunk's south face, about 3 ft south in the bay to the same 6 x 10 ceiling register. It no longer shares a bay with the toilet room exhaust. Same airflow and duct size."],
        ["N", "Room for the electrical service cable", "M-1, M-3, M-5, M-7", "A 200 A service cable runs west along the bottom chords of the closet trusses, just south of the solid truss ends, from the east wall to the panel. "
              f"Every duct it passes under is strapped up tight to the underside of the attic deck: {s_('s_family1')}, {s_('s_family2')}, {s_('s_loft')}, {s_('s_bath1')}, {s_('s_closet1')}, {X_TAG['ex_bath1']} and {X_TAG['ex_bath1_wc']}. "
              f"The three 8 in runs ({s_('s_family1')}, {s_('s_family2')}, {s_('s_loft')}) leave the trunk as a 10 x 6 in flat oval for about 1 1/2 ft, then transition back to 8 in round. Same airflow (within about 1%)."],
        ["N", "Master bedroom east supply stack", "M-1, M-2, M-5", f"{s_('s_bed1b')} moves one stud bay west (about 1 ft 4 in), next to {s_('s_bed1')}. Same takeoff, stack and register sizes. The first full stud bay by the east wall now carries the service cable."],
        ["O", "ERV exhaust hood moves north", "M-3, M-4, M-5, M-11", "WC-2 moves about 1 ft 8 in north on the west wall, from just south of the wall B line (where the roof beam's posts, jacks and header and the panel screws into them sit) to a clear stretch of panel about 1 ft north of that framing. "
              "The 8 in insulated exhaust now drops at 45 degrees on the west wall and runs level about 13 ft 7 in above the slab, under the beam, to the hood. About 2 ft longer. It is now about 12 ft 6 in from the intake hood WC-1 (10 ft required)."],
        ["P", "Living room supplies clear the new loft stair", "M-1, M-2, M-7", f"A straight loft stair now climbs the living room's north wall to a small ledge in the north east corner. {s_('s_living2')} sat under that ledge, so it moves about 2 ft 8 in west, clear of it: "
              f"it now leaves the trunk's west face about 9 in north of {s_('s_living1')}, runs about 2 ft west on the attic deck and drops straight down its truss bay to the same 12 x 6 high register, which now blows across the stair's upper treads. "
              f"{s_('s_living1')} moves one truss bay west (about 1 ft 4 in) so the two keep a bay each, and crosses one truss to its unchanged register. Same sizes and airflow."],
        ["Q", "Living room supplies off the attic deck", "M-1, M-2, M-7", f"{s_('s_living1')} and {s_('s_living2')} no longer run across the attic deck to their truss bays. Each drops out of the bottom of the trunk's north leg, which lies over its bay, and runs south in that bay to its unchanged register; {s_('s_living2')} first runs about 1 ft on the deck against the trunk's south face. "
              f"No truss crossings. The deck over the hall by the study is left clear for storage and a server rack. Same sizes; airflow within a few percent."],
        ["Q", "Loft register moves to the wall", "M-1, M-2, M-7", f"{s_('s_loft')} was a 12 x 4 floor register. It is now a 12 x 6 LOW sidewall register on the loft's north wall, about 1 ft above the loft floor, blowing south. "
              "The 8 in run stops in its truss bay under that wall, an 11 x 4 boot turns it up, and a 14 x 3-1/4 in stack rises in a stud bay of the 2x6 wall (frame the bay at x 36 ft, 14-1/2 in clear). Below the wall there is the bath to closet opening, so only the loft wall's bottom plate is cut."],
        ["R", "West bedroom register clears the ceiling fan", "M-1, M-2, M-7", f"The ceiling fan moves to the middle of the west bedroom, so {s_('s_bed3')} moves 4 ft 4 in south in the same truss bay, clear of the blades. Same takeoff, 8 in duct and 14 x 8 register; the run is that much longer. No truss crossings. Airflow within about 1%."],
        ["S", "Living room supply drops under the trunk", "M-1, M-2, M-7", f"{s_('s_living2')} no longer runs about 1 ft on the attic deck before it drops. It drops straight out of the bottom of the trunk's north leg like {s_('s_living1')}, into a short 9 x 5 in flat oval strapped up to the underside of the deck, which carries it over the study's cable conduit on the bottom chords (about 2 in clear), then turns back into 7 in round in the same truss bay. Same register. No truss crossings. Airflow about 100%."],
        ["T", "Final check: exhaust main under the return boot", "M-3, M-4, M-5, M-7, M-8", f"The bath exhaust main used to grow from 6 in to 8 in at the hall bath, and the 8 in ran about 1-3/4 in into the flat return boot of {R_TAG[('return_bed2', 0)]} (north bedroom). It now stays 6 in until it is past that boot and grows to 8 in there. Boost airflow is unchanged: the longer 6 in part adds about 0.02 in of water, which ERV-1 has to spare. The main's riser at the east end moves 1/2 in south so it stands clear of the trunk."],
        ["T", "ERV moves south for service space", "M-3, M-4, M-6 to M-8, M-11", "ERV-1 moves 6-1/2 in south, so the heat pump has 2 ft 6 in clear at its controls end (was 2 ft). Its four ducts follow, and the makeup air fan F-1 moves 3 in east. The powder room exhaust riser (E3) moves about 1 ft 9 in south, beside the ERV and out of that space. Same sizes and airflow, same wall hoods."],
        ["T", "Main return grille raised", "M-6 to M-9", f"R1 moves up 2 ft on the same hall wall, to {ftin(DU['return_main']['grilles'][0]['at'][2])} above the slab at its centerline, so it takes the warm air that collects in the vault. The lined drop box behind it is 2 ft taller. Same sizes, trunk and airflow."],
        ["T", "Condensate line route", "M-4", "The 3/8 in line no longer passes over the heat pump: across the aisle on the deck, along the foot of the west wall, up that wall just north of the ERV exhaust duct, along the attic ceiling to the laundry's south wall, and down inside it to the washer box. By the owner."],
        ["T", "Plumbing vent beside WC-2", "M-3", "The house's 3 in plumbing vent (by the plumber) goes out through the west wall about 2 ft 4 in north of the ERV exhaust hood. No duct changes."],
        ["T", "Labels and notes corrected, no design change", "M-1, M-2, M-3, M-7, M-9", f"Run lengths of {S_TAG['s_living2']}, {S_TAG['s_loft']}, {S_TAG['s_family1']} and {S_TAG['s_family2']} now include the drop and flat oval at the trunk (1 to 2 ft each). The living room lengths on M-1 sit on the right ducts and the kitchen tags show. The hood spacing on M-3 and the counts, heights and airflow figures on M-9 are brought up to date."]]
    sm = [[J.get(i, "new"), S_TAG[i], room(DU[i]["room"])] for i in S_TAG if J.get(i) != S_TAG[i]]
    DATES = {"K": "Dec 6", "L": "Dec 7", "M": "Dec 7", "N": "Dec 10", "O": "Dec 11", "P": "Dec 22", "Q": "Dec 23", "R": "Dec 25", "S": "Dec 29", "T": "Dec 30"}
    allrows = [[f"<b>{r[0]}</b>", r[1], r[2], r[3]] for r in history_rows()] + \
              [[f"<b>{r[0]}</b>", DATES.get(r[0], ""), f"<b>{r[1]}.</b> " + r[3], r[2]] for r in rows]
    # two columns: split where the text is about half way, never inside a revision
    size = [len(r[2]) + 120 for r in allrows]; half = sum(size) / 2; acc, cut = 0, len(allrows)
    for k, n in enumerate(size):
        acc += n
        if acc >= half:
            cut = k + 1
            while cut < len(allrows) and allrows[cut][0] == allrows[cut - 1][0]: cut += 1
            break
    head = ["Rev", "Date", "What changed", "Sheets"]
    body = f'''<div class="cols2"><div><h3>Revision history</h3>
<p class="cap">Every revision of this set, oldest first. The current revision is {REV}. Revision J (December 4, 2026) is the one that went out for pricing: if you priced J, revisions K and later are the items to adjust.</p>
{tbl(head, allrows[:cut], "sched")}</div>
<div><h3>Revision history, continued</h3><p class="cap">&nbsp;</p>{tbl(head, allrows[cut:], "sched")}
<h3>Supply tags that changed since revision J</h3>{tbl(["Rev J", "Now", "Room"], sm, "sched")}
<p class="cap">Anything not listed here is the same as revision J.</p></div></div>'''
    sheet("M-13", "Revision history", body)


# Revisions A to J for the M-13 revision history (rebuilt from the repository history on December 10, 2026). Revision K and
# later are the detailed change rows in sheet_changes(): add a row there with every new revision.
def history_rows():                                 # revisions A to J, one row each: [rev, date, sheets, what changed]
    rows = [
        ["A", "Dec 3", "M-0 to M-9", "First issue, ten sheets: plans, sections, schedules, a quantities only bill of materials and labor notes. "
              "The range hood makeup air runs straight east along the clerestory wall to one elbow down into the kitchen duct (about 11 ft, was 15 ft with three elbows). The ERV sits 7 in further south so the heat pump keeps 2 ft of service room at its controls end."],
        ["B", "Dec 3", "M-3, M-7, M-8, M-10", "Bathroom ERV pickups become round adjustable exhaust valves, balanced at the valve, so the in line balancing dampers are dropped. "
              "New sheet M-10: which ERV port is which, settings and start up checks. The duct connections at the ERV are flagged as under revision."],
        ["C", "Dec 3", "M-3, M-4, M-6, M-10", "ERV changed to the top port model. It hangs on chains south of the heat pump with its door to the west aisle. The stale air main runs over the heat pump into its port; "
              "fresh air enters the top of the supply trunk past the plenum; the two insulated outdoor ducts rise and run to the west wall. No added backdraft damper on the fresh air duct. M-10 redrawn as a top view."],
        ["D", "Dec 3", "M-3, M-4, M-6, M-10", "ERV turned a quarter turn: house ports face the heat pump, control box west, access door south. Stale air and fresh air ducts run north side by side on the trunk top. "
              "The outdoor intake angles 45 degrees to the shared wall hood and the exhaust passes over the intake port and runs north along the wall."],
        ["E", "Dec 3", "M-0, M-2, M-9, M-10", "Open questions closed: unit size, discharge side, 7 in truss crossings, wall stacks and the fresh air tie in. The utility room transfer grille is removed. "
              "One site check stays, as a red tag on M-2 (roof clearance over the study high return boot). M-10 becomes an airflow diagram of what the ERV does. "
              "Notes added: the set was generated with AI assistance, the bidder is the expert, permits are the bidder's. Heat pump ordered as right hand return, discharge convertible, condensate to the laundry drain (route not drawn yet)."],
        ["F", "Dec 3", "M-0, M-1, M-3, M-4, M-6 to M-9", "Range hood makeup air (10 in) now turns north past the ERV and drops into the top of the main return trunk at the heat pump, so outdoor air is filtered and conditioned with the house air. "
              "The separate filter cabinet, backdraft damper and kitchen duct wrap are removed. Note added: the makeup air fan can be boosted by the home automation in very cold or hot weather."],
        ["G", "Dec 3", "M-11", "New sheet M-11: geothermal equipment already ordered or on site, ventilation equipment chosen but not purchased yet (the ERV among it), and who furnishes and sets what."],
        ["H", "Dec 4", "M-4, M-11, M-12", "M-11 gains a sizes table for the equipment and sheet metal at the heat pump. M-4 labels the heat pump, ERV, fan and damper with their sizes. "
              "New sheet M-12: each room's size, ceiling, airflow and approximate load share, the whole house load and a duct design summary."],
        ["I", "", "", "Not used (skipped so it is not mistaken for the number 1)."],
        ["J", "Dec 4", "M-12", "M-12 gains a table comparing the mechanical plan's room airflows and prorated loads with the owner's room by room load check (original, new, difference). This is the revision that went out for pricing."]]
    return [[r[0], r[1], r[3], r[2]] for r in rows]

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
.rooms { display: grid; grid-template-columns: 6.3in 1fr; gap: 0.16in; width: 100%; font-size: 6.4pt }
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
    for i, nm in (("mua_fan", "FAN"), ("mua_damper", "DAMPER")):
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
    sheet_cover(); sheet_supply(); sheet_return(); sheet_vent(); sheet_mech(); sheet_sections(); sheet_schedules(); sheet_bom(); sheet_labor(); sheet_erv(); sheet_equipment(); sheet_rooms(); sheet_changes()
    os.makedirs(OUT, exist_ok=True)
    doc = "<!doctype html><html><head><meta charset='utf-8'><title>Ductwork estimate set</title><style>" + CSS + "</style></head><body>" + "".join(frame(*s) for s in SHEETS) + "</body></html>"
    assert "—" not in doc and "–" not in doc, "no long dashes in the set"
    p = os.path.join(OUT, "duct-estimate-set.html"); open(p, "w").write(doc)
    print("wrote", p, len(SHEETS), "sheets")
main()
