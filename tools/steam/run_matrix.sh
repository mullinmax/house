#!/bin/bash
# Run the steam matrix on a shared many-core box: two batches at 7.5 cm, then a two case grid check at 5 cm.
#
#   tmux new -d -s steam 'nice -n 10 tools/steam/run_matrix.sh 2>&1 | tee runs/driver.log'
#
# Each 7.5 cm case gets 2 OpenMP threads pinned to 2 physical cores of one NUMA node (unpinned or oversubscribed
# runs were about twice as slow here). Cores that are busy when a batch starts are left alone. Finished cases are
# skipped, so the script can be started again after an interruption (a half finished case starts over).
# Environment: FDS_VARS (FDS6VARS.sh of the FDS install), RUNS, RUNS_5CM, SKIP_5CM=1 to leave the grid check out.
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
RUNS=${RUNS:-$repo/runs}
RUNS_5CM=${RUNS_5CM:-$repo/runs_5cm}
source "${FDS_VARS:-/storage/cache/fds/bin/FDS6VARS.sh}"

# Idle physical cores, one line each: "node cpu busy%" (cpu = first hardware thread, busy = the busier of its threads
# over a 3 s sample), least busy first. Cores busier than 25 % are left out.
idle_cores() {
  local a b
  a=$(grep '^cpu[0-9]' /proc/stat); sleep 3; b=$(grep '^cpu[0-9]' /proc/stat)
  { echo "$a"; echo ---; echo "$b"; } | awk '
    /^---/ { second = 1; next }
    { tot = 0; for (i = 2; i <= 9; i++) tot += $i; idle = $5 + $6
      if (!second) { t0[$1] = tot; i0[$1] = idle } else { d = tot - t0[$1]; busy[$1] = d > 0 ? 100 * (1 - (idle - i0[$1]) / d) : 0 } }
    END { for (c in busy) print substr(c, 4), busy[c] }' | sort -n > /tmp/steam_busy.$$
  for d in /sys/devices/system/cpu/cpu[0-9]*; do
    c=${d##*cpu}
    sib=$(tr ',-' '  ' < "$d/topology/thread_siblings_list")
    [ "${sib%% *}" = "$c" ] || continue                 # count each physical core once
    node=$(basename "$(ls -d "$d"/node* 2>/dev/null | head -n 1)"); node=${node#node}
    worst=0
    for s in $sib; do
      v=$(awk -v s="$s" '$1 == s { printf "%d", $2 }' /tmp/steam_busy.$$)
      [ "${v:-0}" -gt "$worst" ] && worst=$v
    done
    [ "$worst" -le 25 ] && echo "${node:-0} $c $worst"
  done | sort -k3,3n -k2,2n
  rm -f /tmp/steam_busy.$$
}

finished() { grep -a -q 'completed successfully' "$1" 2>/dev/null; }

# run_batch NAME THREADS DIR CASE...   (THREADS cores per case, all on one NUMA node)
run_batch() {
  local name=$1 nth=$2 dir=$3; shift 3
  local todo=() c
  for c in "$@"; do finished "$dir/$c/$c.out" && echo "$name: $c already finished, skipped" || todo+=("$c"); done
  echo "=== $name: $(date '+%F %T')  load $(cut -d' ' -f1-3 /proc/loadavg)  cases: ${todo[*]:-none}"
  [ ${#todo[@]} -eq 0 ] && return 0
  local cores; cores=$(idle_cores)
  local n0=() n1=()
  while read -r node cpu busy; do [ "$node" = 0 ] && n0+=("$cpu") || n1+=("$cpu"); done <<< "$cores"
  echo "$name: idle physical cores: node0 ${#n0[@]}, node1 ${#n1[@]}; need $(( ${#todo[@]} * nth ))"
  local pids=() i0=0 i1=0 set_
  for c in "${todo[@]}"; do
    # take the cores from the node that has more idle ones left
    if [ $(( ${#n0[@]} - i0 )) -ge $(( ${#n1[@]} - i1 )) ]; then set_=("${n0[@]:$i0:$nth}"); i0=$((i0 + nth)); else set_=("${n1[@]:$i1:$nth}"); i1=$((i1 + nth)); fi
    while [ ${#set_[@]} -lt "$nth" ]; do
      echo "$name: not enough idle cores for $c, waiting 5 min"; sleep 300
      cores=$(idle_cores); n0=(); n1=(); i0=0; i1=0
      while read -r node cpu busy; do [ "$node" = 0 ] && n0+=("$cpu") || n1+=("$cpu"); done <<< "$cores"
      if [ ${#n0[@]} -ge ${#n1[@]} ]; then set_=("${n0[@]:0:$nth}"); i0=$nth; else set_=("${n1[@]:0:$nth}"); i1=$nth; fi
    done
    local list; list=$(IFS=,; echo "${set_[*]}")
    ( cd "$dir/$c" || exit 1
      ls | grep -v "^$c.fds$" | xargs -r rm -f        # clear a partial earlier run
      if [ "$(grep -c '^&MESH' "$c.fds")" -gt 1 ]; then
        exec env OMP_NUM_THREADS=1 I_MPI_PIN_PROCESSOR_LIST="$list" mpiexec -n "$(grep -c '^&MESH' "$c.fds")" fds "$c.fds" > "$c.log" 2>&1
      else
        exec taskset -c "$list" env OMP_NUM_THREADS="$nth" OMP_PROC_BIND=true fds_openmp "$c.fds" > "$c.log" 2>&1
      fi ) &
    pids+=($!)
    echo "$name: $c  pid $!  cpus $list"
    sleep 1
  done
  local p rc=0
  for p in "${pids[@]}"; do wait "$p" || rc=1; done
  for c in "${todo[@]}"; do finished "$dir/$c/$c.out" || { echo "$name: $c DID NOT FINISH (see $dir/$c/$c.log)"; rc=1; }; done
  echo "=== $name ended $(date '+%F %T') (status $rc)"
  return 0
}

mkdir -p "$RUNS"
[ -d "$RUNS/FVb0" ] || python3 "$here/gen_fds.py" "$RUNS" --cell 0.075 > /dev/null
boost=(); normal=()
for d in "$RUNS"/*/; do c=$(basename "$d"); case $c in ??b?) boost+=("$c");; ??n?) normal+=("$c");; esac; done

run_batch batch1 2 "$RUNS" "${boost[@]}";  date '+%F %T' > "$RUNS/BATCH1_DONE"
run_batch batch2 2 "$RUNS" "${normal[@]}"; date '+%F %T' > "$RUNS/BATCH2_DONE"

if [ "${SKIP_5CM:-0}" != 1 ]; then
  # grid check: the same two cases at 5 cm, 4 meshes with one MPI process each (faster here than 4 OpenMP threads)
  [ -d "$RUNS_5CM/FVb0" ] || python3 "$here/gen_fds.py" "$RUNS_5CM" --cell 0.05 --nmesh 4 FVb0 HGb0 > /dev/null
  run_batch grid5cm 4 "$RUNS_5CM" FVb0 HGb0; date '+%F %T' > "$RUNS_5CM/GRID_DONE"
fi
echo "all done $(date '+%F %T')"
