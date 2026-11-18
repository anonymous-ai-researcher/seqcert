"""Summarize the register-weight sensitivity.

Baseline w_reg = 3 comes from results/<base> (rows comb+retime+ind and
comb+retime+ind|P0.7); the other weights from results/<sens> (rows w_reg:<w> and
w_reg:<w>|P0.7). The metrics are exactly those quoted in the paper (Sec. V, RQ3):
  * certificates accepted, verification verdicts;
  * vs. the input circuit: mapped area, registers, mapped delay, NanGate area (incl. one
    DFF per register), geometric means over all instances;
  * vs. the ABC ceiling (smallest verified mapped area of the seven ABC flows), on the
    instances with a verified ABC sequential result;
  * 0.7x clock-period bound: instances meeting the bound, and paired with ABC's
    verified min-delay retiming (mapped and NanGate delay/area vs. the input).

  python scripts/wsens_summary.py [--base full] [--sens wsens]
writes results/<sens>/WSENS.md and results/<sens>/wsens_table.csv
"""
import argparse
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEQF = ["scorr", "scorr_dretime", "vss_like", "mindelay_ret", "iter3"]


def gm(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x) & (x > 0)]
    return float(np.exp(np.mean(np.log(x))) - 1) if len(x) else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="full")
    ap.add_argument("--sens", default="wsens")
    a = ap.parse_args()
    rb, rs = os.path.join(ROOT, "results", a.base), os.path.join(ROOT, "results", a.sens)
    bench = pd.read_csv(os.path.join(rb, "benchmarks.csv"))
    qor = pd.read_csv(os.path.join(rb, "stage1_qor.csv"))
    base = pd.read_csv(os.path.join(rb, "stage2_egraph.csv"))
    sens = pd.read_csv(os.path.join(rs, "stage2_egraph.csv"))

    # weights rerun in this experiment (same machine, same load) ...
    rows = {}
    for lab in sorted(set(sens.ruleset)):
        if lab.startswith("w_reg:") and "|" not in lab:
            w = float(lab.split(":")[1])
            rows[w] = (sens[sens.ruleset == lab], sens[sens.ruleset == lab + "|P0.7"])
    # ... plus the paper's own w_reg = 3 run (results/<base>), as a reproducibility row
    rows["3 (paper run)"] = (base[base.ruleset == "comb+retime+ind"], base[base.ruleset == "comb+retime+ind|P0.7"])

    key = ["circuit", "init"]
    orig = qor[qor.flow == "orig"].set_index(key)
    ok = qor[(qor.flow != "orig") & qor.verify.eq("EQ") & qor.map_area.notna()]
    ceil = ok.groupby(key).map_area.min()
    seqv = set(qor[qor.flow.isin(SEQF) & qor.verify.eq("EQ")].set_index(key).index)
    md = qor[(qor.flow == "mindelay_ret") & qor.verify.eq("EQ")].set_index(key)
    n_inst = len(bench[bench.ok.astype(str) == "True"])

    # compare all weights on the same instances: those finished (OK) for every weight
    okU = {w: rows[w][0][rows[w][0].status.eq("OK")].set_index(key) for w in rows}
    okP = {w: rows[w][1][rows[w][1].status.eq("OK") & rows[w][1].dc2_map_area.notna()].set_index(key)
           for w in rows}
    commonU = sorted(set.intersection(*[set(v.index) for v in okU.values()]))
    commonP = sorted(set.intersection(*[set(v.index) for v in okP.values()]))
    out = []
    for w in sorted(rows, key=lambda x: (isinstance(x, str), x if not isinstance(x, str) else 0)):
        u_all = okU[w]
        u = u_all.loc[commonU]
        rec = {"w_reg": w if isinstance(w, str) else f"{w:g}", "runs_ok": len(u_all), "instances": n_inst, "common": len(commonU),
               "cert_accept": int(u_all.cert_verdict.eq("ACCEPT").sum()),
               "verify_EQ": int(u_all.verify.astype(str).str.startswith("EQ").sum()),
               "verify_NEQ": int(u_all.verify.astype(str).str.startswith("NEQ").sum())}
        k = u.index.intersection(orig.index)
        for col, lab in (("map_area", "area"), ("lat", "regs"), ("map_delay", "delay"),
                         ("lib_area", "nangate_area")):
            rec[f"vs_input_{lab}"] = gm(u.loc[k, "dc2_" + col] / orig.loc[k, col])
        c = u.dropna(subset=["dc2_map_area"]).join(ceil.rename("ceil"), how="inner")
        c = c[[i in seqv for i in c.index]]
        r = c.dc2_map_area / c.ceil
        rec.update({"ceiling_n": len(r), "vs_ceiling": gm(r), "below_ceiling": int((r < 1 - 1e-9).sum())})
        p_all = okP[w]
        p = p_all.loc[commonP]
        kp = p.index.intersection(md.index)
        rec.update({"p07_met": len(p_all), "p07_paired": len(kp)})
        for lab, src, d, ar in (("ours", p.loc[kp], "dc2_map_delay", "dc2_map_area"),
                                ("abc", md.loc[kp], "map_delay", "map_area")):
            rec[f"p07_{lab}_delay"] = gm(src[d] / orig.loc[kp].map_delay)
            rec[f"p07_{lab}_area"] = gm(src[ar] / orig.loc[kp].map_area)
        for lab, src, d, ar in (("ours", p.loc[kp], "dc2_lib_delay", "dc2_lib_area"),
                                ("abc", md.loc[kp], "lib_delay", "lib_area")):
            rec[f"p07_{lab}_nangate_delay"] = gm(src[d] / orig.loc[kp].lib_delay)
            rec[f"p07_{lab}_nangate_area"] = gm(src[ar] / orig.loc[kp].lib_area)
        out.append(rec)
    t = pd.DataFrame(out)
    t.to_csv(os.path.join(rs, "wsens_table.csv"), index=False)

    pct = lambda x: f"{100 * x:+.1f}%" if pd.notna(x) else "n/a"  # noqa: E731
    lines = ["# Register-weight sensitivity (w_reg)", "",
             "All numeric rows were run together in results/%s; '3 (paper run)' is the run quoted in the paper (results/%s)." % (a.sens, a.base),
             "Columns after NEQ use only instances finished for every weight (%d without bound, "
             "%d meeting 0.7x for every weight); 0.7x met counts all instances meeting the bound." % (len(commonU), len(commonP)), "",
             "| w_reg | runs OK | cert. accepted | NEQ | area vs input | registers | delay | NanGate area "
             "| vs ABC ceiling (n, below) | 0.7x met | 0.7x paired: ours delay / area | ABC delay / area "
             "| NanGate ours delay / area | NanGate ABC delay / area |",
             "|" + "---|" * 14]
    for r in out:
        lines.append(
            f"| {r['w_reg']} | {r['runs_ok']}/{r['instances']} | {r['cert_accept']} | {r['verify_NEQ']} "
            f"| {pct(r['vs_input_area'])} | {pct(r['vs_input_regs'])} | {pct(r['vs_input_delay'])} "
            f"| {pct(r['vs_input_nangate_area'])} | {pct(r['vs_ceiling'])} ({r['ceiling_n']}, {r['below_ceiling']}) "
            f"| {r['p07_met']} | {pct(r['p07_ours_delay'])} / {pct(r['p07_ours_area'])} (n={r['p07_paired']}) "
            f"| {pct(r['p07_abc_delay'])} / {pct(r['p07_abc_area'])} "
            f"| {pct(r['p07_ours_nangate_delay'])} / {pct(r['p07_ours_nangate_area'])} "
            f"| {pct(r['p07_abc_nangate_delay'])} / {pct(r['p07_abc_nangate_area'])} |")
    bad = [r for r in out if r["verify_NEQ"] or r["cert_accept"] != r["runs_ok"]]
    lines += ["", "CHECK: " + ("FAIL (a NEQ result or a rejected certificate; report as is)" if bad else "PASS")]
    open(os.path.join(rs, "WSENS.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
