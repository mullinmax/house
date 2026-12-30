#!/usr/bin/env python3
"""Write every room spec. Model feet: x east, y south, z up (slab top 0). Positions from site/models/equipment.json,
house.json and config.toml (12/5/2026). CFMs are the duct_balance.py deliveries with dampers open."""
import json, math, os, sys
BTU = 0.29307                       # W per BTU/h
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'specs')
DT = {'heat': 25.0, 'cool': -20.0}  # supply minus room, F: water to air heat pump about 95 F heating, 55 F cooling
ROOFSEL = '(z > ROOF(y) - 0.25)'
UP15 = [0, -1, 0.268]               # into a room from its south wall (model y runs south), tipped up 15 deg
UP20 = [0, -1, 0.364]


def win(x0, x1, y0, y1, z0, z1):
    return 'B(%g,%g,%g,%g,%g,%g)' % (x0, x1, y0, y1, z0, z1)


def split(total, parts):
    s = sum(f for _, _, f in parts)
    return [dict(name=n, sel=sel, W=total * f / s) for n, sel, f in parts]


def room(name, box, mode, layout, supplies, returns, heat_parts, cool_parts, occ, zones=None, top='roof', remove=None,
         dx=2.0, iters=2500, np_=4):
    q = sum(s['cfm'] for s in supplies)
    dT = DT[mode]
    W = 1.08 * q * abs(dT) * BTU                      # what the supply air brings or takes away while running
    src = split(-W, heat_parts) if mode == 'heat' else split(W, cool_parts)
    return dict(name='%s_%s_%s' % (name, layout, mode), room=name, box=box, top=top, remove=remove or [], dx_in=dx, dT=dT,
                supplies=supplies, returns=returns, sources=src, mode=mode, layout=layout, occ=occ, zones=zones or {},
                iters=iters, np=np_)


def rets(q, grilles, ucut):
    """grilles: list of (dict, share). The undercut is a pressure outlet and takes the rest."""
    out = []
    for i, (g, sh) in enumerate(grilles):
        d = dict(g); d['cfm'] = q * sh; d.setdefault('name', 'ret%d' % i); out.append(d)
    u = dict(ucut); u['name'] = 'ucut'; u['pressure'] = True; u['cfm'] = 0.0
    out.append(u)
    return out


specs = []

# ---------------------------------------------------------------- north bedroom (model Bedroom 2)
# room x 5.9-16.1, y 0.5-10.7. Window W30-60 x 9.50-12.32 z 2.13-8.03. Door x 13.0-15.6 in the hall wall.
# Supply 12x6 high on the hall wall at x 8.5, z 11.0 blowing north, 62 CFM. Return 14x8 low at x 9.29 (65% ducted).
def north_bed(mode, lay):
    q = 62.0
    x0, y0, x1, y1 = 5.9, 0.5, 16.1, 10.7
    sup = [dict(name='sup', wall='S', at=[8.5, y1, 11.0], size=[12, 6], cfm=q, ak=0.72)]
    ucut = dict(wall='S', at=[14.3, y1, 1.25 / 12], size=[16, 1.5])
    if lay == 'V':
        r = rets(q, [(dict(wall='S', at=[9.29, y1, 1.0], size=[14, 8]), 0.65)], ucut)
    elif lay == 'L':     # smaller high supply aimed 15 deg up so it rides the ceiling further
        sup = [dict(name='sup', wall='S', at=[8.5, y1, 11.0], size=[8, 4], cfm=q, ak=0.72, dir=UP15)]
        r = rets(q, [(dict(wall='S', at=[9.29, y1, 1.0], size=[14, 8]), 0.65)], ucut)
    elif lay == 'S':     # swapped: supply low in the return's stack (aimed 20 deg up), return high where the supply was
        sup = [dict(name='sup', wall='S', at=[9.29, y1, 1.0], size=[12, 4], cfm=q, ak=0.72, dir=UP20)]
        r = rets(q, [(dict(wall='S', at=[8.5, y1, 11.0], size=[14, 8]), 0.80)], ucut)
    elif lay == 'S0':    # swapped, the low supply blowing level across the floor toward the window wall
        sup = [dict(name='sup', wall='S', at=[9.29, y1, 1.0], size=[12, 4], cfm=q, ak=0.72)]
        r = rets(q, [(dict(wall='S', at=[8.5, y1, 11.0], size=[14, 8]), 0.80)], ucut)
    elif lay == 'B':     # as built 12/7/2026 (model/make_equipment.py): 12x6 low supply in the old stack, blades level; 22x4.5 high return
        sup = [dict(name='sup', wall='S', at=[9.29, y1, 1.0], size=[12, 6], cfm=q, ak=0.72)]
        r = rets(q, [(dict(wall='S', at=[8.5, y1, 12.1], size=[22, 4.5]), 0.72)], ucut)
    else:
        r = rets(q, [(dict(wall='S', at=[14.3, y1, 11.0], size=[14, 8]), 0.85)], ucut)
    w = win(9.5, 12.32, -1, y0 + 0.25, 2.13, 8.03)
    return room('north_bed', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', w, 0.30), ('nwall', 'B(y1=%g) & ~%s' % (y0 + 0.25, w), 0.25), ('roof', ROOFSEL, 0.30),
                 ('slabedge', 'B(y1=%g, z1=0.25)' % (y0 + 3), 0.15)],
                [('window', w, 0.15), ('nwall', 'B(y1=%g) & ~%s' % (y0 + 0.25, w), 0.10), ('roof', ROOFSEL, 0.30),
                 ('person', 'B(10.5,14.2,1.5,7.0,1.8,2.8)', 0.30), ('floorsun', 'B(8.5,13.3,-1,5.5,-1,0.25)', 0.15)],
                occ='B(%g,%g,%g,%g,0.33,5.6)' % (x0 + 1, x1 - 1, y0 + 3.3, y1 - 1),
                zones={'bed': 'B(9.7,15.0,0.5,7.5,1.8,3.5)'})

