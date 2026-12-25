"""Loft stair along the living room north wall with a loft level corner ledge (owner picked it 12/21/2026): every part and every bolt.

One straight run of oak treads on ONE 4 x 4 x 1/4 in square tube, built like the corner ships ladder in ladder_geom.py: laser cut bracket
pairs bolted through the tube, a floor shoe, a plumb head cut bearing on a header, round pipe rail kit, bolts only (no welding).
Local inches: u = east from the first nosing, n = south from the north wall's drywall face, z = above the slab.

build() returns (parts, bolts). A part is a dict(name, mat, solids, nest) with solids ("prism", pts, push, smooth) or ("cyl", p0, p1, r);
nest names the parts it is made to go inside (a pipe in its fitting, a picket in its rail). A bolt names the parts it joins, from its head
to its nut or tip. model/ladder_options.py draws exactly these in the walkthrough and check_ledge.py tests them, so the two cannot differ.
PRELIMINARY: for an engineer's review, not for construction.
"""
import math, os, tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
L = tomllib.load(open(os.path.join(HERE, "..", "..", "model", "config.toml"), "rb"))["loft"]
FL = L["floor_height"] * 12
NR = int(L.get("ledge_risers", 14))
GO, TD = L.get("ledge_going_in", 7.45), L.get("ledge_tread_in", 8.5)
WN, GAP = L.get("ledge_width_in", 30.0), L.get("ledge_wall_gap_in", 1.75)
LEN = L.get("ledge_length_in", 30.0)              # the ledge, east to west
RI = FL / NR
assert RI <= 9.5 and GO >= 5 and TD >= 8.5 and GO + 1.25 >= TD, "outside the ships ladder rules (R311.7.12)"
OAK, ST, ZN, WALL_PAINT = "White Oak", "Black Metal", "Stainless", "Wall Paint living_space"
E = 0.03                                          # parts that touch are drawn this far apart
TT, TTD, RT = 1.75, 1.44, 0.75                    # tread oak, ledge deck oak, riser lip
RH = RI - TT - 3.875                              # riser lip: leaves 3 7/8 in, under the 4 in sphere
TW = 4.0                                          # stringer 4 x 4 x 1/4
FW, FD, SBW = 2.0, 3.0, 4.0                       # ledge frame: 2 x 3 on edge; the south beam is a 4 x 3 laid flat, so the newel flange bolts through it
SL = RI / GO
ANG = math.atan(SL)
CA, SA = math.cos(ANG), math.sin(ANG)
PL = TW / CA
N0, N1 = GAP, GAP + WN                            # treads
NC = (N0 + N1) / 2                                # stringer centreline
UE = (NR - 1) * GO                                # ledge edge = top nosing
UW = UE + LEN                                     # east wall face = loft edge
ZF1, ZF0 = FL - TTD, FL - TTD - FD                # ledge frame top and underside
ZFM = (ZF0 + ZF1) / 2
NG = N1 + 1.0                                     # guard line: posts, rails and pickets just outside the tread ends
SB0, SB1 = NG - SBW / 2, NG + SBW / 2             # south beam
ND = NG + 2.75                                    # ledge deck's south edge: the newel flange's rim
HR, G_TOP = 34.0, FL + 36.75
P_R, R_R, H_R, PK_R = 0.95, 0.83, 0.95, 0.25      # 1 1/2 sch 80 posts, 1 1/4 rails, open side handrail 1 1/2 sch 80 (12 ft span), 1/2 in pickets
WEB0, WEB_T, SEAT_TAB, BRKT_T = 4.5, 0.1875, 1.5, 0.25
EDGE = os.environ.get("LOFT_EDGE") or L.get("loft_edge", "none")      # what stops things rolling off the loft (owner 12/25/2026): board | curb | wall | steel | none
LIP_T, LIP_UP = 0.75, 3.5                         # board: thickness, height above the floor
CURB_W, CURB_H = 6.5, dict(curb=3.5, wall=4.5).get(EDGE, 0.0)      # curb under the railing: width, height
ANG_T, ANG_L, ANG_H = 0.375, 6.0, 4.0             # steel: stock angle L 6 x 4 x 3/8, long leg flat under the post flanges
BASE = CURB_H + (E if CURB_H else 0) if EDGE != "steel" else ANG_T + E      # the loft posts' flanges stand this far above the floor
CAP_W, CAP_T, OT_PK = 3.5, 2.0, 0.75
PF_D, PF_T, PF_SOCK, PF_H, PF_BC = 5.5, 0.4, 2.6, 2.6, 4.25
FF_T, FF_H, FF_HUB = 0.3, 1.0, 2.6
PS_D, PC_H = 2.6, 2.4
N_CLER = 140.35                                   # the clerestory wall's north face
BR_UP = 1.5                                       # stair bottom rail's centre above the nosing line, so its underside just clears the nosings: the triangle under it stays below the 6 in sphere (R312.1.3). At 3.5 a 6 1/2 in ball got through (owner asked 12/24/2026)
U_LR = UW + 2.85                                  # loft railing line
U_FP, U_NW = 0.95, UE + 3.9                       # foot post, newel on the ledge

