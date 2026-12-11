#!/usr/bin/env python3
"""Numbers and pictures from the steam cases made by gen_fds.py (needs fdsreader, numpy, matplotlib).

    python post.py RUNS_DIR [--out tools/steam/results] [--minutes 2,5,10] [--sheet-minute 10] [case ...]

For every finished case in RUNS_DIR (a case that is still running is used as far as it has got and marked so):
    OUT/<case>/summary.json      the numbers listed in summarise()
    OUT/<case>/section.png       relative humidity on the vertical section through the middle of the opening at the
                                 given minutes into the shower, with velocity arrows
    OUT/<case>/ceiling.png       relative humidity just under the ceiling at the sheet minute
and over all cases
    OUT/summary.csv              one row per case
    OUT/sheet_<speed>_<blower>.png   the cases of one fan setting side by side at the sheet minute
    OUT/bath_vapour.png, OUT/mirror_rh.png   time histories
Anything missing (a case, an output column, a slice time) is skipped. Relative humidity above 100 % marks fog; the
model has no condensation, so the dashed 100 % line is where fog or wet surfaces would start.
"""
import sys, os, re, json, csv, argparse, warnings
import numpy as np

warnings.filterwarnings("ignore")
CFM = 0.000471947
RHO_AIR = 1.19                      # kg/m3 at 21 C, to turn the opening mass flow into CFM
Y_OPENING = (25.45 - 22.87) * 0.3048    # section through the middle of the opening (gen_fds.py PBY slice)
ORDER = ["FV", "FS", "FG", "HV", "HS", "HG"]
OPENING = {"F": "full height opening", "H": "header at 83 in"}
EXHAUST = {"V": "valve over shower", "S": "slot at entry", "G": "grille at entry"}
SPEED = {"n": "normal", "b": "boost"}
BLOWER = {"0": "blower off", "1": "blower on"}
# colours: first three categorical slots (valid for all pairs), text and grid inks, one hue ramp for humidity
C_EXH = {"V": "#257de0", "S": "#f47230", "G": "#00b894"}
INK, INK2, GRID, SOLID = "#191919", "#666666", "#e3e3e3", "#b9b9b9"
RAMP = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def title_of(c):
    return "%s: %s, %s, ERV %s, %s" % (c, OPENING[c[0]], EXHAUST[c[1]], SPEED[c[2]], BLOWER[c[3]])


# ---------------------------------------------------------------- reading

