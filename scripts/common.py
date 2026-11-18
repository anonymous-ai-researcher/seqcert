"""Shared helpers: paths, ABC invocation with hard timeouts, output parsing."""
from __future__ import annotations

import csv
import json
import os
import re
import signal
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Callable, Dict, Iterable, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABC = os.environ.get("ABC_BIN", os.path.join(ROOT, "third_party", "abc", "abc"))
SEQEGG = os.path.join(ROOT, "seqegg", "target", "release", "seqegg")
LIBERTY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "lib", "NangateOpenCellLibrary_typical.lib")
DFF_AREA = 4.522   # DFF_X1 in the NanGate 45 nm open cell library (um^2)
GENLIB = os.path.join(ROOT, "lib", "generic.genlib")
WORK = os.path.join(ROOT, "work")
RESULTS = os.path.join(ROOT, "results")
BENCH = os.path.join(WORK, "bench")

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def load_config(name: str) -> dict:
    path = os.path.join(ROOT, "config", f"{name}.json")
    with open(path) as fh:
        cfg = json.load(fh)
    cfg["_name"] = name
    return cfg


def run_cmd(argv: List[str], timeout: float, cwd: Optional[str] = None,
            env: Optional[dict] = None) -> dict:
    """Run a command with a hard wall-clock timeout (kills the process group)."""
    t0 = time.time()
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            cwd=cwd, start_new_session=True, text=True,
                            errors="replace", env=env)
    try:
        out, _ = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = proc.communicate()
        timed_out = True
    return {"out": ANSI.sub("", out or ""), "time": time.time() - t0,
            "timeout": timed_out, "rc": proc.returncode}


def abc(script: str, timeout: float = 600, cwd: Optional[str] = None) -> dict:
    if cwd is None:  # keep ABC's abc.history files out of the package root
        cwd = os.path.join(WORK, "abc_cwd")
        os.makedirs(cwd, exist_ok=True)
    return run_cmd([ABC, "-q", script], timeout, cwd)


STAT_RE = {
    "pi": re.compile(r"i/o\s*=\s*(\d+)\s*/\s*(\d+)"),
    "lat": re.compile(r"lat\s*=\s*(\d+)"),
    "and": re.compile(r"\band\s*=\s*(\d+)"),
    "nd": re.compile(r"\bnd\s*=\s*(\d+)"),
    "lev": re.compile(r"\blev\s*=\s*(\d+)"),
    "area": re.compile(r"area\s*=\s*([\d.]+)"),
    "delay": re.compile(r"delay\s*=\s*([\d.]+)"),
}


def parse_stats(line: str) -> Dict[str, float]:
    res: Dict[str, float] = {}
    m = STAT_RE["pi"].search(line)
    if m:
        res["pi"], res["po"] = int(m.group(1)), int(m.group(2))
    for key in ("lat", "and", "nd", "lev"):
        m = STAT_RE[key].search(line)
        if m:
            res[key] = int(m.group(1))
    for key in ("area", "delay"):
        m = STAT_RE[key].search(line)
        if m:
            res[key] = float(m.group(1))
    return res


def stats_lines(out: str) -> List[str]:
    return [ln for ln in out.splitlines() if "i/o =" in ln]


def source_read_cmd(name: str) -> str:
    """ABC command that reads benchmark `name`: BLIF (ISCAS89, ITC99) or AIGER
    (IWLS 2005 OpenCores designs converted by scripts/iwls_convert.sh)."""
    aig = os.path.join(ROOT, "work", "src", "aig", f"{name}.aig")
    if os.path.exists(aig):
        return f"read_aiger {aig}"
    return f"read_blif {os.path.join(ROOT, 'work', 'src', 'blif', name + '.blif')}"


def measure(aig_path: str, timeout: float = 600) -> Dict[str, float]:
    """AIG size, mapped area/delay (generic genlib) and LUT-6 count/depth."""
    script = (f"read_aiger {aig_path}; print_stats; "
              f"read_library {GENLIB}; map; print_stats; "
              f"read_aiger {aig_path}; if -K 6; print_stats")
    r = abc(script, timeout)
    lines = stats_lines(r["out"])
    res: Dict[str, float] = {}
    if len(lines) >= 1:
        s = parse_stats(lines[0])
        res.update({"pi": s.get("pi"), "po": s.get("po"), "lat": s.get("lat"),
                    "and": s.get("and"), "lev": s.get("lev")})
    if len(lines) >= 2:
        s = parse_stats(lines[1])
        res.update({"map_area": s.get("area"), "map_delay": s.get("delay")})
    if len(lines) >= 3:
        s = parse_stats(lines[2])
        res.update({"lut6": s.get("nd"), "lut6_depth": s.get("lev")})
    if os.path.exists(LIBERTY):
        # NanGate 45 nm open cell library: combinational area and critical-path delay
        # from ABC's static timing, plus one DFF_X1 per register
        r = abc(f"read_lib -w {LIBERTY}; read_aiger {aig_path}; strash; dch; map; topo; stime",
                timeout)
        m = re.search(r"Area\s*=\s*([0-9.]+).*?Delay\s*=\s*([0-9.]+)\s*ps", r["out"])
        if m:
            res["lib_area"] = round(float(m.group(1)) + DFF_AREA * (res.get("lat") or 0), 3)
            res["lib_delay"] = float(m.group(2))
    return res