zn = lambda u: RI + u * SL                        # nosing line
zl = lambda u: RI + (u - TD - RT) * SL - TT - E   # stringer's top face: passes just under the back bottom corner of every riser lip, so it clears the oak
ul = lambda z: TD + RT + (z - RI + TT + E) / SL    # and back: where the top face is at height z
UB = ul(ZF0) + 1.0 + FW    # stringer's plumb head cut, on the header's west face
UT = ul(ZF1)               # its top is trimmed level at the frame's top from here


def hull(pts):
    pts = sorted(set(pts))
    cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for seq, out in ((pts, lo), (pts[::-1], hi)):
        for q in seq:
            while len(out) >= 2 and cr(out[-2], out[-1], q) <= 1e-12:
                out.pop()
            out.append(q)
    return lo[:-1] + hi[:-1]


def ring(cs, r, n=32):
    return [(x + r * math.cos(2 * math.pi * j / n), y + r * math.sin(2 * math.pi * j / n)) for x, y in cs for j in range(n)]


def bracket(k):
    """tread k's bracket web outline (u, z) and its two bolts through the stringer. The slope is flatter than the ships ladder's, so the
    bolts sit 1.6 in square below the tube's top face at 4 in centres, the upper one just behind the riser lip."""
    uk, zk = (k - 1) * GO, k * RI - TT
    bolts = [(uk + t - s * CA + 1.6 * SA, zl(uk + t - s * CA) - 1.6 * CA) for t, s in ((8.75, 4.0), (8.75, 0.0))]
    return hull([(uk + WEB0, zk - E), (uk + TD + RT, zk - E), (uk + WEB0, zk - 2.0)] + ring(bolts, 1.0)), bolts


