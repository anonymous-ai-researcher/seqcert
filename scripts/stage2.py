"""Stage 2: minimal sequential e-graph prototype vs. the ABC ceiling.

For each (circuit, init mode, ruleset):
  1. AIGER -> JSON -> seqegg (Rust/egg) equality saturation with explicit-init
     registers (rulesets: comb, comb+retime, comb+retime_agnostic[ablation])
  2. guarded-cycle CP-SAT extraction (scripts/extract.py)
  3. write AIGER, verify against the original with dsec (pdr as second opinion)
  4. measure raw result and result after a light ABC cleanup (dc2)
  5. certificate: emit it from the merge history (scripts/certify.py) and check
     it with the standalone checker (scripts/certcheck.py) in a separate
     process; the certified circuit is compared with the extracted one
  6. optionally run every SEC engine on the result (`sec_engines`), to compare
     post-hoc verification with certificate checking
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aiger  # noqa: E402
import audit as au  # noqa: E402
import certify  # noqa: E402
import induct  # noqa: E402
import extract as ex  # noqa: E402
from common import RESULTS, SEQEGG, WORK, abc, jobs_default, load_config, log, \
    measure, parallel_map, read_csv, run_cmd, sanitize_aig, verify, write_csv  # noqa: E402


def aig_to_json(a: aiger.Aig) -> dict:
    return {"inputs": a.input_names,
            "latches": [{"init": i, "next": n} for n, i in a.latches],
            "outputs": a.outputs, "ands": [list(t) for t in a.ands],
            "output_names": list(a.output_names)}


def aig_depth(a: aiger.Aig) -> int:
    """Longest combinational path in AND levels (registers and inputs start at 0)."""
    lv = [0] * (a.max_var + 1)
    for lhs, x, y in a.ands:
        lv[lhs >> 1] = 1 + max(lv[x >> 1], lv[y >> 1])
    sinks = [n for n, _ in a.latches] + list(a.outputs)
    return max((lv[l >> 1] for l in sinks), default=0)


def saturate_extract(spec, ruleset, stem, s2, period, row, prefix=""):
    """One certified round: (induction), saturation, guarded extraction, certificate.
    Returns (graph, choice, output path, circuit json, history path) or None."""
    jin, jout = stem + ".in.json", stem + ".egraph.json"
    hist = stem + ".history.json"
    circ = aig_to_json(spec)
    if "+ind" in ruleset:
        # inductive signal correspondence, proved before saturation (Ind steps)
        pairs, iinfo = induct.prove_staged(spec, time_limit=s2.get("ind_time_limit", 600),
                                           latch_time_limit=s2.get("ind_latch_time_limit", 1200))
        circ["merges"] = pairs
        row[prefix + "ind_status"] = iinfo.get("status")
        row[prefix + "ind_pairs"] = len(pairs)
        row[prefix + "ind_time"] = iinfo.get("time")
    json.dump(circ, open(jin, "w"))
    cmd = [SEQEGG, jin, jout, ruleset, str(s2["node_limit"]),
           str(s2["iter_limit"]), str(s2["time_limit"])]
    if s2.get("certify", True):
        cmd.append(hist)
    r = run_cmd(cmd, s2["time_limit"] + 600)
    if r["timeout"] or not os.path.exists(jout):
        row["status"] = "SAT_FAIL"
        row["msg"] = r["out"][-200:]
        return None
    g = json.load(open(jout))
    if not prefix:
        row.update({f"eg_{k}": v for k, v in g["stats"].items() if k != "ruleset"})
        row.update(au.audit(g, s2.get("audit_cycles", 16)))
    if period is not None and period < 0:
        # relative bound: f x AND depth of this round's input circuit, computed on the
        # circuit itself (the extractor's own estimate needs an acyclic original choice)
        period = max(1, int(-period * aig_depth(spec)))
    tl = s2["extract_time_limit"] * (s2.get("period_time_factor", 1.0) if period is not None else 1.0)
    choice, info = ex.extract(g, s2.get("w_reg", 3.0), tl,
                              workers=s2.get("extract_workers", 1), period=period,
                              seed=s2.get("extract_seed", 0))
    if not prefix:
        row.update({"period": info.get("period"), "orig_depth": aig_depth(spec),
                    "out_depth": info.get("depth")})
        row.update({f"ex_{k}": v for k, v in info.items()})
    if choice is None:
        row["status"] = "EXTRACT_FAIL"
        return None
    out = stem + ".aig"
    aiger.write_aiger(ex.to_aig(choice, g["roots"], spec), out)
    return g, choice, out, circ, hist


def certified_dc2(src_aig: str, stem: str, s2) -> dict:
    """Combinational resynthesis with ABC dc2, certified by the checker (comb
    certificate: same registers, equal next-state and output functions).
    Returns {"path": certified circuit or None, "comb_verdict": ...}."""
    raw = stem + ".dc2raw.aig"
    abc(f"read_aiger {src_aig}; strash; dc2; write_aiger -s {raw}", 300)
    if not os.path.exists(raw):
        return {"path": None, "comb_verdict": "DC2_FAIL"}
    sanitize_aig(raw)
    cert = {"kind": "comb", "circuit": aig_to_json(aiger.read_aiger(src_aig)),
            "target": aig_to_json(aiger.read_aiger(raw))}
    cpath, out = stem + ".comb.json", stem + ".dc2.aig"
    json.dump(cert, open(cpath, "w"))
    r = run_cmd([sys.executable, CERTCHECK, cpath, out], s2.get("cert_timeout", 3600))
    try:
        rep = json.loads(r["out"].strip().splitlines()[-1])
    except Exception:
        return {"path": None, "comb_verdict": "CHECK_ERROR"}
    if rep["verdict"] != "ACCEPT":
        return {"path": None, "comb_verdict": "REJECT", "comb_reason": rep.get("reason", "")}
    return {"path": out, "comb_verdict": "ACCEPT", "comb_check_time": rep.get("check_time")}


def run_one(task: dict) -> dict:
    # ablation / seed variants override configuration keys for this run only
    s2 = {**task["cfg"], **task.get("overrides", {})}
    src, ruleset = task["src"], task["ruleset"]
    seed = task.get("seed", "orig")
    label = task.get("label") or (ruleset if seed == "orig" else f"{ruleset}@{seed}")
    if task.get("period") is not None:
        label += f"|P{-task['period']:g}"  # clock-period bound: f x input AND depth
    # file names must not contain spaces or shell/ABC separators (ablation labels do)
    safe = re.sub(r"[^A-Za-z0-9+@|._-]", "_", label).replace("|", "_")
    stem = os.path.join(task["tmp"], f"{task['circuit']}__{task['init']}__{safe}")
    row = {"circuit": task["circuit"], "init": task["init"], "ruleset": label}
    # the e-graph starts from `seed_path`; verification is always vs. `src`
    spec = aiger.read_aiger(task.get("seed_path", src))
    if any(i == aiger.DC for _, i in spec.latches):
        # the seed has no defined reset state, so there is nothing sound to start from
        row["status"] = "SEED_DC_INIT"
        return row
    t0 = time.time()
    # SeqCert with induction runs several certified rounds; round r starts from the
    # circuit certified in round r-1, so equivalence follows by transitivity
    rounds = max(1, int(s2.get("seqcert_rounds", 1))) if "+ind" in ruleset else 1
    period = task.get("period")
    cert_parts = []
    for rd in range(rounds):
        last = rd == rounds - 1
        st = stem if last else f"{stem}.r{rd}"
        res = saturate_extract(spec, ruleset, st, s2, period if last else None, row,
                               prefix="" if last else f"r{rd}_")
        if res is None:
            return row
        g, choice, out, circ, hist = res
        if not last:
            c = certify_one(circ, hist, g, choice, out, st, s2) if s2.get("certify", True) else {}
            cert_parts.append(c)
            if c.get("cert_verdict") not in (None, "ACCEPT"):
                row.update({"status": "ROUND_CERT_FAIL", "cert_verdict": c.get("cert_verdict"),
                            "cert_reason": c.get("cert_reason", "")})
                return row
            # continue from the circuit written by the checker; optionally a certified
            # combinational resynthesis step (ABC dc2 + comb certificate) in between
            nxt = st + ".cert.aig" if c else out
            if s2.get("round_dc2", False) and c:
                d = certified_dc2(nxt, st, s2)
                if d["path"]:
                    nxt = d["path"]
                    cert_parts.append({"cert_check_time": d.get("comb_check_time")})
            spec = aiger.read_aiger(nxt)
    clean = stem + ".clean.aig"
    abc(f"read_aiger {out}; strash; scleanup; write_aiger -s {out}", 300)
    sanitize_aig(out)
    # final combinational cleanup (dc2); certified when certificates are on
    dc2_ok = False
    if s2.get("certify", True):
        d = certified_dc2(out, stem, s2)
        if d["path"]:
            shutil.copyfile(d["path"], clean)
            dc2_ok = True
        row["dc2_certified"] = d["comb_verdict"]
    if not dc2_ok:
        abc(f"read_aiger {out}; strash; dc2; write_aiger -s {clean}", 300)
        sanitize_aig(clean)
    row["total_time"] = round(time.time() - t0, 3)
    row["rounds"] = rounds
    row.update({f"raw_{k}": v for k, v in measure(out).items()})
    row.update({f"dc2_{k}": v for k, v in measure(clean).items()})
    v = verify(src, out, "dsec", s2["verify_timeout"])
    if v["status"] not in ("EQ", "NEQ"):
        v2 = verify(src, out, "pdr", s2["verify_timeout"])
        if v2["status"] in ("EQ", "NEQ"):
            v = {**v2, "status": v2["status"] + "(pdr)"}
    if v["status"].startswith("NEQ"):
        # confirm with BMC so that a NEQ always comes with a counterexample
        b = verify(src, out, "bmc", s2["verify_timeout"])
        v["status"] = "NEQ_CEX" if b["status"] == "NEQ" else v["status"]
    row["verify"] = v["status"]
    row["verify_time"] = v["time"]
    if s2.get("certify", True) and os.path.exists(hist):
        c = certify_one(circ, hist, g, choice, out, stem, s2)
        if cert_parts and c.get("cert_verdict") == "ACCEPT":
            # totals over all rounds (each round has its own certificate)
            for k in ("cert_check_time", "cert_steps", "cert_bytes", "cert_ind_steps"):
                c[k] = sum(float(p.get(k) or 0) for p in cert_parts + [c])
        row.update(c)
    for m in s2.get("sec_engines", []):
        e = verify(src, out, m, s2["verify_timeout"])
        row[f"sec_{m}"] = e["status"]
        row[f"sec_{m}_time"] = e["time"]
    row["status"] = "OK"
    row["path"] = out
    return row


CERTCHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certcheck.py")


def certify_one(circ, hist, g, choice, out, stem, s2) -> dict:
    """Emit the certificate, check it in a separate process, compare outputs."""
    res = {}
    try:
        cert, info = certify.emit(circ, hist, g, choice)
    except Exception as e:  # emitter failure is reported, not fatal
        return {"cert_verdict": "EMIT_FAIL", "cert_reason": str(e)[:200]}
    cpath, caig = stem + ".cert.json", stem + ".cert.aig"
    json.dump(cert, open(cpath, "w"))
    res.update({f"cert_{k}": v for k, v in info.items()})
    r = run_cmd([sys.executable, CERTCHECK, cpath, caig], s2.get("cert_timeout", 3600))
    try:
        rep = json.loads(r["out"].strip().splitlines()[-1])
    except Exception:
        return {**res, "cert_verdict": "CHECK_TIMEOUT" if r["timeout"] else "CHECK_ERROR"}
    res["cert_verdict"] = rep["verdict"]
    res["cert_check_time"] = rep.get("check_time")
    res["cert_process_time"] = round(r["time"], 3)
    if rep["verdict"] != "ACCEPT":
        res["cert_reason"] = rep.get("reason", "")[:200]
        return res
    for k in ("table", "steps", "rule_steps", "latch_steps", "ind_steps", "invariant",
              "chosen", "cert_bytes"):
        res[f"cert_{k}" if not k.startswith("cert_") else k] = rep.get(k)
    # the certified circuit must be the extracted one
    same = verify(out, caig, "dsec", 120)
    res["cert_same_as_output"] = same["status"]
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s2 = cfg["stage2"]
    outdir = os.path.join(RESULTS, args.config)
    tmp = os.path.join(WORK, args.config, "stage2")
    os.makedirs(tmp, exist_ok=True)
    bench = {(r["circuit"], r["init"]): r for r in
             read_csv(os.path.join(outdir, "benchmarks.csv")) if r["ok"] == "True"}
    seeds = {}
    qpath = os.path.join(outdir, "stage1_qor.csv")
    if os.path.exists(qpath):
        for r in read_csv(qpath):
            if r.get("status") == "OK" and r.get("verify") == "EQ" and r.get("path"):
                seeds[(r["circuit"], r["init"], r["flow"])] = r["path"]
    tasks = []
    for c in s2["circuits"]:
        for mode in s2["init_modes"]:
            if (c, mode) not in bench:
                continue
            rulesets = list(s2["rulesets"])
            if mode == "rand" and s2.get("agnostic_ablation", True):
                rulesets.append("comb+retime_agnostic")
            for rs in rulesets:
                tasks.append({"circuit": c, "init": mode, "ruleset": rs,
                              "src": bench[(c, mode)]["path"], "tmp": tmp, "cfg": s2})
            # ABC-seeded run: does the e-graph add anything on top of ABC?
            sf = s2.get("seed_flow")
            if sf and (c, mode, sf) in seeds:
                tasks.append({"circuit": c, "init": mode, "ruleset": s2.get("seed_ruleset", "comb+retime"),
                              "src": bench[(c, mode)]["path"], "seed": "abc",
                              "seed_path": seeds[(c, mode, sf)], "tmp": tmp, "cfg": s2})
            # clock-period-constrained extraction (bound = f x input AND depth)
            for f in s2.get("periods", []):
                tasks.append({"circuit": c, "init": mode, "ruleset": s2.get("period_ruleset", "comb+retime"),
                              "src": bench[(c, mode)]["path"], "period": -float(f),
                              "tmp": tmp, "cfg": s2})
            # component ablation and CP-SAT seed variance (config: ablations, seed_runs)
            for ab in s2.get("ablations", []):
                if ab.get("circuits") and c not in ab["circuits"]:
                    continue
                t = {"circuit": c, "init": mode, "ruleset": ab["ruleset"],
                     "label": ab["name"], "overrides": ab.get("overrides", {}),
                     "src": bench[(c, mode)]["path"], "tmp": tmp, "cfg": s2}
                if ab.get("period") is not None:      # ablation under a clock-period bound
                    t["period"] = -float(ab["period"])
                tasks.append(t)
    # CP-SAT runs `extract_workers` parallel search workers (portfolio + LNS) per
    # instance, so fewer instances run at once to keep the cores busy, not oversubscribed
    jobs = max(1, args.jobs // max(1, s2.get("extract_workers", 1)))
    log(f"stage2: {len(tasks)} e-graph runs, {jobs} at a time x "
        f"{s2.get('extract_workers', 1)} CP-SAT workers")
    rows = parallel_map(run_one, tasks, jobs, "stage2")
    write_csv(os.path.join(outdir, "stage2_egraph.csv"), rows)
    log("stage2 done")


if __name__ == "__main__":
    main()
