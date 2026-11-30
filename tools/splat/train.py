"""Train a room's gaussian splat from bake.mjs views (gsplat, CUDA).

    python train.py <views_dir> <out_dir> [--steps 30000] [--init ckpt.pt] [--colors-only] [--scale 1] [--cpu]

Every gaussian has one linear RGB colour per light group (daylight, ceiling cans, pendants, ...). A view renders all of
them at once as 3*K channels; channel group k is compared with the bake's picture of light group k alone. Because light
adds up, the viewer can then show any mix of groups by weighting those colours.

Two stages, as planned with Maxwell:
  1. shape: many quick raster views (bake.mjs default) teach positions, sizes, rotations, opacities and first colours,
     helped by the bake's depth pictures and by an alpha target (1 where the pixel sees something inside the room's
     bounds, 0 for sky and for anything outside, so the viewer can draw the normal scene there).
  2. colours: --init <stage 1 checkpoint> --colors-only on fewer path traced views (bake.mjs --photo SPP) moves only
     the colours, so bounced light and soft shadows land on the shape learned in stage 1.

Writes ckpt.pt (resume / stage 2) and <name>.hspl (the viewer's format, see export()).
"""
import argparse, json, math, os, struct, time
import numpy as np
import torch
import torch.nn.functional as Fn

FT = 0.3048
p = argparse.ArgumentParser()
p.add_argument('views'); p.add_argument('out')
p.add_argument('--steps', type=int, default=30000)
p.add_argument('--init'); p.add_argument('--colors-only', action='store_true')
p.add_argument('--scale', type=float, default=1.0, help='downscale the views (2 = half size), for quick tests')
p.add_argument('--cpu', action='store_true', help="gsplat's pure torch rasteriser, no densification: a smoke test only")
p.add_argument('--stride', type=int, default=3, help='every Nth pixel of every view seeds a gaussian')
p.add_argument('--voxel', type=float, default=0.012, help='metres; seeds closer than this are merged')
p.add_argument('--max-init', type=int, default=600000)
p.add_argument('--depth-w', type=float, default=0.2); p.add_argument('--alpha-w', type=float, default=0.3)
p.add_argument('--log-every', type=int, default=200); p.add_argument('--save-every', type=int, default=5000)
p.add_argument('--name', default='room')
p.add_argument('--strategy', choices=['default', 'mcmc'], default='default', help='mcmc: a fixed budget of gaussians (--cap), usually as good with far fewer')
p.add_argument('--cap', type=int, default=400000)
p.add_argument('--aa', action='store_true', help="gsplat's antialiased rasteriser (fewer shimmering thin lines and less blur up close)")
p.add_argument('--sh-day', type=int, default=0, choices=[0, 1], help='1: daylight gets view dependent colour (first order spherical harmonics) for shine')
p.add_argument('--gain', action='store_true', help='with --colors-only: keep every colour from --init and learn only a brightness per light group '
               '(one room-wide, plus a small, smooth one per gaussian). Path traced views are few and grainy; free colours learn the grain as glitter')
p.add_argument('--gain-reg', type=float, default=0.05, help='--gain: pull of each gaussian toward the room-wide brightness')
p.add_argument('--gain-smooth', type=float, default=0.5, help='--gain: pull of each gaussian toward its 8 nearest neighbours')
a = p.parse_args()
dev = torch.device('cpu' if a.cpu else 'cuda')
os.makedirs(a.out, exist_ok=True)
torch.manual_seed(0); np.random.seed(0)

# ------------------------------------------------------------------ views
cam = json.load(open(os.path.join(a.views, 'cameras.json')))
G = [g['id'] for g in cam['groups']]; K = len(G)
W0, H0 = cam['w'], cam['h']
W, H = int(round(W0 / a.scale)), int(round(H0 / a.scale))
fx, fy, cx, cy = cam['fl_x'] / a.scale, cam['fl_y'] / a.scale, cam['cx'] / a.scale, cam['cy'] / a.scale
b = cam['bounds_ft']; bmin = torch.tensor([b['x'][0], b['z'][0], b['y'][0]]) * FT; bmax = torch.tensor([b['x'][1], b['z'][1], b['y'][1]]) * FT  # three.js axes
GL2CV = torch.diag(torch.tensor([1., -1., -1., 1.]))


