"""Stage 3: reset hazards in ABC retiming and verification of register-bounded chains.

(a) Reset-hazard sweep (paper RQ1). Every circuit is prepared with the all-zero
    reset state and with `hazard_seeds` independent pseudo-random reset states.
    On each instance we run every ABC retiming command in `hazard_commands`
    once, plus chains of k rounds of `verif_round` (the stage-1 recipe). For each
    output we record whether ABC fell back to don't-care initial values,
    register/area/delay, and equivalence from reset (dsec; if dsec cannot decide,
    a 20-frame BMC looks for a concrete counterexample). Output:
    stage3_hazard.csv.

(b) Register-bounded chains (paper RQ2). Same protocol as stage 1b, but every
    round uses only min-register and forward retiming (`bounded_round`), so the
    register count stays close to the original. This separates the difficulty
    of interleaving from the effect of register blow-up. Output:
    stage3_bounded_chains.csv and stage3_bounded_verif.csv.
"""
from __future__ import annotations

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import source_read_cmd, RESULTS, ROOT, WORK, abc, count_dc_latches, init_fallback, \
    jobs_default, load_config, log, measure, parallel_map, parse_stats, \
    sanitize_aig, stats_lines, verify, write_csv  # noqa: E402

SRC = os.path.join(ROOT, "work", "src", "blif")


# ----------------------------------------------------------------- helpers
def prep_instance(task: dict) -> dict:
    """BLIF -> strashed AIG with the requested reset state."""
    name, tag, out = task["circuit"], task["init"], task["out"]
    blif = os.path.join(SRC, f"{name}.blif")
    row = {"circuit": name, "init": tag, "ok": False}
    r = abc(f"{source_read_cmd(name)}; strash; print_stats", 300)
    lines = stats_lines(r["out"])
    if not lines:
        row["msg"] = "unreadable"
        return row
    nlat = int(parse_stats(lines[-1]).get("lat", 0))
    if nlat == 0:
        row["msg"] = "no latches"
        return row
    if tag == "zero":
        cmd = "init -z"
    else:
        rng = random.Random(f"{task['seed']}:{name}:{tag}")
        cmd = "init -S " + "".join(rng.choice("01") for _ in range(nlat))
    abc(f"{source_read_cmd(name)}; {cmd}; strash; write_aiger -s {out}", 300)
    if not os.path.exists(out):
        row["msg"] = "write failed"
        return row
    sanitize_aig(out)   # repeated primary-output names (b19) would make the AIG unreadable
    row.update({"ok": True, "path": out, **{f"o_{k}": v for k, v in measure(out).items()}})
    return row


def judge(src: str, out: str, fallback: int, timeout: float) -> dict:
    """Equivalence from reset; a BMC counterexample settles undecided cases."""
    v = verify(src, out, "dsec", timeout)
    res = {"verify": v["status"], "verify_time": v["time"]}
    if v["status"] not in ("EQ", "NEQ"):
        b = verify(src, out, "bmc", min(timeout, 300))
        if b["status"] == "NEQ":
            res["verify"] = "NEQ_BMC"
    return res


def run_transform(task: dict) -> dict:
    """Apply one ABC script, then measure and check the result."""
    src, out = task["src"], task["out"]
    row = {"circuit": task["circuit"], "init": task["init"], "kind": task["kind"],
           "command": task["command"]}
    r = abc(f"read_aiger {src}; strash; {task['script']}; strash; write_aiger -s {out}",
            task["timeout"])
    row["time"] = round(r["time"], 3)
    row["init_fallback"] = init_fallback(r["out"])
    if r["timeout"] or not os.path.exists(out):
        row["status"] = "TIMEOUT" if r["timeout"] else "ERROR"
        return row
    sanitize_aig(out)
    row["dc_latches"] = count_dc_latches(out)
    m = measure(out)
    if m.get("and") is None:
        row["status"] = "UNREADABLE"
        return row
    row.update(m)
    row.update(judge(src, out, row["init_fallback"], task["vtimeout"]))
    row["status"] = "OK"
    return row


