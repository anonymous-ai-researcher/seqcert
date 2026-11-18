"""Stage 1: (a) ABC sequential-flow QoR ceiling, (b) verification bottleneck.

(a) For every benchmark instance run a set of ABC flows (combinational only,
    signal correspondence, retiming, VSS-like combinations), measure
    registers / AIG ANDs / mapped area & delay / LUT-6, and check each output
    against the original with `dsec` (sanity: every flow must be EQ).
(b) Build "retiming + resynthesis" transformation chains of increasing depth
    k (k rounds of min-delay retiming, resynthesis, min-area retiming,
    most-backward retiming, resynthesis) and measure how often and how fast
    ABC's sequential equivalence engines (dsec, pdr, dprove) can prove the
    result equivalent to the original from the initial state.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, WORK, abc, count_dc_latches, init_fallback, jobs_default, \
    load_config, log, measure, sanitize_aig, \
    parallel_map, read_csv, verify, write_csv  # noqa: E402


def run_flow(task: dict) -> dict:
    src, flow, script, out = task["src"], task["flow"], task["script"], task["out"]
    row = {"circuit": task["circuit"], "init": task["init"], "flow": flow}
    if flow == "orig":
        out = src
        row["flow_time"] = 0.0
    else:
        r = abc(f"read_aiger {src}; strash; {script}; strash; write_aiger -s {out}",
                task["timeout"])
        row["flow_time"] = round(r["time"], 3)
        row["init_fallback"] = init_fallback(r["out"])
        if r["timeout"] or not os.path.exists(out):
            row["status"] = "FLOW_TIMEOUT" if r["timeout"] else "FLOW_ERROR"
            return row
        sanitize_aig(out)
        row["dc_latches"] = count_dc_latches(out)
    m = measure(out)
    if m.get("and") is None:
        row["status"] = "FLOW_UNREADABLE"
        return row
    row.update(m)
    if flow == "orig":
        row["verify"] = "EQ"
        row["verify_time"] = 0.0
    else:
        v = verify(src, out, "dsec", task["vtimeout"])
        if v["status"] != "EQ":  # second opinion before declaring trouble
            v2 = verify(src, out, "pdr", task["vtimeout"])
            if v2["status"] in ("EQ", "NEQ"):
                v = v2
        row["verify"] = v["status"]
        row["verify_time"] = v["time"]
    row["status"] = "OK"
    row["path"] = out
    return row


def make_chain(task: dict) -> dict:
    """Apply k rounds of retiming+resynthesis; return the transformed AIG."""
    k, src, out = task["k"], task["src"], task["out"]
    script = "; ".join([task["round"]] * k)
    r = abc(f"read_aiger {src}; strash; {script}; strash; write_aiger -s {out}",
            task["timeout"])
    row = {"circuit": task["circuit"], "init": task["init"], "k": k,
           "chain_time": round(r["time"], 3), "init_fallback": init_fallback(r["out"])}
    if r["timeout"] or not os.path.exists(out):
        row["status"] = "CHAIN_FAIL"
        return row
    sanitize_aig(out)
    row["dc_latches"] = count_dc_latches(out)
    m = measure(out)
    if m.get("and") is None:  # ABC wrote a file it cannot read back
        row["status"] = "CHAIN_UNREADABLE"
        return row
    row.update({f"t_{key}": v for key, v in m.items()})
    row["status"] = "OK"
    row["path"] = out
    return row


def run_verify(task: dict) -> dict:
    v = verify(task["src"], task["impl"], task["method"], task["timeout"])
    return {"circuit": task["circuit"], "init": task["init"], "k": task["k"],
            "method": task["method"], "status": v["status"], "time": v["time"],
            "tail": v["tail"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s1 = cfg["stage1"]
    outdir = os.path.join(RESULTS, args.config)
    tmp = os.path.join(WORK, args.config, "stage1")
    os.makedirs(tmp, exist_ok=True)
    bench = [r for r in read_csv(os.path.join(outdir, "benchmarks.csv"))
             if r["ok"] == "True"]

    # (a) QoR ceiling ----------------------------------------------------
    tasks = []
    for b in bench:
        tasks.append({"circuit": b["circuit"], "init": b["init"], "src": b["path"],
                      "flow": "orig", "script": "", "out": "", "timeout": 1,
                      "vtimeout": 1})
        for flow, script in s1["qor_flows"].items():
            out = os.path.join(tmp, f"{b['circuit']}__{b['init']}__{flow}.aig")
            tasks.append({"circuit": b["circuit"], "init": b["init"],
                          "src": b["path"], "flow": flow, "script": script,
                          "out": out, "timeout": s1["flow_timeout"],
                          "vtimeout": s1["flow_verify_timeout"]})
    log(f"stage1a: {len(tasks)} flow runs on {len(bench)} instances, jobs={args.jobs}")
    rows = parallel_map(run_flow, tasks, args.jobs, "stage1a")
    write_csv(os.path.join(outdir, "stage1_qor.csv"), rows)

    # (b) verification bottleneck ----------------------------------------
    chains = []
    for b in bench:
        for k in s1["verif_rounds"]:
            out = os.path.join(tmp, f"{b['circuit']}__{b['init']}__chain{k}.aig")
            chains.append({"circuit": b["circuit"], "init": b["init"],
                           "src": b["path"], "k": k, "round": s1["verif_round"],
                           "out": out, "timeout": s1["flow_timeout"]})
    log(f"stage1b: building {len(chains)} retiming+resynthesis chains")
    crow = parallel_map(make_chain, chains, args.jobs, "stage1b-chains")
    write_csv(os.path.join(outdir, "stage1_chains.csv"), crow)
    vtasks = []
    for c, t in zip(crow, chains):
        if c.get("status") != "OK":
            continue
        for m in s1["verifiers"]:
            vtasks.append({"circuit": c["circuit"], "init": c["init"], "k": c["k"],
                           "src": t["src"], "impl": c["path"], "method": m,
                           "timeout": s1["verif_timeout"]})
    log(f"stage1b: {len(vtasks)} verification runs "
        f"(timeout {s1['verif_timeout']}s each)")
    vrows = parallel_map(run_verify, vtasks, args.jobs, "stage1b-verify")
    write_csv(os.path.join(outdir, "stage1_verif.csv"), vrows)
    log("stage1 done")


if __name__ == "__main__":
    main()
