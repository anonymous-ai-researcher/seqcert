"""Stage 4b: re-check certificates with DRAT-verified SAT answers.

The checker's SAT queries (inductive invariants and combinational certificates
of dc2 steps) are normally answered by a SAT solver that is then part of the
trusted base. With DRAT_TRIM set, every UNSAT answer must come with a DRAT
refutation that drat-trim verifies, so the solver leaves the trusted base.
This stage re-checks a sample of certificates in that mode and records the
verdict and the extra time. Output: stage4_drat.csv. Skipped when drat-trim
was not built by setup.sh.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, ROOT, WORK, jobs_default, load_config, log, parallel_map, \
    run_cmd, write_csv  # noqa: E402

CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certcheck.py")
DRAT = os.path.join(ROOT, "third_party", "drat-trim", "drat-trim")


def one(t: dict) -> dict:
    row = {"certificate": os.path.basename(t["path"])}
    for mode in ("solver", "drat"):
        env = dict(os.environ)
        if mode == "drat":
            env["DRAT_TRIM"] = DRAT
        else:
            env.pop("DRAT_TRIM", None)
        r = run_cmd([sys.executable, CHECK, t["path"]], t["timeout"], env=env)
        try:
            rep = json.loads(r["out"].strip().splitlines()[-1])
        except Exception:
            rep = {"verdict": "TIMEOUT" if r["timeout"] else "ERROR"}
        row[f"{mode}_verdict"] = rep.get("verdict")
        row[f"{mode}_time"] = round(r["time"], 3)
        row[f"{mode}_queries"] = rep.get("queries")
        row[f"{mode}_drat_verified"] = rep.get("drat_verified")
        if rep.get("reason"):
            row[f"{mode}_reason"] = rep["reason"][:120]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s = cfg.get("stage4_drat")
    if not s or not os.path.exists(DRAT):
        log("stage4b (DRAT): skipped (" + ("not configured" if not s else "drat-trim not built") + ")")
        return
    pool = sorted(glob.glob(os.path.join(WORK, args.config, "stage2", "*comb+retime+ind.cert.json")) +
                  glob.glob(os.path.join(WORK, args.config, "stage2", "*comb+retime+ind.comb.json")))
    rng = random.Random(cfg.get("seed", 2027))
    pick = sorted(rng.sample(pool, min(len(pool), s["certificates"])))
    log(f"stage4b: {len(pick)} certificates checked with and without DRAT")
    rows = parallel_map(one, [{"path": p, "timeout": s.get("timeout", 3600)} for p in pick],
                        args.jobs, "stage4-drat")
    write_csv(os.path.join(RESULTS, args.config, "stage4_drat.csv"), [r for r in rows if r])
    log("stage4b done")


if __name__ == "__main__":
    main()
