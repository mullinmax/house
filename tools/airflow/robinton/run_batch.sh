#!/bin/bash
# Generate and run the named cases serially each, JOBS at a time, niced. Results land in results/<case>/.
#   OF_PREFIX=/cache/cfd/of1912 PYTHON=/path/to/python JOBS=20 bash run_batch.sh case1 case2 ...
set -u
HERE=$(cd "$(dirname "$0")/.." && pwd)
RUNS=${RUNS:-$HERE/runs}
JOBS=${JOBS:-16}
PY=${PYTHON:-python3}
mkdir -p "$RUNS" "$HERE/results"
$PY "$HERE/make_specs.py"
one() {
  c=$1
  rm -rf "$RUNS/$c"
  $PY "$HERE/gen_case.py" "$HERE/specs/$c.json" "$RUNS/$c" > /dev/null
  NP=1 nice -n 10 "$RUNS/$c/Allrun" > "$RUNS/$c/log.allrun" 2>&1
  $PY "$HERE/export_results.py" "$RUNS/$c" "$HERE/results/$c" >> "$RUNS/$c/log.allrun" 2>&1
  $PY "$HERE/export_grid.py" "$RUNS/$c" "$HERE/results/$c" >> "$RUNS/$c/log.allrun" 2>&1
  echo "$c rc=$? $(date +%T)"
}
export -f one; export HERE RUNS PY OF_PREFIX PYTHON
printf '%s\n' "$@" | xargs -P "$JOBS" -I{} bash -c 'one {}'
