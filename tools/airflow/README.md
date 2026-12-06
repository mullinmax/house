# Room airflow check (OpenFOAM)

Steady buoyant RANS (buoyantBoussinesqSimpleFoam, RNG k-epsilon, OpenFOAM v1912) of single rooms to compare how well
the supply air mixes where people are, heating and cooling, for the register layout as drawn and for alternatives.

- `make_specs.py` writes one JSON spec per case (room box, grilles, heat sources, occupied zone) into `specs/`.
- `gen_case.py spec.json dir` builds the OpenFOAM case; `dir/Allrun` meshes, solves and scores it.
- Mesh: orthogonal 2 in cells (3 in for the living room), the vaulted ceiling cut as stair steps.
- Supplies: the cfm through the grille's free area (72% of the core); returns at fixed cfm; door undercuts and door gaps
  are pressure outlets that take the rest.
- Heat: what the supply air brings at 25 F over (heating) or 20 F under (cooling) the room, taken out or put in at
  the windows, outside walls, roof, slab edge, people and electronics, so the room balances while the unit runs.
- Radiation: `rad.py` trades heat between the room's surfaces (floor, ceiling, walls) by the mean radiant temperature
  method at 5.2 W/m2K, switched on after the first 40% of the iterations and updated five times. Without it a heated
  room stratifies far more than real rooms do.
- `metrics.py`: occupied zone (ankle to standing head, 1 ft off inside walls, 3.3 ft off outside walls) temperature,
  head to ankle difference, air speed, share of space over 50 fpm, ADPI, and mean age of air (air change effectiveness).
- `export_results.py` packs metrics and a few slices into `results/<case>/`.

Age of air comes from a second steady scalarTransportFoam run with a constant (room average) turbulent diffusivity:
this build's function objects crash (dictionary digest bug in the Ubuntu 24.04 package), so the solver runs without them.

On Robinton: `bash robinton/setup_openfoam.sh /cache/cfd/of1912`, then
`OF_PREFIX=/cache/cfd/of1912 JOBS=18 bash robinton/run_batch.sh <case names>`.
- `export_grid.py`: velocity and temperature averaged into 6 in boxes (`results/<case>/grid.npz`, about 100 kB) for the
  walkthrough's Air mixing layer. Run it on an old case with `python3 export_grid.py runs/<case> results/<case>`.

Layouts in `make_specs.py`: V as drawn (high supply, low return), H both high (horizontal), L smaller high supply
aimed 15 deg up, S swapped (low supply in the return stack aimed 20 deg up, high return), W study with its high return
shut (winter).