# ---------------------------------------------------------------- study (model Bedroom 4 / study)
# room x 22.7-31.1 (east wall shared with the master bedroom), y 0.5-10.7. Window W30-46 x 25.63-28.45 z 3.63-8.03.
# Door x 23.6-26.1. Supply 14x6 high at x 29.5, z 11, 94 CFM. Returns: high 22x4.5 at x 25.6 z 12.1, low 14x8 at x 27.93.
# Desk in the NE corner (computers, about 800 W at worst: here scaled so the room balances at 55 F supply).
STUDY_PC = False                     # 12/7/2026: the computers moved to the attic rack (owner); 3 monitors and a person remain


def study(mode, lay):
    q = 94.0 if STUDY_PC else 50.0     # 50 CFM: its own heating load (about 1,130 Btu/h) at about 22 F over the room
    x0, y0, x1, y1 = 22.7, 0.5, 31.1, 10.7
    sup = [dict(name='sup', wall='S', at=[29.5, y1, 11.0], size=[14, 6], cfm=q, ak=0.72)]
    ucut = dict(wall='S', at=[24.85, y1, 1.25 / 12], size=[16, 1.5])
    hi = dict(wall='S', at=[25.6, y1, 12.0], size=[22, 4.5])
    lo = dict(wall='S', at=[27.93, y1, 1.0], size=[14, 8])
    if lay == 'V':
        r = rets(q, [(hi, 0.50), (lo, 0.43)], ucut)
    elif lay == 'W':     # as drawn but the high return damper shut (winter): low return plus the door undercut
        r = rets(q, [(lo, 0.60)], ucut)
    elif lay == 'L':
        sup = [dict(name='sup', wall='S', at=[29.5, y1, 11.0], size=[10, 4], cfm=q, ak=0.72, dir=UP15)]
        r = rets(q, [(hi, 0.50), (lo, 0.43)], ucut)
    elif lay == 'S':     # supply low in the low return's stack, both high grilles return
        sup = [dict(name='sup', wall='S', at=[27.93, y1, 1.0], size=[12, 4], cfm=q, ak=0.72, dir=UP20)]
        r = rets(q, [(hi, 0.45), (dict(wall='S', at=[29.5, y1, 11.0], size=[14, 6]), 0.45)], ucut)
    elif lay == 'S0':
        sup = [dict(name='sup', wall='S', at=[27.93, y1, 1.0], size=[12, 4], cfm=q, ak=0.72)]
        r = rets(q, [(hi, 0.45), (dict(wall='S', at=[29.5, y1, 11.0], size=[14, 6]), 0.45)], ucut)
    elif lay == 'B':     # as built 12/7/2026: 12x6 low supply in the old west stack, the high return alone
        sup = [dict(name='sup', wall='S', at=[27.93, y1, 1.0], size=[12, 6], cfm=q, ak=0.72)]
        r = rets(q, [(dict(hi, at=[25.6, y1, 12.1]), 0.72)], ucut)
    else:
        r = rets(q, [(hi, 0.90)], ucut)
    w = win(25.63, 28.45, -1, y0 + 0.25, 3.63, 8.03)
    return room('study', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', w, 0.30), ('nwall', 'B(y1=%g) & ~%s' % (y0 + 0.25, w), 0.25), ('roof', ROOFSEL, 0.30),
                 ('slabedge', 'B(y1=%g, z1=0.25)' % (y0 + 3), 0.15)],
                ([('pc', 'B(29.3,30.9,1.0,3.0,0.3,1.8)', 0.40), ('monitors', 'B(26.5,30.5,0.8,1.6,2.6,4.0)', 0.20),
                  ('person', 'B(27.5,29.0,3.0,4.5,1.5,4.5)', 0.15), ('roof', ROOFSEL, 0.15), ('window', w, 0.10)] if STUDY_PC else
                 [('monitors', 'B(26.5,30.5,0.8,1.6,2.6,4.0)', 0.25), ('person', 'B(27.5,29.0,3.0,4.5,1.5,4.5)', 0.25),
                  ('roof', ROOFSEL, 0.30), ('window', w, 0.20)]),
                occ='B(%g,%g,%g,%g,0.33,5.6)' % (x0 + 1, x1 - 1, y0 + 3.3, y1 - 1),
                zones={'desk_chair': 'B(26.5,30.0,2.5,5.5,0.33,4.0)'})