class Case:
    def __init__(self, d):
        import fdsreader
        self.dir, self.name = d, os.path.basename(d.rstrip("/"))
        fds = open(os.path.join(d, self.name + ".fds")).read()
        ramp = [float(m) for m in re.findall(r"RAMP ID='shower', T=([0-9.]+)", fds)]
        self.t_on, self.t_off = ramp[1], ramp[3]
        self.t_end = float(re.search(r"T_END=([0-9.]+)", fds).group(1))
        out = os.path.join(d, self.name + ".out")
        self.finished = os.path.exists(out) and "completed successfully" in open(out, errors="replace").read()[-3000:]
        self.sim = fdsreader.Simulation(d)
        self.dev = {}
        for dv in self.sim.devices:
            try:
                if dv.data is not None: self.dev[dv.id] = np.asarray(dv.data, dtype=float)
            except Exception:
                pass
        self.t = self.dev.get("Time")

    def at(self, key, t):
        if key not in self.dev or self.t is None or t > self.t[-1] + 1.0: return None
        return float(np.interp(t, self.t, self.dev[key]))

    def integral(self, key, a, b):
        if key not in self.dev or self.t is None or b > self.t[-1] + 1.0: return None
        m = (self.t >= a) & (self.t <= b)
        return float((getattr(np, "trapezoid", None) or np.trapz)(self.dev[key][m], self.t[m])) if m.sum() > 1 else None

    def mean(self, key, a, b):
        v = self.integral(key, a, b)
        return None if v is None else v / (b - a)

    def slice(self, quantity, orientation, pos):
        """Global array (time, a, b), coordinates and times of the slice of this quantity nearest to pos."""
        best = None
        for s in self.sim.slices:
            if s.quantity.name != quantity or s.orientation != orientation: continue
            e = s.extent
            p = {1: e.x_start, 2: e.y_start, 3: e.z_start}[orientation]
            if best is None or abs(p - pos) < best[0]: best = (abs(p - pos), s)
        if best is None: return None
        s = best[1]
        data, co = s.to_global(masked=True, fill=np.nan, return_coordinates=True)
        return np.squeeze(np.asarray(data)), co, np.asarray(s.times)

    def vectors(self, orientation, pos):
        """Per-mesh pieces (with .vector_data u, v, w) of the velocity slice nearest to pos."""
        best = None
        for s in self.sim.slices:
            if s.quantity.name != "VELOCITY" or s.orientation != orientation: continue
            e = s.extent
            p = {1: e.x_start, 2: e.y_start, 3: e.z_start}[orientation]
            if best is None or abs(p - pos) < best[0]: best = (abs(p - pos), s)
        try:
            return [ss for ss in best[1].subslices if ss.vector_data] if best else []
        except Exception:
            return []

    def solids(self, orientation, pos):
        """Rectangles (in the two in-plane axes) of the obstructions cut by the plane."""
        ax = orientation - 1
        out = []
        for o in self.sim.obstructions:
            e = o.bounding_box
            lim = [(e.x_start, e.x_end), (e.y_start, e.y_end), (e.z_start, e.z_end)]
            if lim[ax][0] - 1e-3 <= pos <= lim[ax][1] + 1e-3:
                (a0, a1), (b0, b1) = [lim[i] for i in range(3) if i != ax]
                out.append((a0, b0, a1 - a0, b1 - b0))
        return out


# ---------------------------------------------------------------- numbers

def summarise(c):
    r = lambda v, n=3: None if v is None else round(v, n)
    t_on, t_off = c.t_on, c.t_off
    s = {"case": c.name, "opening": OPENING[c.name[0]], "exhaust": EXHAUST[c.name[1]], "erv": SPEED[c.name[2]],
         "blower": BLOWER[c.name[3]], "finished": c.finished, "shower_s": [t_on, t_off],
         "output_reaches_s": r(float(c.t[-1]), 1) if c.t is not None else None}
    if c.t is None: return s
    for z in ("bath", "shower", "wc"):
        k = "vap_" + z
        if k in c.dev:
            gain = c.dev[k] - c.dev[k][0]
            s["vap_%s_gain_end_shower_kg" % z] = r(c.at(k, t_off) - c.dev[k][0] if c.at(k, t_off) is not None else None, 4)
            s["vap_%s_gain_peak_kg" % z] = r(float(gain.max()), 4)
            s["vap_%s_peak_min_after_start" % z] = r((float(c.t[gain.argmax()]) - t_on) / 60, 2)
        s["rh_%s_end_shower_pct" % z] = r(c.at("RH_" + z, t_off), 1)
        s["t_%s_end_shower_c" % z] = r(c.at("T_" + z, t_off), 2)
    if "RH_mirror" in c.dev: s["rh_mirror_peak_pct"] = r(float(c.dev["RH_mirror"].max()), 1)
    if "RH_max" in c.dev: s["rh_anywhere_peak_pct"] = r(float(c.dev["RH_max"].max()), 1)
    s["t_shower_head_height_end_shower_c"] = r(c.at("T_shower_head_height", t_off), 2)
    # vapflow_opening is + into the shower, so the vapour that left the shower for the bath is minus its integral
    v = c.integral("vapflow_opening", t_on, t_off)
    s["vapour_out_through_opening_during_shower_kg"] = r(None if v is None else -v, 4)
    # the same, less the room-humidity vapour that the net air flow through the opening carries with it
    y0 = float(c.dev["Y_exh_shower"][0]) if "Y_exh_shower" in c.dev else None
    ai, ao = c.integral("airflow_opening_in", t_on, t_off), c.integral("airflow_opening_out", t_on, t_off)
    s["vapour_out_through_opening_above_ambient_during_shower_kg"] = r(None if None in (v, y0, ai, ao) else -(v - y0 * (ai + ao)), 4)
    a = c.mean("airflow_opening_out", max(t_on, t_off - 300), t_off)      # kg/s, negative = leaving the shower
    s["air_out_through_opening_last5min_cfm"] = r(None if a is None else abs(a) / RHO_AIR / CFM, 1)
    # shower exhaust: what it carried off, less what the same flow of room air carried before the shower started
    base = c.mean("vapout_ex_shower", min(10.0, 0.3 * t_on), t_on)
    for tag, b in (("during_shower", t_off), ("to_end_of_run", c.t_end)):
        v = c.integral("vapout_ex_shower", t_on, b)
        s["vapour_removed_by_shower_exhaust_above_ambient_%s_kg" % tag] = r(None if v is None or base is None else v - base * (b - t_on), 4)
    if "RH_bath" in c.dev and c.t[-1] >= t_off:
        m = (c.t >= t_off) & (c.dev["RH_bath"] < 60.0)
        s["min_after_shower_until_bath_rh_under_60"] = r((float(c.t[m][0]) - t_off) / 60, 2) if m.any() else "not within run"
    return s


