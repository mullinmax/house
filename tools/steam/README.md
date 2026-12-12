# Shower steam study (FDS)

Does a ceiling exhaust at the shower entry (a slot or a standard grille) keep steam out of the rest of the bath
better than the round valve over the shower? `gen_fds.py` writes one NIST FDS input per four-letter case
(opening F/H, exhaust V/S/G, ERV speed n/b, blower 0/1; see its docstring), 24 cases in all.

## 1. Install FDS (no root needed)

Download the Linux bundle `FDS-x.y.z_SMV-..._lnx.sh` from https://github.com/firemodels/fds/releases into an empty
directory, read it, then run it and give it an install directory (the scripts here assume `/storage/cache/fds`):

    printf '\n/storage/cache/fds\ny\n' | bash FDS-6.11.2_SMV-6.11.3_lnx.sh
    source /storage/cache/fds/bin/FDS6VARS.sh

Checked with FDS 6.11.2. Use `fds_openmp` for OpenMP runs; the plain `fds` binary is single threaded per MPI process.

## 2. Generate

    python3 tools/steam/gen_fds.py runs --cell 0.075            # all 24 cases, 10 min shower + 5 min after
    python3 tools/steam/gen_fds.py runs_test --cell 0.10 --t-shower 60 --t-after 30 FSb1 HVn0     # quick test

## 3. Run

One case by hand, in its own directory:

    cd runs/FVb0 && OMP_NUM_THREADS=2 nice -n 10 fds_openmp FVb0.fds > FVb0.log 2>&1

The whole matrix on a shared many-core machine (two batches of 12, then FVb0 and HGb0 again at 5 cm as a grid check):

    tmux new -d -s steam 'nice -n 10 tools/steam/run_matrix.sh 2>&1 | tee runs/driver.log'
    tools/steam/status.sh runs          # simulated time against end time for every case
    python3 tools/steam/check_run.py runs/FVb0      # vent flows, water evaporated, humidity peaks of one case

`run_matrix.sh` pins each case to two idle physical cores of one NUMA node; on a two socket machine unpinned or
oversubscribed runs took about twice as long. Rough cost at 7.5 cm: 35 to 40 thousand time steps per case.

## 4. Post-process

    uv venv /storage/cache/steam-venv
    uv pip install -p /storage/cache/steam-venv/bin/python fdsreader numpy matplotlib
    /storage/cache/steam-venv/bin/python tools/steam/post.py runs

writes `tools/steam/results/<case>/summary.json`, `section.png`, `ceiling.png`, and over all cases `summary.csv`,
`sheet_<speed>_<blower>.png`, `bath_vapour.png` and `mirror_rh.png`. It works on a partial set of cases.

## Reading the numbers

* The model has no condensation. Relative humidity above 100 % marks where fog or wet surfaces would form.
* Water that reaches the floor is removed (a drain), so the wet floor does not evaporate. In test runs the shower put
  about 0.3 to 0.35 kg of vapour into the air per 10 min, inside the 0.25 to 0.5 kg range of published figures.
* `vapour_out_through_opening_during_shower_kg` is all water vapour crossing the opening, net. The `above_ambient`
  figure takes off the room-humidity vapour that the net air flow carries, and is the one to compare between cases.
* `min_after_shower_until_bath_rh_under_60` is 0 when the bath mean never reached 60 %.
* The exhaust slot is one cell wide and the door undercut one cell tall, so both are wider than the real thing at the
  same volume flow.
