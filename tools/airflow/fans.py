"""Ceiling fans as actuator disks: a momentum source spread over the cells of a thin disk at blade height.
spec['fans'] = [{name, at: [x, y, z_blades] (model ft), dia_in, v (m/s through the disk), dir: +1 up (winter
reverse) or -1 down (summer)}]. Momentum theory: thrust T = 2 rho A v^2; the Boussinesq solver works in kinematic
units, so the absolute source is T / rho = 2 A v^2 (m4/s2)."""
import math
F = 0.3048


def selector(f):
    x, y, z = f['at']; r = f['dia_in'] / 24.0
    return '(((x - %g) ** 2 + (y - %g) ** 2) < %g) & (np.abs(z - %g) < 0.2)' % (x, y, r * r, z)


def fvoptions(spec):
    out = ''
    for f in spec.get('fans', []):
        A = math.pi * (f['dia_in'] * 0.0254 / 2) ** 2
        s = 2 * A * f['v'] ** 2 * f['dir']
        out += ('%s { type vectorSemiImplicitSource; enabled true; vectorSemiImplicitSourceCoeffs { selectionMode cellZone; '
                'cellZone %s; volumeMode absolute; injectionRateSuSp { U ((0 0 %.6e) 0); } } }\n') % (f['name'], f['name'], s)
    return out