# ---------------------------------------------------------------- pictures

def setup():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
                         "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "text.color": INK,
                         "xtick.color": INK2, "ytick.color": INK2, "axes.titlesize": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "legend.frameon": False})
    return plt, LinearSegmentedColormap.from_list("humidity", RAMP)


def field(ax, c, orientation, pos, t, cmap, arrows=True):
    """Draw relative humidity on one plane at time t. Returns the image, or None if there is nothing to draw."""
    got = c.slice("RELATIVE HUMIDITY", orientation, pos)
    if got is None: return None
    data, co, times = got
    if t > times[-1] + 2.6: return None
    k = int(np.abs(times - t).argmin())
    names = [n for n in "xyz" if n != "xyz"[orientation - 1]]
    a, b = np.asarray(co[names[0]]), np.asarray(co[names[1]])
    im = ax.pcolormesh(a, b, data[k].T, cmap=cmap, vmin=40, vmax=100, shading="nearest", rasterized=True)
    if np.nanmax(data[k]) > 100:
        ax.contour(a, b, np.nan_to_num(data[k].T, nan=0.0), levels=[100], colors=[INK], linewidths=1.0, linestyles="--")
    import matplotlib.patches as mp
    plane = float(np.asarray(co["xyz"[orientation - 1]])[0])
    for (x0, y0, w, h) in c.solids(orientation, plane):
        ax.add_patch(mp.Rectangle((x0, y0), w, h, facecolor=SOLID, edgecolor="white", linewidth=0.5, zorder=3))
    if arrows:
        comp = [n for n in "uvw" if n != "uvw"[orientation - 1]]
        q = None
        for sub in c.vectors(orientation, pos):               # one piece per mesh
            sc = sub.get_coordinates()
            ua, ub = np.asarray(sc[names[0]]), np.asarray(sc[names[1]])
            vd = sub.vector_data
            if len(ua) < 2 or len(ub) < 2 or t > sub.times[-1] + 2.6: continue
            ku = int(np.abs(np.asarray(sub.times) - t).argmin())
            st = max(1, int(round(0.2 / float(np.median(np.diff(ua))))))
            sl = (slice(st // 2, None, st), slice(st // 2, None, st))
            A, B = np.meshgrid(ua, ub, indexing="ij")
            q = ax.quiver(A[sl], B[sl], np.squeeze(vd[comp[0]][ku])[sl], np.squeeze(vd[comp[1]][ku])[sl], color=INK, alpha=0.75,
                          scale=6.0, width=0.004, zorder=4)
        if q is not None:
            ax.quiverkey(q, 0.80, 1.03, 0.5, "0.5 m/s", labelpos="E", coordinates="axes", fontproperties={"size": 8})
    ax.set_aspect("equal")
    ax.set_xlim(a.min() - 0.5 * (a[1] - a[0]), a.max() + 0.5 * (a[1] - a[0]))
    ax.set_ylim(b.min() - 0.5 * (b[1] - b[0]), b.max() + 0.5 * (b[1] - b[0]))
    return im


def colourbar(fig, im, axes):
    cb = fig.colorbar(im, ax=axes, shrink=0.8, pad=0.02, extend="max")
    cb.set_label("relative humidity, % (dashed line: 100 %)")
    cb.outline.set_visible(False)


def case_pictures(c, out, minutes, sheet_minute, plt, cmap):
    made = []
    ts = [(m, c.t_on + 60 * m) for m in minutes]
    fig, axes = plt.subplots(1, len(ts), figsize=(4.6 * len(ts) + 1.2, 4.4), squeeze=False, constrained_layout=True)
    im = None
    for ax, (m, t) in zip(axes[0], ts):
        g = field(ax, c, 2, Y_OPENING, t, cmap)
        if g is None:
            ax.set_axis_off(); ax.text(0.5, 0.5, "no data at %g min" % m, ha="center", transform=ax.transAxes, color=INK2)
            continue
        im = g
        ax.set_title("%g min into the shower" % m, loc="left")
        ax.set_xlabel("x, m (bath on the left, shower on the right)"); ax.set_ylabel("height, m")
    if im is not None:
        colourbar(fig, im, axes)
        fig.suptitle(title_of(c.name) + "\nsection through the middle of the shower opening\n", x=0.01, ha="left", fontsize=11)
        p = os.path.join(out, "section.png"); fig.savefig(p, dpi=130, bbox_inches="tight"); made.append(p)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6.4, 5.2), constrained_layout=True)
    im = field(ax, c, 3, 99.0, c.t_on + 60 * sheet_minute, cmap)
    if im is not None:
        colourbar(fig, im, [ax])
        ax.set_xlabel("x, m (bath on the left, shower on the right)"); ax.set_ylabel("y, m (closet door wall at 0)")
        fig.suptitle(title_of(c.name) + "\njust under the ceiling, %g min into the shower" % sheet_minute, x=0.01, ha="left", fontsize=11)
        p = os.path.join(out, "ceiling.png"); fig.savefig(p, dpi=130, bbox_inches="tight"); made.append(p)
    plt.close(fig)
    return made


