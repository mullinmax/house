"""Traces the spots sample.js drew, in Blender (Cycles), with the same house, lights and rays, and lists where the
walkthrough's lighting is wrong.   python check.py DIR STATE [--spp 256] [--part 0 --parts 1] [--site site]
Needs: pip install bpy numpy. Writes DIR/STATE_check_PART.json; report.py reads them."""
import bpy, json, math, os, sys, time, glob, numpy as np, mathutils
a = sys.argv[1:]; opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
DIR, STATE = a[0], a[1]; SPP, PART, PARTS = opt("--spp", 256), opt("--part", 0), opt("--parts", 1)
TEX = os.path.join(opt("--site", "site"), "models/textures")
D = json.load(open(f"{DIR}/{STATE}_scene.json")); BIN = np.memmap(f"{DIR}/{STATE}_scene.bin", np.uint8, "r")
rd = lambda r: np.frombuffer(BIN[r[0]:r[0] + r[1] * 4].tobytes(), "f4")
bl = lambda p: (p[0], -p[2], p[1])                       # three.js y up -> Blender z up
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
mats = []
for m in D["materials"]:
    b = bpy.data.materials.new(m["name"] or "m"); b.use_nodes = True; nt = b.node_tree; p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*m["color"], 1); p.inputs["Roughness"].default_value = m["rough"]; p.inputs["Metallic"].default_value = m["metal"]
    f = m["map"] and os.path.join(TEX, m["map"]["f"])
    if f and not os.path.exists(f): f = os.path.join(DIR, m["map"]["f"])
    if f and not os.path.exists(f): print("missing texture", m["name"], f)
    if f and os.path.exists(f):
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f, check_existing=True)
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1; mx.inputs[7].default_value = (*m["color"], 1)
        nt.links.new(t.outputs[0], mx.inputs[6]); nt.links.new(mx.outputs[2], p.inputs["Base Color"])
    mats.append(b)
for k, e in enumerate(D["meshes"]):
    P = rd(e["pos"]).reshape(-1, 3); V = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1); n = len(V)
    me = bpy.data.meshes.new(f"{e['kind']}{k}"); me.vertices.add(n); me.vertices.foreach_set("co", V.ravel()); me.loops.add(n); me.loops.foreach_set("vertex_index", np.arange(n, dtype="i4"))
    me.polygons.add(n // 3); me.polygons.foreach_set("loop_start", np.arange(0, n, 3, dtype="i4"))
    m = D["materials"][e["m"]]
    if m["map"]:
        U = rd(e["uv"]).reshape(-1, 2); M = m["map"]["m"]; u = U[:, 0] * M[0] + U[:, 1] * M[3] + M[6]; v = U[:, 0] * M[1] + U[:, 1] * M[4] + M[7]
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.stack([u, v if m["map"]["flipY"] else 1 - v], 1).ravel().astype("f4"))
    me.update(calc_edges=True); me.materials.append(mats[e["m"]])
    o = bpy.data.objects.new(f"{e['kind']}|{e['m']}|{k}", me); sc.collection.objects.link(o)
    if e["kind"] == "ghost": o.visible_shadow = o.visible_diffuse = o.visible_glossy = False      # fixtures must not swallow their own light
def lamp(kind, r, energy, **kw):
    I = np.array(r[4:7]); s = max(I.max(), 1e-9); l = bpy.data.lights.new("l", kind); l.color = I / s; l.energy = energy * s
    for k, v in kw.items(): setattr(l, k, v)
    o = bpy.data.objects.new("l", l); sc.collection.objects.link(o); o.visible_camera = False
    z = -mathutils.Vector(bl(r[8:11])).normalized(); u = mathutils.Vector(bl(r[16:19])).normalized()
    if abs(u.dot(z)) > .9: u = z.orthogonal().normalized()
    y = z.cross(u).normalized(); u = y.cross(z); R = mathutils.Matrix((u, y, z)).transposed().to_4x4(); R.translation = bl(r[0:3]); o.matrix_world = R
    return o