# ---------------------------------------------------------------- master bedroom (model Bedroom 1)
# x 30.4-42.6, y 0.5-15.03; the strip x 30.4-31.1 north of y 10.95 is the study. Windows: north W60-60 x 34.09-39.91
# z 2.13-8.03, east W60-20 y 4.89-10.71 z 6.13-8.03. Door on the west wall y 11.5-14.5. Supply 14x8 high on the south
# wall at x 35.3, z 11, 113 CFM. Returns: two low 14x8 at x 38.6 and 41.27 (73% ducted).
def master(mode, lay):
    q = 113.0
    x0, y0, x1, y1 = 30.4, 0.5, 42.6, 15.03
    sup = [dict(name='sup', wall='S', at=[35.3, y1, 11.0], size=[14, 8], cfm=q, ak=0.72)]
    ucut = dict(wall='W', at=[x0, 13.0, 1.25 / 12], size=[16, 1.5])
    lows = [(dict(wall='S', at=[38.6, y1, 1.0], size=[14, 8]), 0.365), (dict(wall='S', at=[41.27, y1, 1.0], size=[14, 8]), 0.365)]
    if lay == 'V':
        r = rets(q, lows, ucut)
    elif lay == 'L':
        sup = [dict(name='sup', wall='S', at=[35.3, y1, 11.0], size=[12, 4], cfm=q, ak=0.72, dir=UP15)]
        r = rets(q, lows, ucut)
    elif lay == 'S':
        sup = [dict(name='sup%d' % i, wall='S', at=[xx, y1, 1.0], size=[10, 4], cfm=q / 2, ak=0.72, dir=UP20)
               for i, xx in enumerate((38.6, 41.27))]
        r = rets(q, [(dict(wall='S', at=[35.3, y1, 11.0], size=[14, 8]), 0.85)], ucut)
    elif lay == 'S0':
        sup = [dict(name='sup%d' % i, wall='S', at=[xx, y1, 1.0], size=[10, 4], cfm=q / 2, ak=0.72)
               for i, xx in enumerate((38.6, 41.27))]
        r = rets(q, [(dict(wall='S', at=[35.3, y1, 11.0], size=[14, 8]), 0.85)], ucut)
    elif lay == 'B':     # as built 12/7/2026: two 12x6 low supplies in the stacks; 30x8 high return on the header box.
        # 12/10/2026 (service line, PR 177): the east stack moved one stud bay west, so the stacks sit at make_equipment's
        # XB1R / XB1B = stud_bay(38.6, 2) / stud_bay(39.9, 2).
        sup = [dict(name='sup%d' % i, wall='S', at=[xx, y1, 1.0], size=[12, 6], cfm=q / 2, ak=0.72)
               for i, xx in enumerate((38.51, 39.865))]
        # high return: the 30 x 8 grille is centred on the header box over both stacks, x = (XB1R + XB1B) / 2 in make_equipment
        r = rets(q, [(dict(wall='S', at=[39.1875, y1, 12.4], size=[30, 8]), 0.78)], ucut)
    else:
        r = rets(q, [(dict(wall='S', at=[41.0, y1, 12.0], size=[20, 8]), 0.88)], ucut)
    wn = win(34.09, 39.91, -1, y0 + 0.25, 2.13, 8.03)
    we = win(x1 - 0.25, 99, 4.89, 10.71, 6.13, 8.03)
    ext = '(B(y1=%g) | B(x0=%g)) & ~%s & ~%s' % (y0 + 0.25, x1 - 0.25, wn, we)
    return room('master', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', '%s | %s' % (wn, we), 0.35), ('extwall', ext, 0.25), ('roof', ROOFSEL, 0.25),
                 ('slabedge', '(B(y1=%g) | B(x0=%g)) & B(z1=0.25)' % (y0 + 3, x1 - 3), 0.15)],
                [('window', '%s | %s' % (wn, we), 0.20), ('extwall', ext, 0.10), ('roof', ROOFSEL, 0.30),
                 ('people', 'B(36.5,41.0,4.3,10.8,1.8,2.8)', 0.30), ('floorsun', 'B(x0=39, y1=12, z1=0.25)', 0.10)],
                remove=[[30.0, 0.0, -1, 31.1, 10.95, 30]],
                occ='B(%g,%g,%g,%g,0.33,5.6) & ~B(30.0,31.1,0,10.95)' % (x0 + 1, x1 - 3.3, y0 + 3.3, y1 - 1),
                zones={'bed': 'B(36.1,41.5,4.3,11.3,1.8,3.5)'})     # bed centred on the east window, y 7.803 (12/25/2026)

# ---------------------------------------------------------------- west bedroom (model Bedroom 3), flat 9 ft ceiling
# x 0.5-12.12, y 10.95-22.41. Windows on the west wall y 12.12-14.94 and 18.12-20.94, z 2.13-8.03. Door on the east
# wall y 11.75-14.23. Supply 14x8 ceiling register at (3.99, 20.9), 114 CFM, ASSUMED 4 way. Returns two low 14x8 on the
# north wall at x 6.6 and 7.94 (78% ducted). Horizontal option: one ceiling return in the far (SE) corner.
def west_bed(mode, lay):
    q = 114.0
    x0, y0, x1, y1 = 0.5, 10.95, 12.12, 22.41
    cx, cy = 3.99, 20.9                                # 16.6 until 12/25/2026: moved south, clear of the centred fan
    sup = []
    # pinwheel: each quadrant of the core blows its own way along the ceiling, a little down (ASSUMED 4 way)
    for k, (qx, qy, dx_, dy_) in enumerate(((1, -1, 1, 0), (-1, -1, 0, -1), (-1, 1, -1, 0), (1, 1, 0, 1))):
        sup.append(dict(name='sup%d' % k, wall='top', at=[cx + qx * 3 / 12, cy + qy * 2 / 12, 9.0], size=[6, 4],
                        cfm=q / 4, ak=1.0, dir=[dx_, dy_, -0.35]))
    ucut = dict(wall='E', at=[x1, 13.0, 1.25 / 12], size=[16, 1.5])
    lows = [(dict(wall='N', at=[6.6, y0, 1.0], size=[14, 8]), 0.39), (dict(wall='N', at=[7.94, y0, 1.0], size=[14, 8]), 0.39)]
    if lay == 'V':
        r = rets(q, lows, ucut)
    elif lay == 'L':     # smaller 4 way ceiling diffuser (each core about 4x4), same pinwheel
        for g in sup: g['size'] = [4, 4]
        r = rets(q, lows, ucut)
    elif lay == 'S':     # two low supplies in the return stacks (north wall, aimed 20 deg up), ceiling return where the diffuser was
        sup = [dict(name='sup%d' % i, wall='N', at=[xx, y0, 1.0], size=[10, 4], cfm=q / 2, ak=0.72, dir=[0, 1, 0.364])
               for i, xx in enumerate((6.6, 7.94))]
        r = rets(q, [(dict(wall='top', at=[cx, cy, 9.0], size=[14, 8]), 0.85)], ucut)
    elif lay == 'S0':
        sup = [dict(name='sup%d' % i, wall='N', at=[xx, y0, 1.0], size=[10, 4], cfm=q / 2, ak=0.72)
               for i, xx in enumerate((6.6, 7.94))]
        r = rets(q, [(dict(wall='top', at=[cx, cy, 9.0], size=[14, 8]), 0.85)], ucut)
    elif lay == 'D':     # as drawn but the 4 way ceiling diffuser throws down at 45 deg
        for g in sup: g['dir'] = [g['dir'][0], g['dir'][1], -1.0]
        r = rets(q, lows, ucut)
    else:
        r = rets(q, [(dict(wall='top', at=[10.6, 20.6, 9.0], size=[14, 8]), 0.90)], ucut)
    wa = win(-1, x0 + 0.25, 12.12, 14.94, 2.13, 8.03); wb = win(-1, x0 + 0.25, 18.12, 20.94, 2.13, 8.03)
    ext = 'B(x1=%g) & ~%s & ~%s' % (x0 + 0.25, wa, wb)
    return room('west_bed', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', '%s | %s' % (wa, wb), 0.45), ('extwall', ext, 0.30), ('slabedge', 'B(x1=3.5, z1=0.25)', 0.25)],
                [('window', '%s | %s' % (wa, wb), 0.35), ('extwall', ext, 0.15), ('person', 'B(5.6,10.9,16.2,21.9,1.8,2.8)', 0.35),
                 ('floorsun', 'B(x1=5, y0=12, y1=21, z1=0.25)', 0.15)],
                top=9.0,
                occ='B(%g,%g,%g,%g,0.33,5.6)' % (x0 + 3.3, x1 - 1, y0 + 1, y1 - 1),
                zones={'bed': 'B(5.6,10.9,16.2,22.4,1.8,3.5)'})

