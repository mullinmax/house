# Loft ladder options (11/21/2026 mockups), run by make_house.py inside its loft block when [loft] ladder_design is not
# "code". Every option keeps the foot at or east of the living room opening's east jamb. Local frame of a flight:
# u along the climb (0 = first nosing), v across it, z up.
STOW = bool(os.environ.get("LADDER_STOWED") or LOFT.get("ladder_stowed"))
DOOR_X = max(p_[1] for p_ in C["clerestory"]["passages"] if p_[0] < lx0 + 2 < p_[1] + 6 and p_[1] < EDGE_X - 2)   # east jamb of the living room opening


def lad_T(ox, oy, d):
    dx, dy = d
    px, py = -dy, dx
    return lambda u, v, z: (ox + u * dx + v * px, oy + u * dy + v * py, z)


def lhx(mat, T, pts, R=None):
    if R:
        pts = [R(*p_) for p_ in pts]
    hexa(mat, [T(*p_) for p_ in pts])


def lbx(mat, T, u0, u1, v0, v1, z0, z1, R=None):
    lhx(mat, T, [(u0, v0, z0), (u1, v0, z0), (u1, v1, z0), (u0, v1, z0), (u0, v0, z1), (u1, v0, z1), (u1, v1, z1), (u0, v1, z1)], R)


def rot_uz(uc, zc, deg):
    c_, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda u, v, z: (uc + (u - uc) * c_ - (z - zc) * s_, v, zc + (u - uc) * s_ + (z - zc) * c_)


def flight(T, z0, nr, ri, go, td, w, treads=None, u_lo=-0.04, u_hi=None, leg=False, R=None, top_nosing=True, rail=None, posts=None,
           alt=False, sdepth=1.0, stringers=True, rail_v=None, tread_v=None, top_td=None, smat="White Oak", carriage=False, tuck=0.4):
    """One straight flight. Nosing k is at u = (k - 1) * go, z0 + k * ri; nosing nr is the landing edge, td - go proud of u_end."""
    top_td = TD - GO if top_td is None else top_td
    u_end = (nr - 1) * go + top_td
    u_hi = u_end - 0.01 if u_hi is None else u_hi
    sl = ri / go
    zn = lambda u: z0 + ri + u * sl
    zt = lambda u: min(zn(u) + 0.1, z0 + nr * ri - 0.01)
    zb = lambda u: max(z0, zn(u) + 0.1 - sdepth)
    # carriage (owner 11/21/2026): the wall side stringer (v = w - SW) runs under the treads, its top touching each tread's back, so the
    # treads reach the wall; the open side stringer (v = 0) rides high beside the treads, only deep enough to catch their backs, to keep headroom below
    zt_w = lambda u: max(z0 + 0.35, min(zn(u) - td * sl - 0.12, z0 + nr * ri - 0.13))    # never thinner than a 4 in shoe at the foot
    zb_w = lambda u: max(z0 + 0.004, zn(u) - td * sl - 0.12 - (1.2 if SW < 0.08 else 1.6))   # plumb depth: 2x10 class board (about 9 1/4 in square to the slope) or a 7 in plate
    zb_o = lambda u: max(z0 + 0.004, zn(u) - td * sl - 0.12 - 0.1)
    tv = tread_v or ((SW + 0.005, w - 0.005) if carriage == "under" else (0.005, w - 0.005) if carriage == "tube" else (SW + 0.005, w - SW - 0.005))
    if carriage == "tube":
        # Stock rectangular tube stringers under the treads (owner 11/21/2026): top face on the line through the tread backs. Each tread sits on two
        # laser cut 1/4 in brackets: a web bolted to the tube's inner face behind the back edge of the tread below, with a bent seat under the tread.
        TW, TDp = LOFT.get("ladder_tube_in", [2.0, 3.0])
        TW, pl = TW / 12, TDp / 12 / math.cos(math.atan(sl))    # width, and depth measured plumb
        zl = lambda u: zn(u) - td * sl - 0.12                   # tube top
        # Both ends are level cuts: the foot stands on the floor (or on the corner landing), the head tucks under the platform above and
        # bears on its underside, `tuck` below its top. Each end is held by bolt on angles.
        foot = "floor"
        u0 = (z0 - (z0 + ri - td * sl - 0.12)) / sl
        u1 = u0 + pl / sl
        zu = z0 + nr * ri - tuck - 0.003                        # underside of the platform at the head
        u2 = (zu - (z0 + ri - td * sl - 0.12)) / sl             # tube's top edge meets the underside
        u3 = u2 + pl / sl
        nx, nz = math.sin(math.atan(sl)), -math.cos(math.atan(sl))
        fl = lambda u: max(z0 + 0.004, zl(u) - pl)
        ft = lambda u: min(zu, max(zl(u), fl(u) + 0.002))
        for va in (0.0, w - TW):
            for ua, uc in ((u0, u1), (u1, u2), (u2, u3)):
                lhx("Black Metal", T, [(ua, va, fl(ua)), (uc, va, min(fl(uc), zu - 0.002)), (uc, va, ft(uc)), (ua, va, ft(ua)),
                                       (ua, va + TW, fl(ua)), (uc, va + TW, min(fl(uc), zu - 0.002)), (uc, va + TW, ft(uc)), (ua, va + TW, ft(ua))], R)
            vi = (TW, TW + 0.25) if va == 0.0 else (w - TW - 0.25, w - TW)          # end angles, 3 x 3 x 1/4 in, on the tube's inner face
            for ua, uc, zf, sg in ((u0 + 0.05, u1 + 0.1, z0 + 0.004, 1), (u2 - 0.1, u3 - 0.05, zu, -1)):
                lbx("Black Metal", T, ua, uc, vi[0], vi[1], min(zf, zf + sg * 0.021), max(zf, zf + sg * 0.021), R)
                lbx("Black Metal", T, ua, uc, min(vi, key=lambda v_: abs(v_ - (TW if va == 0.0 else w - TW))), min(vi, key=lambda v_: abs(v_ - (TW if va == 0.0 else w - TW))) + (0.021 if va == 0.0 else -0.021), min(zf, zf + sg * 0.25), max(zf, zf + sg * 0.25), R)
            vw = (TW, TW + 0.021) if va == 0.0 else (w - TW - 0.021, w - TW)        # bracket web, 1/4 in
            vs = (TW, TW + 0.208) if va == 0.0 else (w - TW - 0.208, w - TW)        # seat, 2 1/2 in
            for k in range(1, nr):
                uk, zk = (k - 1) * go, z0 + k * ri - 0.12
                A, B = (uk + 0.3125, zk), (uk + td, zk)
                C = (A[0], zl(A[0]))
                lap = 0.1875                                                         # web laps 2 1/4 in down the tube's side
                B2, C2 = (B[0] + nx * lap, B[1] + nz * lap), (C[0] + nx * lap, C[1] + nz * lap)
                fz = lambda z: max(z, z0 + 0.01)
                lhx("Black Metal", T, [(C2[0], vw[0], fz(C2[1])), (B2[0], vw[0], B2[1]), (B[0], vw[0], B[1] - 0.021), (A[0], vw[0], A[1] - 0.021),
                                       (C2[0], vw[1], fz(C2[1])), (B2[0], vw[1], B2[1]), (B[0], vw[1], B[1] - 0.021), (A[0], vw[1], A[1] - 0.021)], R)
                lbx("Black Metal", T, uk + 0.083, uk + td, vs[0], vs[1], zk - 0.021, zk - 0.0005, R)
    for k in (treads if treads is not None else range(1, nr)):
        uk = (k - 1) * go
        v0_, v1_ = tv
        if alt:
            mid = (v0_ + v1_) / 2
            v0_, v1_ = (v0_, mid - 0.02) if k % 2 else (mid + 0.02, v1_)
        lbx("White Oak", T, uk, min(uk + td, u_end - 0.01), v0_, v1_, z0 + k * ri - 0.12, z0 + k * ri, R)
        if carriage == "side":                                # bolt on angle clips under each tread, 2 x 2 x 3/16 in, 7 in long
            for vh, vv in (((SW, SW + 0.167), (SW, SW + 0.016)), ((w - SW - 0.167, w - SW), (w - SW - 0.016, w - SW))):
                zc = z0 + k * ri - 0.12
                lbx("Black Metal", T, uk + 0.0625, uk + 0.646, vh[0], vh[1], zc - 0.016, zc - 0.0005, R)
                lbx("Black Metal", T, uk + 0.0625, uk + 0.646, vv[0], vv[1], zc - 0.167, zc - 0.016, R)
    if top_nosing:
        lbx("White Oak", T, u_end - top_td, u_end - 0.01, tv[0], tv[1], z0 + nr * ri - 0.1, z0 + nr * ri - 0.004, R)
    if stringers and carriage != "tube":
        cuts = sorted({u_lo, u_hi} | {u_ for u_ in ((z0 + sdepth - 0.1 - z0 - ri) / sl, (nr * ri - 0.01 - 0.1 - ri) / sl, u_lo + 0.3 if leg else u_lo) if u_lo < u_ < u_hi})
        for va in (0.0, w - SW):
            zt_, zb_ = (zt, zb) if not carriage else (zt, zb_o) if va == 0.0 or carriage == "side" else (zt_w, zb_w)
            cuts_ = cuts if not carriage else sorted({u_lo, u_hi} | {u_ for u_ in (go * i_ for i_ in range(nr + 2)) if u_lo < u_ < u_hi})
            for ua, uc in zip(cuts_, cuts_[1:]):
                inleg = leg and uc <= u_lo + 0.3 + 1e-9
                ba, bc = (z0, z0) if inleg else (zb_(ua), zb_(uc))
                lhx(smat, T, [(ua, va, ba), (uc, va, bc), (uc, va, zt_(uc)), (ua, va, zt_(ua)),
                                     (ua, va + SW, ba), (uc, va + SW, bc), (uc, va + SW, zt_(uc)), (ua, va + SW, zt_(ua))], R)
    if rail is not False:
        r0, r1 = rail or (0.0, u_end - top_td)
        for vc in (rail_v or (SW / 2, w - SW / 2)):
            lhx("Black Metal", T, [(r0, vc - RW / 2, zn(r0) + HR - 0.13), (r1, vc - RW / 2, zn(r1) + HR - 0.13), (r1, vc - RW / 2, zn(r1) + HR), (r0, vc - RW / 2, zn(r0) + HR),
                                   (r0, vc + RW / 2, zn(r0) + HR - 0.13), (r1, vc + RW / 2, zn(r1) + HR - 0.13), (r1, vc + RW / 2, zn(r1) + HR), (r0, vc + RW / 2, zn(r0) + HR)], R)
            for up in (posts if posts is not None else (r0 + 0.05, r1 - 0.05)):
                zp_ = (zl(up) - pl * 0.8) if carriage == "tube" else zt(up) - 0.05     # tube: flat bar posts bolted to the tube's outer face
                lbx("Black Metal", T, up - 0.05, up + 0.05, vc - 0.04, vc + 0.04, max(zp_, z0 + 0.01), zn(up) + HR - 0.06, R)
    return dict(u_end=u_end, zn=zn, zt=zt)


def guard(x0, x1, y0, y1, z, h=3.0):
    """Black steel guard with an oak cap along a platform edge (a thin box in plan)."""
    box("White Oak", x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, z + h - 0.12, z + h)
    box("Black Metal", x0, x1, y0, y1, z + 0.1, z + 0.2)     # bottom rail, like the loft guard (it is also what stops a walker)
    alongx = (x1 - x0) > (y1 - y0)
    n_ = max(2, int(((x1 - x0) if alongx else (y1 - y0)) / 0.33))
    for i_ in range(n_ + 1):
        t_ = i_ / n_
        cx_, cy_ = (x0 + (x1 - x0) * t_, (y0 + y1) / 2) if alongx else ((x0 + x1) / 2, y0 + (y1 - y0) * t_)
        r_ = 0.06 if i_ in (0, n_) else 0.02
        box("Black Metal", cx_ - r_, cx_ + r_, cy_ - r_, cy_ + r_, z, z + h - 0.12)


