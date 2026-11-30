#!/bin/zsh
# Stop G-Earth and every extension JVM it started (also orphaned ones with parent pid 1).
# Matches only processes whose executable (first argument) is a "java" binary, so shells are
# never hit. Use --dry-run to list the processes without stopping them.
set -u

dry_run=0
[[ "${1:-}" == "--dry-run" ]] && dry_run=1

# -ww: never truncate the command line (comm/args columns are cut otherwise).
pids=($(ps -axww -o pid=,args= | awk '
  $2 ~ /\/java$/ && ($0 ~ /G-Earth-runnable\.jar/ || $0 ~ /\/G-Earth\/Extensions\// || $0 ~ / -p 909[0-9]( |$)/) {print $1}'))

if (( ${#pids} == 0 )); then
  echo "No G-Earth Java processes."
  exit 0
fi

if (( dry_run )); then
  ps -ww -o pid=,ppid=,args= -p "${(j:,:)pids}" | cut -c1-160
  exit 0
fi

echo "Stopping: ${pids[*]}"
kill "${pids[@]}" 2>/dev/null
for i in {1..15}; do
  alive=()
  for p in "${pids[@]}"; do kill -0 "$p" 2>/dev/null && alive+=("$p"); done
  (( ${#alive} == 0 )) && { echo "Stopped."; exit 0; }
  sleep 1
done
echo "Still running after 15 s: ${alive[*]} (check them before you use kill -9)." >&2
exit 1
