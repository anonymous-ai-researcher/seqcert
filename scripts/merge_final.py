"""Merge results/final/final_redo.csv (scripts/final_redo.py) into results/<config>/stage2_egraph.csv.

The previous file is kept once as stage2_egraph.csv.run2. Every row of the redo replaces the
columns that depend on the final circuit (metrics, SEC verdicts, dc2_certified, path); three
columns record what happened: final_step ("cleanup+dc2" for all other rows, "dc2 from checker
circuit" for redone rows), rounds_path (files of the rounds, the former path) and
final_dc2_check_time. All other rows and columns stay unchanged.

  python scripts/merge_final.py --config full
"""
import argparse
import csv
import os
import shutil

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="full")
    a = ap.parse_args()
    R = os.path.join(ROOT, "results", a.config)
    base, keep = os.path.join(R, "stage2_egraph.csv"), os.path.join(R, "stage2_egraph.csv.run2")
    if not os.path.exists(keep):
        shutil.copyfile(base, keep)
    eg = pd.read_csv(keep, low_memory=False, dtype=str, keep_default_na=False)
    rd = pd.read_csv(os.path.join(ROOT, "results", "final", "final_redo.csv"), dtype=str, keep_default_na=False)
    rd = rd[rd.config == a.config]
    key = ["circuit", "init", "ruleset"]
    cols = [c for c in rd.columns if c in eg.columns and c not in key + ["config"]]
    eg["final_step"], eg["rounds_path"], eg["final_dc2_check_time"] = "cleanup+dc2", "", ""
    idx = {tuple(r[k] for k in key): i for i, r in eg.iterrows()}
    for _, r in rd.iterrows():
        assert r["redo_status"] == "OK", r.to_dict()
        i = idx[tuple(r[k] for k in key)]
        assert eg.at[i, "cert_verdict"] == "ACCEPT"
        eg.at[i, "rounds_path"] = eg.at[i, "path"]
        for c in cols:
            eg.at[i, c] = r[c]
        eg.at[i, "final_step"] = "dc2 from checker circuit"
        eg.at[i, "final_dc2_check_time"] = r["comb_check_time"]
    eg.to_csv(base, index=False, quoting=csv.QUOTE_MINIMAL)
    print(f"{len(rd)} rows replaced in {base}")


if __name__ == "__main__":
    main()
