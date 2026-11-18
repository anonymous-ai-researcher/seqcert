#!/usr/bin/env bash
# Second run of the paper (extended version, Appendix "Experimental Setup", paragraph "Runs").
# Run it in the directory of a finished `bash run_all.sh --full` (needs results/full and work/full).
#
#   JOBS=<cores minus 4> nohup bash run_second.sh > run_second_launcher.log 2>&1 &
#
# 1. reruns stages 0-3 for the nine large designs on which the first run's limit of 600 s
#    for the inductive invariant left no inductive merges (config/big.json, written by
#    scripts/make_patch_config.py), with the limits of config/full.json;
# 2. merges them into results/full (first-run files kept as *.csv.run1);
#    runs clock-period-bounded extraction without retiming rules on all circuits
#    (config/pabl.json) and merges it as well;
# 3. reruns stage 3c (Yosys flows);
# 4. re-checks every dc2 certificate of work/full with the checker;
# 5. reruns stage 4b (DRAT), the summary and the sanity check.
set -euo pipefail
cd "$(dirname "$0")"
export JOBS="${JOBS:-$(nproc 2>/dev/null || echo 2)}"
PY=.venv/bin/python
[ -d results/full ] && [ -d work/full ] || { echo 'results/full or work/full missing: run "bash run_all.sh --full" first'; exit 2; }
LOG=results/full/run_second.log
{
  echo "second run started $(date -Is) jobs=${JOBS}"
  t0=$(date +%s)
  $PY scripts/make_patch_config.py
  mkdir -p results/big
  echo "== big: stage 0";  $PY scripts/prep_benchmarks.py --config big
  echo "== big: stage 1";  $PY scripts/stage1.py --config big --jobs "$JOBS"
  echo "== big: stage 2";  $PY scripts/stage2.py --config big --jobs "$JOBS"
  echo "== big: stage 3";  $PY scripts/stage3.py --config big --jobs "$JOBS"
  echo "== merge into full"; $PY scripts/merge_results.py --base full --patch big
  echo "== pabl: period-constrained extraction without retiming rules (all circuits)"
  mkdir -p results/pabl
  cp results/full/benchmarks.csv results/pabl/benchmarks.csv
  $PY scripts/stage2.py --config pabl --jobs "$JOBS"
  $PY scripts/merge_results.py --base full --patch pabl
  echo "== full: stage 3c (Yosys)"
  [ -f results/full/stage3_yosys.csv ] && [ ! -f results/full/stage3_yosys.csv.run1 ] && \
    mv results/full/stage3_yosys.csv results/full/stage3_yosys.csv.run1
  $PY scripts/yosys_hazard.py --config full --jobs "$JOBS"
  echo "== full: re-check dc2 certificates"; $PY scripts/recheck_comb.py --config full --jobs "$JOBS"
  echo "== full: stage 4b (DRAT)"
  [ -f results/full/stage4_drat.csv ] && [ ! -f results/full/stage4_drat.csv.run1 ] && \
    mv results/full/stage4_drat.csv results/full/stage4_drat.csv.run1
  $PY scripts/drat_check.py --config full --jobs "$JOBS"
  echo "== summary"; $PY scripts/summarize.py --config full
  echo "second run wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee -a "$LOG"
echo; echo "== sanity check"
$PY scripts/check_results.py --config full | tee -a "$LOG"
