# Room splats

A test of drawing a room as a trained gaussian splat in the walkthrough (the "Splat (test)" button, off by default).
The kitchen is first. Walking, collisions and doors still use the normal meshes. The splat is drawn over them while
you stand inside its bounds.

## How the lights work

Light adds up, so the bake renders each light group on its own (daylight, ceiling cans, island pendants, under
cabinet), in linear light. Every gaussian learns one colour per group. The viewer draws the sum of the groups' colours
times their weights, and a light button eases its group's weight between 0 and 1.

## Steps

1. **Bake views** (headless Chromium, the real walkthrough):
   `node tools/splat/bake.mjs tools/splat/kitchen.json /work/splat/kitchen-raster --views 300 --gpu`
   This makes one half float picture per group plus depth for each camera spot (`cameras.json` lists them).
   With `--photo 256` it uses Photo mode's path tracer instead (a smaller set, for stage 2). Leave out `--gpu` to use
   SwiftShader (about 7 s a view for the raster bake).
2. **Stage 1, shape** (gsplat, CUDA):
   `python tools/splat/train.py /work/splat/kitchen-raster /work/splat/out1 --steps 30000 --name kitchen`
3. **Stage 2, colours** from the path traced views, with the shape frozen:
   `python tools/splat/train.py /work/splat/kitchen-photo /work/splat/out2 --init /work/splat/out1/ckpt.pt --colors-only --steps 8000 --name kitchen`
4. Copy `kitchen.hspl` to `site/models/splat/`.

`train.py --cpu` swaps in a tiny dense rasteriser so the whole pipeline can be smoke tested without a GPU (a few
thousand gaussians at most).

## Files

- `kitchen.json`: camera spot volume, splat bounds (plan feet), picture size, layers, light groups and fixtures.
- `bake.mjs`, `train.py`: above. `site/splat.js`: the viewer side (format notes at its top).
