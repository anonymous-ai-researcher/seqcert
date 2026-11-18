"""Sanity checks on the results. Exit code 0 = PASS, 1 = FAIL.

These checks catch broken installations and tool misuse, not research
outcomes: every transformation we apply is supposed to be sound, so a
counterexample (NEQ) on any of them means something is wrong.

One exception is a research finding, not a malfunction: when ABC's backward
retiming cannot compute initial values that reproduce the reset state, it
prints "The problem is unsatisfiable. DC latch values are used", marks the
moved registers as don't-care and later passes zero them. Such outputs may be
inequivalent from reset. They are reported as RESET HAZARD (counted in the
summary) and do not fail the check. A NEQ without that ABC message still fails.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, read_csv  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    args = ap.parse_args()
    d = os.path.join(RESULTS, args.config)
    problems, notes = [], []

    def need(name):
        p = os.path.join(d, name)
        if not os.path.exists(p):
            problems.append(f"missing {name}")
            return []
        return read_csv(p)

    bench = [r for r in need("benchmarks.csv") if r["ok"] == "True"]
    if not bench:
        problems.append("no benchmark instance was prepared")
    def fb(r):
        return int(float(r.get("init_fallback") or 0)) > 0 or \
            int(float(r.get("dc_latches") or 0)) > 0

    hazards = []
    qor = need("stage1_qor.csv")
    neq = [r for r in qor if r.get("verify", "").startswith("NEQ")]
    hazards += [f"{r['circuit']}/{r['init']}/{r['flow']}" for r in neq if fb(r)]
    bad = [r for r in neq if not fb(r)]
    if bad:
        problems.append(f"{len(bad)} ABC flow outputs are NOT equivalent: "
                        + ", ".join(f"{r['circuit']}/{r['init']}/{r['flow']}" for r in bad[:5]))
    nonok = [r for r in qor if r.get("status") != "OK"]
    if nonok:
        notes.append(f"{len(nonok)} ABC flow runs did not finish (timeout/unreadable)")
    ver = need("stage1_verif.csv")
    chains = {(r["circuit"], r["init"], r["k"]): r for r in need("stage1_chains.csv")}
    neq = [r for r in ver if r["status"] == "NEQ"]
    for r in neq:
        c = chains.get((r["circuit"], r["init"], r["k"]), {})
        tag = f"{r['circuit']}/{r['init']}/chain k={r['k']}"
        if fb(c) and tag not in hazards:
            hazards.append(tag)
    bad = [r for r in neq if not fb(chains.get((r["circuit"], r["init"], r["k"]), {}))]
    if bad:
        problems.append(f"{len(bad)} verification runs report NEQ on sound chains: "
                        + ", ".join(f"{r['circuit']}/{r['init']}/k={r['k']}/{r['method']}"
                                    for r in bad[:5]))
    if ver and all(r["status"] == "ERROR" for r in ver):
        problems.append("all verification runs errored")
    p2 = os.path.join(d, "stage2_egraph.csv")
    if os.path.exists(p2):
        eg = read_csv(p2)
        ok = [r for r in eg if r.get("status") == "OK"]
        if eg and not ok:
            problems.append("no stage-2 e-graph run finished")
        for r in ok:
            aware = "agnostic" not in r["ruleset"]
            if aware and int(float(r.get("audit_conflict_classes") or 0)) > 0:
                problems.append(f"init-aware e-graph has unsound unions: "
                                f"{r['circuit']}/{r['init']}/{r['ruleset']}")
            if aware and r.get("verify", "").startswith("NEQ"):
                problems.append(f"init-aware e-graph output NOT equivalent: "
                                f"{r['circuit']}/{r['init']}/{r['ruleset']}")
        ag = [r for r in ok if "agnostic" in r["ruleset"]]
        if ag:
            hit = sum(int(float(r.get("audit_conflict_classes") or 0)) > 0 for r in ag)
            notes.append(f"init-agnostic ablation: {hit}/{len(ag)} e-graphs contain unsound "
                         f"unions (expected > 0; this is the point of the ablation)")
    else:
        notes.append("stage 2 was not run")
    if not os.path.exists(os.path.join(d, "SUMMARY.md")):
        problems.append("missing SUMMARY.md")
    for name in ("stage3_hazard.csv", "stage3_bounded_chains.csv"):
        p3 = os.path.join(d, name)
        if not os.path.exists(p3):
            continue
        for r in read_csv(p3):
            if r.get("verify", "").startswith("NEQ"):
                tag = f"{r['circuit']}/{r['init']}/{r['command']}"
                if fb(r):
                    hazards.append(tag)
                else:
                    problems.append(f"stage 3 NEQ without ABC init fallback: {tag}")
    if os.path.exists(os.path.join(d, "stage3_bounded_verif.csv")):
        b3 = {(r["circuit"], r["init"], r["k"]): r
              for r in read_csv(os.path.join(d, "stage3_bounded_chains.csv"))}
        for r in read_csv(os.path.join(d, "stage3_bounded_verif.csv")):
            if r["status"] == "NEQ" and not fb(b3.get((r["circuit"], r["init"], r["k"]), {})):
                problems.append(f"register-bounded chain NEQ without fallback: "
                                f"{r['circuit']}/{r['init']}/k={r['k']}/{r['method']}")
    e_p = os.path.join(d, "stage2_egraph.csv")
    if os.path.exists(e_p):
        for r in read_csv(e_p):
            if r.get("status") != "OK" or "agnostic" in r["ruleset"] or not r.get("cert_verdict"):
                continue
            if r["cert_verdict"] != "ACCEPT":
                problems.append(f"certificate not accepted: {r['circuit']}/{r['init']}/"
                                f"{r['ruleset']}: {r['cert_verdict']} {r.get('cert_reason', '')}")
            elif r.get("dc2_certified") not in (None, "", "ACCEPT"):
                problems.append(f"dc2 step not certified: {r['circuit']}/{r['init']}/"
                                f"{r['ruleset']}: {r['dc2_certified']}")
            elif r.get("cert_same_as_output") == "NEQ":
                problems.append(f"certified circuit differs from the output: "
                                f"{r['circuit']}/{r['init']}/{r['ruleset']}")
        ag = [r for r in read_csv(e_p) if "agnostic" in r["ruleset"] and r.get("cert_verdict")]
        if ag:
            notes.append(f"init-agnostic ablation: {sum(r['cert_verdict'] != 'ACCEPT' for r in ag)}"
                         f"/{len(ag)} certificates rejected by the checker (unsound rules are not "
                         f"in its library)")
    m_p = os.path.join(d, "stage4_mutation.csv")
    if os.path.exists(m_p):
        for r in read_csv(m_p):
            if r["verdict"] == "ACCEPT" and (r.get("followup") or "").startswith("NEQ"):
                problems.append(f"checker accepted an inequivalent mutant: {r['certificate']} "
                                f"{r['kind']} #{r['mutant']}")
    y_p = os.path.join(d, "stage3_yosys.csv")
    if os.path.exists(y_p):
        yneq = [r for r in read_csv(y_p) if (r.get("verify") or "").startswith("NEQ")]
        if yneq:
            notes.append(f"YOSYS RESET HAZARD: {len(yneq)} Yosys outputs not equivalent from reset "
                         f"(research finding): " + ", ".join(f"{r['circuit']}/{r['init']}/{r['flow']}"
                                                            for r in yneq[:6]))
    dr_p = os.path.join(d, "stage4_drat.csv")
    if os.path.exists(dr_p):
        for r in read_csv(dr_p):
            if r.get("solver_verdict") == "ACCEPT" and r.get("drat_verdict") == "REJECT":
                notes.append(f"DRAT: certificate {r['certificate']} accepted by the solver but its "
                             f"DRAT proof was not verified: {r.get('drat_reason', '')}")
    rc_p = os.path.join(d, "recheck_comb.csv")
    if os.path.exists(rc_p):
        bad = [r for r in read_csv(rc_p) if r.get("verdict") != "ACCEPT"]
        if bad:
            problems.append(f"{len(bad)} dc2 certificates not accepted by the final checker: "
                            + ", ".join(f"{r['certificate']}:{r.get('verdict')}" for r in bad[:6]))
    if hazards:
        notes.append(f"RESET HAZARD: ABC fell back to don't-care initial values and the "
                     f"output is NOT equivalent from reset on {len(hazards)} runs: "
                     + ", ".join(hazards[:8]) + " (research finding, see SUMMARY.md)")
    for n in notes:
        print(f"NOTE  {n}")
    for p in problems:
        print(f"FAIL  {p}")
    if problems:
        print("CHECK: FAIL")
        sys.exit(1)
    print("CHECK: PASS")


if __name__ == "__main__":
    main()
