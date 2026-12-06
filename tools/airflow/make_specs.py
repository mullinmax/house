#!/usr/bin/env python3
"""Write every room spec. Model feet: x east, y south, z up (slab top 0). Positions from site/models/equipment.json,
house.json and config.toml (12/5/2026). CFMs are the duct_balance.py deliveries with dampers open."""
import json, os, sys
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
def study(mode, lay):
    q = 94.0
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
    else:
        r = rets(q, [(hi, 0.90)], ucut)
    w = win(25.63, 28.45, -1, y0 + 0.25, 3.63, 8.03)
    return room('study', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', w, 0.30), ('nwall', 'B(y1=%g) & ~%s' % (y0 + 0.25, w), 0.25), ('roof', ROOFSEL, 0.30),
                 ('slabedge', 'B(y1=%g, z1=0.25)' % (y0 + 3), 0.15)],
                [('pc', 'B(29.3,30.9,1.0,3.0,0.3,1.8)', 0.40), ('monitors', 'B(26.5,30.5,0.8,1.6,2.6,4.0)', 0.20),
                 ('person', 'B(27.5,29.0,3.0,4.5,1.5,4.5)', 0.15), ('roof', ROOFSEL, 0.15), ('window', w, 0.10)],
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
    else:
        r = rets(q, [(dict(wall='S', at=[41.0, y1, 12.0], size=[20, 8]), 0.88)], ucut)
    wn = win(34.09, 39.91, -1, y0 + 0.25, 2.13, 8.03)
    we = win(x1 - 0.25, 99, 4.89, 10.71, 6.13, 8.03)
    ext = '(B(y1=%g) | B(x0=%g)) & ~%s & ~%s' % (y0 + 0.25, x1 - 0.25, wn, we)
    return room('master', [x0, y0, x1, y1], mode, lay, sup, r,
                [('window', '%s | %s' % (wn, we), 0.35), ('extwall', ext, 0.25), ('roof', ROOFSEL, 0.25),
                 ('slabedge', '(B(y1=%g) | B(x0=%g)) & B(z1=0.25)' % (y0 + 3, x1 - 3), 0.15)],
                [('window', '%s | %s' % (wn, we), 0.20), ('extwall', ext, 0.10), ('roof', ROOFSEL, 0.30),
                 ('people', 'B(36.5,41.0,2.5,9.0,1.8,2.8)', 0.30), ('floorsun', 'B(x0=39, y1=12, z1=0.25)', 0.10)],
                remove=[[30.0, 0.0, -1, 31.1, 10.95, 30]],
                occ='B(%g,%g,%g,%g,0.33,5.6) & ~B(30.0,31.1,0,10.95)' % (x0 + 1, x1 - 3.3, y0 + 3.3, y1 - 1),
                zones={'bed': 'B(36.1,41.5,2.5,9.5,1.8,3.5)'})

# ---------------------------------------------------------------- west bedroom (model Bedroom 3), flat 9 ft ceiling
# x 0.5-12.12, y 10.95-22.41. Windows on the west wall y 12.12-14.94 and 18.12-20.94, z 2.13-8.03. Door on the east
# wall y 11.75-14.23. Supply 14x8 ceiling register at (3.99, 16.6), 114 CFM, ASSUMED 4 way. Returns two low 14x8 on the
# north wall at x 6.6 and 7.94 (78% ducted). Horizontal option: one ceiling return in the far (SE) corner.
def west_bed(mode, lay):
    q = 114.0
    x0, y0, x1, y1 = 0.5, 10.95, 12.12, 22.41
    cx, cy = 3.99, 16.6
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
# Supplies on the living north wall at z 9.49 blowing south: 10x6 at x 23.99 (59 CFM), 12x6 at x 29.32 (63 CFM).
# Loft: 12x4 floor register at (35.99, 24.6) blowing up, 80 CFM. No return today.
# Barn doors (6 ft pair, clerestory wall y 34.62, x 21.17-27.17) and the hall 1 pocket door (west wall y 23.7-26.2).
# Clerestory windows 4-6 (living) and 7-8 (loft) z 16.05-18.95 on the south wall; loft window east wall y 26.7-30, z 13.7-16.4.
def living(mode, lay):
    x0, y0, x1, y1 = 16.66, 22.87, 42.5, 34.62
    sup = [dict(name='sup_l1', wall='N', at=[23.99, y0, 9.49], size=[10, 6], cfm=59.0, ak=0.72),
           dict(name='sup_l2', wall='N', at=[29.32, y0, 9.49], size=[12, 6], cfm=63.0, ak=0.72),
           dict(name='sup_loft', wall='plane', at=[35.99, 24.6, 10.052], size=[12, 4], cfm=80.0, ak=0.72)]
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
                 ('people', 'B(22.0,30.9,23.1,26.2,1.2,3.0) | B(27.8,30.9,23.1,30.5,1.2,3.0)', 0.25),
                 ('tv', 'B(16.7,17.3,28.6,32.7,3.0,6.0)', 0.10), ('loftpeople', 'B(33,41,27,33,10.3,12.5)', 0.10)],
                remove=[[31.12, 22.0, -1, 43.0, 35.0, 10.052]], dx=3.0, iters=3000, np_=8,
                occ='B(17.66,30.62,23.87,33.62,0.33,5.6)',
                zones={'living': 'B(17.66,30.62,23.87,33.62,0.33,5.6)', 'couch': 'B(21.5,31.0,23.0,30.5,1.0,4.0)',
                       'loft': 'B(32.0,41.5,23.87,33.62,10.38,15.65)'})


for mode in ('heat', 'cool'):
    for lay in ('V', 'H', 'L', 'S'):
        specs += [north_bed(mode, lay), study(mode, lay), master(mode, lay), west_bed(mode, lay)]
    specs.append(study(mode, 'W'))
    for lay in ('closed', 'open', 'transfer'):
        specs.append(living(mode, lay))

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for s in specs:
        json.dump(s, open(os.path.join(OUT, s['name'] + '.json'), 'w'), indent=1)
    print(len(specs), 'specs:', ' '.join(s['name'] for s in specs))
