"""Rubber duck stamp wallpaper for the hall bath mockup (owner, 12/12/2026): one colour duck stamps in a half drop
grid on the painted wall, baked into one seamless texture (wall colour + stamp colour) so the material colour is white.
Colours, tile size and duck size come from [room_paint.hall_bath] in model/config.toml.
python tools/make_duck_stamp.py  ->  site/models/textures/duck_stamp.jpg and duck_stamp_m.jpg (mirrored)"""
import os
import tomllib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
P = tomllib.load(open(os.path.join(ROOT, "model", "config.toml"), "rb"))["room_paint"]["hall_bath"]
S = P["stamp"]
N = 1024                                   # px per tile
SS = 4                                     # supersampling for clean edges
tile_m = S["tile_m"]
duck_px = S["duck_in"] * 0.0254 / tile_m * N
rng = np.random.default_rng(1212)


def hexrgb(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def duck_mask(w):
    """one duck facing right, w px wide; returns an L image (255 = ink)"""
    W_, H_ = int(w * 1.1) * SS, int(w * 0.95) * SS
    im = Image.new("L", (W_, H_), 0); d = ImageDraw.Draw(im)
    u = w * SS
    X = lambda x: x * u + 0.05 * u
    Y = lambda y: H_ - (y * u + 0.04 * u)                                    # y up
    E = lambda cx, cy, rx, ry, f: d.ellipse([X(cx - rx), Y(cy + ry), X(cx + rx), Y(cy - ry)], fill=f)
    E(0.47, 0.30, 0.43, 0.25, 255)                                           # body
    d.polygon([(X(0.08), Y(0.40)), (X(-0.03), Y(0.62)), (X(0.30), Y(0.47))], fill=255)   # tail flick
    E(0.18, 0.43, 0.15, 0.10, 255)
    d.rectangle([X(-0.1), Y(0.07), X(1.1), Y(-0.2)], fill=0)                # flat bottom
    E(0.70, 0.67, 0.205, 0.20, 255)                                          # head
    d.polygon([(X(0.84), Y(0.66)), (X(1.02), Y(0.62)), (X(0.98), Y(0.56)), (X(0.84), Y(0.57))], fill=255)   # beak
    E(0.62, 0.48, 0.10, 0.06, 255)                                           # neck
    E(0.745, 0.715, 0.033, 0.033, 0)                                         # eye (bare wall)
    d.arc([X(0.20), Y(0.50), X(0.62), Y(0.24)], 15, 150, fill=0, width=int(0.035 * u))     # wing line (bare wall)
    return im.resize((W_ // SS, H_ // SS), Image.LANCZOS)


ink = np.zeros((N, N), float)
m = duck_mask(duck_px)
mw, mh = m.size
for cx, cy in [(0.25, 0.25), (0.75, 0.75)]:                                  # half drop: two stamps per tile
    a = np.asarray(m, float) / 255
    x0, y0 = int(cx * N - mw / 2), int(cy * N - mh / 2)
    for dx in (-N, 0, N):                                                    # wrap so the tile is seamless
        for dy in (-N, 0, N):
            xs, ys = x0 + dx, y0 + dy
            ax0, ay0 = max(0, -xs), max(0, -ys)
            bx0, by0 = max(0, xs), max(0, ys)
            bx1, by1 = min(N, xs + mw), min(N, ys + mh)
            if bx1 > bx0 and by1 > by0:
                ink[by0:by1, bx0:bx1] = np.maximum(ink[by0:by1, bx0:bx1], a[ay0:ay0 + by1 - by0, ax0:ax0 + bx1 - bx0])

# hand stamped: ink a little uneven, with a few light voids
f = np.fft.fftfreq(N)[:, None] ** 2 + np.fft.fftfreq(N)[None, :] ** 2
blot = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((N, N))) * np.exp(-f * N * N / (2 * 40 ** 2))))
blot = (blot - blot.mean()) / blot.std()
cover = np.clip(S.get("opacity", 0.92) - 0.07 * np.clip(blot - 0.8, 0, None) - 0.02 * blot, 0.55, 1.0)
alpha = ink * cover
wall, st = hexrgb(P["color"]), hexrgb(S["color"])
grain = 1.0 + 0.012 * rng.standard_normal((N, N))                            # faint roller texture
img = (wall[None, None] * (1 - alpha[..., None]) + st[None, None] * alpha[..., None]) * grain[..., None]
out = os.path.join(ROOT, "site", "models", "textures", "duck_stamp.jpg")
im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
im.save(out, quality=90)
# the walkthrough maps u along +x / +y, which reads mirrored from inside on walls whose room is on the +x side or the -y
# side; those faces use this flipped copy so every duck faces the same way round, as a real stamp would
im.transpose(Image.FLIP_LEFT_RIGHT).save(out.replace(".jpg", "_m.jpg"), quality=90)
print("wrote", os.path.normpath(out), "and its mirror,", f"duck {duck_px:.0f} px of {N}, tile {tile_m} m")
