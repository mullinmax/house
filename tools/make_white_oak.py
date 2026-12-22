#!/usr/bin/env python3
"""Procedural white oak (Quercus alba) textures for the walkthrough: albedo + normal map, seamless both ways.

    python tools/make_white_oak.py                            the live texture: site/models/textures/white_oak_plain.jpg
                                                              (2048 px) and white_oak_plain_normal.jpg (1024 px),
                                                              and oak_quarter_brown.jpg + _normal.jpg (1024 px)
    python tools/make_white_oak.py OUT_DIR [variant ...]      the mockups, wo_<variant>.jpg (no variant = all of them)

The owner picked C, plain sawn under a water based clear satin (12/1/2026), for the trim, windows, doors, kitchen
cabinets and the guest bath vanity. The other variants stay here for comparison.

Built from how the board is cut out of the log rather than from a photo, so the figure is right for each cut:
  * plain (flat) sawn: the face is a tangent plane through the growth rings, so the rings show as cathedrals and
    long ovals, and the rays are cut across their thin side and read as short dark dashes along the grain.
  * rift sawn: the face is about 45 degrees to the rings, so the rings are tight straight pinstripes and the rays
    are only small streaks ("comb grain").
  * quarter sawn: the face is radial, the rings are straight pinstripes and the face runs along the ray sheets,
    which shows the white oak ray fleck: satin flakes a few cm across.
White oak specifics used: 2.5 to 4 mm rings, a ring porous earlywood band (darker on a finished face) that starts
abruptly and fades into the latewood, very wide and tall rays, an olive grey cast to the heartwood, and a
board to board tone spread of a few percent in a glued up panel.

The tile is 0.8 m square (the material's tile in make_house.py) holding a glue up of 4 boards, 0.2 m each, so the
left/right seam is a board joint. Along the grain every field is periodic in the tile length.
"""
import os, sys
import numpy as np
from PIL import Image

N = 2048                       # px per tile
TILE_MM = 800.0                # tile size
MMPX = TILE_MM / N
BOARDS = 4

# Finish colours: the mean sRGB colour of the finished face (latewood and earlywood averaged together), and the
# roughness the walkthrough material should use with it. Values from finished white oak samples:
#   natural  = a "raw look" finish (Rubio Monocoat Pure, Bona NordicSeal, Loba Invisible): almost the sanded wood
#   clear    = a water based clear poly (Bona, General Finishes High Performance): a touch darker, still no amber
#   amber    = an oil based or oil modified poly: the classic honey cast, darkens and yellows with age
FINISH = {
    "natural": dict(rgb=(214, 190, 157), rough=0.62),
    "clear":   dict(rgb=(203, 172, 132), rough=0.48),
    "amber":   dict(rgb=(196, 151, 100), rough=0.45),
    # medium brown wiping stain under satin, as on the owner's own bathroom cabinet (photo, 12/22/2026): the stain sits in the
    # open pores and hardly takes on the ray flecks, so both read much stronger. ring / fleck / dash = how strong each is
    "brown":   dict(rgb=(134, 96, 65), rough=0.45, ring=0.12, fleck=0.20, dash=0.1, stained=True),
}
VARIANTS = {                   # name: (cut, finish)
    "rift_natural": ("rift", "natural"),
    "rift_clear": ("rift", "clear"),
    "plain_clear": ("plain", "clear"),
    "quarter_natural": ("quarter", "natural"),
    "plain_amber": ("plain", "amber"),
    "quarter_brown": ("quarter", "brown"),
}


def pnoise(rng, sx, sy, shape=(N, N)):
    """Seamless Gaussian noise, unit spread, correlation lengths sx (across) and sy (along the grain) in mm."""
    w = rng.standard_normal(shape)
    fy = np.fft.fftfreq(shape[0], MMPX)[:, None]
    fx = np.fft.fftfreq(shape[1], MMPX)[None, :]
    f = np.exp(-2 * (np.pi ** 2) * ((fx * sx) ** 2 + (fy * sy) ** 2))
    o = np.real(np.fft.ifft2(np.fft.fft2(w) * f))
    return (o - o.mean()) / (o.std() + 1e-9)


