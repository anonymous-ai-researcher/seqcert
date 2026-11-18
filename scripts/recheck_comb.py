"""Re-check every combinational (dc2) certificate of a configuration with the
final checker (SAT sweeping in check_comb). Output: recheck_comb.csv.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, WORK, jobs_default, log, parallel_map, run_cmd, write_csv  # noqa: E402

CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certcheck.py")


def one(t: dict) -> dict:
    r = run_cmd([sys.executable, CHECK, t["path"]], t["timeout"])
    row = {"certificate": os.path.basename(t["path"]), "time": round(r["time"], 3)}
    try:
        rep = json.loads(r["out"].strip().splitlines()[-1])
    except Exception:
        rep = {"verdict": "TIMEOUT" if r["timeout"] else "ERROR"}
    row["verdict"] = rep.get("verdict")
    for k in ("pairs", "sat_pairs", "merges", "merge_queries", "check_time"):
        if k in rep:
            row[k] = rep[k]
    if rep.get("reason"):
        row["reason"] = str(rep["reason"])[:120]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="full")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    ap.add_argument("--timeout", type=float, default=3600)
    args = ap.parse_args()
    pool = sorted(glob.glob(os.path.join(WORK, args.config, "stage2", "*.comb.json")))
    log(f"recheck: {len(pool)} combinational certificates")
    rows = parallel_map(one, [{"path": p, "timeout": args.timeout} for p in pool], args.jobs,
                        "recheck-comb")
    write_csv(os.path.join(RESULTS, args.config, "recheck_comb.csv"), [r for r in rows if r])
    log("recheck done")


if __name__ == "__main__":
    main()
