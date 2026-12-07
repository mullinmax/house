#!/usr/bin/env python3
"""Pack results/<case>/grid.npz into small binaries for the walkthrough's Air mixing layer (site/models/airflow/).
One file per room and season: a bit mask of the 6 in boxes that are air (x fastest, then y, then z; low bit first), then
for the air boxes only, u, v, w as signed bytes on a square root scale (VMAX ft/s at 127) and temperature as an
unsigned byte (50 F + (b - 1) / 4). index.json lists each grid's origin
(plan feet), box size and dimensions.   python3 tools/airflow/make_web_grids.py"""
import json, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'site', 'models', 'airflow')
VMAX = 8.0                    # ft/s at full scale (supply jets are about 5 ft/s)
# The layout shown for each room: the one the design uses (see README / the airflow report)
SHOW = {
    'north_bed': ('North bedroom', 'EB'),          # EB: supply low, return high, as built 12/7/2026
    'study': ('Study', 'EB'),
    'master': ('Master bedroom', 'EB'),
    'west_bed': ('West bedroom', 'E'),
    'living': ('Living room and loft, doors shut', 'E'),
    'great': ('Kitchen, dining, family room and front hall', 'E'),
    'hall_bath': ('Hall bath', 'E'),
    'master_bath': ('Master bath', 'E'),
    'powder': ('Powder room', 'E'),
    'pantry': ('Pantry', 'E'),
    'utility': ('Utility room', 'E'),
    'bed_hall': ('Bedroom hall and linen', 'E'),
    'laundry': ('Laundry', 'E'),
    'master_closet': ('Master closet', 'E'),
    'nw_closet_n': ('North bedroom closet', 'E'),
    'nw_closet_w': ('West bedroom closet', 'E'),
}
# rooms with a ceiling fan also get a fan on grid per season ('<mode>_fan'), case <room>_<layout>F_<mode>: winter
# (heat, fan and ERV only) reverse on low, blowing up; summer (cool) forward, blowing down
FAN = {'north_bed': 'EBF', 'study': 'EBF', 'master': 'EBF', 'west_bed': 'EF', 'living': 'EF', 'great': 'EF'}


def supplies(case):
    """The case's supply grilles for the layer's dot spawner: centre on the grille face (plan ft), the face's two
    half widths (ft, along x/y/z), the way the air leaves (unit vector into the room) and the CFM."""
    spec = json.load(open(os.path.join(HERE, 'results', case, 'case.json')))['spec']
    x0, y0, x1, y1 = spec['box']
    out = []
    for g in spec.get('supplies', []):
        cx, cy, cz = g['at']; w, h = g['size'][0] / 24, g['size'][1] / 24
        wall = g['wall']
        if wall in ('N', 'S'):
            cy = g.get('face', y0 if wall == 'N' else y1); half = [w, 0, h]
        elif wall in ('E', 'W'):
            cx = g.get('face', x1 if wall == 'E' else x0); half = [0, w, h]
        else:
            half = [w, h, 0]
        d = g.get('dir') or {'N': (0, 1, 0), 'S': (0, -1, 0), 'E': (-1, 0, 0), 'W': (1, 0, 0), 'top': (0, 0, -1),
                             'roof': (0, 0, -1), 'bottom': (0, 0, 1), 'plane': (0, 0, 1)}[wall]
        L = sum(v * v for v in d) ** 0.5
        out.append(dict(at=[round(cx, 3), round(cy, 3), round(cz, 3)], half=[round(v, 3) for v in half],
                        dir=[round(v / L, 3) for v in d], cfm=round(g['cfm'], 1)))
    return out


os.makedirs(OUT, exist_ok=True)
index = dict(vmax=VMAX, note='Steady CFD (OpenFOAM) of each room with its doors shut, averaged into 6 in boxes. '
             'ERV blended in. Heating: supply 22.6 F over the room; cooling: 18.6 F under; ventilation only: '
             'blower on its fan speed (45%) with the ERV, 2.5 F under the room in winter. <mode>_fan: the ceiling fan on '
             '(winter reverse low, summer forward down).', rooms=[])
total = 0
for room, (label, lay) in SHOW.items():
    ent = dict(id=room, name=label, layout=lay)
    for mode, lay_ in [(m, lay) for m in ('heat', 'cool', 'vent')] + ([(m + '_fan', FAN[room]) for m in ('heat', 'cool', 'vent')] if room in FAN else []):
        case = '%s_%s_%s' % (room, lay_, mode.replace('_fan', ''))
        if not os.path.exists(os.path.join(HERE, 'results', case, 'grid.npz')):
            print('missing', case); continue
        g = np.load(os.path.join(HERE, 'results', case, 'grid.npz'))
        air = g['air']
        def q(a):
            s = np.sign(a) * np.sqrt(np.clip(np.abs(a) / VMAX, 0, 1)) * 127
            return np.where(air, np.round(s), 0).astype(np.int8)
        t = np.where(air, np.clip(np.round((np.nan_to_num(g['T'], nan=50) - 50) * 4) + 1, 1, 255), 0).astype(np.uint8)
        a = air.ravel()
        buf = np.packbits(a, bitorder='little').tobytes() + b''.join(arr.ravel()[a].tobytes() for arr in (q(g['u']), q(g['v']), q(g['w']), t))
        fn = '%s_%s.bin' % (room, mode)
        open(os.path.join(OUT, fn), 'wb').write(buf)
        total += len(buf)
        T = g['T'][air]
        ent[mode] = dict(file=fn, case=case, origin=[round(float(v), 4) for v in g['origin']], step=float(g['step']),
                         dims=[int(v) for v in g['dims']], T_range=[round(float(np.nanmin(T)), 1), round(float(np.nanmax(T)), 1)],
                         sup=supplies(case))
    if any(m in ent for m in ('heat', 'cool', 'vent')): index['rooms'].append(ent)
json.dump(index, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
print('wrote %.0f kB' % (total / 1024))