def mono_ladder(WX, WY):
    """Centre stringer ships ladder with its landing, balcony, posts, rails and guard (11/22/2026 structure design, round 3), drawn from the same
    geometry the CAD model and the frame analysis use. Local inches: a west of the bath 1 wall, b north of the clerestory wall, z up."""
    sys.path.insert(0, os.path.join(HERE, "..", "tools", "ladder_drawings"))
    import ladder_geom as G
    ST, OAK, e = "Black Metal", "White Oak", 0.03
    P = lambda a, b, z: (WX - a / 12, WY - b / 12, z / 12)
    gb = lambda mat, a0, a1, b0, b1, z0, z1: box(mat, WX - a1 / 12, WX - a0 / 12, WY - b1 / 12, WY - b0 / 12, z0 / 12, z1 / 12)
    gh = lambda mat, f, uz, v0, v1: hexa(mat, [P(*f.p(u, v0, z)) for u, z in uz] + [P(*f.p(u, v1, z)) for u, z in uz])
    XL, ZP, FL_, TT, TK, VC, BT = G.XL, G.ZP, G.FL, G.TTD, G.TK, G.VC, G.BRKT_T   # TT here: the platform decks (round 8: treads use G.TT)
    gv = lambda mat, f, vz, u0, u1: hexa(mat, [P(*f.p(u0, v, z)) for v, z in vz] + [P(*f.p(u1, v, z)) for v, z in vz])
    nx, nz = math.sin(G.ANG), -math.cos(G.ANG)

    def pr(mat, pts, d, smooth=False):
        """round 18 (owner 11/27/2026, the polygon outlines on the brackets): a flat outline of (a, b, z) points pushed along d
        (a, b, z), one closed solid instead of fan slabs"""
        prism(mat, [P(*p_) for p_ in pts], (-d[0] / 12, -d[1] / 12, d[2] / 12), smooth)

    def fpr(mat, pts, d0, d1):
        """outline of points (a, b, z), pushed by d1 - d0 (two points a fixed distance apart)"""
        pr(mat, pts, [q - p for q, p in zip(d1, d0)])

    def gpr(mat, f, uz, v0, v1):
        """a (u, z) outline in flight f from v0 to v1"""
        fpr(mat, [f.p(u, v0, z) for u, z in uz], f.p(0, v0, 0), f.p(0, v1, 0))
    SOCKETS = False
    ZN = "Stainless"                                     # bolt heads, nuts and anchors: every joint is bolted, nothing welded (owner 11/22/2026)

    def bolt(a, b, z, axis, sign=1, d=0.66, h=0.21, kind="socket"):
        """socket button head (round, Allen key) or, kind 'hex', a hex head or nut: no square heads (owner 11/22/2026)"""
        if kind == "hex":
            d, h = (0.65, 0.33) if d >= 0.6 else (0.5, 0.25)
            r, n, th0, quads = d / math.sqrt(3), 6, 0.0, ((0, 1, 2, 3), (3, 4, 5, 0))
        else:
            r, n, th0, quads = d / 2, 8, math.pi / 8, ((0, 1, 2, 3), (3, 4, 7, 0), (4, 5, 6, 7))
        ax = dict(a=(1, 0, 0), b=(0, 1, 0), z=(0, 0, 1))[axis]
        e1, e2 = [q for q in ((1, 0, 0), (0, 1, 0), (0, 0, 1)) if q != ax]
        ring = [tuple((a, b, z)[j] + r * (math.cos(th0 + 2 * math.pi * i / n) * e1[j] + math.sin(th0 + 2 * math.pi * i / n) * e2[j]) for j in range(3)) for i in range(n)]
        top = lambda p_, t_: tuple(p_[j] + sign * t_ * ax[j] for j in range(3))
        if kind != "hex":                                # round 18: a rounder head, shaded smooth
            n = 16
            ring = [tuple((a, b, z)[j] + r * (math.cos(2 * math.pi * i / n) * e1[j] + math.sin(2 * math.pi * i / n) * e2[j]) for j in range(3)) for i in range(n)]
        pr(ZN, ring, [sign * h * x for x in ax], kind != "hex")
        if kind != "hex" and d >= 0.6 and SOCKETS:       # the hex socket (off: it is too small to read and its faces upset the flicker audit)
            rs = 0.14
            sk = [tuple((a, b, z)[j] + rs * (math.cos(math.pi / 3 * i) * e1[j] + math.sin(math.pi / 3 * i) * e2[j]) for j in range(3)) for i in range(6)]
            for q in ((0, 1, 2, 3), (3, 4, 5, 0)):
                hexa(ST, [P(*top(sk[i], h)) for i in q] + [P(*top(sk[i], h + 0.02)) for i in q])

    def nut(a, b, z, axis, sign=1, **kw):
        bolt(a, b, z, axis, sign, kind="hex", **kw)

    def cyl(mat, p0, p1, r, n=None):
        """round bar from p0 to p1 (a, b, z): a many sided prism as fan quads (round 17, the owner 11/27/2026 "pretty low poly": a side
        every 1/5 in of girth, 20 to 48 sides)"""
        n = n or min(48, max(20, round(2 * math.pi * r / 0.2)))
        d_ = [q - p for q, p in zip(p1, p0)]; L_ = math.sqrt(sum(x * x for x in d_)); u_ = [x / L_ for x in d_]
        t_ = (1.0, 0.0, 0.0) if abs(u_[0]) < 0.9 else (0.0, 1.0, 0.0)
        e1 = [u_[1] * t_[2] - u_[2] * t_[1], u_[2] * t_[0] - u_[0] * t_[2], u_[0] * t_[1] - u_[1] * t_[0]]
        m1 = math.sqrt(sum(x * x for x in e1)); e1 = [x / m1 for x in e1]
        e2 = [u_[1] * e1[2] - u_[2] * e1[1], u_[2] * e1[0] - u_[0] * e1[2], u_[0] * e1[1] - u_[1] * e1[0]]
        rg = lambda c: [tuple(c[j] + r * (math.cos(2 * math.pi * i / n) * e1[j] + math.sin(2 * math.pi * i / n) * e2[j]) for j in range(3)) for i in range(n)]
        pr(mat, rg(p0), d_, True)                        # round 18: one solid, sides shaded round

    PIPE = G.MONO and not G.CONT_RAIL and G.RAIL_STYLE == "pipe"   # round 15 (owner 11/27/2026): round pipe railing kit chosen

    def fbolt(f, u, v, z, axis, sign=1, **kw):
        a, b, _ = f.p(u, v, z)
        if axis == "z":
            return bolt(a, b, z, "z", sign, **kw)
        a2, b2, _ = f.p(u, v + sign, z) if axis == "v" else f.p(u + sign, v, z)
        bolt(a, b, z, "a" if abs(a2 - a) > 0.5 else "b", (1 if a2 > a else -1) if abs(a2 - a) > 0.5 else (1 if b2 > b else -1), **kw)

    def fnut(f, u, v, z, axis, sign=1, **kw):
        fbolt(f, u, v, z, axis, sign, kind="hex", **kw)

    def gpoly(mat, f, pts, v0, v1):
        """a (u, z) outline, one solid (round 18)"""
        gpr(mat, f, pts, v0, v1)

    def post_base(post_):
        """round 11: the standard post base, a 7 x 7 x 1/2 plate with rounded corners on four anchors, two clips from L 2 x 2 x 3/8, one through bolt"""
        rect_, axis_ = G.POST_BASES[post_]
        pb_ = G.post_base(*rect_, axis_)
        pl_ = pb_["plate"]
        pr(ST, [(a, b, 0.02) for a, b in pl_], (0, 0, G.BP_T - 0.02))
        for up_, fl_, sg_ in pb_["clips"]:
            gb(ST, up_[0], up_[1], up_[2], up_[3], up_[4] + e, up_[5])
            gb(ST, fl_[0], fl_[1], fl_[2], fl_[3], fl_[4] + e, fl_[5])
        for (ha_, hb_, hz_), (na_, nb_, nz_) in pb_["bolts"]:
            bolt(ha_, hb_, hz_, axis_, 1); nut(na_, nb_, nz_, axis_, -1)
        for a_, b_ in pb_["anchors"]:
            nut(a_, b_, G.BP_T, "z")
        for a_, b_ in pb_["screws"]:
            nut(a_, b_, G.BP_T + G.BC_T, "z")

    def gstrips(mat, f, zb, top, v0, v1):
        """outline from a level bottom at zb up to a sampled top line [(u, z), ...], one solid (round 18)"""
        gpr(mat, f, [(top[-1][0], zb), (top[0][0], zb)] + list(top), v0, v1)

    def post(a0, a1, b0, b1, z0):
        """square post whose top is cut to the plane just under the one continuous rail"""
        zt = G.rail_plane(a0, a1, b0, b1)
        if PIPE:                                         # 1 1/2 schedule 40 pipe on the square post's centre
            ac_, bc_ = (a0 + a1) / 2, (b0 + b1) / 2
            return cyl(ST, (ac_, bc_, z0), (ac_, bc_, zt(ac_, bc_)), G.PIPE_POST[0] / 2)
        cs = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
        hexa(ST, [P(a, b, z0) for a, b in cs] + [P(a, b, zt(a, b)) for a, b in cs])

    for f in G.FLIGHTS:
        zb_ = lambda u, f=f: f.zl(u) - G.PL
        ub, ztr, utr, _ = G.head_cut(f)                  # round 5 head (both flights from round 6): one plumb cut at the beam face, top trimmed level
        if f is G.UPPER:                                 # level foot on the saddle
            uf, us_ = G.U_FOOT, G.U_FOOT + G.L_SEAT
            gh(ST, f, [(uf, G.Z_SEAT), (us_, zb_(us_)), (us_, f.zl(us_) - e), (uf, f.zl(uf) - e)], VC - G.TW / 2, VC + G.TW / 2)
        else:                                            # level foot on the slab
            us_ = f.u1
            gh(ST, f, [(f.u0, f.zf + e), (us_, f.zf + e), (us_, f.zl(us_) - e), (f.u0, f.zl(f.u0) - e)], VC - G.TW / 2, VC + G.TW / 2)
        gh(ST, f, [(us_, zb_(us_) if f is G.UPPER else f.zf + e), (ub, zb_(ub)), (ub, ztr - e), (us_, f.zl(us_) - e)], VC - G.TW / 2, VC + G.TW / 2)
        gh(ST, f, [(us_, f.zl(us_) - e), (ub, ztr - e), (utr, ztr - e), (utr, ztr - e)], VC - G.TW / 2, VC + G.TW / 2)
        for k in range(1, f.nr):
            uk, zk = f.uk(k), f.z0 + k * G.RI - G.TT
            for sg in (-1, 1):
                v0 = VC + sg * (G.TW / 2 + e)
                A = (uk + G.WEB0, zk - G.WEB_T)
                web = [(u_, min(z_, zk - e)) for u_, z_ in G.bracket_web(f, k)]    # round 6: corners rounded, top just under the tread
                zc_ = f.zf + BT
                foot_ = f is G.LOWER and min(z_ for _, z_ in web) < zc_     # the lower flight's first web stops at its foot flange
                if foot_:
                    cl = []
                    for p_, q_ in zip(web, web[1:] + web[:1]):
                        if p_[1] >= zc_:
                            cl.append(p_)
                        if (p_[1] - zc_) * (q_[1] - zc_) < 0:
                            t_ = (zc_ - p_[1]) / (q_[1] - p_[1])
                            cl.append((p_[0] + t_ * (q_[0] - p_[0]), zc_))
                    web = cl
                gpoly(ST, f, web, v0, v0 + sg * G.WEB_T)
                gh(ST, f, [(uk + G.SEAT_S, zk - G.WEB_T), (uk + G.SEAT_E - e, zk - G.WEB_T), (uk + G.SEAT_E - e, zk - e), (uk + G.SEAT_S, zk - e)], v0 + sg * G.WEB_T, v0 + sg * G.SEAT_TAB)
                if G.STRIPS:                                 # flange folded off the web's front edge, one bolt into the strip that crosses under the tread
                    gh(ST, f, [(A[0] + e, zk - G.ARM_D), (A[0] + G.WEB_T, zk - G.ARM_D), (A[0] + G.WEB_T, zk - G.WEB_T - e), (A[0] + e, zk - G.WEB_T - e)], v0, v0 + sg * (G.WEB_T + G.ARM_FL))
                    fbolt(f, A[0] + G.WEB_T, v0 + sg * (G.WEB_T + 0.95), zk - G.FLANGE_BOLT, "u")
                    fnut(f, A[0] - G.WEB_T, v0 + sg * (G.WEB_T + 0.95), zk - G.FLANGE_BOLT, "u", -1)
                for s_ in (4.25, 8.25):                      # two through bolts per bracket pair: socket head on the open side, nut on the wall side
                    ub_, zb2 = A[0] + s_ * math.cos(G.ANG) + nx * G.BOLT_N, f.zl(A[0]) + s_ * math.sin(G.ANG) + nz * G.BOLT_N
                    if zb2 > f.zf + BT + 0.5:
                        (fbolt if sg < 0 else fnut)(f, ub_, v0 + sg * G.WEB_T, zb2, "v", sg)
                for ub_ in G.seat_lags(uk):                   # screws (no strip option: 5/16 lags) up through each seat into the tread
                    fbolt(f, ub_, v0 + sg * (G.WEB_T + G.SEAT_TAB / 2 + G.SEAT_LAG_V - 0.25), zk - G.WEB_T, "z", -1, d=0.5 if G.STRIPS else 0.56, h=0.15 if G.STRIPS else 0.22)
                if foot_:                                    # foot flange on the slab, two anchors
                    us_f = [u_ for u_, z_ in web if abs(z_ - zc_) < 1e-6]
                    fu = (min(us_f), max(us_f))
                    gh(ST, f, [(fu[0], f.zf + e), (fu[1], f.zf + e), (fu[1], f.zf + BT), (fu[0], f.zf + BT)], v0 + sg * BT, v0 + sg * G.FOOT_W)
                    for ub_ in (fu[0] + 0.8, fu[1] - 0.8):
                        fnut(f, ub_, v0 + sg * (G.FOOT_W / 2 + 0.6), f.zf + BT, "z")
            if not G.STRIPS:                                 # round 8 no strip option: thicker oak on the two seats only
                if G.DECOR:                                  # round 10: decorative strip, stock L 2 x 1 x 1/8 screwed to the oak only
                    hl_, sl_, vv_, scr_ = G.decor_strip(f, k)
                    gh(ST, f, [(hl_[0], hl_[2]), (hl_[1] - e, hl_[2]), (hl_[1] - e, hl_[3] - e), (hl_[0], hl_[3] - e)], *vv_)
                    gh(ST, f, [(sl_[0], sl_[2]), (sl_[1], sl_[2]), (sl_[1], sl_[3] - e), (sl_[0], sl_[3] - e)], *vv_)
                    for u_, v_, z_ in scr_:
                        fbolt(f, u_, v_, z_, "z", -1, d=0.4, h=0.1)
                gh(OAK, f, [(uk, zk), (uk + G.TD, zk), (uk + G.TD, zk + G.TT), (uk, zk + G.TT)], 0.05, G.WN - 0.05)
                ur = uk + G.TD
                gh(OAK, f, [(ur + e, zk), (ur + G.RT, zk), (ur + G.RT, zk + G.TT + G.RH), (ur + e, zk + G.TT + G.RH)], 0.05 + e, G.WN - 0.05 - e)
                continue
            ua_, v0_, v1_ = uk + G.WEB0, G.ARM_END, G.WN - G.ARM_END
            so_ = G.strip_outline(zk - e)                    # the strip: also the top of the riser below (round 7: bottom end corners rounded)
            fpr(ST, [f.p(ua_ - BT, v_, z_) for v_, z_ in so_], f.p(ua_ - BT, 0, 0), f.p(ua_ - e, 0, 0))
            for vt_ in (v0_ + G.STRIP_TAB, v1_ - G.STRIP_TAB):          # screw tab at each end, folded toward the back of the tread (owner 11/23/2026)
                gh(ST, f, [(ua_ + e, zk - BT), (ua_ + 1.25, zk - BT), (ua_ + 1.25, zk - e), (ua_ + e, zk - e)], vt_ - 0.9, vt_ + 0.9)
                fbolt(f, ua_ + 0.7, vt_, zk - BT, "z", -1, d=0.5, h=0.15)
            gh(OAK, f, [(uk, zk), (uk + G.TD, zk), (uk + G.TD, zk + G.TT), (uk, zk + G.TT)], 0.05, G.WN - 0.05)
            ur = uk + G.TD                                   # riser lip behind every tread
            gh(OAK, f, [(ur + e, zk), (ur + G.RT, zk), (ur + G.RT, zk + G.TT + G.RH), (ur + e, zk + G.TT + G.RH)], 0.05 + e, G.WN - 0.05 - e)
        hc = G.head_clip(f)                                  # round 6: the same head clip pair at both stringer tops
        ub = hc["ub"]
        for sg in (-1, 1):
            vt = VC + sg * (G.TW / 2 + e)
            gpoly(ST, f, hc["leg"], vt, vt + sg * BT)
            gh(ST, f, [(ub - BT + e, hc["beam"][0]), (ub - e, hc["beam"][0]), (ub - e, hc["beam"][1]), (ub - BT + e, hc["beam"][1])], vt + sg * BT, vt + sg * 2.25)
            (fbolt if sg < 0 else fnut)(f, hc["tube_bolt"][0], vt + sg * BT, hc["tube_bolt"][1], "v", sg)   # one through bolt across the tube, crush sleeve inside
            fbolt(f, ub - BT, vt + sg * 1.3, hc["beam_bolt_z"], "u", -1); fnut(f, ub + G.FW, vt + sg * 1.3, hc["beam_bolt_z"], "u", 1)
        if f is G.LOWER:                                     # round 10: floor shoe pocket, base plate and a wall up the tube's top face, its own bolt
            def fq(pts4, d_):                                # a quad of flight points (u, v, z) pushed along the flight direction d_ = (du, dz)
                hexa(ST, [P(*f.p(u_, v_, z_)) for u_, v_, z_ in pts4] + [P(*f.p(u_ + d_[0], v_, z_ + d_[1])) for u_, v_, z_ in pts4])
            bs_ = G.shoe_base()
            pr(ST, [f.p(u_, v_, 0.02) for u_, v_ in bs_], (0, 0, BT - 0.02))
            ws_ = G.shoe_wall()
            wp_ = [f.p(G.shoe_wall_uz(s_)[0], VC + w_, G.shoe_wall_uz(s_)[1]) for s_, w_ in ws_]
            fpr(ST, wp_, f.p(0, VC, 0), f.p(-BT * nx, VC, -BT * nz))
            gh(ST, f, [(f.u0 - BT * nx, 0.02), (f.u0, 0.02), (f.u0, f.zf), (f.u0 - BT * nx, f.zf - BT * nz)], VC - G.TW / 2, VC + G.TW / 2)
            for ua_, va_ in G.shoe_anchors():
                fnut(f, ua_, va_, BT, "z")
            ub_, zb_ = G.shoe_wall_uz(G.SHOE_BOLT_S)
            for (uc_, zc2), sgn_, r_ in (((ub_ - BT * nx, zb_ - BT * nz), -1, 0.33), ((ub_ + G.TW * nx, zb_ + G.TW * nz), 1, 0.33)):
                fq([(uc_ + r_ * nz * a_, VC + r_ * b_, zc2 - r_ * nx * a_) for a_, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))], (sgn_ * 0.25 * nx, sgn_ * 0.25 * nz))
        if f is G.UPPER:                                     # round 6: level foot on a saddle on one 3 x 3 post; cheeks bolt through the stringer, tabs to the landing's north beam
            zs, zpt = G.Z_SEAT, G.Z_SEAT - BT
            a0p, a1p, b0p, b1p = G.UP_POST
            gb(ST, a0p, a1p, b0p, b1p, G.BP_T + e, zpt - e)     # round 11: on its base plate
            post_base("upper_stringer_post")
            u0p, u1p = G.SAD_U0, G.SAD_U1
            gh(ST, f, [(u0p, zpt), (u1p, zpt), (u1p, zs - e), (u0p, zs - e)], VC - G.TW / 2 - BT, VC + G.TW / 2 + BT)
            for sg in (-1, 1):
                vt = VC + sg * (G.TW / 2 + e)
                gstrips(ST, f, zs, [p for p in G.CHEEK if p[1] > zs], vt, vt + sg * BT)   # cheek, above the seat (the seat block covers below)
                to_ = G.tab_outline()                            # round 10: full height tab, outer corners rounded, as strips out from the cheek
                fpr(ST, [f.p(u0p + e, vt + sg * (BT + w_), z_) for w_, z_ in to_], f.p(u0p + e, 0, 0), f.p(u0p + BT, 0, 0))
                fbolt(f, u0p + BT, vt + sg * (BT + 1.05), G.TAB_BOLT_Z, "u", 1); fnut(f, u0p - G.LN_W, vt + sg * (BT + 1.05), G.TAB_BOLT_Z, "u", -1)
            for u0_ in (u0p, u1p - BT):                      # legs down the post's south and north faces
                gh(ST, f, [(u0_, zpt - G.SAD_LEG), (u0_ + BT, zpt - G.SAD_LEG), (u0_ + BT, zpt - e), (u0_, zpt - e)], VC - 1.5, VC + 1.5)
            zlb = zpt - 2.0
            fbolt(f, u0p, VC, zlb, "u", -1); fnut(f, u1p, VC, zlb, "u", 1)
            fbolt(f, G.SAD_BOLT[0], VC - G.TW / 2 - BT, G.SAD_BOLT[1], "v", -1); fnut(f, G.SAD_BOLT[0], VC + G.TW / 2 + BT, G.SAD_BOLT[1], "v", 1)
    ur = G.TD - G.GO
    gh(OAK, G.UPPER, [(ur + e, ZP - TT), (ur + G.RT, ZP - TT), (ur + G.RT, ZP + G.RH), (ur + e, ZP + G.RH)], 0.05 + e, G.WN - 0.05 - e)
    # one continuous open side rail, lower flight to the bath 1 wall, every post tucked under it (owner 11/22/2026 round 3)
    if G.CONT_RAIL:
        fr = G.rail_frames()
        for (p0, p1, zt0, zb0), (q0, q1, zt1, zb1) in zip(fr, fr[1:]):
            hexa(ST, [P(*p0, zb0), P(*p1, zb0), P(*p1, zt0), P(*p0, zt0), P(*q0, zb1), P(*q1, zb1), P(*q1, zt1), P(*q0, zt1)])
    else:                                                # straight rails between the posts (owner 11/24/2026)
        for nm_, a0, a1, b0, b1, z0_, z1_, ax in G.straight_rails():
            if G.OAK_TOP and nm_ in ("guard_west_top_rail", "guard_north_top_rail"):
                continue                                 # round 16b: the oak is the balcony guard's top rail
            dp = G.RAIL / math.cos(G.ANG) if z0_ != z1_ else G.RAIL     # plumb depth of a sloped rail
            if ax == "a":
                ends = (((a0, b0), (a0, b1)), ((a1, b0), (a1, b1)))
            else:
                ends = (((a0, b0), (a1, b0)), ((a0, b1), (a1, b1)))
            (p0, p1), (q0, q1) = ends
            if PIPE:                                     # 1 1/4 schedule 40 pipe on the rail's centreline
                c0_ = tuple((x + y) / 2 for x, y in zip(p0, p1)); c1_ = tuple((x + y) / 2 for x, y in zip(q0, q1))
                cyl(ST, (*c0_, z0_ - dp / 2), (*c1_, z1_ - dp / 2), G.PIPE_RAIL[0] / 2)
                continue
            hexa(ST, [P(*p0, z0_ - dp), P(*p1, z0_ - dp), P(*p1, z0_), P(*p0, z0_), P(*q0, z1_ - dp), P(*q1, z1_ - dp), P(*q1, z1_), P(*q0, z1_)])
    # lower flight foot post and the corner newel, each on a base plate with four slab anchors
    fa = G.A_FOOT
    post(fa - 1, fa + 1, XL + e, XL + G.POST, G.RB_T + e)    # round 12: each stands on a one piece bent base (anchors south and east, tabs north and west)
    post(XL + e, XL + G.POST, XL + e, XL + G.POST, G.RB_T + e)

    def rail_post_base(post_):
        (a0_, a1_, b0_, b1_), _ = G.POST_BASES[post_]
        if PIPE:                                         # stock railing flange: plate, socket, 4 anchors
            ac_, bc_ = (a0_ + a1_) / 2, (b0_ + b1_) / 2
            cyl(ST, (ac_, bc_, 0.02), (ac_, bc_, G.PF_T), G.PF_D / 2)
            cyl(ST, (ac_, bc_, G.PF_T), (ac_, bc_, G.PF_H), G.PF_SOCK / 2)
            for k_ in range(4):
                th_ = math.pi / 4 + k_ * math.pi / 2
                nut(ac_ + G.PF_BC / 2 * math.cos(th_), bc_ + G.PF_BC / 2 * math.sin(th_), G.PF_T, "z")
            return
        rb_ = G.rail_post_base(a0_, a1_, b0_, b1_)
        ae_, aw_, bs_, bn_ = a0_ - G.RB_FL, a1_ + G.RB_T, b0_ - G.RB_FL, b1_ + G.RB_T
        gb(ST, ae_, aw_, bs_, b1_, 0.02, G.RB_T)
        gb(ST, ae_, a1_, b1_, bn_, 0.02, G.RB_T)
        for tb_ in rb_["tabs"].values():
            gb(ST, tb_[0], tb_[1], tb_[2], tb_[3], G.RB_T, tb_[5])
        for side_, ax_, (ha_, hb_, hz_), (na_, nb_, nz_) in rb_["bolts"]:
            bolt(ha_, hb_, hz_, ax_, 1); nut(na_, nb_, nz_, ax_, -1)
        for a_, b_ in rb_["anchors"]:
            nut(a_, b_, G.RB_T, "z")
    rail_post_base("foot_post"); rail_post_base("corner_newel")
    for z_ in (ZP - TK + 0.8, ZP - TT - 0.8):                # corner newel lapped onto the landing's west beam
        bolt(XL + G.POST, XL + 1, z_, "a")
        nut(XL - 2, XL + 1, z_, "a", -1)
    # corner landing: oak deck on a 1/8 wall tube frame; the north beam is a 4 x 3 tube laid flat under the stringer's foot
    z0, z1 = ZP - TK, ZP - TT - e
    gb(OAK, 0.03, XL, 0.03, G.LAND_DECK_N, ZP - TT, ZP)
    h = G.LN_W / 2
    for a0, a1, b0, b1 in ((0.05, 2, 0.05, G.LAND_N - e), (2 + e, XL - e, 0.05, 2), (XL - 2, XL - e, 2 + e, G.LAND_N - e), (2 + e, XL - 2 - e, G.B_LN - h, G.B_LN + h - 2 * e), (G.A_LH - 1, G.A_LH + 1, 2 + e, G.B_LN - h - e)):
        gb(ST, a0, a1, b0, b1, z0, z1)
    for b_ in G.LAND_LAGS["LE"]:
        nut(2, b_, z0 + 1.5, "a")
    for a_ in G.LAND_LAGS["LS"]:
        nut(a_, 2, z0 + 1.5, "b")
    # landing posts under both ends of the north beam: anchored base plate, flat splice plates on the outer faces, the north east one lagged to the wall
    for nm, (a0_, a1_, b0_, b1_) in G.LAND_POSTS.items():
        gb(ST, a0_ + e, a1_ - e, b0_ + e, b1_ - e, 0.375, z0 - e)
        pa0 = 0.05 if nm == "ne" else a0_ - 2.0
        gb(ST, pa0, a1_ + 2.0, b0_ - 2.0, b1_ + 2.0, 0.02, 0.375)
        for a_, b_ in (((a1_ + 1.2, b0_ - 1.2), (a1_ + 1.2, b1_ + 1.2)) if nm == "ne" else ((a0_ - 1.2, b0_ - 1.2), (a1_ + 1.2, b1_ + 1.2))):
            nut(a_, b_, 0.375, "z")
        gb(ST, a0_ + (e if nm == "ne" else 0), a1_ + (2.0 if nm == "ne" else 0.0), b1_ + e, b1_ + BT, z0 - 3.0, ZP - TT - e)
        bolt((a0_ + a1_) / 2, b1_ + BT, z0 - 1.5, "b")
        bolt(a1_ + 1.0 if nm == "ne" else a0_ + 1.0, b1_ + BT, G.ZLF, "b")
        if nm == "nw":
            gb(ST, a1_ + e, a1_ + BT, b0_, b1_, z0 - 3.0, ZP - TT - e)
            for z_ in (z0 - 1.5, G.ZLF):
                bolt(a1_ + BT, (b0_ + b1_) / 2, z_, "a")
        else:
            for z_ in (8.0, z0 - 8.0):
                nut(a1_, (b0_ + b1_) / 2, z_, "a")
    # balcony (round 10): deck out to the rail lines, posts at three corners, west posts on corner plates, the north east post is the north
    # knee frame's wall post in one piece and the north brace runs up to the north west post
    z0, z1 = FL_ - TK, FL_ - TT - e
    BN_ = G.BAL_N
    PN = (BN_ - G.POST, BN_)
    for a0, a1, b0, b1 in ((0.03, XL, G.BAL_S, PN[0]), (0.03 if G.LOFT_RAIL else G.POST + e, XL, PN[0], BN_), (XL, XL + G.POST, G.BAL_S + G.POST, PN[0])):   # deck, notched at the posts (round 18: not the NE one)
        gb(OAK, a0, a1, b0, b1, FL_ - TT, FL_ - 0.05)
    for a0, a1, b0, b1 in ((0.05, 2, G.BAL_S + e, PN[0] - e), (2 + e, XL - e, G.BAL_S + e, G.BAL_S + 2),
                           (2 + e, (XL - e) if G.NO_WEST_BEAM else (XL - 2 - e), G.B_BH - 1, G.B_BH + 1),   # round 11b: head arm to the west edge
                           (e if G.LOFT_RAIL else 2 + e, XL - e, BN_ - 2, BN_ - e)) + (() if G.NO_WEST_BEAM else ((XL - 2, XL - e, G.BAL_S + 2 + G.CP_T, BN_ - 2 - G.CP_T),)):
        gb(ST, a0, a1, b0, b1, z0, z1)
    for b_ in G.BAL_LAGS:
        nut(2, b_, z0 + 1.5, "a")
    FC_E = 0.02                                          # keep the two legs' boxes from sharing a face
    for nm_, lw_, le_, (bh_, bn_), (eh_, en_) in G.frame_clips():   # round 11: clip angles hold the west beam's ends and the head arm
        gb(ST, lw_[0], lw_[1], lw_[2], lw_[3], lw_[4], lw_[5])
        gb(ST, le_[0], le_[1] - FC_E, le_[2], le_[3], le_[4], le_[5])
        bolt(*bh_, "a", -1); nut(*bn_, "a", 1)
        sg_ = 1 if eh_[1] < en_[1] else -1
        bolt(*eh_, "b", -sg_); nut(*en_, "b", sg_)
    r2, c_, zb_ = G.POST / math.sqrt(2), G.A_BR, G.KB_BOT

    def gplate(pts, b0, b1):
        pr(ST, [(a, b0, z) for a, z in pts], (0, b1 - b0, 0))
    for nm_, b, sd in G.knee_frames():                   # round 7: each brace closes a triangle with a post down the wall, a gusset at every joint
        hexa(ST, [P(a, bb, z) for bb in (b - 1 + e, b + 1 - 2 * e) for a, z in ((c_ + r2, z0 - e), (c_ - r2, z0 - e), (2.0 + e, zb_ + r2), (2.0 + e, zb_ - r2))])
        pa0, pa1, pz0, pz1 = G.KB_POST
        hexa(ST, [P(a, bb, z) for bb in (b - 1, b + 1) for a, z in ((pa0 + 0.05, G.KB_MITER + 0.05), (pa1, G.KB_MITER + pa1 - pa0), (pa1, pz1 - e), (pa0 + 0.05, pz1 - e))])   # round 10: 45 degree foot
        gb0, gb1 = (b + 1 + e, b + 1 + BT) if sd > 0 else (b - 1 - BT, b - 1 - e)
        fo_, fi_ = (gb1, b - 1) if sd > 0 else (gb0, b + 1)
        for j_ in ("top", "foot", "corner"):
            gplate(G.gusset(j_), gb0, gb1)
            for a_, z_ in G.KG[j_]:
                if not G.NO_WEST_BEAM and j_ == "top" and abs(a_ - (G.A_BR - 1.75)) < 1e-6:
                    continue                             # round 11: the head arm clip's bolt, drawn with the clip
                bolt(a_, fo_, z_, "b", sd); nut(a_, fi_, z_, "b", -sd)
        for z_ in G.KB_LAGS:
            nut(pa1, b, z_, "a")
    b = BN_ - 1                                          # north knee frame: brace from the north east post up to the north west post
    hexa(ST, [P(a, bb, z) for bb in (b - 1 + e, b + 1 - 2 * e) for a, z in ((c_ + r2, z0 - G.CP_T - e), (c_ - r2, z0 - G.CP_T - e), (2.0 + e, G.NK_ZB + r2), (2.0 + e, G.NK_ZB - r2))])   # round 11: same part as the south brace
    for j_ in ("top", "foot"):
        gplate(G.nk_gusset(j_), BN_ + e, BN_ + BT)
        for a_, z_ in G.NKG[j_]:
            bolt(a_, BN_ + BT, z_, "b", 1); nut(a_, b - 1, z_, "b", -1)
    for z_ in G.NK_LAGS:
        nut(G.POST, b, z_, "a")
    zl_ = z0 - G.CP_DROP                                 # the corner posts
    post(XL + e, XL + G.POST, G.BAL_S, G.BAL_S + G.POST, zl_)
    post(XL + e, XL + G.POST, PN[0] + e, PN[1], zl_)
    m_ = G.NK_MITER
    if G.LOFT_RAIL:                                      # round 18: square tube up to the north arm, a flat bar strap on the north faces
        hexa(ST, [P(a, bb, z) for bb in (PN[0] + e, PN[1]) for a, z in ((0.05, m_ + 0.05), (G.POST, m_ + G.POST), (G.POST, z0 - e), (0.05, z0 - e))])
        sa0_, sa1_, sz0_, sz1_ = G.NE_STRAP
        gb(ST, sa0_ + 0.05, sa1_, BN_ + e, BN_ + G.NE_STRAP_T, sz0_, sz1_)
        for a_, z_ in G.NE_STRAP_BOLTS:
            bolt(a_, BN_ + G.NE_STRAP_T, z_, "b", 1); nut(a_, PN[0], z_, "b", -1)
    elif PIPE:
        cyl(ST, (G.POST / 2, (PN[0] + PN[1]) / 2, m_ + G.POST / 2), (G.POST / 2, (PN[0] + PN[1]) / 2, FL_ - G.TTD - e if G.LOFT_RAIL else G.G_TOP - G.CAP_T - G.OT_CLIP[1] if G.OAK_TOP else G.G_TOP - G.RAIL / 2), G.PIPE_POST[0] / 2)
    else:
        hexa(ST, [P(a, bb, z) for bb in (PN[0] + e, PN[1]) for a, z in ((0.05, m_ + 0.05), (G.POST, m_ + G.POST), (G.POST, G.G_TOP - G.RAIL - e), (0.05, G.G_TOP - G.RAIL - e))])
    for nm_, sg in (("sw", -1), ("nw", 1)):              # corner plates on the west posts' inside faces, flange under the end beam
        out_, (fa0, fa1, fw), pbolts, fbolts = G.corner_plate(sg)
        b0_, b1_ = (G.BAL_S + 2 + e, G.BAL_S + 2 + G.CP_T) if sg < 0 else (BN_ - 2 - G.CP_T, BN_ - 2 - e)
        gplate(out_, b0_, b1_)
        bf0, bf1 = (b0_ - fw + G.CP_T, b0_) if sg < 0 else (b1_, b1_ + fw - G.CP_T)
        gb(ST, fa0, fa1, bf0, bf1, z0 - G.CP_T, z0 - e)
        bm_ = G.BAL_S + 1 if sg < 0 else BN_ - 1
        for a_ in fbolts:
            bolt(a_, bm_, z0 - G.CP_T, "z", -1)
        po_, pi_ = (G.BAL_S, b1_) if sg < 0 else (BN_ + BT, b0_)
        for a_, z_ in pbolts:
            bolt(a_, po_, z_, "b", sg); nut(a_, pi_, z_, "b", -sg)
    ra, rb = (XL + 0.25, XL + 0.25 + G.RAIL), (G.GP_B - G.RAIL / 2, G.GP_B + G.RAIL / 2)
    zr = FL_ + 3.6                                       # bottom rails; the top rails are the continuous rail
    if PIPE:
        cyl(ST, (sum(ra) / 2, G.BAL_S + G.POST, zr + G.RAIL / 2), (sum(ra) / 2, PN[0], zr + G.RAIL / 2), G.PIPE_RAIL[0] / 2)
        cyl(ST, (G.LR_A if G.LOFT_RAIL else G.POST, sum(rb) / 2, zr + G.RAIL / 2), (XL, sum(rb) / 2, zr + G.RAIL / 2), G.PIPE_RAIL[0] / 2)
    else:
        gb(ST, ra[0], ra[1], G.BAL_S + G.POST + e, PN[0] - e, zr, zr + G.RAIL - e)
        gb(ST, G.POST + e, XL - e, rb[0], rb[1], zr, zr + G.RAIL - e)
    pz = (FL_ + 3.6 + G.RAIL, G.G_TOP - G.CAP_T + G.OT_PK if G.OAK_TOP else G.G_TOP - G.RAIL - e)   # round 16b: up into the oak
    span = (G.BAL_S + G.POST, PN[0])
    n_w = math.ceil((span[1] - span[0]) / 4.4)
    for i in range(1, n_w):
        b = span[0] + i * (span[1] - span[0]) / n_w
        cyl(ST, (G.PC, b, pz[0]), (G.PC, b, pz[1]), G.PICKET / 2)
    na0 = G.LR_A + G.POST / 2 if G.LOFT_RAIL else G.POST    # round 17: the north rail runs on to the loft corner post
    n_n = math.ceil((XL - na0) / 4.4)
    for i in range(1, n_n):
        a = na0 + i * (XL - na0) / n_n
        cyl(ST, (a, G.GP_B, pz[0]), (a, G.GP_B, pz[1]), G.PICKET / 2)
    LR = G.loft_rail()                                   # round 17: the loft railing, the same parts as the balcony guard
    if PIPE:
        for nm_, a_, b_ in LR["posts"]:
            cyl(ST, (a_, b_, FL_ + G.PF_T), (a_, b_, G.G_TOP - G.CAP_T - G.FF_T), G.PIPE_POST[0] / 2)
            cyl(ST, (a_, b_, FL_ + e), (a_, b_, FL_ + G.PF_T), G.PF_D / 2)
            cyl(ST, (a_, b_, FL_ + G.PF_T), (a_, b_, FL_ + G.PF_H), G.PF_SOCK / 2)
        for nm_, a0_, a1_, b0_, b1_, z0_, z1_, ax_ in LR["rails"]:
            cyl(ST, ((a0_ + a1_) / 2, b0_, z0_ - G.RAIL / 2), ((a0_ + a1_) / 2, b1_, z0_ - G.RAIL / 2), G.PIPE_RAIL[0] / 2)
        for a_, b_, z0_, z1_ in LR["pickets"]:
            cyl(ST, (a_, b_, z0_), (a_, b_, z1_), G.PICKET / 2)
    if PIPE:                                             # kit fittings: a collar on the post at every rail joint
        for nm_, R_, P1_, P2_, t_, side_, plane_, pat_ in G.rail_straps():
            if G.OAK_TOP and nm_.startswith("guard_top_"):
                continue
            pc_ = min(((x, y) for x, y in ((G.A_FOOT, XL + G.POST / 2), (XL + G.POST / 2, XL + G.POST / 2), (XL + G.POST / 2, G.BAL_S + G.POST / 2),
                                           (XL + G.POST / 2, (PN[0] + PN[1]) / 2)) + (() if G.LOFT_RAIL else ((G.POST / 2, (PN[0] + PN[1]) / 2),)) + tuple((a_, b_) for _, a_, b_ in LR["posts"])),
                      key=lambda q: math.hypot(q[0] - P1_[0], q[1] - P1_[1]))
            cyl(ST, (*pc_, R_[2] - G.PC_H / 2), (*pc_, R_[2] + G.PC_H / 2), G.PS_D / 2)
        for nm_, quad_, z0_, z1_, _g, _s in G.rail_caps():    # round 16: white oak cap on the balcony guard's level top rails
            hexa(OAK, [P(a_, b_, z0_) for a_, b_ in quad_] + [P(a_, b_, z1_) for a_, b_ in quad_])
        if G.OAK_TOP:                                    # round 16b: floor flanges (rim drawn inside the oak's width) and the north east clip
            zo_ = G.G_TOP - G.CAP_T
            for pn_, a_, b_, k_ in G.oak_top_mounts():
                if k_ == "flange":
                    cyl(ST, (a_, b_, zo_ - G.FF_T), (a_, b_, zo_ - e), G.CAP_W / 2 - e)
                    cyl(ST, (a_, b_, zo_ - G.FF_H), (a_, b_, zo_ - G.FF_T), G.FF_HUB / 2)
                else:
                    lg_, t_, ln_ = G.OT_CLIP
                    bs_ = b_ - G.PIPE_POST[0] / 2
                    gb(ST, a_ - ln_ / 2, a_ + ln_ / 2, bs_ - t_, bs_ - t_ + lg_, zo_ - t_, zo_ - e)
                    gb(ST, a_ - ln_ / 2, a_ + ln_ / 2, bs_ - t_, bs_ - e, zo_ - lg_, zo_ - t_)
        for gnm_, (g0_, g1_), pks_ in G.stair_guards():  # round 16: stair guards, bottom rail and plumb pickets up to the handrail
            cyl(ST, g0_, g1_, G.PIPE_RAIL[0] / 2)
            for g_ in (g0_, g1_):
                cyl(ST, (g_[0], g_[1], g_[2] - G.PC_H / 2), (g_[0], g_[1], g_[2] + G.PC_H / 2), G.PS_D / 2)
            for pa_, pb_, z0_, z1_ in pks_:
                cyl(ST, (pa_, pb_, z0_), (pa_, pb_, z1_), G.PICKET / 2)
    elif not G.CONT_RAIL:                                # round 11b: rail straps (1/4 in) with a spacer and three 1/4-20 bolts each
        for nm_, R_, P1_, P2_, t_, side_, plane_, pat_ in G.rail_straps():
            ax_, i_ = side_[0], (0 if side_[0] == "a" else 1)
            q_ = G.strap_outline(R_, P2_, t_, side_, plane_)
            q2_ = [tuple(c + (G.ST_T if j == i_ else 0.0) for j, c in enumerate(p_)) for p_ in q_]
            hexa(ST, [P(*p_) for p_ in q_] + [P(*p_) for p_ in q2_])
            for Q_ in (R_, P1_, P2_):
                hd_ = list(Q_); hd_[i_] = plane_ + G.ST_T
                bolt(*hd_, ax_, 1, d=0.5, h=0.15)


