"""Aggregate CSVs into results/<config>/SUMMARY.md and three figures."""
from __future__ import annotations

import argparse
import math
import os
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, load_config, read_csv  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW, VIOLET = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#6250d6"
GRAY, INK, INK2, GRID = "#9b9a96", "#0b0b0b", "#52514e", "#e6e5e1"
STATUS_COLOR = {"EQ": BLUE, "UNDECIDED": YELLOW, "TIMEOUT": ORANGE, "NEQ": VIOLET,
                "ERROR": GRAY}


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def geomean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def pct(r):
    return "n/a" if r is None else f"{(r - 1) * 100:+.1f}%"


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    args = ap.parse_args()
    cfg = load_config(args.config)
    d = os.path.join(RESULTS, args.config)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
                         "axes.labelcolor": INK2, "text.color": INK,
                         "figure.dpi": 150, "savefig.dpi": 200, "savefig.bbox": "tight"})
    md = [f"# Results ({args.config})", "", cfg["description"], ""]

    bench = [r for r in read_csv(os.path.join(d, "benchmarks.csv")) if r["ok"] == "True"]
    md += [f"Benchmark instances: **{len(bench)}** "
           f"({len({b['circuit'] for b in bench})} circuits x init modes "
           f"{', '.join(cfg['init_modes'])}).", ""]

    # ---------------- stage 1a ----------------
    qor = read_csv(os.path.join(d, "stage1_qor.csv"))
    orig = {(r["circuit"], r["init"]): r for r in qor if r["flow"] == "orig"}
    flows = [f for f in cfg["stage1"]["qor_flows"]]
    md += ["## Stage 1a: ABC sequential flows (QoR ceiling)", "",
           "Geometric-mean ratio vs. the original circuit (negative = better). "
           "`verify` counts the dsec/pdr outcome of each flow output vs. the original.", "",
           "| flow | n | registers | AIG ANDs | mapped area | mapped delay | LUT-6 | verify |",
           "|---|---|---|---|---|---|---|---|"]
    best_area = {}
    for f in flows:
        rows = [r for r in qor if r["flow"] == f and r.get("status") == "OK"]
        ratios = defaultdict(list)
        for r in rows:
            o = orig.get((r["circuit"], r["init"]))
            if not o:
                continue
            for key in ("lat", "and", "map_area", "map_delay", "lut6"):
                a, b = fnum(r.get(key)), fnum(o.get(key))
                if a is not None and b:
                    ratios[key].append(a / b if a > 0 else 1e-3)
            if r.get("verify") == "EQ":
                k = (r["circuit"], r["init"])
                area = fnum(r.get("map_area"))
                if area is not None and (k not in best_area or area < best_area[k][0]):
                    best_area[k] = (area, f)
        vc = Counter(r.get("verify") for r in rows)
        md.append(f"| {f} | {len(rows)} | " + " | ".join(
            pct(geomean(ratios[k])) for k in ("lat", "and", "map_area", "map_delay", "lut6"))
            + f" | {dict(vc)} |")
    ceiling = geomean([best_area[k][0] / fnum(orig[k]["map_area"]) for k in best_area
                       if fnum(orig[k]["map_area"])])
    md += ["", f"**ABC ceiling** (best verified mapped area per instance over all flows): "
               f"{pct(ceiling)} vs. original.", ""]

    # ---------------- reset hazard in ABC retiming ----------------
    def _fb(r):
        return int(float(r.get("init_fallback") or 0)) > 0

    chains_p = os.path.join(d, "stage1_chains.csv")
    chains = read_csv(chains_p) if os.path.exists(chains_p) else []
    verif_p = os.path.join(d, "stage1_verif.csv")
    vneq = {(r["circuit"], r["init"], r["k"]) for r in
            (read_csv(verif_p) if os.path.exists(verif_p) else []) if r["status"] == "NEQ"}
    md += ["## Reset hazard in ABC retiming", "",
           "Runs in which ABC's backward retiming could not compute initial values that "
           "reproduce the reset state (`The problem is unsatisfiable. DC latch values are "
           "used`). ABC then treats the moved registers as don't-care, later passes zero "
           "them, and the output may be inequivalent from reset. Only the NEQ ones are "
           "unsound; they are excluded from the ABC ceiling.", "",
           "| source | runs | init fallback | fallback and NEQ | NEQ without fallback |",
           "|---|---|---|---|---|"]
    for f in flows:
        rows = [r for r in qor if r["flow"] == f and r["flow"] != "orig"]
        if not rows:
            continue
        nfb = sum(_fb(r) for r in rows)
        bad = sum(_fb(r) and r.get("verify", "").startswith("NEQ") for r in rows)
        other = sum((not _fb(r)) and r.get("verify", "").startswith("NEQ") for r in rows)
        md.append(f"| flow {f} | {len(rows)} | {nfb} | {bad} | {other} |")
    for k in sorted({r["k"] for r in chains}, key=int):
        rows = [r for r in chains if r["k"] == k]
        nfb = sum(_fb(r) for r in rows)
        bad = sum(_fb(r) and (r["circuit"], r["init"], r["k"]) in vneq for r in rows)
        other = sum((not _fb(r)) and (r["circuit"], r["init"], r["k"]) in vneq for r in rows)
        md.append(f"| chain k={k} | {len(rows)} | {nfb} | {bad} | {other} |")
    md.append("")

    # ---------------- stage 1b ----------------
    ver = read_csv(os.path.join(d, "stage1_verif.csv"))
    ks = sorted({int(r["k"]) for r in ver})
    methods = cfg["stage1"]["verifiers"]
    md += ["## Stage 1b: verifying retiming + resynthesis chains", "",
           f"Each chain applies k rounds of `{cfg['stage1']['verif_round']}`. "
           f"Timeout {cfg['stage1']['verif_timeout']} s per run.", "",
           "| k | engine | n | EQ | UNDECIDED | TIMEOUT | NEQ | median s | p90 s |",
           "|---|---|---|---|---|---|---|---|---|"]
    for k in ks:
        for m in methods:
            rows = [r for r in ver if int(r["k"]) == k and r["method"] == m]
            c = Counter(r["status"] for r in rows)
            ts = sorted(fnum(r["time"]) for r in rows)
            med = statistics.median(ts) if ts else 0
            p90 = ts[int(0.9 * (len(ts) - 1))] if ts else 0
            md.append(f"| {k} | {m} | {len(rows)} | {c.get('EQ', 0)} | {c.get('UNDECIDED', 0)}"
                      f" | {c.get('TIMEOUT', 0)} | {c.get('NEQ', 0)} | {med:.2f} | {p90:.2f} |")
    any_solved = {}
    for r in ver:
        key = (r["circuit"], r["init"], r["k"])
        any_solved[key] = any_solved.get(key, False) or r["status"] == "EQ"
    unsolved = Counter(int(k[2]) for k, v in any_solved.items() if not v)
    total = Counter(int(k[2]) for k in any_solved)
    md += ["", "Instances that **no** engine proved within the timeout: " +
           ", ".join(f"k={k}: {unsolved.get(k, 0)}/{total[k]}" for k in ks), ""]

    fig, axes = plt.subplots(1, len(methods), figsize=(3.2 * len(methods), 3.0), sharey=True)
    axes = axes if len(methods) > 1 else [axes]
    for ax, m in zip(axes, methods):
        bottom = [0.0] * len(ks)
        for st in ("EQ", "UNDECIDED", "TIMEOUT", "NEQ"):
            vals = []
            for k in ks:
                rows = [r for r in ver if int(r["k"]) == k and r["method"] == m]
                vals.append(100.0 * sum(r["status"] == st for r in rows) / max(1, len(rows)))
            ax.bar([str(k) for k in ks], vals, bottom=bottom, color=STATUS_COLOR[st],
                   edgecolor="white", linewidth=1.5, width=0.62, label=st)
            bottom = [b + v for b, v in zip(bottom, vals)]
        ax.set_title(m)
        style(ax)
    fig.supxlabel("rounds of retiming + resynthesis applied (k)", color=INK2, fontsize=10, y=-0.02)
    axes[0].set_ylabel("share of instances (%)")
    axes[0].set_ylim(0, 100)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.08))
    fig.savefig(os.path.join(d, "fig1_verification.png"))
    plt.close(fig)
    md += ["![verification](fig1_verification.png)", ""]

    # ---------------- stage 2 ----------------
    p2 = os.path.join(d, "stage2_egraph.csv")
    if os.path.exists(p2):
        eg = read_csv(p2)
        md += ["## Stage 2: sequential e-graph prototype", "",
               "Ratios are geometric means of mapped area over instances where the prototype "
               "finished. `vs ceiling` compares e-graph+dc2 to the best verified ABC flow.", "",
               "| ruleset | n ok | raw vs orig | +dc2 vs orig | +dc2 vs comb_dc2 | +dc2 vs ceiling"
               " | beats ceiling | verify | e-graphs with unsound unions |",
               "|---|---|---|---|---|---|---|---|---|"]
        combdc2 = {(r["circuit"], r["init"]): r for r in qor if r["flow"] == "comb_dc2"}
        audit_rows = []
        for rs in sorted({r["ruleset"] for r in eg}):
            rows = [r for r in eg if r["ruleset"] == rs and r.get("status") == "OK"]
            r_raw, r_dc, r_cd, r_ce, beats = [], [], [], [], 0
            for r in rows:
                k = (r["circuit"], r["init"])
                o = fnum(orig[k]["map_area"]) if k in orig else None
                raw, dc = fnum(r.get("raw_map_area")), fnum(r.get("dc2_map_area"))
                if o and raw:
                    r_raw.append(raw / o)
                if o and dc:
                    r_dc.append(dc / o)
                cd = fnum(combdc2.get(k, {}).get("map_area"))
                if cd and dc:
                    r_cd.append(dc / cd)
                if k in best_area and dc:
                    r_ce.append(dc / best_area[k][0])
                    beats += dc < best_area[k][0] - 1e-9
            vc = Counter(r.get("verify") for r in rows)
            unsound = sum(int(fnum(r.get("audit_conflict_classes")) or 0) > 0 for r in rows)
            audit_rows.append((rs, unsound, len(rows)))
            md.append(f"| {rs} | {len(rows)} | {pct(geomean(r_raw))} | {pct(geomean(r_dc))} | "
                      f"{pct(geomean(r_cd))} | {pct(geomean(r_ce))} | {beats}/{len(r_ce)} | "
                      f"{dict(vc)} | {unsound}/{len(rows)} |")
        prs = sorted({r["ruleset"] for r in eg if "|P" in r["ruleset"] and not r["ruleset"].startswith("abl:")},
                     key=lambda x: -float(x.split("|P")[1]))
        if prs:
            md_ = {(r["circuit"], r["init"]): r for r in qor if r["flow"] == "mindelay_ret"
                   and r.get("verify") == "EQ"}
            md += ["", "**Clock-period-constrained extraction** (bound = f x AND depth of the input; "
                   "unit-delay model). Ratios vs the original circuit after dc2 and mapping; "
                   "`min-delay ABC` = verified `mindelay_ret` flow on the same instances.", "",
                   "| bound | n ok | met | AND depth | mapped delay | mapped area | "
                   "min-delay ABC delay | min-delay ABC area | certificates |",
                   "|---|---|---|---|---|---|---|---|---|"]
            for rs in prs:
                rows = [r for r in eg if r["ruleset"] == rs and r.get("status") == "OK"]
                met = sum(1 for r in rows if fnum(r.get("out_depth")) is not None and
                          fnum(r.get("period")) is not None and
                          fnum(r["out_depth"]) <= fnum(r["period"]))
                dep, dl, ar, mdl, mar = [], [], [], [], []
                for r in rows:
                    k = (r["circuit"], r["init"])
                    if fnum(r.get("out_depth")) and fnum(r.get("orig_depth")):
                        dep.append(fnum(r["out_depth"]) / fnum(r["orig_depth"]))
                    o = orig.get(k, {})
                    if fnum(o.get("map_delay")) and fnum(r.get("dc2_map_delay")):
                        dl.append(fnum(r["dc2_map_delay"]) / fnum(o["map_delay"]))
                    if fnum(o.get("map_area")) and fnum(r.get("dc2_map_area")):
                        ar.append(fnum(r["dc2_map_area"]) / fnum(o["map_area"]))
                    if k in md_ and fnum(o.get("map_delay")) and fnum(o.get("map_area")):
                        mdl.append(fnum(md_[k]["map_delay"]) / fnum(o["map_delay"]))
                        mar.append(fnum(md_[k]["map_area"]) / fnum(o["map_area"]))
                acc = sum(r.get("cert_verdict") == "ACCEPT" for r in rows)
                md.append(f"| {rs.split('|P')[1]} x | {len(rows)} | {met} | {pct(geomean(dep))} | "
                          f"{pct(geomean(dl))} | {pct(geomean(ar))} | {pct(geomean(mdl))} | "
                          f"{pct(geomean(mar))} | {acc}/{len(rows)} |")
        pabl = sorted({r["ruleset"] for r in eg if r["ruleset"].startswith("abl:") and "|P" in r["ruleset"]})
        if pabl:
            md += ["", "**Retiming rules under a clock-period bound** (ablation). `with` = comb+retime+ind, "
                   "`without` = the same flow without retiming rules (comb+ind). `feasible` = runs whose "
                   "extraction met the bound; ratios vs the original on instances where both met it.", "",
                   "| bound | feasible with | feasible without | n both | AND depth with | AND depth without | "
                   "delay with | delay without | area with | area without |",
                   "|---|---|---|---|---|---|---|---|---|---|"]
            for lab in pabl:
                pf = lab.split("|P")[1]
                w = {(r["circuit"], r["init"]): r for r in eg if r["ruleset"] == f"comb+retime+ind|P{pf}"}
                wo = {(r["circuit"], r["init"]): r for r in eg if r["ruleset"] == lab}
                okw = {k for k, r in w.items() if r.get("status") == "OK"}
                okwo = {k for k, r in wo.items() if r.get("status") == "OK"}
                both = sorted(okw & okwo)

                def ratios(rs, col, ocol):
                    out = []
                    for k in both:
                        r, o = rs[k], orig.get(k, {})
                        num = fnum(r.get(col))
                        den = fnum(r.get("orig_depth")) if ocol is None else fnum(o.get(ocol))
                        if num and den:
                            out.append(num / den)
                    return pct(geomean(out))
                md.append(f"| {pf} x | {len(okw)}/{len(w)} | {len(okwo)}/{len(wo)} | {len(both)} | "
                          f"{ratios(w, 'out_depth', None)} | {ratios(wo, 'out_depth', None)} | "
                          f"{ratios(w, 'dc2_map_delay', 'map_delay')} | {ratios(wo, 'dc2_map_delay', 'map_delay')} | "
                          f"{ratios(w, 'dc2_map_area', 'map_area')} | {ratios(wo, 'dc2_map_area', 'map_area')} |")
        fails = Counter(r.get("status") for r in eg if r.get("status") != "OK")
        if fails:
            md += ["", f"Runs that did not finish: {dict(fails)}"]
        fig, ax = plt.subplots(figsize=(5.2, 2.8))
        names = [a[0] for a in audit_rows]
        vals = [100.0 * a[1] / max(1, a[2]) for a in audit_rows]
        colors = [ORANGE if "agnostic" in n else BLUE for n in names]
        ax.barh(names, vals, color=colors, height=0.55, edgecolor="white")
        for y, (v, a) in enumerate(zip(vals, audit_rows)):
            ax.text(v + 1.5, y, f"{a[1]}/{a[2]}", va="center", color=INK2, fontsize=9)
        ax.set_xlim(0, 110)
        ax.set_xlabel("e-graphs containing an unsound union (%)")
        ax.set_title("Semantic audit: init-aware vs init-agnostic retiming rules")
        style(ax)
        ax.xaxis.grid(True, color=GRID)
        ax.yaxis.grid(False)
        fig.savefig(os.path.join(d, "fig3_audit.png"))
        plt.close(fig)
        md += ["", "![audit](fig3_audit.png)", ""]

        # QoR scatter: e-graph+dc2 vs ABC ceiling
        fig, ax = plt.subplots(figsize=(4.4, 4.2))
        allpts = []
        for rs, col, lab in (("comb+retime", BLUE, "e-graph from original"),
                             ("comb+retime@abc", ORANGE, "e-graph seeded with ABC")):
            pts = []
            for r in eg:
                if r.get("ruleset") != rs or r.get("status") != "OK":
                    continue
                k = (r["circuit"], r["init"])
                dc = fnum(r.get("dc2_map_area"))
                o = fnum(orig[k]["map_area"]) if k in orig else None
                if k in best_area and dc and o:
                    pts.append((best_area[k][0] / o, dc / o))
            if pts:
                ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=38, color=col,
                           edgecolor="white", linewidth=1.2, zorder=3, label=lab)
                allpts += pts
        if allpts:
            lo = min(min(p) for p in allpts) * 0.95
            hi = max(max(p) for p in allpts) * 1.03
            ax.plot([lo, hi], [lo, hi], color=GRAY, linewidth=1, linestyle="--", zorder=1)
            ax.set_xlim(lo, hi)
            ax.set_ylim(lo, hi)
            ax.legend(frameon=False, fontsize=8, loc="upper left")
        ax.set_xlabel("ABC ceiling: mapped area / original")
        ax.set_ylabel("e-graph + dc2: mapped area / original")
        ax.set_title("Points below the diagonal beat ABC")
        style(ax)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        fig.savefig(os.path.join(d, "fig2_qor.png"))
        plt.close(fig)
        md += ["![qor](fig2_qor.png)", ""]

    # ---------------- certificates (stage 2) ----------------
    e_p = os.path.join(d, "stage2_egraph.csv")
    if os.path.exists(e_p):
        er = [r for r in read_csv(e_p) if r.get("status") == "OK" and r.get("cert_verdict")]
        if er:
            md += ["## Certificates", "",
                   "Every e-graph result is certified: the merge history becomes a certificate "
                   "(scripts/certify.py) that the standalone checker (scripts/certcheck.py) replays "
                   "in a separate process. For `@abc` runs the certificate covers the e-graph step "
                   "(seed to output). `SEC` = best of dsec/pdr/dprove on the same output.", "",
                   "| ruleset | runs | accepted | rejected | median check s | max check s | "
                   "median certificate KB | median steps | SEC undecided, certificate accepted |",
                   "|---|---|---|---|---|---|---|---|---|"]
            engines = cfg["stage2"].get("sec_engines", [])
            for rs in sorted({r["ruleset"] for r in er}):
                rows = [r for r in er if r["ruleset"] == rs]
                acc = [r for r in rows if r["cert_verdict"] == "ACCEPT"]
                ct = sorted(fnum(r.get("cert_check_time")) or 0 for r in acc)
                kb = sorted((fnum(r.get("cert_bytes")) or 0) / 1024 for r in acc)
                st = sorted(fnum(r.get("cert_steps")) or 0 for r in acc)
                und = sum(1 for r in acc if engines and not any(
                    r.get(f"sec_{m}") in ("EQ", "NEQ") for m in engines))
                med = lambda xs: statistics.median(xs) if xs else 0  # noqa: E731
                md.append(f"| {rs} | {len(rows)} | {len(acc)} | {len(rows) - len(acc)} | "
                          f"{med(ct):.3f} | {max(ct) if ct else 0:.3f} | {med(kb):.0f} | "
                          f"{med(st):.0f} | {und} |")
            dcc = Counter(r.get("dc2_certified") for r in er if r.get("dc2_certified"))
            if dcc:
                md += ["", f"Combinational resynthesis steps (ABC dc2) certified by the checker's "
                           f"comb certificate: {dict(dcc)}. With certification on, every reported "
                           f"`+dc2` result is covered by a chain of accepted certificates.", ""]
            pts = []
            for r in er:
                if r["cert_verdict"] != "ACCEPT" or not engines:
                    continue
                ts = [fnum(r.get(f"sec_{m}_time")) for m in engines
                      if r.get(f"sec_{m}") in ("EQ", "NEQ")]
                sec = min(ts) if ts else None
                pts.append((fnum(r.get("cert_check_time")) or 1e-3, sec))
            if pts:
                fig, ax = plt.subplots(figsize=(4.2, 4.0))
                tmax = max([cfg["stage2"]["verify_timeout"]] + [p for p, _ in pts])
                solved = [(c, s) for c, s in pts if s is not None]
                uns = [c for c, s in pts if s is None]
                ax.scatter([max(s, 1e-3) for _, s in solved], [max(c, 1e-3) for c, _ in solved],
                           s=16, color=BLUE, alpha=0.8, label="SEC decided", zorder=3)
                if uns:
                    ax.scatter([tmax * 1.5] * len(uns), [max(c, 1e-3) for c in uns], s=22,
                               color=ORANGE, marker="D", label="SEC undecided", zorder=3)
                lim = [1e-3, tmax * 3]
                ax.plot(lim, lim, color=GRAY, linewidth=1, linestyle="--", zorder=1)
                ax.set_xscale("log")
                ax.set_yscale("log")
                ax.set_xlim(lim)
                ax.set_ylim(lim)
                ax.set_xlabel("best SEC time (s)")
                ax.set_ylabel("certificate check time (s)")
                ax.legend(frameon=False, fontsize=8, loc="upper left")
                style(ax)
                fig.savefig(os.path.join(d, "fig5_cert.png"))
                plt.close(fig)
                md += ["", "![certificates](fig5_cert.png)", ""]
            md.append("")

    # ---------------- standard-cell library ----------------
    if any(fnum(r.get("lib_area")) for r in qor):
        md += ["## Standard-cell results (NanGate 45 nm open cell library)", "",
               "ABC `map` with the NanGate 45 nm library; area includes one DFF_X1 per register; "
               "delay from ABC static timing. Geometric means vs the original circuit.", "",
               "| design flow | n | area | delay |", "|---|---|---|---|"]
        def libgm(rows_, ka, kd):
            ar, dl = [], []
            for r in rows_:
                o = orig.get((r["circuit"], r["init"]), {})
                if fnum(r.get(ka)) and fnum(o.get("lib_area")):
                    ar.append(fnum(r[ka]) / fnum(o["lib_area"]))
                if fnum(r.get(kd)) and fnum(o.get("lib_delay")):
                    dl.append(fnum(r[kd]) / fnum(o["lib_delay"]))
            return len(ar), pct(geomean(ar)), pct(geomean(dl))
        for f in ("iter3", "vss_like", "mindelay_ret"):
            n_, a_, d_ = libgm([r for r in qor if r["flow"] == f and r.get("verify") == "EQ"], "lib_area", "lib_delay")
            md.append(f"| ABC {f} | {n_} | {a_} | {d_} |")
        if os.path.exists(e_p):
            er_ = [r for r in read_csv(e_p) if r.get("status") == "OK"]
            for l in sorted({r["ruleset"] for r in er_ if r["ruleset"].startswith("comb+retime+ind")}):
                n_, a_, d_ = libgm([r for r in er_ if r["ruleset"] == l], "dc2_lib_area", "dc2_lib_delay")
                md.append(f"| SeqCert {l} | {n_} | {a_} | {d_} |")
        md.append("")

    # ---------------- ablation, seed variance, overhead, runtime ----------------
    if os.path.exists(e_p):
        allr = [r for r in read_csv(e_p) if r.get("status") == "OK"]
        base = {(r["circuit"], r["init"]): r for r in allr if r["ruleset"] == "comb+retime+ind"}
        ceil_ = {}
        for r in qor:
            if r.get("verify") == "EQ" and r["flow"] != "orig" and fnum(r.get("map_area")):
                k = (r["circuit"], r["init"])
                ceil_[k] = min(ceil_.get(k, 1e18), fnum(r["map_area"]))
        labs = ["comb+retime+ind"] + sorted({r["ruleset"] for r in allr
                                             if r["ruleset"].startswith("abl:") and "|P" not in r["ruleset"]})
        if len(labs) > 1:
            md += ["## Component ablation", "",
                   "Same instances for every row (those where all variants finished). Mapped area "
                   "after the certified dc2 step; `vs ceiling` = best verified ABC flow.", "",
                   "| variant | n | area vs orig | registers vs orig | delay vs orig | vs ceiling | "
                   "beats ceiling | median time s |", "|---|---|---|---|---|---|---|---|"]
            by = {l: {(r["circuit"], r["init"]): r for r in allr if r["ruleset"] == l} for l in labs}
            common = set.intersection(*[set(v) for v in by.values()]) if by else set()
            for l in labs:
                rows_ = [by[l][k] for k in sorted(common)]
                ks_ = sorted(common)

                def rat(num, den):
                    return num / den if num and den else None

                ar = [rat(fnum(r.get("dc2_map_area")), fnum(orig.get(k, {}).get("map_area")))
                      for k, r in zip(ks_, rows_)]
                def lat_rat(x, o):
                    # both counts must be known; zero registers count as one
                    return None if x is None or o is None else max(x, 1) / max(o, 1)

                rg = [lat_rat(fnum(r.get("dc2_lat")), fnum(orig.get(k, {}).get("lat")))
                      for k, r in zip(ks_, rows_)]
                dl = [rat(fnum(r.get("dc2_map_delay")), fnum(orig.get(k, {}).get("map_delay")))
                      for k, r in zip(ks_, rows_)]
                vc = [rat(fnum(r.get("dc2_map_area")), ceil_.get(k)) for k, r in zip(ks_, rows_)]
                ar, rg, dl, vc = ([v for v in xs if v] for xs in (ar, rg, dl, vc))
                tt = sorted(fnum(r.get("total_time")) or 0 for r in rows_)
                md.append(f"| {l} | {len(rows_)} | {pct(geomean(ar))} | {pct(geomean(rg))} | {pct(geomean(dl))} | "
                          f"{pct(geomean(vc))} | {sum(v < 1 - 1e-9 for v in vc)}/{len(vc)} | "
                          f"{statistics.median(tt) if tt else 0:.0f} |")
            md.append("")
        seeds = sorted({r["ruleset"] for r in allr if r["ruleset"].startswith("seed:")})
        if seeds:
            spreads = []
            for k in base:
                vals = [fnum(base[k]["dc2_map_area"])] + [fnum(r["dc2_map_area"]) for r in allr
                                                          if r["ruleset"] in seeds and (r["circuit"], r["init"]) == k]
                if len(vals) == len(seeds) + 1 and min(vals) > 0:
                    spreads.append(100.0 * (max(vals) - min(vals)) / min(vals))
            if spreads:
                md += ["## CP-SAT seed variance", "",
                       f"{len(spreads)} instances, {len(seeds) + 1} seeds each: spread of mapped area "
                       f"(max-min)/min median {statistics.median(spreads):.2f}%, max {max(spreads):.2f}%.", ""]
        ovh = {(r["circuit"], r["init"]): r for r in allr if r["ruleset"] == "ovh:no history"}
        ref = {(r["circuit"], r["init"]): r for r in allr if r["ruleset"] == "comb+retime"}
        ratios = [fnum(ref[k]["eg_saturation_time"]) / fnum(ovh[k]["eg_saturation_time"])
                  for k in ovh if k in ref and fnum(ovh[k].get("eg_saturation_time"))
                  and fnum(ref[k].get("eg_saturation_time"))]
        if ratios:
            md += ["## Overhead of recording the merge history", "",
                   f"Saturation time with history / without, same instances ({len(ratios)}): "
                   f"geometric mean {geomean(ratios):.2f}x, max {max(ratios):.2f}x.", ""]
        rt = [("ABC " + f, sorted(fnum(r.get("flow_time")) or 0 for r in qor if r["flow"] == f))
              for f in flows if f != "orig"]
        rt += [(l, sorted(fnum(r.get("total_time")) or 0 for r in allr if r["ruleset"] == l))
               for l in ("comb+retime", "comb+retime+ind", "comb+retime+ind|P1")]
        rt += [("certificate check (+ind)", sorted(fnum(r.get("cert_check_time")) or 0 for r in allr
                                                    if r["ruleset"] == "comb+retime+ind"))]
        md += ["## Runtime", "", "| step | n | median s | p90 s | max s |", "|---|---|---|---|---|"]
        for name, ts in rt:
            if ts:
                md.append(f"| {name} | {len(ts)} | {statistics.median(ts):.1f} | "
                          f"{ts[int(0.9 * (len(ts) - 1))]:.1f} | {ts[-1]:.1f} |")
        md.append("")

    # ---------------- stage 3 ----------------
    hz_p = os.path.join(d, "stage3_hazard.csv")
    if os.path.exists(hz_p):
        hz = [r for r in read_csv(hz_p) if r.get("status") == "OK"]
        allhz = read_csv(hz_p)
        def bad(r):
            return r.get("verify", "").startswith("NEQ")

        def _mn(a, b):
            return min([x for x in (a, b) if x], default=None)
        # best correct output per instance: original circuit or any EQ output
        inst_p = os.path.join(d, "stage3_instances.csv")
        best = {}
        for r in (read_csv(inst_p) if os.path.exists(inst_p) else []):
            best[(r["circuit"], r["init"])] = (fnum(r.get("o_map_delay")), fnum(r.get("o_map_area")))
        for r in hz:
            if r.get("verify") == "EQ":
                k = (r["circuit"], r["init"])
                dl, ar = fnum(r.get("map_delay")), fnum(r.get("map_area"))
                bd, ba = best.get(k, (None, None))
                best[k] = (_mn(dl, bd), _mn(ar, ba))
        md += ["## Stage 3a: reset hazards in ABC retiming", "",
               "Each command or chain is applied once to every instance (all-zero reset plus "
               "several random reset states). `NEQ` = not equivalent from reset (dsec, or a "
               "BMC counterexample when dsec cannot decide). `gain` = geometric-mean delay "
               "and area of the corrupted outputs relative to the best correct output on "
               "the same instance (negative = the wrong circuit looks better).", "",
               "| command | runs | fallback | NEQ | circuits hit | NEQ w/o fallback | undecided"
               " | delay gain of NEQ | area gain of NEQ |",
               "|---|---|---|---|---|---|---|---|---|"]
        order = list(cfg.get("stage3", {}).get("hazard_commands", {}))
        order += sorted({r["command"] for r in allhz if r["kind"] == "chain"},
                        key=lambda c: int(c[5:]))
        rates = []
        for c in order:
            rows = [r for r in hz if r["command"] == c]
            if not rows:
                continue
            nb = [r for r in rows if bad(r)]
            fb = sum(int(float(r.get("init_fallback") or 0)) > 0 for r in rows)
            nofb = sum(int(float(r.get("init_fallback") or 0)) == 0 for r in nb)
            und = sum(r.get("verify") not in ("EQ",) and not bad(r) for r in rows)
            dg = geomean([fnum(r["map_delay"]) / best[(r["circuit"], r["init"])][0] for r in nb
                          if best.get((r["circuit"], r["init"]), (None,))[0]])
            ag = geomean([fnum(r["map_area"]) / best[(r["circuit"], r["init"])][1] for r in nb
                          if best.get((r["circuit"], r["init"]), (None, None))[1]])
            circ = len({r["circuit"] for r in nb})
            md.append(f"| {c} | {len(rows)} | {fb} | {len(nb)} | {circ} | {nofb} | {und} | "
                      f"{pct(dg)} | {pct(ag)} |")
            rates.append((c, 100.0 * len(nb) / len(rows), circ))
        ninst = len({(r["circuit"], r["init"]) for r in hz})
        nhit = len({(r["circuit"], r["init"]) for r in hz if bad(r)})
        nc = len({r["circuit"] for r in hz})
        nch = len({r["circuit"] for r in hz if bad(r)})
        md += ["", f"Instances with at least one corrupted output: **{nhit}/{ninst}**; "
                   f"circuits: **{nch}/{nc}**.", ""]
        if rates:
            fig, ax = plt.subplots(figsize=(7.2, 3.0))
            names = [c for c, _, _ in rates]
            vals = [v for _, v, _ in rates]
            cols = [ORANGE if n.startswith("chain") else BLUE for n in names]
            ax.bar(range(len(vals)), vals, color=cols, width=0.62)
            for i, (v, (_, _, circ)) in enumerate(zip(vals, rates)):
                if v > 0:
                    ax.text(i, v, f"{v:.1f}%", ha="center", va="bottom", fontsize=8, color=INK)
            ax.set_xticks(range(len(vals)))
            ax.set_xticklabels([n.replace("_", " ") for n in names], rotation=30, ha="right")
            ax.set_ylabel("outputs not equivalent\nfrom reset (%)", color=INK2)
            style(ax)
            fig.savefig(os.path.join(d, "fig4_hazard.png"))
            plt.close(fig)
            md += ["![hazard](fig4_hazard.png)", ""]

    y_p = os.path.join(d, "stage3_yosys.csv")
    if os.path.exists(y_p):
        yr = read_csv(y_p)
        md += ["## Stage 3c: Yosys sequential flows", "",
               "Yosys passes that may move registers, applied to the same instances. `registers kept` "
               "= output has the same number of registers as the input.", "",
               "| flow | runs | OK | NEQ from reset | undecided | registers kept | interface mismatch | error |",
               "|---|---|---|---|---|---|---|---|"]
        nin = {(r["circuit"], r["init"]): fnum(r.get("o_lat")) for r in
               (read_csv(os.path.join(d, "stage3_instances.csv")) if os.path.exists(os.path.join(d, "stage3_instances.csv")) else [])}
        for fl in sorted({r["flow"] for r in yr}):
            rs_ = [r for r in yr if r["flow"] == fl]
            okr = [r for r in rs_ if r.get("status") == "OK"]
            md.append(f"| {fl} | {len(rs_)} | {len(okr)} | "
                      f"{sum((r.get('verify') or '').startswith('NEQ') for r in okr)} | "
                      f"{sum(r.get('verify') not in ('EQ',) and not (r.get('verify') or '').startswith('NEQ') for r in okr)} | "
                      f"{sum(fnum(r.get('lat_out')) == nin.get((r['circuit'], r['init'])) for r in okr)} | "
                      f"{sum(r.get('status') == 'INTERFACE_MISMATCH' for r in rs_)} | "
                      f"{sum(r.get('status') in ('ERROR', 'TIMEOUT') for r in rs_)} |")
        md.append("")

    bc_p = os.path.join(d, "stage3_bounded_chains.csv")
    bv_p = os.path.join(d, "stage3_bounded_verif.csv")
    if os.path.exists(bc_p) and os.path.exists(bv_p):
        bc = read_csv(bc_p)
        bv = read_csv(bv_p)
        md += ["## Stage 3b: register-bounded chains", "",
               f"Each round: `{cfg['stage3']['bounded_round']}` (min-register and "
               "most-forward retiming only). `registers` = geometric-mean register count "
               "relative to the input.", "",
               "| k | chains | registers | engine | EQ | UNDECIDED | TIMEOUT | NEQ | median s | p90 s |",
               "|---|---|---|---|---|---|---|---|---|---|"]
        bks = sorted({int(r["k"]) for r in bv})
        un_b = {}
        for k in bks:
            ch = [r for r in bc if int(r["k"]) == k and r.get("status") == "OK"]
            reg = geomean([fnum(r["lat"]) / fnum(r["o_lat"]) for r in ch
                           if fnum(r.get("lat")) and fnum(r.get("o_lat"))])
            for m in cfg["stage1"]["verifiers"]:
                rows = [r for r in bv if int(r["k"]) == k and r["method"] == m]
                c = Counter(r["status"] for r in rows)
                ts = sorted(fnum(r["time"]) or 0 for r in rows)
                med = statistics.median(ts) if ts else 0
                p90 = ts[int(0.9 * (len(ts) - 1))] if ts else 0
                md.append(f"| {k} | {len(ch)} | {pct(reg)} | {m} | {c.get('EQ', 0)} | "
                          f"{c.get('UNDECIDED', 0)} | {c.get('TIMEOUT', 0)} | {c.get('NEQ', 0)} | "
                          f"{med:.2f} | {p90:.2f} |")
            dec = defaultdict(bool)
            for r in bv:
                if int(r["k"]) == k:
                    key = (r["circuit"], r["init"])
                    dec[key] = dec[key] or r["status"] in ("EQ", "NEQ")
            un_b[k] = (sum(not v for v in dec.values()), len(dec))
        md += ["", "Chains that **no** engine decided: "
               + ", ".join(f"k={k}: {a}/{b}" for k, (a, b) in un_b.items()), ""]

    # ---------------- stage 4 ----------------
    m_p = os.path.join(d, "stage4_mutation.csv")
    if os.path.exists(m_p):
        mr = read_csv(m_p)
        md += ["## Stage 4: mutation testing of the checker", "",
               "Random corruptions of accepted certificates. An accepted mutant is fine only if the "
               "circuit the checker certifies is equivalent to the circuit the mutant claims "
               "(`accepted, EQ`); `accepted, NEQ` would be a checker soundness bug.", "",
               "| mutation | mutants | rejected | accepted, EQ | accepted, NEQ | accepted, undecided |",
               "|---|---|---|---|---|---|"]
        for kd in sorted({r["kind"] for r in mr}):
            rs_ = [r for r in mr if r["kind"] == kd and r["verdict"] != "NOT_APPLICABLE"]
            acc = [r for r in rs_ if r["verdict"] == "ACCEPT"]
            md.append(f"| {kd} | {len(rs_)} | {sum(r['verdict'] == 'REJECT' for r in rs_)} | "
                      f"{sum(r.get('followup') == 'EQ' for r in acc)} | "
                      f"{sum((r.get('followup') or '').startswith('NEQ') for r in acc)} | "
                      f"{sum(r.get('followup') not in ('EQ',) and not (r.get('followup') or '').startswith('NEQ') for r in acc)} |")
        md.append("")

    dr_p = os.path.join(d, "stage4_drat.csv")
    if os.path.exists(dr_p):
        dr = read_csv(dr_p)
        ok_ = [r for r in dr if r.get("drat_verdict") == "ACCEPT"]
        ratio = [fnum(r["drat_time"]) / fnum(r["solver_time"]) for r in ok_
                 if fnum(r.get("solver_time")) and fnum(r.get("drat_time"))]
        md += ["## Stage 4b: DRAT-verified certificate checking", "",
               f"{len(dr)} certificates re-checked with every UNSAT answer verified by drat-trim: "
               f"{len(ok_)} accepted, "
               f"{sum(r.get('drat_verdict') == 'REJECT' for r in dr)} rejected, "
               f"{sum(r.get('drat_verdict') not in ('ACCEPT', 'REJECT') for r in dr)} timeout/error; "
               f"DRAT-verified queries {sum(int(fnum(r.get('drat_drat_verified')) or 0) for r in dr)}; "
               f"time ratio DRAT / solver geometric mean {geomean(ratio):.2f}x" if ratio else
               f"{len(dr)} certificates re-checked; none accepted in DRAT mode", ""]

    eg_p = os.path.join(d, "stage2_egraph.csv")
    if os.path.exists(eg_p):
        st = {}
        for r in read_csv(eg_p):
            if r.get("ruleset") == "comb+retime+ind":
                for pre in ("r0_", "r1_", ""):
                    if r.get(pre + "ind_status"):
                        st[r[pre + "ind_status"]] = st.get(r[pre + "ind_status"], 0) + 1
        if st:
            md += ["## Induction (comb+retime+ind, all rounds)", "",
                   "OK = signal correspondence over all nodes; OK_LATCH = register correspondence "
                   "after the node-level fixpoint ran out of time: " +
                   ", ".join(f"{k} {v}" for k, v in sorted(st.items())), ""]

    rc_p = os.path.join(d, "recheck_comb.csv")
    if os.path.exists(rc_p):
        rc = read_csv(rc_p)
        tt = sorted(fnum(r.get("time")) or 0 for r in rc)
        acc = sum(r.get("verdict") == "ACCEPT" for r in rc)
        md += ["## dc2 certificates re-checked with the sweeping checker", "",
               f"{len(rc)} combinational certificates: {acc} accepted, "
               f"{sum(r.get('verdict') == 'REJECT' for r in rc)} rejected, "
               f"{len(rc) - acc - sum(r.get('verdict') == 'REJECT' for r in rc)} timeout/error; "
               f"time median {statistics.median(tt) if tt else 0:.2f} s, max {max(tt) if tt else 0:.1f} s; "
               f"internal merges proved {sum(int(fnum(r.get('merges')) or 0) for r in rc)}.", ""]

    # ---------------- decision hints ----------------
    md += ["## Go / no-go indicators", ""]
    hard = [k for k in ks if k >= 2]
    if hard:
        n_un = sum(unsolved.get(k, 0) for k in hard)
        n_tot = sum(total[k] for k in hard)
        md.append(f"- Verification bottleneck (k>=2, no engine proves EQ): "
                  f"{n_un}/{n_tot} = {100.0 * n_un / max(1, n_tot):.1f}% of chains.")
    md.append(f"- ABC ceiling vs original (mapped area): {pct(ceiling)}.")
    md += ["", "Interpretation guide: see README.md, section 'How to read the results'."]
    with open(os.path.join(d, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(md) + "\n")
    print(f"wrote {os.path.join(d, 'SUMMARY.md')}")


if __name__ == "__main__":
    main()
