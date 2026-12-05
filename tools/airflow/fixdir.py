#!/usr/bin/env python3
"""Angled supplies (spec 'dir'): fixed velocity whose normal component carries the cfm through the snapped patch,
and report every patch's real area against the spec."""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshgeo import read_points, read_faces
case = sys.argv[1]
J = json.load(open(os.path.join(case, 'case.json'))); spec = J['spec']
pm = os.path.join(case, 'constant', 'polyMesh')
b = open(os.path.join(pm, 'boundary')).read()
P = read_points(os.path.join(pm, 'points')); Fc = read_faces(os.path.join(pm, 'faces'))
def patch(name):
    m = re.search(r'\n\s*%s\s*\{[^}]*?nFaces\s+(\d+);[^}]*?startFace\s+(\d+);' % re.escape(name), b)
    n, s0 = int(m.group(1)), int(m.group(2))
    sf = np.array([0.5 * np.cross(P[f[2]] - P[f[0]], P[f[3]] - P[f[1]]) for f in Fc[s0:s0 + n]])
    return n, sf
U = open(os.path.join(case, '0', 'U')).read()
for g in spec['supplies'] + spec['returns']:
    n, sf = patch(g['name'])
    A = np.linalg.norm(sf, axis=1).sum()
    nominal = g['size'][0] * g['size'][1] * (g.get('ak', 0.72) if g in spec['supplies'] else 1.0) * (0.0254 ** 2)
    print('%-10s faces %3d area %.4f m2 (target %.4f) %s' % (g['name'], n, A, nominal, 'cfm %.1f' % g['cfm']))
    if n == 0: raise SystemExit('empty patch ' + g['name'])
    if g in spec['supplies'] and g.get('dir') is not None:
        nrm = -sf.sum(axis=0) / np.linalg.norm(sf.sum(axis=0))       # into the room (face normals point out)
        d = np.array([g['dir'][0], -g['dir'][1], g['dir'][2]], float); d /= np.linalg.norm(d)
        q = g['cfm'] * 0.000471947
        vn = q / A
        cosv = float(d.dot(nrm))
        v = vn / cosv * d
        U = U.replace('type fixedValue; value uniform (0 0 0); // DIR %s' % g['name'],
                      'type fixedValue; value uniform (%.6f %.6f %.6f);' % tuple(v))
        print('   dir', d.round(3), 'normal', nrm.round(3), 'speed %.2f m/s' % np.linalg.norm(v))
open(os.path.join(case, '0', 'U'), 'w').write(U)
