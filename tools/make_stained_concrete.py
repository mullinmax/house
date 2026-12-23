"""Texture of an acid stained, sealed concrete floor (owner, 12/22/2026: a more realistic floor).
python tools/make_stained_concrete.py  ->  site/models/textures/
  stained_concrete.jpg         how much stain took, over the whole slab so nothing repeats (white = light, mid grey = the
                               stain's own colour, black = where it pooled). site/house.js colours it from config.toml.
  stained_concrete_rough.jpg   seamless: the sealer's patchy gloss (multiplies the roughness)
  stained_concrete_normal.jpg  seamless: the gentle waves a power trowel leaves, which break up reflections"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W_FT, D_FT = 43.0833, 52.0                       # the slab
NX = 2048
NY = round(NX * D_FT / W_FT)
PX = NX / W_FT                                   # pixels per foot
rng = np.random.default_rng(1222)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "textures")


def noise(ny, nx, small, big, slope=1.0):
    """fractal noise with features from `small` to `big` pixels across (FFT filtered, so it also tiles)"""
    fy, fx = np.fft.fftfreq(ny)[:, None], np.fft.rfftfreq(nx)[None, :]
    f = np.sqrt(fy ** 2 + fx ** 2) + 1e-9
    m = f ** -slope * np.exp(-(f * small) ** 2) * (1 - np.exp(-(f * big) ** 2))
    n = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((ny, nx)).astype(np.float32)) * m, s=(ny, nx))
    return ((n - n.mean()) / n.std()).astype(np.float32)


def warp(a, dx, dy):
    ny, nx = a.shape
    y, x = np.mgrid[0:ny, 0:nx].astype(np.float32)
    x, y = (x + dx) % nx, (y + dy) % ny
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    fx, fy = x - x0, y - y0
    x0 %= nx; y0 %= ny
    x1, y1 = (x0 + 1) % nx, (y0 + 1) % ny
    return (a[y0, x0] * (1 - fx) + a[y0, x1] * fx) * (1 - fy) + (a[y1, x0] * (1 - fx) + a[y1, x1] * fx) * fy


def stain():
    ft = PX
    sx, sy = noise(NY, NX, 0.25 * ft, 3 * ft, 1.6), noise(NY, NX, 0.25 * ft, 3 * ft, 1.6)
    cloud = warp(noise(NY, NX, 0.06 * ft, 3.5 * ft, 1.55), 0.45 * ft * sx, 0.45 * ft * sy)      # marbled clouds, a hand to a few feet
    mid = warp(noise(NY, NX, 2, 0.7 * ft, 1.2), 0.12 * ft * sy, 0.12 * ft * sx)                 # mottling inside them
    vein = warp(noise(NY, NX, 0.1 * ft, 2 * ft, 1.5), 0.3 * ft * sy, 0.3 * ft * sx)
    vein = np.exp(-(vein / 0.07) ** 2) * np.clip(0.5 + 0.6 * sx, 0, 1)                         # tide lines where a puddle of stain dried
    fine = noise(NY, NX, 0.8, 5, 0.3)                                                          # the cement's own grain
    # faint arcs from the power trowel
    tr = Image.new("L", (NX, NY), 128); d = ImageDraw.Draw(tr)
    for _ in range(900):
        r = rng.uniform(1.0, 2.0) * ft; x, y = rng.uniform(0, NX), rng.uniform(0, NY); a = rng.uniform(0, 360)
        d.arc([x - r, y - r, x + r, y + r], a, a + rng.uniform(30, 110), fill=int(128 + rng.choice([-1, 1]) * rng.uniform(15, 60)), width=int(rng.integers(1, 5)))
    tr = (np.asarray(tr.filter(ImageFilter.GaussianBlur(1.3)), np.float32) - 128) / 60
    big = noise(NY, NX, 1.2 * ft, 9 * ft, 1.6)                                                 # some areas took more stain than others
    v = 0.62 * cloud + 0.28 * big + 0.28 * mid - 0.25 * vein + 0.17 * fine + 0.22 * tr
    v = v - v.mean()
    v = np.tanh(v / 1.9) * 1.9 / v.std()
    img = np.clip(128 + 40 * v, 0, 255).astype(np.uint8)
    Image.fromarray(img, "L").save(os.path.join(OUT, "stained_concrete.jpg"), quality=78)
    return img


def tiles(n=512):
    g = 0.7 * noise(n, n, 6, 170, 1.3) + 0.3 * noise(n, n, 1, 10, 0.4)
    Image.fromarray(np.clip(205 + 26 * g, 0, 255).astype(np.uint8), "L").convert("RGB").save(os.path.join(OUT, "stained_concrete_rough.jpg"), quality=82)
    h = noise(n, n, 12, 200, 1.8) + 0.02 * noise(n, n, 1.2, 8, 0.4)
    gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 3, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 3
    nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
    nm = np.stack([-gx * nz, gy * nz, nz], -1)
    Image.fromarray(np.clip(nm * 127.5 + 127.5, 0, 255).astype(np.uint8)).save(os.path.join(OUT, "stained_concrete_normal.jpg"), quality=88)


if __name__ == "__main__":
    s = stain(); tiles()
    print("wrote", s.shape, s.mean().round(1), s.std().round(1), [os.path.getsize(os.path.join(OUT, f"stained_concrete{k}.jpg")) // 1024 for k in ("", "_rough", "_normal")], "KB")
