// House walkthrough: three.js viewer for the parametric house model.
// The house is built in the browser from models/house.json (model/make_house.py) and the equipment from
// models/equipment.json (model/make_equipment.py). Terrain, trees and furniture are .glb parts listed in
// models/manifest.json, last exported from the old Blender model (11/13/2026).
// Units are metres, glTF Y up. Plan feet (x east, y south from the NW slab corner) map to (x*F, z, y*F).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { N8AOPass } from 'n8ao';
import { computeBoundsTree, disposeBoundsTree, acceleratedRaycast } from 'three-mesh-bvh';
import { createBreakers } from './breakers.js';
import { buildEquipment, cullBaked, setDuctXray, wireXray, setWireClear, infoHTML, equipMaterials } from './equipment.js';
import { buildHouse, houseRecordAt, fingerprint } from './house.js';
import { createMeasure } from './measure.js';
import { createPhoto } from './photo.js';
import { createLights } from './lights.js';
import { createAirflow } from './airflow.js';

THREE.BufferGeometry.prototype.computeBoundsTree = computeBoundsTree;
THREE.BufferGeometry.prototype.disposeBoundsTree = disposeBoundsTree;
THREE.Mesh.prototype.raycast = acceleratedRaycast;

const F = 0.3048;
const EYE = 5.58 * F;          // 5'-7" eyes, a 5'-10" person (owner, 11/16/2026)
const CROUCH = 3.2 * F;        // eye height crouched (C)
const DUCK_MIN = 2.4 * F;      // lowest the eyes go when ducking under a sloped roof
const HEAD = 0.35 * F;         // top of the head above the eyes
const RADIUS = 0.9 * F;        // body radius for wall collision
const STEP = 1.2 * F;          // tallest step you can walk up
const REACH = 6 * F;           // how far E reaches
const INFO_REACH = 30 * F;     // how far away you can ask about an appliance or a duct
const plan = (x, y, z = 0) => new THREE.Vector3(x * F, z * F, y * F);

// Fallback room spawns in plan feet [x, y, look x, look y], used when the model has no Spawn_<Room> nodes.
const ROOMS = {
  Kitchen: [9, 39.5, 8, 48], Living: [19, 29, 31, 27], Dining: [30, 44, 10, 44], Bed1: [37, 14, 37, 4],
  Bed2: [8, 7, 11, 1], Bed3: [8, 17, 1, 17], Bath1: [36, 27, 36, 32], Bath2: [19, 7, 19, 2],
  Garage: [79, 30, 79, 18], Outside_SW: [-35, 95, 21, 26],
};

// ---------------------------------------------------------------- renderer, scene
// No logarithmic depth: it writes depth per pixel, which turns off the GPU's early depth test and made every
// hidden surface cost full shading. The model's coplanar faces are nudged apart instead, and a 0.15 m near
// plane keeps enough depth precision. 4x MSAA on High and Medium: it softens jaggies and turns one pixel cracks
// between pieces into faint lines instead of bright specks.
// ?dpr=1.5 pins the render scale (no adaptive drops), handy for screenshots or a fast machine.
// Quality (menu, remembered on this device; the owner 11/22/2026). Every level draws the scene once; they differ in
// what is done with that one image (see post processing below), so the ~2,000 draw calls never double.
// High: full screen resolution up to 1.5x, 4x MSAA, sharp shadows, ambient occlusion (soft darkening in corners,
// under cabinets and along trim; costs a few full screen passes at half resolution, no extra draw calls).
// Medium: at most 1x resolution, 4x MSAA, softer shadow map, no AO.
// Low: 0.75x, SMAA (three cheap full screen passes that find and blend edges, instead of MSAA's extra samples),
// no shadows, no far woods (what ?lite was).
// Antialiasing lives in the composer's render targets, not in the canvas, so changing Quality no longer reloads the page.
const QUALITY = { high: { maxDpr: 1.5, msaa: 4, ao: true, smaa: false, shadows: true, shadowMap: 2048 },
  medium: { maxDpr: 1.0, msaa: 4, ao: false, smaa: false, shadows: true, shadowMap: 1024 },
  low: { maxDpr: 0.75, msaa: 0, ao: false, smaa: true, shadows: false, shadowMap: 1024 } };
let quality = /[?&]lite\b/.test(location.search) ? 'low' : 'high';
try { const q = localStorage.getItem('quality'); if (QUALITY[q] && !/[?&]lite\b/.test(location.search)) quality = q; } catch (err) { /* private window: default */ }
const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });   // MSAA is in the composer
const PIN_DPR = parseFloat((/[?&]dpr=([\d.]+)/.exec(location.search) || [])[1]) || 0;
let MAX_DPR = PIN_DPR || Math.min(window.devicePixelRatio, QUALITY[quality].maxDpr);
let dpr = MAX_DPR;
renderer.setPixelRatio(dpr);
renderer.localClippingEnabled = true;
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const TM = { aces: THREE.ACESFilmicToneMapping, agx: THREE.AgXToneMapping, neutral: THREE.NeutralToneMapping }[(/[?&]tm=(\w+)/.exec(location.search) || [])[1]] || THREE.NeutralToneMapping;
renderer.toneMapping = TM;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.shadowMap.autoUpdate = false;     // re-rendered only when the view, a door or the light changes
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xbfd3e6);
scene.fog = new THREE.Fog(0xcbd9e6, 250, 1400);
const camera = new THREE.PerspectiveCamera(70, window.innerWidth / window.innerHeight, 0.15, 2500);

const hemi = new THREE.HemisphereLight(0xdfe8f2, 0x6d6450, 1.1);
scene.add(hemi);
const sunColor = 0xfff1dc, MOON = 0.7;              // the moon is the sun light at night: dim and cool
const sun = new THREE.DirectionalLight(sunColor, 2.6);
sun.castShadow = true;
sun.shadow.mapSize.set(QUALITY[quality].shadowMap, QUALITY[quality].shadowMap);
Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 400 });
// (the bias counts in the camera's 400 m of depth: -0.0004 was 16 cm, so sun came through the garage's thin walls and under its doors)
sun.shadow.bias = -0.000125; sun.shadow.normalBias = 0.03;
scene.add(sun, sun.target);
const fill = new THREE.AmbientLight(0xffffff, 0.25);
scene.add(fill);
// the room lights, window light, room probe (bounce and reflections) and exposure: lights.js
const lights = createLights({ THREE, scene, camera, renderer, toast: (m) => toast(m), clip: () => [upperPlane] });   // fixtures hide above the height slice
const airflow = createAirflow({ THREE, scene, clip: () => [upperPlane] });      // Air mixing layer: CFD air paths, loads on first use
scene.environment = lights.envTexture();

// ---------------------------------------------------------------- post processing
// Every frame goes through one EffectComposer. The scene is drawn into a half float target in linear light and
// OutputPass applies the renderer's ACES tone mapping, exposure and sRGB once, at the end, the same as drawing straight
// to the canvas did (N8AO's own gamma step is off so nothing is corrected twice).
// High: N8AOPass draws the scene itself, into its own 4x MSAA target, and darkens it by AO worked out from that depth
// buffer. Picked over three's GTAOPass and SSAOPass, which draw the whole scene a second time for normals (twice the
// draw calls, through an override material that knows nothing of the slice cap); N8AO rebuilds normals from depth,
// so clipping, the slice and its cut faces come out right with no extra work. It is also the cleanest of the three
// at a low sample count. Medium: RenderPass into a 4x MSAA target, then OutputPass. Low: no MSAA, OutputPass, then
// SMAA on the finished sRGB image (its edge thresholds are meant for display values, not linear light).
// Duct x-ray clears depth before the ducts draw, which leaves nothing for AO to read, so x-ray drops to Medium's path.
const AO = { radius: 0.8, falloff: 1.0, day: 3, night: 2 };      // metres. 1 m shaded the whole wall between two shelves; night is lamp lit, so lighter
const composer = new EffectComposer(renderer);
const scenePass = new RenderPass(scene, camera), outputPass = new OutputPass();
const post = { composer, ao: null, smaa: null, key: '', AO };      // exposed on __walk for tuning
// The exposure meter reads the frame in linear light, after the scene (and AO) and before tone mapping: lights.js
// averages a tiny copy of it. It draws nothing itself.
const meterPass = { enabled: true, needsSwap: false, clear: false, renderToScreen: false, setSize() {}, dispose() {},
  render(r, writeBuffer, readBuffer) { lights.meter(readBuffer.texture); } };
function makeAO() {
  const ao = new N8AOPass(scene, camera, 1, 1), c = ao.configuration;
  ao.beautyRenderTarget.samples = 4;           // MSAA stays on High: three resolves its colour and depth before AO reads them
  // Glass has depthWrite off, so the AO of what is behind it shows through, which reads right. Tracking transparency
  // would draw every transparent mesh twice more and walk the whole scene each frame, so it is off.
  ao.autoDetectTransparency = false; c.transparencyAware = false;
  c.gammaCorrection = false;                   // OutputPass does tone mapping and sRGB
  ao.setQualityMode('Medium');                 // 16 samples, 8 denoise taps: soft and stable at half resolution
  c.halfRes = true;                            // AO is low frequency; depth aware upsampling keeps it off object edges
  Object.assign(c, { aoRadius: AO.radius, distanceFalloff: AO.falloff, intensity: AO.day });
  return ao;
}
function configurePost() {
  const Q = QUALITY[quality], ao = Q.ao && !xray && !wxray, key = `${quality} ${ao}`;
  if (key === post.key) return;
  post.key = key;
  const samples = ao ? 0 : Q.msaa;             // with AO the scene goes into N8AO's own MSAA target; these only take flat passes
  for (const rt of [composer.renderTarget1, composer.renderTarget2]) if (rt.samples !== samples) { rt.samples = samples; rt.dispose(); }
  if (ao && !post.ao) post.ao = makeAO();
  if (Q.smaa && !post.smaa) post.smaa = new SMAAPass();
  composer.passes.length = 0;
  for (const p of [ao ? post.ao : scenePass, meterPass, outputPass, Q.smaa && post.smaa]) if (p) composer.addPass(p);
}
// One frame, exactly as the loop draws it (also window.__walk.render, for the screenshot tool).
function draw() {
  syncMatrices();
  configurePost();
  preRoot.visible = !prepassOff && !sliced && !xray && !wxray;
  rangeBatches(renderer.shadowMap.needsUpdate || cullFull);      // the sun's shadow map is drawn from the whole house
  if (post.ao) post.ao.configuration.intensity = night ? AO.night : AO.day;
  composer.render();
}

// ---------------------------------------------------------------- loading
const $ = (id) => document.getElementById(id);
const touch = matchMedia('(pointer: coarse)').matches;
document.body.classList.toggle('touch', touch);
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
const world = new THREE.Group(); scene.add(world);

// three.js walks every object before each render to refresh its matrix: about 7,400 of them here, 3 ms of a phone's frame,
// though nearly all are fixed in place. So the scene's own walk is off and syncMatrices() does it: every frame for the few
// top level things that move by themselves (sun, tape measure, air dots), and for the groups marked `still` (house,
// equipment, draw batches) only when an object was added somewhere or a quarter second has passed. Doors, drawers, lids,
// shades and fan blades refresh their own matrices when they move (applyOp and the spin loop in frame()).
scene.matrixWorldAutoUpdate = false;
world.userData.still = true;
let graphV = 1, syncedV = 0, syncedT = 0;
{
  const add = THREE.Object3D.prototype.add;
  THREE.Object3D.prototype.add = function (...a) { graphV++; return add.apply(this, a); };
}
const SYNC_MS = 250;
function syncMatrices() {
  const now = performance.now();
  if (syncedV !== graphV || now - syncedT > SYNC_MS) { syncedV = graphV; syncedT = now; scene.updateMatrixWorld(); return; }
  for (const c of scene.children) if (!c.userData.still) c.updateMatrixWorld();
}
const colliders = [];
const pickables = [];   // every non-instanced mesh, for door picking
const operables = [];
const spawns = {};
let sunDir = new THREE.Vector3(0.35, 0.6, 0.7).normalize();
let manifest = {};
let daySky = null;
let night = false, shadowDirty = true;

async function getManifest() {
  try {
    const r = await fetch('models/manifest.json', { cache: 'no-cache' });
    if (r.ok) return await r.json();
  } catch (e) { /* fall through */ }
  return { parts: [{ file: 'house.glb' }] };
}

function progress(frac, msg) {
  $('loadfill').style.width = `${Math.round(frac * 100)}%`;
  if (msg) $('loadmsg').textContent = msg;
}

// The house (shell, interior, site) loads first so you can start walking; furniture and trees stream in
// behind it and are prepared one part per idle moment, so the first frame is not held up by them.
const LATER = /^(furniture|trees)/i;
// Appliances, mechanical equipment, ducts and trusses: data in models/equipment.json, geometry built by equipment.js.
let equipData = null, equip = null;
const modelPrint = {};
let concealData = null;         // models/conceal.json, when it matches the model files (see concealCombo)
const concealed = [];           // meshes it hides in some combination of layers          // fingerprints of house.json and equipment.json, to match conceal.json against
async function getEquipment() {
  try {
    const r = await fetch('models/equipment.json', { cache: 'no-cache' });
    if (r.ok) { const t = await r.text(); modelPrint.equipment = fingerprint(t); return JSON.parse(t); }
  } catch (e) { /* the walkthrough works without it */ }
  return null;
}
// Parts shut inside other layers (studs and SIP foam behind drywall and siding, and so on), written at deploy by
// tools/conceal.mjs. Only used when it was worked out from these very model files.
async function getConceal() {
  try {
    const r = await fetch('models/conceal.json', { cache: 'no-cache' });
    if (r.ok) return await r.json();
  } catch (e) { /* not there (a local copy of the site): everything is drawn */ }
  return null;
}

// The house: walls, roof, windows, doors, cabinets, trim, loft, garage and porch, from models/house.json.
let house = null, houseMeta = {}, houseSpawns = {}, houseRecords = [];
async function getHouse() {
  try {
    const r = await fetch('models/house.json', { cache: 'no-cache' });
    if (r.ok) { const t = await r.text(); modelPrint.house = fingerprint(t); return JSON.parse(t); }
  } catch (e) { console.warn('house.json failed to load', e); }
  return null;
}

const LAZY = [];               // .glb parts waiting for their layer to be turned on
function loadLazy(re) {
  for (const p of LAZY.filter((q) => re.test(q.name || q.file))) {
    LAZY.splice(LAZY.indexOf(p), 1);
    toast(`Loading ${p.name || p.file}`, 1500);
    loader.load(`models/${p.file}`, (g) => { g.scene.name = p.name || p.file; world.add(g.scene); prepare([g.scene], false); },
      undefined, (err) => console.warn('failed', p.file, err));
  }
}
async function loadAll() {
  const [man, eq, hd, cc] = await Promise.all([getManifest(), getEquipment(), getHouse(), getConceal()]);
  manifest = man; equipData = eq;
  if (cc && cc.house === modelPrint.house && cc.equipment === modelPrint.equipment) concealData = cc;
  else if (cc) console.warn('conceal.json is for other model files: drawing everything');
  setupSlice();
  let parts = man.parts || [];
  if (hd) {
    const skip = new Set((eq && eq.items || []).map((it) => it.id));      // appliances the equipment layer draws for real
    house = buildHouse(hd, { skip, conceal: concealData });
    houseMeta = hd.meta || {}; houseSpawns = hd.spawns || {}; houseRecords = hd.records || [];
    mergeEquipEdits();
    world.add(house.root);
    // the room lights first: lamps in the furniture export become switches before they are batched
    if (eq) lights.build({ rooms: houseMeta.rooms, partitions: houseMeta.partitions, garageCeiling: houseMeta.breeze_ceiling, items: eq.items, manifestLights: man.lights, lightsMoved: houseMeta.lights_moved, lightsRemoved: houseMeta.lights_removed, records: houseRecords });
    console.log(`house: ${house.recs.length} records built from house.json`);
  }
  // Trees load only once their layer is on (off by default, the owner 11/20/2026: save viewers' compute). The furniture parts
  // also hold the baked toilets, vanities, tubs and lights, so they load (after the house) whenever Belongings or
  // Cabinets, fixtures and trim is on. A shared link that shows a layer loads it with the rest.
  const qs = new URLSearchParams(location.search), shown = new Set((qs.get('show') || '').toLowerCase().split(','));
  const hidden = new Set((qs.get('hide') || '').toLowerCase().split(','));
  const lazyOn = (p) => (/^trees/i.test(p.name || p.file) ? shown.has('trees') : /^furniture/i.test(p.name || p.file) ? shown.has('furniture') || !hidden.has('finish') : true);
  for (const p of parts) if (!lazyOn(p)) LAZY.push(p);
  parts = parts.filter(lazyOn);
  const sizes = parts.map((p) => p.bytes || 1);
  const got = new Array(parts.length).fill(0);
  const isLater = parts.map((p) => LATER.test(p.name || p.file) && parts.some((q) => !LATER.test(q.name || q.file)));
  const firstTotal = sizes.reduce((a, b, i) => a + (isLater[i] ? 0 : b), 0);
  const upd = (msg) => progress(Math.min(1, got.reduce((a, b, i) => a + (isLater[i] ? 0 : b), 0) / firstTotal), msg);
  if (man.sky) loadSky(man.sky);
  if (man.sun_direction) {          // Blender world direction toward the sun, Z up
    const [x, y, z] = man.sun_direction; sunDir = new THREE.Vector3(x, z, -y).normalize();
  }
  let ready = false;
  const queue = [];
  const loads = parts.map((p, i) => new Promise((resolve) => {
    loader.load(`models/${p.file}`, (g) => {
      g.scene.name = p.name || p.file;
      got[i] = sizes[i];
      if (isLater[i]) { queue.push(g.scene); if (ready) drain(); }
      else { world.add(g.scene); upd(`Loaded ${p.file}`); }
      resolve();
    }, (e) => { if (e.total) { got[i] = sizes[i] * e.loaded / e.total; if (!isLater[i]) upd(`Loading ${p.file}`); } },
    (err) => { console.warn('failed', p.file, err); got[i] = sizes[i]; upd(`Could not load ${p.file}`); resolve(); });
  }));
  await Promise.all(loads.filter((_, i) => !isLater[i]));
  prepare([...world.children], true);
  ready = true;
  let busy = false;
  const idle = window.requestIdleCallback || ((f) => setTimeout(f, 30));
  function drain() {
    if (busy || !queue.length) return;
    busy = true;
    idle(() => {
      const root = queue.shift();
      world.add(root);
      prepare([root], false);
      busy = false; drain();
    }, { timeout: 500 });
  }
  drain();
  await Promise.all(loads);
  await new Promise((r) => { const t = setInterval(() => { if (!queue.length && !busy) { clearInterval(t); r(); } }, 100); });
  window.__allLoaded = true;
  // Photo mode's path tracer compiles its GPU program ahead, a few seconds after everything is in and the page is idle,
  // so the first photo does not wait on it (photo.js warm). Not on Low: that setting is for devices with nothing to spare.
  if (quality !== 'low') setTimeout(() => (window.requestIdleCallback || ((f) => f()))(() => photo.warm(), { timeout: 10000 }), 4000);
  console.log(`all parts in: ${colliders.length} colliders, ${operables.length} operable`);
}

function loadSky(file) {
  new THREE.TextureLoader().load(`models/${file}`, (t) => {
    t.mapping = THREE.EquirectangularReflectionMapping; t.colorSpace = THREE.SRGBColorSpace;
    daySky = t; if (!night) scene.background = t;
    lights.setSky(t);         // the environment map is lights.js's: the sky outdoors, the room probe indoors
  });
}

const RE_UTIL = /geothermal|septic|utilit|marker/i;
// "ridge" must start a word: "fridge wall" cabinets once read as roof and vanished under a height cut (11/20/2026)
const RE_ROOF = /roof|seam|fascia|soffit|gutter|downspout|rafter|ceiling|loft floor|(?:^|[^a-z])ridge/i;
const RE_NOCOLLIDE = /utilit|geothermal|septic|marker|leaf|leaves|crown|canopy|foliage|curtain|shade|rug|towel|light|lamp|glass pane|^Ground$/i;
const roofNodes = [], utilNodes = [], treeMeshes = [];
const isLow = () => quality === 'low';

const upperPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e6);   // the slice: everything above it is cut away. 1e6 = nothing clipped
// Section faces. With the slice on you look down into cut walls, and inside a wall the layers' faces lie flush (SIP skins
// on the foam, drywall on the studs), so they flickered (owner, 11/20/2026). A back face is only in view where a solid
// has been cut open, so a back face is drawn as that solid's cut face: its own material, lit as if it faced up like the
// cut, a little darker so the cut reads, and 2 mm toward the eye so it always beats a flush face of the next layer (a
// ray inside the OSB shows OSB). Off when the slice is off.
// Writing gl_FragDepth turns off the GPU's early depth test for the whole material, so the depth nudge is only compiled
// in while the slice is on (two shader variants, swapped when the slice turns on or off).
const CAP = { on: { value: 0 }, proj: { value: camera.projectionMatrix } }, cappedMats = new Set();
function capSection(m) {
  if (m.userData.capped || m.transparent || !m.isMeshStandardMaterial) return;
  m.userData.capped = true; cappedMats.add(m);
  m.side = THREE.DoubleSide;
  m.onBeforeCompile = (sh) => {
    lights.patch(sh);
    sh.uniforms.uCapOn = CAP.on; sh.uniforms.uCapProj = CAP.proj;
    sh.fragmentShader = (CAP.on.value > 0.5 ? '#define CAP_ON\n' : '') + 'uniform float uCapOn;\nuniform mat4 uCapProj;\n' + sh.fragmentShader
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
      #if NUM_CLIPPING_PLANES > 0
      if (uCapOn > 0.5 && !gl_FrontFacing) normal = normalize(-clippingPlanes[0].xyz);   // the cut faces up
      #endif`)
      .replace('#include <dithering_fragment>', `#include <dithering_fragment>
      #ifdef CAP_ON
      gl_FragDepth = gl_FragCoord.z;
      if (uCapOn > 0.5 && !gl_FrontFacing) {
        vec3 p = -vViewPosition;
        p -= normalize(p) * 0.002;                   // 2 mm toward the eye: wins over a flush face, never over a real one
        vec4 c = uCapProj * vec4(p, 1.0);
        gl_FragDepth = clamp(c.z / c.w * 0.5 + 0.5, 0.0, 1.0);
        gl_FragColor.rgb *= 0.55;                    // in linear light (tone mapping comes after, in OutputPass): about 0.82 on screen
      }
      #endif`);
  };
  m.customProgramCacheKey = () => (CAP.on.value > 0.5 ? 'cap3on' : 'cap3off');
  m.needsUpdate = true;
}
const houseMats = new Set(), furnitureMeshes = [], bakedDeck = [];
const togMeshes = {};          // generated house meshes by view layer (house.js toggleOf): drywall, extwalls, openings, finish, framing
const nightFixtures = [];

