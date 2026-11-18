#!/usr/bin/env bash
# One command: setup (if needed) + all stages + summary + sanity check.
#
#   bash run_all.sh            # quick config (default; small and medium circuits)
#   bash run_all.sh --smoke    # installation test on seven tiny circuits (about 45 minutes on 2 cores)
#   bash run_all.sh --full     # full config, meant for a many-core server
#   JOBS=64 bash run_all.sh --full   # choose parallelism (default: all cores)
#
# Results: results/<config>/SUMMARY.md (+ CSV files and figures).
set -euo pipefail
cd "$(dirname "$0")"
CONFIG=quick
for a in "$@"; do
  case "$a" in
    --smoke) CONFIG=smoke ;;
    --quick) CONFIG=quick ;;
    --full)  CONFIG=full ;;
    --config=*) CONFIG="${a#--config=}" ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option $a"; exit 2 ;;
  esac
done
export JOBS="${JOBS:-$(nproc 2>/dev/null || echo 2)}"
PY=.venv/bin/python
LOG="results/${CONFIG}/run.log"

bash setup.sh
mkdir -p "results/${CONFIG}"
{
  echo "config=${CONFIG} jobs=${JOBS} started $(date -Is)"
  t0=$(date +%s)
  echo; echo "== stage 0: benchmark preparation"
  $PY scripts/prep_benchmarks.py --config "$CONFIG"
  echo; echo "== stage 0b: stream validity of every e-graph rule (Lemma 2)"
  $PY scripts/check_rules.py | tee "results/${CONFIG}/rules_check.txt"
  echo; echo "== stage 1: ABC ceiling + verification bottleneck"
  $PY scripts/stage1.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== stage 2: sequential e-graph prototype"
  $PY scripts/stage2.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== stage 3: reset hazards in ABC retiming + register-bounded chains"
  $PY scripts/stage3.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== stage 3c: Yosys sequential flows (skipped if yosys is not installed)"
  $PY scripts/yosys_hazard.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== stage 4: mutation testing of the certificate checker"
  $PY scripts/mutate.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== stage 4b: certificates with DRAT-verified SAT answers (skipped without drat-trim)"
  $PY scripts/drat_check.py --config "$CONFIG" --jobs "$JOBS"
  echo; echo "== summary"
  $PY scripts/summarize.py --config "$CONFIG"
  echo "total wall time: $(( $(date +%s) - t0 )) s"
} 2>&1 | tee "$LOG"

echo; echo "== sanity check"
$PY scripts/check_results.py --config "$CONFIG" | tee -a "$LOG"
echo; echo "Done. Open results/${CONFIG}/SUMMARY.md"
