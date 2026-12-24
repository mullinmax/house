#!/usr/bin/env python3
"""Writes the kitchen cabinets' oak, KraftMaid "Short Bread", matched to the owner's sample photos of 12/22/2026:
site/models/textures/shortbread_oak.jpg (2048 px) and shortbread_oak_normal.jpg (1024 px), seamless both ways.

    python tools/make_shortbread_oak.py [OUT_DIR]

The photos hold a 3.2 in wide door frame sample on white printer paper. Its colour was read against the paper beside it, so
the lamp's colour drops out, away from the lamp's glare. The grain was scaled off the paper too: straight, a ragged band of
open pores about every 9 mm, and thin dark dashes 4 to 12 mm long scattered between the bands. The sample shows no ray
fleck, so none is drawn although the finish was described as quarter sawn. Counted straight across the grain on the photos,
squared up on the 8.5 x 11 in sheet, the sample has 20 to 23 dark lines per inch, bands and dashes together; the texture is
tuned to the same count (12/23/2026, it had about 15).

The tile is 0.5 m (the material's tile in make_house.py), finer than the house white oak's 0.8 m because the pores are only
about 0.3 mm wide. It is a glue up of 5 boards, so left/right seams are board joints.
"""
import os, sys
import numpy as np
from PIL import Image
import make_white_oak as wo
from make_white_oak import N, pnoise, splat

TILE_MM = 500.0
MMPX = wo.MMPX = TILE_MM / N     # pnoise and splat work in mm through the module's scale

# Mean sRGB of the face. The photos read (203, 146, 90) against the paper, but the phone's contrast curve deepens a wood's
# colour and the walkthrough's tone mapping does it again, so it is eased back until the walkthrough lands inside the range
# of the photos (about 185, 130, 80 on screen beside a white of 215).
RGB = (201, 157, 105)
BOARDS = 5


def make(seed=23):
    rng = np.random.default_rng(seed)
    band = np.zeros((N, N)); dash = np.zeros((N, N)); tone = np.ones((N, N))
    wob, slow = pnoise(rng, 6, 70), pnoise(rng, 30, 260)        # the bands wander along the grain
    fib = pnoise(rng, 0.2, 14)                                  # fibre streaks
    pores = np.clip(0.8 * pnoise(rng, 0.12, 3.0) + 0.45, 0, 1.7)   # open pores: thin ragged streaks
    wide = np.clip(1 + 0.4 * pnoise(rng, 5, 40), 0.3, 2)        # a band swells and thins out
    ends = np.linspace(0, N, BOARDS + 1).astype(int)
    for c0, c1 in zip(ends[:-1], ends[1:]):
        c = slice(c0, c1)
        u = (np.arange(c1 - c0) * MMPX)[None, :]
        ph = u / rng.uniform(8.0, 11.0) + 0.2 * wob[:, c] + 0.8 * slow[:, c] + rng.uniform(0, 1)
        f = np.abs(ph - np.floor(ph) - 0.5)                     # 0 in the middle of a band
        band[:, c] = np.exp(-(f / (0.15 * wide[:, c])) ** 2)
        tone[:, c] = rng.uniform(0.965, 1.035)
        area = (c1 - c0) * MMPX * TILE_MM / 100
        splat(dash, rng, int(area * 11), (c0, c1), (0.10, 0.17), (2.5, 7), 1.0, tilt=1.2)
    streak = np.clip(band * pores, 0, 1.3)
    lum = tone * (1 - 0.25 * streak) * (1 - 0.08 * band) * (1 - 0.27 * dash) * (1 + 0.035 * fib) * (1 + 0.015 * slow)
    lum /= lum.mean()
    base = np.array(RGB, float)
    col = base * np.dstack([lum ** 0.75, lum ** 1.2, lum ** 1.6])   # the pores go to a warm brown, not to grey
    col *= base / col.reshape(-1, 3).mean(0)
    h = -0.9 * streak - 0.35 * dash + 0.05 * fib
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    nrm = np.dstack([-gx * 0.9, gy * 0.9, np.ones_like(h)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    return np.clip(col, 0, 255).astype(np.uint8), ((nrm * 0.5 + 0.5) * 255).astype(np.uint8)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "textures")
    os.makedirs(out, exist_ok=True)
    a, n = make()
    Image.fromarray(a).save(os.path.join(out, "shortbread_oak.jpg"), quality=88)
    Image.fromarray(n).resize((N // 2, N // 2), Image.LANCZOS).save(os.path.join(out, "shortbread_oak_normal.jpg"), quality=90)
    print("shortbread_oak", a.reshape(-1, 3).mean(0).round())