def run_verify(task: dict) -> dict:
    v = verify(task["src"], task["impl"], task["method"], task["timeout"])
    return {"circuit": task["circuit"], "init": task["init"], "k": task["k"],
            "method": task["method"], "status": v["status"], "time": v["time"],
            "tail": v["tail"]}


# -------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s3 = cfg.get("stage3")
    if not s3:
        log("stage3: not configured, skipped")
        return
    s1 = cfg["stage1"]
    outdir = os.path.join(RESULTS, args.config)
    tmp = os.path.join(WORK, args.config, "stage3")
    os.makedirs(tmp, exist_ok=True)

    # (a) instances with several reset states --------------------------------
    inits = ["zero"] + [f"rand{s}" for s in range(1, s3["hazard_seeds"] + 1)]
    circuits = s3.get("circuits", cfg["circuits"])
    ptasks = [{"circuit": c, "init": t, "seed": cfg.get("seed", 2027),
               "out": os.path.join(tmp, f"{c}__{t}.aig")}
              for c in circuits for t in inits]
    log(f"stage3a: preparing {len(ptasks)} instances "
        f"({len(circuits)} circuits x {len(inits)} reset states)")
    inst = [r for r in parallel_map(prep_instance, ptasks, args.jobs, "stage3-prep")
            if r and r.get("ok")]
    write_csv(os.path.join(outdir, "stage3_instances.csv"), inst)

    tasks = []
    for b in inst:
        stem = os.path.join(tmp, f"{b['circuit']}__{b['init']}")
        for name, script in s3["hazard_commands"].items():
            tasks.append({"circuit": b["circuit"], "init": b["init"], "src": b["path"],
                          "kind": "command", "command": name, "script": script,
                          "out": f"{stem}__{name}.aig", "timeout": s3["timeout"],
                          "vtimeout": s3["verify_timeout"]})
        for k in s3["hazard_rounds"]:
            tasks.append({"circuit": b["circuit"], "init": b["init"], "src": b["path"],
                          "kind": "chain", "command": f"chain{k}",
                          "script": "; ".join([s1["verif_round"]] * k),
                          "out": f"{stem}__chain{k}.aig", "timeout": s3["timeout"],
                          "vtimeout": s3["verify_timeout"]})
    log(f"stage3a: {len(tasks)} retiming runs")
    rows = parallel_map(run_transform, tasks, args.jobs, "stage3-hazard")
    write_csv(os.path.join(outdir, "stage3_hazard.csv"), [r for r in rows if r])

    # (b) register-bounded chains ---------------------------------------------
    bench = [b for b in inst if b["init"] in ("zero", "rand1")]
    chains = []
    for b in bench:
        for k in s3["bounded_rounds"]:
            chains.append({"circuit": b["circuit"], "init": b["init"], "src": b["path"],
                           "kind": "bounded", "command": f"bounded{k}",
                           "script": "; ".join([s3["bounded_round"]] * k),
                           "out": os.path.join(tmp, f"{b['circuit']}__{b['init']}"
                                                    f"__bounded{k}.aig"),
                           "timeout": s3["timeout"], "vtimeout": 1, "k": k})
    log(f"stage3b: building {len(chains)} register-bounded chains")
    crow = parallel_map(run_transform, chains, args.jobs, "stage3-bounded")
    for c, t in zip(crow, chains):
        if c:
            c["k"] = t["k"]
            c["o_lat"] = next((b.get("o_lat") for b in bench
                               if b["circuit"] == t["circuit"] and b["init"] == t["init"]), "")
    write_csv(os.path.join(outdir, "stage3_bounded_chains.csv"), [c for c in crow if c])
    vtasks = []
    for c, t in zip(crow, chains):
        if not c or c.get("status") != "OK":
            continue
        for m in s1["verifiers"]:
            vtasks.append({"circuit": c["circuit"], "init": c["init"], "k": t["k"],
                           "src": t["src"], "impl": t["out"], "method": m,
                           "timeout": s1["verif_timeout"]})
    log(f"stage3b: {len(vtasks)} verification runs")
    vrows = parallel_map(run_verify, vtasks, args.jobs, "stage3-bounded-verify")
    write_csv(os.path.join(outdir, "stage3_bounded_verif.csv"), [v for v in vrows if v])
    log("stage3 done")


if __name__ == "__main__":
    main()
