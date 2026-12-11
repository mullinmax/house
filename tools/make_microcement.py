"""Microcement texture for the master shower mockup (owner, 12/11/2026): a seamless 1024 px trowelled plaster look.
Soft low frequency clouding (the trowel passes) plus faint fine grain, near white so the material colour tints it.
python tools/make_microcement.py  ->  site/models/textures/microcement.jpg"""
import os
import numpy as np
from PIL import Image

N = 1024
rng = np.random.default_rng(1211)


def band(lo, hi, aniso=1.0):
    """periodic noise from a band of spatial frequencies (FFT filtered white noise tiles seamlessly)"""
    f = np.fft.fftfreq(N)[:, None], np.fft.fftfreq(N)[None, :]
    r = np.sqrt((f[0] * aniso) ** 2 + f[1] ** 2) * N
    m = np.exp(-((np.log(r + 1e-6) - np.log((lo * hi) ** 0.5)) ** 2) / (2 * np.log(hi / lo) ** 2 / 4))
    n = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((N, N))) * m))
    return (n - n.mean()) / n.std()


clouds = 0.6 * band(2, 6) + 0.4 * band(6, 18, aniso=1.6)          # trowel clouding, a little stretched one way
swirl = band(18, 60, aniso=2.2)                                    # short trowel strokes
grain = band(120, 400)                                             # sand in the top coat
v = 232 + 4.5 * clouds + 2.0 * swirl + 1.2 * grain
img = np.clip(v, 0, 255).astype(np.uint8)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "textures", "microcement.jpg")
Image.fromarray(img, "L").convert("RGB").save(out, quality=88)
print("wrote", os.path.normpath(out), img.mean().round(1), img.min(), img.max())