def sheets(cases, out, sheet_minute, plt, cmap):
    made = []
    for sp in "bn":
        for bl in "01":
            grp = [cases[o + sp + bl] for o in ORDER if o + sp + bl in cases]
            if not grp: continue
            fig, axes = plt.subplots(2, len(grp), figsize=(3.7 * len(grp) + 1.3, 6.6), squeeze=False, constrained_layout=True)
            im = None
            for j, c in enumerate(grp):
                t = c.t_on + 60 * sheet_minute
                for i, (ori, pos) in enumerate(((2, Y_OPENING), (3, 99.0))):
                    g = field(axes[i][j], c, ori, pos, t, cmap, arrows=(i == 0))
                    if g is None:
                        axes[i][j].set_axis_off()
                        axes[i][j].text(0.5, 0.5, "no data", ha="center", transform=axes[i][j].transAxes, color=INK2)
                    else:
                        im = g
                    axes[i][j].tick_params(labelsize=8)
                axes[0][j].set_title("%s\n%s,\n%s" % (c.name, OPENING[c.name[0]], EXHAUST[c.name[1]]), loc="left")
            axes[0][0].set_ylabel("section at the opening: height, m")
            axes[1][0].set_ylabel("under the ceiling: y, m")
            if im is None: plt.close(fig); continue
            colourbar(fig, im, axes)
            fig.suptitle("ERV %s, %s: relative humidity %g min into the shower" % (SPEED[sp], BLOWER[bl], sheet_minute), x=0.01, ha="left", fontsize=12)
            p = os.path.join(out, "sheet_%s_%s.png" % (SPEED[sp], BLOWER[bl].replace(" ", "_")))
            fig.savefig(p, dpi=120, bbox_inches="tight"); plt.close(fig); made.append(p)
    return made


