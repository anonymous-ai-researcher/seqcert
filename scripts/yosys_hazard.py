"""Stage 3c: reset hazards of sequential optimization in Yosys (optional).

Runs Yosys' register-moving ABC passes on the stage-3 instances (all-zero and
random reset states) and checks equivalence from reset against the input with
dsec (BMC counterexample when dsec cannot decide). Yosys writes BLIF (every port keeps its
name, aliased ports become buffers), ABC converts it to AIGER, and the result is
mapped back to the input interface by name (the clock input is dropped). Skipped when `yosys` is not on PATH.
Output: stage3_yosys.csv.
"""
from __future__ import annotations

import argparse
import re
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aiger  # noqa: E402
from common import RESULTS, WORK, abc, jobs_default, load_config, log, parallel_map, read_csv, \
    run_cmd, verify, write_csv  # noqa: E402


CLK = "__seqcert_clk"


def to_interface(ypath: str, ref: aiger.Aig, out: str) -> str:
    """Reorder inputs/outputs of the Yosys result (AIG converted from Yosys BLIF,
    where every port keeps its name) to match `ref`; drop the clock."""
    y = aiger.read_aiger(ypath)
    pos = {n: k for k, n in enumerate(y.input_names)}
    if any(n not in pos for n in ref.input_names):
        return "INTERFACE_MISMATCH"
    extra = [k for k, n in enumerate(y.input_names) if n not in set(ref.input_names)]
    # new variable numbering: reference inputs first, then latches and ANDs of y
    vmap = {0: 0}
    for k, n in enumerate(ref.input_names):
        vmap[1 + pos[n]] = 1 + k
    nxt = 1 + len(ref.input_names)
    for v in range(1 + y.num_inputs, y.max_var + 1):
        vmap[v] = nxt
        nxt += 1
    dropped = {1 + k for k in extra}

    def lit(x: int) -> int:
        v = x >> 1
        if v in dropped:
            raise ValueError("clock or extra input used as data")
        return 2 * vmap[v] + (x & 1)

    a = aiger.Aig()
    a.num_inputs = len(ref.input_names)
    a.input_names = list(ref.input_names)
    try:
        a.latches = [(lit(n), i) for n, i in y.latches]
        a.ands = [(lit(l), lit(p), lit(q)) for l, p, q in y.ands]
        a.ands = [(l, max(p, q), min(p, q)) for l, p, q in a.ands]
        opos = {n: k for k, n in enumerate(y.output_names)}
        a.outputs = [lit(y.outputs[opos[n]]) for n in ref.output_names]
    except (ValueError, KeyError):
        return "INTERFACE_MISMATCH"
    a.output_names = list(ref.output_names)
    aiger.write_aiger(a, out)
    return "OK"


def run_one(t: dict) -> dict:
    row = {"circuit": t["circuit"], "init": t["init"], "flow": t["name"]}
    stem = t["stem"]
    yb, y, out = stem + ".y.blif", stem + ".y.aig", stem + ".aig"
    # BLIF keeps every port name (aliased ports become buffers); ABC turns it into
    # an AIG with the same names and the register initial values
    script = (f"read_aiger -clk_name {CLK} {t['src']}; {t['flow'].replace(' clk', ' ' + CLK)}; "
              f"opt_clean; techmap; opt_clean; write_blif {yb}")
    r = run_cmd(["yosys", "-q", "-l", stem + ".log", "-p", script], t["timeout"])
    if not r["timeout"] and os.path.exists(yb) and os.path.getsize(yb) > 0:
        abc(f"read_blif {yb}; strash; write_aiger -s {y}", 600)
    row["time"] = round(r["time"], 3)
    log_text = open(stem + ".log").read() if os.path.exists(stem + ".log") else ""
    row["init_fallback"] = int("DC latch values are used" in log_text or "unsatisfiable" in log_text)
    if r["timeout"] or not os.path.exists(y) or os.path.getsize(y) == 0:
        row["status"] = "TIMEOUT" if r["timeout"] else "ERROR"
        return row
    ref = aiger.read_aiger(t["src"])
    st = to_interface(y, ref, out)
    if st != "OK":
        row["status"] = st
        return row
    v = verify(t["src"], out, "dsec", t["vtimeout"])
    row["verify"] = v["status"]
    if v["status"] not in ("EQ", "NEQ"):
        b = verify(t["src"], out, "bmc", min(300, t["vtimeout"]))
        if b["status"] == "NEQ":
            row["verify"] = "NEQ_BMC"
    row["lat_out"] = len(aiger.read_aiger(out).latches)
    row["status"] = "OK"
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s = cfg.get("stage3_yosys")
    if not s or not shutil.which("yosys"):
        log("stage3c (Yosys): skipped (" + ("not configured" if not s else "yosys not on PATH") + ")")
        return
    ip = os.path.join(RESULTS, args.config, "stage3_instances.csv")
    if not os.path.exists(ip):
        log("stage3c: no stage-3 instances, skipped")
        return
    tmp = os.path.join(WORK, args.config, "stage3_yosys")
    os.makedirs(tmp, exist_ok=True)
    tasks = []
    for b in read_csv(ip):
        for name, flow in s["flows"].items():
            tasks.append({"circuit": b["circuit"], "init": b["init"], "src": b["path"], "name": name,
                          "flow": flow, "timeout": s["timeout"], "vtimeout": s["verify_timeout"],
                          "stem": os.path.join(tmp, f"{b['circuit']}__{b['init']}__" +
                                               re.sub(r"[^A-Za-z0-9._-]", "_", name))})
    log(f"stage3c: {len(tasks)} Yosys runs")
    rows = parallel_map(run_one, tasks, args.jobs, "stage3-yosys")
    write_csv(os.path.join(RESULTS, args.config, "stage3_yosys.csv"), [r for r in rows if r])
    log("stage3c done")


if __name__ == "__main__":
    main()
