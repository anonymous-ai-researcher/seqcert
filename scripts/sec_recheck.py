"""Re-run dsec, pdr and dprove on every SEC-undecided item on an unloaded server.

Same ABC binary, engines, scripts and 600 s limit as the paper runs (common.verify).
Additionally records, per run, the CPU time of the ABC process (getrusage of the
reaped child) so that CPU/wall shows whether the run had a full core, and samples the
load average every 30 s for the whole run.

Writes results/recheck/{recheck_runs.csv, load.csv, RECHECK.md}.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import platform
import resource
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ABC, RESULTS, abc, parallel_map, parse_stats, read_csv, stats_lines, verify, write_csv  # noqa: E402

ENGINES = ("dsec", "pdr", "dprove")
DEC = ("EQ", "NEQ")


def cpu_model() -> str:
    try:
        out = subprocess.run(["lscpu"], capture_output=True, text=True).stdout
        for ln in out.splitlines():
            if ln.startswith("Model name"):
                return ln.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "unknown"


def md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def check_item(it: dict) -> dict:
    """Files exist and the implementation has the register / AND counts recorded in the CSV."""
    res = {"src_ok": os.path.exists(it["src"]), "impl_ok": os.path.exists(it["impl"])}
    if res["impl_ok"]:
        r = abc(f"read_aiger {it['impl']}; print_stats", 300)
        ln = stats_lines(r["out"])
        s = parse_stats(ln[0]) if ln else {}
        res["impl_lat"], res["impl_and"] = s.get("lat"), s.get("and")

        def same(a, b):
            try:
                return int(float(a)) == int(float(b))
            except (TypeError, ValueError):
                return None  # not recorded (e.g. b19 stats unreadable): no comparison
        res["size_match"] = {same(it.get("exp_lat"), s.get("lat")),
                             same(it.get("exp_and"), s.get("and"))} <= {True, None}
    return res


def run_one(task: dict) -> dict:
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.time()
    v = verify(task["src"], task["impl"], task["method"], task["timeout"])
    wall = time.time() - t0
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)
    return {"idx": task["idx"], "method": task["method"], "status": v["status"],
            "time": round(v["time"], 3), "cpu_time": round(cpu, 3),
            "cpu_ratio": round(cpu / wall, 3) if wall > 0 else "",
            "tail": v.get("tail", "")}


class LoadSampler(threading.Thread):
    def __init__(self, path: str, period: float = 30.0):
        super().__init__(daemon=True)
        self.path, self.period, self.stop = path, period, threading.Event()
        self.rows = []

    def run(self) -> None:
        while not self.stop.is_set():
            l1, l5, l15 = os.getloadavg()
            self.rows.append({"t": round(time.time(), 1), "load1": l1, "load5": l5, "load15": l15})
            write_csv(self.path, self.rows)
            self.stop.wait(self.period)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="recheck")
    ap.add_argument("--jobs", type=int, required=True)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--expect", default="", help="expected item counts chains,bounded,outputs")
    args = ap.parse_args()
    out = os.path.join(RESULTS, args.out)
    items = read_csv(os.path.join(out, "recheck_items.csv"))
    nproc = os.cpu_count() or 1
    host = socket.gethostname()
    print(f"host={host} cpu='{cpu_model()}' nproc={nproc} jobs={args.jobs} "
          f"timeout={args.timeout:g}s load={os.getloadavg()} abc_md5={md5(ABC)}", flush=True)

    # 1. integrity: every file exists and has the recorded size
    for k, it in enumerate(items):
        it["idx"] = k
    chk = parallel_map(check_item, items, args.jobs, "recheck-files")
    for it, c in zip(items, chk):
        it.update(c or {"src_ok": False, "impl_ok": False})
    bad = [it for it in items if not (it["src_ok"] and it["impl_ok"])]
    mism = [it for it in items if it.get("size_match") is False]
    print(f"files: {len(items) - len(bad)}/{len(items)} present, size mismatches: {len(mism)}", flush=True)

    # 2. re-verification, largest designs first (shorter tail)
    def size(it):
        try:
            return float(it.get("exp_and") or 0)
        except ValueError:
            return 0.0
    tasks = [{"idx": it["idx"], "src": it["src"], "impl": it["impl"], "method": m,
              "timeout": args.timeout}
             for it in sorted(items, key=size, reverse=True)
             if it["src_ok"] and it["impl_ok"] for m in ENGINES]
    sampler = LoadSampler(os.path.join(out, "load.csv"))
    sampler.start()
    t0 = time.time()
    print(f"recheck: {len(tasks)} SEC runs, {args.jobs} at a time", flush=True)
    runs = parallel_map(run_one, tasks, args.jobs, "recheck-sec")
    wall = time.time() - t0
    sampler.stop.set()
    sampler.join()
    runs = [r for r in runs if r and "idx" in r]
    by = {}
    for r in runs:
        it = items[r["idx"]]
        r.update({"category": it["category"], "circuit": it["circuit"], "init": it["init"],
                  "variant": it["variant"], "orig_host": it["orig_host"],
                  "orig_status": it.get(f"orig_{r['method']}"),
                  "orig_time": it.get(f"orig_{r['method']}_time")})
        by.setdefault(r["idx"], {})[r["method"]] = r
    write_csv(os.path.join(out, "recheck_runs.csv"),
              sorted(runs, key=lambda r: (r["idx"], r["method"])))
    summarize(out, items, by, runs, host, nproc, args, wall, sampler.rows, bad, mism)


def summarize(out, items, by, runs, host, nproc, args, wall, load, bad, mism) -> None:
    totals = {}
    with open(os.path.join(out, "recheck_totals.txt")) as fh:
        for ln in fh:
            c, n, tot = ln.split()
            totals[c] = (int(n), int(tot))
    L = []
    L.append("# SEC re-verification of the undecided items\n")
    L.append(f"Host {host}, CPU {cpu_model()}, {nproc} logical CPUs; {args.jobs} runs at a time, "
             f"{args.timeout:g} s per engine (same ABC binary, engines and limit as the paper). "
             f"Wall time {wall:.0f} s.\n")
    lmax = max((r["load1"] for r in load), default=float("nan"))
    lmed = sorted(r["load1"] for r in load)[len(load) // 2] if load else float("nan")
    L.append(f"Load average (1 min) during the run: median {lmed:.1f}, max {lmax:.1f} "
             f"({len(load)} samples, 30 s apart); logical CPUs {nproc}.\n")
    cr = sorted(float(r["cpu_ratio"]) for r in runs
                if r.get("cpu_ratio") not in ("", None) and float(r["time"]) > 10)
    if cr:
        L.append(f"CPU time / wall time of SEC runs longer than 10 s: median {cr[len(cr) // 2]:.2f}, "
                 f"10th percentile {cr[len(cr) // 10]:.2f}, min {cr[0]:.2f} (n = {len(cr)}).\n")
    L.append(f"Files: {len(items) - len(bad)}/{len(items)} present; register/AND count mismatches: {len(mism)}.\n")

    L.append("\n## Result per category\n")
    L.append("| category | total | undecided before | still undecided | now EQ | now NEQ | "
             "before on server1 | still undecided of those |")
    L.append("|---|---|---|---|---|---|---|---|")
    neq_items, newly = [], []
    for cat in ("chains", "bounded", "outputs"):
        its = [it for it in items if it["category"] == cat]
        still = eq = neq = vn = vn_still = 0
        for it in its:
            rs = by.get(it["idx"], {})
            st = [rs[m]["status"] for m in ENGINES if m in rs]
            is_neq = "NEQ" in st
            is_eq = "EQ" in st and not is_neq
            if is_neq:
                neq += 1
                neq_items.append(it)
            elif is_eq:
                eq += 1
                newly.append((it, rs))
            else:
                still += 1
            if it["orig_host"].startswith("server1"):
                vn += 1
                vn_still += int(not (is_eq or is_neq))
        tot = totals.get(cat, (len(its), 0))[1]
        L.append(f"| {cat} | {tot} | {len(its)} | {still} | {eq} | {neq} | {vn} | {vn_still} |")
    L.append("")
    if newly:
        L.append("## Items decided in the re-run\n")
        L.append("| category | circuit | init | variant | before (dsec/pdr/dprove) | now (status, s) |")
        L.append("|---|---|---|---|---|---|")
        for it, rs in newly:
            before = "/".join(str(it.get(f"orig_{m}", "")) for m in ENGINES)
            now = ", ".join(f"{m} {rs[m]['status']} {float(rs[m]['time']):.0f}" for m in ENGINES if m in rs)
            L.append(f"| {it['category']} | {it['circuit']} | {it['init']} | {it['variant']} | {before} | {now} |")
        L.append("")
    st = {}
    for r in runs:
        st[r["status"]] = st.get(r["status"], 0) + 1
    L.append(f"Run statuses: {st}\n")

    problems = []
    if bad:
        problems.append(f"{len(bad)} items with missing files")
    if mism:
        problems.append(f"{len(mism)} items whose file does not match the recorded size")
    if any(it["category"] == "outputs" for it in neq_items):
        problems.append("a certified output is NEQ (would contradict its accepted certificate)")
    if args.expect:
        exp = dict(zip(("chains", "bounded", "outputs"), map(int, args.expect.split(","))))
        got = {c: sum(1 for it in items if it["category"] == c) for c in exp}
        if got != exp:
            problems.append(f"item list {got} differs from the paper's undecided counts {exp}")
    if st.get("ERROR"):
        problems.append(f"{st['ERROR']} SEC runs ended in ERROR")
    expected = sum(3 for it in items if it.get("src_ok") and it.get("impl_ok"))
    if len(runs) != expected:
        problems.append(f"{expected - len(runs)} SEC runs missing")
    over = lmax == lmax and lmax > nproc
    L.append("## Checks\n")
    for p in problems:
        L.append(f"- FAIL: {p}")
    if over:
        L.append(f"- WARN: load average exceeded the number of logical CPUs ({lmax:.1f} > {nproc})")
    verdict = "FAIL" if problems else ("WARN" if over else "PASS")
    L.append(f"\nCHECK: {verdict}")
    text = "\n".join(L) + "\n"
    with open(os.path.join(out, "RECHECK.md"), "w") as fh:
        fh.write(text)
    print(text, flush=True)


if __name__ == "__main__":
    main()
