#!/usr/bin/env python3
"""cellSets for the heat sources (python selectors in model feet) from the mesh geometry."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshgeo import geometry
case = sys.argv[1]
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case)
x, y, z = C[:, 0] / F, -C[:, 1] / F, C[:, 2] / F
os.makedirs(os.path.join(case, 'constant/polyMesh/sets'), exist_ok=True)
INF = 1e9
def B(x0=-INF, x1=INF, y0=-INF, y1=INF, z0=-INF, z1=INF):
    return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1) & (z >= z0) & (z <= z1)
ROOF = lambda yy: 9.1624 + 0.31834 * (yy - 0.5417)
from geom import ROOFS
NS = {'x': x, 'y': y, 'z': z, 'np': np, 'B': B, 'ROOF': ROOF, 'ROOFS': ROOFS}
def mask(sel):
    return np.asarray(eval(sel, NS), bool) & np.ones(len(x), bool)
def write_set(name, ids):
    with open(os.path.join(case, 'constant/polyMesh/sets', name), 'w') as f:
        f.write('FoamFile { version 2.0; format ascii; class cellSet; location "constant/polyMesh/sets"; object %s; }\n%d\n(\n' % (name, len(ids)))
        f.write('\n'.join(map(str, ids))); f.write('\n)\n')
from fans import selector as fan_sel
for f in spec.get('fans', []):
    ids = np.nonzero(mask(fan_sel(f)))[0]
    assert len(ids), f['name']
    write_set(f['name'], ids)
    print(f['name'], len(ids), 'fan disk cells')
for s in spec.get('sources', []):
    ids = np.nonzero(mask(s['sel']))[0]
    assert len(ids), s['name']
    write_set(s['name'], ids)
    print(s['name'], len(ids), '%.3f m3' % V[ids].sum(), '%.0f W' % s['W'])
