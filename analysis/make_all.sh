#!/usr/bin/env bash
# Regenerates every table, number and data figure of the paper from results/ and checks them.
#   bash analysis/make_all.sh            (uses .venv if present, else python3)
# Output: analysis/out/{tab_*.tex,numbers.tex,PROVENANCE.md,gen_appendix.log,fig_*.pdf,verify_figures.log}
set -euo pipefail
cd "$(dirname "$0")/.."
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
OUT=analysis/out; mkdir -p "$OUT"
echo "== tables and numbers (every number quoted in the paper is asserted)"
$PY analysis/gen_appendix.py results/full results/wsens results/recheck . "$OUT" > "$OUT/gen_appendix.log"
sed 's/^/  /' "$OUT/gen_appendix.log"      # a failed assertion stops the script with the offending number
if [ -d analysis/expected ]; then
  for f in analysis/expected/*.tex; do cmp -s "$f" "$OUT/$(basename "$f")" || { echo "  DIFFERS from the paper: $(basename "$f")"; exit 1; }; done
  echo "  all generated files are identical to the ones typeset in the paper (analysis/expected)"
fi
echo "== figures"
for f in hazard qor cert; do $PY analysis/figures/fig_$f.py results/full "$OUT/fig_$f.pdf"; done
echo "== independent check of every number and data set in the figures"
$PY analysis/verify_figures.py results/full analysis/figures "$OUT" | tee "$OUT/verify_figures.log" | tail -3
