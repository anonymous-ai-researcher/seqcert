#!/usr/bin/env bash
# Redo the final step of the results listed in config/final_redo_list.csv from the circuit
# written by the checker (see scripts/final_redo.py).
# Run in the existing run directory (the one with results/full, work/ and .venv).
#
#   nohup bash run_final_redo.sh > final_redo_launcher.log 2>&1 &
#
# CPU only. Reads the files of the earlier runs and never changes them; writes only into
# work/final/ and results/final/ (both new). JOBS defaults to
# min(16, nproc - 4 - ceil(1-min load)), at least 2. Set JOBS=<n> to override.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -f results/full/stage2_egraph.csv ] && [ -f results/full/benchmarks.csv ] || { echo "results/full missing: wrong directory"; exit 2; }
[ -f scripts/stage2.py ] && [ -f scripts/certcheck.py ] && [ -f scripts/common.py ] || { echo "scripts/ missing: wrong directory"; exit 2; }
$PY -c "import pysat" || { echo "python environment does not run here"; exit 3; }
third_party/abc/abc -c "quit" >/dev/null 2>&1 || { echo "abc binary does not run here"; exit 3; }
for d in results/final work/final; do
  if [ -d "$d" ]; then n=1; while [ -e "${d}_v$n" ]; do n=$((n+1)); done; mv "$d" "${d}_v$n"; fi
done
NPROC=$(nproc); LOAD1=$(cut -d' ' -f1 /proc/loadavg)
AUTO=$($PY -c "import math; print(max(2, min(16, $NPROC - 4 - math.ceil($LOAD1))))")
JOBS="${JOBS:-$AUTO}"
mkdir -p results/final
LOG=results/final/run.log
{
  echo "final redo started $(date -Is) nproc=${NPROC} load1=${LOAD1} jobs=${JOBS}"
  md5sum scripts/certcheck.py scripts/stage2.py scripts/common.py scripts/final_redo.py config/final_redo_list.csv
  t0=$(date +%s)
  $PY scripts/final_redo.py --list config/final_redo_list.csv --jobs "$JOBS" || true
  echo "final redo wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee "$LOG"
echo
echo "=== summary ==="
grep -E "^CHECK:" results/final/FINAL_REDO.md || echo "CHECK: MISSING"
tar czf seqcert_final_redo_results.tar.gz results/final
echo "done: seqcert_final_redo_results.tar.gz"