# ---------------------------------------------------------------- living room + loft
# living x 16.66-31.12, loft over the master bath x 31.12-42.5 at floor 10.052, y 22.87-34.62 both, vault above.
# Supplies on the living north wall at z 9.49 blowing south: 10x6 at x 23.99 (58 CFM), 12x6 at x 26.66 (60 CFM; x 29.32 until the stair, 12/22/2026).
# Loft: 12x6 low sidewall register on its north wall at x 35.99, z 11.05 blowing south, 77 CFM (a 12x4 floor register at y 24.6 until 12/23/2026). No return today.
# Barn doors (6 ft pair, clerestory wall y 34.62, x 21.17-27.17) and the hall 1 pocket door (west wall y 23.7-26.2).
# Clerestory windows 4-6 (living) and 7-8 (loft) z 16.05-18.95 on the south wall; loft window east wall y 26.7-30, z 13.7-16.4.
# Loft stair (12/21/2026, ledge_geom.py): 13 oak treads 30 in wide, 1 3/4 in off the north wall, first nosing x 20.499, 7.45 in going,
# 8.616 in risers, 8.5 in deep; drawn one 3 in cell thick under each tread top. The corner ledge's deck and frame, x 28.57 to the loft edge.
# The single centre tube stringer is left out (4 in, sloped). Soraya L couch (config.toml couch): seat block 21 in high, backs to 41 in.
_SY0, _SY1 = 22.918 + 1.75 / 12, 22.918 + 31.75 / 12
STAIR = [[20.499 + k * 7.45 / 12, _SY0, (k + 1) * 8.616 / 12 - 0.25, 20.499 + (k * 7.45 + 8.5) / 12, _SY1, (k + 1) * 8.616 / 12] for k in range(13)] + \
        [[28.57, 22.918, 9.68, 31.12, 25.88, 10.052]]
COUCH = [[24.45, 23.04, -1, 31.07, 26.37, 1.75], [27.74, 26.37, -1, 31.07, 33.6, 1.75],      # seats
         [24.45, 23.04, 1.75, 31.07, 23.7, 3.42], [30.4, 23.7, 1.75, 31.07, 33.6, 3.42]]       # backs
def living(mode, lay):
    x0, y0, x1, y1 = 16.66, 22.87, 42.5, 34.62
    # 12/22/2026: the loft stair runs up the north wall to a corner ledge; living 2's register moved west of the ledge (make_equipment
    # XLV), CFMs from duct_balance.py with the new runs.
    # lay ending in 'U' (owner, 12/22/2026, cooling drafts): both north wall registers' blades tipped up 15 degrees
    tip = lay.endswith('U'); lay = lay[:-1] if tip else lay
    # 12/23/2026: living runs come straight out of the trunk (CFMs from duct_balance.py); the loft register moved from the floor at
    # y 24.6 to a LOW sidewall register on the loft's north wall, 1 ft above the loft floor, blowing south (owner).
    sup = [dict(name='sup_l1', wall='N', at=[23.99, y0, 9.49], size=[10, 6], cfm=63.0, ak=0.72),
           dict(name='sup_l2', wall='N', at=[26.66, y0, 9.49], size=[12, 6], cfm=62.0, ak=0.72),
           dict(name='sup_loft', wall='N', at=[35.99, y0, 11.052], size=[12, 6], cfm=77.0, ak=0.72)]
    if tip:
        for g in sup[:2]: g['dir'] = [0, 1, 0.268]
    q = sum(s['cfm'] for s in sup)
    if lay == 'open':        # barn doors open: the whole opening is a pressure outlet to the dining room
        r = [dict(name='barn', wall='S', at=[24.17, y1, 3.85], size=[72, 92], pressure=True, cfm=0.0)]
    elif lay == 'closed':    # doors shut: the gaps (under and between the barn leaves, around the pocket door)
        r = [dict(name='barn_gap', wall='S', at=[24.17, y1, 1.5 / 12], size=[72, 3], pressure=True, cfm=0.0),
             dict(name='barn_mid', wall='S', at=[24.17, y1, 3.85], size=[3, 90], pressure=True, cfm=0.0),
             dict(name='pocket_gap', wall='W', at=[x0, 24.97, 1.5 / 12], size=[30, 3], pressure=True, cfm=0.0)]
    else:                    # 'transfer': doors shut plus a lined transfer grille high on the north wall into the attic
        r = [dict(name='xfer', wall='N', at=[19.5, y0, 11.5], size=[24, 12], cfm=q * 0.85),
             dict(name='barn_gap', wall='S', at=[24.17, y1, 1.5 / 12], size=[72, 3], pressure=True, cfm=0.0),
             dict(name='pocket_gap', wall='W', at=[x0, 24.97, 1.5 / 12], size=[30, 3], pressure=True, cfm=0.0)]
    cl = '(B(y0=%g, z0=13.8) & (%s | %s | %s | %s | %s))' % (y1 - 0.4, win(17.71, 20.54, 0, 99, 16.05, 18.95), win(22.59, 25.41, 0, 99, 16.05, 18.95),
                                                         win(27.46, 30.29, 0, 99, 16.05, 18.95), win(32.34, 35.16, 0, 99, 16.05, 18.95), win(37.22, 40.03, 0, 99, 16.05, 18.95))
    lw = win(x1 - 0.4, 99, 26.7, 30.0, 13.67, 16.37)
    upper = 'B(y0=%g, z0=13.8) & ~%s' % (y1 - 0.4, cl)
    return room('living', [x0, y0, x1, y1], mode, lay, sup, r,
                [('glass', '%s | %s' % (cl, lw), 0.40), ('roof', '(z > ROOF(y) - 0.4)', 0.40), ('upperwall', upper, 0.20)],
                [('glass', '%s | %s' % (cl, lw), 0.35), ('roof', '(z > ROOF(y) - 0.4)', 0.20),
                 ('people', 'B(24.5,30.4,23.8,26.3,1.8,3.5) | B(27.8,30.4,26.3,33.5,1.8,3.5)', 0.25),
                 ('tv', 'B(16.7,17.3,28.6,32.7,3.0,6.0)', 0.10), ('loftpeople', 'B(33,41,27,33,10.3,12.5)', 0.10)],
                remove=[[31.12, 22.0, -1, 43.0, 35.0, 10.052]] + STAIR + COUCH, dx=3.0, iters=3000, np_=8,
                occ='B(17.66,30.62,23.87,33.62,0.33,5.6)',
                zones={'living': 'B(17.66,30.62,23.87,33.62,0.33,5.6)', 'couch': 'B(24.5,30.4,23.8,26.3,1.8,4.0) | B(27.8,30.4,26.3,33.5,1.8,4.0)',
                       'loft': 'B(32.0,41.5,23.87,33.62,10.38,15.65)'})



