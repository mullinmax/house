#!/usr/bin/env python3
"""Coarse 3D grid of a finished case for the walkthrough's air mixing layer: velocity and temperature averaged into
6 in boxes (model feet, x east, y south, z up), written to <out>/grid.npz. A few hundred kB per room instead of the
case's gigabytes.  python3 export_grid.py <case dir> <out dir> [step_in]"""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from foamio import read_internal
from meshgeo import geometry
case, out = sys.argv[1], sys.argv[2]
step = (float(sys.argv[3]) if len(sys.argv) > 3 else 6.0) / 12
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case); n = len(V)
times = sorted([d for d in os.listdir(case) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)[-6:]
U = np.mean([read_internal(os.path.join(case, t, 'U'), n) for t in times], axis=0)
T = np.mean([read_internal(os.path.join(case, t, 'T'), n) for t in times], axis=0)
x, y, z = C[:, 0] / F, -C[:, 1] / F, C[:, 2] / F
ux, uy, uz = U[:, 0] / F, -U[:, 1] / F, U[:, 2] / F          # ft/s, model axes
tf = (T - 273.15) * 1.8 + 32
o = np.array([np.floor(x.min() / step) * step, np.floor(y.min() / step) * step, np.floor(z.min() / step) * step])
ix = ((x - o[0]) / step).astype(int); iy = ((y - o[1]) / step).astype(int); iz = ((z - o[2]) / step).astype(int)
dims = np.array([ix.max() + 1, iy.max() + 1, iz.max() + 1])
flat = (iz * dims[1] + iy) * dims[0] + ix
N = int(dims.prod())
w = np.bincount(flat, V, N)
def avg(a): return np.bincount(flat, a * V, N) / np.where(w > 0, w, 1)
full = w > 0.5 * (step * F) ** 3                                # at least half the box is air
# A solid block thinner than a box (the master bath's 3.5 in shower wall) can leave every box it crosses more than half
# air, so the walkthrough's dots would drift through it. A box that such a block cuts clean across (the whole box face
# in two axes, at least 1 in thick in the third) is wall.
lo = o[:, None] + step * np.indices(dims[::-1]).reshape(3, -1)[::-1]   # box low corners, x fastest like flat
for b in spec.get('remove', []):
    b0, b1 = np.array(b[:3], float)[:, None], np.array(b[3:], float)[:, None]
    ov = np.minimum(lo + step, b1) - np.maximum(lo, b0)         # overlap along each axis
    span = ov >= step - 1e-6
    full &= ~((span.sum(0) >= 2) & (ov.min(0) >= 1 / 12))
g = dict(origin=o.astype(np.float32), step=np.float32(step), dims=dims.astype(np.int32),
         u=np.where(full, avg(ux), 0).astype(np.float32), v=np.where(full, avg(uy), 0).astype(np.float32),
         w=np.where(full, avg(uz), 0).astype(np.float32), T=np.where(full, avg(tf), np.nan).astype(np.float32),
         air=full)
os.makedirs(out, exist_ok=True)
np.savez_compressed(os.path.join(out, 'grid.npz'), **g)
print('grid', case, dims, '%d air boxes' % full.sum(), 'max speed %.2f ft/s' % np.sqrt(g['u'] ** 2 + g['v'] ** 2 + g['w'] ** 2).max())
