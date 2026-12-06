#!/usr/bin/env python3
"""Occupied zone metrics. U and T averaged over the last saved iterations (steady RANS of a buoyant room wobbles)."""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from foamio import read_internal
from meshgeo import geometry
case = sys.argv[1]
spec = json.load(open(os.path.join(case, 'case.json')))['spec']
F = 0.3048
C, V = geometry(case); n = len(V)
times = sorted([d for d in os.listdir(case) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)
use = times[-6:]
U = np.mean([read_internal(os.path.join(case, t, 'U'), n) for t in use], axis=0)
T = np.mean([read_internal(os.path.join(case, t, 'T'), n) for t in use], axis=0)
Ts = np.std([read_internal(os.path.join(case, t, 'T'), n).dot(V) / V.sum() for t in use])
at = sorted([d for d in os.listdir(os.path.join(case, 'age')) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)
AGE = read_internal(os.path.join(case, 'age', at[-1], 'T'), n)
x, y, z = C[:, 0] / F, -C[:, 1] / F, C[:, 2] / F
INF = 1e9
def B(x0=-INF, x1=INF, y0=-INF, y1=INF, z0=-INF, z1=INF):
    return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1) & (z >= z0) & (z <= z1)
ROOF = lambda yy: 9.1624 + 0.31834 * (yy - 0.5417)
from geom import ROOFS, ceil as CEIL
NS = {'x': x, 'y': y, 'z': z, 'np': np, 'B': B, 'ROOF': ROOF, 'ROOFS': ROOFS}
TF = (T - 273.15) * 9 / 5 + 32
SP = np.linalg.norm(U, axis=1) * 196.85                 # fpm
q = sum(s['cfm'] for s in spec['supplies']) * 0.000471947
tau_n = V.sum() / q
def wavg(a, m): return float((a[m] * V[m]).sum() / V[m].sum())
def stats(sel, Tc=None, floor=0.0):
    m = np.asarray(eval(sel, NS), bool)
    Tm = wavg(TF, m)
    tc = Tm if Tc is None else Tc
    edt = (TF - tc) - 0.07 * (SP - 30)
    ok = m & (edt > -3) & (edt < 2) & (SP < 70)
    def layer(z0, z1):
        mm = m & (z - floor >= z0 - 0.15) & (z - floor <= z1 + 0.15)
        return wavg(TF, mm) if mm.any() else float('nan')
    return dict(T=Tm, T_sd=float(np.sqrt(wavg((TF - Tm) ** 2, m))), T_min=float(TF[m].min()), T_max=float(TF[m].max()),
                ankle=layer(0.25, 0.5), seated_head=layer(3.4, 3.8), standing_head=layer(5.4, 5.8),
                speed=wavg(SP, m), draft_frac=float(V[m & (SP > 50)].sum() / V[m].sum()),
                ADPI=float(V[ok].sum() / V[m].sum()), age=wavg(AGE, m), ACE=tau_n / wavg(AGE, m), vol=float(V[m].sum()))
res = dict(case=spec['name'], iters=use, tau_n_s=tau_n, room_T=wavg(TF, np.ones(n, bool)), room_T_wobble_F=float(Ts * 1.8),
           room_ACE=tau_n / wavg(AGE, np.ones(n, bool)), top_T=wavg(TF, z > CEIL(spec['top'], y) - 1.0))
res['occ'] = stats(spec['occ'])
for k, sel in spec.get('zones', {}).items():
    res[k] = stats(sel, floor=10.052) if k == 'loft' else stats(sel)
print(json.dumps(res, indent=1))
json.dump(res, open(os.path.join(case, 'metrics.json'), 'w'), indent=1)
