"""Stage 0: convert BLIF benchmarks into strashed AIGER files with explicit inits.

For every circuit two init modes are produced:
  zero : all latches start at 0 (the usual ISCAS/ITC convention)
  rand : latches start at a fixed pseudo-random 0/1 vector (seeded), which
         stresses reset-awareness of transformations (as in Hurst et al. DAC'08)
"""
from __future__ import annotations

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import source_read_cmd, BENCH, ROOT, abc, load_config, log, measure, parse_stats, \
    sanitize_aig, stats_lines, write_csv, RESULTS  # noqa: E402

SRC = os.path.join(ROOT, "work", "src", "blif")


def prep_one(name: str, init_mode: str, seed: int) -> dict:
    blif = os.path.join(SRC, f"{name}.blif")
    out = os.path.join(BENCH, f"{name}__{init_mode}.aig")
    r = abc(f"{source_read_cmd(name)}; strash; print_stats", 300)
    lines = stats_lines(r["out"])
    if not lines:
        return {"circuit": name, "init": init_mode, "ok": False,
                "msg": r["out"][-200:]}
    nlat = int(parse_stats(lines[-1]).get("lat", 0))
    if nlat == 0:
        return {"circuit": name, "init": init_mode, "ok": False, "msg": "no latches"}
    if init_mode == "zero":
        init_cmd = "init -z"
    else:
        rng = random.Random(f"{seed}:{name}")
        bits = "".join(rng.choice("01") for _ in range(nlat))
        init_cmd = f"init -S {bits}"
    # read again so that init is applied to the logic network, then strash
    r = abc(f"{source_read_cmd(name)}; {init_cmd}; strash; write_aiger -s {out}", 300)
    if not os.path.exists(out):
        return {"circuit": name, "init": init_mode, "ok": False,
                "msg": r["out"][-200:]}
    # some sources repeat a primary-output name (b19); ABC cannot read such an AIG back
    sanitize_aig(out)
    m = measure(out)
    return {"circuit": name, "init": init_mode, "ok": True, "path": out, **m}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    args = ap.parse_args()
    cfg = load_config(args.config)
    os.makedirs(BENCH, exist_ok=True)
    rows = []
    for name in cfg["circuits"]:
        for mode in cfg["init_modes"]:
            row = prep_one(name, mode, cfg.get("seed", 2027))
            rows.append(row)
            status = "ok" if row["ok"] else f"SKIP ({row.get('msg')})"
            log(f"  prep {name:16s} {mode:5s} lat={row.get('lat')} "
                f"and={row.get('and')} {status}")
    write_csv(os.path.join(RESULTS, args.config, "benchmarks.csv"), rows)
    ok = [r for r in rows if r["ok"]]
    log(f"prepared {len(ok)}/{len(rows)} benchmark instances")
    if not ok:
        sys.exit("no benchmarks prepared")


if __name__ == "__main__":
    main()