// house.json says what of the baked export the generated house replaces: furniture now built in the browser
// (by name, or by box for pieces merged into per material meshes), pieces that only moved, and a stray site pad.
// the globe pendants are built by lights.js (a working glass globe, cord and canopy); the export's copies go
const RE_PENDANT = /^(island_pendant_[ew]|dining_pendant)(?! bulb)/;
function applyHouseEdits(roots) {
  const gone = new Set(houseMeta.replace_nodes || []), moves = houseMeta.move_nodes || {};
  for (const r of roots) {
    if (!/^(furniture|site)/i.test(r.name)) continue;
    const drop = [];
    r.traverse((o) => {
      if (gone.has(o.name) || RE_PENDANT.test(o.name || '')) drop.push(o);
      const mv = moves[o.name];
      if (mv && !o.userData._moved) {
        o.userData._moved = true;
        o.position.x += mv[0] * F; o.position.z += mv[1] * F;
        if (mv[2]) o.rotateY(THREE.MathUtils.degToRad(mv[2]));
        if (mv[3]) o.position.y += mv[3] * F;              // optional 4th value: up (feet), to part flush faces
      }
    });
    for (const o of drop) o.removeFromParent();
    r.updateMatrixWorld(true);
    if (/^site/i.test(r.name)) regrade(r);
    const culls = (houseMeta.cull || []).filter((c) => new RegExp('^' + (c.parts || 'furniture'), 'i').test(r.name));
    if (culls.length) cullBaked([r], [{ cull: culls }]);
  }
}

// house.json meta.grade: the ground near the buildings after the 11/22/2026 regrade (model/grade.py), as a 2 ft grid of
// heights. The baked Terrain is too coarse round the slabs for that (long flat triangles span the garage pad), so its
// triangles inside the grid come out and a patch on the grid goes in, with the photo UVs fitted off the baked mesh.
function regrade(root) {
  const G = houseMeta.grade; if (!G || !G.z) return;
  const t = root.getObjectByName('Terrain'); if (!t || !t.isMesh || t.userData._graded) return;
  t.userData._graded = true;
  t.updateMatrixWorld(true);
  const geo = t.geometry, P = geo.attributes.position, U = geo.attributes.uv, mw = t.matrixWorld, v = new THREE.Vector3();
  const { x0, y0, step, nx, ny, z } = G, x1 = x0 + (nx - 1) * step, y1 = y0 + (ny - 1) * step;
  // UVs: u, v = a x + b y + c, least squares over the baked vertices (plan feet)
  const A = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], bu = [0, 0, 0], bv = [0, 0, 0], inside = new Uint8Array(P.count);
  for (let k = 0; k < P.count; k++) {
    v.fromBufferAttribute(P, k).applyMatrix4(mw);
    const x = v.x / F, y = v.z / F, r = [x, y, 1];
    inside[k] = x > x0 && x < x1 && y > y0 && y < y1 ? 1 : 0;
    if (U) for (let i = 0; i < 3; i++) { for (let j = 0; j < 3; j++) A[i][j] += r[i] * r[j]; bu[i] += r[i] * U.getX(k); bv[i] += r[i] * U.getY(k); }
  }
  const solve = (M, b) => {                        // 3x3 Cramer
    const d = (m) => m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
    const D = d(M); return [0, 1, 2].map((c) => d(M.map((row, i) => row.map((e, j) => (j === c ? b[i] : e)))) / D);
  };
  const cu = U ? solve(A, bu) : [0, 0, 0], cv = U ? solve(A, bv) : [0, 0, 0];
  // drop the baked triangles that lie wholly inside the patch
  const I = geo.index, keep = [];
  for (let k = 0; k < I.count; k += 3) {
    const a = I.getX(k), b = I.getX(k + 1), c = I.getX(k + 2);
    if (!(inside[a] && inside[b] && inside[c])) keep.push(a, b, c);
  }
  geo.setIndex(keep); geo.computeBoundingBox(); geo.computeBoundingSphere();
  // the patch, in the Terrain mesh's own space
  const inv = mw.clone().invert(), pos = [], uv = [], idx = [];
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const x = x0 + i * step, y = y0 + j * step;
    v.set(x * F, z[j][i] * F, y * F).applyMatrix4(inv); pos.push(v.x, v.y, v.z);
    uv.push(cu[0] * x + cu[1] * y + cu[2], cv[0] * x + cv[1] * y + cv[2]);
  }
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
    idx.push(a, c, b, b, c, d);
  }
  const pg = new THREE.BufferGeometry();
  pg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  pg.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  pg.setIndex(idx); pg.computeVertexNormals();
  if (pg.attributes.normal.getY(0) < 0) { for (let i = 0; i < idx.length; i += 3) { const q = idx[i + 1]; idx[i + 1] = idx[i + 2]; idx[i + 2] = q; } pg.setIndex(idx); pg.computeVertexNormals(); }
  const patch = new THREE.Mesh(pg, t.material);
  patch.name = 'Terrain_graded';
  t.add(patch);
}

// equipment.json can take baked pieces out too: a ceiling fan's light kit replaces the room's ceiling light, whose night
// light then moves to the kit.
function mergeEquipEdits() {
  const em = (equipData && equipData.meta) || {};
  if (em.replace_nodes) houseMeta.replace_nodes = [...(houseMeta.replace_nodes || []), ...em.replace_nodes];
  if (em.lights_moved) houseMeta.lights_moved = { ...(houseMeta.lights_moved || {}), ...em.lights_moved };
  if (em.lights_removed) houseMeta.lights_removed = [...(houseMeta.lights_removed || []), ...em.lights_removed];
  if (em.lights_added) houseMeta.lights_added = [...(houseMeta.lights_added || []), ...em.lights_added];
}

// White oak in the baked furniture GLBs (owner 12/1/2026: plain sawn, clear satin everywhere): the same texture
// as the house's White Oak and Cabinet Wood (tools/make_white_oak.py), keeping each GLB texture's own transform.
const OAK_GLB = /^(White Oak|Cabinet Wood)$/, oakImg = {};
function oakGlb(m) {
  if (m.userData.oakPlain || (m.map && /white_oak_plain/.test((m.map.image && m.map.image.src) || ''))) return;   // the house's own, or done
  m.userData.oakPlain = true;
  const swap = (t, file) => {
    if (!t) return t;
    const n = t.clone(), img = (oakImg[file] ||= new Image());
    const set = () => { n.source = new THREE.Source(img); n.needsUpdate = true; };
    if (img.complete && img.naturalWidth) set(); else { img.addEventListener('load', set); if (!img.src) img.src = `models/textures/${file}`; }
    return n;
  };
  m.map = swap(m.map, 'white_oak_plain.jpg'); m.normalMap = swap(m.normalMap, 'white_oak_plain_normal.jpg');
  m.roughness = 0.48; m.normalScale.multiplyScalar(0.9); m.needsUpdate = true;
}
function prepare(roots, first) {
  if (house) applyHouseEdits(roots);
  for (const r of roots) r.updateMatrixWorld(true);
  const roofSet = new Set(), utilSet = new Set(), opRoots = new Set();
  const nFix = nightFixtures.length;
  for (const r of roots) r.traverse((o) => {
    const n = o.name || '';
    if (/^Spawn_/i.test(n)) { spawns[n.slice(6)] = o; return; }
    if (o.userData && o.userData.operable) { operables.push(makeOperable(o)); opRoots.add(o); }
    if (o !== world && o.parent !== world && RE_ROOF.test(n)) { roofNodes.push(o); roofSet.add(o); }
    if (o !== world && o.parent !== world && (n === 'Utilities' || RE_UTIL.test(n))) { utilNodes.push(o); utilSet.add(o); }
    if ((o.userData && o.userData.emissive_night) || RE_FIXTURE.test(n)) nightFixtures.push(o);
  });
  if (equipData) cullBaked(roots, equipData.items);      // the generic appliance boxes make way for the real models
  for (const r of roots) if (/^furniture/i.test(r.name)) sortBuiltIns(r);
  const merged = mergeStatic(roots, roofSet, utilSet, opRoots, nightFixtures.slice(nFix));
  for (const r of roots) r.updateMatrixWorld(true);
  for (const r of roots) r.traverse((o) => {
    o.matrixAutoUpdate = false;           // nothing static moves; operables update their own matrix
    if (!o.isMesh) return;
    o.castShadow = true; o.receiveShadow = true;
    const mats = [].concat(o.material);
    // Any transmissive material (the baked lamp shades) makes three.js draw the whole opaque scene a second time
    // into a texture each frame, doubling the draw calls with Belongings on. Plain see-through looks the same here.
    for (const m of mats) if (m && m.transmission > 0) { m.opacity = Math.min(m.opacity, 1 - m.transmission * 0.6); m.transmission = 0; m.transparent = true; m.depthWrite = false; m.needsUpdate = true; }
    if (mats.some((m) => m && m.transparent && m.opacity < 0.99)) o.castShadow = false;
    for (const m of mats) if (m && OAK_GLB.test(m.name || '')) oakGlb(m);
    const part = partOf(o);
    if (part && !/^(site|trees)$/i.test(part.name)) for (const m of mats) if (m) { m.clippingPlanes = [upperPlane]; m.clipShadows = true; houseMats.add(m); capSection(m); }
    if (((part && /^furniture/i.test(part.name)) || o.userData.layer === 'furniture') && !o.userData.tog) furnitureMeshes.push(o);
    if (o.userData.tog) (togMeshes[o.userData.tog] ||= []).push(o);
    if (o.userData.conceal) concealed.push(o);
    if (!o.isInstancedMesh && mats[0] && mats[0].name === 'Attic Deck') bakedDeck.push(o);
    if (o.isInstancedMesh) {          // instanced trees: drawn only, no collision or picking. Names do not survive gltfpack, so the distant woods are told apart by instance count (a hundred or more vs. a few dozen near the house)
      for (const mm of mats) if (mm && mm.transparent) {
        mm.transparent = false; mm.alphaTest = 0.3; mm.depthWrite = true;   // cutout leaves sort and draw far faster
      }
      if (o.count >= 80) o.castShadow = false;       // distant woods: no shadows
      o.userData.fullCount = o.count; treeMeshes.push(o);
      return;
    }
    let pass = !!o.userData.pass;
    if (!pass) for (let p = o; p; p = p.parent) if (RE_NOCOLLIDE.test(p.name || '')) { pass = true; break; }
    o.userData.pass = pass;
    // The generated house maps a hit's faceIndex to its record through triangle ranges. A plain BVH reorders the
    // triangles, so a click could land on another record's range (the bi-parting door read as a clerestory window).
    // 'indirect' keeps the triangle order.
    o.geometry.computeBoundsTree(o.userData.house ? { indirect: true } : undefined);
    pickables.push(o);
    if (!pass) colliders.push(o);
  });
  console.log(`${roots.map((r) => r.name).join(', ')}: merged static meshes into ${merged} draw groups`);
  lights.adoptNodes(nightFixtures.slice(nFix));       // lamps get their own glow and become switches (before batching)
  batchDraw(roots);
  applyToggles();
  shadowDirty = true;
  if (!first) return;
  const names = [...new Set([...Object.keys(ROOMS), ...Object.keys(spawns)])];
  setNight(false);
  addEquipment();
  lastRoom = names.includes('Outside_SW') ? 'Outside_SW' : names[0];
  setMode('orbit');
  $('loading').hidden = true; showCoach();
  if (touch) $('stick').hidden = mode !== 'walk';
  $('cross').hidden = mode !== 'walk';
  console.log(`walkthrough ready: ${colliders.length} colliders, ${operables.length} operable, ${Object.keys(spawns).length} spawns`);
  if (!openSharedView() && !openLinkedRoom()) goHome();
  viewReady = true;
  restorePanel();
}

// ---------------------------------------------------------------- shareable room links
// ?room=utility drops a visitor straight into that room, walking (add &view=orbit for the overhead view).
// Picking a room writes the same parameters into the address bar. The Share button (below) captures the whole view.
const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
function openLinkedRoom() {
  const q = new URLSearchParams(location.search), want = q.get('room');
  if (!want) return false;
  const R = planRooms().find((r) => slug(r.name) === slug(want));
  if (!R) { console.warn('no room called', want); return false; }
  goRoom(R, q.get('view') === 'orbit' ? 'orbit' : 'walk');
  return true;
}
function linkRoom(R, how) {
  try {
    const q = new URLSearchParams(location.search);
    if (R) { q.set('room', slug(R.name)); if (how === 'orbit') q.set('view', 'orbit'); else q.delete('view'); }
    else { q.delete('room'); q.delete('view'); }
    for (const k of SHARE_KEYS) q.delete(k);                  // a shared camera would override the room just picked
    const s = q.toString().replace(/=(?=&|$)/g, '');           // keep bare flags like ?lite as they were
    history.replaceState(null, '', location.pathname + (s ? '?' + s : '') + location.hash);
  } catch (e) { /* a sandboxed frame may refuse; the link is only a convenience */ }
}

// ---------------------------------------------------------------- share this exact view
// Share builds a link that captures everything on screen: the mode (orbit, walk or no clip), where the camera is and
// where it looks, the orbit centre, the room, day or night, the height slice, crouching, every layer that differs from
// its default, and an open info card. Positions are in plan feet to one decimal (about an inch), angles in whole
// degrees, so the link stays short. Opening the link puts the visitor in the same view.
//   v=o|w|n  mode     p=x,y,z  camera (plan feet, z up)     t=x,y,z  orbit centre     a=yaw,pitch  walk look (deg)
//   off=     breakers switched off (K3,R1)     breakers  the breaker panel is open
//   room=    room     night    cut=ft  height slice         crouch   hide=,show=  layers   info=  equipment id
const SHARE_KEYS = ['v', 'p', 't', 'a', 'night', 'cut', 'crouch', 'hide', 'show', 'info', 'off', 'breakers'];
const LAYERS_ALL = () => ['Roof', 'Framing', 'Drywall', 'Extwalls', 'Openings', 'Finish', 'Furniture', 'Fans', 'Lighting', 'Electrical', 'Wiring', 'Wxray', 'Ethernet', 'Exray', 'Lowvolt', 'Trees', 'Appliances', 'Mechanical', 'Ducts', 'Xray', 'Air', 'Aircool', 'Airvent', 'Trusses', 'Util', 'Sipscrews'];
const LAYER_DEFAULT = {};
for (const k of LAYERS_ALL()) LAYER_DEFAULT[k] = $('l' + k).checked;
const r1 = (n) => String(Math.round(n * 10) / 10);
const toPlan = (v) => [v.x / F, v.z / F, v.y / F].map(r1).join(',');
const fromPlan = (s) => { const n = String(s || '').split(',').map(Number); return n.length === 3 && n.every(Number.isFinite) ? plan(n[0], n[1], n[2]) : null; };
let infoItem = null;

function shareURL() {
  const q = new URLSearchParams(location.search);
  for (const k of SHARE_KEYS) q.delete(k);
  q.delete('view');
  const R = q.has('room') && planRooms().find((r) => slug(r.name) === slug(q.get('room')));
  const at = mode === 'orbit' ? orbit.target : camera.position, ax = at.x / F, ay = at.z / F;
  if (!R || ax < R.rect[0] || ax > R.rect[2] || ay < R.rect[1] || ay > R.rect[3]) q.delete('room');   // the room stays only while you are in it
  q.set('v', mode === 'orbit' ? 'o' : noclip ? 'n' : 'w');
  q.set('p', toPlan(camera.position));
  if (mode === 'orbit') q.set('t', toPlan(orbit.target));
  else {
    const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
    q.set('a', [e.y, e.x].map((r) => Math.round(THREE.MathUtils.radToDeg(r))).join(','));
    if (crouch && !noclip) q.set('crouch', '');
  }
  if (night) q.set('night', '');
  if (upperPlane.constant < 1e5) q.set('cut', String(Math.round(parseFloat($('slice').value) * 100) / 100));
  const hide = [], showL = [];
  for (const k of LAYERS_ALL()) { const on = $('l' + k).checked; if (on !== LAYER_DEFAULT[k]) (on ? showL : hide).push(k.toLowerCase()); }
  if (hide.length) q.set('hide', hide.join(','));
  if (showL.length) q.set('show', showL.join(','));
  if (infoItem && !$('info').hidden && infoItem.id) q.set('info', infoItem.id);
  if (breakers && breakers.off.size) q.set('off', [...breakers.off].join(','));
  if (breakers && breakers.open) q.set('breakers', '');
  const s = q.toString().replace(/=(?=&|$)/g, '').replace(/%2C/gi, ',');
  return location.origin + location.pathname + (s ? '?' + s : '');
}

// Restores a shared view once the house is in. Returns true when the link carried a camera.
function openSharedView() {
  const q = new URLSearchParams(location.search);
  if (q.has('hide') || q.has('show')) {
    const hide = new Set((q.get('hide') || '').toLowerCase().split(',')), showL = new Set((q.get('show') || '').toLowerCase().split(','));
    for (const k of LAYERS_ALL()) { const n = k.toLowerCase(); if (hide.has(n)) $('l' + k).checked = false; if (showL.has(n)) $('l' + k).checked = true; }
    if (hide.has('walls')) for (const k of WALL_PARTS) $('l' + k).checked = false;     // links from before 11/20/2026: Walls off
    applyToggles();
  }
  if (breakers && q.has('off')) breakers.setOff(q.get('off').split(','));
  if (breakers && q.has('breakers')) breakers.show();
  if (q.has('night')) setNight(true);
  if (q.has('cut')) { const c = parseFloat(q.get('cut')); if (Number.isFinite(c)) setSlice(c, false); }
  const pos = fromPlan(q.get('p'));
  if (!pos) return false;
  const v = q.get('v') || 'o';
  if (v === 'o') {
    if (mode !== 'orbit') setMode('orbit');
    orbit.target.copy(fromPlan(q.get('t')) || plan(21.5, 26, 4));
    camera.position.copy(pos); orbit.update();
  } else {
    if (mode !== 'walk') { jumping = true; setMode('walk'); jumping = false; }
    lastRoom = null; vel.set(0, 0, 0);
    if (v === 'n') setNoclip(true);
    else { if (noclip) setNoclip(false); if (q.has('crouch')) setCrouch(true); eyeH = crouch ? CROUCH : EYE; }
    camera.position.copy(pos);
    const a = String(q.get('a') || '0,0').split(',').map(Number);
    camera.quaternion.setFromEuler(new THREE.Euler(THREE.MathUtils.degToRad(a[1] || 0), THREE.MathUtils.degToRad(a[0] || 0), 0, 'YXZ'));
  }
  const id = q.get('info');
  if (id && equip && equip.byId[id]) showInfo(equip.byId[id]);
  shadowDirty = true;
  return true;
}

async function share() {
  const url = shareURL();
  try { history.replaceState(null, '', url); } catch (e) { /* only a convenience */ }
  if (touch && navigator.share) {
    try { await navigator.share({ title: document.title, url }); return; }
    catch (e) { if (e && e.name === 'AbortError') return; }       // cancelled: nothing else to do
  }
  let ok = false;
  try { await navigator.clipboard.writeText(url); ok = true; } catch (e) {
    const ta = document.createElement('textarea'); ta.value = url; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;opacity:0';
    document.body.append(ta); ta.select();
    try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
    ta.remove();
  }
  toast(ok ? 'Link to this view copied' : 'Copy this link from the address bar', 2600);
}
for (const b of document.querySelectorAll('[data-act="share"]')) b.onclick = () => share();

// ---------------------------------------------------------------- keep the view across a refresh
// The address bar follows the view (twice a second at most, and only when something changed), so a refresh, or the
// browser's own share or bookmark, lands on the same view. Reset view puts everything back to how the page opens.
let viewReady = false, lastSync = 0;
function syncAddress(now) {
  if (!viewReady || now - lastSync < 500) return;
  lastSync = now;
  try {
    const url = shareURL();
    if (url !== location.origin + location.pathname + location.search) history.replaceState(null, '', url + location.hash);
  } catch (e) { /* a sandboxed frame may refuse; the view still works */ }
}
function resetView() {
  hideInfo(); closeModal(); tidy();
  if (breakers) { breakers.close(); breakers.setOff([]); }
  for (const k of LAYERS_ALL()) $('l' + k).checked = LAYER_DEFAULT[k];
  applyToggles();
  if (night) setNight(false);
  setSlice(SLICE_MAX);
  if (noclip) setNoclip(false);
  if (crouch) setCrouch(false);
  goHome();
  try {
    const q = new URLSearchParams(location.search);
    for (const k of [...SHARE_KEYS, 'room', 'view']) q.delete(k);
    const s = q.toString().replace(/=(?=&|$)/g, '');
    history.replaceState(null, '', location.pathname + (s ? '?' + s : '') + location.hash);
  } catch (e) { /* only a convenience */ }
  toast('View reset');
}
for (const b of document.querySelectorAll('[data-act="reset"]')) b.onclick = () => resetView();

// ---------------------------------------------------------------- static merge
// Thousands of small meshes cost one draw call each. Static meshes that share a material (and part,
// toggle group and a 20 m grid cell) are baked into one mesh in world space.
const RE_FIXTURE = /pendant|lamp|sconce|wall_light|ceiling_light|fixture|can_light|bulb/i;
function partOf(o) { let p = o; while (p && p.parent && p.parent !== world) p = p.parent; return p && p.parent === world ? p : null; }

// The baked furniture export mixes moved-in things with bolted-down ones (toilets, vanities, the tub, mirrors, wet zone
// tile, ceiling lights). Belongings is only what moves in (owner, 11/20/2026: anything bolted down is not a belonging),
// so the bolted pieces join Cabinets and trim, the lights join Electrical and anything left of the washer and dryer joins
// Appliances. The export merged some pieces into one mesh per material, so those are split triangle by triangle: what
// lies in a bath, the powder room or the laundry (below the loft floor) is a fixture.
const MOVED_IN = /towel|throw|pillow|plant|vase|lamp|picture|art_|rug|book|chair|stool|bed|dresser|nightstand|sofa|table|desk|headboard/i;
const LAUNDRY_APPL = /^(Enamel White|Appliance Interior|Aluminum|Black Glass|Plastic Grey)$/;
function fixtureZone(x, y, z) {        // world metres in, the room name if it is a fixture room
  const px = x / F, py = z / F, h = y / F;
  if (h > 8.5) return '';
  for (const r of houseMeta.rooms || []) {
    if (!/^(Bath|Powder|Laundry)/.test(r.name)) continue;
    const [a, b, c, d] = r.rect;
    if (px >= a && px <= c && py >= b && py <= d) return r.name;
  }
  return '';
}
function sortBuiltIns(root) {
  const split = [];
  const v = new THREE.Vector3(), w = new THREE.Vector3(), u = new THREE.Vector3();
  root.traverse((o) => {
    if (!o.isMesh || o.isInstancedMesh || Array.isArray(o.material) || o.userData.tog) return;
    const chain = []; for (let p = o; p && p !== root; p = p.parent) chain.push(p.name || '');
    if (chain.some((n) => /^Light[ _]/.test(n))) { o.userData.tog = 'electrical'; return; }
    if (chain.some((n) => /^Furniture[ _][EW][ _]/.test(n))) { split.push(o); return; }
    if (chain.some((n) => MOVED_IN.test(n))) return;
    const g = o.geometry; if (!g.boundingBox) g.computeBoundingBox();
    g.boundingBox.getCenter(v).applyMatrix4(o.matrixWorld);
    if (fixtureZone(v.x, v.y, v.z)) o.userData.tog = 'finish';
  });
  for (const o of split) {
    const g = o.geometry, P = g.attributes.position, idx = g.index ? g.index.array : null;
    const n = idx ? idx.length : P.count, keep = [], fixed = [];
    const appl = LAUNDRY_APPL.test(o.material.name || '');
    let room = '';
    for (let t = 0; t < n; t += 3) {
      const a = idx ? idx[t] : t, b = idx ? idx[t + 1] : t + 1, c = idx ? idx[t + 2] : t + 2;
      v.fromBufferAttribute(P, a).applyMatrix4(o.matrixWorld); w.fromBufferAttribute(P, b).applyMatrix4(o.matrixWorld); u.fromBufferAttribute(P, c).applyMatrix4(o.matrixWorld);
      v.add(w).add(u).multiplyScalar(1 / 3);
      const z = fixtureZone(v.x, v.y, v.z);
      (z ? fixed : keep).push(a, b, c);
      if (z) room = room || z;
    }
    if (!fixed.length) continue;
    const tog = appl && room === 'Laundry' ? 'appliances' : 'finish';
    if (!keep.length) { o.userData.tog = tog; continue; }
    const g2 = g.clone(); g2.setIndex(fixed); g.setIndex(keep);
    g.computeBoundingBox(); g.computeBoundingSphere();
    const m = new THREE.Mesh(g2, o.material); m.name = o.name + ' fixtures';
    m.position.copy(o.position); m.quaternion.copy(o.quaternion); m.scale.copy(o.scale);
    m.userData.tog = tog; o.parent.add(m); m.updateMatrixWorld(true);
  }
}