# ================================================================ the rest of the house (round 3, 12/6/2026)
# Grilles, CFMs (duct_balance.py "gets", dampers open) and glass from site/models/equipment.json and house.json.
def P_(name, wall, at, size, face=None):
    d = dict(name=name, wall=wall, at=at, size=size, pressure=True, cfm=0.0)
    if face is not None: d['face'] = face
    return d


def UC(name, wall, along, face, width=30):
    """door undercut (1-1/4 in) centred at 'along' on a wall plane"""
    at = [along, face, 1.25 / 12] if wall in ('N', 'S') else [face, along, 1.25 / 12]
    return P_(name, wall, at, [width, 1.5], face)


def occ_box(x0, y0, x1, y1, m=1.0):
    return 'B(%g,%g,%g,%g,0.33,5.6)' % (x0 + m, x1 - m, y0 + m, y1 - m)


def great(mode, lay='V'):
    # lay 'D': the five high supplies on the clerestory wall aimed 30 deg down; 'R': main return low; 'DR': both
    """kitchen, dining and entry/family (south vault) plus hall 1 (north vault) and the mudroom cubby, one air space"""
    x0, y0, x1, y1 = 0.5, 22.87, 42.6, 51.46
    CW0, CW1 = 34.62, 35.16                      # clerestory wall faces
    remove = [[0.5 - 1, 22.0, -1, 12.12, CW0, 30],          # utility, pantry, powder
              [16.66, 22.0, -1, 43.0, 33.12, 30],          # living room and master bath
              [16.66, 33.0, -1, 31.63, CW0, 30],           # living room south strip
              [31.63, 33.0, 7.75, 43.0, CW0, 30],          # loft floor over the cubby
              [0.0, CW0, -1, 12.17, CW1, 30], [16.21, CW0, -1, 31.63, CW1, 30], [42.17, CW0, -1, 43.0, CW1, 30],
              [12.17, CW0, 7.75, 16.21, CW1, 30], [31.63, CW0, 7.75, 42.17, CW1, 30]]   # clerestory wall, openings below 7.75
    sup = [dict(name='sup_k%d' % i, wall='N', face=CW1, at=[xx, CW1, 10.405], size=[14, 6], cfm=c, ak=0.72)
           for i, (xx, c) in enumerate(((2.656, 97.0), (6.656, 96.0), (10.656, 96.0)))]
    sup += [dict(name='sup_f%d' % i, wall='N', face=CW1, at=[xx, CW1, 9.495], size=[14, 6], cfm=93.0, ak=0.72)
            for i, xx in enumerate((31.989, 37.323))]
    if lay in ('D', 'DR'):
        for g in sup: g['dir'] = [0, 1, -0.577]
    q = sum(g['cfm'] for g in sup)
    rz = 1.2 if lay in ('R', 'DR') else 14.152       # 2 ft higher since 12/30/2026 (owner); R: the grille moved down to the floor on the same wall
    r = [dict(name='ret_main', wall='W', face=12.12, at=[12.12, 24.8, rz], size=[34, 20], cfm=q * 0.9),
         UC('uc_util', 'W', 24.9, 12.12), UC('uc_powder', 'W', 30.6, 12.12), UC('uc_living', 'E', 25.0, 16.66),
         UC('uc_linen', 'N', 14.2, 22.87), UC('uc_pantry', 'N', 2.1, CW1),
         P_('barn_gap', 'N', [24.17, CW1, 1.5 / 12], [72, 3], CW1)]
    glass = ' | '.join(['B(x1=0.8, y0=37.5, y1=41.4, z1=6.7)', 'B(x0=42.3, y0=37.5, y1=41.4, z1=6.7)',
                        'B(x0=42.3, y0=43.1, y1=48.9, z0=3.1, z1=8.0)', 'B(7.1,13.0,51.2,52,3.0,8.0)',
                        'B(17.9,29.7,51.2,52,0,8.0)', 'B(34.1,40.0,51.2,52,3.0,8.0)', 'B(12.84,15.66,34.0,34.7,16.0,19.0)'])
    ext = '(B(x1=0.8, y0=35.2) | B(x0=42.3, y0=35.2) | B(y0=51.2)) & ~(%s)' % glass
    slab = '(B(x1=3.5, y0=35.2) | B(x0=39.6, y0=35.2) | B(y0=48.5)) & B(z1=0.25)'
    roof = '(z > np.where(y < 34.9, ROOF(y), ROOFS(y)) - 0.35)'
    return room('great', [x0, y0, x1, y1], mode, lay, sup, r,
                [('glass', glass, 0.40), ('extwall', ext, 0.20), ('roof', roof, 0.20), ('slabedge', slab, 0.20)],
                [('glass', glass, 0.30), ('roof', roof, 0.15), ('extwall', ext, 0.10),
                 ('people', 'B(3.0,40.0,40.0,47.0,1.5,4.5)', 0.15), ('kitchen', 'B(1.0,15.0,35.2,38.0,0.3,3.0)', 0.10),
                 ('floorsun', 'B(7.0,40.0,46.5,51.4,-1,0.25)', 0.20)],
                top='both', remove=remove, dx=4.0, iters=3000, np_=8,
                occ='(B(1.5,41.6,36.2,50.5,0.33,5.6) | B(13.12,15.66,23.87,34.6,0.33,5.6))',
                zones={'kitchen': 'B(1.5,16.0,36.2,50.5,0.33,5.6)', 'dining': 'B(16.0,31.5,36.2,50.5,0.33,5.6)',
                       'family': 'B(31.5,41.6,36.2,50.5,0.33,5.6)', 'hall1': 'B(13.12,15.66,23.87,34.6,0.33,5.6)'})


