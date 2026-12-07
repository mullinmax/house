#!/usr/bin/env python3
"""Build an OpenFOAM v1912 buoyantBoussinesqSimpleFoam case for one room from a JSON spec.

Units in the spec are the house model's: feet, x east, y SOUTH, z up (slab top = 0). OpenFOAM gets metres with
X = x, Y = -y (north positive, so the frame is right handed), Z = z.

spec keys
  name, box [x0, y0, x1, y1], top: "roof" (north vault plane) or a number (flat ceiling, ft), dx_in (cell size)
  remove: [[x0, y0, z0, x1, y1, z1], ...]   solid blocks cut out of the box (loft floor, rooms below it)
  supplies / returns: list of {wall: N|S|E|W|top|bottom|plane, face: wall plane (ft) when it is not the box side, at: [x, y, z] centre, size: [w_in, h_in], cfm,
        ak: free area fraction (supplies), dir: [dx, dy, dz] air direction in model axes (supplies, default normal),
        plane_axis/plane_val for wall == plane (a face inside the box after removal, e.g. loft floor)}
  sources: [{name, sel: python expression on x, y, z (ft) picking cells, W: watts (negative = heat loss)}]
  dT: supply minus room temperature (F); Tref is 70 F
"""
import json, math, os, sys, subprocess, textwrap

F = 0.3048
IN = F / 12
ROOF = lambda y: 9.1624 + 0.31834 * (y - 0.5417)          # vaulted ceiling drywall plane (house.json ceiling.vault)
HDR = 'FoamFile { version 2.0; format ascii; class %s; object %s; }\n'


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write(text)


def P(x, y, z):
    return (x * F, -y * F, z * F)


def split2(n):
    a = int(math.sqrt(n))
    while n % a: a -= 1
    return n // a, a