function mergeStatic(roots, roofSet, utilSet, opRoots, fixtures) {
  const buckets = new Map();
  const fixtureSet = new Set(fixtures);
  for (const r of roots) r.traverse((o) => {
    if (!o.isMesh || o.isInstancedMesh || o.isSkinnedMesh || Array.isArray(o.material)) return;
    if (o.geometry.morphAttributes && Object.keys(o.geometry.morphAttributes).length) return;
    if (o.material.vertexColors || o.userData.house) return;   // generated house meshes keep their record ranges
    let tag = '', pass = false;
    for (let p = o; p && p !== world; p = p.parent) {
      if (opRoots.has(p) || fixtureSet.has(p)) return;    // moving parts and night fixtures stay separate
      if (roofSet.has(p)) tag = 'roof';
      else if (utilSet.has(p) && !tag) tag = 'util';
      if (RE_NOCOLLIDE.test(p.name || '')) pass = true;
    }
    const part = partOf(o); if (!part) return;
    const g = o.geometry; if (!g.attributes.position) return;
    if (!g.boundingBox) g.computeBoundingBox();
    const c = g.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(o.matrixWorld);
    const tog = o.userData.tog || '';
    const key = [part.name, tag, tog, pass ? 1 : 0, o.material.uuid, Math.floor(c.x / 20), Math.floor(c.z / 20)].join('|');
    if (!buckets.has(key)) buckets.set(key, { part, tag, tog, pass, mat: o.material, list: [] });
    buckets.get(key).list.push(o);
  });
  let groups = 0;
  for (const bk of buckets.values()) {
    if (bk.list.length < 2) continue;
    const geo = bakeMerge(bk.list);
    if (!geo) continue;
    const m = new THREE.Mesh(geo, bk.mat);
    m.name = `merged ${bk.part.name} ${bk.mat.name || ''}`.trim();
    m.userData.pass = bk.pass;
    if (bk.tog) m.userData.tog = bk.tog;
    bk.part.add(m);              // part scenes sit at the origin, so world-space geometry needs no transform
    for (const o of bk.list) o.removeFromParent();
    if (bk.tag === 'roof') roofNodes.push(m);
    if (bk.tag === 'util') utilNodes.push(m);
    groups++;
  }
  return groups;
}

function bakeMerge(list) {
  const hasUV = list.every((o) => o.geometry.attributes.uv);
  let nv = 0, ni = 0;
  for (const o of list) {
    const g = o.geometry, n = g.attributes.position.count;
    nv += n; ni += g.index ? g.index.count : n;
  }
  const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), uv = hasUV ? new Float32Array(nv * 2) : null;
  const idx = new Uint32Array(ni);
  const v = new THREE.Vector3(), nm = new THREE.Matrix3();
  let ov = 0, oi = 0;
  for (const o of list) {
    const g = o.geometry, P = g.attributes.position;
    if (!g.attributes.normal) g.computeVertexNormals();
    const N = g.attributes.normal, U = g.attributes.uv;
    nm.getNormalMatrix(o.matrixWorld);
    const flip = o.matrixWorld.determinant() < 0;
    for (let i = 0; i < P.count; i++) {
      v.fromBufferAttribute(P, i).applyMatrix4(o.matrixWorld); v.toArray(pos, (ov + i) * 3);
      v.fromBufferAttribute(N, i).applyMatrix3(nm).normalize(); v.toArray(nor, (ov + i) * 3);
      if (uv) { uv[(ov + i) * 2] = U.getX(i); uv[(ov + i) * 2 + 1] = U.getY(i); }
    }
    if (g.index) {
      const I = g.index;
      for (let k = 0; k < I.count; k += 3) {
        const a = I.getX(k), b = I.getX(k + 1), c = I.getX(k + 2);
        idx[oi + k] = ov + a; idx[oi + k + 1] = ov + (flip ? c : b); idx[oi + k + 2] = ov + (flip ? b : c);
      }
      oi += I.count;
    } else {
      for (let k = 0; k < P.count; k += 3) {
        idx[oi + k] = ov + k; idx[oi + k + 1] = ov + k + (flip ? 2 : 1); idx[oi + k + 2] = ov + k + (flip ? 1 : 2);
      }
      oi += P.count;
    }
    ov += P.count;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  if (uv) geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  geo.computeBoundingBox(); geo.computeBoundingSphere();
  return geo;
}