def build():
    parts, bolts = [], []

    def part(name, mat, *solids, nest=()):
        parts.append(dict(name=name, mat=mat, solids=list(solids), nest=set(nest)))
        return name

    def box(u0, u1, n0, n1, z0, z1):
        return ("prism", [(u0, n0, z0), (u1, n0, z0), (u1, n1, z0), (u0, n1, z0)], (0, 0, z1 - z0), False)

    uz = lambda pts, n0, n1: ("prism", [(u, n0, z) for u, z in pts], (0, n1 - n0, 0), False)       # (u, z) outline pushed south
    flat = lambda pts, z0, z1: ("prism", [(u, n, z0) for u, n in pts], (0, 0, z1 - z0), False)     # plan outline pushed up
    pipe = lambda p0, p1, r: ("cyl", p0, p1, r)

    def bolt(p0, p1, joins, r=0.1875, head="button", nut=True, ground=None):
        """p0 = under the head, p1 = under the nut or the screw's tip"""
        bolts.append(dict(p0=p0, p1=p1, r=r, head=head, nut=nut, joins=list(joins) + ([ground] if ground else [])))

    # ---- stringer and floor shoe
    zf = BRKT_T
    u0 = ul(zf)               # level foot cut on the shoe's base, from here
    u1 = u0 + PL / SL
    part("stringer", ST, uz([(u0, zf + E), (u1, zf + E), (UB - E, zl(UB) - PL), (UB - E, ZF1 - E), (UT, ZF1 - E)], NC - TW / 2, NC + TW / 2))
    ue = u1 + 2.25
    WL, WB = 7.1, 6.2                                # shoe wall up the tube's top face, and its bolt (clear of both bolts of the first bracket)
    base = hull([(u0, NC - 2), (u0, NC + 2)] + ring([(u0 + 1.0, NC - 3), (u0 + 1.0, NC + 3)], 0.85) + ring([(ue - 0.6, NC - 1.4), (ue - 0.6, NC + 1.4)], 0.6))
    ex = 0.02
    wall = [(u0 - ex * SA, zf + ex * CA), (u0 + WL * CA - ex * SA, zf + WL * SA + ex * CA), (u0 + WL * CA - 0.25 * SA, zf + WL * SA + 0.25 * CA), (u0 - 0.25 * SA, zf + 0.25 * CA), (u0 - 0.25 * SA, 0.02), (u0, 0.02)]
    part("floor_shoe", ST, flat(base, 0.02, zf), uz(wall, NC - TW / 2, NC + TW / 2))
    hu, hz = u0 + WB * CA, zf + WB * SA
    bolt((hu - 0.25 * SA, NC, hz + 0.25 * CA), (hu + TW * SA, NC, hz - TW * CA), ["floor_shoe", "stringer"])
    for a in ((u0 + 1.0, NC - 3), (u0 + 1.0, NC + 3), (u1 + 1.1, NC)):
        bolt((*a, zf), (*a, -3.0), ["floor_shoe"], head="hex", nut=False, ground="slab")

    # ---- treads, riser lips, bracket pairs
    for k in range(1, NR):
        uk, zk = (k - 1) * GO, k * RI - TT
        t = part(f"tread_{k}", OAK, box(uk, uk + TD, N0, N1, zk, zk + TT))
        lip = part(f"lip_{k}", OAK, box(uk + TD + E, uk + TD + RT, N0 + E, N1 - E, zk, zk + TT + RH))
        for v in (N0 + 3, NC, N1 - 3):               # trim head screws through the lip into the tread's back edge
            bolt((uk + TD + RT, v, zk + 0.9), (uk + TD - 1.75, v, zk + 0.9), [lip, t], r=0.08, head="trim", nut=False)
        web, wb = bracket(k)
        s0, s1 = uk + WEB0 + 0.1, uk + TD + RT - 0.6
        for sg, nm in ((-1, "n"), (1, "s")):
            v = NC + sg * (TW / 2 + E)
            b = part(f"bracket_{k}{nm}", ST, uz(web, v, v + sg * WEB_T), uz([(s0, zk - WEB_T), (s1, zk - WEB_T), (s1, zk - E), (s0, zk - E)], v, v + sg * SEAT_TAB))
            for u in (s0 + 0.6, (s0 + s1) / 2, uk + TD - 0.55):      # 5/16 lags up through the seat into the tread, all three ahead of the lip
                w = NC + sg * (TW / 2 + 1.0)
                bolt((u, w, zk - WEB_T), (u, w, zk + 1.35), [b, t], r=0.156, head="small", nut=False)
        o = TW / 2 + E + WEB_T
        for u, z in wb:
            bolt((u, NC + o, z), (u, NC - o, z), [f"bracket_{k}s", "stringer", f"bracket_{k}n"])

    # ---- ledge: oak deck on a tube frame lagged to both walls, one knee brace under the south beam to the east wall
    part("ledge_deck", OAK, box(UE, UW - E, E, ND, ZF1, FL - 0.01))
    Z0, Z1 = ZF0, ZF1 - E
    part("north_ledger", ST, box(UE + E, UW - FW - E, E, FW, Z0, Z1))
    part("east_ledger", ST, box(UW - FW, UW - E, E, SB0 - E, Z0, Z1))
    part("south_beam", ST, box(UE + E, UW - E, SB0, SB1, Z0, Z1))
    part("west_beam", ST, box(UE + E, UE + FW, FW + E, SB0 - E, Z0, Z1))
    part("header", ST, box(UB, UB + FW, FW + E, SB0 - E, Z0, Z1))
    CL, CH = 1.75, 1.1                               # clip angles, stock L 2 x 2 x 1/4: leg, hole from the heel
    zc0, zc1 = ZFM - 1.0, ZFM + 1.0

    def clip(name, u, su, n, sn, m1, m2, through1, far2, ground=None, extra=()):
        """angle in the corner of m1 (its face at u, the clip on side su) and m2 (its face at n, side sn)"""
        part(name, ST, uz([(u + su * E, zc0), (u + su * CL, zc0), (u + su * CL, zc1), (u + su * E, zc1)], n + sn * E, n + sn * BRKT_T),
             box(min(u + su * E, u + su * BRKT_T), max(u + su * E, u + su * BRKT_T), min(n + sn * E, n + sn * CL), max(n + sn * E, n + sn * CL), zc0, zc1))
        bolt((u + su * BRKT_T, n + sn * CH, ZFM), (u - su * through1, n + sn * CH, ZFM), [name, m1], nut=ground != "wall_e", ground=ground if ground == "wall_e" else None,
             head="hex" if ground == "wall_e" else "button")
        if ground == "wall_n":                       # the ledger's own lag goes through the clip, the ledger and into the wall
            bolt((u + su * CH, n + sn * BRKT_T, ZFM), (u + su * CH, -3.0, ZFM), [name, m2], head="hex", nut=False, ground="wall_n")
        else:
            bolt((u + su * CH, n + sn * BRKT_T, ZFM), (u + su * CH, far2, ZFM), [name, m2, *extra])

    clip("clip_west_n", UE + FW, 1, FW, 1, "west_beam", "north_ledger", FW - E, None, "wall_n")
    clip("clip_west_s", UE + FW, 1, SB0, -1, "west_beam", "south_beam", FW - E, SB1)
    clip("clip_header_n", UB + FW, 1, FW, 1, "header", "north_ledger", FW, None, "wall_n")
    clip("clip_header_s", UB + FW, 1, SB0, -1, "header", "south_beam", FW, SB1)
    clip("clip_east_s", UW - FW, -1, SB0, -1, "east_ledger", "south_beam", 3.0 + FW, SB1 + BRKT_T, "wall_e", ["gusset_corner"])
    bolt((UW - FW - 4.0, FW, ZFM), (UW - FW - 4.0, -3.0, ZFM), ["north_ledger"], head="hex", nut=False, ground="wall_n")
    for n in (5.0, 17.0):
        bolt((UW - FW, n, ZFM), (UW + 3.0, n, ZFM), ["east_ledger"], head="hex", nut=False, ground="wall_e")
    for u, n, m in ((UE + 1, 10, "west_beam"), (UE + 1, 23, "west_beam"), (UB + 1, 10, "header"), (UB + 1, 23, "header"), (UB - 4, 1, "north_ledger"),
                    (UW - 1, 11, "east_ledger"), (UW - 1, 24, "east_ledger"), (UW - 9, NG, "south_beam"), (UB + 5, NG, "south_beam")):
        bolt((u, n, ZF0), (u, n, FL - 0.4), [m, "ledge_deck"], r=0.125, head="small", nut=False)       # 1/4 in up through the frame into the oak

    # stringer head: plumb cut on the header, a clip each side with one bolt through the tube and one through the header
    leg = [(UB - 2.25, ZF0 - 3.0), (UB - E, ZF0 - 3.0), (UB - E, ZF1 - 0.25), (UT - 0.15 / SL, ZF1 - 0.25), (UB - 2.25, zl(UB - 2.25) - 0.1)]
    for sg, nm in ((-1, "n"), (1, "s")):
        v = NC + sg * (TW / 2 + E)
        part(f"head_clip_{nm}", ST, uz(leg, v, v + sg * BRKT_T), uz([(UB - BRKT_T, ZF0 - 3.0), (UB - E, ZF0 - 3.0), (UB - E, ZF1 - 0.25), (UB - BRKT_T, ZF1 - 0.25)], v, v + sg * 2.25))
        bolt((UB - BRKT_T, NC + sg * (TW / 2 + 1.4), ZFM), (UB + FW, NC + sg * (TW / 2 + 1.4), ZFM), [f"head_clip_{nm}", "header"])
    o = TW / 2 + E + BRKT_T
    bolt((UB - 1.25, NC + o, ZF0 - 1.5), (UB - 1.25, NC - o, ZF0 - 1.5), ["head_clip_s", "stringer", "head_clip_n"])

    # knee frame: 2 x 2 brace at 45 degrees and a 2 x 2 post down the east wall, both flush with the south beam's south face
    r2, nb0, nb1 = math.sqrt(2), SB1 - 2.0, SB1
    ub, uw = UB - 2.2, UW - 2.0                      # brace centreline at the beam's underside; the post's west face
    zb = ZF0 - (uw - ub)                             # and where it meets the post
    zp = zb - 4.2
    part("knee_brace", ST, uz([(ub - r2, ZF0 - E), (ub + r2, ZF0 - E), (uw - E, zb + r2), (uw - E, zb - r2)], nb0, nb1))
    part("knee_post", ST, box(uw, UW - E, nb0, nb1, zp, ZF0 - E))
    gus = dict(top=([(ub - 1.6, ZFM), (ub + 1.6, ZFM), (ub + 2.9, ZF0 - 2.9)], ["south_beam", "south_beam", "knee_brace"]),
               foot=([(UW - 1, zb + 2.5), (UW - 1, zb - 2.4), (uw - 2.6, zb + 2.6)], ["knee_post", "knee_post", "knee_brace"]),
               corner=([(uw - 4.2, ZFM), (uw - CH, ZFM), (UW - 1, ZF0 - 1.5), (UW - 1, ZF0 - 4.5)], ["south_beam", None, "knee_post", "knee_post"]))
    for nm, (pts, on) in gus.items():
        g = part(f"gusset_{nm}", ST, uz(hull(ring(pts, 0.9)), SB1 + E, SB1 + BRKT_T))
        for (u, z), m in zip(pts, on):
            if m:                                    # None: the east ledger clip's bolt, above, also goes through the corner gusset
                bolt((u, SB1 + BRKT_T, z), (u, SB0 if m == "south_beam" else nb0, z), [g, m])
    for z in (zb + 5.5, ZF0 - 8.0):
        bolt((uw, SB1 - 1, z), (UW + 3.0, SB1 - 1, z), ["knee_post"], head="hex", nut=False, ground="wall_e")

    # ---- railings
    def flange(name, u, n, z):
        s = PF_BC / 2 / r2
        part(name, ST, pipe((u, n, z + 0.02), (u, n, z + PF_T), PF_D / 2), pipe((u, n, z + PF_T), (u, n, z + PF_H), PF_SOCK / 2))
        return [(u + i * s, n + j * s) for i in (-1, 1) for j in (-1, 1)]

    def collar(name, post, rail, z):
        p = next(q for q in parts if q["name"] == post)["solids"][0][1]
        part(name, ST, pipe((p[0], p[1], z - PC_H / 2), (p[0], p[1], z + PC_H / 2), PS_D / 2), nest=[post, *rail])

    hz_ = lambda u: zn(u) + HR - H_R / CA            # handrail centreline
    bz_ = lambda u: zn(u) + BR_UP                    # stair guard's bottom rail
    for a in flange("flange_foot", U_FP, NG, 0.0):
        bolt((*a, PF_T), (*a, -3.0), ["flange_foot"], head="hex", nut=False, ground="slab")
    part("post_foot", ST, pipe((U_FP, NG, PF_T + E), (U_FP, NG, hz_(U_FP) + 1.6), P_R), nest=["flange_foot"])
    for a in flange("flange_newel", U_NW, NG, FL):
        bolt((*a, FL + PF_T), (*a, ZF0), ["flange_newel", "ledge_deck", "south_beam"])
    part("newel", ST, pipe((U_NW, NG, FL + PF_T + E), (U_NW, NG, hz_(U_NW) + 1.6), P_R), nest=["flange_newel"])
    part("handrail", ST, pipe((U_FP, NG, hz_(U_FP)), (U_NW, NG, hz_(U_NW)), H_R), nest=["post_foot", "newel"])
    part("stair_bottom_rail", ST, pipe((U_FP, NG, bz_(U_FP)), (U_NW, NG, bz_(U_NW)), R_R), nest=["post_foot", "newel"])
    for nm, p, u in (("foot", "post_foot", U_FP), ("newel", "newel", U_NW)):
        collar(f"collar_{nm}_hand", p, ["handrail"], hz_(u))
        collar(f"collar_{nm}_bottom", p, ["stair_bottom_rail"], bz_(u))
    np_ = math.ceil((U_NW - U_FP) / 4.8)             # stair guard: under a 4 3/8 in sphere
    for i in range(1, np_):
        u = U_FP + i * (U_NW - U_FP) / np_
        part(f"stair_picket_{i}", ST, pipe((u, NG, bz_(u)), (u, NG, hz_(u)), PK_R), nest=["handrail", "stair_bottom_rail"])

    zo, zr = G_TOP - CAP_T, FL + 3.9          # underside of the oak top, loft bottom rail's centre
    posts = [NG, NG + 35.0, NG + 70.0, N_CLER - 2.85]
    half = CAP_W / 2
    under = dict(curb=["curb_loft"], wall=["curb_cap_loft", "curb_loft"], steel=["angle_loft"]).get(EDGE, [])     # what the loft flanges are bolted through
    uend = U_NW + PS_D / 2 + E                      # just past the handrail's fitting
    part("oak_top_ledge", OAK, flat([(uend, NG - half), (U_LR + half - E, NG - half), (U_LR - half - E, NG + half), (uend, NG + half)], zo, G_TOP))   # mitred at the corner post
    part("oak_top_loft", OAK, flat([(U_LR + half, NG - half + E), (U_LR + half, N_CLER - 0.05), (U_LR - half, N_CLER - 0.05), (U_LR - half, NG + half + E)], zo, G_TOP))
    for i, n in enumerate(posts):
        f, p, t = f"flange_loft_{i}", f"post_loft_{i}", f"top_flange_{i}"
        for a in flange(f, U_LR, n, FL + BASE):
            bolt((*a, FL + BASE + PF_T), (*a, FL - 3.0), [f, *under], head="hex", nut=False, ground="loft")
        part(p, ST, pipe((U_LR, n, FL + BASE + PF_T + E), (U_LR, n, zo - FF_T), P_R), nest=[f, t])
        part(t, ST, pipe((U_LR, n, zo - FF_T), (U_LR, n, zo - E), half - E), pipe((U_LR, n, zo - FF_H), (U_LR, n, zo - FF_T), FF_HUB / 2))
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)) if i else ():      # the corner flange's screws are below
            q = (U_LR + a * 1.05, n + b * 1.05)
            bolt((*q, zo - FF_T), (*q, zo + 1.2), [t, "oak_top_loft"], r=0.1, head="trim", nut=False)
    for q, m in (((U_LR - 1.4, NG - 0.7), "oak_top_ledge"), ((U_LR - 0.1, NG - 1.45), "oak_top_ledge"), ((U_LR + 1.4, NG + 0.7), "oak_top_loft"), ((U_LR + 0.1, NG + 1.45), "oak_top_loft")):
        bolt((*q, zo - FF_T), (*q, zo + 1.2), ["top_flange_0", m], r=0.1, head="trim", nut=False)
    # the ledge oak's west end: an angle on the newel, one bolt across the pipe, two screws up into the oak
    ut = U_NW + P_R
    part("oak_clip", ST, box(ut + E, ut + 2.0, NG - 0.875, NG + 0.875, zo - 0.25, zo - E), box(ut + E, ut + 0.25, NG - 0.875, NG + 0.875, zo - 2.0, zo - 0.25))
    bolt((ut + 0.25, NG, zo - 1.2), (U_NW - P_R, NG, zo - 1.2), ["oak_clip", "newel"], r=0.125, head="small")
    for b in (-0.5, 0.5):
        bolt((ut + 1.4, NG + b, zo - 0.25), (ut + 1.4, NG + b, zo + 1.0), ["oak_clip", "oak_top_ledge"], r=0.08, head="trim", nut=False)
    if not under:                                    # on a curb or the steel edge the pickets go straight down into it, with no bottom rail
        part("loft_bottom_rail", ST, pipe((U_LR, posts[0], zr), (U_LR, posts[-1], zr), R_R), nest=[f"post_loft_{i}" for i in range(len(posts))])
    for i in range(0 if under else len(posts)):
        collar(f"collar_loft_{i}", f"post_loft_{i}", ["loft_bottom_rail"], zr)

    def pickets(name, p0, p1, rail, top, z=zr):
        ln = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        m = math.ceil(ln / 4.4)
        for i in range(1, m):
            q = (p0[0] + (p1[0] - p0[0]) * i / m, p0[1] + (p1[1] - p0[1]) * i / m)
            part(f"{name}_{i}", ST, pipe((*q, z), (*q, zo + OT_PK), PK_R), nest=[*rail, top])
    # the ledge's pickets stand in holes in the oak deck, with no bottom rail: its fitting on the newel would sit where the stair's bottom rail lands
    pt = FL + BASE - OT_PK                           # foot of a picket set in a curb
    pickets("ledge_picket", (U_NW, NG), (U_LR, NG), dict(curb=["curb_ledge"], wall=["curb_ledge"], steel=["angle_ledge", "ledge_deck"]).get(EDGE, ["ledge_deck"]), "oak_top_ledge",
            pt if CURB_H else FL - OT_PK)
    for j, (a, b) in enumerate(zip(posts, posts[1:])):
        pickets(f"loft_picket_{j}", (U_LR, a), (U_LR, b), dict(curb=["curb_loft"], wall=["curb_cap_loft"], steel=["angle_loft", "loft"]).get(EDGE, ["loft_bottom_rail"]), "oak_top_loft",
                pt if CURB_H else FL - OT_PK if under else zr)
    mids = [U_NW + (i + 0.5) * (U_LR - U_NW) / 7 for i in (1, 3, 5)]        # midway between ledge pickets
    zc, cn, us = FL + CURB_H, CURB_W / 2, U_NW + PF_D / 2 + 0.1              # curb top; half width; the ledge's part starts just clear of the newel flange
    if CURB_H:
        u0, u1, n1 = U_LR - cn, U_LR + cn, N_CLER - E
        if EDGE == "curb":                           # solid oak, 6 1/2 x 3 1/2, the posts stand on it and the pickets sit in it
            part("curb_loft", OAK, box(u0, u1, NG - cn, n1, FL + E, zc))
        else:                                        # the living room wall carried up past the floor (2 x 6 plates, drywall both sides) with an oak cap
            part("curb_loft", WALL_PAINT, box(UW - 0.04, u1 - 0.6, NG - cn + 0.6, n1, FL + E, zc - 1.0 - E), box(UW - 0.04, UW - 0.01, ND + 0.5, n1, FL - 1.5, FL + E))
            part("curb_cap_loft", OAK, box(u0, u1, NG - cn, n1, zc - 1.0, zc))
        part("curb_ledge", OAK, box(us, u0 - E, NG - cn, NG + cn, FL + E, zc))
        for s in mids:
            bolt((s, NG, zc), (s, NG, FL - 1.3), ["curb_ledge", "ledge_deck"], r=0.125, head="trim", nut=False)
    if EDGE == "steel":                              # black angle: the flanges are bolted through the leg on the floor, the other leg is the lip
        a0, b1 = UW - 0.4, NG + PF_D / 2 + 0.05 + ANG_T
        part("angle_loft", ST, box(a0, a0 + ANG_L, b1 - ANG_L, N_CLER - E, FL + E, FL + ANG_T), box(a0, a0 + ANG_T, b1 - ANG_T, N_CLER - E, FL + E, FL + ANG_H))
        part("angle_ledge", ST, box(us, a0 - E, b1 - ANG_L, b1, FL + E, FL + ANG_T), box(UE, a0 - E, b1 - ANG_T, b1, FL + E, FL + ANG_H))
        for s in mids:
            for n in (NG - 1.8, NG + 1.8):
                bolt((s, n, FL + ANG_T), (s, n, FL - 1.3), ["angle_ledge", "ledge_deck"], r=0.125, head="trim", nut=False)

    # the lip (owner 12/25/2026): a white oak board on the outside of the railing, standing up past the floor so nothing rolls or gets kicked
    # into the living room. It is screwed to the loft's edge wall and to the ledge deck's south edge, just outside the post flanges, so it runs
    # unbroken and touches no post, rail or picket (the first version sat under the rails, notched over the flanges, and read as clipping).
    # House code (IRC R312) asks for no toe board; sized to OSHA 1910.29(k): 3 1/2 in up, no gap over 1/4 in
    if EDGE == "board":
        zt = FL + LIP_UP
        n0, n1 = ND + LIP_T + 2 * E, N_CLER - E
        part("lip_loft", OAK, box(UW - E - LIP_T, UW - E, n0, n1, FL - 2.0, zt))                     # a 1 x 6
        part("lip_ledge", OAK, box(UE, UW - E, ND + E, ND + E + LIP_T, ZF1, zt))                     # laps the loft board's end at the corner
        for a, b, step, at in ((n0 + 2, n1 - 2, 12, "loft"), (UE + 2, UW - 2.5, 8, "ledge")):
            k = math.ceil((b - a) / step)
            for i in range(k + 1):
                s = a + (b - a) * i / k
                if at == "loft":
                    bolt((UW - E - LIP_T, s, FL - 1.3), (UW + 2.5, s, FL - 1.3), ["lip_loft"], r=0.08, head="trim", nut=False, ground="wall_e")
                else:
                    bolt((s, ND + E + LIP_T, FL - 0.75), (s, ND - 1.75, FL - 0.75), ["lip_ledge", "ledge_deck"], r=0.08, head="trim", nut=False)

    # wall side handrail (a ships ladder needs both): 1 1/4 pipe 1 1/2 in off the wall, returned to the wall at both ends, three brackets
    nw = 1.5 + R_R
    wz = lambda u: zn(u) + HR - R_R / CA
    part("wall_rail", ST, pipe((0.0, nw, wz(0)), (UE, nw, wz(UE)), R_R))
    for nm, u in (("foot", 0.0), ("head", UE)):
        part(f"wall_return_{nm}", ST, pipe((u, nw, wz(u)), (u, 0.3, wz(u)), R_R), pipe((u, 0.3, wz(u)), (u, E, wz(u)), 1.75), nest=["wall_rail"])
        for a in (-1.25, 1.25):
            bolt((u + a * CA, 0.3, wz(u) + a * SA), (u + a * CA, -2.2, wz(u) + a * SA), [f"wall_return_{nm}"], r=0.1, head="trim", nut=False, ground="wall_n")
    for i in range(3):
        u = UE * (i + 0.5) / 3
        z = wz(u) - R_R / CA
        part(f"wall_bracket_{i}", ST, pipe((u, 0.25, z - 2.0), (u, E, z - 2.0), 1.4), pipe((u, 0.25, z - 2.0), (u, nw, z - 2.0), 0.25), pipe((u, nw, z - 2.2), (u, nw, z + 0.3), 0.25), nest=["wall_rail"])
        for a in (0, 1, 2):
            t = math.pi / 2 + a * 2 * math.pi / 3
            q = (u + 0.95 * math.cos(t), z - 2.0 + 0.95 * math.sin(t))
            bolt((q[0], 0.25, q[1]), (q[0], -2.2, q[1]), [f"wall_bracket_{i}"], r=0.1, head="trim", nut=False, ground="wall_n")
    return parts, bolts


