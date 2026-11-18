#!/usr/bin/env bash
# Everything behind the paper, in the order in which it was run. CPU only.
# Meant for a many-core server (the paper used 128-thread machines; see README, "Cost").
#
#   JOBS=<cores minus 4> nohup bash reproduce_paper.sh > reproduce_launcher.log 2>&1 &
#
set -euo pipefail
cd "$(dirname "$0")"
export JOBS="${JOBS:-$(( $(nproc) > 8 ? $(nproc) - 4 : $(nproc) ))}"
bash run_all.sh --full || true     # first run; its sanity check reports the nine designs left to the second run
bash run_second.sh                 # second run: nine large designs, ablation under the bound, DRAT, summary
bash run_wsens.sh                  # register-cost sensitivity
bash run_sec_recheck.sh            # SEC re-run of all undecided items on the (now idle) machine
bash run_link.sh                   # link certificates for the last step of every certificate chain
.venv/bin/python scripts/final_redo.py --from-link results/link/full_link_cert.csv --list config/final_redo_list.csv --jobs 1 --list-only
bash run_final_redo.sh             # redo the last step of the results the link step could not close
.venv/bin/python scripts/merge_final.py --config full
bash analysis/make_all.sh          # tables, numbers and figures of the paper from results/
