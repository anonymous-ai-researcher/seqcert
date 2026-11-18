"""List every SEC-undecided item of the paper for re-verification.

Reads results/<src>/ (default results/full, the merged results of the first and second run) and writes
results/recheck/recheck_items.csv with one row per item:

  chains   RQ2, stage1_verif.csv, k >= 2: no engine returns EQ or NEQ (paper: 33 of 441)
  bounded  RQ2, stage3_bounded_verif.csv, k >= 2 (paper: 29 of 360)
  outputs  RQ5, stage2_egraph.csv, certified outputs with reset-aware rules
           where no SEC engine returns EQ or NEQ (paper: 42 of 1295)

The selection is the same as analysis/figures/figdata.py (sec_curves, certs).
`--select all` lists every item instead (used only for pipeline tests).
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, read_csv, write_csv  # noqa: E402

DEC = ("EQ", "NEQ")
ENGINES = ("dsec", "pdr", "dprove")


def host_of(path: str) -> str:
    """The first run and the second run (work/big, work/pabl) used different servers."""
    if "/work/big/" in path or "/work/pabl/" in path:
        return "server2(run2)"
    return "server1(run1)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="full")
    ap.add_argument("--out", default="recheck")
    ap.add_argument("--select", choices=("undecided", "all"), default="undecided")
    args = ap.parse_args()
    R = os.path.join(RESULTS, args.src)
    bench = {(b["circuit"], b["init"]): b for b in read_csv(os.path.join(R, "benchmarks.csv"))}
    items = []

    # ---- RQ2 chains (stage 1b) and register-bounded chains (stage 3b) ----
    chains = {(c["circuit"], c["init"], c["k"]): c
              for c in read_csv(os.path.join(R, "stage1_chains.csv"))}
    inst = {(i["circuit"], i["init"]): i for i in read_csv(os.path.join(R, "stage3_instances.csv"))}
    bch = {(c["circuit"], c["init"], c["k"]): c
           for c in read_csv(os.path.join(R, "stage3_bounded_chains.csv"))}
    totals = {}
    for cat, f in (("chains", "stage1_verif.csv"), ("bounded", "stage3_bounded_verif.csv")):
        groups = {}
        for v in read_csv(os.path.join(R, f)):
            if int(v["k"]) < 2:
                continue
            groups.setdefault((v["circuit"], v["init"], v["k"]), []).append(v)
        totals[cat] = len(groups)
        for key, vs in sorted(groups.items()):
            decided = any(v["status"] in DEC for v in vs)
            if args.select == "undecided" and decided:
                continue
            c, i, k = key
            if cat == "chains":
                src, impl = bench[(c, i)]["path"], chains[key]["path"]
                exp_lat, exp_and = chains[key].get("t_lat"), chains[key].get("t_and")
            else:
                src = inst[(c, i)]["path"]
                impl = src[:-len(".aig")] + f"__bounded{k}.aig"
                exp_lat, exp_and = bch[key].get("lat"), bch[key].get("and")
            orig = {v["method"]: v for v in vs}
            items.append({
                "category": cat, "circuit": c, "init": i, "variant": f"k={k}",
                "src": src, "impl": impl, "exp_lat": exp_lat, "exp_and": exp_and,
                "orig_host": host_of(impl),
                **{f"orig_{m}": orig.get(m, {}).get("status", "") for m in ENGINES},
                **{f"orig_{m}_time": orig.get(m, {}).get("time", "") for m in ENGINES}})

    # ---- RQ5 certified outputs (stage 2) ----
    eg = [r for r in read_csv(os.path.join(R, "stage2_egraph.csv"))
          if r.get("ruleset") not in ("comb+retime_agnostic", "ovh:no history")
          and r.get("cert_verdict")]
    totals["outputs"] = len(eg)
    for r in eg:
        decided = any(r.get(f"sec_{m}") in DEC for m in ENGINES)
        if args.select == "undecided" and decided:
            continue
        items.append({
            "category": "outputs", "circuit": r["circuit"], "init": r["init"],
            "variant": r["ruleset"], "src": bench[(r["circuit"], r["init"])]["path"],
            "impl": r["path"], "exp_lat": r.get("raw_lat"), "exp_and": r.get("raw_and"),
            "orig_host": host_of(r["path"]), "cert_verdict": r.get("cert_verdict"),
            **{f"orig_{m}": r.get(f"sec_{m}", "") for m in ENGINES},
            **{f"orig_{m}_time": r.get(f"sec_{m}_time", "") for m in ENGINES}})

    out = os.path.join(RESULTS, args.out)
    write_csv(os.path.join(out, "recheck_items.csv"), items)
    n = {c: sum(1 for it in items if it["category"] == c) for c in ("chains", "bounded", "outputs")}
    with open(os.path.join(out, "recheck_totals.txt"), "w") as fh:
        for c in ("chains", "bounded", "outputs"):
            fh.write(f"{c} {n[c]} {totals.get(c, 0)}\n")
    print(f"recheck items: chains {n['chains']}/{totals['chains']}, "
          f"bounded {n['bounded']}/{totals['bounded']}, outputs {n['outputs']}/{totals['outputs']}"
          f" -> {len(items)} items x {len(ENGINES)} engines = {len(items) * len(ENGINES)} runs")


if __name__ == "__main__":
    main()