def build(spec, out):
    x0, y0, x1, y1 = spec['box']
    dx = spec.get('dx_in', 2.0) / 12
    top = spec['top']
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from geom import ceil as CEIL
    ztop = lambda yy: float(max(CEIL(top, [y0 + (y1 - y0) * k / 50 for k in range(51)])))
    nx = round((x1 - x0) / dx); ny = round((y1 - y0) / dx)
    H = max(ztop(y0), ztop(y1))
    nz = round(H / dx)
    H = nz * dx
    # orthogonal box to the highest ceiling point; cells above a sloped ceiling are cut away later (stair step), a
    # sheared single block made buoyant runs blow up
    vs = [P(x0, y1, 0), P(x1, y1, 0), P(x1, y0, 0), P(x0, y0, 0),
          P(x0, y1, H), P(x1, y1, H), P(x1, y0, H), P(x0, y0, H)]
    vtxt = '\n'.join('    (%.6f %.6f %.6f)' % v for v in vs)
    w(out + '/system/blockMeshDict', HDR % ('dictionary', 'blockMeshDict') + textwrap.dedent('''
    convertToMeters 1;
    vertices
    (
    %s
    );
    blocks ( hex (0 1 2 3 4 5 6 7) (%d %d %d) simpleGrading (1 1 1) );
    edges ();
    boundary ( walls { type wall; faces ( (0 3 2 1) (4 5 6 7) (0 4 7 3) (1 2 6 5) (0 1 5 4) (3 7 6 2) ); } );
    mergePatchPairs ();
    ''') % (vtxt, nx, ny, nz))

    # ---- topoSet: solid removal, then grille patches
    acts = []; patches = []
    tol = dx * 0.6
    for kind, lst in (('sup', spec.get('supplies', [])), ('ret', spec.get('returns', []))):
        for i, g in enumerate(lst):
            name = g.get('name', '%s%d' % (kind, i))
            cx, cy, cz = g['at']; wi, hi = g['size'][0] / 12, g['size'][1] / 12
            if kind == 'sup':                           # the jet leaves through the free area, so the patch is that big
                r = math.sqrt(g.get('ak', 0.72)); wi, hi = wi * r, hi * r
            wall = g['wall']
            # snap to whole cells: pick a face count near the target area and keep the aspect, then a box that holds
            # exactly those face centres
            At = wi * hi
            best = None
            for nh in range(1, 9):
                nw = max(1, round(At / (nh * dx * dx)))
                err = abs(nw * nh * dx * dx - At) / At
                asp = abs(math.log((nw / nh) / (wi / hi)))
                cost = asp + 4 * err
                if best is None or cost < best[0]: best = (cost, nw, nh)
            _, nw, nh = best
            def span(c, n, origin):
                i0 = round((c - origin) / dx - n / 2)
                return origin + i0 * dx + 0.01 * dx, origin + (i0 + n) * dx - 0.01 * dx
            if wall in ('N', 'S'):
                yy = g.get('face', y0 if wall == 'N' else y1)   # N = the north wall of the room (grille faces south); face: a wall inside the box
                a, b_ = span(cx, nw, x0); c, d = span(cz, nh, 0.0)
                lo, hi_ = (a, yy - tol, c), (b_, yy + tol, d)
            elif wall in ('E', 'W'):
                xx = g.get('face', x1 if wall == 'E' else x0)
                a, b_ = span(cy, nw, y0); c, d = span(cz, nh, 0.0)
                lo, hi_ = (xx - tol, a, c), (xx + tol, b_, d)
            else:                                       # top / plane / bottom: horizontal faces
                a, b_ = span(cx, nw, x0); c, d = span(cy, nh, y0)
                lo, hi_ = (a, c, cz - tol), (b_, d, cz + tol)
            pa = P(lo[0], hi_[1], lo[2]); pb = P(hi_[0], lo[1], hi_[2])
            acts.append('{ name %s; type faceSet; action new; source patchToFace; sourceInfo { name walls; } }' % name)
            acts.append('{ name %s; type faceSet; action subset; source boxToFace; sourceInfo { box (%.5f %.5f %.5f) (%.5f %.5f %.5f); } }'
                        % (name, *pa, *pb))
            patches.append((name, kind, g))
    w(out + '/system/topoSetDict.patch', HDR % ('dictionary', 'topoSetDict') + 'actions\n(\n' + '\n'.join(acts) + '\n);\n')
    cp = '\n'.join('{ name %s; patchInfo { type patch; } constructFrom set; set %s; }' % (n, n) for n, _, _ in patches)
    w(out + '/system/createPatchDict', HDR % ('dictionary', 'createPatchDict') + 'pointSync false;\npatches\n(\n' + cp + '\n);\n')
    json.dump({'spec': spec, 'patches': [(n, k) for n, k, _ in patches]}, open(out + '/case.json', 'w'), indent=1)

    # ---- constant
    w(out + '/constant/g', HDR % ('uniformDimensionedVectorField', 'g') + 'dimensions [0 1 -2 0 0 0 0];\nvalue (0 0 -9.81);\n')
    w(out + '/constant/transportProperties', HDR % ('dictionary', 'transportProperties') +
      'transportModel Newtonian;\nnu 1.5e-05;\nbeta 3.4e-03;\nTRef 294.26;\nPr 0.71;\nPrt 0.85;\n')
    w(out + '/constant/turbulenceProperties', HDR % ('dictionary', 'turbulenceProperties') +
      'simulationType RAS;\nRAS { RASModel %s; turbulence on; printCoeffs on; }\n' % spec.get('turb', 'RNGkEpsilon'))

    # ---- system
    niter = spec.get('iters', 3000)
    avg0 = int(niter * 0.6)
    w(out + '/system/controlDict', HDR % ('dictionary', 'controlDict') + textwrap.dedent('''
    application buoyantBoussinesqSimpleFoam;
    startFrom latestTime; startTime 0; stopAt endTime; endTime %d; deltaT 1;
    writeControl timeStep; writeInterval %d; purgeWrite 6; writeFormat ascii; writePrecision 6;
    writeCompression off; timeFormat general; timePrecision 6; runTimeModifiable true;
    functions {}
    ''') % (niter, max(10, niter // 25)))
    w(out + '/system/fvSchemes', HDR % ('dictionary', 'fvSchemes') + textwrap.dedent('''
    ddtSchemes { default steadyState; }
    gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
    divSchemes
    {
      default none;
      div(phi,U) bounded Gauss linearUpwindV grad(U);
      div(phi,T) bounded Gauss linearUpwind default;
      div(phi,age) bounded Gauss upwind;
      div(phi,k) bounded Gauss upwind;
      div(phi,epsilon) bounded Gauss upwind;
      div((nuEff*dev2(T(grad(U))))) Gauss linear;
    }
    laplacianSchemes { default Gauss linear limited 0.5; }
    interpolationSchemes { default linear; }
    snGradSchemes { default limited 0.5; }
    wallDist { method meshWave; }
    '''))
    w(out + '/system/fvSolution', HDR % ('dictionary', 'fvSolution') + textwrap.dedent('''
    solvers
    {
      p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-07; relTol 0.05; }
      "(U|T|k|epsilon|age)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-07; relTol 0.1; }
    }
    SIMPLE { nNonOrthogonalCorrectors 0; pRefCell 0; pRefValue 0; momentumPredictor yes; }
    relaxationFactors { fields { p_rgh 0.5; } equations { U 0.5; T 0.5; age 0.7; "(k|epsilon)" 0.6; } }
    '''))
    w(out + '/system/decomposeParDict', HDR % ('dictionary', 'decomposeParDict') +
      'numberOfSubdomains %d;\nmethod simple;\nsimpleCoeffs { n (%d %d 1); delta 0.001; }\n' % (spec.get('np', 4), *split2(spec.get('np', 4))))
    w(out + '/system/postProc', '')

    # ---- 0 fields
    dT = spec['dT'] * 5 / 9
    T0 = 294.26
    def bf(walls, sup, ret):
        s = '  walls { %s }\n' % walls
        for n, k, g in patches:
            s += '  %s { %s }\n' % (n, (sup if k == 'sup' else ret)(g))
        return 'boundaryField\n{\n' + s + '}\n'
    def Uin(g):
        q = g['cfm'] * 0.000471947                   # m3/s
        a = (g['size'][0] * g['size'][1]) * g.get('ak', 0.72) * IN * IN    # free area, m2
        # actual patch area set later (the snapped faces); velocity fixed from the free area via flowRate scaled jet
        d = g.get('dir')
        if d is None:
            d = {'N': (0, 1, 0), 'S': (0, -1, 0), 'E': (-1, 0, 0), 'W': (1, 0, 0), 'top': (0, 0, -1), 'roof': (0, 0, -1),
                 'bottom': (0, 0, 1), 'plane': (0, 0, 1)}[g['wall']]
            # model y south: N wall grille blows south (+y), S wall grille blows north (-y)
        dxm, dym, dzm = d
        L = math.sqrt(dxm * dxm + dym * dym + dzm * dzm)
        v = q / a
        if g.get('dir') is not None:
            return 'type fixedValue; value uniform (0 0 0); // DIR %s' % g['name']
        return 'type flowRateInletVelocity; volumetricFlowRate constant %.12e; extrapolateProfile false; value uniform (0 0 0);' % q
    def Uout(g):
        if g.get('pressure'):
            return 'type pressureInletOutletVelocity; value uniform (0 0 0);'
        return 'type flowRateInletVelocity; volumetricFlowRate constant %.12e; extrapolateProfile false; value uniform (0 0 0);' % (-g['cfm'] * 0.000471947)
    def Pout(g):
        if g.get('pressure'):
            return 'type fixedValue; value uniform 0;'
        return 'type fixedFluxPressure; rho rhok; value uniform 0;'
    flds = {
        'U': ('volVectorField', '[0 1 -1 0 0 0 0]', 'uniform (0 0 0)', bf('type noSlip;', Uin, Uout)),
        'T': ('volScalarField', '[0 0 0 1 0 0 0]', 'uniform %.3f' % T0,
              bf('type zeroGradient;', lambda g: 'type fixedValue; value uniform %.3f;' % (T0 + dT),
                 lambda g: 'type inletOutlet; inletValue uniform %.3f; value uniform %.3f;' % (T0, T0))),
        'age': ('volScalarField', '[0 0 1 0 0 0 0]', 'uniform 0',
                bf('type zeroGradient;', lambda g: 'type fixedValue; value uniform 0;',
                   lambda g: 'type inletOutlet; inletValue uniform 0; value uniform 0;')),
        'k': ('volScalarField', '[0 2 -2 0 0 0 0]', 'uniform 1e-4',
              bf('type kqRWallFunction; value uniform 1e-4;',
                 lambda g: 'type turbulentIntensityKineticEnergyInlet; intensity 0.10; value uniform 1e-3;',
                 lambda g: 'type inletOutlet; inletValue uniform 1e-4; value uniform 1e-4;')),
        'epsilon': ('volScalarField', '[0 2 -3 0 0 0 0]', 'uniform 1e-5',
                    bf('type epsilonWallFunction; value uniform 1e-5;',
                       lambda g: 'type turbulentMixingLengthDissipationRateInlet; mixingLength %.4f; value uniform 1e-4;' % (0.07 * g['size'][1] * IN),
                       lambda g: 'type inletOutlet; inletValue uniform 1e-5; value uniform 1e-5;')),
        'nut': ('volScalarField', '[0 2 -1 0 0 0 0]', 'uniform 0',
                bf('type nutkWallFunction; value uniform 0;', lambda g: 'type calculated; value uniform 0;',
                   lambda g: 'type calculated; value uniform 0;')),
        'alphat': ('volScalarField', '[0 2 -1 0 0 0 0]', 'uniform 0',
                   bf('type alphatJayatillekeWallFunction; Prt 0.85; value uniform 0;', lambda g: 'type calculated; value uniform 0;',
                      lambda g: 'type calculated; value uniform 0;')),
        'p_rgh': ('volScalarField', '[0 2 -2 0 0 0 0]', 'uniform 0',
                  bf('type fixedFluxPressure; rho rhok; value uniform 0;', lambda g: 'type fixedFluxPressure; rho rhok; value uniform 0;',
                     Pout)),
        'p': ('volScalarField', '[0 2 -2 0 0 0 0]', 'uniform 0',
              bf('type calculated; value uniform 0;', lambda g: 'type calculated; value uniform 0;',
                 lambda g: 'type calculated; value uniform 0;')),
    }
    for f, (cls, dim, internal, b) in flds.items():
        w(out + '/0.orig/' + f, HDR % (cls, f) + 'dimensions %s;\ninternalField %s;\n%s' % (dim, internal, b))

    # heat sources: written after the mesh exists (need cell centres), see zones.py
    srcs = spec.get('sources', [])
    fo = ''
    for s in srcs:
        su = s['W'] / (1.2 * 1005.0)                   # K m3 / s
        fo += '%s { type scalarSemiImplicitSource; enabled true; scalarSemiImplicitSourceCoeffs { selectionMode cellZone; cellZone %s; volumeMode absolute; injectionRateSuSp { T (%.6e 0); } } }\n' % (s['name'], s['name'], su)
    from fans import fvoptions as fan_fo
    fo += fan_fo(spec)
    w(out + '/constant/fvOptions', HDR % ('dictionary', 'fvOptions') + fo)

    w(out + '/Allrun', textwrap.dedent('''\
    #!/bin/bash
    set -e
    cd "$(dirname "$0")"
    OFP=${OF_PREFIX:-}
    export WM_PROJECT_DIR=$OFP/usr/share/openfoam FOAM_ETC=$OFP/usr/share/openfoam/etc
    if [ -n "$OFP" ]; then
      export PATH=$OFP/usr/bin:$PATH
      export LD_LIBRARY_PATH=$OFP/usr/lib:$OFP/usr/lib/x86_64-linux-gnu:$OFP/usr/lib/x86_64-linux-gnu/openmpi/lib:${LD_LIBRARY_PATH:-}
    fi
    PY=${PYTHON:-python3}
    NP=${NP:-@NP@}
    blockMesh > log.blockMesh
    $PY @D@/keep.py . > log.keep
    subsetMesh keep -patch walls -overwrite > log.subsetMesh
    rm -f cellgeo.npz constant/polyMesh/sets/keep
    topoSet -dict system/topoSetDict.patch > log.topoSet.patch
    createPatch -overwrite > log.createPatch
    rm -rf 0 && cp -r 0.orig 0
    $PY @D@/fixdir.py . > log.fixdir
    $PY @D@/meshgeo.py . > log.meshgeo
    $PY @D@/zones.py . > log.zones
    $PY @D@/rad.py . init > log.radinit
    setsToZones -noFlipMap > log.setsToZones
    checkMesh > log.checkMesh || true
    [ -n "$MESHONLY" ] && exit 0
    solve() {
      if [ "$NP" -gt 1 ]; then
        decomposePar -force -latestTime > log.decomposePar 2>&1
        mpirun --allow-run-as-root --oversubscribe -np $NP buoyantBoussinesqSimpleFoam -parallel >> log.solver 2>&1
        reconstructPar -newTimes > log.reconstructPar 2>&1
        rm -rf processor*
      else
        buoyantBoussinesqSimpleFoam >> log.solver 2>&1
      fi
    }
    # radiation (rad.py) is switched on after a first pass and updated between passes
    END=@N0@; sed -i "s/endTime [0-9]*;/endTime $END;/" system/controlDict
    solve
    for p in $(seq 1 @PASSES@); do
      $PY @D@/rad.py . >> log.rad
      END=$((END + @M@)); sed -i "s/endTime [0-9]*;/endTime $END;/" system/controlDict
      solve
    done
    $PY @D@/age.py . > log.age 2>&1
    $PY @D@/metrics.py . > metrics.txt
    ''').replace('@NP@', str(spec.get('np', 4))).replace('@D@', os.path.dirname(os.path.abspath(__file__)))
         .replace('@N0@', str(int(niter * 0.4))).replace('@PASSES@', str(spec.get('passes', 5))).replace('@M@', str(int(niter * 0.12))))
    os.chmod(out + '/Allrun', 0o755)


if __name__ == '__main__':
    spec = json.load(open(sys.argv[1]))
    out = sys.argv[2] if len(sys.argv) > 2 else spec['name']
    build(spec, out)
    print('wrote', out)
