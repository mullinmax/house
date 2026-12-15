#!/usr/bin/env python3
"""Sanity numbers for one finished (or running) steam case made by gen_fds.py.

    python3 check_run.py RUN_DIR/CASE [t_start t_end]

Prints vent flows against the request, the water evaporated during the window (default: the shower period read from
the .fds ramp) by two routes, and the highest relative humidity. Plain csv reading, no dependencies.
"""
import sys, os, re, csv


def read(path):
    with open(path) as f:
        r = csv.reader(f)
        next(r)
        names = [n.strip() for n in next(r)]
        rows = [[float(v) for v in row] for row in r if row]
    return {n: [row[i] for row in rows] for i, n in enumerate(names)}


def integ(t, y, a, b):
    s = 0.0
    for i in range(1, len(t)):
        lo, hi = max(t[i - 1], a), min(t[i], b)
        if hi > lo: s += 0.5 * (y[i - 1] + y[i]) * (hi - lo)
    return s


def at(t, y, x):
    for i in range(1, len(t)):
        if t[i] >= x:
            f = (x - t[i - 1]) / (t[i] - t[i - 1])
            return y[i - 1] + f * (y[i] - y[i - 1])
    return y[-1]


def main():
    d = sys.argv[1].rstrip("/")
    c = os.path.basename(d)
    fds = open(os.path.join(d, c + ".fds")).read()
    ramp = [float(m) for m in re.findall(r"RAMP ID='shower', T=([0-9.]+)", fds)]
    a, b = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (ramp[1], ramp[3])
    dv, hr, ms = (read(os.path.join(d, c + s)) for s in ("_devc.csv", "_hrr.csv", "_mass.csv"))
    t = dv["Time"]
    b = min(b, t[-1], ms["Time"][-1])
    print("%s  window %.0f to %.0f s (output reaches %.0f s)" % (c, a, b, t[-1]))
    want = {k: float(v) / 0.000471947 for k, v in re.findall(r"SURF ID='(\w+)', VOLUME_FLOW=([-0-9.]+)", fds)}
    for k in dv:
        if k.startswith("cfm_"):
            got = integ(t, dv[k], a, b) / (b - a)
            w = want.get(k[4:])
            print("  %-14s %8.2f CFM mean" % (k, got) + ("   requested %7.2f" % w if w is not None else "   (balance of the others)"))
    evap = integ(hr["Time"], hr["MLR_WATER VAPOR"], a, b)
    gain = at(ms["Time"], ms["WATER VAPOR"], b) - at(ms["Time"], ms["WATER VAPOR"], a)
    out = sum(integ(t, dv[k], a, b) for k in dv if k.startswith("vapout_"))
    k10 = 600.0 / (b - a)
    print("  evaporated, droplet source (hrr MLR)   %.4f kg  = %.3f kg per 10 min" % (evap, evap * k10))
    print("  evaporated, room gain + net vent loss  %.4f kg  = %.3f kg per 10 min   (gain %.4f, vents %.4f)" % (gain + out, (gain + out) * k10, gain, out))
    for k in dv:
        if k.startswith("RH_"):
            print("  %-22s max %6.1f %%  end %6.1f %%" % (k, max(dv[k]), dv[k][-1]))


if __name__ == "__main__":
    main()
