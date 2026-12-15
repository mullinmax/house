#!/bin/bash
# Progress of the FDS steam cases: simulated time against end time, read from each case's .out file.
#   status.sh [RUNS_DIR]     (default: the directory this script is in)
d=${1:-$(dirname "$0")}
for f in "$d"/*/*.fds; do
  c=$(basename "$f" .fds); o=${f%.fds}.out
  if [ ! -f "$o" ]; then printf '%-6s not started\n' "$c"; continue; fi
  end=$(grep -a -m1 'Simulation End Time' "$o" | awk '{print $NF}')
  now=$(grep -a 'Total Time:' "$o" | tail -n 1 | awk '{print $(NF-1)}')
  step=$(grep -a 'Time Step ' "$o" | tail -n 1 | awk '{print $3}')
  if grep -a -q 'completed successfully' "$o"; then st=done
  else
    st=STOPPED      # no fds process has this case directory as its working directory
    for p in $(pgrep -f "fds[a-z_]* $c.fds"); do
      [ "$(readlink /proc/$p/cwd)" -ef "$(dirname "$f")" ] && st=running
    done
  fi
  awk -v c="$c" -v n="${now:-0}" -v e="${end:-0}" -v s="${step:-0}" -v st="$st" \
    'BEGIN { printf "%-6s %8.1f / %6.0f s  %5.1f%%  step %7d  %s\n", c, n, e, (e > 0 ? 100 * n / e : 0), s, st }'
done