def histories(cases, out, plt):
    made = []
    for key, fn, label, rel in (("vap_bath", "bath_vapour.png", "water vapour in the bath above its start, kg", True),
                                ("RH_mirror", "mirror_rh.png", "relative humidity at the mirror, %", False)):
        fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), sharex=True, sharey=True, constrained_layout=True)
        drew = False
        for i, sp in enumerate("nb"):
            for j, bl in enumerate("01"):
                ax = axes[i][j]
                ax.set_title("ERV %s, %s" % (SPEED[sp], BLOWER[bl]), loc="left")
                ax.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
                for o in ORDER:
                    c = cases.get(o + sp + bl)
                    if c is None or key not in c.dev: continue
                    y = c.dev[key] - (c.dev[key][0] if rel else 0.0)
                    ax.plot((c.t - c.t_on) / 60, y, color=C_EXH[o[1]], linestyle="-" if o[0] == "F" else "--", linewidth=2,
                            label="%s  %s, %s" % (o, OPENING[o[0]], EXHAUST[o[1]]))
                    ax.axvspan(0, (c.t_off - c.t_on) / 60, color="#f3f3f3", zorder=0, linewidth=0)
                    drew = True
                if not ax.lines: ax.text(0.5, 0.5, "no case yet", ha="center", transform=ax.transAxes, color=INK2)
                if i == 1: ax.set_xlabel("minutes from the start of the shower (shaded: shower running)")
                if j == 0: ax.set_ylabel(label)
        if drew:
            h, l = {}, []
            for ax in axes.flat:
                for hh, ll in zip(*ax.get_legend_handles_labels()): h.setdefault(ll, hh)
            fig.legend(h.values(), h.keys(), loc="outside lower center", ncol=3, title="colour: exhaust    solid: full height opening    dashed: header")
            p = os.path.join(out, fn); fig.savefig(p, dpi=130, bbox_inches="tight"); made.append(p)
        plt.close(fig)
    return made


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    ap.add_argument("--minutes", default="2,5,10", help="minutes into the shower for the section pictures")
    ap.add_argument("--sheet-minute", type=float, default=10.0, help="minute into the shower for ceiling pictures and sheets")
    a = ap.parse_intermixed_args()
    minutes = [float(m) for m in a.minutes.split(",")]
    names = a.cases or sorted(n for n in os.listdir(a.runs) if re.fullmatch(r"[FH][VSG][nb][01]", n))
    plt, cmap = setup()
    cases, rows = {}, []
    for n in names:
        d = os.path.join(a.runs, n)
        if not os.path.exists(os.path.join(d, n + "_devc.csv")):
            print("%s: no output yet, skipped" % n); continue
        try:
            c = Case(d)
        except Exception as e:
            print("%s: cannot read (%s), skipped" % (n, e)); continue
        cases[n] = c
        o = os.path.join(a.out, n); os.makedirs(o, exist_ok=True)
        s = summarise(c); rows.append(s)
        with open(os.path.join(o, "summary.json"), "w") as f: json.dump(s, f, indent=1)
        try:
            pics = case_pictures(c, o, minutes, a.sheet_minute, plt, cmap)
        except Exception as e:
            pics = []; print("%s: pictures failed (%s)" % (n, e))
        print("%s: %s, summary.json + %d picture(s)" % (n, "finished" if c.finished else "NOT finished (reaches %.0f of %.0f s)" % (c.t[-1], c.t_end), len(pics)))
    if not rows:
        print("nothing to do"); return
    keys = []
    for s in rows:
        for k in s:
            if k not in keys: keys.append(k)
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, keys); w.writeheader()
        for s in rows: w.writerow({k: (" to ".join("%g" % x for x in v) if isinstance(v, list) else v) for k, v in s.items()})
    made = sheets(cases, a.out, a.sheet_minute, plt, cmap) + histories(cases, a.out, plt)
    print("summary.csv (%d cases) and %d comparison picture(s) in %s" % (len(rows), len(made), a.out))


if __name__ == "__main__":
    main()