def splat(field, rng, count, cx_range, half_u, half_v, value, tilt=0.0, rough=None, power=2.0):
    """Adds `count` soft elliptic marks (rays) to `field`, wrapping in y, clipped to columns cx_range (one board)."""
    c0, c1 = cx_range
    for _ in range(count):
        cx = rng.uniform(c0, c1); cy = rng.uniform(0, N)
        hu = rng.uniform(*half_u) / MMPX; hv = rng.uniform(*half_v) / MMPX
        th = np.radians(rng.uniform(-tilt, tilt))
        r = int(max(hu, hv) + 2)
        xs = np.arange(int(cx) - r, int(cx) + r + 1); ys = np.arange(int(cy) - r, int(cy) + r + 1)
        xs = xs[(xs >= c0) & (xs < c1)]
        if not len(xs): continue
        X, Y = np.meshgrid(xs - cx, ys - cy)
        a = (X * np.cos(th) + Y * np.sin(th)) / hu; b = (-X * np.sin(th) + Y * np.cos(th)) / hv
        d = np.abs(a) ** power + np.abs(b) ** power
        if rough is not None:                                   # ragged edge for the big flecks
            d = d * (1 + rough * rng.standard_normal(d.shape).clip(-2, 2) * 0.5)
        m = np.clip(1.4 - d, 0, 1) ** 0.7
        field[np.ix_(ys % N, xs)] = np.maximum(field[np.ix_(ys % N, xs)], m * value)


def make(cut, finish, seed=7):
    rng = np.random.default_rng(seed)
    FN = FINISH[finish]
    Y = np.arange(N)[:, None] * MMPX * np.ones((1, N))
    ring = np.zeros((N, N)); fleck = np.zeros((N, N)); dash = np.zeros((N, N)); tone = np.ones((N, N))
    wob = pnoise(rng, 3, 140)                                   # rings wander a little (fine, mostly along the grain)
    wob2 = pnoise(rng, 60, 420)                                 # and slowly
    fib = pnoise(rng, 0.35, 9)                                  # fibre streaks
    porefield = pnoise(rng, 0.25, 0.9)                          # individual pores, about 0.3 mm wide and 1 to 2 long
    bw = N // BOARDS
    for k in range(BOARDS):
        cols = slice(k * bw, (k + 1) * bw)
        u = (np.arange(bw) * MMPX)[None, :] * np.ones((N, 1))   # mm across this board
        y = Y[:, cols]
        rw = rng.uniform(2.6, 3.8)                              # ring width, mm
        ph0 = rng.uniform(0, 1)
        if cut == "plain":
            D = rng.uniform(55, 120)                            # face distance from the pith, mm
            c = rng.uniform(0.25, 0.75) * bw * MMPX             # where the heart of the cathedral sits across the board
            # the saw is not parallel to the log axis and the log tapers: the face dives in and out of the rings
            p1, p2 = rng.uniform(0, 2 * np.pi, 2)
            dD = 7.0 * np.sin(2 * np.pi * y / TILE_MM + p1) + 2.5 * np.sin(4 * np.pi * y / TILE_MM + p2)
            R = np.sqrt((D + dD) ** 2 + (u - c) ** 2)
            ang = np.degrees(np.arctan2(np.abs(u - c), D + dD))  # 0 = tangential face, 90 = radial
        else:
            a = rng.uniform(38, 52) if cut == "rift" else rng.uniform(80, 89)
            R = u * np.sin(np.radians(a)) + rng.uniform(40, 120)
            ang = np.full_like(R, a)
        ph = R / rw + 0.12 * wob[:, cols] + 0.6 * wob2[:, cols] + ph0
        f = ph - np.floor(ph)
        # earlywood pore band: starts hard at f = 0, fades over about a third of the ring
        ew = np.exp(-f / 0.16) + 0.3 * np.exp(-(1 - f) / 0.03)
        ring[:, cols] = ew
        tone[:, cols] = rng.uniform(0.95, 1.05) * (1 + 0.025 * pnoise(rng, 60, 400, (N, bw)))
        # rays
        rect = (k * bw, (k + 1) * bw)
        area = bw * MMPX * TILE_MM / 100                         # cm2 of this board in the tile
        if cut == "plain":
            splat(dash, rng, int(area * 0.6), rect, (0.2, 0.4), (1.5, 6), 0.6, tilt=2)            # ray dashes
            splat(dash, rng, int(area * 0.12), rect, (0.35, 0.7), (6, 22), 1.0, tilt=2)
            # near the board edges the face turns rift: a few small flecks there
            side = (ang > 55).mean() > 0.05
            if side:
                tmp = np.zeros((N, N)); splat(tmp, rng, int(area * 0.08), rect, (2, 6), (1.5, 4), 1.0, tilt=25, rough=0.6)
                fleck[:, cols] = np.maximum(fleck[:, cols], tmp[:, cols] * (ang > 50))
        elif cut == "rift":
            splat(dash, rng, int(area * 0.35), rect, (0.25, 0.6), (1.5, 5), 0.5, tilt=12)
            splat(fleck, rng, int(area * 0.12), rect, (1.5, 4), (1, 3), 0.7, tilt=30, rough=0.6)
        else:
            splat(fleck, rng, int(area * 0.03), rect, (6, 26), (2, 7), 1.0, tilt=22, rough=0.5, power=1.2)
            splat(fleck, rng, int(area * 0.10), rect, (2, 7), (0.8, 3), 0.8, tilt=25, rough=0.5, power=1.2)
            splat(dash, rng, int(area * 0.3), rect, (0.3, 0.8), (2, 6), 0.6, tilt=15)
    pores = np.clip(porefield * 0.9 + 0.3, 0, 1.5)                              # pores show in the earlywood band
    mineral = pnoise(rng, 4, 160)                                             # faint grey olive streaks along the grain

    stain = 1.0
    if FN.get("stained"):
        # ray flecks as ribbons that wander up the board (contour bands of a slow field, broken up along their length), and
        # stain filled pores as short dark dashes along the grain that stop at the flecks
        r2 = np.random.default_rng(seed + 1)
        slow = pnoise(r2, 32, 75) * 1.9 + 0.05 * pnoise(r2, 4, 6)
        band = np.abs(slow * 1.7 - np.round(slow * 1.7))                      # 0 on a ribbon's centre line
        width = 0.15 + 0.08 * pnoise(r2, 12, 24)
        ribbon = np.clip((width - band) / 0.07, 0, 1) * np.clip(1.6 * pnoise(r2, 6, 14) + 0.5, 0, 1)
        fleck = np.maximum(0.35 * fleck, ribbon)
        dashes = np.clip((pnoise(r2, 0.3, 3) - 0.0) / 1.1, 0, 1)
        stain = 1 - 0.5 * dashes * (1 - 0.85 * ribbon)
    # albedo as a multiplier on the finish colour
    lum = tone * (1 - FN.get("ring", 0.17) * ring * (0.55 + 0.45 * pores)) * (1 - FN.get("dash", 0.13) * dash) * (1 + FN.get("fleck", 0.10) * fleck) \
        * (1 + 0.012 * mineral) * (1 + 0.035 * fib) * stain
    lum = lum / lum.mean()
    base = np.array(FINISH[finish]["rgb"], float)
    # the darker parts of oak are also a little more saturated and toward olive brown; flecks go creamier
    sat = 1 + 0.6 * (1 - lum)
    grey = base.mean()
    col = (grey + (base - grey)[None, None, :] * sat[..., None]) * lum[..., None]
    col[..., 2] *= (1 - 0.04 * fleck)
    col[..., 1] *= (1 - 0.01 * np.clip(mineral, 0, None))
    col = col * (base / col.reshape(-1, 3).mean(0))                           # hold the mean colour exactly
    alb = np.clip(col, 0, 255).astype(np.uint8)

    # height: open pores sink in the earlywood, rays stand a hair proud; matte finishes leave more of it
    h = -0.9 * ring * pores - 0.25 * dash + 0.15 * fleck + 0.08 * fib
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    k = 0.9
    nrm = np.dstack([-gx * k, gy * k, np.ones_like(h)])                     # three.js tangent space, OpenGL green up
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    nimg = ((nrm * 0.5 + 0.5) * 255).astype(np.uint8)
    return alb, nimg


