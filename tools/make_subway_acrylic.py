"""Molded acrylic subway surround for the hall tub mockup (owner, 12/12/2026: American Bath Industries style
thermoformed acrylic, 6 x 3 in subway relief in glossy white, no grout). The "joints" are soft rounded valleys
pressed into one sheet, not grout lines, so the texture is mostly a normal map with a little shading in the valleys.

One repeat is 12 x 12 in: two 6 in tiles across, four 3 in rows, running bond. Writes subway_acrylic.jpg and
subway_acrylic_normal.jpg (the walkthrough's planar UVs keep the rows level on every wall).
python tools/make_subway_acrylic.py"""
import os
import numpy as np
from PIL import Image

N = 1024
PX_IN = N / 12.0                       # pixels per inch
JOINT = 0.10                           # flat bottom half width of a valley, in
SHOULDER = 0.30                        # width of the rounded shoulder from valley bottom to tile face, in
DEPTH = 0.09                           # valley depth, in (shallow: wipes clean)

rows, cols = np.mgrid[0:N, 0:N].astype(float) / PX_IN       # inches; rows run vertically
r_in = rows % 3.0                                             # distance into the 3 in row
d_h = np.minimum(r_in, 3.0 - r_in)                            # to the nearest horizontal joint
row_k = np.floor(rows / 3.0)
c_in = (cols + 3.0 * (row_k % 2)) % 6.0                       # running bond: odd rows shift 3 in
d_v = np.minimum(c_in, 6.0 - c_in)
d = np.minimum(d_h, d_v)
t = np.clip((d - JOINT) / SHOULDER, 0, 1)
h = DEPTH * (0.5 - 0.5 * np.cos(np.pi * t))                   # 0 in the valley, DEPTH on the tile face, rounded both ends


def normal_map(hf):
    gy, gx = np.gradient(hf * PX_IN, edge_order=2)            # slope per inch along rows (down) and columns (right)
    gy = (np.roll(hf, -1, 0) - np.roll(hf, 1, 0)) * PX_IN / 2  # periodic, so the edges tile
    gx = (np.roll(hf, -1, 1) - np.roll(hf, 1, 1)) * PX_IN / 2
    n = np.dstack([-gx, gy, np.ones_like(hf)])                # image rows run down, texture v runs up
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).round().astype(np.uint8)


def albedo(hf):
    ao = hf / DEPTH                                           # 1 on the face, 0 in the valley
    v = 246 - 9 * (1 - ao) ** 2                     # only a hint of shade: relief, not grout
    return np.clip(v, 0, 255).astype(np.uint8)


out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "textures")
for suf, hf in (("", h),):
    Image.fromarray(albedo(hf), "L").convert("RGB").save(os.path.join(out, f"subway_acrylic{suf}.jpg"), quality=90)
    Image.fromarray(normal_map(hf), "RGB").save(os.path.join(out, f"subway_acrylic{suf}_normal.jpg"), quality=92)
    print("wrote", f"subway_acrylic{suf}.jpg and _normal.jpg")