def ledge_stair(xe, YW):
    """The straight stair along the living room north wall and its loft level corner ledge: draws every part and bolt that
    tools/ladder_drawings/ledge_geom.py lists (check_ledge.py tests the same list)."""
    sys.path.insert(0, os.path.join(HERE, "..", "tools", "ladder_drawings"))
    import ledge_geom as G
    P = lambda q: (xe + (q[0] - G.UW) / 12, YW + q[1] / 12, q[2] / 12)

    def rod(mat, p0, p1, r, n, smooth):
        prism(mat, [P(q) for q in G.ring3(p0, p1, r, n)], tuple((b - a) / 12 for a, b in zip(p0, p1)), smooth)
    parts, bolts = G.build()
    for p_ in parts:
        for s_ in p_["solids"]:
            if s_[0] == "prism":
                prism(p_["mat"], [P(q) for q in s_[1]], tuple(c / 12 for c in s_[2]), s_[3])
            else:
                rod(p_["mat"], s_[1], s_[2], s_[3], min(48, max(16, round(2 * math.pi * s_[3] / 0.2))), True)
    for b_ in bolts:
        for p0, p1, r_, n in G.bolt_ends(b_):
            rod(G.ZN, p0, p1, r_, n, n > 6)
    return G


def _ladder_options():
    global RAIL_SPAN, LADDER_CLIMBS
    W = ly1 - ly0
    WALLX = WALL
    LAD_INFO = dict(
        pullout=("Ships ladder with pull out bottom steps", "Fixed ladder starts at the door jamb; the bottom three steps are a unit on slides that pulls out 13 in to climb and pushes back under the ladder."),
        flip=("Ships ladder with a flip up foot", "Fixed ladder starts at the door jamb; the bottom three treads hinge up and rest on the ladder."),
        lturn=("Ships ladder with a quarter turn landing", "Nine risers climb south beside the door to a landing, four more turn east to the loft."),
        side=("Ships ladder along the east wall", "Climbs north along the bath 1 wall to a balcony landing at loft level in the north east corner."),
        corner=("Narrow ships ladder with a corner landing", "Five risers east along the south wall to a landing in the corner, eight more north along the bath 1 wall to a balcony at loft level. 20 in clear between the rails."),
    winder=("Narrow ships ladder with winder steps in the corner", "Four treads east along the south wall, three wedge treads turn the corner, then straight north along the bath 1 wall to a balcony at loft level. No landing below the loft."),
    north=("Straight stair along the living room north wall", "MOCKUP (owner 12/21/2026): a normal stair, Ohio limits (8 1/4 in risers, 9 in treads), climbing east along the north wall from near the hall pocket door to the loft's north west corner."),
    north_turn=("Stair along the north wall with a corner landing", "MOCKUP (owner 12/21/2026): a normal stair east along the north wall to a landing in the north east corner, then a short flight south along the bath 1 wall to a balcony at loft level, where the roof is high enough."),
    north_mono=("Center stringer stair along the north wall with a corner landing", "MOCKUP round 2 (owner 12/21/2026): one square steel tube under the middle of the treads like the ships ladder, east along the north wall to a cantilevered landing in the north east corner, then south along the bath 1 wall to a balcony at loft level."),
    north_ledge=("Stair along the living room north wall to a corner ledge", "The owner's pick 12/21/2026: one straight run on a center steel tube, from near the hall pocket door up to a small ledge at loft level in the north east corner. Built like the ships ladder: bolted, no welding."),
    alt=("Alternating tread stair, 68 degrees", "Paddle treads, one foot per tread. Steeper than R311.7.12 allows for a ships ladder."))
    r_lad = rec("loft.ladder", "stair", LAD_INFO[DESIGN][0], "interior", room="Loft", info=dict(model=LAD_INFO[DESIGN][0], notes=[LAD_INFO[DESIGN][1], "MOCKUP option, 11/21/2026."]))

    if DESIGN in ("pullout", "flip"):
        T = lad_T(lx0, ly0, (1, 0))
        u_c = DOOR_X + 0.03 - lx0                                # plumb cut of the fixed ladder, at the door jamb
        nlow = int(u_c / GO) + 1                                 # treads whose nosing is west of the cut
        zn_ = lambda u: RI + u * SL
        fx = flight(T, 0.0, NR, RI, GO, TD, W, treads=range(nlow + 1, NR), u_lo=u_c, leg=True,
                    rail=(u_c, (NR - 1) * GO), posts=((2 * u_c + 0.25) if DESIGN == "flip" else (u_c + 0.05), (NR - 1) * GO - 0.05))
        if DESIGN == "pullout":
            S = (u_c + 0.04) if STOW else 0.0
            Rm = (lambda u, v, z: (u + S, v, z)) if S else None
            ub = (nlow - 1) * GO + TD
            body = paint("#7C8468")
            for k in range(1, nlow + 1):
                lbx(body, T, (k - 1) * GO + 0.03, ub, SW + 0.03, W - SW - 0.03, (k - 1) * RI if k > 1 else 0.02, k * RI - 0.12, Rm)
            flight(T, 0.0, NR, RI, GO, TD, W, treads=range(1, nlow + 1), stringers=False, top_nosing=False, R=Rm,
                   rail=(0.0, u_c), posts=(0.02,), rail_v=(SW + 0.09, W - SW - 0.09), tread_v=(SW + 0.03, W - SW - 0.03))
        else:
            Rm = rot_uz(u_c, zn_(u_c) + 0.1, 178) if STOW else None
            flight(T, 0.0, NR, RI, GO, TD, W, treads=range(1, nlow + 1), u_hi=u_c - 0.01, top_nosing=False, R=Rm, rail=False)
            Rr = rot_uz(u_c, zn_(u_c) + HR, 178) if STOW else None
            flight(T, 0.0, NR, RI, GO, TD, W, treads=(), stringers=False, top_nosing=False, R=Rr, rail=(0.0, u_c - 0.01), posts=() if STOW else (0.05,))
    elif DESIGN == "lturn":
        n_up = 4
        n_lo = NR - n_up
        zp = n_lo * RI
        ox_u = lx1 - ((n_up - 1) * GO + (TD - GO))               # first riser of the upper flight = east edge of the landing
        xp0 = DOOR_X + 0.04
        flight(lad_T(ox_u, ly0, (1, 0)), zp, n_up, RI, GO, TD, W)
        ul = (n_lo - 1) * GO + (TD - GO)
        flight(lad_T(xp0 + W, ly0 - ul, (0, 1)), 0.0, n_lo, RI, GO, TD, W)
        box("White Oak", xp0, ox_u + 0.02, ly0 - 0.005, ly1, zp - 0.45, zp)   # landing
        for px_, py_ in ((xp0, ly0), (xp0, ly1 - 0.29), (ox_u - 0.27, ly0), (ox_u - 0.27, ly1 - 0.29)):
            box("White Oak", px_, px_ + 0.29, py_, py_ + 0.29, 0.0, zp - 0.45)
        guard(xp0 + 0.02, xp0 + 0.1, ly0 + 0.1, ly1 - 0.02, zp)
        guard(xp0 + W + 0.05, ox_u + 0.0, ly0 + 0.02, ly0 + 0.1, zp)
    elif DESIGN == "side":
        ox = WALLX - W - 0.1
        yp0 = 22.93
        yp1 = yp0 + W                                            # landing: a balcony at loft level in the north east corner
        ue = (NR - 1) * GO + (TD - GO)
        flight(lad_T(ox, yp1 + ue, (0, -1)), 0.0, NR, RI, GO, TD, W)
        box("White Oak", ox, EDGE_X - 0.002, yp0, yp1 + 0.005, FL - 0.5, FL)
        guard(ox + 0.02, ox + 0.1, yp0 + 0.05, yp1 - 0.1, FL)
        for yb_ in (yp0 + 0.3, yp1 - 0.2):                       # steel knee braces off the bath 1 wall
            hexa("Black Metal", [(ox + 0.2, yb_, FL - 0.62), (ox + 0.45, yb_, FL - 0.5), (EDGE_X, yb_, FL - 2.6), (EDGE_X, yb_, FL - 2.9),
                                 (ox + 0.2, yb_ + 0.12, FL - 0.62), (ox + 0.45, yb_ + 0.12, FL - 0.5), (EDGE_X, yb_ + 0.12, FL - 2.6), (EDGE_X, yb_ + 0.12, FL - 2.9)])
        RAIL_SPAN = (yp1 + 0.06, LY1 - 0.1)
    elif DESIGN == "corner":
        n_lo = int(LOFT.get("ladder_lower_risers", 5))           # risers up to the corner landing (owner 11/21/2026 mockup: 4, three treads before the landing)
        wn = LOFT.get("ladder_width_in", 24.0) / 12              # 24 in overall = 20 3/8 in clear between 1 13/16 in stringers (20 in min, R311.7.12). With 4 lower risers the foot stays put and the 5 in saved widens the ladder to 29 in
        zp = n_lo * RI
        gap = LOFT.get("ladder_wall_gap_in", 1.2) / 12           # upper flight's stringer to the bath 1 wall
        mono = LOFT.get("ladder_stringer", "") == "mono"         # one centre tube stringer, 4 in riser lips, no landing nosings (owner 11/22/2026): drawn by mono_ladder() from tools/ladder_drawings/ladder_geom.py
        nose = LOFT.get("ladder_landing_nosing_in", (TD - GO) * 12) / 12     # oak nosing past each platform's edge; 0 = the platform edge is the top nosing
        tube = mono or LOFT.get("ladder_stringer", "") == "tube"  # stock rectangular tube stringers under the treads, laser cut brackets (owner 11/21/2026)
        steel = tube or LOFT.get("ladder_stringer_in", 1.8) < 1.0    # steel stringers (black) instead of white oak
        wall_under = LOFT.get("ladder_wall_stringer_under", False)   # wall side stringer under the treads (tried 11/21/2026: no seat for the overlapping treads, dropped)
        under = wall_under or steel                              # tight to both walls, wall side rails on brackets 1 1/2 in off the walls
        car = "tube" if tube else "under" if wall_under else "side" if steel else False   # steel default: both plates beside the treads, treads on bolt on angle clips
        sy1 = YC - gap if under else ly1                         # the lower flight also tucks against the clerestory wall
        XL = WALLX - wn - gap                                    # west edge of both landings and of the upper flight
        ul = (n_lo - 1) * GO + nose
        assert XL - ul >= DOOR_X, "corner ladder still crosses the door"
        smat = "Black Metal" if steel else "White Oak"
        RC = (1.5 + RW * 12 / 2) / 12                            # wall to rail centre for a bracket rail (R311.7.8.4: 1 1/2 in clear)

        def wall_rail(T, z0, nr, w, wall_v, u_end):
            """handrail on wall brackets for the wall side of a flight; wall_v = the wall face in the flight's v"""
            flight(T, z0, nr, RI, GO, TD, w, treads=(), stringers=False, top_nosing=False, rail_v=(wall_v - RC,), posts=())
            zr = lambda u: z0 + RI + u * RI / GO + HR - 0.13
            for ub in (0.3, (u_end - (TD - GO)) / 2, u_end - (TD - GO) - 0.3):
                lbx("Black Metal", T, ub - 0.03, ub + 0.03, wall_v - RC, wall_v, zr(ub) - 0.1, zr(ub) - 0.04)
        wl = YC - (sy1 - wn)                                     # clerestory wall face in the lower flight's v
        orv = -0.25 / 12 if mono else 0.03125 if tube else SW    # open side rail's inner face, in from the open edge (mono: on posts outside it)
        if not mono:
          flight(lad_T(XL - ul, sy1 - wn, (1, 0)), 0.0, n_lo, RI, GO, TD, wn, smat=smat, rail_v=(orv - RW / 2,) if under else None, carriage=car, tuck=LOFT.get("ladder_tube_in", [2.0, 3.0])[1] / 12 + 0.12 if tube else 0.4)
        wall_rails = under and LOFT.get("ladder_wall_rail", True)    # The owner 11/22/2026 round 3: hidden for now (code wants them, see config.toml)
        if wall_rails:
            wall_rail(lad_T(XL - ul, sy1 - wn, (1, 0)), 0.0, n_lo, wn, wl, (n_lo - 1) * GO + TD - GO)
        yl0 = sy1 - wn - 0.1
        yln = yl0 - (0.667 if tube else 0.0)                     # tube: the landing runs 8 in further north, under the upper flight's first tread, so the upper tubes' feet stand on it
        tk = (0.12 + LOFT.get("ladder_tube_in", [2.0, 3.0])[1] / 12) if tube else None   # tube: both platforms are a 1 7/16 in oak deck on a 2 x 3 tube frame (11/22/2026 structure design)
        lt, bt = (tk, tk) if tube else (0.4, 0.5)
        pxo = 0.5625 if tube else 0.0                            # tube: west posts 6 3/4 in in from the edge, behind the lower tubes' heads tucked under the landing
        if not mono:
            box("White Oak", XL, EDGE_X - 0.002, yln, min(sy1 + 0.12, YC - 0.002), zp - lt, zp)
            box("White Oak", XL + pxo, XL + pxo + 0.29, yl0, yl0 + 0.29, 0.0, zp - lt)
            box("White Oak", XL + pxo, XL + pxo + 0.29, sy1 - 0.2, min(sy1 + 0.09, YC - 0.002), 0.0, zp - lt)
        n_up = NR - n_lo
        uu = (n_up - 1) * GO + nose
        go_u, td_u = GO, TD
        if os.environ.get("LADDER_STRETCH") or LOFT.get("ladder_stretch"):   # upper flight runs to a balcony at the north end of the loft
            uu = yl0 - (22.93 + wn + 0.1)
            go_u = (uu - (TD - GO)) / (n_up - 1)
            td_u = go_u + 0.1
            print("stretched upper flight: going", round(go_u * 12, 2), "in, slope", round(math.degrees(math.atan(RI / go_u)), 1), "deg")
        if not mono:
            flight(lad_T(XL, yl0, (0, -1)), zp, n_up, RI, go_u, td_u, wn, smat=smat, rail_v=(orv - RW / 2,) if under else None, carriage=car, tuck=bt)
        if wall_rails:
            wall_rail(lad_T(XL, yl0, (0, -1)), zp, n_up, wn, EDGE_X - XL, (n_up - 1) * GO + TD - GO)
        yt1 = yl0 - uu
        yt0 = yt1 - wn - 0.1
        if mono:
            mono_ladder(WALLX, YC)
        else:
            box("White Oak", XL, EDGE_X - 0.002, yt0, yt1 + 0.005, FL - bt, FL)
            guard(XL + 0.02, XL + 0.1, yt0 + 0.05, yt1 - 0.1, FL)
            if yt0 > 23.2:
                guard(XL + 0.1, EDGE_X - 0.05, yt0 + 0.02, yt0 + 0.1, FL)
        zb_ = FL - bt + 0.5
        for yb_ in (() if mono else (yt0 + 0.2, yt1 - 0.2)):
            hexa("Black Metal", [(XL + 0.2, yb_, zb_ - 0.62), (XL + 0.45, yb_, zb_ - 0.5), (EDGE_X, yb_, zb_ - 2.2), (EDGE_X, yb_, zb_ - 2.5),
                                 (XL + 0.2, yb_ + 0.12, zb_ - 0.62), (XL + 0.45, yb_ + 0.12, zb_ - 0.5), (EDGE_X, yb_ + 0.12, zb_ - 2.2), (EDGE_X, yb_ + 0.12, zb_ - 2.5)])
        RAIL_SPAN = [] if (mono and LOFT.get("ladder_loft_rail", "") == "match") else [(LY0 + 0.1, yt0 - 0.05), (yt1 + 0.06, LY1 - 0.1)]   # round 17: mono_ladder draws the loft railing
        LADDER_CLIMBS = [dict(id="loft.ladder", rect=[rnd(XL - ul), rnd(sy1 - wn), rnd(XL), rnd(sy1)], axis="x", z0=0.0, z1=rnd(zp)),
                         dict(id="loft.ladder", rect=[rnd(XL), rnd(yt1), rnd(XL + wn), rnd(yl0)], axis="y", rev=True, z0=rnd(zp), z1=FL, pad=0.7)]
        r_lad["info"]["specs"] = [["Risers", f"{NR} at {ftin(RI)}: {n_lo} east along the south wall, {n_up} north along the bath 1 wall"],
                                  ["Treads", f"{ftin(td_u)} deep, {ftin(go_u)} nosing to nosing"], ["Angle", f"{math.degrees(math.atan(RI / go_u)):.0f}\u00b0"],
                                  ["Clear width", (f"{ftin(wn + gap - RC - RW / 2 - orv)} between the rails, {ftin(wn - (0 if tube else SW * (1 if wall_under else 2)))} treads (20 in min at and below the rails)" if under else ftin(wn - 2 * SW) + " between the stringers and rails (20 in min)")], ["Overall width", ftin(wn)],
                                  ["Corner landing", f"{ftin(zp)} up"], ["Top landing", f"{ftin(wn + 0.1)} balcony at loft level, {ftin(LY1 - yt1)} from the south wall"],
                                  ["Foot", f"{ftin(XL - ul - DOOR_X)} east of the living room opening's jamb"], ["Handrails", f"both sides, {ftin(HR)} above the nosings"]]
        r_lad["info"]["notes"] = ["The owner's pick 11/21/2026: the straight to code ladder stood 13 in past the living room opening.",
                                  "Code limits (IRC R311.7.12, Residential Code of Ohio): riser 9 1/2 in max, going 5 in min, going + nosing 8 1/2 in min, 20 in clear at and below the handrails, handrails both sides 30 to 34 in. A ships ladder may serve a loft of 200 sq ft or less (this one is 134).",
                                  "The code section says nothing about landings; both are sized to the ladder width. The balcony needs brackets off the bath 1 wall: builder to confirm."]
        print("corner ladder: foot x", round(XL - ul, 3), "landing", round(zp * 12, 1), "in up; top landing y", round(yt0, 2), round(yt1, 2), "XL", round(XL, 2))
    elif DESIGN == "winder":
        wn = 2.0
        n_lo, n_w = 5, 3                                         # risers to the first wedge tread, wedge treads in the corner
        XL = WALLX - wn - 0.1
        yl0, ys, xe = ly1 - wn - 0.1, ly1, WALLX - 0.1
        flight(lad_T(XL - (n_lo - 1) * GO, ly1 - wn, (1, 0)), 0.0, n_lo, RI, GO, TD, wn, top_nosing=False, top_td=0.0)
        assert XL - (n_lo - 1) * GO >= DOOR_X
        t30 = math.tan(math.radians(30))
        fans = [[(XL, yl0), (XL - 0.25, ys), (XL + (ys - yl0) * t30, ys), (XL, yl0)],
                [(XL, yl0), (XL + (ys - yl0) * t30 - 0.2, ys), (xe, ys), (xe, yl0 + (xe - XL) * t30)],
                [(XL, yl0), (xe, yl0 + (xe - XL) * t30 + 0.2), (xe, yl0 - 0.02), (XL, yl0)]]
        for i_, poly in enumerate(fans):
            zt_ = (n_lo + i_) * RI
            hexa("White Oak", [(x_, y_, zt_ - 0.12) for x_, y_ in poly] + [(x_, y_, zt_) for x_, y_ in poly])
        n_up = NR - n_lo - n_w + 1
        zu = (n_lo + n_w - 1) * RI
        box("White Oak", XL - 0.12, XL + 0.12, yl0 - 0.12, yl0 + 0.12, 0.0, zu + RI + HR)     # newel the wedges hang on
        flight(lad_T(XL, yl0, (0, -1)), zu, n_up, RI, GO, TD, wn, u_lo=0.0)
        yt1 = yl0 - ((n_up - 1) * GO + (TD - GO))
        yt0 = yt1 - wn - 0.1
        box("White Oak", XL, EDGE_X - 0.002, yt0, yt1 + 0.005, FL - 0.5, FL)
        guard(XL + 0.02, XL + 0.1, yt0 + 0.05, yt1 - 0.1, FL)
        guard(XL + 0.1, EDGE_X - 0.05, yt0 + 0.02, yt0 + 0.1, FL)
        for yb_ in (yt0 + 0.2, yt1 - 0.2):
            hexa("Black Metal", [(XL + 0.2, yb_, FL - 0.62), (XL + 0.45, yb_, FL - 0.5), (EDGE_X, yb_, FL - 2.2), (EDGE_X, yb_, FL - 2.5),
                                 (XL + 0.2, yb_ + 0.12, FL - 0.62), (XL + 0.45, yb_ + 0.12, FL - 0.5), (EDGE_X, yb_ + 0.12, FL - 2.2), (EDGE_X, yb_ + 0.12, FL - 2.5)])
        RAIL_SPAN = [(LY0 + 0.1, yt0 - 0.05), (yt1 + 0.06, LY1 - 0.1)]
        print("winder ladder: foot x", round(XL - (n_lo - 1) * GO, 3), "top landing y", round(yt0, 2), round(yt1, 2), "upper risers", n_up, "upper start", round(zu * 12, 1))
    elif DESIGN in ("north", "north_turn"):
        # Owner 12/21/2026: what would a normal rise and run stair along the living room north wall look like, climbing toward the hall
        # pocket door, with an L couch wrapping under its high end? Ohio's residential code keeps 8 1/4 in risers and 9 in treads (the
        # IRC's 7 3/4 / 10 would run 2 ft longer and put the foot at the pocket door). 36 in clear width, closed oak risers (4 in sphere),
        # 3/8 in black steel plate stringers, the handrail on the open side's guard. MOCKUP only.
        nrn = int(LOFT.get("north_risers", 15))
        ri = FL / nrn
        gon = LOFT.get("north_going_in", 9.0) / 12
        nos = 1.0 / 12                                            # tread nosing past the riser below
        wn = LOFT.get("north_width_in", 37.5) / 12                # overall: 36 3/4 in treads between the plates
        YN = 22.866 + 0.04                                        # north wall drywall face, plus a hair
        turn = DESIGN == "north_turn"
        n_lo = int(LOFT.get("north_lower_risers", 11)) if turn else nrn
        XL = EDGE_X - wn if turn else EDGE_X                      # riser face of the lower flight's top (the landing edge, or the loft edge)
        ox = XL - (n_lo - 1) * gon - nos                          # first nosing
        PK = 0.5 / 12

        def risers(T, z0, nr, u_top):
            """closed 3/4 in oak riser under each nosing, nos behind it"""
            for k in range(1, nr + 1):
                uk = (k - 1) * gon + nos
                lbx("White Oak", T, uk, uk + 0.0625, SW + 0.005, wn - SW - 0.005, z0 + (k - 1) * ri, z0 + k * ri - 0.12)

        def pickets(T, f, u0, u1, v):
            n_ = max(2, int((u1 - u0) / 0.33))
            for i_ in range(1, n_):
                u_ = u0 + (u1 - u0) * i_ / n_
                lbx("Black Metal", T, u_ - PK / 2, u_ + PK / 2, v - PK / 2, v + PK / 2, f["zt"](u_), f["zn"](u_) + HR - 0.13)

        # lower flight (the whole stair when straight), east along the north wall
        T1 = lad_T(ox, YN, (1, 0))
        f1 = flight(T1, 0.0, n_lo, ri, gon, gon + nos, wn, smat="Black Metal", top_nosing=not turn, top_td=nos + 0.01, rail_v=(wn - SW / 2,), sdepth=1.0)
        risers(T1, 0.0, n_lo, None)
        pickets(T1, f1, 0.0, (n_lo - 1) * gon, wn - SW / 2)
        info = [["Risers", f"{nrn} at {ftin(ri)} (Ohio max 8 1/4 in)"], ["Treads", f"{ftin(gon)} going plus a 1 in nosing (Ohio min 9 in)"],
                ["Angle", f"{math.degrees(math.atan(ri / gon)):.0f}\u00b0"], ["Width", f"{ftin(wn)} overall, {ftin(wn - 2 * SW)} treads, 36 in min"],
                ["Foot", f"first nosing {ftin(ox - 16.664)} from the hall wall (pocket door)"]]
        if not turn:
            RAIL_SPAN = [(YN + wn + 0.05, LY1 - 0.1)]
            LADDER_CLIMBS = [dict(id="loft.ladder", rect=[rnd(ox), rnd(YN), rnd(EDGE_X), rnd(YN + wn)], axis="x", z0=0.0, z1=FL)]
            hd = [north_roof_z(y_) - FL for y_ in (YN, YN + wn)]
            info.append(["Headroom at the top", f"{ftin(hd[0])} at the wall to {ftin(hd[1])} at the open side (code 6' 8\")"])
        else:
            zp = n_lo * ri
            n_up = nrn - n_lo
            # corner landing at zp, hung on ledgers off the north and bath 1 walls (free corner: engineer to size, or a post)
            box("White Oak", XL - nos, EDGE_X - 0.002, YN, YN + wn, zp - 0.12, zp)
            box("Black Metal", XL - nos + 0.05, XL + 0.25, YN, YN + wn, zp - 0.62, zp - 0.12)          # west beam
            box("Black Metal", XL, EDGE_X - 0.002, YN + wn - 0.25, YN + wn, zp - 0.62, zp - 0.12)       # south beam
            box("Black Metal", XL - nos - 0.06, XL - nos + 0.06, YN + wn - 0.12, YN + wn, zp - 0.62, zp + HR)   # corner newel (stops at the landing)
            # upper flight, south along the bath 1 wall: local v runs west from the wall
            yo = YN + wn - nos
            T2 = lad_T(EDGE_X - 0.04, yo, (0, 1))
            f2 = flight(T2, zp, n_up, ri, gon, gon + nos, wn, smat="Black Metal", top_nosing=False, rail_v=(wn - SW / 2,), sdepth=1.0)
            risers(T2, zp, n_up, None)
            pickets(T2, f2, 0.0, (n_up - 1) * gon, wn - SW / 2)
            yb0 = yo + (n_up - 1) * gon + nos
            yb1 = yb0 + LOFT.get("north_balcony_in", 37.0) / 12
            box("White Oak", XL - nos, EDGE_X - 0.002, yb0 - nos, yb1, FL - 0.12, FL)
            box("Black Metal", XL, XL + 0.25, yb0, yb1, FL - 0.62, FL - 0.12)
            box("Black Metal", XL, EDGE_X - 0.002, yb1 - 0.25, yb1, FL - 0.62, FL - 0.12)
            guard(XL - nos, XL - nos + 0.08, yb0, yb1, FL)
            guard(XL - nos, EDGE_X - 0.05, yb1 - 0.08, yb1, FL)
            for yb_ in (yb0 + 0.3, yb1 - 0.3):                   # knee brackets to the bath 1 wall
                hexa("Black Metal", [(XL + 0.2, yb_, FL - 0.74), (XL + 0.45, yb_, FL - 0.62), (EDGE_X, yb_, FL - 2.3), (EDGE_X, yb_, FL - 2.6),
                                     (XL + 0.2, yb_ + 0.12, FL - 0.74), (XL + 0.45, yb_ + 0.12, FL - 0.62), (EDGE_X, yb_ + 0.12, FL - 2.3), (EDGE_X, yb_ + 0.12, FL - 2.6)])
            RAIL_SPAN = [(LY0 + 0.1, yb0 - 0.05), (yb1 + 0.06, LY1 - 0.1)]
            LADDER_CLIMBS = [dict(id="loft.ladder", rect=[rnd(ox), rnd(YN), rnd(XL), rnd(YN + wn)], axis="x", z0=0.0, z1=rnd(zp)),
                             dict(id="loft.ladder", rect=[rnd(XL), rnd(YN + wn), rnd(EDGE_X), rnd(yb0)], axis="y", z0=rnd(zp), z1=FL, pad=0.7)]
            info += [["Corner landing", f"{ftin(zp)} up, {ftin(zp - 0.62)} clear under it"], ["Upper flight", f"{n_up} risers south along the bath 1 wall"],
                     ["Balcony", f"{ftin(yb1 - yb0)} deep at loft level, y {yb0:.2f} to {yb1:.2f}"],
                     ["Headroom at the top", f"{ftin(north_roof_z(yb0) - FL)} at the balcony's north edge (code 6' 8\")"]]
            print("north_turn: landing", round(zp * 12, 1), "in; balcony y", round(yb0, 2), round(yb1, 2))
        r_lad["info"]["specs"] = info
        print("north stair: foot (first nosing) x", round(ox, 3), "riser", round(ri * 12, 2), "in; EDGE_X", round(EDGE_X, 3))
    elif DESIGN == "north_ledge":
        YW = max(r_[3] for r_ in INT_RECTS if r_[0] < 20 < r_[1] and 22.5 < r_[3] < 23.2)      # the north wall's drywall face
        G = ledge_stair(EDGE_X, YW)
        ox = EDGE_X - G.UW / 12                                   # first nosing
        RAIL_SPAN = []                                            # its loft railing is in the parts list
        LADDER_CLIMBS = [dict(id="loft.ladder", rect=[rnd(ox), rnd(YW + G.N0 / 12), rnd(EDGE_X - G.LEN / 12), rnd(YW + G.N1 / 12)], axis="x", z0=0.0, z1=FL)]
        hd = lambda n: ftin(north_roof_z(YW + n / 12) - FL)
        r_lad["info"]["specs"] = [["Risers", f"{G.NR} at {ftin(G.RI / 12)}, one straight run"], ["Treads", f"{G.NR - 1}, {ftin(G.TD / 12)} deep, {ftin(G.GO / 12)} nosing to nosing"],
                                  ["Angle", f"{math.degrees(G.ANG):.0f}\u00b0"], ["Width", f"{ftin(G.WN / 12)} treads, {ftin(G.GAP / 12)} off the wall"],
                                  ["Foot", f"first nosing {ftin(ox - 16.664)} from the hall wall"], ["Ledge", f"{ftin(G.LEN / 12)} x {ftin(G.ND / 12)} at loft level"],
                                  ["Headroom on the ledge", f"{hd(G.N0)} at the wall edge, {hd(G.NC)} at the middle, {hd(G.N1)} at the open side"], ["Handrails", f"both sides, {ftin(G.HR / 12)} above the nosings"]]
        edge_ = dict(board="white oak board outside the railings, 3 1/2 in above the floor", curb="solid white oak curb under the railings, 6 1/2 in wide and 3 1/2 in high",
                     wall="the living room wall carried up 4 1/2 in past the loft floor, oak cap, railing on top", steel="black steel angle, 4 in high, bolted down under the railing posts").get(G.EDGE)
        if edge_:
            r_lad["info"]["specs"].append(["Lip", edge_])
        r_lad["info"]["notes"] = [LAD_INFO[DESIGN][1], "Steeper than a normal stair, so it follows the ships ladder rules (IRC R311.7.12: riser 9 1/2 in max, going 5 in min, handrails both sides, loft of 200 sq ft or less).",
                                  "The ledge needs solid blocking behind its bolts in the north wall, the loft edge and the bath wall. PRELIMINARY: an engineer must check it before it is built."]
        print("north ledge stair: foot x", round(ox, 3), "headroom in", [round((north_roof_z(YW + n / 12) - FL) * 12, 1) for n in (0, G.N0, G.NC, G.N1)])
    elif DESIGN == "north_mono":
        # Round 2 (owner 12/21/2026): keep the north east corner landing, keep the foot where the straight stair had it (not nearer the pocket
        # door), steeper if needed, and build it like the ships ladder: ONE square tube under the middle of the treads, oak treads on bracket
        # seats, an oak lip behind each tread so no 4 in sphere passes, pipe rail and pickets on the open side. The landing and the balcony
        # are cantilevered off the walls (ledgers plus knee brackets), no posts to the floor. MOCKUP only.
        nrn = int(LOFT.get("north_risers", 15))
        ri = FL / nrn
        gon = LOFT.get("north_going_in", 9.0) / 12
        nos = LOFT.get("north_nosing_in", 1.0) / 12
        td = gon + nos
        wn = LOFT.get("north_width_in", 37.0) / 12
        ships = bool(LOFT.get("north_ships", False))             # ships ladder rules: rails both sides
        n_lo = int(LOFT.get("north_lower_risers", 11))
        n_up = nrn - n_lo
        YN = 22.866 + 0.04
        XL = EDGE_X - LOFT.get("north_landing_in", wn * 12) / 12
        ox = XL - (n_lo - 1) * gon - nos                          # first nosing
        tt, MT = 1.75 / 12, 4.0 / 12                              # oak tread, 4 x 4 tube
        sl = ri / gon
        ang = math.atan(sl)
        pl = MT / math.cos(ang)                                   # tube depth measured plumb

        def mono_flight(T, z0, nr, head_z):
            """treads 1..nr-1 on a centre tube; the tube runs from the floor (or landing) to under the platform at head_z"""
            vc = wn / 2
            zt = lambda u: z0 + ri - tt + (u - td / 2) * sl - 0.02      # tube top, just under the tread bottoms at mid tread
            u0 = (z0 - zt(0) ) / sl                                    # where the tube top meets the floor plane z0
            u0 = min(u0, -0.05)
            u1 = (head_z - zt(0)) / sl                                 # tube top meets the platform underside
            fl = lambda u: max(z0 + 0.003, zt(u) - pl)
            ft = lambda u: max(fl(u) + 0.01, min(zt(u), head_z - 0.003))
            cuts = [u0, u0 + pl / sl, u1, u1 + pl / sl]
            for ua, uc in zip(cuts, cuts[1:]):
                lhx("Black Metal", T, [(ua, vc - MT / 2, fl(ua)), (uc, vc - MT / 2, fl(uc)), (uc, vc - MT / 2, ft(uc)), (ua, vc - MT / 2, ft(ua)),
                                       (ua, vc + MT / 2, fl(ua)), (uc, vc + MT / 2, fl(uc)), (uc, vc + MT / 2, ft(uc)), (ua, vc + MT / 2, ft(ua))])
            lbx("Black Metal", T, u0 - 0.02, u0 + pl / sl + 0.15, vc - 0.3, vc + 0.3, z0, z0 + 0.03)              # base plate
            for k in range(1, nr):
                uk = (k - 1) * gon
                zb = z0 + k * ri - tt
                lbx("White Oak", T, uk, uk + td, 0.0, wn, zb, zb + tt)
                for vb in (vc - MT / 2 - 0.021, vc + MT / 2):                                            # bracket pair, 1/4 in plates
                    lhx("Black Metal", T, [(uk + 0.08, vb, zb - 0.002), (uk + td - 0.08, vb, zb - 0.002), (uk + td - 0.08, vb, zt(uk + td - 0.08) - 0.12), (uk + 0.08, vb, zt(uk + 0.08) - 0.12),
                                           (uk + 0.08, vb + 0.021, zb - 0.002), (uk + td - 0.08, vb + 0.021, zb - 0.002), (uk + td - 0.08, vb + 0.021, zt(uk + td - 0.08) - 0.12), (uk + 0.08, vb + 0.021, zt(uk + 0.08) - 0.12)])
                lbx("Black Metal", T, uk + 0.08, uk + td - 0.08, vc - MT / 2 - 0.4, vc + MT / 2 + 0.4, zb - 0.02, zb - 0.002)   # seat bar
                lip = ri - tt - 3.75 / 12                                                                     # 4 in sphere: lip on the back of the tread
                if lip > 0.02:
                    lbx("White Oak", T, uk + td - 0.0625, uk + td, 0.0, wn, zb + tt, zb + tt + lip)
            if z0 < 0.01:                                                                                     # lip on the slab under the first tread
                lbx("White Oak", T, -gon + td - 0.0625, -gon + td, 0.0, wn, 0.0, max(0.02, ri - tt - 3.75 / 12))
            # rails: open side on pipe posts with pickets, wall side on brackets for a ships ladder
            fr = flight(T, z0, nr, ri, gon, td, wn, treads=(), stringers=False, top_nosing=False, rail_v=(wn - 0.06,), posts=())
            for k in range(1, nr):
                uk = (k - 1) * gon
                for du in ((0.12, td / 2 + 0.06) if td > 0.6 else (td / 2,)):
                    lbx("Black Metal", T, uk + du - 0.02, uk + du + 0.02, wn - 0.08, wn - 0.04, z0 + k * ri, fr["zn"](uk + du) + HR - 0.13)
            if ships:
                flight(T, z0, nr, ri, gon, td, wn, treads=(), stringers=False, top_nosing=False, rail_v=(0.2,), posts=())

        T1 = lad_T(ox, YN, (1, 0))
        zp = n_lo * ri
        mono_flight(T1, 0.0, n_lo, zp - 0.5)
        # corner landing: oak deck on a steel frame, ledgers on the north and bath 1 walls, cantilevered (owner 12/21/2026 "ledge, cantilever")
        box("White Oak", XL - nos, EDGE_X - 0.002, YN, YN + wn, zp - tt, zp)
        box("Black Metal", XL, XL + 0.25, YN, YN + wn, zp - 0.5, zp - tt)
        box("Black Metal", XL, EDGE_X - 0.002, YN + wn - 0.25, YN + wn, zp - 0.5, zp - tt)
        hexa("Black Metal", [(XL + 0.05, YN, zp - 0.5), (XL + 0.17, YN, zp - 0.5), (XL + 1.4, YN, zp - 1.75), (XL + 1.28, YN, zp - 1.75),
                             (XL + 0.05, YN + 0.1, zp - 0.5), (XL + 0.17, YN + 0.1, zp - 0.5), (XL + 1.4, YN + 0.1, zp - 1.75), (XL + 1.28, YN + 0.1, zp - 1.75)])   # knee brace to the north wall
        hexa("Black Metal", [(EDGE_X, YN + wn - 0.05, zp - 0.5), (EDGE_X, YN + wn - 0.17, zp - 0.5), (EDGE_X, YN + wn - 1.4, zp - 1.75), (EDGE_X, YN + wn - 1.28, zp - 1.75),
                             (EDGE_X - 0.1, YN + wn - 0.05, zp - 0.5), (EDGE_X - 0.1, YN + wn - 0.17, zp - 0.5), (EDGE_X - 0.1, YN + wn - 1.4, zp - 1.75), (EDGE_X - 0.1, YN + wn - 1.28, zp - 1.75)])
        yo = YN + wn - nos
        T2 = lad_T(EDGE_X - 0.01, yo, (0, 1))
        mono_flight(T2, zp, n_up, FL - 0.5)
        yb0 = yo + (n_up - 1) * gon + nos
        yb1 = yb0 + LOFT.get("north_balcony_in", 36.0) / 12
        box("White Oak", XL - nos, EDGE_X - 0.002, yb0 - nos, yb1, FL - tt, FL)
        box("Black Metal", XL, XL + 0.25, yb0, yb1, FL - 0.5, FL - tt)
        box("Black Metal", XL, EDGE_X - 0.002, yb1 - 0.25, yb1, FL - 0.5, FL - tt)
        guard(XL - nos, XL - nos + 0.08, yb0, yb1, FL)
        guard(XL - nos, EDGE_X - 0.05, yb1 - 0.08, yb1, FL)
        for yb_ in (yb0 + 0.3, yb1 - 0.3):
            hexa("Black Metal", [(XL + 0.2, yb_, FL - 0.62), (XL + 0.45, yb_, FL - 0.5), (EDGE_X, yb_, FL - 2.3), (EDGE_X, yb_, FL - 2.6),
                                 (XL + 0.2, yb_ + 0.1, FL - 0.62), (XL + 0.45, yb_ + 0.1, FL - 0.5), (EDGE_X, yb_ + 0.1, FL - 2.3), (EDGE_X, yb_ + 0.1, FL - 2.6)])
        RAIL_SPAN = [(LY0 + 0.1, yb0 - 0.05), (yb1 + 0.06, LY1 - 0.1)]
        LADDER_CLIMBS = [dict(id="loft.ladder", rect=[rnd(ox), rnd(YN), rnd(XL), rnd(YN + wn)], axis="x", z0=0.0, z1=rnd(zp)),
                         dict(id="loft.ladder", rect=[rnd(XL), rnd(YN + wn), rnd(EDGE_X), rnd(yb0)], axis="y", z0=rnd(zp), z1=FL, pad=0.7)]
        r_lad["info"]["specs"] = [["Risers", f"{nrn} at {ftin(ri)}: {n_lo} east along the north wall, {n_up} south along the bath 1 wall"],
                                  ["Treads", f"{ftin(td)} deep, {ftin(gon)} nosing to nosing"], ["Angle", f"{math.degrees(ang):.0f}\u00b0"],
                                  ["Width", ftin(wn)], ["Corner landing", f"{ftin(zp)} up"], ["Balcony", f"{ftin(yb1 - yb0)} deep, roof {ftin(north_roof_z(yb0) - FL)} above it"],
                                  ["Foot", f"first nosing {ftin(ox - 16.664)} from the hall wall"]]
        print("north_mono: foot x", round(ox, 3), "=", round((ox - 16.664) * 12, 1), "in from hall wall; angle", round(math.degrees(ang), 1),
              "landing", round(zp * 12, 1), "in; balcony", round(yb0, 2), round(yb1, 2), "roof over balcony edge", round((north_roof_z(yb0) - FL) * 12, 1))
    elif DESIGN == "alt":
        ang = LOFT.get("ladder_alt_deg", 68.0)
        go_a = RI / math.tan(math.radians(ang))
        wa = 2.1
        ox = lx1 - ((NR - 1) * go_a + (TD - GO))
        assert ox >= DOOR_X, "alternating tread stair still crosses the door"
        flight(lad_T(ox, ly1 - wa, (1, 0)), 0.0, NR, RI, go_a, 0.875, wa, alt=True, sdepth=1.5)
        RAIL_SPAN = (LY0 + 0.1, ly1 - wa - 0.05)


_ladder_options()
