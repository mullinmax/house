#!/usr/bin/env python3
"""Pictures from results/<case>/slices.npz: temperature colour with air arrows, on a vertical cut through the supply
and a horizontal cut at seated head height. usage: plot_slices.py results_dir out_dir room"""
import json, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

R, OUT, room = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
ROOF = lambda y: 9.1624 + 0.31834 * (y - 0.5417)

def grid(a, i, j):
    u = np.unique(np.round(a[:, i], 3)); v = np.unique(np.round(a[:, j], 3))
    G = np.full((len(v), len(u), a.shape[1]), np.nan)
    ii = np.searchsorted(u, np.round(a[:, i], 3)); jj = np.searchsorted(v, np.round(a[:, j], 3))
    G[jj, ii] = a
    return u, v, G

def panel(ax, a, cut, spec, vmin, vmax, title):
    # columns x y z T ux uy(south+) uz age ; model y south: plot y increasing to the right = south
    if cut[0] == 'x':
        i, j, ui, uj = 1, 2, 5, 6
    elif cut[0] == 'y':
        i, j, ui, uj = 0, 2, 4, 6
    else:
        i, j, ui, uj = 0, 1, 4, 5
    u, v, G = grid(a, i, j)
    im = ax.pcolormesh(u, v, G[:, :, 3], cmap='RdYlBu_r', vmin=vmin, vmax=vmax, shading='nearest')
    step = max(1, len(u) // 22)
    U = G[::step, ::step, ui]; V = G[::step, ::step, uj]
    sp = np.hypot(U, V) * 196.85
    X, Y = np.meshgrid(u[::step], v[::step])
    ax.quiver(X, Y, U / (np.hypot(U, V) + 1e-9), V / (np.hypot(U, V) + 1e-9), sp, cmap='Greys', clim=(0, 100),
              scale=30, width=0.004, headwidth=3)
    if cut[0] != 'z':
        ax.axhspan(0.33, 5.6, color='k', alpha=0.0)
        ax.plot([u.min(), u.max()], [5.6, 5.6], 'k--', lw=0.8); ax.plot([u.min(), u.max()], [0.33, 0.33], 'k--', lw=0.8)
    for g in spec['supplies'] + spec['returns']:
        if cut[0] == 'x' and abs(g['at'][0] - float(cut[1:])) > 1.5 and g['wall'] not in ('E', 'W'): continue
        if cut[0] == 'y' and abs(g['at'][1] - float(cut[1:])) > 1.5 and g['wall'] not in ('N', 'S'): continue
        if cut[0] == 'x' and g['wall'] in ('E', 'W'): continue
        if cut[0] == 'y' and g['wall'] in ('N', 'S'): continue
        c = 'tab:red' if g in spec['supplies'] else 'tab:blue'
        w, h = g['size'][0] / 12, g['size'][1] / 12
        X0 = {'x': (g['at'][1], g['at'][2]), 'y': (g['at'][0], g['at'][2]), 'z': (g['at'][0], g['at'][1])}[cut[0]]
        if cut[0] == 'z':
            if g['wall'] in ('N', 'S'): w, h = w, 0.4
            elif g['wall'] in ('E', 'W'): w, h = 0.4, w
        elif cut[0] == 'x' and g['wall'] in ('N', 'S'): w = 0.4
        elif cut[0] == 'y' and g['wall'] in ('E', 'W'): w = 0.4
        ax.add_patch(Rectangle((X0[0] - w / 2, X0[1] - h / 2), w, h, color=c, alpha=0.9))
    ax.set_aspect('equal'); ax.set_title(title, fontsize=9)
    if cut[0] in 'x': ax.set_xlabel('north  <-  feet  ->  south', fontsize=7)
    elif cut[0] == 'y': ax.set_xlabel('west  <-  feet  ->  east', fontsize=7)
    else: ax.set_xlabel('west  <-  feet  ->  east', fontsize=7); ax.invert_yaxis()
    ax.tick_params(labelsize=7)
    return im

def load(c):
    p = os.path.join(R, c)
    if not os.path.exists(os.path.join(p, 'slices.npz')): return None
    return dict(np.load(os.path.join(p, 'slices.npz'))), json.load(open(os.path.join(p, 'case.json')))['spec'], json.load(open(os.path.join(p, 'metrics.json')))

def pick(sl, ax_, val):
    keys = [k for k in sl if k[0] == ax_]
    return min(keys, key=lambda k: abs(float(k[1:]) - val)) if keys else None

lays = ('closed', 'transfer', 'open') if room == 'living' else ('V', 'H')
names = {'V': 'current: return low', 'H': 'horizontal: return high', 'closed': 'doors shut, no return',
         'transfer': 'doors shut, high transfer grille', 'open': 'barn doors open'}
for mode in ('heat', 'cool'):
    cases = [(l, load('%s_%s_%s' % (room, l, mode))) for l in lays]
    cases = [(l, c) for l, c in cases if c]
    if not cases: continue
    vmin, vmax = (60, 85) if mode == 'heat' else (60, 80)
    fig, axs = plt.subplots(2, len(cases), figsize=(5.2 * len(cases), 8.5), squeeze=False)
    for k, (l, (sl, spec, met)) in enumerate(cases):
        sx = spec['supplies'][0]['at'][0] if room != 'living' else 24.0
        kx = pick(sl, 'x', sx); kz = pick(sl, 'z', 3.6)
        o = met['occ']
        t = '%s\nankle %.1f F, head %.1f F, ADPI %.0f%%, drafty %.0f%%' % (names[l], o['ankle'], o['standing_head'], 100 * o['ADPI'], 100 * o['draft_frac'])
        im = panel(axs[0, k], sl[kx], kx, spec, vmin, vmax, t + '\nslice through the supply (x %.1f)' % float(kx[1:]))
        panel(axs[1, k], sl[kz], kz, spec, vmin, vmax, 'plan at seated head height (3.6 ft)')
    fig.colorbar(im, ax=axs, shrink=0.5, label='air temperature, F')
    fig.suptitle('%s, %s (supply %+.0f F)' % (room.replace('_', ' '), 'heating' if mode == 'heat' else 'cooling', spec['dT']), fontsize=12)
    fig.savefig(os.path.join(OUT, '%s_%s.png' % (room, mode)), dpi=110, bbox_inches='tight')
    plt.close(fig)
    print('wrote', room, mode)
