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
    'north_bed': ('North bedroom', 'V'),
    'study': ('Study', 'V'),
    'master': ('Master bedroom', 'V'),
    'west_bed': ('West bedroom', 'V'),
    'living': ('Living room and loft, doors shut', 'closed'),
    'great': ('Kitchen, dining, family room and front hall', 'V'),
    'hall_bath': ('Hall bath', 'V'),
    'master_bath': ('Master bath', 'V'),
    'powder': ('Powder room', 'V'),
    'pantry': ('Pantry', 'V'),
    'utility': ('Utility room', 'V'),
    'bed_hall': ('Bedroom hall and linen', 'V'),
    'laundry': ('Laundry', 'V'),
    'master_closet': ('Master closet', 'V'),
    'nw_closet_n': ('North bedroom closet', 'V'),
    'nw_closet_w': ('West bedroom closet', 'V'),
}
os.makedirs(OUT, exist_ok=True)
index = dict(vmax=VMAX, note='Steady CFD (OpenFOAM) of each room with its doors shut, averaged into 6 in boxes. '
             'Heating: supply 25 F over the room; cooling: 20 F under.', rooms=[])
total = 0
for room, (label, lay) in SHOW.items():
    ent = dict(id=room, name=label, layout=lay)
    for mode in ('heat', 'cool'):
        case = '%s_%s_%s' % (room, lay, mode)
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
                         dims=[int(v) for v in g['dims']], T_range=[round(float(np.nanmin(T)), 1), round(float(np.nanmax(T)), 1)])
    if 'heat' in ent or 'cool' in ent: index['rooms'].append(ent)
json.dump(index, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
print('wrote %.0f kB' % (total / 1024))