// ---------------------------------------------------------------- draw batches
// A frame here is bound by draw calls, not by pixels or triangles: the default view made about 2,000 of them, most for
// small pieces (805 duct segments, 392 electrical parts, 236 door and drawer faces) that share a few hundred materials.
// So drawing is split from everything else. Every mesh stays in the scene exactly as built, for clicks, info cards,
// collisions, the tape measure and the layer switches, but with visible off, which only the renderer looks at (a
// raycast and show() go by layers). What is drawn instead is one merged mesh per material, in world space.
// Layers: each source keeps its own run of the batch's index, and after every switch the index is repacked from the
// sources still on layer 0, so a hidden piece costs nothing and no rule about what hides with what is repeated here.
// Doors, drawers and lids: when one moves, its vertices in the batch are rewritten from its own mesh (a few hundred
// numbers per frame for under half a second). Spinning fan blades stay their own meshes, and so does see-through glass,
// which must sort by distance piece by piece. A material only one mesh uses gains nothing and is left alone.
// Measured at 960 x 600: overhead view 1,805 calls to 218, kitchen 602 to 153, living room 387 to 115, loft 169 to 94.
const drawRoot = new THREE.Group(); drawRoot.name = 'draw batches'; drawRoot.userData.still = true; scene.add(drawRoot);
const batches = new Map(), batched = new WeakSet(), movers = new Map();
const _nm = new THREE.Matrix3(), _bp = new THREE.Vector3();
function batchDraw(roots) {
  const touched = new Set();
  for (const r of roots) r.traverse((o) => {
    if (!o.isMesh || batched.has(o) || !o.visible || !o.frustumCulled || o.isInstancedMesh || o.isSkinnedMesh || Array.isArray(o.material)) return;
    const g = o.geometry, m = o.material;
    if (!g.attributes.position || m.vertexColors || (g.morphAttributes && Object.keys(g.morphAttributes).length)) return;
    if ((m.transparent && !m.alphaTest && (!m.depthWrite || m.opacity < 1)) || m.transmission > 0) return;
    let op = null;
    for (let p = o; p && !op; p = p.parent) if (p.userData && p.userData._op && p.userData._op.obj === p) op = p.userData._op;
    if (op && op.type === 'spin') return;
    const key = [m.uuid, o.castShadow ? 1 : 0, o.receiveShadow ? 1 : 0, o.renderOrder].join('|');
    let b = batches.get(key);
    if (!b) batches.set(key, b = { mat: m, cast: o.castShadow, recv: o.receiveShadow, src: [], mesh: null });
    const s = { mesh: o, on: true, v0: 0, nv: 0, i0: 0, ni: 0 };
    b.src.push(s); batched.add(o); touched.add(b);
    if (op) { if (!movers.has(op.obj)) movers.set(op.obj, []); movers.get(op.obj).push([b, s]); }
  });
  for (const b of touched) if (b.src.length > 1) buildBatch(b);     // a part that streams in later joins the batches already there
}
function buildBatch(b) {
  let nv = 0, ni = 0, hasUV = false;
  for (const s of b.src) {
    const g = s.mesh.geometry;
    if (!g.attributes.normal) g.computeVertexNormals();
    s.v0 = nv; s.nv = g.attributes.position.count; s.i0 = ni; s.ni = g.index ? g.index.count : s.nv;
    nv += s.nv; ni += s.ni; hasUV = hasUV || !!g.attributes.uv;
  }
  b.pos = new Float32Array(nv * 3); b.nor = new Float32Array(nv * 3); b.all = new Uint32Array(ni);
  const uv = hasUV ? new Float32Array(nv * 2) : null;
  for (const s of b.src) {
    const o = s.mesh, g = o.geometry, I = g.index, U = g.attributes.uv;
    o.updateWorldMatrix(true, false);
    writeSrc(b, s);
    if (U) for (let i = 0, k = s.v0 * 2; i < s.nv; i++, k += 2) { uv[k] = U.getX(i); uv[k + 1] = U.getY(i); }
    const flip = o.matrixWorld.determinant() < 0;                 // a mirrored piece: restore the winding
    for (let k = 0; k < s.ni; k += 3) {
      const a = I ? I.getX(k) : k, c1 = I ? I.getX(k + 1) : k + 1, c2 = I ? I.getX(k + 2) : k + 2;
      b.all[s.i0 + k] = s.v0 + a; b.all[s.i0 + k + 1] = s.v0 + (flip ? c2 : c1); b.all[s.i0 + k + 2] = s.v0 + (flip ? c1 : c2);
    }
    o.visible = false;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(b.pos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(b.nor, 3));
  if (uv) geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.setIndex(new THREE.BufferAttribute(new Uint32Array(ni), 1));
  geo.computeBoundingSphere();
  if (b.mesh) { b.mesh.geometry.dispose(); b.mesh.geometry = geo; }
  else {
    const m = b.mesh = new THREE.Mesh(geo, b.mat);
    m.name = `batch ${b.mat.name || ''}`.trim(); m.castShadow = b.cast; m.receiveShadow = b.recv;
    m.matrixAutoUpdate = false; m.raycast = () => {}; m.userData.pass = true;
    drawRoot.add(m);
  }
  b.stale = true;
}
// One source's vertices into its batch, in world space, from where its mesh is now.
function writeSrc(b, s, grow = false) {
  const o = s.mesh, P = o.geometry.attributes.position, N = o.geometry.attributes.normal, e = o.matrixWorld.elements;
  const n = _nm.getNormalMatrix(o.matrixWorld).elements, pos = b.pos, nor = b.nor;
  for (let i = 0, k = s.v0 * 3; i < s.nv; i++, k += 3) {
    let x = P.getX(i), y = P.getY(i), z = P.getZ(i);
    pos[k] = e[0] * x + e[4] * y + e[8] * z + e[12]; pos[k + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; pos[k + 2] = e[2] * x + e[6] * y + e[10] * z + e[14];
    x = N.getX(i); y = N.getY(i); z = N.getZ(i);
    const a = n[0] * x + n[3] * y + n[6] * z, c = n[1] * x + n[4] * y + n[7] * z, d = n[2] * x + n[5] * y + n[8] * z, l = Math.hypot(a, c, d) || 1;
    nor[k] = a / l; nor[k + 1] = c / l; nor[k + 2] = d / l;
    if (grow) b.mesh.geometry.boundingSphere.expandByPoint(_bp.set(pos[k], pos[k + 1], pos[k + 2]));   // an open door still has to pass the view cull
  }
}
function batchMoved(obj) {
  for (const [b, s] of movers.get(obj) || []) {
    if (!b.mesh) continue;
    writeSrc(b, s, true);
    for (const at of [b.mesh.geometry.attributes.position, b.mesh.geometry.attributes.normal]) { at.addUpdateRange(s.v0 * 3, s.nv * 3); at.needsUpdate = true; }
  }
}
// Depth first. A room's lighting is the expensive part of a pixel (a loop over the room's lights, each with a shadow
// lookup), and the batches draw in no useful order, so a pixel was lit once for every surface that landed on it before
// the nearest one did: the far wall, then the cabinet in front of it, then the island in front of that. So every solid
// batch is first drawn with a material that writes depth and nothing else (no colour, no lighting, a few bytes of
// shader), and when the real materials follow, the GPU's early depth test throws away every pixel that is not the
// nearest surface before any lighting runs. The picture is identical; each pixel is lit once. Costs the triangles a
// second trip through the vertex shader. Off while a slice is on (cut faces write their own depth), with either x-ray
// and with ?prepass=0.
const PREPASS = !/[?&]prepass=0\b/.test(location.search), PREPASS_FORCED = /[?&]prepass=[01]\b/.test(location.search);
const preRoot = new THREE.Group(); preRoot.name = 'depth first'; preRoot.userData.still = true; scene.add(preRoot);
const preMats = new Map();
let prepassOff = false;                       // __walk.setPrepass(false), for timing the two ways on one page
// Whether depth first pays depends on the graphics chip. A desktop card shades every surface it is handed, so it wins
// big. Phone chips sort out hidden surfaces themselves to different degrees (Apple's entirely), and there the second
// trip through the vertex shader can cost more than it saves. So the page times it once per device: a few frames of the
// kitchen each way, a few seconds after everything has loaded, all inside one frame so nothing shows on screen. The
// answer is remembered for that chip. ?prepass=1 or ?prepass=0 skips the test.
// Not under test tools (a pinned ?dpr or an automated browser): software rendering would spend a minute on it. ?calibrate forces it.
let calibration = null, calibrateDue = /[?&]calibrate\b/.test(location.search) ? 1 : PREPASS_FORCED || /[?&]dpr=/.test(location.search) || navigator.webdriver ? 0 : 1;
function gpuName() { try { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return String(e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)); } catch (err) { return 'unknown'; } }
function calibratePrepass(force = false) {
  const key = `${gpuName()}|${quality}|v1`;
  if (!force) try { const c = JSON.parse(localStorage.getItem('depthFirst') || 'null'); if (c && c.key === key) { calibration = c; prepassOff = !c.use; return c; } } catch (err) { /* private window: test again */ }
  const gl = renderer.getContext(), px = new Uint8Array(4), p0 = camera.position.clone(), q0 = camera.quaternion.clone();
  const [x, y, lx, ly] = ROOMS.Kitchen;
  camera.position.set(x * F, 1.6, y * F); camera.lookAt(lx * F, 1.4, ly * F); camera.updateMatrixWorld(true);
  const time = (on) => { prepassOff = !on; draw(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); const t = performance.now(); for (let i = 0; i < 3; i++) draw(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); return (performance.now() - t) / 3; };
  meterPass.enabled = false;                  // the exposure meter must not see the kitchen
  time(true); time(false);                    // both shader sets compiled and warm
  const on = Math.min(time(true), time(true)), off = Math.min(time(false), time(false));
  meterPass.enabled = true;
  camera.position.copy(p0); camera.quaternion.copy(q0); camera.updateMatrixWorld(true);
  calibration = { key, on: +on.toFixed(1), off: +off.toFixed(1), use: on <= off * 1.03 };
  prepassOff = !calibration.use;
  try { localStorage.setItem('depthFirst', JSON.stringify(calibration)); } catch (err) { /* private window */ }
  console.log(`depth first: ${calibration.on} ms with, ${calibration.off} ms without, ${calibration.use ? 'on' : 'off'} (${key})`);
  wake();
  return calibration;
}
function preMat(m) {
  const key = [m.side, m.polygonOffset ? `${m.polygonOffsetFactor},${m.polygonOffsetUnits}` : ''].join('|');
  let d = preMats.get(key);
  if (!d) {
    d = new THREE.MeshBasicMaterial({ colorWrite: false, side: m.side, fog: false, toneMapped: false });     // not tone mapped: Photo mode skips it
    if (m.polygonOffset) { d.polygonOffset = true; d.polygonOffsetFactor = m.polygonOffsetFactor; d.polygonOffsetUnits = m.polygonOffsetUnits; }
    d.name = 'depth first'; preMats.set(key, d);
  }
  return d;
}
function syncPrepass(b) {
  const m = b.mat, ok = b.preOk = PREPASS && b.nAll > 0 && !m.transparent && !m.alphaTest && m.depthWrite && m.depthTest && m.colorWrite && m.visible && m.isMeshStandardMaterial;
  if (!ok) { if (b.pre) b.pre.visible = false; return; }
  b.ranged = -1;
  if (!b.pre) {
    const p = b.pre = new THREE.Mesh(b.mesh.geometry, preMat(m));
    p.name = `depth ${m.name || ''}`.trim(); p.matrixAutoUpdate = false; p.raycast = () => {}; p.userData.pass = true; p.castShadow = false; p.receiveShadow = false;
    preRoot.add(p);
  }
  b.pre.geometry = b.mesh.geometry; b.pre.material = preMat(m); b.pre.renderOrder = b.mesh.renderOrder - 1000; b.pre.visible = b.mesh.visible;
}
// After any layer switch: each batch draws the sources that are on layer 0, and takes its draw order from them
// (duct x-ray moves the ducts to the end of the frame).
function syncBatches() {
  for (const b of batches.values()) {
    if (!b.mesh) continue;
    let change = b.stale;
    for (const s of b.src) {
      const on = (s.mesh.layers.mask & 1) === 1; if (on !== s.on) { s.on = on; change = true; }
      if (s.zm === undefined && lights.zones) s.zm = roomMask(s.mesh);
      const near = cullMask === -1 || s.zm === undefined || s.zm === -1 || (s.zm & cullMask) !== 0; if (near !== s.near) { s.near = near; change = change || on; }
    }
    b.mesh.renderOrder = b.src[0].mesh.renderOrder;
    if (!change) { syncPrepass(b); continue; }
    b.stale = false;
    // the pieces in the rooms in view first, then the rest of what is switched on: a frame draws the first run, and
    // the sun's shadow map and the rooms' probes draw both (rangeBatches)
    const idx = b.mesh.geometry.index; let n = 0;
    for (const s of b.src) if (s.on && s.near) { idx.array.set(b.all.subarray(s.i0, s.i0 + s.ni), n); n += s.ni; }
    b.nNear = n;
    for (const s of b.src) if (s.on && !s.near) { idx.array.set(b.all.subarray(s.i0, s.i0 + s.ni), n); n += s.ni; }
    b.nAll = n;
    idx.needsUpdate = true; b.ranged = -1;
    syncPrepass(b);
  }
  rangeBatches(rangeFull);
}

// ---------------------------------------------------------------- rooms in view
// A phone spends most of a frame on the bare shape of the house (11 to 15 ms of a 16 ms frame on the owner's, 12/23/2026),
// and the batches are house wide: standing in the kitchen drew the attic's ducts, the utility room and every closed
// bedroom, hidden behind walls. So each piece carries the rooms it can be seen from (the lights' room boxes it reaches
// into, with a margin), and a frame draws only the pieces of the room you stand in and of every room reachable from
// it through doors that are open at all. Deliberately cautious, because a missing piece is worse than a slow frame:
// anything not wholly inside the house's outside walls and under its roof is always drawn (the walls themselves,
// windows, the roof, the yard, the garage), so is anything in no room's box; nothing is culled outdoors, in the
// garage, in Orbit, with No clip, a slice or an x-ray; the barn doors and plain openings never close a view. The
// sun's shadow map and the rooms' probes still draw everything.
// OFF unless ?cull is in the address, until it is proven on a phone (Speed test has a line for it): against drawing
// everything, 29 of 31 test spots showed a few stray pixels (hairline gaps between parts that used to show a far room).
const CULL = /[?&]cull\b/.test(location.search);
let cullMask = -1, cullZone = null, cullOff = !CULL, cullTest = false, cullFull = false, rangeFull = false;      // cullTest: also with No clip (the test rig flies); cullFull: same order, everything drawn (picture checks)
const _cb = new THREE.Box3();
function roomMask(o) {
  const Z = lights.zones, sh = lights.shell; if (!Z) return -1;
  for (let p = o; p; p = p.parent) if (p.userData && p.userData._op) return -1;      // doors, drawers, lids: they stand in the openings and swing between rooms
  const g = o.geometry; if (!g.boundingBox) g.computeBoundingBox();
  _cb.copy(g.boundingBox).applyMatrix4(o.matrixWorld);
  const x0 = _cb.min.x / F, x1 = _cb.max.x / F, y0 = _cb.min.z / F, y1 = _cb.max.z / F, z0 = _cb.min.y / F, z1 = _cb.max.y / F;
  // wholly indoors: inside the inner faces of the outside walls and under the roof all the way across
  const [hx0, hy0, hx1, hy1] = sh.house;
  if (x0 < hx0 || y0 < hy0 || x1 > hx1 || y1 > hy1) return -1;
  for (const y of [y0, y1]) { const pl = (sh.roofs.find(([to]) => y <= to) || sh.roofs[sh.roofs.length - 1])[1]; if (z1 > pl[0] + pl[2] * (y - pl[1])) return -1; }
  const M = 0.8, MZ = 0.6;            // feet: past a 2x4 wall's middle, and up to a register boot or a can's housing over the ceiling
  let m = 0, i = 0;
  for (const [k, parts] of Object.entries(Z)) {
    if (k === 'Outside') continue;
    const bit = 1 << i++;
    for (const [b, pl] of parts) {
      if (x1 < b[0] - M || x0 > b[3] + M || y1 < b[1] - M || y0 > b[4] + M || z1 < b[2] - MZ || z0 > b[5] + MZ) continue;
      const ya = Math.max(y0, b[1]) , yb = Math.min(y1, b[4]);
      if (z0 > Math.max(pl[0] + pl[2] * (ya - pl[1]), pl[0] + pl[2] * (yb - pl[1])) + MZ) continue;      // all of it above this room's ceiling
      m |= bit; break;
    }
  }
  return m || -1;
}
const OPEN_ALWAYS = /^door\.barn\./;         // barn doors hang off the wall: a gap all round even when shut
function roomsInView() {
  if (cullOff || !lights.zones || mode !== 'walk' || (noclip && !cullTest) || sliced || xray || wxray || photo.active) return -1;
  const p = camera.position, zn = lights.zoneAt(p.x / F, p.z / F, p.y / F);
  if (zn === 'Outside' || zn === 'Garage') return -1;
  const names = Object.keys(lights.zones).filter((k) => k !== 'Outside'), seen = new Set([zn]), todo = [zn];
  while (todo.length) {
    const a = todo.pop();
    for (const q of lights.portals) {
      if (q.rooms[0] !== a && q.rooms[1] !== a) continue;
      if (q.ops.length && q.open <= 0.001 && !OPEN_ALWAYS.test(q.name)) continue;
      const o = q.rooms[0] === a ? q.rooms[1] : q.rooms[0];
      if (!seen.has(o)) { seen.add(o); todo.push(o); }
    }
  }
  cullZone = zn;
  let m = 0; for (const k of seen) { const i = names.indexOf(k); if (i >= 0) m |= 1 << i; }
  return m || -1;
}
function updateCull() { const m = roomsInView(); if (m !== cullMask) { cullMask = m; syncBatches(); } }
// what each batch draws now: only the rooms in view, or everything that is switched on
function rangeBatches(full) {
  rangeFull = full;
  const k = full ? 1 : 0;
  for (const b of batches.values()) {
    if (!b.mesh || b.ranged === k) continue;
    b.ranged = k;
    const n = full ? b.nAll : b.nNear;
    b.mesh.geometry.setDrawRange(0, n); b.mesh.visible = n > 0;
    if (b.pre) b.pre.visible = b.preOk && n > 0;
  }
}
lights.onProbe = (on) => rangeBatches(on || renderer.shadowMap.needsUpdate || cullFull);

// ---------------------------------------------------------------- operable things (E)
// extras: {"operable": "swing"|"slide"|"drawer"|"rollup"|"bifold", "open_angle": deg, "axis": "z", "slide": [dx,dy,dz] (Blender metres, Z up)}
function makeOperable(o) {
  const u = o.userData;
  const op = { obj: o, type: u.operable, t: 0, target: 0, pos0: o.position.clone(), quat0: o.quaternion.clone() };
  if (op.type === 'spin') { op.ang = 0; o.userData._op = op; return op; }     // a ceiling fan: E or a tap starts and stops it
  if (op.type === 'shade') {          // a roller shade: the fabric unrolls from its drop to the sill, the hem bar rides its bottom
    for (const c of o.children) { if (c.userData.shadeFabric) op.fabric = c; if (c.userData.shadeHem) op.hem = c; }
    op.reach = INFO_REACH; o.userData._op = op; return op;
  }
  if (op.type === 'overhead') {
    // sectional garage door: the bottom edge rides up the jamb track while the top edge runs back along the ceiling track,
    // so the door ends flat under the ceiling instead of lifting through the roof
    op.h = u.door_h; op.dir = new THREE.Vector3(...u.inward).normalize();
    op.tilt = new THREE.Vector3(0, 1, 0).cross(op.dir).normalize();
  } else if (op.type === 'swing' || op.type === 'bifold') {
    const ax = (u.axis || 'z').toLowerCase();
    op.axis = ax === 'x' ? new THREE.Vector3(1, 0, 0) : ax === 'y' ? new THREE.Vector3(0, 0, -1) : new THREE.Vector3(0, 1, 0);
    op.angle = THREE.MathUtils.degToRad(u.open_angle ?? 90);
  } else {
    let d;
    if (u.slide) d = new THREE.Vector3(u.slide[0], u.slide[2], -u.slide[1]);
    else if (op.type === 'rollup') {
      const b = new THREE.Box3().setFromObject(o); d = new THREE.Vector3(0, (b.max.y - b.min.y) * 0.92, 0);
    } else d = new THREE.Vector3(0, 0, 0.4);
    // slide vector is in world space; convert to the parent's space
    if (o.parent) {
      const inv = new THREE.Matrix4().copy(o.parent.matrixWorld).invert();
      const a = new THREE.Vector3().applyMatrix4(inv), b2 = d.clone().applyMatrix4(inv);
      d = b2.sub(a);
    }
    op.slide = d;
  }
  o.userData._op = op;
  return op;
}

function applyOp(op) {
  const e = op.t < 0.5 ? 2 * op.t * op.t : 1 - Math.pow(-2 * op.t + 2, 2) / 2;
  if (op.type === 'shade') {
    const u = op.obj.userData, drop = u.drop + (u.full - u.drop) * e;
    op.fabric.scale.y = drop; op.hem.position.y = -drop;
    op.fabric.updateMatrix(); op.hem.updateMatrix();
    op.obj.updateMatrixWorld(true); batchMoved(op.obj); shadowDirty = true;
    return;
  }
  if (op.tilt) {
    const d = op.h * e, rise = op.h - Math.sqrt(Math.max(0, op.h * op.h - d * d));
    op.obj.position.copy(op.pos0).y += rise;
    op.obj.quaternion.copy(op.quat0).premultiply(new THREE.Quaternion().setFromAxisAngle(op.tilt, Math.atan2(d, op.h - rise)));
  } else if (op.axis) {
    op.obj.quaternion.copy(op.quat0).multiply(new THREE.Quaternion().setFromAxisAngle(op.axis, op.angle * e));
  } else {
    op.obj.position.copy(op.pos0).addScaledVector(op.slide, e);
  }
  op.obj.updateMatrix(); op.obj.updateMatrixWorld(true);
  batchMoved(op.obj);
  shadowDirty = true;
}

const center = new THREE.Vector2(0, 0);
const ray = new THREE.Raycaster();
ray.firstHitOnly = true;
// What is under the crosshair or the pointer: a door or drawer to operate, or a thing with an info card.
// Hits above the slice are ignored. With the ducts in x-ray, walls do not block the look.
function targetAt(ndc, info = false) {
  ray.setFromCamera(ndc, camera);
  ray.far = mode === 'walk' ? INFO_REACH : 400;
  ray.firstHitOnly = false;
  const hits = ray.intersectObjects(pickables, false);
  ray.firstHitOnly = true;
  const top = cutY();
  let solid = false;
  for (const h of hits) {
    if (h.point.y > top) continue;
    const u = h.object.userData;
    if (!solid) for (let p = h.object; p; p = p.parent) if (p.userData && p.userData._op) {
      const op = p.userData._paddles ? p.userData._paddles.at(h.point) : p.userData._op;      // a switch plate: the paddle you point at
      if (!info) return (mode !== 'walk' || h.distance <= (op.reach || REACH)) ? { op } : null;
      const rec = (house && (houseRecordAt(h, house) || house.byId[u.equipId])) || (equip && equip.byId[u.equipId]);     // press and hold on a door: its card
      return rec ? { equip: rec, house: !!u.house } : null;
    }
    if (u.equipId && equip && equip.byId[u.equipId] && (!solid || (xray && u.duct) || (wxray && u.wireX))) return { equip: equip.byId[u.equipId] };
    if (!u.pass) {
      if (!xray && !wxray) { const rec = houseRecordAt(h, house); return rec ? { equip: rec, house: true } : null; }
      solid = true;
    }
  }
  return null;
}
function opAt(ndc) { const t = targetAt(ndc); return t && t.op ? t.op : null; }
// A tap works doors and drawers and nothing else, so turning the view can never open an info card by accident.
// Press and hold on a thing brings up its card (owner, 11/17/2026). A tap anywhere else puts the card away.
// A mouse click still shows the card, as it always has: a click is deliberate in a way a finger lift is not.
function act(ndc, card = true) {
  if (measure.on) { measure.pick(ndc); return; }      // measuring: every click or tap is a pick
  const t = targetAt(ndc);
  if (t && t.op) return toggle(t.op);
  if (t && card) showInfo(t.equip); else hideInfo();
}
function inspectAt(ndc) {
  const t = targetAt(ndc, true);
  if (!t) return false;
  showInfo(t.equip);
  return true;
}
let toastTimer = 0;
function toast(msg, ms = 2200) {
  $('toast').textContent = msg; $('toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, ms);
}
function toggle(op) { if (op) op.target = op.target ? 0 : 1; }

// ---------------------------------------------------------------- camera modes
let mode = 'orbit';             // only while the house loads: the page then opens walking, in the dining area (goHome)
let lastRoom = null, jumping = false, noclip = false;
const look = new PointerLockControls(camera, renderer.domElement);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enabled = false; orbit.enableDamping = true; orbit.maxPolarAngle = Math.PI * 0.495;
orbit.minDistance = 3; orbit.maxDistance = 600;

// On a wide screen Walk, Fly and Overhead are one three way switch. On a phone Fly is a tile under More, and Walk
// stays lit while you fly.
function syncModes() {
  const flying = noclip && mode === 'walk';
  for (const b of document.querySelectorAll('[data-mode]')) b.setAttribute('aria-pressed', b.dataset.mode === mode && !(flying && !compact && b.dataset.mode === 'walk'));
  for (const b of document.querySelectorAll('[data-act="fly"]')) b.setAttribute('aria-pressed', flying);
}
function setMode(m) {
  mode = m; document.body.dataset.mode = m;
  syncModes();
  orbit.enabled = m === 'orbit';
  $('cross').hidden = m !== 'walk'; $('stick').hidden = !(touch && m === 'walk');
  if (m === 'orbit') {
    if (look.isLocked) look.unlock();
    orbit.target.copy(plan(21.5, 26, 4));
    if (camera.position.distanceTo(orbit.target) < 15) camera.position.copy(plan(-60, 110, 70));
    orbit.update();
  } else {
    camera.up.set(0, 1, 0);
    if (!jumping) { jumping = true; jump(lastRoom || 'Outside_SW'); jumping = false; }
  }
}
// Leaving the overhead view drops you straight down from where the camera is (owner, 11/27/2026: Walk snapped to
// the orbit centre), facing the way the camera faced. Only when there is nothing to stand on under the camera (past
// the edge of the terrain) does it fall back to the floor under the orbit centre. No clip stays exactly where the
// camera is, looking the same way, and just starts flying.
function leaveOrbit(fly) {
  const was = mode;
  jumping = true; setMode('walk'); jumping = false;
  if (was !== 'orbit') { if (fly !== undefined && fly !== noclip) setNoclip(fly); return; }
  vel.set(0, 0, 0); lastRoom = null;
  if (fly) { camera.up.set(0, 1, 0); setNoclip(true); return; }
  if (noclip) { noclip = false; syncModes(); document.body.classList.remove('flying'); vy = 0; if (concealCombo() !== concealWas) applyToggles(); }
  eyeH = crouch ? CROUCH : EYE;
  const fwd = orbit.target.clone().sub(camera.position); fwd.y = 0;
  if (fwd.lengthSq() < 1e-4) { fwd.set(0, 1, 0).applyQuaternion(camera.quaternion); fwd.y = 0; }   // straight down: screen up is ahead
  if (fwd.lengthSq() < 1e-8) fwd.set(0, 0, -1);
  fwd.normalize();
  const spot = dropUnder(camera.position) || dropSpot(orbit.target);
  if (!spot) { jumping = true; jump('Outside_SW'); jumping = false; return; }
  camera.position.copy(spot); camera.position.y += eyeH;
  camera.lookAt(camera.position.clone().add(fwd));
}
for (const b of document.querySelectorAll('[data-mode]')) b.onclick = () => {
  if (mode !== b.dataset.mode) { if (b.dataset.mode === 'walk') leaveOrbit(false); else setMode(b.dataset.mode); }
  else if (mode === 'walk' && noclip && !compact) setNoclip(false);      // Walk on the three way switch puts you back on your feet
  tidy();
};

function jump(name) {
  if (!name) return;
  lastRoom = name;
  let pos, at;
  const s = spawns[name];
  if (s) {
    pos = new THREE.Vector3(); s.getWorldPosition(pos);
    const lk = s.userData && s.userData.look;            // Blender world point to face, Z up
    if (lk) at = new THREE.Vector3(lk[0], lk[2], -lk[1]);
    else { const q = new THREE.Quaternion(); s.getWorldQuaternion(q); at = pos.clone().add(new THREE.Vector3(0, 0, -1).applyQuaternion(q)); }
  } else if (ROOMS[name]) {
    const r = ROOMS[name]; pos = plan(r[0], r[1]); at = plan(r[2], r[3]);
  } else return;
  if (mode !== 'walk') { jumping = true; setMode('walk'); jumping = false; }
  eyeH = crouch ? CROUCH : EYE;
  if (!s) pos.y = EYE; else pos.y += eyeH - (houseMeta.eye_ft ? houseMeta.eye_ft * F : EYE);
  const feet = groundAt(pos, /^Outside/i.test(name) ? 300 : STEP);
  pos.y = feet + eyeH; at.y = pos.y;
  camera.position.copy(pos); camera.lookAt(at);
  vel.set(0, 0, 0); if (noclip) setNoclip(false);
}

// ---------------------------------------------------------------- layers
// Hidden things move to layer 1: the camera, the shadow pass and every raycast (walking, picking) only see layer 0.
const show = (o, on) => o.traverse((m) => m.layers.set(on ? 0 : 1));
// Every view switch is a layer: Walls off fades the house so the systems read, Duct x-ray colours the ducts and
// shows them through everything, and Trees is every tree and shrub, near and far.
const LAYERS = LAYERS_ALL();
const layerOn = (k) => $('l' + k).checked;
const WIRE_LAYERS = [['wiring', 'Wiring', 'Wxray'], ['ethernet', 'Ethernet', 'Exray']], wireX = {};      // equipment layer, its switch, its x-ray switch
let sliced = false, airTold = false, breakers = null;
// Hidden parts: what conceal.json says is shut inside the layers that are on is not drawn at all (owner, 12/10/2026:
// "if you can't see it, don't render it"). Indoor frames on a GTX 1070 were 10 to 15% faster without the studs, foam and
// OSB, and plumbing and wiring will add more of them. Everything is drawn while a slice cuts the house open, while
// flying through walls (No clip), and the ducts while Duct x-ray shows them through everything.
let concealOff = new URLSearchParams(location.search).has('drawall');     // ?drawall: draw hidden parts too (checks)
function concealCombo() {
  if (!concealData || sliced || noclip || concealOff) return -1;
  return (layerOn('Drywall') ? 1 : 0) | (layerOn('Extwalls') ? 2 : 0) | (layerOn('Roof') ? 4 : 0) | (layerOn('Finish') ? 8 : 0) | (layerOn('Openings') ? 16 : 0);
}
let concealWas = -2;    // the combination last applied, so No clip only redoes the layers when it changes something
function applyToggles() {
  for (const o of concealed) show(o, true);      // the layer rules below decide again, then the hidden ones go
  const roofOn = layerOn('Roof') && !sliced;
  for (const o of roofNodes) show(o, roofOn);     // a slice lifts the roof off too, or it would cover the cut
  for (const o of utilNodes) show(o, layerOn('Util'));
  if (layerOn('Trees')) loadLazy(/^trees/i);
  if (layerOn('Furniture') || layerOn('Finish')) loadLazy(/^furniture/i);
  for (const o of furnitureMeshes) show(o, layerOn('Furniture'));
  for (const [k, list] of Object.entries(togMeshes)) {
    const id = { drywall: 'Drywall', extwalls: 'Extwalls', openings: 'Openings', finish: 'Finish', framing: 'Framing', electrical: 'Electrical', appliances: 'Appliances', sipscrews: 'Sipscrews' }[k];
    if (id) for (const o of list) show(o, layerOn(id) && (roofOn || !underRoof(o)));    // ceilings are drywall under the roof: both must be on
  }
  // One Trees layer for everything that grows (owner, 11/17/2026: no separate Distant trees). Low quality (or ?lite) leaves the far woods out, for slow devices
  for (const o of treeMeshes) show(o, layerOn('Trees') && !(isLow() && o.userData.fullCount >= 80));
  if (equip) {
    show(equip.layers.appliances, layerOn('Appliances'));
    show(equip.layers.vehicles, layerOn('Furniture'));     // Belongings: furniture, cars and storage are one layer (owner, 11/20/2026)
    show(equip.layers.storage, layerOn('Furniture'));
    show(equip.layers.mechanical, layerOn('Mechanical'));
    show(equip.layers.fans, layerOn('Fans'));
    show(equip.layers.lighting, layerOn('Lighting'));
    show(equip.layers.electrical, layerOn('Electrical'));
    show(equip.layers.lowvolt, layerOn('Lowvolt'));
    // Electric and Ethernet cables, each with an x-ray: every circuit or drop in its own colour with its boxes and tags, seen through the walls
    wxray = false;
    for (const [key, layer, x] of WIRE_LAYERS) {
      const on = layerOn(layer), xr = on && layerOn(x);
      show(equip.layers[key], on);
      if (xr && !wireX[key]) { wireX[key] = wireXray(equip, equipData, key); wireX[key].traverse((o) => { if (o.material && !o.isSprite) o.material.clippingPlanes = [upperPlane]; }); }
      if (wireX[key]) {
        for (const o of equip.layers[key].children) if (o.userData.cable) show(o, on && !xr);
        show(wireX[key], xr);
      }
      if (key === 'wiring' && breakers && on) hideDead();
      wxray ||= xr;
    }
    setWireClear(equip, wxray);
    show(equip.layers.plantings, layerOn('Trees'));        // the trees the owner planted go with every other tree
    show(equip.layers.ducts, layerOn('Ducts'));
    show(equip.layers.trusses, layerOn('Trusses'));
    for (const o of bakedDeck) show(o, house ? true : !layerOn('Trusses'));     // the baked house's thin deck gives way to the trusses' own
  }
  const cc = concealWas = concealCombo();
  if (cc >= 0) for (const o of concealed) if ((o.userData.conceal >>> cc) & 1 && !(o.userData.duct && layerOn('Xray'))) show(o, false);
  syncWalls(); syncWires();
  if (xray !== layerOn('Xray')) { xray = layerOn('Xray'); setDuctXray(xray, equip.layers.ducts); }
  $('rowXray').classList.toggle('off', !layerOn('Ducts'));
  for (const [, layer, x] of WIRE_LAYERS) $('row' + x).classList.toggle('off', !layerOn(layer));
  configurePost();
  // Air mixing sits under Ducts (owner, 12/6/2026): it shows only while Ducts is on
  const airOn = layerOn('Ducts') && layerOn('Air');
  $('rowAir').classList.toggle('off', !layerOn('Ducts'));
  $('rowAircool').classList.toggle('off', !airOn || layerOn('Airvent'));
  $('rowAirvent').classList.toggle('off', !airOn);
  if (airOn && !airTold) { airTold = true; toast('Air mixing: dots follow the simulated air at 2x speed. Grey is 70 F, blue cooler, red warmer (full colour 6 F off). Each room is simulated on its own with its doors shut. Turn a ceiling fan on to see that room with its fan running.', 7000); }
  if (airOn || airflow.loaded) airflow.set(airOn, layerOn('Airvent') ? 'vent' : layerOn('Aircool') ? 'cool' : 'heat').catch((e) => { console.error(e); toast('The air mixing data could not be loaded.'); });
  syncGroups(); syncPresets();
  syncBatches();
  shadowDirty = true;
  lights.bakeShadows();          // the room lights' shadow maps follow the layers too (a hidden table casts no shadow)
}
// Breakers switched off in the breaker panel (owner, 12/22/2026): their cables, boxes and tags are not drawn, in Electric or its x-ray
function hideDead() {
  const xr = layerOn('Wxray') && wireX.wiring;
  for (const o of equip.layers.wiring.children) if (o.userData.cable) show(o, !xr && !breakers.dead(o.userData.circuit));
  if (xr) for (const o of wireX.wiring.children) show(o, !breakers.dead(o.userData.circuit));
}
for (const k of LAYERS) $('l' + k).onchange = applyToggles;
for (const [, layer, x] of WIRE_LAYERS) $('l' + x).onchange = () => { if (layerOn(x)) $('l' + layer).checked = true; applyToggles(); };     // an x-ray draws its layer, so it brings it on
// Wiring is the parent of Electric (outlets and switches, power cables) and Ethernet (jacks, Cat6 cables), like Walls below:
// the devices belong with the cables that feed them (owner, 12/22/2026). The x-rays are ways to look, so a parent leaves them be.
const WIRE_GROUPS = { Wires: ['Electrical', 'Wiring', 'Lowvolt', 'Ethernet'], Electric: ['Electrical', 'Wiring'], Network: ['Lowvolt', 'Ethernet'] };
function syncWires() {
  for (const [p, kids] of Object.entries(WIRE_GROUPS)) {
    const on = kids.filter(layerOn).length;
    $('l' + p).checked = on === kids.length; $('l' + p).indeterminate = on > 0 && on < kids.length;
  }
}
for (const [p, kids] of Object.entries(WIRE_GROUPS)) $('l' + p).onchange = () => { for (const k of kids) $('l' + k).checked = $('l' + p).checked; applyToggles(); };
// Walls is the parent of Framing, Drywall and SIP panels: it turns all three on or off, and shows a dash when they differ.
const roofCache = new WeakMap();
function underRoof(o) {
  if (!roofCache.has(o)) { const rs = new Set(roofNodes); let u = false; for (let p = o; p; p = p.parent) if (rs.has(p)) { u = true; break; } roofCache.set(o, u); }
  return roofCache.get(o);
}
const WALL_PARTS = ['Framing', 'Drywall', 'Extwalls'];
function syncWalls() {
  const on = WALL_PARTS.filter((k) => layerOn(k)).length;
  $('lWalls').checked = on === WALL_PARTS.length; $('lWalls').indeterminate = on > 0 && on < WALL_PARTS.length;
}
$('lWalls').onchange = () => { for (const k of WALL_PARTS) $('l' + k).checked = $('lWalls').checked; applyToggles(); };

// A row with .sub rows after it (.sub2 one level deeper) is a group: Walls, Wiring, Ducts and the ones inside them.
// Groups start shut, with an arrow to open them (owner, 12/22/2026). A new .sub row in index.html joins its group by
// itself. A dot on a shut group's arrow means a switch inside it is not at its default.
const layerGroups = [];
{
  const depth = (r) => r.classList.contains('sub2') ? 2 : r.classList.contains('sub') ? 1 : 0;
  const nest = (rows) => {
    for (let i = 0; i < rows.length;) {
      const head = rows[i], kids = [];
      for (i++; i < rows.length && depth(rows[i]) > depth(head); i++) kids.push(rows[i]);
      if (!kids.length) continue;
      const name = head.querySelector('span').textContent;
      const group = document.createElement('div'), row = document.createElement('div'), box = document.createElement('div'), btn = document.createElement('button');
      group.className = 'lgroup'; row.className = 'lrow'; box.className = 'lkids'; btn.className = 'lexp';
      box.id = head.id + 'Kids'; btn.type = 'button'; btn.setAttribute('aria-controls', box.id);
      btn.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5"/></svg>';
      head.before(group); row.append(head, btn); box.append(...kids); group.append(row, box);
      const g = { name, group, box, btn, open: false, keys: kids.map((r) => r.querySelector('input').id.slice(1)).filter((k) => k in LAYER_DEFAULT) };
      btn.onclick = () => { g.open = !g.open; syncGroups(); };
      layerGroups.push(g);
      nest(kids);
    }
  };
  nest([...document.querySelectorAll('#layers .layer')]);
  syncGroups();
}
function syncGroups() {
  for (const g of layerGroups) {
    const changed = !g.open && g.keys.some((k) => layerOn(k) !== LAYER_DEFAULT[k]);
    const label = `${g.open ? 'Hide' : 'Show'} the options under ${g.name}${changed ? ' (some are changed)' : ''}`;
    g.box.hidden = !g.open; g.group.classList.toggle('open', g.open);
    g.btn.setAttribute('aria-expanded', g.open); g.btn.classList.toggle('changed', changed);
    g.btn.title = label; g.btn.setAttribute('aria-label', label);
  }
}

let xray = false, wxray = false;


// ---------------------------------------------------------------- modals: rooms, equipment, controls
// The room picker and the equipment finder draw the floor plan from house.json (rooms, outline) in plan feet.
const svgNS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs = {}, parent) => { const e = document.createElementNS(svgNS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (parent) parent.append(e); return e; };
function planRooms() {
  return houseMeta.rooms || [];
}
// What people call the rooms (owner, 11/30/2026: by place or use, never by number). The model keeps its own names:
// room links (?room=bedroom-1), the lights and the equipment records all use those.
const ROOM_LABELS = { 'Bedroom 1': 'Master bedroom', 'Bedroom 2': 'North bedroom', 'Bedroom 3': 'West bedroom', 'Bedroom 4 / study': 'Study', 'Bath 1': 'Master bath',
  'Bath 2': 'Hall bath', 'Powder': 'Guest bath', 'Closet 1': 'Master closet', 'Closet 2': 'North bedroom closet', 'Closet 3': 'West bedroom closet', 'Hall 1': 'Hall',
  'Hall 2': 'Bedroom hall', 'Linen': 'Linen closet', 'Living': 'Living room', 'Entry / family': 'Entry and family', 'Bath 1 shower': 'Master shower', 'Bath 1 toilet': 'Master bath' };
const PLAN_SHORT = { 'Closet 2': 'Closet', 'Closet 3': 'Closet', 'Linen': 'Linen' };
const roomLabel = (name) => ROOM_LABELS[name] || name;
// Where the camera is, in words: a room, the attic, outside. Overhead has no room.
function whereNow() {
  if (mode === 'orbit') return { label: 'Overhead', room: null };
  const x = camera.position.x / F, y = camera.position.z / F, z = (camera.position.y - eyeH) / F;
  const inside = (r) => x >= r[0] && x <= r[2] && y >= r[1] && y <= r[3];
  const up = z > 7;
  const R = planRooms().find((r) => inside(r.rect) && ((r.floor || 0) > 7) === up);
  if (R) return { label: roomLabel(R.name), room: R };
  const o = houseMeta.outline;
  if (up && o && inside(o.house)) return { label: 'Attic', room: null };
  const low = planRooms().find((r) => inside(r.rect) && !r.upper);      // between rooms: a doorway
  if (low && !up) return { label: roomLabel(low.name), room: low };
  return { label: 'Outside', room: null };
}
let whereT = 0, whereWas = '';
function syncWhere(now) {
  if (now - whereT < 400) return;
  whereT = now;
  const w = whereNow().label;
  if (w !== whereWas) { whereWas = w; $('whereTxt').textContent = w; }
}
const HOUSE_RECT = () => (houseMeta.outline || { house: [0, 0, 43.0833, 52] }).house;
// The plan shows the house alone, so the rooms are big enough to pick and to read; the loft, garage, porch and the
// yard are buttons under it. Its north arrow sits in the left margin.
function planSvg() {
  const r = HOUSE_RECT(), x0 = r[0] - 3.4, x1 = r[2] + 1.2, y0 = -1.2, y1 = r[3] + 1.2;
  const svg = el('svg', { viewBox: `${x0} ${y0} ${x1 - x0} ${y1 - y0}`, class: 'plan', role: 'img' });
  el('rect', { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], class: 'out' }, svg);
  const n = el('g', { transform: `translate(${x0 + 1.5} ${y0 + 2.6})` }, svg);           // north arrow
  el('path', { d: 'M0 1.6 L0 -1.6 M-0.8 -0.6 L0 -1.6 L0.8 -0.6', class: 'north' }, n);
  const t = el('text', { x: 0, y: 2.6, class: 'small' }, n); t.textContent = 'N';
  return svg;
}
function addRoomShapes(svg, onPick) {
  const here = whereNow().room, hx = HOUSE_RECT()[2], rects = new Map();
  for (const R of planRooms()) {
    if (R.upper || R.rect[0] >= hx) continue;
    const [a, b, c, d] = R.rect;
    const g = el('g', {}, svg);
    const r = el('rect', { x: a, y: b, width: c - a, height: d - b, class: 'rm' + (R === here ? ' here' : ''), tabindex: 0, 'aria-label': roomLabel(R.name) }, g);
    const tl = el('title', {}, r); tl.textContent = roomLabel(R.name);
    r.onclick = () => onPick(R); r.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') onPick(R); };
    rects.set(R, r);
    const small = (c - a) < 7 || (d - b) < 5;
    // a name too long for its room breaks into two lines
    const label = PLAN_SHORT[R.name] || roomLabel(R.name), fs = small ? 1.25 : 1.7, words = label.split(' ');
    let lines = [label];
    if (label.length * fs * 0.56 > (c - a) - 0.5 && words.length > 1) {
      let cut = 1, best = 1e9;
      for (let i = 1; i < words.length; i++) { const w = Math.max(words.slice(0, i).join(' ').length, words.slice(i).join(' ').length); if (w < best) { best = w; cut = i; } }
      lines = [words.slice(0, cut).join(' '), words.slice(cut).join(' ')];
    }
    const tx = el('text', { x: (a + c) / 2, y: (b + d) / 2 - (lines.length - 1) * fs * 0.6, class: small ? 'small' : '' }, g);
    if (lines.length === 1) tx.textContent = label;
    else lines.forEach((t, i) => { const ts = el('tspan', { x: (a + c) / 2, dy: i ? fs * 1.2 : 0 }, tx); ts.textContent = t; });
  }
  return rects;
}
// Rooms: the plan, with the places off it as buttons underneath. A room opens the way you are moving: walking in, or
// looked down on from overhead. On a phone it is a sheet that closes on a pick. On a wide screen it is the Rooms panel
// and it stays up, with a marker where you stand that turns as you do (syncPlan).
let planLive = null;
function buildRooms(body, done) {
  body.textContent = '';
  const how = () => (mode === 'walk' ? 'walk' : 'above');
  const pick = (R) => { done(); goRoom(R, how()); };
  const svg = planSvg(), rects = addRoomShapes(svg, pick);
  const me = el('g', { class: 'me', visibility: 'hidden' }, svg);
  el('path', { d: 'M0 -3.1 L1.5 -1 L-1.5 -1 Z' }, me); el('circle', { r: 1 }, me);
  const row = document.createElement('div'); row.className = 'row places';
  const hx = HOUSE_RECT()[2], here = whereNow().room, places = new Map();
  for (const R of planRooms().filter((r) => r.rect[0] >= hx || r.upper)) { const b = document.createElement('button'); b.textContent = roomLabel(R.name); b.setAttribute('aria-current', R === here); b.onclick = () => pick(R); row.append(b); places.set(R, b); }
  const out = document.createElement('button'); out.textContent = 'Outside';
  out.onclick = () => { done(); linkRoom(null); if (how() === 'walk') jump('Outside_SW'); else { if (mode !== 'orbit') setMode('orbit'); orbitHome(); } };
  row.append(out);
  body.append(svg, row);
  return { rects, places, me, here, at: null };
}
const facing = new THREE.Vector3();
function syncPlan() {
  const L = planLive;
  if (!L || sheet !== 'rooms') return;
  const room = whereNow().room;
  if (room !== L.here) {
    L.here = room;
    for (const [R, r] of L.rects) r.classList.toggle('here', R === room);
    for (const [R, b] of L.places) b.setAttribute('aria-current', R === room);
  }
  const x = camera.position.x / F, y = camera.position.z / F, o = HOUSE_RECT();
  const on = mode === 'walk' && (camera.position.y - eyeH) / F < 7 && x > o[0] - 2.5 && x < o[2] + 1 && y > o[1] - 1 && y < o[3] + 1;
  camera.getWorldDirection(facing);
  const at = on ? `translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${Math.round(THREE.MathUtils.radToDeg(Math.atan2(facing.x, -facing.z)) / 3) * 3})` : '';
  if (at === L.at) return;
  L.at = at;
  if (at) L.me.setAttribute('transform', at);
  L.me.setAttribute('visibility', at ? 'visible' : 'hidden');
}
let modalKind = null;
function openModal(kind) {
  modalKind = kind;
  if (look.isLocked) look.unlock();
  const body = $('modalBody'), tools = $('modalTools');
  body.textContent = ''; tools.textContent = '';
  if (kind === 'rooms') {
    $('modalTitle').textContent = 'Rooms';
    buildRooms(body, closeModal);
  } else if (kind === 'bom') {
    $('modalTitle').textContent = 'HVAC bill of materials';
    body.innerHTML = '<p class="note">Loading</p>';
    loadBom().then((B) => { if (modalKind === 'bom') renderBom(B, body, tools); })
      .catch(() => { body.innerHTML = '<p class="note">The bill of materials could not be loaded.</p>'; });
  } else if (kind === 'controls') {
    const K = (k) => k.split(' ').map((x) => `<kbd>${x}</kbd>`).join(' ');
    const sect = (title, rows) => `<div><h3>${title}</h3><table>${rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('')}</table></div>`;
    const phone = sect('Getting around', [['Left thumb circle', 'Walk'], ['Drag', 'Look around. In Overhead, turn the house'], ['Pinch', 'Zoom, in Overhead'], ['Two finger drag', 'Slide the view, in Overhead'],
      ['Tap', 'Open or close a door or a drawer, switch a light or a fan'], ['Press and hold', 'Read about what is under your finger. Tap elsewhere to put the card away']])
      + sect('The buttons', [['Room name, top left', 'Where you are. Tap it to go to another room'], ['Walk and Overhead', 'Walk through the house, or look down on it from outside'],
      ['Rooms', 'Pick a room on the floor plan'], ['Show', 'Day or night, lights, and what the model shows: furniture, wiring, ducts, framing. Cut the house open at a floor'],
      ['Find', 'Search for a room, an appliance or a piece of equipment'], ['More, Measure', 'Tape measure: tap two points to read the distance between them'],
      ['More, Photo', 'A lifelike still of the view, to save'], ['More, Share', 'A link that opens this exact view'], ['More, Fly', 'Float through walls and up into the attic. Land puts you back on the floor']]);
    const buttons = sect('The buttons', [['Room name, top left', 'Where you are. Click it for the floor plan'], ['Walk, Fly, Overhead', 'Walk through the house, float through it, or look down on it from outside'],
      ['Rooms', 'The floor plan, with a marker where you stand. Pick a room to go there'], ['Show', 'Day or night, the lights, one click views (furnished, framing, wiring, network, ducts), where the house is cut open, and every layer'],
      ['Find', 'Search the rooms, appliances and equipment, or browse them by kind. The panel stays up, so you can step through a list'],
      ['Measure', 'Click two points, each snaps to the nearest corner, and read the distance in feet and inches'], ['Photo', 'A lifelike still of the view. It gets cleaner the longer it runs, and Save PNG keeps it'],
      ['Share', 'Copies a link that opens this exact view'], ['More', 'The breaker panel, the HVAC parts list, this page, Start over, and picture quality']]);
    const desk = sect('Walk (how the page opens)', [['Click the view', 'Look around with the mouse. ' + K('Esc') + ' frees it'], [K('W A S D'), 'Move. Hold ' + K('Shift') + ' to go faster'],
      [K('E') + ' or click', 'Open or close a door or a drawer, switch a light or a fan, lower or raise a shade, or read about what is under the dot'], [K('C'), 'Crouch. You also duck under low roofs on your own']])
      + sect('Fly', [[K('N'), 'Fly, or land. Flying goes through walls and floors, and up into the attic'], [K('W A S D'), 'Fly the way you look. ' + K('Shift') + ' is faster'], [K('Space') + ' ' + K('C'), 'Up and down']])
      + sect('Overhead', [['Drag', 'Turn around the house'], ['Right drag', 'Slide the view'], ['Scroll', 'Zoom'], [K('W A S D'), 'Slide the point you turn around. ' + K('Space') + ' and ' + K('Shift') + ' raise and lower it'],
        ['Click', 'Open a door, or read about what you click. Press and hold to read about a door instead of opening it']])
      + sect('Keys anywhere', [[K('R'), 'Rooms'], [K('L'), 'Show, with the layers'], [K('/'), 'Find. ' + K('↑') + ' ' + K('↓') + ' and ' + K('Enter') + ' pick from the list'], [K('1') + ' to ' + K('6'), 'The views under Show: Finished, Furnished, Framing, Wiring, Network, Ducts'],
        [K('T'), 'Day or night'], [K('O'), 'Overhead, and back to walking'], [K('M'), 'Tape measure. ' + K('Esc') + ' clears it, ' + K('M') + ' again puts it away'], [K('P'), 'Photo'], [K('H'), 'This page'], [K('Esc'), 'Close what is open']]);
    $('modalTitle').textContent = 'Help';
    if (touch) body.innerHTML = `<div class="keys">${compact ? phone : phone.replace('More, Measure', 'Measure').replace('More, Photo', 'Photo').replace('More, Share', 'Share').replace('More, Fly', 'Fly')}</div><p class="note">Slow? Set Picture quality to Medium or Low under More. It is remembered on this device.</p>`;
    else body.innerHTML = `<div class="keys">${desk}${compact ? phone : buttons}</div><p class="note">Slow? Set Picture quality to Medium or Low under More. It is remembered on this device.</p>`;
  }
  $('modal').hidden = false; $('modal').querySelector('.sheet').scrollTop = 0;
  if (!compact) $('modalClose').focus();
  syncTabs();
}
// ---------------------------------------------------------------- bill of materials (models/bom.json, written by model/make_bom.py)
let bomCache = null;
async function loadBom() {
  if (!bomCache) { const r = await fetch('models/bom.json', { cache: 'no-cache' }); if (!r.ok) throw new Error('bom'); bomCache = await r.json(); }
  return bomCache;
}
function renderBom(B, body, tools) {
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let show = 'all';
  const FILTERS = [['all', 'Everything'], ['order', 'In the order'], ['separate', 'Buy separately']];
  for (const [k, label] of FILTERS) {
    const b = document.createElement('button'); b.textContent = label; b.setAttribute('aria-pressed', k === show);
    b.onclick = () => { show = k; for (const x of tools.querySelectorAll('[aria-pressed]')) x.setAttribute('aria-pressed', x === b); draw(); };
    tools.append(b);
  }
  const dl = document.createElement('button'); dl.textContent = 'Download CSV'; dl.title = 'The whole list as a spreadsheet';
  dl.onclick = () => {
    const q = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const lines = [['Section', 'Buy from', 'Item', 'Spec', 'Qty', 'Unit', 'Where', 'Price', 'Status', 'Notes'].map(q).join(',')];
    for (const s of B.sections) for (const r of s.rows) lines.push([s.title, s.buy, r.item, r.spec, r.qty, r.unit, r.where, r.price, r.status, r.note].map(q).join(','));
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([lines.join('\n') + '\n'], { type: 'text/csv' }));
    a.download = 'hvac-bom.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  tools.append(dl);
  const draw = () => {
    const secs = B.sections.filter((s) => show === 'all' || (show === 'order') === (s.id === 'order'));
    const rule = `<p class="rule">${esc(B.meta.truss_rule)}${(B.meta.over_limit || []).map((t) => `<br><span class="sub">${esc(t)}</span>`).join('')}</p>`;
    const sec = (s) => `<details open><summary><span>${esc(s.title)}</span><span class="ct">${s.rows.length} lines</span><span class="tag">${esc(s.buy)}</span></summary>
      <p>${esc(s.note)}</p><div class="tw"><table><thead><tr><th>Item</th><th>Qty</th><th>Where and notes</th></tr></thead><tbody>${
      s.rows.map((r) => `<tr><td>${esc(r.item)}${r.spec ? `<div class="sub">${esc(r.spec)}</div>` : ''}</td><td class="q">${esc(r.qty)} ${esc(r.unit)}</td><td>${
        r.status && r.status !== 'On the quote' ? `<span class="ask">${esc(r.status)}.</span> ` : ''}${[r.price, r.where, r.note].filter(Boolean).map(esc).join('. ')}</td></tr>`).join('')
    }</tbody></table></div></details>`;
    const runs = show === 'order' ? '' : `<details><summary><span>Every duct run in the model</span><span class="ct">${B.runs.length} runs</span></summary><div class="tw"><table><thead><tr><th>Run</th><th>Size</th><th>Length</th><th>Truss crossings</th></tr></thead><tbody>${
      B.runs.map((r) => `<tr><td>${esc(r.name)}<div class="sub">${esc(r.system)}${r.flex ? ', flex' : ''}${r.cfm ? `, ${r.cfm} CFM` : ''}${r.stacks ? `, ${r.stacks} wall stack${r.stacks > 1 ? 's' : ''}` : ''}</div></td><td>${esc(r.size)}</td><td class="q">${r.ft.toFixed(1)} ft</td><td class="q">${r.crosses || ''}</td></tr>`).join('')
    }</tbody></table></div></details>`;
    body.innerHTML = `<div class="bom">${rule}${secs.map(sec).join('')}${runs}<p class="note">Counted from the ducts in this model by model/make_bom.py, so it changes when the design does. Quantities include about 10 percent extra.</p></div>`;
  };
  draw();
}
function closeModal() { $('modal').hidden = true; modalKind = null; syncTabs(); }
$('modalClose').onclick = closeModal;
$('modal').addEventListener('click', (e) => { if (e.target === $('modal')) closeModal(); });
// Rooms is a sheet on a phone (its tab shuts it again) and a panel beside the rail on a wide screen
function openRooms(toggle) {
  if (!compact) { openSheet(toggle && sheet === 'rooms' ? null : 'rooms'); return; }
  const again = toggle && modalKind === 'rooms';
  openSheet(null); closeModal(); if (!again) openModal('rooms');
}
for (const b of document.querySelectorAll('[data-act="rooms"]')) b.onclick = () => openRooms(!compact || !!b.closest('#bar'));
for (const k of ['controls', 'bom']) for (const b of document.querySelectorAll(`[data-act="${k}"]`)) b.onclick = () => { tidy(); closeModal(); openModal(k); };

// ---------------------------------------------------------------- two layouts, one set of tabs
// Compact is a phone, or a tablet or phone on its side: a tab bar along the bottom, and the tabs open sheets above it,
// one thing at a time. Wide is everything else: the same tabs as a rail down the left, and a tab opens its panel beside
// the rail. That panel stays until it is closed (and is remembered on this device), so the layers, the plan or a list
// of outlets can stay up while you look around.
const compactMQ = matchMedia('(max-width: 700px), (pointer: coarse) and (max-height: 520px)');
let compact = false, sheet = null;
const SHEETS = { rooms: 'Rooms', show: 'Show', find: 'Find', more: 'More' };
const tidy = () => { if (compact) openSheet(null); };        // a phone puts its sheet away when something else takes the screen; a wide screen keeps its panel
const pref = (k) => { try { return localStorage.getItem(k); } catch (err) { return null; } };
const setPref = (k, v) => { try { localStorage.setItem(k, v); } catch (err) { /* private window */ } };
function openSheet(name, remember = true) {
  sheet = name && SHEETS[name] && !(compact && name === 'rooms') ? name : null;
  $('panel').dataset.sheet = sheet || '';
  document.body.classList.toggle('docked', !!sheet && !compact);
  if (sheet && compact) { if (breakers) breakers.close(); hideInfo(); if (modalKind) closeModal(); }
  if (sheet) { $('sheetTitle').textContent = SHEETS[sheet]; $('panel').scrollTop = 0; hideCoach(); }
  if (sheet === 'rooms') planLive = buildRooms($('roomsSec'), () => {});
  if (sheet === 'find') { renderFind(); if (!touch) { $('q').focus(); $('q').select(); } }
  if (sheet !== 'find' && document.activeElement === $('q')) $('q').blur();
  if (remember && !compact) setPref('panel', sheet || '');
  syncTabs();
}
function syncTabs() {
  for (const b of document.querySelectorAll('#bar [data-sheet]')) b.setAttribute('aria-pressed', b.dataset.sheet === sheet);
  for (const b of document.querySelectorAll('#bar [data-act="rooms"]')) b.setAttribute('aria-pressed', modalKind === 'rooms' || sheet === 'rooms');
}
function setCompact() {
  compact = compactMQ.matches;
  document.body.classList.toggle('compact', compact); document.body.classList.toggle('wide', !compact);
  $('layers').open = true;
  const open = !compact && pref('layersShut') !== '1';          // every layer: shut on a phone until asked for, open on a wide screen unless you shut it
  $('fine').classList.toggle('open', open); $('fineBtn').setAttribute('aria-expanded', open);
  openSheet(null, false);
  syncModes();
}
// the panel that was up last time comes back once the house is in (not Find: it would take the keyboard)
function restorePanel() { const was = pref('panel'); if (!compact && was && was !== 'find') openSheet(was, false); }
compactMQ.addEventListener('change', () => { setCompact(); restorePanel(); });
for (const b of document.querySelectorAll('#bar [data-sheet]')) b.onclick = () => openSheet(sheet === b.dataset.sheet ? null : b.dataset.sheet);
$('sheetClose').onclick = () => openSheet(null);
setCompact();


// ---------------------------------------------------------------- phone: one tap views (Show) and search (Find)
// Most visitors want one of a few pictures of the house, not fifteen switches (owner, 12/26/2026: keep the choices that
// are useful). A view is the default layers with a few changed. The full list stays under All layers, and a view lights
// up whenever the layers match it, however they got there.
const PRESETS = [
  { id: 'finished', name: 'Finished', set: {}, icon: '<path d="M1.5 8.5 8 2.5l6.5 6"/><path d="M4 7.5V13h8V7.5"/>' },
  { id: 'furnished', name: 'Furnished', set: { Furniture: true }, say: 'Furniture, the cars and the attic storage', icon: '<path d="M2.5 7V12M13.5 7V12M2.5 9.5h11M4 9.5V5.5h8v4"/>' },
  { id: 'framing', name: 'Framing', set: { Drywall: false }, say: 'Drywall off: the studs, plates and headers as built', icon: '<path d="M2 3h12M2 14h12M3 3v11M13 3v11M8 3v11M3 6h10"/>' },
  { id: 'wiring', name: 'Wiring', set: { Wiring: true, Wxray: true }, say: 'Planned circuits, each in its own colour, seen through the walls', icon: '<path d="M9 1.5 4 9h3.5L6.5 14.5 12 7H8.5z"/>' },
  { id: 'network', name: 'Network', set: { Ethernet: true, Exray: true }, say: 'Planned network cables and devices, seen through the walls', icon: '<path d="M2 6.5c3.5-3.3 8.5-3.3 12 0M4.2 9c2.2-2 5.4-2 7.6 0"/><circle cx="8" cy="11.8" r="1"/>' },
  { id: 'ducts', name: 'Ducts', set: { Xray: true }, say: 'Supply in blue, return in red, fresh air in green, exhaust in purple, seen through everything', icon: '<path d="M1.5 6h9v4h-9z"/><path d="M10.5 8H15M12.8 5.8 15 8l-2.2 2.2"/>' },
];
const presetOn = (P) => LAYERS_ALL().every((k) => $('l' + k).checked === (k in P.set ? P.set[k] : LAYER_DEFAULT[k]));
function setPreset(P) {
  for (const k of LAYERS_ALL()) $('l' + k).checked = k in P.set ? P.set[k] : LAYER_DEFAULT[k];
  applyToggles();
  if (P.say) toast(P.say, 3600);
}
function syncPresets() {
  let any = false;
  for (const b of $('presets').children) { const on = presetOn(b.P); any ||= on; b.setAttribute('aria-pressed', on); }
  $('fineCt').textContent = any ? '' : 'changed';
  syncState();
}
// Wide screens: a chip beside the room name says what the view shows whenever it is not the finished, whole house
// (a view, changed layers, a cut), since the Show panel may be shut and a number key may have set it. Its x goes back.
let sliceSay = '';
function syncState() {
  const P = PRESETS.find(presetOn), view = !P ? 'Layers changed' : P.id === 'finished' ? '' : P.name;
  const say = [view, sliceSay].filter(Boolean).join(' · ');
  $('state').hidden = !say; $('stateTxt').textContent = say;
}
$('stateTxt').onclick = () => openSheet('show');
$('stateX').onclick = () => { for (const k of LAYERS_ALL()) $('l' + k).checked = LAYER_DEFAULT[k]; applyToggles(); setSlice(SLICE_MAX); };
for (const [i, P] of PRESETS.entries()) {
  const b = document.createElement('button'); b.P = P; b.dataset.key = i + 1; b.title = `${P.say || 'The house as it will be lived in, empty'} (${i + 1})`;
  b.innerHTML = `<svg class="ic" viewBox="0 0 16 16" aria-hidden="true">${P.icon}</svg><span>${P.name}</span>`;
  b.onclick = () => setPreset(P);
  $('presets').append(b);
}
$('fineBtn').onclick = () => {
  const on = $('fine').classList.toggle('open'); $('fineBtn').setAttribute('aria-expanded', on);
  if (compact) { if (on) $('fineBtn').scrollIntoView({ block: 'start', behavior: 'smooth' }); } else setPref('layersShut', on ? '0' : '1');
};

// Find: one box over the rooms, everything with an info card, and the tools. With nothing typed it lists the kinds of
// thing in the house, the everyday ones first. Picking a thing turns its layer on if it was off, goes to it and opens its card.
const FIND_FIRST = ['Kitchen appliance', 'Laundry appliance', 'HVAC', 'Hot water', 'Ventilation', 'Well water', 'Plumbing fixture', 'Plumbing', 'Geothermal', 'Ceiling fan',
  'Lighting', 'Window shade', 'Electrical', 'Electric service', 'EV charger', 'Network', 'Ethernet (planned)', 'Low voltage'];
const ITEM_LAYER = { appliances: 'Appliances', mechanical: 'Mechanical', fans: 'Fans', lighting: 'Lighting', electrical: 'Electrical', lowvolt: 'Lowvolt', ethernet: 'Ethernet',
  storage: 'Furniture', vehicles: 'Furniture', plantings: 'Trees', ducts: 'Ducts' };
let findList = null;
const findOpen = new Set();
function pickItem(it) {
  tidy();
  const L = ITEM_LAYER[it.layer];
  if (L && !layerOn(L)) { $('l' + L).checked = true; applyToggles(); }
  showInfo(it); goTo(it);
}
function findEntries() {
  if (findList) return findList;
  const list = [], press = (sel) => () => { tidy(); const b = document.querySelector(sel); if (b) b.click(); };
  for (const R of planRooms()) list.push({ name: roomLabel(R.name), sub: 'Room', hay: `${roomLabel(R.name)} ${R.name} room`, go: () => { tidy(); goRoom(R, mode === 'walk' ? 'walk' : 'above'); } });
  for (const [name, words, sel] of [['Measure', 'tape distance size ruler', '.tiles [data-act="measure"]'], ['Photo', 'picture render still camera', '.tiles [data-act="photo"]'],
    ['Share this view', 'link send copy', '.tiles [data-act="share"]'], ['Breaker panel', 'breakers circuits electric panel', '.tiles [data-act="breakers"]'],
    ['HVAC parts list', 'bill of materials bom ducts order', '.tiles [data-act="bom"]'], ['Help', 'controls gestures how', '.tiles [data-act="controls"]'],
    ['Fly', 'no clip noclip attic through walls', '.tiles [data-act="fly"]'], ['Night', 'dark evening lights', '[data-time="night"]'], ['Day', 'sun daylight', '[data-time="day"]'],
    ['Speed test', 'benchmark fps slow', '.psec [data-act="bench"]']]) list.push({ name, sub: 'Tool', hay: `${name} ${words}`, go: press(sel) });
  for (const P of PRESETS) list.push({ name: `${P.name} view`, sub: 'Show', hay: `${P.name} view show layer ${P.say || ''}`, go: () => { tidy(); setPreset(P); } });
  if (!equip) return list;          // the equipment is still loading: rooms and tools for now, the rest next time
  for (const it of Object.values(equip.byId)) {
    if (!it.name || it.type) continue;
    const room = it.room ? roomLabel(it.room) : '';
    list.push({ name: it.name, cat: it.category || 'Other', sub: [it.category, room].filter(Boolean).join(', '), hay: `${it.name} ${it.category || ''} ${it.room || ''} ${room} ${(it.info && it.info.model) || ''}`, go: () => pickItem(it) });
  }
  for (const e of list) e.hay = e.hay.toLowerCase();
  return findList = list;
}
// On a keyboard the list has a lit row: the arrows move it and Enter picks it. Typing lights the best match, so a
// name and Enter is enough. A picked row stays lit, which keeps your place while you step through a list.
let findAt = -1;
function findMark(scroll) {
  const rows = $('found').querySelectorAll('button');
  findAt = Math.min(findAt, rows.length - 1);
  rows.forEach((r, i) => r.classList.toggle('act', i === findAt));
  if (scroll && rows[findAt]) rows[findAt].scrollIntoView({ block: 'nearest' });
}
function renderFind() {
  drawFind(); findMark(false);
}
function drawFind() {
  const box = $('found'), words = $('q').value.toLowerCase().split(/\s+/).filter(Boolean), list = findEntries();
  box.textContent = '';
  const row = (e) => { const b = document.createElement('button'), n = document.createElement('b'), s = document.createElement('small'); n.textContent = e.name; s.textContent = e.sub; b.append(n, s); b.onclick = () => { $('q').blur(); e.go(); }; return b; };
  if (words.length) {
    const hits = list.filter((e) => words.every((w) => e.hay.toLowerCase().includes(w)));
    const rank = (e) => (e.name.toLowerCase().startsWith(words[0]) ? 0 : 2) + (e.cat ? 1 : 0);        // names that start with it, rooms and tools ahead of parts
    hits.sort((a, b) => rank(a) - rank(b));
    if (!hits.length) { const p = document.createElement('p'); p.className = 'none'; p.textContent = 'Nothing by that name. Try a room, an appliance, or a word like outlet, fan or water.'; box.append(p); return; }
    for (const e of hits.slice(0, 60)) box.append(row(e));
    return;
  }
  const cats = new Map();
  for (const e of list) if (e.cat) { if (!cats.has(e.cat)) cats.set(e.cat, []); cats.get(e.cat).push(e); }
  const order = [...cats.keys()].sort((a, b) => { const i = FIND_FIRST.indexOf(a), j = FIND_FIRST.indexOf(b); return (i < 0 ? 99 : i) - (j < 0 ? 99 : j) || a.localeCompare(b); });
  const h = document.createElement('h3'); h.textContent = 'In the house'; box.append(h);
  for (const c of order) {
    const items = cats.get(c), open = findOpen.has(c);
    const b = document.createElement('button'), n = document.createElement('b'), i = document.createElement('i');
    n.textContent = /(appliance|fixture|fan|shade|tree|shrub|charger|car|outlet)$/i.test(c) ? c + 's' : c; i.innerHTML = `${items.length}<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5"/></svg>`;
    b.append(n, i); b.setAttribute('aria-expanded', open);
    b.onclick = () => { if (open) findOpen.delete(c); else findOpen.add(c); const y = box.scrollTop; renderFind(); box.scrollTop = y; };
    box.append(b);
    if (open) { const k = document.createElement('div'); k.className = 'kids'; for (const e of items) k.append(row({ ...e, sub: e.sub.split(', ').slice(1).join(', ') })); box.append(k); }
  }
}
$('q').oninput = () => { findAt = $('q').value.trim() ? 0 : -1; renderFind(); $('found').scrollTop = 0; };
$('q').addEventListener('keydown', (e) => {
  const rows = $('found').querySelectorAll('button');
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); findAt = Math.max(0, Math.min(rows.length - 1, findAt + (e.key === 'ArrowDown' ? 1 : -1))); findMark(true); }
  else if (e.key === 'Enter' && !touch) { if (rows[findAt]) rows[findAt].click(); }
  else if (e.key === 'Escape') { e.preventDefault(); if ($('q').value) { $('q').value = ''; $('q').oninput(); } else if (compact) $('q').blur(); else openSheet(null); }
});
$('found').addEventListener('click', (e) => {         // before the row's own click, which may redraw the list
  const b = e.target.closest('button'); if (!b) return;
  findAt = [...$('found').querySelectorAll('button')].indexOf(b); findMark(false);
}, true);

