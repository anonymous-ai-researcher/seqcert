"""Run SeqCert on one sequential AIGER file and keep every certificate.

  python scripts/seqcert_run.py <in.aig> <out dir> [--config full] [--bound 0.7] [--rounds 3]

Uses the stage 2 parameters of the given configuration (default: config/full.json, the
paper) and the main rule set (23 rules, inductive merges, certified dc2 after every round).
The input must have a defined reset state (every register starts at 0 or 1).
Writes into <out dir>, for rounds r0, r1, ... and the last round (no round tag):
  *.cert.json   certificate of the round          *.cert.aig  circuit written by the checker
  *.comb.json   certificate of the dc2 step       *.dc2.aig   circuit after the certified dc2
  *.clean.aig   final result
and prints the measurements of the run (the columns of stage2_egraph.csv, see docs/DATA.md).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_config  # noqa: E402
import stage2  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("aig")
    ap.add_argument("outdir")
    ap.add_argument("--config", default="full")
    ap.add_argument("--bound", type=float, default=None,
                    help="clock-period bound of the last round as a factor of its input AND depth")
    ap.add_argument("--rounds", type=int, default=None)
    ap.add_argument("--ruleset", default="comb+retime+ind",
                    help="comb+retime+ind (default, the main configuration), comb+retime or comb")
    ap.add_argument("--sec", action="store_true", help="also run dsec, pdr and dprove on the result")
    a = ap.parse_args()
    s2 = dict(load_config(a.config)["stage2"])
    if a.rounds is not None:
        s2["seqcert_rounds"] = a.rounds
    if not a.sec:
        s2["sec_engines"] = []
    os.makedirs(a.outdir, exist_ok=True)
    name = os.path.splitext(os.path.basename(a.aig))[0]
    task = {"cfg": s2, "src": os.path.abspath(a.aig), "ruleset": a.ruleset,
            "tmp": os.path.abspath(a.outdir), "circuit": name, "init": "given"}
    if a.bound is not None:
        task["period"] = -a.bound
    row = stage2.run_one(task)
    keep = ["status", "rounds", "total_time", "raw_lat", "raw_and", "dc2_lat", "dc2_and", "dc2_lev",
            "dc2_map_area", "dc2_map_delay", "period", "orig_depth", "out_depth", "ex_status",
            "cert_verdict", "cert_check_time", "cert_steps", "cert_bytes", "dc2_certified",
            "cert_same_as_output", "verify", "path"]
    print(json.dumps({k: row[k] for k in keep if k in row}, indent=1))
    return 0 if row.get("status") == "OK" and row.get("cert_verdict") == "ACCEPT" else 1


if __name__ == "__main__":
    sys.exit(main())
