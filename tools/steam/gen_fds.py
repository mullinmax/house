#!/usr/bin/env python3
"""Write FDS (NIST Fire Dynamics Simulator) inputs for the master shower steam study.

Question (owner, 12/11/2026): would a long thin ERV exhaust slot in the ceiling at the shower entry catch the steam before
it reaches the rest of the bath, compared with the round valve over the shower?

    python3 gen_fds.py OUT_DIR [--cell 0.05] [--t-shower 600] [--t-after 300] [--nmesh 1] [case ...]

Case names are four letters:
    opening   F full height (9 ft, as modelled)      H header at 83 in (like the other doors)
    exhaust   V round valve over the shower (as built in the model)   S ceiling slot at the entry (1 in x 30 in)
              G standard 6 x 12 in ceiling grille at the entry: long side along the opening, centred on its width,
                near edge 4 in inside the shower from the wall face (F) or the header face (H); same CFM as V and S
    ERV       n normal (20 CFM each valve)           b boost (50 shower, 45 toilet)
    blower    0 heat pump blower off                 1 blower on (42 CFM from the bath ceiling register)
Run each case in its own directory with FDS 6.11 (checked with 6.11.2): `OMP_NUM_THREADS=4 fds_openmp CASE.fds`
(the plain `fds` binary ignores OpenMP), or with --nmesh N as `mpiexec -n N fds CASE.fds`. check_run.py prints the
vent flows, the water evaporated and the humidity peaks of a run; status.sh prints progress of a directory of runs.
Notes on the outputs: the humidity of the room air is carried in FDS's background AIR and the evaporated water in the
tracked WATER VAPOR species, so use the 'WATER VAPOR' column of CASE_mass.csv (all water vapour), not 'LUMPED WATER
VAPOR'; MLR_WATER VAPOR in CASE_hrr.csv is evaporation minus what the vents removed. Drops that reach the floor of the
box are removed (FDS's default drain), so the wet floor does not evaporate; drops on the person and walls do. There is
no condensation model: relative humidity above 100 % marks where fog or wet walls would be.
Plan coordinates are the house model's feet (x east, y south in the model's sense, z up); the FDS box is the master
bath, origin at its (x0, y0) corner.
"""
import sys, os, argparse, itertools

FT = 0.3048
CFM = 0.000471947
X0, Y0, X1, Y1, ZC = 31.58, 22.87, 42.5, 32.82, 9.0         # master bath box, tools/airflow/make_specs.py master_bath
WALL_W, WALL_E = 38.12, 38.41                                # shower west wall faces
OPEN_Y = (23.95, 26.95)                                      # walk in opening
HEAD = (40.45, 29.82, 7.0)                                   # rain head (z ASSUMED 7 ft)
VALVE = (39.989, 28.9)                                       # ex_bath1 valve, make_equipment.py
WC_VALVE = (33.623, 31.1)
SUPPLY = (34.656, 27.6)                                      # s_bath1 ceiling register 10 x 6
UNDERCUT_X = 35.7                                            # door to the master closet, north wall
HEADER_Z = 83 / 12


def X(x): return (x - X0) * FT
def Y(y): return (y - Y0) * FT
def Z(z): return z * FT


def box(x0, y0, z0, x1, y1, z1):
    return "%.4f,%.4f,%.4f,%.4f,%.4f,%.4f" % (X(x0), X(x1), Y(y0), Y(y1), Z(z0), Z(z1))


def nice(n):
    """Smallest count >= n made of factors 2, 3, 5 (FDS pressure solver)."""
    while True:
        m = n
        for f in (2, 3, 5):
            while m % f == 0: m //= f
        if m == 1: return n
        n += 1