for r in D["lights"]:                                     # rows as the shader reads them (pack() in site/lights.js)
    ty = r[3]
    if ty > 1.5: lamp("AREA", r, math.pi, shape="RECTANGLE", size=2 * r[13], size_y=max(2 * r[14], .01))
    elif ty > .5 and r[11] < .02: lamp("AREA", r, math.pi, shape="DISK", size=.12)
    elif ty > .5: lamp("SPOT", r, 4 * math.pi, spot_size=2 * math.acos(r[11]), spot_blend=.3, shadow_soft_size=.06)
    else: lamp("POINT", r, 4 * math.pi / (1.3 if r[19] else 1), shadow_soft_size=.04)
for s in D["sun"]:
    l = bpy.data.lights.new("sun", "SUN"); l.energy = s["i"]; l.color = s["color"]; l.angle = .01; o = bpy.data.objects.new("sun", l); sc.collection.objects.link(o)
    o.rotation_euler = mathutils.Vector(bl(s["dir"])).to_track_quat("Z", "Y").to_euler()
W, H = 16, 9
sc.render.engine = "CYCLES"; c = sc.cycles; c.samples = SPP; c.use_denoising = False; c.use_adaptive_sampling = False; c.max_bounces = 12; c.diffuse_bounces = 10; c.glossy_bounces = 4
c.caustics_reflective = c.caustics_refractive = False; c.sample_clamp_indirect = 0; c.pixel_filter_type = "BOX"; sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = W, H; sc.view_settings.view_transform = "Raw"; sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "32"
if "--threads" in a: sc.render.threads_mode = "FIXED"; sc.render.threads = opt("--threads", 4)
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co; cam.clip_start = .02; cam.clip_end = 500; cam.sensor_fit = "HORIZONTAL"
spots = [s for f in sorted(glob.glob(f"{DIR}/{STATE}_[0-9]*.json")) for s in json.load(open(f))]; spots.sort(key=lambda s: s["i"]); spots = spots[PART::PARTS]
dg = bpy.context.evaluated_depsgraph_get(); toB = mathutils.Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1))); F = .3048; t0 = time.time(); res = []; tmp = f"{DIR}/_{STATE}{PART}.exr"
for s in spots:
    M = toB @ mathutils.Matrix(np.array(s["m"]).reshape(4, 4).T.tolist()); tx, ty = s["pm"][0], s["pm"][5]
    co.matrix_world = M; cam.angle_x = 2 * math.atan(tx); bpy.context.view_layer.update()
    sc.render.filepath = tmp; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(tmp); A = np.array(im.pixels[:]).reshape(H, W, 4)[::-1, :, :3]; bpy.data.images.remove(im)
    hits = []
    for j in range(H):
        for i in range(W):
            d = (M.to_3x3() @ mathutils.Vector((((i + .5) / W * 2 - 1) * tx, (1 - (j + .5) / H * 2) * ty, -1))).normalized()
            ok, pos, nrm, _, ob, _ = sc.ray_cast(dg, M.translation, d)
            if not ok: hits.append(None); continue
            kind, mi, _ = ob.name.split("|"); m = D["materials"][int(mi)]
            hits.append([kind, m["name"], round(pos.x / F, 2), round(-pos.y / F, 2), round(pos.z / F, 2), [round(v, 2) for v in nrm], round(m["rough"], 2), round(m["metal"], 2)])
    res.append({**{k: s[k] for k in ("i", "spot", "zone", "exposure", "loc")}, "web": s["px"], "ref": [float(f"{v:.4g}") for v in A.ravel()], "hits": hits})
os.path.exists(tmp) and os.remove(tmp)
json.dump(res, open(f"{DIR}/{STATE}_check_{PART}.json", "w")); print("CHECKED", len(res), "in", round(time.time() - t0, 1), "s", flush=True)