def load(name, ch):
    x = np.fromfile(os.path.join(a.views, f'{name}.f16'), dtype=np.float16).reshape(H0, W0, ch)
    t = torch.from_numpy(x.astype(np.float32)).permute(2, 0, 1)[None]
    if a.scale != 1: t = Fn.interpolate(t, size=(H, W), mode='area')
    return t[0].permute(1, 2, 0)


frames = []
for f in cam['frames']:
    try:
        imgs = torch.stack([load(f"{f['name']}_{g}", 3) for g in G], 0)          # K,H,W,3
        dep = load(f"{f['name']}_depth", 1)[..., 0]
    except FileNotFoundError:
        continue
    c2w = torch.tensor(f['c2w'], dtype=torch.float32).reshape(4, 4).T @ GL2CV     # three.js stores column major
    frames.append(dict(name=f['name'], img=imgs.half(), depth=dep, c2w=c2w))
print(f'{len(frames)} views, {K} groups {G}, {W}x{H}')
Kmat = torch.tensor([[fx, 0, cx], [0, fy, cy], [0, 0, 1.]])
ys, xs = torch.meshgrid(torch.arange(H) + 0.5, torch.arange(W) + 0.5, indexing='ij')
rays = torch.stack([(xs - cx) / fx, (ys - cy) / fy, torch.ones_like(xs)], -1)       # camera space, z = 1


def world_points(fr):
    d = fr['depth']; pc = rays * d[..., None]
    pw = pc @ fr['c2w'][:3, :3].T + fr['c2w'][:3, 3]
    inside = (d > 0) & (pw >= bmin).all(-1) & (pw <= bmax).all(-1)
    return pw, inside


for fr in frames:
    pw, inside = world_points(fr); fr['mask'] = inside.float()

# each group's brightness scale: losses compare log(1 + x/s) so a dim group counts as much as a bright one
scale_k = torch.stack([torch.stack([fr['img'][k].float()[fr['mask'] > 0].flatten().quantile(0.9) if fr['mask'].sum() > 100 else torch.tensor(0.) for fr in frames]).median() for k in range(K)]).clamp(min=1e-3)
print('group scales', dict(zip(G, [round(float(s), 4) for s in scale_k])))

# ------------------------------------------------------------------ gaussians
def seed():
    pts, cols = [], []
    for fr in frames:
        pw, inside = world_points(fr)
        sel = inside[::a.stride, ::a.stride]
        pts.append(pw[::a.stride, ::a.stride][sel]); cols.append(fr['img'][:, ::a.stride, ::a.stride][:, sel].float().permute(1, 0, 2))
    P = torch.cat(pts); C = torch.cat(cols)                                        # N,3 and N,K,3
    key = torch.floor((P - bmin) / a.voxel).long(); key = (key[:, 0] * 100003 + key[:, 1]) * 100019 + key[:, 2]
    uk, inv = torch.unique(key, return_inverse=True)
    n = len(uk); Ps = torch.zeros(n, 3).index_add_(0, inv, P); Cs = torch.zeros(n, K, 3).index_add_(0, inv, C)
    cnt = torch.zeros(n).index_add_(0, inv, torch.ones(len(P)))[:, None]
    Ps /= cnt; Cs /= cnt[..., None]
    if n > a.max_init:
        idx = torch.randperm(n)[:a.max_init]; Ps, Cs = Ps[idx], Cs[idx]
    print(f'seeded {len(Ps)} gaussians from {len(P)} depth samples')
    return Ps, Cs


def knn_scale(P):
    # mean distance to the 3 nearest neighbours, on a coarse grid (no extra libraries)
    out = torch.full((len(P),), a.voxel * 2)
    try:
        from scipy.spatial import cKDTree
        d, _ = cKDTree(P.numpy()).query(P.numpy(), k=4); out = torch.from_numpy(d[:, 1:].mean(1)).float()
    except ImportError:
        pass
    return out.clamp(1e-3, 0.1)