def seed_of(n):
    return 11 + list(VARIANTS).index(n)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "textures")
        a, nm = make(*VARIANTS["plain_clear"], seed=seed_of("plain_clear"))
        Image.fromarray(a).save(os.path.join(T, "white_oak_plain.jpg"), quality=88)
        Image.fromarray(nm).resize((N // 2, N // 2), Image.LANCZOS).save(os.path.join(T, "white_oak_plain_normal.jpg"), quality=90)
        print("white_oak_plain", a.reshape(-1, 3).mean(0).round(), "rough", FINISH["clear"]["rough"])
        a, nm = make(*VARIANTS["quarter_brown"], seed=seed_of("quarter_brown"))     # the cabinet over the hall bath toilet
        for im, nme, q in ((a, "oak_quarter_brown", 86), (nm, "oak_quarter_brown_normal", 88)):
            Image.fromarray(im).resize((N // 2, N // 2), Image.LANCZOS).save(os.path.join(T, nme + ".jpg"), quality=q)
        sys.exit()
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    names = sys.argv[2:] or list(VARIANTS)
    for n in names:
        cut, fin = VARIANTS[n]
        a, nm = make(cut, fin, seed=seed_of(n))
        Image.fromarray(a).save(os.path.join(out, f"wo_{n}.jpg"), quality=90)
        Image.fromarray(nm).save(os.path.join(out, f"wo_{n}_normal.jpg"), quality=92)
        print(n, a.reshape(-1, 3).mean(0).round(), "rough", FINISH[fin]["rough"])
