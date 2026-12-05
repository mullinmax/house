#!/usr/bin/env python3
"""cellSet 'keep': cells under the ceiling (flat or the north vault plane) and outside the spec's solid blocks."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshgeo import geometry
case = sys.argv[1]
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case)
x, y, z = C[:, 0] / F, -C[:, 1] / F, C[:, 2] / F
top = spec['top']
ceil = 9.1624 + 0.31834 * (y - 0.5417) if top == 'roof' else np.full(len(z), float(top))
keep = z < ceil
for (a0, b0, c0, a1, b1, c1) in spec.get('remove', []):
    keep &= ~((x > a0) & (x < a1) & (y > b0) & (y < b1) & (z > c0) & (z < c1))
ids = np.nonzero(keep)[0]
os.makedirs(os.path.join(case, 'constant/polyMesh/sets'), exist_ok=True)
with open(os.path.join(case, 'constant/polyMesh/sets/keep'), 'w') as f:
    f.write('FoamFile { version 2.0; format ascii; class cellSet; location "constant/polyMesh/sets"; object keep; }\n%d\n(\n' % len(ids))
    f.write('\n'.join(map(str, ids))); f.write('\n)\n')
print('keep', len(ids), 'of', len(V))