// How the page opens, and where Reset view goes: walking, in the dining area (owner, 12/26/2026). The spot is by the
// sliding doors in the southeast corner, clear of the table and chairs when Belongings is on, facing the kitchen.
const HOME = { x: 30.3, y: 49, yaw: 74, pitch: -4 };       // plan feet; degrees, 0 north and 90 west
function goHome() {
  if (mode !== 'walk') { jumping = true; setMode('walk'); jumping = false; }
  if (noclip) setNoclip(false);
  eyeH = crouch ? CROUCH : EYE; vel.set(0, 0, 0); lastRoom = null;
  const at = plan(HOME.x, HOME.y); at.y = eyeH; at.y = groundAt(at, STEP) + eyeH;
  camera.position.copy(at);
  camera.quaternion.setFromEuler(new THREE.Euler(THREE.MathUtils.degToRad(HOME.pitch), THREE.MathUtils.degToRad(HOME.yaw), 0, 'YXZ'));
}
function orbitHome() {
  orbit.target.copy(plan(21.5, 26, 4)); camera.position.copy(plan(-60, 110, 70)); orbit.update();
}
// Walk into a room (a spawn inside it if there is one), or look down into it with the slice at that level.
function goRoom(R, how) {
  linkRoom(R, how);
  const [a, b, c, d] = R.rect, cx = (a + c) / 2, cy = (b + d) / 2, floor = R.floor || 0;
  if (how === 'walk') {
    const sp = Object.entries(houseSpawns).find(([, s2]) => s2.pos[0] >= a && s2.pos[0] <= c && s2.pos[1] >= b && s2.pos[1] <= d && Math.abs((s2.pos[2] - (houseMeta.eye_ft || 5.58)) - floor) < 1);
    if (sp && spawns[sp[0]]) { jump(sp[0]); return; }
    if (mode !== 'walk') { jumping = true; setMode('walk'); jumping = false; }
    const long = (c - a) >= (d - b);
    const from = long ? plan(a + (c - a) * 0.2, cy) : plan(cx, b + (d - b) * 0.2), to = long ? plan(c, cy) : plan(cx, d);
    eyeH = crouch ? CROUCH : EYE; vel.set(0, 0, 0); if (noclip) setNoclip(false);
    from.y = floor * F + eyeH; const feet = groundAt(from, STEP); from.y = feet + eyeH; to.y = from.y;
    camera.position.copy(from); camera.lookAt(to); lastRoom = null;
    return;
  }
  if (mode !== 'orbit') setMode('orbit');
  const lv = (levels || []).find((L) => R.upper ? /loft|attic/i.test(L.name) : /main/i.test(L.name));
  if (!R.outside && R.name !== 'Garage' && lv) setSlice(lv.cut_ft ?? SLICE_MAX); else setSlice(SLICE_MAX);
  const size = Math.max(c - a, d - b);
  orbit.target.copy(plan(cx, cy, floor + 2.5));
  camera.position.copy(plan(cx - size * 0.35, cy + size * 0.9 + 6, floor + size * 1.1 + 10));
  orbit.update();
}

