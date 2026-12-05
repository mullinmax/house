#!/usr/bin/env python3
"""Surface radiation, linearised, uniform view factors (the mean radiant temperature method used in building energy
models): each surface group (floor, ceiling, the four wall directions, loft floor) trades heat with the area weighted
mean of all of them at h_r = 5.2 W/m2K (emissivity 0.9 at 70 F). The surfaces are adiabatic in the flow model, so the
air in the cells against a surface stands in for its temperature. Sum of the sources is zero. Rewrites
constant/fvOptions with the envelope sources plus one source per group, under-relaxed against the last pass.
  rad.py case init   -> make the group cell sets (run before setsToZones)
  rad.py case        -> update the sources from the latest time"""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshgeo import geometry, read_points, read_faces, read_labels
from foamio import read_internal
HR = 5.2
case = sys.argv[1]
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case)
gfile = os.path.join(case, 'radgroups.npz')
if len(sys.argv) > 2 and sys.argv[2] == 'init':
    pm = os.path.join(case, 'constant', 'polyMesh')
    b = open(os.path.join(pm, 'boundary')).read()
    m = re.search(r'\n\s*walls\s*\{[^}]*?nFaces\s+(\d+);[^}]*?startFace\s+(\d+);', b)
    n, s0 = int(m.group(1)), int(m.group(2))
    P = read_points(os.path.join(pm, 'points')); Fc = read_faces(os.path.join(pm, 'faces'))
    own = read_labels(os.path.join(pm, 'owner'))
    q = np.array([Fc[i] for i in range(s0, s0 + n)])
    sf = 0.5 * np.cross(P[q[:, 2]] - P[q[:, 0]], P[q[:, 3]] - P[q[:, 1]])
    fc = P[q].mean(axis=1)
    oc = own[s0:s0 + n]
    x, y, z = fc[:, 0] / F, -fc[:, 1] / F, fc[:, 2] / F
    nrm = sf / np.linalg.norm(sf, axis=1)[:, None]
    A = np.linalg.norm(sf, axis=1)
    top = spec['top']
    ceil = (9.1624 + 0.31834 * (y - 0.5417)) if top == 'roof' else np.full(n, float(top))
    grp = np.full(n, '', dtype=object)
    is_ceil = z > ceil - 0.35
    grp[is_ceil] = 'ceiling'
    down = (nrm[:, 2] < -0.9) & ~is_ceil
    grp[down & (z < 0.1)] = 'floor'
    grp[down & (z >= 0.1)] = 'loftfloor'
    rest = grp == ''
    grp[rest & (nrm[:, 2] > 0.9)] = 'underside'          # bottom of a solid block (none in our rooms)
    rest = grp == ''
    # outward normals in OpenFOAM axes: +Y = north
    grp[rest & (nrm[:, 1] > 0.7)] = 'wallN'; grp[rest & (nrm[:, 1] < -0.7)] = 'wallS'
    grp[rest & (nrm[:, 0] > 0.7)] = 'wallE'; grp[rest & (nrm[:, 0] < -0.7)] = 'wallW'
    out = {}
    for g in sorted(set(grp) - {''}):
        mk = grp == g
        area = A[mk].sum() * (1.048 if g == 'ceiling' and top == 'roof' else 1.0)   # the stair steps stand for the slope
        if g == 'ceiling' and top == 'roof':
            area = A[mk & (nrm[:, 2] > 0.9)].sum() * 1.048
        cells = np.unique(oc[mk])
        out[g + '_cells'] = cells; out[g + '_area'] = np.array([area])
        with open(os.path.join(pm, 'sets', 'rad_' + g), 'w') as f:
            f.write('FoamFile { version 2.0; format ascii; class cellSet; location "constant/polyMesh/sets"; object rad_%s; }\n%d\n(\n' % (g, len(cells)))
            f.write('\n'.join(map(str, cells))); f.write('\n)\n')
        print(g, len(cells), 'cells', '%.2f m2' % area)
    np.savez(gfile, **out)
    sys.exit(0)

G = dict(np.load(gfile))
groups = sorted(k[:-6] for k in G if k.endswith('_cells'))
times = sorted([d for d in os.listdir(case) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)
T = read_internal(os.path.join(case, times[-1], 'T'), len(V))
Ti = {g: float((T[G[g + '_cells']] * V[G[g + '_cells']]).sum() / V[G[g + '_cells']].sum()) for g in groups}
Ai = {g: float(G[g + '_area'][0]) for g in groups}
Tm = sum(Ti[g] * Ai[g] for g in groups) / sum(Ai.values())
Q = {g: HR * Ai[g] * (Tm - Ti[g]) for g in groups}
hist = os.path.join(case, 'rad.json')
prev = json.load(open(hist))[-1]['Q'] if os.path.exists(hist) else {g: 0.0 for g in groups}
Q = {g: prev.get(g, 0.0) + 0.6 * (Q[g] - prev.get(g, 0.0)) for g in groups}
H = json.load(open(hist)) if os.path.exists(hist) else []
H.append(dict(time=times[-1], T={g: (Ti[g] - 273.15) * 1.8 + 32 for g in groups}, Tmrt=(Tm - 273.15) * 1.8 + 32, Q=Q))
json.dump(H, open(hist, 'w'), indent=1)
fo = 'FoamFile { version 2.0; format ascii; class dictionary; object fvOptions; }\n'
for s in spec.get('sources', []):
    fo += '%s { type scalarSemiImplicitSource; enabled true; scalarSemiImplicitSourceCoeffs { selectionMode cellZone; cellZone %s; volumeMode absolute; injectionRateSuSp { T (%.6e 0); } } }\n' % (s['name'], s['name'], s['W'] / (1.2 * 1005.0))
for g in groups:
    fo += 'rad_%s { type scalarSemiImplicitSource; enabled true; scalarSemiImplicitSourceCoeffs { selectionMode cellZone; cellZone rad_%s; volumeMode absolute; injectionRateSuSp { T (%.6e 0); } } }\n' % (g, g, Q[g] / (1.2 * 1005.0))
open(os.path.join(case, 'constant', 'fvOptions'), 'w').write(fo)
print('time', times[-1], 'Tmrt %.1f F' % H[-1]['Tmrt'], ' '.join('%s %.1fF %+.0fW' % (g, H[-1]['T'][g], Q[g]) for g in groups))
