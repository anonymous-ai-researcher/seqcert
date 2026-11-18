#!/usr/bin/env bash
# Re-run dsec, pdr and dprove (600 s each, as in the paper) on every SEC-undecided item
# (RQ2 chains, register-bounded chains, certified results) on an unloaded machine.
# Run it after run_all.sh --full and run_second.sh (needs results/full and work/).
#
#   nohup bash run_sec_recheck.sh > run_sec_recheck_launcher.log 2>&1 &
#
# CPU only, single-threaded ABC engines. JOBS is chosen automatically so that these runs
# plus the load already on the machine stay below the number of logical CPUs:
#   JOBS = min(60, nproc - 4 - ceil(current 1-min load)); refuses to start below 16.
# Set JOBS=<n> to override. Writes results/recheck/RECHECK.md.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -f results/full/stage1_verif.csv ] && [ -f results/full/stage2_egraph.csv ] || {
  echo "results/full missing: run run_all.sh --full and run_second.sh first"; exit 2; }
$PY -c "import pandas" || { echo "python environment does not run here"; exit 3; }
ABC=third_party/abc/abc
"$ABC" -c "quit" >/dev/null 2>&1 || { echo "abc binary does not run here"; exit 3; }

NPROC=$(nproc)
LOAD1=$(cut -d' ' -f1 /proc/loadavg)
AUTO=$($PY -c "import math; print(min(60, $NPROC - 4 - math.ceil($LOAD1)))")
if [ -z "${JOBS:-}" ] && [ "$AUTO" -lt 16 ]; then
  echo "machine too busy (nproc=$NPROC, load1=$LOAD1): fewer than 16 free CPUs; try later or set JOBS"; exit 4
fi
JOBS="${JOBS:-$AUTO}"
mkdir -p results/recheck
LOG=results/recheck/run.log
{
  echo "SEC recheck started $(date -Is) nproc=${NPROC} load1=${LOAD1} jobs=${JOBS}"
  lscpu | grep -E "Model name|Socket\(s\)|Core\(s\) per socket|Thread\(s\) per core|^CPU\(s\)" || true
  t0=$(date +%s)
  $PY scripts/make_recheck_list.py --src full --out recheck
  $PY scripts/sec_recheck.py --out recheck --jobs "$JOBS" --timeout 600 --expect 33,29,42
  echo "recheck wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee -a "$LOG"
grep -E "^CHECK:" results/recheck/RECHECK.md || echo "CHECK: MISSING"