def small(name, box, mode, top, sup, ret, heat, cool, remove=None, dx=2.0, iters=2500):
    x0, y0, x1, y1 = box
    return room(name, list(box), mode, 'V', sup, ret, heat, cool, top=top, remove=remove, dx=dx, iters=iters,
                occ=occ_box(x0, y0, x1, y1, 0.7 if min(x1 - x0, y1 - y0) < 7 else 1.0))


def S_(name, wall, at, size, cfm, face=None, dir_=None):
    d = dict(name=name, wall=wall, at=at, size=size, cfm=cfm, ak=0.72)
    if face is not None: d['face'] = face
    if dir_ is not None: d['dir'] = dir_
    return d


def R_(name, wall, at, size, cfm, face=None):
    d = dict(name=name, wall=wall, at=at, size=size, cfm=cfm)
    if face is not None: d['face'] = face
    return d


def rest(mode):
    out = []
    # hall bath: low supply in its stud bay stack on the hall wall, ERV exhaust valve high on the same wall
    w = win(17.63, 20.45, -1, 0.75, 6.13, 8.03)
    out.append(small('hall_bath', (16.1, 0.5, 22.7, 10.7), mode, 'roof',
                     [S_('sup', 'S', [20.07, 10.7, 1.0], [10, 6], 34.0)],
                     [R_('exh', 'S', [21.9, 10.7, 11.68], [8, 8], 20.0), UC('ucut', 'S', 18.0, 10.7)],
                     [('window', w, 0.25), ('nwall', 'B(y1=0.75) & ~%s' % w, 0.25), ('roof', ROOFSEL, 0.30), ('slabedge', 'B(y1=3.5, z1=0.25)', 0.20)],
                     [('roof', ROOFSEL, 0.35), ('window', w, 0.15), ('person', 'B(18.0,20.0,4.0,6.0,0.5,5.5)', 0.25), ('nwall', 'B(y1=0.75)', 0.25)]))
    # master bath under the loft (9 ft flat), inside faces from A-11 (x 31.58-42.50, y 22.87-32.82): the only door is the
    # closet's on the north wall. Inside it (owner, 12/6/2026: air was going through the shower wall) the shower's west
    # wall (x 38.12-38.41) with its full height walk in opening (y 23.95-26.95), and the water closet's north wall
    # (y 28.95-29.41) with its pocket door (x 34.37-37.04) taken as open, 83 in head. Exhausts: over the shower and,
    # since PR 168, over the front of the toilet, 20 CFM each all the time.
    out.append(small('master_bath', (31.58, 22.87, 42.5, 32.82), mode, 9.0,
                     [S_('sup', 'top', [34.656, 27.6, 9.0], [10, 6], 42.0)],
                     [R_('exh', 'top', [39.989, 28.9, 9.0], [8, 8], 20.0), R_('exh_wc', 'top', [33.623, 31.1, 9.0], [6, 6], 20.0),
                      UC('uc_closet', 'N', 35.7, 22.87)],
                     [('ewall', 'B(x0=42.25)', 0.6), ('slabedge', 'B(x0=39.5, z1=0.25)', 0.4)],
                     [('people', 'B(33.0,36.0,25.0,28.0,0.5,5.5)', 0.4), ('lights', 'B(z0=8.6)', 0.3), ('ewall', 'B(x0=42.25)', 0.3)],
                     remove=[[38.12, 22.0, -1, 38.41, 23.95, 30], [38.12, 26.95, -1, 38.41, 33.0, 30],      # shower west wall
                             [31.0, 28.95, -1, 34.37, 29.41, 30], [37.04, 28.95, -1, 38.41, 29.41, 30],    # water closet wall
                             [34.37, 28.95, 83 / 12, 37.04, 29.41, 30]]))                                  # over its door
    out.append(small('powder', (5.6, 29.03, 12.12, 34.62), mode, 9.0,
                     [S_('sup', 'top', [9.5, 29.6, 9.0], [8, 6], 16.0)],
                     [R_('exh', 'top', [6.656, 32.2, 9.0], [6, 6], 20.0), UC('ucut', 'E', 30.6, 12.12)],
                     [('walls', 'B(x1=5.85) | B(y0=34.37)', 0.7), ('ceiling', 'B(z0=8.75)', 0.3)],
                     [('person', 'B(6.5,8.5,31.0,33.5,0.5,5.5)', 0.5), ('lights', 'B(z0=8.6)', 0.5)]))
    out.append(small('pantry', (0.5, 29.03, 5.6, 34.62), mode, 9.0,
                     [S_('sup', 'top', [2.656, 31.0, 9.0], [10, 6], 24.0)],
                     [UC('ucut', 'S', 2.1, 34.62)],
                     [('wwall', 'B(x1=0.75)', 0.6), ('slabedge', 'B(x1=3.0, z1=0.25)', 0.4)],
                     [('freezer', 'B(3.5,5.4,30.0,32.0,0.2,2.8)', 0.6), ('wwall', 'B(x1=0.75)', 0.4)]))
    out.append(small('utility', (0.5, 22.87, 12.12, 29.03), mode, 9.0,
                     [S_('sup', 'top', [3.1, 26.41, 9.0], [8, 6], 19.0)],
                     [R_('litter', 'top', [6.656, 23.3, 9.0], [6, 6], 20.0), UC('ucut', 'E', 24.9, 12.12),
                      P_('xfer', 'top', [9.7, 27.3, 9.0], [12, 12])],
                     [('wwall', 'B(x1=0.75)', 0.6), ('slabedge', 'B(x1=3.0, z1=0.25)', 0.4)],
                     [('equipment', 'B(1.0,4.0,23.5,28.5,0.2,5.0)', 0.6), ('wwall', 'B(x1=0.75)', 0.4)]))
    # bedroom hall (hall 2) with the linen alcove, every door shut
    out.append(small('bed_hall', (12.12, 10.95, 30.25, 22.87), mode, 9.0,
                     [S_('sup_a', 'top', [14.656, 17.8, 9.0], [8, 6], 18.0), S_('sup_b', 'top', [19.989, 13.8, 9.0], [8, 6], 19.0)],
                     [UC('uc_bed2', 'N', 14.3, 10.95), UC('uc_bath', 'N', 18.0, 10.95), UC('uc_study', 'N', 24.85, 10.95),
                      UC('uc_west', 'W', 13.0, 12.12), UC('uc_master', 'E', 13.0, 30.25), UC('uc_laundry', 'S', 21.4, 15.03),
                      UC('uc_linen', 'E', 20.6, 16.66), UC('uc_hall1', 'S', 14.2, 22.87)],
                     [('ceiling', 'B(z0=8.75)', 1.0)], [('ceiling', 'B(z0=8.75)', 0.6), ('lights', 'B(z0=8.4)', 0.4)],
                     remove=[[16.66, 15.03, -1, 31.0, 23.0, 30]]))
    out.append(small('laundry', (16.66, 15.03, 31.12, 22.87), mode, 9.0,
                     [S_('sup', 'top', [27.989, 19.0, 9.0], [10, 6], 38.0)],
                     [UC('uc_hall', 'N', 21.4, 15.03), UC('uc_linen', 'W', 20.6, 16.66), UC('uc_closet', 'E', 16.8, 31.12)],
                     [('ceiling', 'B(z0=8.75)', 1.0)],
                     [('dryer', 'B(17.0,22.0,15.3,17.5,0.2,3.2)', 0.6), ('ceiling', 'B(z0=8.75)', 0.4)]))
    out.append(small('master_closet', (31.12, 15.49, 42.5, 22.87), mode, 9.0,
                     [S_('sup', 'top', [38.656, 19.2, 9.0], [6, 10], 33.0)],   # east bay over the open floor (owner, 12/7/2026; was over the west shelving at x 33.16)
                     [UC('uc_bed', 'N', 35.6, 15.49), UC('uc_laundry', 'W', 16.8, 31.12), UC('uc_bath', 'S', 35.7, 22.87)],
                     [('ewall', 'B(x0=42.25)', 0.6), ('slabedge', 'B(x0=39.5, z1=0.25)', 0.4)],
                     [('ewall', 'B(x0=42.25)', 0.5), ('ceiling', 'B(z0=8.75)', 0.5)]))
    # northwest closets (north bedroom and west bedroom closets): vaulted, corner, high sidewall supplies
    out.append(small('nw_closet_n', (0.5, 0.5, 5.9, 5.5), mode, 'roof',
                     [S_('sup', 'S', [4.7, 5.5, 10.25], [10, 6], 35.0)],
                     [UC('ucut', 'E', 3.0, 5.9)],
                     [('nwall', 'B(y1=0.75)', 0.3), ('wwall', 'B(x1=0.75)', 0.3), ('roof', ROOFSEL, 0.2), ('slabedge', 'B(z1=0.25) & (B(x1=2.5) | B(y1=2.5))', 0.2)],
                     [('roof', ROOFSEL, 0.5), ('nwall', 'B(y1=0.75)', 0.25), ('wwall', 'B(x1=0.75)', 0.25)]))
    out.append(small('nw_closet_w', (0.5, 5.5, 5.9, 10.9), mode, 'roof',
                     [S_('sup', 'S', [3.3, 10.9, 11.0], [10, 6], 30.0)],
                     [UC('ucut', 'S', 3.04, 10.9)],
                     [('wwall', 'B(x1=0.75)', 0.5), ('roof', ROOFSEL, 0.25), ('slabedge', 'B(z1=0.25) & B(x1=2.5)', 0.25)],
                     [('roof', ROOFSEL, 0.5), ('wwall', 'B(x1=0.75)', 0.5)]))
    return out