def classify_sec(out: str, timed_out: bool) -> str:
    """Map ABC verifier output to EQ / NEQ / UNDECIDED / TIMEOUT / ERROR."""
    low = out.lower()
    if "not equivalent" in low or "was asserted in frame" in low or \
            "property failed" in low or "counter-example" in low and "fail" in low:
        return "NEQ"
    if "networks are equivalent" in low or "property proved" in low:
        return "EQ"
    if timed_out:
        return "TIMEOUT"
    if "undecided" in low or "reached limit" in low or "timeout" in low:
        return "UNDECIDED"
    if "error" in low or "cannot" in low:
        return "ERROR"
    return "UNDECIDED"


def verify(spec: str, impl: str, method: str, timeout: float) -> dict:
    """Sequential equivalence from the init state with one ABC engine."""
    t = int(max(1, timeout))
    if method == "dsec":
        script = f"dsec -T {t} {spec} {impl}"
    elif method == "pdr":
        script = f"miter {spec} {impl}; pdr -T {t}"
    elif method == "dprove":
        script = f"miter {spec} {impl}; dprove -T {t}"
    elif method == "bmc":  # bug finding only (cannot prove), 20 frames
        script = f"miter {spec} {impl}; bmc3 -F 20 -T {t}"
    else:
        raise ValueError(method)
    r = abc(script, timeout + 30)
    status = classify_sec(r["out"], r["timeout"])
    if method == "bmc" and status != "NEQ":
        status = "NO_CEX_20"
    return {"status": status, "time": round(r["time"], 3),
            "tail": " | ".join(r["out"].strip().splitlines()[-2:])[:300]}


def parallel_map(fn: Callable, items: Iterable, jobs: int, desc: str = "") -> List:
    items = list(items)
    results: List = [None] * len(items)
    done = 0
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = {ex.submit(fn, it): k for k, it in enumerate(items)}
        for fut in as_completed(futs):
            k = futs[fut]
            try:
                results[k] = fut.result()
            except Exception as e:  # keep going, record the failure
                results[k] = {"error": repr(e), "item": repr(items[k])}
            done += 1
            if done % max(1, len(items) // 20) == 0 or done == len(items):
                print(f"  [{desc}] {done}/{len(items)} done, "
                      f"{time.time() - t0:.0f}s elapsed", flush=True)
    return results


def write_csv(path: str, rows: List[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    keys: List[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def read_csv(path: str) -> List[dict]:
    with open(path) as fh:
        return list(csv.DictReader(fh))


def jobs_default() -> int:
    env = os.environ.get("JOBS")
    if env:
        return int(env)
    return max(1, (os.cpu_count() or 2))


def log(msg: str) -> None:
    print(msg, flush=True)
    sys.stdout.flush()


# ABC prints this when backward retiming cannot find initial values that
# reproduce the original reset state (Touati & Brayton 1993). It then marks the
# moved registers as don't-care and later passes silently zero them.
INIT_FALLBACK_MARK = "The problem is unsatisfiable. DC latch values are used"


def init_fallback(abc_out: str) -> int:
    """Number of times an ABC run fell back to don't-care initial values."""
    return abc_out.count(INIT_FALLBACK_MARK)


def count_dc_latches(path: str) -> Optional[int]:
    import aiger
    try:
        return sum(i == aiger.DC for _, i in aiger.read_aiger(path).latches)
    except Exception:
        return None


def sanitize_aig(path: str) -> bool:
    """Give latches unique names (ABC retiming can emit duplicates that ABC
    itself then refuses to read back). PI/PO names are kept for matching."""
    import aiger  # local import to keep common.py light
    try:
        a = aiger.read_aiger(path)
    except Exception:
        return False
    a.latch_names = [f"L{k}" for k in range(len(a.latches))]
    if len(set(a.input_names)) != len(a.input_names):
        a.input_names = [f"{n}__{k}" for k, n in enumerate(a.input_names)]
    if len(set(a.output_names)) != len(a.output_names):
        a.output_names = [f"{n}__{k}" for k, n in enumerate(a.output_names)]
    aiger.write_aiger(a, path)
    return True
