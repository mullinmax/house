#!/usr/bin/env python3
"""Pack a finished case into results/<case>/: metrics.json and slices.npz (cells on a few planes) for the pictures."""
import json, os, re, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from foamio import read_internal
from meshgeo import geometry
case, out = sys.argv[1], sys.argv[2]
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case); n = len(V)
times = sorted([d for d in os.listdir(case) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)[-6:]
U = np.mean([read_internal(os.path.join(case, t, 'U'), n) for t in times], axis=0)
T = np.mean([read_internal(os.path.join(case, t, 'T'), n) for t in times], axis=0)
at = sorted([d for d in os.listdir(os.path.join(case, 'age')) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)
A = read_internal(os.path.join(case, 'age', at[-1], 'T'), n)
x, y, z = C[:, 0] / F, -C[:, 1] / F, C[:, 2] / F
h = spec['dx_in'] / 12 * 0.55
planes = [('x', g['at'][0]) for g in spec['supplies'] + spec['returns'] if g['wall'] in ('N', 'S', 'top', 'plane')]
planes += [('y', g['at'][1]) for g in spec['supplies'] + spec['returns'] if g['wall'] in ('E', 'W', 'top', 'plane')]
x0, y0, x1, y1 = spec['box']
planes += [('y', (y0 + y1) / 2), ('x', (x0 + x1) / 2), ('z', 0.5), ('z', 2.0), ('z', 3.6), ('z', 5.6)]
if spec['room'] == 'living':
    planes += [('z', 10.5), ('z', 12.0), ('z', 13.6)]
os.makedirs(out, exist_ok=True)
arr = {}
seen = set()
for ax, v in planes:
    key = '%s%.2f' % (ax, v)
    if key in seen: continue
    seen.add(key)
    c = {'x': x, 'y': y, 'z': z}[ax]
    # snap to the nearest cell-centre plane
    cand = c[np.abs(c - v) < 2 * h]
    if not len(cand): continue
    v2 = cand[np.argmin(np.abs(cand - v))]
    m = np.abs(c - v2) < 1e-3
    arr[key] = np.stack([x[m], y[m], z[m], (T[m] - 273.15) * 1.8 + 32, U[m, 0], -U[m, 1], U[m, 2], A[m]], axis=1).astype(np.float32)
np.savez_compressed(os.path.join(out, 'slices.npz'), **arr)
shutil.copy(os.path.join(case, 'metrics.json'), os.path.join(out, 'metrics.json'))
shutil.copy(os.path.join(case, 'case.json'), os.path.join(out, 'case.json'))
for f in ('log.fixdir', 'log.zones', 'log.age'):
    if os.path.exists(os.path.join(case, f)): shutil.copy(os.path.join(case, f), os.path.join(out, f))
r = open(os.path.join(case, 'log.solver')).read()
res = re.findall(r'Solving for (Ux|T|p_rgh), Initial residual = ([\d.e+-]+)', r)
open(os.path.join(out, 'residuals.txt'), 'w').write('\n'.join('%s %s' % a for a in res[-30:]))
print('exported', case, list(arr))