def gen(case, cell, t_shower, t_after, nmesh=1):
    opening, exh, erv, blower = case
    LX, LY, LZ = X(X1), Y(Y1), Z(ZC)
    I, J, K = (nice(round(L / cell)) for L in (LX, LY, LZ))
    dx, dy, dz = LX / I, LY / J, LZ / K
    # Snap the shower wall, the opening and the slot to the grid here, so that vents, walls and flux planes line up
    # exactly at any cell size (FDS would snap each one on its own, and a ceiling vent that lands under the wall or
    # header is silently dead). Values stay in model feet so box() works; the wall is at least one cell thick.
    def sx(x): return X0 + round(X(x) / dx) * dx / FT
    def sy(y): return Y0 + round(Y(y) / dy) * dy / FT
    WALL_W, OPEN_Y = sx(globals()["WALL_W"]), tuple(sy(y) for y in globals()["OPEN_Y"])
    WALL_E = max(sx(globals()["WALL_E"]), WALL_W + dx / FT)
    t0 = 30.0
    t_end = t0 + t_shower + t_after
    q_sh, q_wc = (50.0, 45.0) if erv == "b" else (20.0, 20.0)
    o = []
    A = o.append
    A("&HEAD CHID='%s', TITLE='Master shower steam: opening %s, exhaust %s, ERV %s, blower %s' /" % (case, opening, exh, erv, blower))
    if nmesh == 1:
        A("&MESH IJK=%d,%d,%d, XB=0,%.4f,0,%.4f,0,%.4f /" % (I, J, K, LX, LY, LZ))
    else:                       # equal slabs along y, one MPI process each: mpiexec -n NMESH fds case.fds
        assert J % nmesh == 0 and nice(J // nmesh) == J // nmesh, "J=%d does not split into %d meshes" % (J, nmesh)
        for m in range(nmesh):
            A("&MESH IJK=%d,%d,%d, XB=0,%.4f,%.4f,%.4f,0,%.4f /" % (I, J // nmesh, K, LX, m * LY / nmesh, (m + 1) * LY / nmesh, LZ))
    A("&TIME T_END=%.0f /" % t_end)
    A("&MISC TMPA=21., HUMIDITY=40. /")
    A("&DUMP DT_SLCF=5., DT_DEVC=2., DT_PART=5., MASS_FILE=.TRUE., DT_MASS=5. /")
    A("&SPEC ID='WATER VAPOR' /")
    A("&MATL ID='GYPSUM', CONDUCTIVITY=0.17, SPECIFIC_HEAT=1.09, DENSITY=800. /")
    A("&MATL ID='CEMENT', CONDUCTIVITY=1.0, SPECIFIC_HEAT=0.88, DENSITY=2000. /")
    A("&SURF ID='drywall', MATL_ID='GYPSUM', THICKNESS=0.016, BACKING='INSULATED', DEFAULT=.TRUE., RGB=230,225,215 /")
    A("&SURF ID='cement', MATL_ID='CEMENT', THICKNESS=0.03, BACKING='INSULATED', RGB=216,198,180 /")
    A("&SURF ID='skin', TMP_FRONT=34., RGB=200,150,120 /")
    # solids
    A("&OBST XB=%s, SURF_ID='cement' / shower west wall north of the opening" % box(WALL_W, Y0, 0, WALL_E, OPEN_Y[0], ZC))
    A("&OBST XB=%s, SURF_ID='cement' / shower west wall south of the opening" % box(WALL_W, OPEN_Y[1], 0, WALL_E, Y1, ZC))
    if opening == "H":
        A("&OBST XB=%s, SURF_ID='cement' / header over the opening" % box(WALL_W, OPEN_Y[0], HEADER_Z, WALL_E, OPEN_Y[1], ZC))
    A("&OBST XB=%s / toilet room wall west" % box(X0, 28.95, 0, 34.37, 29.41, ZC))
    A("&OBST XB=%s / toilet room wall east" % box(37.04, 28.95, 0, WALL_W, 29.41, ZC))
    A("&OBST XB=%s / over the toilet room door (door open)" % box(34.37, 28.95, HEADER_Z, 37.04, 29.41, ZC))
    A("&OBST XB=%s, SURF_ID='cement' / bench" % box(WALL_E, Y0, 0, X1, 23.95, 1.5))
    A("&OBST XB=%s / vanity" % box(X0, 23.3, 0, 33.4, 28.5, 2.83))
    A("&OBST XB=%.4f,%.4f,%.4f,%.4f,0,1.70, SURF_ID='skin' / person under the rain head" % (
        X(HEAD[0]) - 0.15, X(HEAD[0]) + 0.15, Y(HEAD[1]) - 0.15, Y(HEAD[1]) + 0.15))
    # shower surfaces are cement finished (walls and floor of the wet room)
    A("&VENT XB=%s, SURF_ID='cement' / shower floor" % box(WALL_E, Y0, 0, X1, Y1, 0))
    A("&VENT XB=%s, SURF_ID='cement' / shower east wall" % box(X1, Y0, 0, X1, Y1, ZC))
    A("&VENT XB=%s, SURF_ID='cement' / shower north wall" % box(WALL_E, Y0, 0, X1, Y0, ZC))
    A("&VENT XB=%s, SURF_ID='cement' / shower south wall" % box(WALL_E, Y1, 0, X1, Y1, ZC))
    # shower: warm droplets from the rain head, 2.0 gpm at 105 F, on from t0 for t_shower
    A("&PART ID='drops', SPEC_ID='WATER VAPOR', DIAMETER=1000., MONODISPERSE=.TRUE., INITIAL_TEMPERATURE=40.5 /")
    A("&PROP ID='rainhead', PART_ID='drops', FLOW_RATE=7.6, PARTICLE_VELOCITY=3., SPRAY_ANGLE=0.,12., PARTICLES_PER_SECOND=3000, FLOW_RAMP='shower' /")
    for t, f in ((0, 0), (t0, 0), (t0 + 1, 1), (t0 + t_shower, 1), (t0 + t_shower + 1, 0)):
        A("&RAMP ID='shower', T=%.0f, F=%d /" % (t, f))
    A("&DEVC ID='rain', XYZ=%.4f,%.4f,%.4f, PROP_ID='rainhead', QUANTITY='TIME', SETPOINT=0. /" % (X(HEAD[0]), Y(HEAD[1]), Z(HEAD[2])))
    # exhausts (positive VOLUME_FLOW leaves the room)
    A("&SURF ID='ex_shower', VOLUME_FLOW=%.5f, COLOR='RED' /" % (q_sh * CFM))
    A("&SURF ID='ex_wc', VOLUME_FLOW=%.5f, COLOR='RED' /" % (q_wc * CFM))
    if exh == "V":
        h = 4 / 12
        exb = (VALVE[0] - h, VALVE[1] - h, VALVE[0] + h, VALVE[1] + h)
    elif exh == "G":            # 6 x 12 in grille, near edge 4 in inside the shower face of the wall or header
        yc = (OPEN_Y[0] + OPEN_Y[1]) / 2
        xg = sx(WALL_E + 4 / 12)
        exb = (xg, sy(yc - 0.5), max(sx(WALL_E + 10 / 12), xg + dx / FT), sy(yc + 0.5))
    else:
        ys = (sy((OPEN_Y[0] + OPEN_Y[1]) / 2 - 1.25), sy((OPEN_Y[0] + OPEN_Y[1]) / 2 + 1.25))      # 30 in long
        if opening == "F":      # in the ceiling in the plane of the opening (the shower side cell of the wall line), one cell wide (real slot 1 in)
            xs = WALL_E - dx / FT
        else:                   # tight to the shower side of the header
            xs = WALL_E
        exb = (xs, ys[0], xs + dx / FT, ys[1])
    A("&VENT XB=%s, SURF_ID='ex_shower' / shower exhaust (%s)" % (box(exb[0], exb[1], ZC, exb[2], exb[3], ZC), {"V": "valve", "S": "slot", "G": "grille"}[exh]))
    A("&VENT XB=%s, SURF_ID='ex_wc' / toilet room valve" % box(WC_VALVE[0] - 0.25, WC_VALVE[1] - 0.25, ZC, WC_VALVE[0] + 0.25, WC_VALVE[1] + 0.25, ZC))
    if blower == "1":
        A("&SURF ID='supply', VOLUME_FLOW=%.5f, TMP_FRONT=21., COLOR='BLUE' /" % (-42.0 * CFM))
        A("&VENT XB=%s, SURF_ID='supply' / bath ceiling register" % box(SUPPLY[0] - 5 / 12, SUPPLY[1] - 3 / 12, ZC, SUPPLY[0] + 5 / 12, SUPPLY[1] + 3 / 12, ZC))
    A("&VENT XB=%.4f,%.4f,0,0,0,%.4f, SURF_ID='OPEN' / closet door undercut (one cell tall)" % (X(UNDERCUT_X - 1.25), X(UNDERCUT_X + 1.25), LZ / K))
    # measurements
    sh = box(WALL_E, Y0, 0, X1, Y1, ZC)
    bath = box(X0, Y0, 0, WALL_W, 28.95, ZC)
    wc = box(X0, 29.41, 0, WALL_W, Y1, ZC)
    for nm, b in (("shower", sh), ("bath", bath), ("wc", wc)):
        A("&DEVC ID='vap_%s', XB=%s, QUANTITY='DENSITY', SPEC_ID='WATER VAPOR', SPATIAL_STATISTIC='VOLUME INTEGRAL' /" % (nm, b))
        A("&DEVC ID='T_%s', XB=%s, QUANTITY='TEMPERATURE', SPATIAL_STATISTIC='VOLUME MEAN' /" % (nm, b))
        A("&DEVC ID='RH_%s', XB=%s, QUANTITY='RELATIVE HUMIDITY', SPATIAL_STATISTIC='VOLUME MEAN' /" % (nm, b))
    # Flux planes: FDS reports the flux on the +x face of the cells the XB passes through, so the plane sits at the
    # centre of the cells just west of the wall line and is inset from cell faces in y and z.
    op = "XB=%.4f,%.4f,%.4f,%.4f,%.4f,%.4f" % (X(WALL_W) - 0.5 * dx, X(WALL_W) - 0.5 * dx, Y(OPEN_Y[0]) + 0.2 * dy, Y(OPEN_Y[1]) - 0.2 * dy, 0.2 * dz, LZ - 0.2 * dz)
    A("&DEVC ID='vapflow_opening', %s, QUANTITY='TOTAL MASS FLUX X', SPEC_ID='WATER VAPOR', SPATIAL_STATISTIC='AREA INTEGRAL' / kg/s, + east (into the shower)" % op)
    A("&DEVC ID='airflow_opening_out', %s, QUANTITY='MASS FLUX X', SPATIAL_STATISTIC='AREA INTEGRAL', QUANTITY_RANGE(2)=0. / kg/s, gas leaving the shower (west, negative)" % op)
    A("&DEVC ID='airflow_opening_in', %s, QUANTITY='MASS FLUX X', SPATIAL_STATISTIC='AREA INTEGRAL', QUANTITY_RANGE(1)=0. / kg/s, gas entering the shower" % op)
    # vent checks: volume flow (CFM, + leaving the room) and water vapour mass flow (kg/s, + leaving the room) through each vent
    whole = "XB=0,%.4f,0,%.4f,0,%.4f" % (LX, LY, LZ)
    for nm in ["ex_shower", "ex_wc"] + (["supply"] if blower == "1" else []) + ["OPEN"]:
        tag = "undercut" if nm == "OPEN" else nm
        A("&DEVC ID='cfm_%s', %s, QUANTITY='NORMAL VELOCITY', SURF_ID='%s', SPATIAL_STATISTIC='SURFACE INTEGRAL', CONVERSION_FACTOR=%.3f, UNITS='CFM' /" % (tag, whole, nm, 1 / CFM))
        A("&DEVC ID='vapout_%s', %s, QUANTITY='TOTAL MASS FLUX WALL', SPEC_ID='WATER VAPOR', SURF_ID='%s', SPATIAL_STATISTIC='SURFACE INTEGRAL', CONVERSION_FACTOR=-1. /" % (tag, whole, nm))
    A("&DEVC ID='RH_max', %s, QUANTITY='RELATIVE HUMIDITY', SPATIAL_STATISTIC='MAX' / above 100 marks fog (no condensation model)" % whole)
    zc = LZ - 0.5 * LZ / K
    A("&DEVC ID='Y_exh_shower', XYZ=%.4f,%.4f,%.4f, QUANTITY='MASS FRACTION', SPEC_ID='WATER VAPOR' /" % (X((exb[0] + exb[2]) / 2), Y((exb[1] + exb[3]) / 2), zc))
    A("&DEVC ID='rho_exh_shower', XYZ=%.4f,%.4f,%.4f, QUANTITY='DENSITY' /" % (X((exb[0] + exb[2]) / 2), Y((exb[1] + exb[3]) / 2), zc))
    A("&DEVC ID='Y_exh_wc', XYZ=%.4f,%.4f,%.4f, QUANTITY='MASS FRACTION', SPEC_ID='WATER VAPOR' /" % (X(WC_VALVE[0]), Y(WC_VALVE[1]), zc))
    for nm, (px, py, pz) in (("mirror", (32.0, 25.9, 5.0)), ("shower_head_height", (40.45, 28.3, 5.5)), ("shower_ceiling", (40.45, 26.0, 8.7)),
                             ("bath_ceiling", (35.5, 25.5, 8.7)), ("bath_head_height", (35.5, 25.5, 5.5)), ("closet_door", (35.7, 23.1, 6.0)),
                             ("entry_ankle", (38.8, 25.45, 0.5))):
        for q, tag in (("TEMPERATURE", "T"), ("RELATIVE HUMIDITY", "RH")):
            A("&DEVC ID='%s_%s', XYZ=%.4f,%.4f,%.4f, QUANTITY='%s' /" % (tag, nm, X(px), Y(py), Z(pz), q))
    A("&DEVC ID='U_entry_ankle', XYZ=%.4f,%.4f,%.4f, QUANTITY='VELOCITY' /" % (X(38.8), Y(25.45), Z(0.5)))
    for pl, v in (("PBY", Y(25.45)), ("PBY", Y(VALVE[1])), ("PBX", X((WALL_W + WALL_E) / 2)), ("PBZ", Z(8.6)), ("PBZ", Z(5.5))):
        for q in ("TEMPERATURE", "RELATIVE HUMIDITY"):
            A("&SLCF %s=%.4f, QUANTITY='%s', CELL_CENTERED=.TRUE. /" % (pl, v, q))
        A("&SLCF %s=%.4f, QUANTITY='MASS FRACTION', SPEC_ID='WATER VAPOR', CELL_CENTERED=.TRUE. /" % (pl, v))
        A("&SLCF %s=%.4f, QUANTITY='VELOCITY', VECTOR=.TRUE. /" % (pl, v))
    A("&TAIL /")
    return "\n".join(o) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--cell", type=float, default=0.05)
    ap.add_argument("--t-shower", type=float, default=600.0)
    ap.add_argument("--t-after", type=float, default=300.0)
    ap.add_argument("--nmesh", type=int, default=1, help="split the box into this many meshes (for MPI runs)")
    a = ap.parse_intermixed_args()       # cases may follow the options
    cases = a.cases or ["".join(c) for e in ("VS", "G") for c in itertools.product("FH", e, "nb", "01")]      # 16 original + 8 grille
    for c in cases:
        assert len(c) == 4 and c[0] in "FH" and c[1] in "VSG" and c[2] in "nb" and c[3] in "01", c
        d = os.path.join(a.out, c)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, c + ".fds"), "w") as f:
            f.write(gen(c, a.cell, a.t_shower, a.t_after, a.nmesh))
        print(d)


if __name__ == "__main__":
    main()