HEADS = dict(button=(0.33, 0.21, 24), hex=(0.375, 0.33, 6), small=(0.27, 0.16, 20), trim=(0.17, 0.08, 12))      # radius, height, sides
NUTS = {0.1875: (0.375, 0.33, 6), 0.125: (0.25, 0.2, 6)}


def bolt_ends(b):
    """the bolt's visible ends: [(p0, p1, r, sides)] for the head and, if it has one, the nut"""
    d = [q - p for p, q in zip(b["p0"], b["p1"])]
    m = math.sqrt(sum(x * x for x in d))
    d = [x / m for x in d]
    r, h, n = HEADS[b["head"]]
    e = 0.012                                        # off the face it bears on, so the two never share a plane
    out = [(tuple(p - e * x for p, x in zip(b["p0"], d)), tuple(p - h * x for p, x in zip(b["p0"], d)), r, n)]
    if b["nut"]:
        r, h, n = NUTS[b["r"]]
        out.append((tuple(p + e * x for p, x in zip(b["p1"], d)), tuple(p + h * x for p, x in zip(b["p1"], d)), r, n))
    return out


def ring3(p0, p1, r, n):
    """n sided ring square to p0 p1, round p0"""
    d = [q - p for p, q in zip(p0, p1)]
    m = math.sqrt(sum(x * x for x in d))
    d = [x / m for x in d]
    t = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    a = [d[1] * t[2] - d[2] * t[1], d[2] * t[0] - d[0] * t[2], d[0] * t[1] - d[1] * t[0]]
    m = math.sqrt(sum(x * x for x in a))
    a = [x / m for x in a]
    b = [d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]]
    return [tuple(p0[j] + r * (math.cos(2 * math.pi * i / n) * a[j] + math.sin(2 * math.pi * i / n) * b[j]) for j in range(3)) for i in range(n)]


if __name__ == "__main__":
    p, b = build()
    print(len(p), "parts,", len(b), "bolts and screws; riser", round(RI, 3), "angle", round(math.degrees(ANG), 1), "ledge edge u", round(UE, 2), "stringer head u", round(UB, 2))