if a.init:
    ck = torch.load(a.init, map_location='cpu'); params0 = ck['params']; scale_k = ck.get('scale_k', scale_k)
    print('init from', a.init, len(params0['means']), 'gaussians')
else:
    P, C = seed()
    params0 = dict(means=P, scales=torch.log(knn_scale(P))[:, None].repeat(1, 3), quats=torch.tensor([[1., 0, 0, 0]]).repeat(len(P), 1),
                   opacities=torch.logit(torch.full((len(P),), 0.5)), colors=torch.log(C.clamp(min=1e-4)))   # colours kept as log
DAY = G.index('day') if 'day' in G else -1
if a.sh_day and DAY >= 0 and 'sh_day' not in params0:
    params0['sh_day'] = torch.zeros(len(params0['means']), 3, 3)          # N, 3 first order coefficients, RGB
if a.strategy == 'mcmc' and not a.init and len(params0['means']) > a.cap // 2:      # MCMC grows to the cap from a smaller start
    keep = torch.randperm(len(params0['means']))[:a.cap // 2]; params0 = {k: v[keep] for k, v in params0.items()}
params = torch.nn.ParameterDict({k: torch.nn.Parameter(v.to(dev).float()) for k, v in params0.items()})
scene_scale = float((bmax - bmin).norm()) / 2
LR = dict(means=1.6e-4 * scene_scale, scales=5e-3, quats=1e-3, opacities=5e-2, colors=1e-2, sh_day=2.5e-3 * float(scale_k[max(DAY, 0)]))
if a.colors_only:
    for k in params: params[k].requires_grad_(k in ('colors', 'sh_day') and not a.gain)
nbr = None
if a.gain:
    assert a.colors_only and a.init, '--gain needs --colors-only and --init'
    N_ = len(params['means'])
    params['gain_room'] = torch.nn.Parameter(torch.zeros(K, device=dev))          # log brightness per group, the whole room
    params['gain'] = torch.nn.Parameter(torch.zeros(N_, K, device=dev))           # per gaussian, on top of that
    LR.update(gain_room=1e-2, gain=1e-2)
    from scipy.spatial import cKDTree
    _P = params['means'].detach().cpu().numpy()
    nbr = torch.from_numpy(cKDTree(_P).query(_P, k=9)[1][:, 1:].astype('int64')).to(dev)   # N, 8
    print(f'gain mode: {N_} gaussians, 8 neighbours each')
optim = {k: torch.optim.Adam([params[k]], lr=LR[k], eps=1e-15) for k in params if params[k].requires_grad}
strategy = None
if not a.cpu and not a.colors_only:
    from gsplat.strategy import DefaultStrategy, MCMCStrategy
    if a.strategy == 'mcmc':
        strategy = MCMCStrategy(cap_max=a.cap, refine_stop_iter=int(a.steps * 0.8), verbose=True)
        strategy.check_sanity(params, optim); sstate = strategy.initialize_state()
    else:
        strategy = DefaultStrategy(refine_stop_iter=int(a.steps * 0.6), reset_every=3000, absgrad=True, grow_grad2d=0.0008, verbose=True)
        strategy.check_sanity(params, optim); sstate = strategy.initialize_state(scene_scale=scene_scale)

if a.cpu:
    def raster(means, quats, scales, opacities, colors, viewmats, Ks, width, height, render_mode, near_plane, **kw):
        """Dense pure torch splatting (every gaussian against every pixel): only for smoke tests with a few thousand."""
        R = viewmats[0, :3, :3]; t = viewmats[0, :3, 3]; pc = means @ R.T + t; z = pc[:, 2]
        ok = z > near_plane
        qn = Fn.normalize(quats, dim=-1); w_, x_, y_, z_ = qn.unbind(-1)
        Rq = torch.stack([1 - 2 * (y_ * y_ + z_ * z_), 2 * (x_ * y_ - w_ * z_), 2 * (x_ * z_ + w_ * y_), 2 * (x_ * y_ + w_ * z_), 1 - 2 * (x_ * x_ + z_ * z_),
                          2 * (y_ * z_ - w_ * x_), 2 * (x_ * z_ - w_ * y_), 2 * (y_ * z_ + w_ * x_), 1 - 2 * (x_ * x_ + y_ * y_)], -1).reshape(-1, 3, 3)
        M = Rq * scales[:, None, :]; S3 = R @ (M @ M.transpose(1, 2)) @ R.T
        k = Ks[0]; zc = z.clamp(min=near_plane)
        J = torch.zeros(len(z), 2, 3); J[:, 0, 0] = k[0, 0] / zc; J[:, 0, 2] = -k[0, 0] * pc[:, 0] / zc ** 2; J[:, 1, 1] = k[1, 1] / zc; J[:, 1, 2] = -k[1, 1] * pc[:, 1] / zc ** 2
        S2 = J @ S3 @ J.transpose(1, 2) + 0.3 * torch.eye(2)
        mu = torch.stack([k[0, 0] * pc[:, 0] / zc + k[0, 2], k[1, 1] * pc[:, 1] / zc + k[1, 2]], -1)
        inv = torch.linalg.inv(S2)
        order = torch.argsort(z); 
        ys_, xs_ = torch.meshgrid(torch.arange(height) + 0.5, torch.arange(width) + 0.5, indexing='ij')
        px = torch.stack([xs_, ys_], -1).reshape(-1, 2)
        d = px[None] - mu[order][:, None]                                           # N,P,2
        e = (d[..., 0] ** 2 * inv[order][:, None, 0, 0] + 2 * d[..., 0] * d[..., 1] * inv[order][:, None, 0, 1] + d[..., 1] ** 2 * inv[order][:, None, 1, 1])
        al = (opacities[order][:, None] * torch.exp(-0.5 * e)).clamp(max=0.99) * ok[order][:, None]
        T_ = torch.cumprod(torch.cat([torch.ones(1, al.shape[1]), 1 - al[:-1]], 0), 0); wgt = al * T_
        feat = torch.cat([colors[order], z[order][:, None]], -1)
        img = (wgt[..., None] * feat[:, None]).sum(0).reshape(height, width, -1)
        return img[None], wgt.sum(0).reshape(1, height, width, 1), {}
else:
    from gsplat import rasterization as raster


def render(fr):
    vm = torch.linalg.inv(fr['c2w']).to(dev)[None]
    lg = params['gain_room'][None] + params['gain'] if 'gain' in params else None          # N,K log brightness (--gain)
    cols = torch.exp(params['colors'] + (lg[..., None] if lg is not None else 0))
    if 'sh_day' in params:          # daylight's colour changes a little with the viewing direction (shine on the fridge, glass)
        d = Fn.normalize(params['means'] - fr['c2w'][:3, 3].to(dev), dim=-1); C1 = 0.4886025119029199
        Y = torch.stack([-C1 * d[:, 1], C1 * d[:, 2], -C1 * d[:, 0]], -1)      # gsplat's order and signs
        cols = torch.cat([cols[:, :DAY], (cols[:, DAY] + (Y[:, :, None] * params['sh_day']).sum(1) * (torch.exp(lg[:, DAY, None]) if lg is not None else 1)).clamp(min=0)[:, None], cols[:, DAY + 1:]], 1)
    cols = cols.reshape(len(params['means']), 3 * K)
    kw = dict(means=params['means'], quats=params['quats'], scales=torch.exp(params['scales']), opacities=torch.sigmoid(params['opacities']),
              colors=cols, viewmats=vm, Ks=Kmat.to(dev)[None], width=W, height=H, render_mode='RGB+ED', near_plane=0.05)
    if not a.cpu: kw.update(packed=False, absgrad=a.strategy == 'default', rasterize_mode='antialiased' if a.aa else 'classic')
    rc, ra, info = raster(**kw)
    return rc[0], ra[0, ..., 0], info


# ssim on 3 channel pictures, B,3,H,W
_win = None
def ssim(x, y):
    global _win
    if _win is None:
        g = torch.exp(-((torch.arange(11) - 5.) ** 2) / (2 * 1.5 ** 2)); g = (g / g.sum()); _win = (g[:, None] @ g[None, :]).expand(3, 1, 11, 11).contiguous().to(dev)
    mu = lambda t: Fn.conv2d(t, _win, padding=5, groups=3)
    mx, my = mu(x), mu(y); sx = mu(x * x) - mx ** 2; sy = mu(y * y) - my ** 2; sxy = mu(x * y) - mx * my
    return (((2 * mx * my + 1e-4) * (2 * sxy + 9e-4)) / ((mx ** 2 + my ** 2 + 1e-4) * (sx + sy + 9e-4))).mean()


sk = scale_k.to(dev)
tl = lambda x, k: torch.log1p(x.clamp(min=0) / sk[k])


def step_loss(fr, rc, alpha):
    gt = fr['img'].to(dev).float(); m = fr['mask'].to(dev); d = fr['depth'].to(dev)
    pred = rc[..., :3 * K].reshape(H, W, K, 3).permute(2, 0, 1, 3)                  # K,H,W,3 (premultiplied by alpha)
    gtm = gt * m[None, ..., None]
    l1 = sum((tl(pred[k], k) - tl(gtm[k], k)).abs().mean() for k in range(K)) / K
    # what the viewer shows with every group on, as a picture: SSIM on it keeps edges and texture crisp
    comp_p = sum(pred[k] / sk[k] for k in range(K)); comp_g = sum(gtm[k] / sk[k] for k in range(K))
    tm = lambda x: (x / (1 + x)).permute(2, 0, 1)[None]
    ls = 1 - ssim(tm(comp_p), tm(comp_g))
    loss = 0.8 * l1 + 0.2 * ls
    if not a.colors_only:
        ed = rc[..., 3 * K] / alpha.clamp(min=1e-3)
        dm = (m > 0) & (alpha > 0.5)
        if dm.any(): loss = loss + a.depth_w * ((ed[dm] - d[dm]).abs() / d[dm]).mean()
        loss = loss + a.alpha_w * (alpha - m).abs().mean()
    return loss, l1, ls


def psnr_all_on(fr, rc):
    gt = fr['img'].to(dev).float() * fr['mask'].to(dev)[None, ..., None]
    pred = rc[..., :3 * K].reshape(H, W, K, 3).permute(2, 0, 1, 3)
    t = lambda x: (x.sum(0) / (1 + x.sum(0)))
    return float(-10 * torch.log10(((t(pred / sk[:, None, None, None]) - t(gt / sk[:, None, None, None])) ** 2).mean()))


def folded(room=True):
    """Parameters on the CPU, with --gain's brightness folded into the colours (so a checkpoint looks like any other)."""
    out = {k: v.detach().cpu() for k, v in params.items() if k not in ('gain', 'gain_room')}
    if 'gain' in params:
        lg = ((params['gain_room'][None] if room else 0) + params['gain']).detach().cpu()
        out['colors'] = out['colors'] + lg[..., None]
        if 'sh_day' in out: out['sh_day'] = out['sh_day'] * torch.exp(lg[:, DAY])[:, None, None]   # the shine scales with its group
    return out


# hold out every 20th view to report honest quality
test = frames[::20]; train = [f for i, f in enumerate(frames) if i % 20]
if not train: train = frames
t0 = time.time()
for it in range(a.steps):
    fr = train[np.random.randint(len(train))]
    rc, alpha, info = render(fr)
    if strategy: strategy.step_pre_backward(params, optim, sstate, it, info)
    loss, l1, ls = step_loss(fr, rc, alpha)
    if a.strategy == 'mcmc' and not a.colors_only:
        loss = loss + 0.01 * torch.sigmoid(params['opacities']).mean() + 0.01 * torch.exp(params['scales']).mean()
    if nbr is not None:
        gl = params['gain']; j = torch.randint(0, len(gl), (200000,), device=dev)     # a random 200k each step keeps it cheap
        loss = loss + a.gain_reg * (gl[j] ** 2).mean() + a.gain_smooth * ((gl[j][:, None, :] - gl[nbr[j]]) ** 2).mean()
    loss.backward()
    for o in optim.values(): o.step(); o.zero_grad(set_to_none=True)
    if strategy and a.strategy == 'mcmc': strategy.step_post_backward(params, optim, sstate, it, info, lr=optim['means'].param_groups[0]['lr'])
    elif strategy: strategy.step_post_backward(params, optim, sstate, it, info, packed=False)
    if it % 1000 == 0 and it and 'means' in optim:        # position learning rate decays to 1/100
        for g in optim['means'].param_groups: g['lr'] = LR['means'] * 0.01 ** (it / a.steps)
    if it % a.log_every == 0 or it == a.steps - 1:
        with torch.no_grad():
            ps = np.mean([psnr_all_on(f, render(f)[0]) for f in test]) if test else float('nan')
        print(f'it {it} loss {loss.item():.4f} l1 {l1.item():.4f} ssim {1 - ls.item():.3f} test psnr {ps:.2f} n {len(params["means"])} {time.time() - t0:.0f}s' + (f' room gain {[round(math.exp(x), 3) for x in params["gain_room"].tolist()]} spread {params["gain"].std().item():.3f}' if 'gain' in params else ''), flush=True)
    if (it + 1) % a.save_every == 0 or it == a.steps - 1:
        torch.save(dict(params=folded(), scale_k=scale_k.cpu(), groups=G), os.path.join(a.out, 'ckpt.pt'))


# ------------------------------------------------------------------ export
def export(path, room=True):
    """HSPL v1, little endian. 'HSPL', u32 header bytes, JSON header, then per gaussian arrays (each padded to 4 bytes):
    pos u16x3 (quantised in header bbox, three.js metres), scale u8x3 (log, header scale_log range), rot u8x4 (x y z w,
    q * 127.5 + 127.5), opacity u8, colour u8 x 3K (group k channel c: s_k * (exp(v / 255 * ln(1 + M)) - 1), M = header
    color_max), then if header sh_day: i8 x 9 per gaussian (first order SH for that group, coefficient-major RGB, times
    sh_day.scale, gsplat basis: -C1 y, C1 z, -C1 x for the direction from the camera to the gaussian). In Morton order.
    Written gzipped too (<name>.hspl.gz), which the viewer prefers."""
    with torch.no_grad():
        m = params['means'].detach().cpu(); s = params['scales'].detach().cpu(); q = Fn.normalize(params['quats'].detach().cpu(), dim=-1)
        o = torch.sigmoid(params['opacities'].detach().cpu()); c = torch.exp(folded(room)['colors'])   # N,K,3 (with --gain folded in)
        keep = (o > 0.02) & (m >= bmin - 0.5).all(-1) & (m <= bmax + 0.5).all(-1)
        sh = folded(room)['sh_day'] if 'sh_day' in params else None   # (with --gain folded in)
        m, s, q, o, c = m[keep], s[keep], q[keep], o[keep], c[keep]
        # Morton (z order) along the room: neighbours sit together in the file, so it gzips well
        qz = ((m - m.min(0).values) / (m.max(0).values - m.min(0).values).clamp(min=1e-6) * 1023).long()
        def spread(v):
            v = v & 0x3ff; v = (v | (v << 16)) & 0x030000FF; v = (v | (v << 8)) & 0x0300F00F; v = (v | (v << 4)) & 0x030C30C3; return (v | (v << 2)) & 0x09249249
        order = torch.argsort(spread(qz[:, 0]) | (spread(qz[:, 1]) << 1) | (spread(qz[:, 2]) << 2)); m, s, q, o, c = m[order], s[order], q[order], o[order], c[order]
        if sh is not None: sh = sh[keep][order]
        lo, hi = m.min(0).values, m.max(0).values
        pos = ((m - lo) / (hi - lo).clamp(min=1e-6) * 65535).round().clamp(0, 65535).to(torch.int32).numpy().astype('<u2')
        smin, smax = -9.0, 0.5
        sc = ((s.clamp(smin, smax) - smin) / (smax - smin) * 255).round().numpy().astype('u1')
        rot = (torch.stack([q[:, 1], q[:, 2], q[:, 3], q[:, 0]], -1) * 127.5 + 127.5).round().clamp(0, 255).numpy().astype('u1')
        op = (o * 255).round().clamp(0, 255).numpy().astype('u1')
        M = 255.0
        col = (torch.log1p((c / scale_k.cpu()[None, :, None]).clamp(0, M)) / math.log1p(M) * 255).round().clamp(0, 255).reshape(len(m), -1).numpy().astype('u1')
        extra = ()
        if sh is not None:          # i8 x 9 (3 coefficients x RGB), times sh_scale
            sh_scale = float(sh.abs().quantile(0.999).clamp(min=1e-6)) / 127
            extra = ((sh / sh_scale).round().clamp(-127, 127).reshape(len(m), 9).numpy().astype('i1'),)
    hdr = dict(version=1, count=int(len(m)), groups=[dict(id=g['id'], label=g.get('label', g['id']), scale=float(scale_k[i])) for i, g in enumerate(cam['groups'])],
               bbox=[lo.tolist(), hi.tolist()], scale_log=[smin, smax], color_max=M, bounds=[bmin.tolist(), bmax.tolist()])
    if extra: hdr.update(sh_day=dict(group=DAY, degree=1, scale=sh_scale))
    hb = json.dumps(hdr).encode(); hb += b' ' * (-len(hb) % 4)
    with open(path, 'wb') as f:
        f.write(b'HSPL'); f.write(struct.pack('<I', len(hb))); f.write(hb)
        for arr in (pos, sc, rot, op, col) + extra:
            bts = arr.tobytes(); f.write(bts); f.write(b'\0' * (-len(bts) % 4))
    import gzip
    with open(path, 'rb') as f, gzip.open(path + '.gz', 'wb', compresslevel=9) as g: g.write(f.read())
    print(f'wrote {path}: {len(m)} gaussians, {os.path.getsize(path) / 1e6:.1f} MB ({os.path.getsize(path + ".gz") / 1e6:.1f} MB gzipped)')


def previews():
    """Held out views side by side (bake on the left, splat on the right): daylight, then every lamp group on."""
    from PIL import Image
    tmo = lambda x: (x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14)).clamp(0, 1) ** (1 / 2.2)
    rows = []
    with torch.no_grad():
        for fr in test[:6]:
            rc = render(fr)[0]; pred = rc[..., :3 * K].reshape(H, W, K, 3).permute(2, 0, 1, 3)
            gt = fr['img'].to(dev).float() * fr['mask'].to(dev)[None, ..., None]
            row = []
            for sel in ([G.index('day')] if 'day' in G else [0], [k for k, g in enumerate(G) if g != 'day']):
                if not sel: continue
                e = 1.0 / float(sum(sk[k] for k in sel)) * 0.6
                for img in (gt, pred): row.append((tmo(sum(img[k] for k in sel) * e) * 255).byte().cpu().numpy())
            rows.append(np.concatenate(row, 1))
    if rows: Image.fromarray(np.concatenate(rows, 0)).save(os.path.join(a.out, 'preview.png')); print('wrote preview.png')


previews()
export(os.path.join(a.out, f'{a.name}.hspl'))
if 'gain' in params:
    # The path tracer's light is physical: indoor daylight and the shaded pendants come out far dimmer than the
    # walkthrough's raster lights (which add fill light). This copy keeps the walkthrough's brightness per group and
    # takes only where the light falls (bounces, shadows) from the photos, so the splat matches the meshes around it.
    export(os.path.join(a.out, f'{a.name}-walk.hspl'), room=False)
