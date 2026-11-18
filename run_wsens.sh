#!/usr/bin/env bash
# Register-cost sensitivity of extraction (w_reg in {1, 3, 4.25, 5.67}; paper: RQ3, last
# robustness sentence; extended version: table of register costs).
# Run it after run_all.sh --full and run_second.sh (needs results/full and work/bench).
#
#   JOBS=<cores minus 4> nohup bash run_wsens.sh > run_wsens_launcher.log 2>&1 &
#
# CPU only. Reruns SeqCert (3 rounds, certified) on all 120 instances for each register cost,
# without a bound and under the 0.7x clock-period bound, all on one machine; the main
# w_reg = 3 run (results/full) is reported as a reproducibility row.
# Writes results/wsens/WSENS.md.
set -euo pipefail
cd "$(dirname "$0")"
export JOBS="${JOBS:-$(nproc 2>/dev/null || echo 2)}"
PY=.venv/bin/python
[ -f results/full/stage2_egraph.csv ] && [ -f results/full/stage1_qor.csv ] || {
  echo "results/full missing: run run_all.sh --full and run_second.sh first"; exit 2; }
# check that the tools run on this machine first
$PY -c "import ortools, pysat, pandas" || { echo "python environment does not run here"; exit 3; }
SEQEGG=$(ls seqegg/target/release/seqegg 2>/dev/null || true)
[ -n "$SEQEGG" ] && "$SEQEGG" --help >/dev/null 2>&1 || "$SEQEGG" >/dev/null 2>&1 || true
ldd "$SEQEGG" 2>&1 | grep -q "not found" && { echo "seqegg binary does not run here"; exit 3; }
ABC=$(ls third_party/abc/abc 2>/dev/null || true)
[ -n "$ABC" ] && "$ABC" -c "quit" >/dev/null 2>&1 || { echo "abc binary does not run here"; exit 3; }
mkdir -p results/wsens
LOG=results/wsens/run.log
{
  echo "register-cost sensitivity started $(date -Is) jobs=${JOBS}"
  t0=$(date +%s)
  $PY scripts/make_wsens_config.py --base full --name wsens
  cp results/full/benchmarks.csv results/wsens/benchmarks.csv
  $PY scripts/stage2.py --config wsens --jobs "$JOBS"
  $PY scripts/wsens_summary.py --base full --sens wsens
  echo "wsens wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee -a "$LOG"