// ---------------------------------------------------------------- height slice
// The slider cuts the house at any height. It catches at each level's detent, set just under that level's ceiling.
const SLICE_MAX = 23, SNAP = 0.35;
let levels = [{ name: 'Main floor', cut_ft: 8.85 }, { name: 'Loft and attic', cut_ft: 16 }, { name: 'Whole house', cut_ft: null }];
const ftIn = (ft) => { const tot = Math.round(ft * 12); return `${Math.floor(tot / 12)}' ${tot % 12}"`; };
function setSlice(ft, snapTo = true) {
  let v = Math.min(SLICE_MAX, Math.max(0.5, ft)), hit = null;
  for (const L of levels) { const c = L.cut_ft ?? SLICE_MAX; if (Math.abs(v - c) <= (snapTo ? SNAP : 0.001)) { v = c; hit = L; } }
  const whole = v >= SLICE_MAX - 0.001;
  upperPlane.constant = whole ? 1e6 : v * F;
  if (CAP.on.value !== (whole ? 0 : 1)) { CAP.on.value = whole ? 0 : 1; for (const m of cappedMats) m.needsUpdate = true; }
  if (sliced !== !whole) { sliced = !whole; applyToggles(); }
  $('slice').value = v;
  $('slicelbl').textContent = whole ? 'Whole house' : `${ftIn(v)}${hit ? ', ' + hit.name.toLowerCase() : ''}`;
  sliceSay = whole ? '' : hit ? `Cut: ${hit.name.toLowerCase()}` : `Cut at ${ftIn(v)}`; syncState();
  for (const b of document.querySelectorAll('.detents button')) b.setAttribute('aria-pressed', hit ? b.textContent === hit.name : false);
  shadowDirty = true;
}
function setupSlice() {
  if (equipData && equipData.levels) levels = equipData.levels;
  for (const d of document.querySelectorAll('.detents')) d.textContent = '';
  $('sliceticks').textContent = '';
  for (const L of levels) {
    const c = L.cut_ft ?? SLICE_MAX;
    for (const d of document.querySelectorAll('.detents')) { const b = document.createElement('button'); b.textContent = L.name; b.onclick = () => setSlice(c); d.append(b); }
    const o = document.createElement('option'); o.value = c; $('sliceticks').append(o);
  }
  $('slice').max = SLICE_MAX; $('slice').oninput = (e) => setSlice(parseFloat(e.target.value));
  setSlice(SLICE_MAX);
}
const cutY = () => upperPlane.constant;
// ---------------------------------------------------------------- tape measure (measure.js): M or the Measure button
// The ground's mesh corners sit on a 10 ft survey grid that means nothing on site, so the ground never snaps.
const measure = createMeasure({ scene, camera, renderer, pickables, cutY, F, touch,
  noSnap: (o) => /^(Terrain|Ground skirt)/i.test([].concat(o.material)[0]?.name || ''), onChange: (on) => {
  for (const b of document.querySelectorAll('[data-act="measure"]')) b.setAttribute('aria-pressed', on);
  document.body.classList.toggle('measuring', on);
  if (on) { hideInfo(); if (compact) openSheet(null); }
} });
for (const b of document.querySelectorAll('[data-act="measure"]')) b.onclick = () => measure.toggle();
// ---------------------------------------------------------------- photo (photo.js): P or the Photo button
// A path-traced still of this exact view. While it is open the frame loop hands every frame to it (see the loop).
const photo = createPhoto({ renderer, scene, camera, sun, sky: () => daySky, roomLights: () => lights.forPhoto(), draw, touch, toast, onClose: () => { shadowDirty = true; } });
window.__photo = photo;
for (const b of document.querySelectorAll('[data-act="photo"]')) b.onclick = () => { tidy(); photo.open(); };

// ---------------------------------------------------------------- equipment, ducts, info card
function addEquipment() {
  if (!equipData || equip) return;
  equip = buildEquipment(equipData);
  lights.build({ rooms: houseMeta.rooms, partitions: houseMeta.partitions, garageCeiling: houseMeta.breeze_ceiling, items: equipData.items, manifestLights: manifest.lights, lightsMoved: houseMeta.lights_moved, lightsRemoved: houseMeta.lights_removed, records: houseRecords });
  if (house) {           // the generated house has the raised deck and loft floor already; the overlays would z-fight it
    const extra = []; equip.root.traverse((o) => { if (o.userData.deckOverlay) extra.push(o); });
    for (const o of extra) o.removeFromParent();
  }
  equip.root.userData.still = true;
  scene.add(equip.root);
  // a ceiling fan's blades turn on E or a tap, and so does the rest of the fan (the ray usually meets the motor or light first)
  const spin = []; equip.root.traverse((o) => { if (o.userData.operable) spin.push(o); });
  for (const o of spin) { const op = makeOperable(o); operables.push(op); if (o.parent && o.parent.parent) o.parent.parent.userData._op = op; }
  lights.adoptEquipment(equip, { clip: [upperPlane] });   // per fixture glow materials, the globe pendants, fixtures and wall switches as switches (before batching)
  lights.setNight(night);
  for (const m of equipMaterials()) { m.clippingPlanes = [upperPlane]; m.clipShadows = true; }
  equip.root.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = !o.userData.duct; o.receiveShadow = true;
    // The generated house maps a hit's faceIndex to its record through triangle ranges. A plain BVH reorders the
    // triangles, so a click could land on another record's range (the bi-parting door read as a clerestory window).
    // 'indirect' keeps the triangle order.
    o.geometry.computeBoundsTree(o.userData.house ? { indirect: true } : undefined);
    pickables.push(o);
    if (!o.userData.pass) colliders.push(o);
  });
  if (concealData) equip.root.traverse((o) => { const m = o.isMesh && concealData.items[o.userData.equipId]; if (m) { o.userData.conceal = m; concealed.push(o); } });
  // Equipment stays where it was built, so its 6,000 parts keep the matrices they have now instead of rebuilding them
  // on every walk of the scene. Fan blades stay automatic; lids and shades set their own in applyOp, and anything added
  // later (cable x-rays) starts automatic as usual.
  equip.root.updateMatrixWorld(true);
  equip.root.traverse((o) => { o.matrixAutoUpdate = o.userData.operable === 'spin'; });
  batchDraw([equip.root]);
  breakers = createBreakers({ data: equipData, equip, box: $('breakers'),
    onChange: () => { if (layerOn('Wiring')) { hideDead(); syncBatches(); } },
    onOpen: () => { tidy(); hideInfo(); if (!layerOn('Wxray') || !layerOn('Wiring')) { $('lWiring').checked = $('lWxray').checked = true; applyToggles(); } },
    onDevice: (it) => { showInfo(it); goTo(it); } });
  for (const b of document.querySelectorAll('[data-act="breakers"]')) { b.hidden = !breakers.any; b.onclick = () => breakers.toggle(); }
  applyToggles();
  console.log(`equipment: ${Object.keys(equip.byId).length} things with info`);
}

let selBox = null;
function showInfo(it) {
  infoItem = it;
  $('infoBody').innerHTML = infoHTML(it);
  if (breakers) breakers.addTo($('infoBody'), it);      // which breaker feeds it
  if (compact) openSheet(null);         // one sheet at a time above the toolbar
  $('info').hidden = false; $('info').scrollTop = 0;
  if (selBox) { scene.remove(selBox); selBox = null; }
  const bb = it.box ? it.box.clone() : it.obj ? new THREE.Box3().setFromObject(it.obj) : null;
  if (bb && !bb.isEmpty() && !it.type && it.id !== 'floor_trusses' && !/^(roof|ceiling|slab)$/.test(it.kind || '')) {   // outline single things, not whole runs
    selBox = new THREE.Box3Helper(bb.expandByScalar(0.015), 0xffb000);
    selBox.material.depthTest = false; selBox.renderOrder = 20; scene.add(selBox);
  }
}
function hideInfo() { $('info').hidden = true; if (selBox) { scene.remove(selBox); selBox = null; } }
$('infoClose').onclick = hideInfo;
function goTo(it) {       // bring the thing into view
  const c = (it.box ? it.box.clone() : new THREE.Box3().setFromObject(it.obj)).getCenter(new THREE.Vector3());
  const a = THREE.MathUtils.degToRad(it.facing || 0), front = new THREE.Vector3(Math.sin(a), 0, -Math.cos(a));
  if (mode === 'orbit') {
    orbit.target.copy(c); camera.position.copy(c).addScaledVector(front, 3.2).add(new THREE.Vector3(0, 2.2, 0)); orbit.update();
  } else {
    const high = c.y > 2.6;
    if (high && !noclip) setNoclip(true);                           // attic equipment: float up to it
    else if (!high && noclip) setNoclip(false);                     // and back on your feet for the next thing downstairs
    const want = (high ? 2.2 : 1.7) * (camera.aspect < 1 ? 1.45 : 1);   // a phone held upright sees a narrow slice: stand further back
    // Stand in front of it, but on this side of the first wall or roof: in a small room (the utility room, the attic) the
    // usual distance lands next door or outside. If its front is boxed in, look from whichever side has the most room.
    const eyeY = high ? c.y + 0.5 : EYE;
    const bb = it.box ? it.box.clone() : new THREE.Box3().setFromObject(it.obj), half = bb.getSize(new THREE.Vector3()).multiplyScalar(0.5);
    const room = (d) => {
      const r0 = Math.abs(d.x) * half.x + Math.abs(d.z) * half.z + 0.05;
      side.set(new THREE.Vector3(c.x, eyeY, c.z).addScaledVector(d, r0), d); side.far = want;
      const h = side.intersectObjects(colliders, false)[0];
      return r0 + Math.min(want - r0, (h ? h.distance : want) - 0.3);
    };
    let dir = front, dist = room(front);
    if (dist < want * 0.75) for (const q of [1, -1, 2, -2, 3, -3, 4].map((k) => k * Math.PI / 4)) {
      const d = front.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), q), r = room(d);
      if (r > dist + 0.3) { dist = r; dir = d; }
    }
    dist = Math.max(dist, 0.5);
    camera.position.copy(c).addScaledVector(dir, dist); camera.position.y = eyeY;
    camera.lookAt(c); vel.set(0, 0, 0);
  }
}

