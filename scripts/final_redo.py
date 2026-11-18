"""Redo the final step of selected runs from the circuit written by the checker.

In a run (scripts/stage2.py, run_one), the circuit extracted in the last round is passed
through ABC `strash; scleanup` before its certified dc2 step. That cleanup is not covered by a
certificate. For most results, scripts/link_cert.py proves it afterwards with link
certificates; for the results it could not link, this script replaces the final step by one
that is certified end to end:

    <stem>.cert.aig  (written by the checker for the last round)
        -> ABC `strash; dc2`, certified by a comb certificate checked by the checker
        -> new final circuit

and measures the new result exactly as run_one does: raw_* metrics of the circuit entering the
final dc2 step (now the checker's circuit), dc2_* metrics of the final circuit, the reference
verdict (dsec, then pdr, BMC for a counterexample) and the three SEC engines with the limits of
the configuration. Nothing else of the run (saturation, extraction, round certificates)
changes.

It reads the files of the runs and never modifies or deletes them; it writes only into
work/final/ (including ABC's scratch directory work/final/abc_cwd) and results/final/.

  python scripts/final_redo.py --list config/final_redo_list.csv --jobs 16
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aiger  # noqa: E402
from common import load_config, measure, verify  # noqa: E402
import stage2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
# ABC runs in <WORK>/abc_cwd (common.abc); keep its scratch files inside this step's own directory
common.WORK = os.path.join(ROOT, "work", "final")
KEYS = ("inputs", "latches", "outputs", "ands")
REPLACED = (["dc2_certified"] + [f"raw_{k}" for k in ("pi", "po", "lat", "and", "lev", "map_area", "map_delay", "lut6",
                                                      "lut6_depth", "lib_area", "lib_delay")]
            + [f"dc2_{k}" for k in ("pi", "po", "lat", "and", "lev", "map_area", "map_delay", "lut6", "lut6_depth",
                                    "lib_area", "lib_delay")]
            + ["verify", "verify_time", "cert_same_as_output", "sec_dsec", "sec_dsec_time", "sec_pdr",
               "sec_pdr_time", "sec_dprove", "sec_dprove_time", "path"])


def absp(p: str) -> str:
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def redo_one(task: dict) -> dict:
    s2 = task["s2"]
    row = {k: task[k] for k in ("config", "circuit", "init", "ruleset")}
    stem = absp(task["stem"])
    W = stem + ".cert.aig"
    if not os.path.exists(W):
        row.update({"redo_status": "FILES_MISSING", "redo_reason": os.path.basename(W)})
        return row
    odir = absp(os.path.join("work", "final", task["config"]))
    os.makedirs(odir, exist_ok=True)
    nb = os.path.join(odir, os.path.basename(stem))
    t0 = time.time()
    try:
        raw = nb + ".aig"
        shutil.copyfile(W, raw)
        d = stage2.certified_dc2(raw, nb, s2)
        row["dc2_certified"] = d["comb_verdict"]
        row["comb_check_time"] = d.get("comb_check_time")
        if not d["path"]:
            row.update({"redo_status": "DC2_" + d["comb_verdict"], "redo_reason": d.get("comb_reason", "")[:200]})
            return row
        clean = nb + ".clean.aig"
        shutil.copyfile(d["path"], clean)
        # the comb certificate starts from exactly the circuit the checker wrote
        cert = json.load(open(nb + ".comb.json"))
        wj = stage2.aig_to_json(aiger.read_aiger(W))
        row["chain_closed"] = all(cert["circuit"][k] == wj[k] for k in KEYS)
        row.update({f"raw_{k}": v for k, v in measure(raw).items()})
        row.update({f"dc2_{k}": v for k, v in measure(clean).items()})
        src = task["src"]
        v = verify(src, raw, "dsec", s2["verify_timeout"])
        if v["status"] not in ("EQ", "NEQ"):
            v2 = verify(src, raw, "pdr", s2["verify_timeout"])
            if v2["status"] in ("EQ", "NEQ"):
                v = {**v2, "status": v2["status"] + "(pdr)"}
        if v["status"].startswith("NEQ"):
            b = verify(src, raw, "bmc", s2["verify_timeout"])
            v["status"] = "NEQ_CEX" if b["status"] == "NEQ" else v["status"]
        row["verify"], row["verify_time"] = v["status"], v["time"]
        row["cert_same_as_output"] = "IDENTICAL"
        for m in s2.get("sec_engines", []):
            e = verify(src, raw, m, s2["verify_timeout"])
            row[f"sec_{m}"], row[f"sec_{m}_time"] = e["status"], e["time"]
        row["path"] = os.path.relpath(raw, ROOT)
        row["redo_status"] = "OK" if row["chain_closed"] else "CHAIN_NOT_CLOSED"
    except Exception as e:  # reported, never fatal for the batch
        row.update({"redo_status": "ERROR", "redo_reason": f"{type(e).__name__}: {e}"[:200]})
    row["redo_time"] = round(time.time() - t0, 3)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", default=os.path.join(ROOT, "config", "final_redo_list.csv"))
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--from-link", default=None, help="write --list first from a link_cert.csv: all reset-aware results "
                    "the link step could not close (the list shipped in config/ is the one of the paper's run)")
    ap.add_argument("--list-only", action="store_true", help="with --from-link: only write the list")
    a = ap.parse_args()
    if a.from_link:
        rows = [r for r in csv.DictReader(open(a.from_link, newline=""))
                if r["status"] != "OK" and r["ruleset"] != "comb+retime_agnostic"]
        with open(a.list, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "circuit", "init", "ruleset"])
            w.writerows([[r["config"], r["circuit"], r["init"], r["ruleset"]] for r in rows])
        print(f"{len(rows)} results written to {a.list}")
        if a.list_only:
            return 0
    items = list(csv.DictReader(open(a.list, newline="")))
    bench = {}
    for cfg in ["full"] + sorted({it["config"] for it in items}):
        bp = os.path.join(ROOT, "results", cfg, "benchmarks.csv")
        if os.path.exists(bp):
            bench.update({(r["circuit"], r["init"]): r["path"] for r in csv.DictReader(open(bp, newline=""))
                          if r.get("ok") == "True"})
    old = {}
    for cfg in sorted({it["config"] for it in items}):
        for r in csv.DictReader(open(os.path.join(ROOT, "results", cfg, "stage2_egraph.csv"), newline="")):
            old[(cfg, r["circuit"], r["init"], r["ruleset"])] = r
    tasks = []
    for it in items:
        s2 = dict(load_config(it["config"])["stage2"])
        o = old.get((it["config"], it["circuit"], it["init"], it["ruleset"]))
        if o is None or o.get("cert_verdict") != "ACCEPT":
            print(f"not an accepted run: {it}")
            return 2
        stem = (o["path"][:-4] if o["path"].endswith(".aig") else o["path"])
        tasks.append({**it, "stem": stem, "s2": s2, "src": absp(bench[(it["circuit"], it["init"])])})
    print(f"{len(tasks)} results, {a.jobs} at a time", flush=True)
    out, t0 = [], time.time()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(redo_one, t) for t in tasks]
        for n, f in enumerate(as_completed(futs), 1):
            out.append(f.result())
            print(f"  {n}/{len(futs)} done, {time.time() - t0:.0f}s elapsed", flush=True)
    out.sort(key=lambda r: (r["config"], r["circuit"], r["init"], r["ruleset"]))
    rdir = os.path.join(ROOT, "results", "final")
    os.makedirs(rdir, exist_ok=True)
    cols = ["config", "circuit", "init", "ruleset", "redo_status", "chain_closed", "comb_check_time",
            "redo_time", "redo_reason"] + REPLACED
    with open(os.path.join(rdir, "final_redo.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    # comparison with the published rows
    L = ["# Final step redone from the checker's circuit", "",
         f"{len(out)} results; status: " + str({s: sum(1 for r in out if r['redo_status'] == s)
                                                for s in sorted({r['redo_status'] for r in out})}), "",
         "| config | circuit | init | ruleset | dc2 cert | regs old/new | ANDs old/new | map area old/new | delay old/new | verify old/new | dsec/pdr/dprove old | new |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in out:
        o = old[(r["config"], r["circuit"], r["init"], r["ruleset"])]
        L.append(f"| {r['config']} | {r['circuit']} | {r['init']} | {r['ruleset']} | {r.get('dc2_certified', '')} | "
                 f"{o.get('dc2_lat')}/{r.get('dc2_lat', '')} | {o.get('dc2_and')}/{r.get('dc2_and', '')} | "
                 f"{o.get('dc2_map_area')}/{r.get('dc2_map_area', '')} | {o.get('dc2_map_delay')}/{r.get('dc2_map_delay', '')} | "
                 f"{o.get('verify')}/{r.get('verify', '')} | {o.get('sec_dsec')}/{o.get('sec_pdr')}/{o.get('sec_dprove')} | "
                 f"{r.get('sec_dsec', '')}/{r.get('sec_pdr', '')}/{r.get('sec_dprove', '')} |")
    bad = [r for r in out if r["redo_status"] != "OK"]
    L += ["", f"Wall time {time.time() - t0:.0f} s, {a.jobs} jobs.", "",
          "CHECK: PASS" if not bad else f"CHECK: {len(bad)} FAILED"]
    open(os.path.join(rdir, "FINAL_REDO.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
