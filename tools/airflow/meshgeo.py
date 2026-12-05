#!/usr/bin/env python3
"""Cell centres and volumes straight from constant/polyMesh (ascii), numpy only. Cached in <case>/cellgeo.npz."""
import os, re, sys
import numpy as np

def _body(path):
    t = open(path).read()
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    i = t.index('}', t.index('FoamFile'))
    return t[i + 1:]

def read_points(p):
    b = _body(p)
    n = int(re.search(r'\s*(\d+)\s*\(', b).group(1))
    v = np.array(re.findall(r'\(([-\d.eE+]+) ([-\d.eE+]+) ([-\d.eE+]+)\)', b), float)
    assert len(v) == n, (len(v), n)
    return v

def read_labels(p):
    b = _body(p)
    m = re.search(r'(\d+)\s*\(', b)
    n = int(m.group(1))
    arr = np.array(b[m.end():].split(')')[0].split(), int)
    assert len(arr) == n
    return arr

def read_faces(p):
    b = _body(p)
    m = re.search(r'(\d+)\s*\(', b)
    n = int(m.group(1))
    items = re.findall(r'(\d+)\(([\d ]+)\)', b[m.end():])
    assert len(items) == n, (len(items), n)
    return [np.array(s.split(), int) for _, s in items]

def geometry(case):
    cache = os.path.join(case, 'cellgeo.npz')
    if os.path.exists(cache):
        d = np.load(cache); return d['C'], d['V']
    pm = os.path.join(case, 'constant', 'polyMesh')
    P = read_points(os.path.join(pm, 'points'))
    F = read_faces(os.path.join(pm, 'faces'))
    own = read_labels(os.path.join(pm, 'owner')); nei = read_labels(os.path.join(pm, 'neighbour'))
    nc = max(own.max(), nei.max() if len(nei) else 0) + 1
    # quad faces (blockMesh hexes): centre and area vector
    Q = np.array([f if len(f) == 4 else f[:4] for f in F])
    assert all(len(f) == 4 for f in F)
    p = P[Q]
    fc = p.mean(axis=1)
    sf = 0.5 * np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
    # volume by divergence theorem, centre as face-centre average weighted by pyramid volume
    V = np.zeros(nc); Csum = np.zeros((nc, 3)); cc0 = np.zeros((nc, 3)); cnt = np.zeros(nc)
    np.add.at(cc0, own, fc); np.add.at(cnt, own, 1)
    nf = len(nei)
    np.add.at(cc0, nei, fc[:nf]); np.add.at(cnt, nei, 1)
    cc0 /= cnt[:, None]
    pv_o = np.einsum('ij,ij->i', sf, fc - cc0[own]) / 3
    pv_n = -np.einsum('ij,ij->i', sf[:nf], fc[:nf] - cc0[nei]) / 3
    np.add.at(V, own, pv_o); np.add.at(V, nei, pv_n)
    pc_o = 0.75 * fc + 0.25 * cc0[own]; pc_n = 0.75 * fc[:nf] + 0.25 * cc0[nei]
    np.add.at(Csum, own, pv_o[:, None] * pc_o); np.add.at(Csum, nei, pv_n[:, None] * pc_n)
    C = Csum / V[:, None]
    np.savez(cache, C=C, V=V)
    return C, V

if __name__ == '__main__':
    C, V = geometry(sys.argv[1]); print(len(V), V.sum(), C.min(0), C.max(0))