if (!QUALITY[quality].shadows) renderer.shadowMap.enabled = false;
function setQuality(q) {
  if (!QUALITY[q] || q === quality) return;
  try { localStorage.setItem('quality', q); } catch (err) { /* private window: this visit only */ }
  const Q = QUALITY[q];
  if (/[?&]lite\b/.test(location.search)) {   // a picked level outlasts ?lite: drop it so a reload or a shared link keeps the pick
    try { const u = new URL(location.href); u.searchParams.delete('lite'); history.replaceState(null, '', u.toString().replace(/=(?=&|$)/g, '')); } catch (err) { /* sandboxed frame */ }
  }
  quality = q;                                 // the composer picks up MSAA, AO and SMAA on the next frame
  for (const b of document.querySelectorAll('[data-quality]')) b.setAttribute('aria-pressed', b.dataset.quality === q);
  if (!PIN_DPR) { MAX_DPR = Math.min(window.devicePixelRatio, Q.maxDpr); moveDpr = MAX_DPR; economy = false; trial = null; noDropUntil = noRaiseUntil = noEcoUntil = 0; setDpr(MAX_DPR); }
  if (Q.shadowMap !== sun.shadow.mapSize.x) { sun.shadow.mapSize.set(Q.shadowMap, Q.shadowMap); if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; } }
  if (renderer.shadowMap.enabled !== Q.shadows) { renderer.shadowMap.enabled = Q.shadows; scene.traverse((o) => { for (const m of [].concat(o.material || [])) m.needsUpdate = true; }); }
  shadowDirty = true; applyToggles();
}
for (const b of document.querySelectorAll('[data-quality]')) { b.setAttribute('aria-pressed', b.dataset.quality === quality); b.onclick = () => setQuality(b.dataset.quality); }
// ---------------------------------------------------------------- day / night
// Room lights are lights.js: every fixture its own light, switched like a door, fenced to its room. Night turns all
// of them on and Day turns them off; after that each one is yours to flip (E or a click on it, or on the wall switch).
// A button or a checkbox that keeps the focus after a click would swallow the keys: Space would press it again and
// W A S D would stop moving the view. Hand the focus back once it has done its job.
document.addEventListener('click', (e) => { const b = e.target.closest && e.target.closest('#panel button, #bar button, #top button, #fab'); if (b) b.blur(); });
$('panel').addEventListener('change', (e) => { if (e.target.tagName === 'INPUT') e.target.blur(); });

function setNight(on) {
  night = on;
  for (const b of document.querySelectorAll('[data-time]')) b.setAttribute('aria-pressed', (b.dataset.time === 'night') === on);
  if (!manifest.sun_direction) sunDir.set(0.25, 0.55, 0.8).normalize();   // a mid-afternoon sun from the south
  // night: the sun light becomes a cool moon from the same side, enough to read the siding, the yard and the window
  // frames from outside (owner, 11/30/2026), and a little through the windows
  sun.intensity = on ? MOON : 2.6; sun.color.set(on ? 0x9fb4dc : sunColor); sun.userData.moon = on;   // (Photo mode reads moon as night)
  hemi.intensity = on ? 0.16 : 1.1; hemi.color.set(on ? 0x5a6a8a : 0xdfe8f2);
  fill.intensity = on ? 0.03 : 0.25;
  scene.background = on ? new THREE.Color(0x0b1020) : (daySky || new THREE.Color(0xbfd3e6));
  scene.fog.color.set(on ? 0x0b1020 : 0xcbd9e6);
  lights.setNight(on);
  shadowDirty = true;
}
for (const b of document.querySelectorAll('[data-time]')) b.onclick = () => { const on = b.dataset.time === 'night'; if (on !== night) setNight(on); };
// Graphics: house lights, bounce, reflections and flat fill (off: realistic), the last three remembered on this device.
// Low quality starts without reflections. Bounce is on everywhere: without it rooms look flat and too dark.
function lightPref(k, def) { try { const v = localStorage.getItem(k); return v === null ? def : v === '1'; } catch (err) { return def; } }
function setLightPref(k, v) { try { localStorage.setItem(k, v ? '1' : '0'); } catch (err) { /* private window */ } }
lights.fill = lightPref('fillLight', false); lights.bounce = lightPref('bounceLight', true); lights.reflections = lightPref('reflections', quality !== 'low');
function syncGraphics() {
  $('gFill').checked = lights.fill; $('gBounce').checked = lights.bounce; $('gReflect').checked = lights.reflections; $('gReflect').disabled = !lights.bounce;
  $('gLights').checked = [...lights.groups.values()].some((g) => g.on && !['Outside lights', 'West door light', 'Porch'].includes(g.key));
  for (const b of document.querySelectorAll('[data-act="lights"]')) b.setAttribute('aria-pressed', $('gLights').checked);
}
$('gFill').onchange = () => { lights.fill = $('gFill').checked; setLightPref('fillLight', lights.fill); syncGraphics(); };
$('gBounce').onchange = () => { lights.bounce = $('gBounce').checked; setLightPref('bounceLight', lights.bounce); syncGraphics(); };
$('gReflect').onchange = () => { lights.reflections = $('gReflect').checked; setLightPref('reflections', lights.reflections); syncGraphics(); };
$('gLights').onchange = () => { const on = $('gLights').checked; for (const g of lights.groups.values()) lights.setGroup(g.key, on, true); syncGraphics(); };
for (const b of document.querySelectorAll('[data-act="lights"]')) b.onclick = () => { $('gLights').checked = !$('gLights').checked; $('gLights').onchange(); };
lights.onChange = () => syncGraphics();
lights.setDoors(operables);      // open doors pass the next room's light
lights.setCasters(() => pickables); // what the lights' shadow maps are drawn from
syncGraphics();


// ---------------------------------------------------------------- walking physics
const keys = new Set();
const vel = new THREE.Vector3();
let vy = 0;
const down = new THREE.Raycaster(); down.firstHitOnly = true;
const side = new THREE.Raycaster(); side.firstHitOnly = true;
const DOWN = new THREE.Vector3(0, -1, 0);

// Feet are eyeH below the camera. eyeH is the standing eye height, lower when crouched or ducking under a roof.
let eyeH = EYE, crouch = false;
// The floor under you: cast down from just above a step's height over your feet, so a roof or a ceiling over
// your head is never taken for the floor (that is what lifted you through the attic roof).
function groundAt(p, from = STEP) {
  down.set(new THREE.Vector3(p.x, (p.y - eyeH) + from, p.z), DOWN);
  down.far = from + 400;
  const h = down.intersectObjects(colliders, false)[0];
  return h ? h.point.y : 0;
}
const UP = new THREE.Vector3(0, 1, 0);
let furnSet = new Set();
function ceilingAt(x, feet, z) {         // the first thing above your feet, up to 8 ft
  down.set(new THREE.Vector3(x, feet + 0.5 * F, z), UP);
  down.far = 8 * F; down.firstHitOnly = false;
  if (furnSet.size !== furnitureMeshes.length) furnSet = new Set(furnitureMeshes);   // you duck under roofs and beams, not over chairs
  const furn = furnSet;
  const h = down.intersectObjects(colliders, false).find((q) => !furn.has(q.object));
  down.firstHitOnly = true;
  return h ? h.point.y : feet + 1e3;
}

// Ship's ladders from house.json: inside the footprint (stretched by pad past the top end) your feet follow a ramp
// from the bottom to the landing. Returns the ramp height in metres, or null when you are not on one.
function climbAt(p, pad = 0) {
  for (const c of houseMeta.climbs || []) {
    const [x0, y0, x1, y1] = c.rect, x = p.x / F, y = p.z / F;
    const feet = (p.y - eyeH) / F;
    const alongY = c.axis === 'y';                         // a flight can run along y, and rise toward the low end (rev)
    const [u, v, u0, u1, v0, v1] = alongY ? [y, x, y0, y1, x0, x1] : [x, y, x0, x1, y0, y1];
    const len = u1 - u0, s_ = c.rev ? u1 - u : u - u0;
    const past = Math.min((RADIUS + pad) / F, c.pad ?? Infinity);   // c.pad: a short landing with a guard beyond the top
    if (v < v0 || v > v1 || s_ < -0.3 || s_ > len + past) continue;
    const t = Math.min(1, Math.max(0, s_ / len));
    const z = c.z0 + (c.z1 - c.z0) * t;
    if (Math.abs(feet - z) > 2.5) continue;              // walking under it or on the loft beside it
    if (s_ > len) return null;                            // past the top: the landing or the loft floor takes over
    return z * F;
  }
  return null;
}

// ---------------------------------------------------------------- where Walk lands when you leave orbit
// Inside the house you land on a real floor level (house.json floors: the slab, and the loft and attic deck), the
// highest one at or under the orbit centre and under the height slice. Anywhere else (garage, porch, the yard) you
// land on whatever ground is nearest the orbit centre's height. A spot inside a wall, a cabinet or too close to
// either moves to the nearest clear spot within a few feet; failing that, the next floor down; failing that, a wider
// search. Returns the feet position in metres, or null.
const DROP_BACK = 0.35;          // m: start the body rays this far back so a spot inside a wall still sees its face
function horizHits(x, z, top, bottom) {
  down.set(new THREE.Vector3(x, top, z), DOWN); down.far = top - bottom; down.firstHitOnly = false;
  if (furnSet.size !== furnitureMeshes.length) furnSet = new Set(furnitureMeshes);
  const n = new THREE.Vector3();
  const hs = down.intersectObjects(colliders, false).filter((h) => {
    if (furnSet.has(h.object) || !h.face) return false;
    n.copy(h.face.normal).transformDirection(h.object.matrixWorld);
    return n.y > 0.7;
  });
  down.firstHitOnly = true;
  return hs;
}
function clearAt(x, feet, z) {    // nothing within a body radius at knee, waist or crouched head height, and headroom
  if (ceilingAt(x, feet, z) - feet < DUCK_MIN + HEAD + 0.6 * F) return false;
  const d = new THREE.Vector3();
  for (const hgt of [1.05 * F, 2.0 * F, CROUCH * 0.95]) for (let i = 0; i < 8; i++) {
    d.set(Math.cos(i * Math.PI / 4), 0, Math.sin(i * Math.PI / 4));
    side.set(new THREE.Vector3(x - d.x * DROP_BACK, feet + hgt, z - d.z * DROP_BACK), d); side.far = DROP_BACK + RADIUS;
    if (side.intersectObjects(colliders, false)[0]) return false;
  }
  return true;
}
// Search outward from (x, z) in rings for a clear floor within tol of y. Returns the feet position or null.
function nearClear(x, z, y, tol, maxR, ok) {
  const step = 0.6 * F;
  for (let r = 0; r <= maxR + 1e-6; r += step) {
    const n = r ? Math.max(6, Math.round(2 * Math.PI * r / step)) : 1;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * 2 * Math.PI, px = x + r * Math.cos(a), pz = z + r * Math.sin(a);
      const hs = horizHits(px, pz, y + tol, y - tol);
      if (!hs.length || (ok && !ok(px, pz))) continue;
      const h = hs.reduce((b, q) => Math.abs(q.point.y - y) < Math.abs(b.point.y - y) ? q : b);
      if (clearAt(px, h.point.y, pz)) return new THREE.Vector3(px, h.point.y, pz);
    }
  }
  return null;
}
function dropSpot(at) {
  const x = at.x, z = at.z, px = x / F, py = z / F;
  const o = houseMeta.outline || { house: [0, 0, 43.0833, 52] }, hr = o.house;
  let top = at.y + 1 * F;
  if (upperPlane.constant < 1e5) top = Math.min(top, upperPlane.constant);       // nothing above the slice counts
  if (px >= hr[0] && px <= hr[2] && py >= hr[1] && py <= hr[3]) {
    const lv = [...new Set(Object.values(houseMeta.floors || { main: 0 }).map((v) => Math.round(v * 10) / 10))]
      .map((v) => v * F).filter((y) => y <= top + 0.1).sort((a, b) => b - a);
    if (!lv.length) lv.push(0);
    for (const maxR of [3 * F, 12 * F]) for (const y of lv) { const s = nearClear(x, z, y, 0.6 * F, maxR); if (s) return s; }
    return null;
  }
  // outside the house: the ground nearest the orbit centre's height
  const hs = horizHits(x, z, 300, -100);
  if (!hs.length) return null;
  const y = hs.reduce((b, q) => Math.abs(q.point.y - at.y) < Math.abs(b.point.y - at.y) ? q : b).point.y;
  return nearClear(x, z, y, 2 * F, 12 * F);
}

// Straight down from the camera (Walk from orbit). Inside the house you land on the main floor, or on the loft when
// the camera is over the loft and above its floor; the attic deck and the roof never catch you, so dropping from
// over the roof lands you in the room below. The height slice still rules: a cut under the loft drops you through
// it. In the garage or on the porch you land on its floor, not its roof. Out in the yard you land on the ground
// under you. A spot inside a wall or a cabinet moves to
// the nearest clear spot within a few feet. Returns the feet position in metres, or null when nothing is below.
function dropUnder(cam) {
  const x = cam.x, z = cam.z, px = x / F, py = z / F;
  const inR = (r, u = px, v = py) => u >= r[0] && u <= r[2] && v >= r[1] && v <= r[3];
  const o = houseMeta.outline || { house: [0, 0, 43.0833, 52] };
  let top = cam.y;
  if (upperPlane.constant < 1e5) top = Math.min(top, upperPlane.constant);       // nothing above the slice counts
  const rooms = houseMeta.rooms || [];
  if (inR(o.house)) {
    const tries = [];
    for (const r of rooms) if (r.upper && inR(r.rect) && r.floor * F + 1 * F <= top)
      tries.push([r.floor * F, (u, v) => inR(r.rect, u / F, v / F)]);           // stay on the loft, not the attic deck beside it
    tries.push([0, null]);
    for (const maxR of [3 * F, 12 * F]) for (const [y, ok] of tries) { const s = nearClear(x, z, y, 0.6 * F, maxR, ok); if (s) return s; }
    return null;
  }
  for (const k of ['garage', 'porch']) {
    const r = o[k]; if (!r || !inR(r)) continue;
    const rm = rooms.find((q) => q.name.toLowerCase() === k), y = (rm && rm.floor ? rm.floor : 0) * F;
    const s = nearClear(x, z, y, 0.6 * F, 12 * F); if (s) return s;
  }
  // the yard: the first thing under you you can stand on (trees never catch you, they have no collision; the far
  // terrain and the skirt under the real ground are tried only if that fails). The slice cuts the house, not the ground.
  const ys = horizHits(x, z, cam.y, -100).map((h) => h.point.y).sort((a, b) => b - a);
  for (const y of ys) { const s = nearClear(x, z, y, 0.5 * F, 6 * F); if (s) return s; }
  return null;
}

// Body rays: knee, waist and the crouched head. Anything higher you duck under instead of walking into.
function blocked(origin, dir, dist) {
  const feet = origin.y - eyeH;
  for (const hgt of [1.05 * F, 2.0 * F, 2.94 * F, Math.min(eyeH, CROUCH) * 0.95]) {   // 2.94 ft: the cap of a 36 in guard, whose balusters the other rays slip between
    side.set(new THREE.Vector3(origin.x, feet + hgt, origin.z), dir);
    side.far = dist + RADIUS;
    const h = side.intersectObjects(colliders, false)[0];
    if (h) return h;
  }
  return null;
}

function setCrouch(on) { crouch = on; }
function setNoclip(on) {
  noclip = on; vy = 0;
  document.body.classList.toggle('flying', on); syncModes();
  if (concealCombo() !== concealWas) applyToggles();     // flying through walls shows what is inside them
  if (!on) {   // land on whatever is below your eyes
    eyeH = crouch ? CROUCH : EYE;
    const g = groundAt(camera.position, eyeH); camera.position.y = Math.max(camera.position.y, g + eyeH);
  }
}
function toggleFly() { if (mode !== 'walk') leaveOrbit(true); else setNoclip(!noclip); }
// On a phone flying is More, Fly, and a Land button stays on the view for as long as you fly. On a wide screen Fly
// sits between Walk and Overhead: a place to be, so pressing it twice does not land you (Walk does, or N).
for (const b of document.querySelectorAll('[data-act="fly"]')) b.onclick = () => {
  tidy();
  if (b.closest('#modes')) { if (!(noclip && mode === 'walk')) toggleFly(); return; }
  toggleFly();
  if (noclip) toast(touch ? 'Flying: the thumb circle takes you the way you look, through walls and up into the attic' : 'Flying: W A S D take you the way you look, through walls and up into the attic. Space rises, C sinks', 4200);
};
// One button rides on the view while a mode is on that you would otherwise have to dig for to leave: the tape, flying
const FAB = { done: '<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 5"/></svg>Done', land: '<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2.5v8M5 7.5l3 3 3-3"/><path d="M3 13.5h10"/></svg>Land' };
let fabIs = '';
function syncFab() {
  const want = measure.on ? 'done' : noclip && mode === 'walk' ? 'land' : '';
  if (want === fabIs) return;
  fabIs = want; $('fab').hidden = !want; if (want) $('fab').innerHTML = FAB[want];
}
$('fab').onclick = () => { if (fabIs === 'done') measure.setActive(false); else if (fabIs === 'land') setNoclip(false); };

function fly(dt) {
  const fwd = new THREE.Vector3(); camera.getWorldDirection(fwd);
  const right = new THREE.Vector3().crossVectors(fwd, camera.up).normalize();
  const want = new THREE.Vector3();
  if (keys.has('KeyW') || keys.has('ArrowUp')) want.add(fwd);
  if (keys.has('KeyS') || keys.has('ArrowDown')) want.sub(fwd);
  if (keys.has('KeyD') || keys.has('ArrowRight')) want.add(right);
  if (keys.has('KeyA') || keys.has('ArrowLeft')) want.sub(right);
  if (keys.has('Space')) want.y += 1;
  if (keys.has('KeyC') || keys.has('ControlLeft')) want.y -= 1;
  want.addScaledVector(fwd, -stick.y).addScaledVector(right, stick.x);
  if (want.lengthSq() > 1) want.normalize();
  const speed = (keys.has('ShiftLeft') || keys.has('ShiftRight') ? 12 : 4);
  vel.lerp(want.multiplyScalar(speed), Math.min(1, dt * 8));
  camera.position.addScaledVector(vel, dt);
}

// Orbit: W A S D slide the point you orbit around across the ground, relative to the way you face. Space raises
// that point and Shift lowers it, like flying up and down (owner, 11/17/2026). The pace grows with the distance.
const ORBIT_TOP = 60 * F;
function panOrbit(dt) {
  let f = 0, r = 0, u = 0;
  if (keys.has('KeyW') || keys.has('ArrowUp')) f++;
  if (keys.has('KeyS') || keys.has('ArrowDown')) f--;
  if (keys.has('KeyD') || keys.has('ArrowRight')) r++;
  if (keys.has('KeyA') || keys.has('ArrowLeft')) r--;
  if (keys.has('Space')) u++;
  if (keys.has('ShiftLeft') || keys.has('ShiftRight')) u--;
  if (!f && !r && !u) return;
  const fwd = orbit.target.clone().sub(camera.position); fwd.y = 0;
  if (fwd.lengthSq() < 1e-6) camera.getWorldDirection(fwd), fwd.y = 0;
  fwd.normalize();
  const right = new THREE.Vector3().crossVectors(fwd, UP).normalize();
  const dist = camera.position.distanceTo(orbit.target);
  const speed = Math.max(2, dist * 0.6);
  const mv = fwd.multiplyScalar(f).addScaledVector(right, r);
  if (mv.lengthSq()) mv.normalize().multiplyScalar(speed * dt);
  const y = THREE.MathUtils.clamp(orbit.target.y + u * speed * 0.6 * dt, 0, ORBIT_TOP);     // from the slab up to well over the ridge
  mv.y = y - orbit.target.y;
  orbit.target.add(mv); camera.position.add(mv);
}

function walk(dt) {
  if (noclip) return fly(dt);
  const fwd = new THREE.Vector3(); camera.getWorldDirection(fwd); fwd.y = 0; fwd.normalize();
  const right = new THREE.Vector3().crossVectors(fwd, camera.up).normalize();
  const want = new THREE.Vector3();
  if (keys.has('KeyW') || keys.has('ArrowUp')) want.add(fwd);
  if (keys.has('KeyS') || keys.has('ArrowDown')) want.sub(fwd);
  if (keys.has('KeyD') || keys.has('ArrowRight')) want.add(right);
  if (keys.has('KeyA') || keys.has('ArrowLeft')) want.sub(right);
  want.addScaledVector(fwd, -stick.y).addScaledVector(right, stick.x);
  if (want.lengthSq() > 1) want.normalize();
  const speed = (keys.has('ShiftLeft') || keys.has('ShiftRight') ? 3.4 : 1.6);
  vel.lerp(want.multiplyScalar(speed), Math.min(1, dt * 10));
  let move = vel.clone().multiplyScalar(dt);
  const p = camera.position;
  // On a ship's ladder the treads and the landing edge are too steep to step up one by one, so the climb follows the
  // ladder's slope instead and walls are not checked until you are off it (owner, 11/16/2026: could not step off the top).
  const climbing = climbAt(p, RADIUS) !== null || climbAt(p.clone().add(move), RADIUS) !== null;
  for (let i = 0; i < 2 && !climbing && move.lengthSq() > 1e-10; i++) {    // slide along walls
    const len = move.length(), dir = move.clone().divideScalar(len);
    const h = blocked(p, dir, len);
    if (!h) break;
    const n = h.face ? h.face.normal.clone().transformDirection(h.object.matrixWorld) : dir.clone().negate();
    n.y = 0; n.normalize();
    const allowed = Math.max(0, h.distance - RADIUS);
    move = dir.multiplyScalar(allowed).add(move.clone().sub(dir.clone().multiplyScalar(len)).projectOnPlane(n));
    if (i === 1 && blocked(p, move.clone().normalize(), move.length())) move.set(0, 0, 0);
  }
  p.add(move);
  // gravity and stepping
  const g = groundAt(p);
  let feet = p.y - eyeH;
  const cl = climbAt(p);
  if (cl !== null) { vy = 0; feet = Math.max(cl, g); }                       // on the ship's ladder: ride its slope
  else if (feet > g + 0.01) { vy -= 9.8 * dt; feet = Math.max(g, feet + vy * dt); }
  else { vy = 0; feet = g; }
  // duck under low roofs: the eyes stay a head's height under whatever is overhead
  const room = ceilingAt(p.x, feet, p.z) - feet - HEAD;
  const eyeWant = Math.max(DUCK_MIN, Math.min(crouch ? CROUCH : EYE, room));
  eyeH += (eyeWant - eyeH) * Math.min(1, dt * 10);
  p.y = feet + eyeH;
}