# ================================================================ ERV blended in (round 4, 12/6/2026)
# The ERV (Broan B210E75RT) puts about 80 CFM of fresh air into the supply trunk past the heat pump. Recovery about 70%
# (ASSUMED), so at the 3 F design it enters at about 52 F, at 89 F about 76 F.
#   heat / cool: the heat pump running, every register 1448/1368 = 1.058 times the air, supply +22.6 F / -18.6 F.
#   vent: heat pump satisfied, the blower on its fan only speed with the ERV (interlocked), ASSUMED 45% of full flow
#         (about 615 CFM, 80 of it fresh): every register 0.45 times its air at about 2.5 F under the room (winter).
#         The room is held steady by its people, lights and sun (the cooling case heat sources).
ERV = {'heat': (1.058, 22.6), 'cool': (1.058, -18.6), 'vent': (0.45, -2.5)}
FIXED = ('exh', 'litter')                   # ERV exhaust pick ups keep their own flow


def erv(fn, mode, *a, tag=''):
    base = 'heat' if mode == 'heat' else 'cool'
    s = fn(base, *a)
    k, dT = ERV[mode]
    for g in s['supplies']: g['cfm'] *= k
    for g in s['returns']:
        if not g.get('pressure') and not g['name'].startswith(FIXED): g['cfm'] *= k
    q = sum(g['cfm'] for g in s['supplies'])
    W = 1.08 * q * abs(dT) * BTU
    tot = sum(abs(x['W']) for x in s['sources'])
    for x in s['sources']: x['W'] = abs(x['W']) / tot * W * (-1 if mode == 'heat' else 1)
    s['dT'] = dT; s['mode'] = mode; s['layout'] = 'E' + tag; s['name'] = '%s_E%s_%s' % (s['room'], tag, mode)
    return s


