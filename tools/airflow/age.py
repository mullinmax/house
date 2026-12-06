#!/usr/bin/env python3
"""Mean age of air: steady scalarTransportFoam on the final flow (phi), unit source everywhere, age 0 at supplies.
Diffusivity is constant: nu + room average nut / 0.7 (v1912's function objects crash in this build, so no
variable turbulent diffusivity)."""
import json, os, re, shutil, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from foamio import read_internal
from meshgeo import geometry
case = os.path.abspath(sys.argv[1])
J = json.load(open(os.path.join(case, 'case.json')))
times = sorted([d for d in os.listdir(case) if re.fullmatch(r'[\d.]+', d) and float(d) > 0], key=float)
t = times[-1]
C, V = geometry(case)
nut = read_internal(os.path.join(case, t, 'nut'), len(V))
DT = 1.5e-5 + float((nut * V).sum() / V.sum()) / 0.7
A = os.path.join(case, 'age')
shutil.rmtree(A, ignore_errors=True)
os.makedirs(A + '/constant'); os.makedirs(A + '/system'); os.makedirs(A + '/0')
os.symlink(os.path.join(case, 'constant', 'polyMesh'), A + '/constant/polyMesh')
H = 'FoamFile { version 2.0; format ascii; class %s; object %s; }\n'
open(A + '/constant/transportProperties', 'w').write(H % ('dictionary', 'transportProperties') + 'DT %.6e;\n' % DT)
open(A + '/constant/fvOptions', 'w').write(H % ('dictionary', 'fvOptions') +
    'unit { type scalarSemiImplicitSource; enabled true; scalarSemiImplicitSourceCoeffs { selectionMode all; volumeMode specific; injectionRateSuSp { T (1 0); } } }\n')
open(A + '/system/controlDict', 'w').write(H % ('dictionary', 'controlDict') +
    'application scalarTransportFoam; startFrom startTime; startTime 0; stopAt endTime; endTime 40; deltaT 1; writeControl timeStep; writeInterval 40; purgeWrite 1; writeFormat ascii; writePrecision 6; timeFormat general; functions {}\n')
open(A + '/system/fvSchemes', 'w').write(H % ('dictionary', 'fvSchemes') +
    'ddtSchemes { default steadyState; } gradSchemes { default Gauss linear; } divSchemes { default none; div(phi,T) bounded Gauss upwind; } laplacianSchemes { default Gauss linear limited 0.5; } interpolationSchemes { default linear; } snGradSchemes { default limited 0.5; }\n')
open(A + '/system/fvSolution', 'w').write(H % ('dictionary', 'fvSolution') +
    'solvers { T { solver GAMG; smoother GaussSeidel; tolerance 1e-9; relTol 0; } } SIMPLE { nNonOrthogonalCorrectors 0; }\n')
for f in ('U', 'phi'):
    shutil.copy(os.path.join(case, t, f), A + '/0/' + f)
src = open(os.path.join(case, '0.orig', 'age')).read().replace('object age;', 'object T;')
open(A + '/0/T', 'w').write(src)
ofp = os.environ.get('OF_PREFIX', '')
env = dict(os.environ, WM_PROJECT_DIR=ofp + '/usr/share/openfoam', FOAM_ETC=ofp + '/usr/share/openfoam/etc')
r = subprocess.run(['scalarTransportFoam'], cwd=A, env=env, capture_output=True, text=True)
open(A + '/log', 'w').write(r.stdout + r.stderr)
print('time', t, 'DT', DT, 'rc', r.returncode)