// ---------------------------------------------------------------- input
addEventListener('keydown', (e) => {
  if (photo.active) { if (e.code === 'Escape') photo.close(); return; }      // a photo is rendering: nothing else listens
  if (e.target.tagName === 'SELECT' || e.target.tagName === 'INPUT') return;
  if ((e.ctrlKey || e.metaKey) && e.code === 'KeyK') { e.preventDefault(); openFind(); return; }
  if (modalKind && e.code !== 'Escape') return;
  keys.add(e.code);
  if (e.code === 'Space') e.preventDefault();
  if (e.code === 'Escape') {         // puts away one thing at a time, the one on top first
    if (modalKind) closeModal(); else if (sheet && compact) openSheet(null);
    else if (measure.on && !$('info').hidden) hideInfo();
    else if (measure.on) { if (!measure.clear()) measure.setActive(false); } else if (!$('info').hidden) hideInfo();
    else if (breakers && breakers.open) breakers.close(); else if (sheet) openSheet(null);
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;       // Ctrl R reloads, Ctrl C copies: not ours
  if (e.code === 'KeyE') act(center);
  if (e.code === 'KeyM') measure.toggle();
  if (e.code === 'KeyP') photo.open();
  if (e.code === 'KeyN') toggleFly();
  if (e.code === 'KeyC' && mode === 'walk' && !noclip) setCrouch(!crouch);
  if (e.code === 'KeyH' || e.key === '?') openModal('controls');
  if (e.repeat) return;
  if (e.code === 'KeyR') { freeMouse(); openRooms(true); }
  if (e.code === 'KeyL') { freeMouse(); openSheet(sheet === 'show' ? null : 'show'); }
  if (e.code === 'Slash' && !e.shiftKey) { e.preventDefault(); openFind(); }
  if (e.code === 'KeyT') setNight(!night);
  if (e.code === 'KeyO') { if (mode === 'orbit') leaveOrbit(false); else setMode('orbit'); }
  const view = /^Digit([1-6])$/.exec(e.code);
  if (view) setPreset(PRESETS[view[1] - 1]);
});
const freeMouse = () => { if (look.isLocked) look.unlock(); };
function openFind() { freeMouse(); if (sheet !== 'find') openSheet('find'); $('q').focus(); $('q').select(); }
addEventListener('keyup', (e) => keys.delete(e.code));
addEventListener('blur', () => keys.clear());
// A tap or a click is one pointer that went down and came back up quickly without moving. Anything else is a
// gesture on the view: a swipe that turns it, a pinch, a second finger landing. Those never act on the model.
// (Before 11/17/2026 every finger lift in Orbit counted as a tap, so swiping kept opening doors and cards.)
const canvas = renderer.domElement;
const TAP_MS = 400, HOLD_MS = 450, slop = (type) => (type === 'mouse' ? 4 : 9);
const fingers = new Set();
let gesture = null, clickOK = false, holdTimer = 0;
const ndcOf = (e) => new THREE.Vector2((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
// The ring that fills under a finger while it is held, so the wait reads as something happening.
const ring = $('hold');
function endHold() { clearTimeout(holdTimer); holdTimer = 0; ring.hidden = true; }
function startHold(e) {
  endHold();
  const g = gesture, at = mode === 'walk' && look.isLocked ? center : ndcOf(e);
  if (e.pointerType !== 'mouse') { ring.style.left = `${e.clientX}px`; ring.style.top = `${e.clientY}px`; ring.hidden = false; }
  holdTimer = setTimeout(() => {
    ring.hidden = true; holdTimer = 0;
    if (gesture !== g || g.moved || g.multi) return;
    g.held = true;                                // whatever happens next, this press is no longer a tap
    if (inspectAt(at) && navigator.vibrate) navigator.vibrate(12);
  }, HOLD_MS);
}
canvas.addEventListener('pointerdown', (e) => {
  fingers.add(e.pointerId);
  if (fingers.size === 1 && (e.pointerType !== 'mouse' || e.button === 0)) {
    gesture = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now(), moved: false, multi: false, held: false };
    startHold(e);
  } else if (gesture) { gesture.multi = true; endHold(); }
});
canvas.addEventListener('pointermove', (e) => {
  if (measure.on && e.pointerType === 'mouse' && !(mode === 'walk' && look.isLocked)) measure.hoverAt(ndcOf(e));
  if (gesture && e.pointerId === gesture.id && !gesture.moved && Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) > slop(e.pointerType)) { gesture.moved = true; endHold(); }
});
canvas.addEventListener('pointerup', (e) => {
  fingers.delete(e.pointerId);
  const g = gesture;
  if (!fingers.size) { gesture = null; endHold(); }
  const tap = !!g && g.id === e.pointerId && !g.moved && !g.multi && !g.held && performance.now() - g.t < TAP_MS;
  if (e.pointerType === 'mouse') { clickOK = tap; return; }       // the click event that follows does the work
  clickOK = false;
  if (tap) { if (sheet && compact) openSheet(null); else act(ndcOf(e), false); }       // a tap on the view puts an open sheet away first
});
canvas.addEventListener('pointerleave', () => { if (measure.on) measure.hoverAt(null); });
canvas.addEventListener('pointercancel', (e) => { fingers.delete(e.pointerId); endHold(); if (gesture) gesture.multi = true; if (!fingers.size) gesture = null; });
canvas.addEventListener('contextmenu', (e) => e.preventDefault());     // a long press must not raise the browser's menu
canvas.addEventListener('click', (e) => {
  if (mode === 'walk' && look.isLocked) { if (clickOK) act(center); clickOK = false; return; }
  if (!clickOK) return;
  clickOK = false;
  if (mode === 'walk') { if (!touch) look.lock(); return; }
  act(ndcOf(e));
});
// Say once how to get the cards on a touch screen, since nothing on screen hints at it.
// A card on the first visit instead (thumb circle, tap, press and hold): once per device, gone at Got it or the first tab.
function showCoach() {
  if (!touch || !compact) return;
  try { if (localStorage.getItem('coach')) return; } catch (err) { /* private window: show it anyway */ }
  $('coach').hidden = false;
}
function hideCoach() {
  if ($('coach').hidden) return;
  $('coach').hidden = true;
  try { localStorage.setItem('coach', '1'); } catch (err) { /* private window */ }
}
$('coachOK').onclick = hideCoach;
// One quiet line under the view says what the mouse and the keys do right now. It stays while the view is waiting
// for a click, and otherwise bows out after a few seconds; H has the whole list.
const DOT = '<i>·</i>', KB = (k) => k.split(' ').map((x) => `<kbd>${x}</kbd>`).join('');
const HINTS = {
  'walk free': `<b>Click the view</b> to look around ${DOT} ${KB('W A S D')} walk ${DOT} ${KB('H')} all the keys`,
  walk: `${KB('W A S D')} walk ${DOT} ${KB('Shift')} faster ${DOT} ${KB('E')} or click: open, switch or read about it ${DOT} ${KB('Esc')} frees the mouse`,
  'fly free': `<b>Click the view</b> to look around ${DOT} ${KB('W A S D')} fly ${DOT} ${KB('Space')} up ${DOT} ${KB('C')} down`,
  fly: `${KB('W A S D')} fly ${DOT} ${KB('Space')} up ${DOT} ${KB('C')} down ${DOT} ${KB('Shift')} faster ${DOT} ${KB('N')} lands`,
  orbit: `<b>Drag</b> to turn ${DOT} <b>Scroll</b> to zoom ${DOT} <b>Right drag</b> to slide ${DOT} <b>Click</b> anything to read about it`,
};
let hintIs = '', hintTimer = 0;
function syncHint() {
  if (touch) return;
  const is = !viewReady || measure.on || modalKind ? '' : mode === 'orbit' ? 'orbit' : (noclip ? 'fly' : 'walk') + (look.isLocked ? '' : ' free');
  if (is === hintIs) return;
  hintIs = is; clearTimeout(hintTimer);
  const h = $('hint');
  h.hidden = !is; if (!is) return;
  h.innerHTML = HINTS[is]; h.classList.remove('quiet');
  if (!is.endsWith('free')) hintTimer = setTimeout(() => h.classList.add('quiet'), 9000);
}

// touch: left stick moves, drag elsewhere looks, tap toggles what you tap
const stick = { x: 0, y: 0, id: null };
const stickEl = $('stick'), knob = stickEl.firstElementChild;
let lookTouch = null;
stickEl.addEventListener('pointerdown', (e) => { stick.id = e.pointerId; stickEl.setPointerCapture(e.pointerId); moveStick(e); });
stickEl.addEventListener('pointermove', (e) => { if (e.pointerId === stick.id) moveStick(e); });
const endStick = (e) => { if (e.pointerId === stick.id) { stick.id = null; stick.x = stick.y = 0; knob.style.transform = ''; } };
stickEl.addEventListener('pointerup', endStick); stickEl.addEventListener('pointercancel', endStick);
function moveStick(e) {
  const r = stickEl.getBoundingClientRect();
  let dx = (e.clientX - (r.left + r.width / 2)) / (r.width / 2), dy = (e.clientY - (r.top + r.height / 2)) / (r.height / 2);
  const l = Math.hypot(dx, dy); if (l > 1) { dx /= l; dy /= l; }
  stick.x = dx; stick.y = dy; knob.style.transform = `translate(${dx * 36}px, ${dy * 36}px)`;
}
canvas.addEventListener('pointerdown', (e) => {
  if (e.pointerType === 'mouse' || mode !== 'walk' || lookTouch) return;
  lookTouch = { id: e.pointerId, x: e.clientX, y: e.clientY };
});
canvas.addEventListener('pointermove', (e) => {
  if (!lookTouch || e.pointerId !== lookTouch.id || mode !== 'walk') return;
  const eul = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
  eul.y -= (e.clientX - lookTouch.x) * 0.005; eul.x -= (e.clientY - lookTouch.y) * 0.005;
  eul.x = THREE.MathUtils.clamp(eul.x, -1.45, 1.45); camera.quaternion.setFromEuler(eul);
  lookTouch.x = e.clientX; lookTouch.y = e.clientY;
});
const endLook = (e) => { if (lookTouch && e.pointerId === lookTouch.id) lookTouch = null; };
canvas.addEventListener('pointerup', endLook); canvas.addEventListener('pointercancel', endLook);

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight); composer.setSize(innerWidth, innerHeight);
});

// ---------------------------------------------------------------- loop
const clock = new THREE.Timer();
let promptFrame = 0;
const snap = new THREE.Vector3(), lastSnap = new THREE.Vector3(1e9, 0, 0);
let houseBox = null; const houseMid = new THREE.Vector3();
// Resolution follows what you are doing (owner, 12/22/2026: frame rate first, and the picture may sharpen once you stand
// still for a moment).
// Moving: the render scale drops only as far as it takes to keep up with the screen, and climbs back when there is
// room. A fast machine never leaves full scale. Fewer pixels only help when the GPU is filling pixels; when a frame is
// bound by something else a lower scale just looks soft, so every change is a trial: a drop that does not make the next
// half second at least 10% faster is undone and none is tried for 30 s, and a rise that makes frames late is undone
// and waits longer each time.
// Still (the view has not moved for a fifth of a second): the full scale of the Quality level, always.
// Idle (still, and no door, fan, light, fade or control has changed anything for a moment): the picture on screen is
// already right, so no frame is drawn at all, bar two a second in case something loaded. That is what lets a laptop's
// fan stop while you look at a room.
const STILL_MS = 200, LINGER_MS = 700, HEARTBEAT_MS = 500;
const moveFloor = () => Math.min(MAX_DPR, Math.max(0.5, MAX_DPR * 0.5));      // half the full scale each way: a quarter of the pixels
let economy = false, noEcoUntil = 0;         // moving on a device that cannot keep up: no AO, one shadow tap per light
let moveDpr = MAX_DPR, vsync = 16.7, frameAcc = 0, frameN = 0, trial = null, noDropUntil = 0, noRaiseUntil = 0, raiseWait = 4000;
let lastMoveT = -1e9, lastBusyT = 0, lastDrawT = 0, wasMoving = false, drawnFrames = 0, skippedFrames = 0;
let drawnExposure = 1;             // the exposure of the frame on screen: the eye's slow adjustment keeps drawing until it shows
const camWas = new THREE.Matrix4(), projWas = new THREE.Matrix4();
const NO_IDLE = /[?&]noidle\b/.test(location.search), NO_ADAPT = /[?&]noadapt\b/.test(location.search);
function setDpr(next) { dpr = next; renderer.setPixelRatio(dpr); renderer.setSize(innerWidth, innerHeight); composer.setPixelRatio(dpr); }
function cameraMoved() {
  camera.updateMatrixWorld();
  const a = camera.matrixWorld.elements, b = camWas.elements; let d = 0;
  for (let i = 0; i < 16; i++) d = Math.max(d, Math.abs(a[i] - b[i]));
  if (d < 1e-5 && projWas.equals(camera.projectionMatrix)) return false;
  camWas.copy(camera.matrixWorld); projWas.copy(camera.projectionMatrix); return true;
}
// anything a person does (a click, a key, a control in the menu) may change the picture: draw for a while
function wake(ms = 1000) { lastBusyT = Math.max(lastBusyT, performance.now() + ms - LINGER_MS); }
for (const ev of ['pointerdown', 'pointerup', 'keydown', 'keyup', 'wheel', 'click', 'change', 'input', 'resize', 'focus', 'visibilitychange']) addEventListener(ev, () => wake(), { capture: true, passive: true });
function adaptResolution(raw) {
  frameAcc += raw; frameN++;
  if (frameAcc < 0.5) return;
  const ms = (frameAcc / frameN) * 1000; frameAcc = 0; frameN = 0;
  if (ms < vsync) vsync = Math.max(4, ms);       // the screen's own pace: the quickest half second seen
  if (PIN_DPR || NO_ADAPT) return;
  const now = performance.now(), target = vsync * 1.12, floor = moveFloor();
  if (trial) {
    const t = trial; trial = null;
    if (t.dir < 0 && ms > t.ms * 0.9) {            // no real gain: undo it and leave that step alone for a while
      if (t.eco) { economy = false; noEcoUntil = now + 30000; } else { moveDpr = t.from; noDropUntil = now + 30000; }
      return;
    }
    if (t.dir > 0 && ms > Math.max(target, t.ms * 1.08)) {
      if (t.eco) economy = true; else moveDpr = t.from;
      raiseWait = Math.min(raiseWait * 2, 60000); noRaiseUntil = now + raiseWait; return;
    }
    if (t.dir > 0) raiseWait = 4000;
  }
  // Too slow: first the cheap lighting (it costs detail only at shadow edges and in corners), then pixels. Pixels go
  // with the square of the scale, so aim straight at the scale that should fit, at most 30% a step.
  // Room to spare: the same steps back, in the other order.
  if (ms > target) {
    if (!economy && now > noEcoUntil) { trial = { dir: -1, eco: true, ms }; economy = true; }
    else if (moveDpr > floor + 0.01 && now > noDropUntil) { trial = { dir: -1, from: moveDpr, ms }; moveDpr = Math.max(floor, moveDpr * Math.max(0.7, Math.sqrt(vsync / ms))); }
  } else if (now > noRaiseUntil) {
    if (moveDpr < MAX_DPR - 0.01) { trial = { dir: 1, from: moveDpr, ms }; moveDpr = Math.min(MAX_DPR, moveDpr * 1.12); }
    else if (economy) { trial = { dir: 1, eco: true, ms }; economy = false; }
  }
}
function frame() {
  if (photo.active) { clock.update(); clock.getDelta(); photo.frame(); return; }      // photo mode: the walkthrough stands still and the path tracer draws
  clock.update(); const raw = clock.getDelta(), dt = Math.min(raw, 0.05);
  if (mode === 'walk' && colliders.length) walk(dt); else { panOrbit(dt); orbit.update(); }
  let busy = false;                  // something other than the view is changing the picture this frame
  for (const op of operables) {
    if (op.type === 'spin') {        // fans spin up over about 2 s and coast down over 4; spinning blades do not redo the shadows
      op.t = op.target > op.t ? Math.min(1, op.t + raw / 2) : Math.max(0, op.t - raw / 4);
      if (op.t > 0) { op.ang = (op.ang + op.t * 15 * raw) % (Math.PI * 2); op.obj.rotation.y = op.ang; op.obj.updateMatrixWorld(true); busy = true; }
      airflow.fan(op.obj.name.split(' ')[0], op.target > 0);     // the Air mixing layer shows that room's fan on run
      continue;
    }
    if (op.t !== op.target) { op.t = op.target > op.t ? Math.min(1, op.t + raw / 0.4) : Math.max(0, op.t - raw / 0.4); applyOp(op); busy = true; }
  }
  // the sun and its shadow box follow the viewer
  const c = mode === 'walk' ? camera.position : orbit.target;
  // In or beside the house the box sits still on the house's middle: it reaches 40 m each way, the same ground it
  // covered before from any spot indoors, so walking from room to room no longer redraws every shadow caster each
  // 4 m (a hitch on a phone). Out in the yard it follows the viewer in 4 m steps as before.
  if (!houseBox && house && house.root.children.length) { houseBox = new THREE.Box3().setFromObject(house.root); houseBox.getCenter(houseMid); houseBox.expandByScalar(3); houseMid.set(Math.round(houseMid.x), 0, Math.round(houseMid.z)); }
  if (houseBox && houseBox.containsPoint(c)) snap.copy(houseMid);
  else snap.set(Math.round(c.x / 4) * 4, Math.round(c.y / 4) * 4, Math.round(c.z / 4) * 4);
  if (shadowDirty) lights.sceneChanged();     // the sun, a layer or a door changed: rooms' kept reflection pictures are redone when next entered
  if (!snap.equals(lastSnap)) { lastSnap.copy(snap); shadowDirty = true; }
  if (shadowDirty) {                 // the moon casts shadows too
    sun.target.position.copy(snap); sun.position.copy(snap).addScaledVector(sunDir, 150);
    sun.target.updateMatrixWorld(); sun.updateMatrixWorld();
    renderer.shadowMap.needsUpdate = true;
  }
  const shadowDirtyNow = shadowDirty; shadowDirty = false;
  updateCull();
  // room lights, window light, the room probe and the exposure indoors (lights.js)
  lights.openTop = sliced || !layerOn('Roof');
  syncMatrices();            // the light probes draw the scene too
  renderer.toneMappingExposure = lights.update(raw, { sunOn: !night && sun.intensity > 0 }) || 1;
  if (shadowDirtyNow || lights.pending > 0 || lights.fading || Math.abs(renderer.toneMappingExposure - drawnExposure) > drawnExposure * 0.004 || airflow.on || measure.on) busy = true;
  airflow.update(raw);
  measure.update(mode === 'walk' && look.isLocked ? center : null);
  if (measure.on) $('prompt').hidden = true;
  else if (mode === 'walk' && !touch && (++promptFrame % 6 === 0)) {
    const t = targetAt(center);
    const shown = t && !t.house;                 // walls and trim answer a click, but do not prompt
    $('prompt').hidden = !shown;
    if (shown) $('promptTxt').textContent = t.op ? (t.op.type === 'spin' ? (t.op.target ? 'Turn fan off' : 'Turn fan on') : t.op.paddle ? `${t.op.side ? t.op.side + ' paddle: ' : ''}${t.op.paddle}, turn ${t.op.target ? 'off' : 'on'}` : t.op.type === 'light' ? (t.op.group ? `Turn ${t.op.group.label.toLowerCase()} ${t.op.target ? 'off' : 'on'}` : 'Switch') : t.op.type === 'shade' ? (t.op.target ? 'Raise shade' : 'Lower shade') : t.op.target ? 'Close' : 'Open') : `About: ${t.equip.name}`;
  } else if (mode !== 'walk') $('prompt').hidden = true;
  // what to draw this frame, and at what scale
  const now = performance.now(), moved = cameraMoved();
  if (moved) lastMoveT = now;
  if (busy) lastBusyT = Math.max(lastBusyT, now);
  const still = now - lastMoveT > STILL_MS, idle = !NO_IDLE && still && now - lastBusyT > LINGER_MS && now - lastMoveT > LINGER_MS && !document.hidden;
  if (!still && wasMoving && !document.hidden) adaptResolution(raw);       // only frames in a row: the first after a pause is long for no fault of the GPU
  else if (still) { frameAcc = 0; frameN = 0; trial = null; }
  wasMoving = !still;
  const want = PIN_DPR || (still ? MAX_DPR : moveDpr);
  if (Math.abs(want - dpr) > 0.004) setDpr(want);
  const eco = economy && !still && !PIN_DPR;
  lights.uniforms.uSoft.value = eco ? 0 : 1;
  if (post.ao) post.ao.configuration.renderMode = eco ? 2 : 0;
  if (benchDue && window.__allLoaded) {      // ?bench: time this device (bench.js); starts once the lights have settled, or 20 s after loading whatever they say
    if (benchDue === true) benchDue = now + 20000;
    if (lights.pending === 0 || now > benchDue) { benchDue = 0; calibrateDue = 0; benchMod.then((m) => m.run()); }
  }
  if (calibrateDue && window.__allLoaded) {       // a few seconds after the last part is in, once the lights have settled
    if (calibrateDue === 1) calibrateDue = now + 3000;
    else if (now > calibrateDue && lights.pending === 0 && !sliced) { calibrateDue = 0; calibratePrepass(); }
  }
  if (!idle || now - lastDrawT > HEARTBEAT_MS) { draw(); lastDrawT = now; drawnExposure = renderer.toneMappingExposure; drawnFrames++; } else skippedFrames++;
  syncAddress(now); syncWhere(now); syncFab(); syncPlan(); syncHint();
  if (fpsBox) {                      // ?fps: frames drawn a second, the render scale and what the loop is doing
    fpsN += idle ? 0 : 1; fpsIdle = idle;
    if (now - fpsT > 500) { fpsBox.textContent = `${fpsIdle ? 'idle' : Math.round(fpsN * 1000 / (now - fpsT)) + ' fps'} | scale ${dpr.toFixed(2)} of ${MAX_DPR.toFixed(2)} | ${still ? 'still' : eco ? 'moving, cheap lighting' : 'moving'} | depth first ${prepassOff ? 'off' : 'on'}${calibration ? ` (${calibration.on} vs ${calibration.off} ms)` : ''}`; fpsT = now; fpsN = 0; }
  }
}
let fpsBox = null, fpsT = 0, fpsN = 0, fpsIdle = false;
let benchDue = /[?&]bench\b/.test(location.search) || location.hash === '#bench';     // or Graphics, Speed test (an installed home screen copy opens without the address's extras)
const loadBench = () => import('./bench.js' + new URL(import.meta.url).search).then((m) => { m.show(); return m; });
let benchMod = benchDue ? loadBench() : null;
for (const g of document.querySelectorAll('[data-act="bench"]')) g.onclick = () => { if (benchMod) return; openSheet(null, false); benchMod = loadBench(); benchDue = true; wake(); };
if (/[?&]fps\b/.test(location.search)) {
  fpsBox = document.createElement('div');
  fpsBox.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:50;font:12px/1.4 ui-monospace,monospace;color:#fff;background:rgba(0,0,0,.6);padding:3px 7px;border-radius:4px;pointer-events:none';
  document.body.appendChild(fpsBox);
}
renderer.setAnimationLoop(frame);

loadAll().catch((e) => { console.error(e); $('loadmsg').textContent = 'The model could not be loaded.'; });
window.__B = THREE.Box3; window.__T = THREE; window.__walk = { lights, airflow, frame, applyOp, orbit, resetView, setSlice, applyToggles, goRoom, closeModal,
  simWalk(codes, n, dt = 0.05) { keys.clear(); for (const c of codes) keys.add(c); for (let i = 0; i < n; i++) walk(dt); keys.clear(); const p = camera.position; return [p.x / F, p.z / F, (p.y - eyeH) / F, eyeH / F]; }, get eyeH() { return eyeH; }, setCrouch, openModal, targetAt, openSheet, act, inspectAt, showInfo, goTo, panOrbit, keys, get equip() { return equip; }, get house() { return house; }, getDpr: () => dpr, get pace() { return { dpr, moveDpr, economy, max: MAX_DPR, vsync, drawn: drawnFrames, skipped: skippedFrames, prepass: !prepassOff, calibration }; }, calibratePrepass, wake, setQuality, setPrepass(on) { prepassOff = !on; }, setCull(on, test = cullTest, full = false) { cullOff = !on; cullTest = test; cullFull = full; updateCull(); }, get cull() { return { mask: cullMask, zone: cullZone, off: cullOff }; }, batches, render: draw, post, setConceal(on) { concealOff = !on; applyToggles(); return concealWas; }, get concealed() { return concealed; }, get quality() { return quality; }, setNight, upperPlane, renderer, scene, camera, jump, setMode, operables, colliders, pickables, batches, toggle, opAt, setNoclip, measure, leaveOrbit };
