"""Merge the CSV files of a patch configuration into a base configuration:
rows of the circuits (and rulesets) present in the patch file replace the base rows.
The original base file is kept once as <name>.csv.run1. Rows are replaced by key, so
several patches can be merged one after another and merging one twice is harmless."""
import argparse
import csv
import glob
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, log  # noqa: E402


def read(p):
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="full")
    ap.add_argument("--patch", default="big")
    args = ap.parse_args()
    bdir, pdir = os.path.join(RESULTS, args.base), os.path.join(RESULTS, args.patch)
    for p in sorted(glob.glob(os.path.join(pdir, "*.csv"))):
        name = os.path.basename(p)
        b = os.path.join(bdir, name)
        new = read(p)
        if not new or "circuit" not in new[0]:
            continue
        # rows are replaced per circuit, or per (circuit, ruleset) where there is a ruleset column
        key = (lambda r: (r.get("circuit"), r.get("ruleset"))) if "ruleset" in new[0] else \
            (lambda r: r.get("circuit"))
        circ = {key(r) for r in new}
        old = read(b) if os.path.exists(b) else []
        if old and not os.path.exists(b + ".run1"):
            shutil.copyfile(b, b + ".run1")       # keep the first-run file once
        rows = [r for r in old if key(r) not in circ] + new
        cols = []
        for r in rows:
            cols += [k for k in r if k not in cols]
        with open(b, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        log(f"merge {name}: replaced {len(old) - (len(rows) - len(new))} rows of "
            f"{len(circ)} keys with {len(new)} rows")


if __name__ == "__main__":
    main()