for mode in ('heat', 'cool'):
    for lay in ('V', 'H', 'L', 'S'):
        specs += [north_bed(mode, lay), study(mode, lay), master(mode, lay), west_bed(mode, lay)]
    specs.append(study(mode, 'W'))
    specs.append(great(mode))
    specs += [north_bed(mode, 'S0'), study(mode, 'S0'), master(mode, 'S0'), west_bed(mode, 'S0'), west_bed(mode, 'D'), great(mode, 'D'), great(mode, 'R'), great(mode, 'DR')]
    specs += rest(mode)
    for lay in ('closed', 'open', 'transfer'):
        specs.append(living(mode, lay))
for mode in ('heat', 'cool', 'vent'):
    for fn in (north_bed, study, master, west_bed):
        specs.append(erv(fn, mode, 'V'))
    specs.append(erv(living, mode, 'closed'))
    specs.append(erv(great, mode))
    for k in range(10):
        specs.append(erv(lambda m, k=k: rest(m)[k], mode))
# ceiling fans (equipment.json fan_*): blade centre, the chosen fan's blade sweep, and its LOWEST speed (owner, 12/7/2026:
# the fans will run slow, for gentle mixing). Winter (heat, vent): reverse, blowing up; summer (cool): forward, down.
# Disk speed v = 0.7 x the rated low speed CFM / blade disk area: the rated CFM is measured under the fan and includes air
# the jet pulls along, so the flow through the blades themselves is taken as 70% of it (ASSUMED).
#   Minka Aire Simple 44 (F786): 1,626 CFM, 3.7 W low  -> 0.55 m/s   (north bedroom, west bedroom, study)
#   Minka Aire Concept IV 54 (F465L): low speed CFM not published, taken as 1,700 (ASSUMED) -> 0.38 m/s (master)
#   Minka Aire Dyno XL 60 (F1001): 1,807 CFM, 3.2 W low -> 0.33 m/s   (living room)
#   Minka Aire Barn 65 (F864L, 10 blades): 3,364 CFM, 4.9 W low -> 0.52 m/s   (dining, owner 12/8/2026)
# Before 12/7/2026 the fan on runs used the modelled sizes (52, 44, 48, 42, 60, 60 in) at 0.55 m/s up in winter and
# 1.2 m/s down in summer (about a medium speed).
LOW_CFM = {44: 1626.0, 54: 1700.0, 60: 1807.0, 65: 3364.0}
def v_low(d):
    return round(0.7 * LOW_CFM[d] * 0.000471947 / (math.pi * (d * 0.0254 / 2) ** 2), 3)
FANS = {'master': ([37.001, 7.803, 8.50], 54), 'north_bed': ([10.914, 5.574, 8.50], 44), 'west_bed': ([6.16, 16.678, 8.15], 44),
        'study': ([27.4, 5.6, 8.50], 44), 'living': ([23.89, 28.75, 12.5], 60), 'great': ([23.9, 43.3, 9.0], 65)}


def with_fan(fn, mode, *a, tag=''):
    s = erv(fn, mode, *a, tag=tag)
    at, d = FANS[s['room']]
    up = mode in ('heat', 'vent')
    s['fans'] = [dict(name='fan0', at=at, dia_in=d, v=v_low(d), dir=1 if up else -1)]
    s['layout'] += 'F'; s['name'] = '%s_%s_%s' % (s['room'], s['layout'], mode)
    return s


# heating first variants between heat pump cycles (fan and ERV only), round 5
for fn in (north_bed, study, master, west_bed):
    for lay in ('S', 'S0'):
        specs.append(erv(fn, 'vent', lay, tag=lay))
specs.append(erv(west_bed, 'vent', 'D', tag='D'))
for lay in ('D', 'R', 'DR'):
    specs.append(erv(great, 'vent', lay, tag=lay))

# final layout (round 6, 12/7/2026): the three swapped rooms as built, and every room with a ceiling fan, fan off and on
FINAL = []
for mode in ('heat', 'cool', 'vent'):
    for fn in (north_bed, study, master):
        FINAL += [erv(fn, mode, 'B', tag='B'), with_fan(fn, mode, 'B', tag='B')]
    FINAL += [with_fan(west_bed, mode, 'V'), with_fan(living, mode, 'closed'), with_fan(great, mode)]
# registers tipped up 15 degrees in the living room, cooling only (owner, 12/22/2026)
specs += [erv(living, 'cool', 'closedU', tag='U'), with_fan(living, 'cool', 'closedU', tag='U')]
specs += FINAL

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for s in specs:
        json.dump(s, open(os.path.join(OUT, s['name'] + '.json'), 'w'), indent=1)
    print(len(specs), 'specs:', ' '.join(s['name'] for s in specs))
