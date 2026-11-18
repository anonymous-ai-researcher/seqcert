#!/usr/bin/env bash
# Link certificates for every accepted result certificate (see scripts/link_cert.py).
# Run in the existing run directory (the one with results/full, work/ and .venv).
#
#   nohup bash run_link.sh > link_launcher.log 2>&1 &
#
# CPU only. Version 3: also proves the registers and gates that ABC's cleanup removed. Reads the files of the earlier runs and never changes them; writes only
# into work/link/ and results/link/ (both new). JOBS defaults to
# min(16, nproc - 4 - ceil(1-min load)), at least 2. Set JOBS=<n> to override.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
CONFIGS="${CONFIGS:-full,wsens}"
[ -f results/full/stage2_egraph.csv ] || { echo "results/full missing: wrong directory"; exit 2; }
[ -f scripts/certcheck.py ] && [ -f scripts/aiger.py ] && [ -f scripts/induct.py ] || { echo "scripts/ missing: wrong directory"; exit 2; }
$PY -c "import pysat" || { echo "python environment does not run here"; exit 3; }
NPROC=$(nproc); LOAD1=$(cut -d' ' -f1 /proc/loadavg)
AUTO=$($PY -c "import math; print(max(2, min(16, $NPROC - 4 - math.ceil($LOAD1))))")
JOBS="${JOBS:-$AUTO}"
# keep the results of earlier versions of this step as results/link_vN, work/link_vN (own outputs of this step only)
for d in results/link work/link; do
  if [ -d "$d" ]; then n=1; while [ -e "${d}_v$n" ]; do n=$((n+1)); done; mv "$d" "${d}_v$n"; fi
done
mkdir -p results/link
LOG=results/link/run.log
{
  echo "link certificates started $(date -Is) nproc=${NPROC} load1=${LOAD1} jobs=${JOBS} configs=${CONFIGS}"
  md5sum scripts/certcheck.py scripts/aiger.py scripts/induct.py scripts/link_cert.py
  t0=$(date +%s)
  $PY scripts/link_cert.py --configs "$CONFIGS" --jobs "$JOBS" || true
  echo "link wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee "$LOG"
echo
echo "=== summary ==="
for f in results/link/*_LINK.md; do echo "$f: $(grep -E '^CHECK:' "$f" || echo 'CHECK: MISSING')"; done
tar czf seqcert_link_results.tar.gz results/link
echo "done: seqcert_link_results.tar.gz"
