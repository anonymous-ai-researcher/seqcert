"""Generates every table and every number of the appendix of the extended version from the result files.

  python gen_appendix.py <results/full> <results/wsens> <results/recheck> <repository root> <out dir>

Writes <out dir>/tab_*.tex, <out dir>/numbers.tex (macros used in the appendix prose) and
<out dir>/PROVENANCE.md (one line per table / macro: source file, filter, definition).
Numbers quoted in the 6-page paper are asserted at the end (ASSERT lines).
"""
import json, os, re, sys
import numpy as np, pandas as pd

R, RW, RC, PKG, OUT = sys.argv[1:6]
rd = lambda f: pd.read_csv(os.path.join(R, f), low_memory=False)
bench, qor, eg = rd("benchmarks.csv"), rd("stage1_qor.csv"), rd("stage2_egraph.csv")
haz, yos = rd("stage3_hazard.csv"), rd("stage3_yosys.csv")
ch, v1 = rd("stage1_chains.csv"), rd("stage1_verif.csv")
bc, v3 = rd("stage3_bounded_chains.csv"), rd("stage3_bounded_verif.csv")
mut, drat, comb = rd("stage4_mutation.csv"), rd("stage4_drat.csv"), rd("recheck_comb.csv")
cfg = json.load(open(os.path.join(PKG, "config/full.json")))
KEY = ["circuit", "init"]
o = bench.set_index(KEY)
PROV, MAC, CHK = [], {}, []

def gm(x):
    x = np.asarray(x, float); return float(np.exp(np.mean(np.log(x))) - 1)
def pct(x, d=1, sign=True):
    s = f"{100 * x:+.{d}f}" if sign else f"{100 * x:.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$") + "\\%"
def num(x):
    # as in the paper: thousands separator from five digits on (1295, 2781, but 10{,}544)
    x = int(x); return f"{x:,}".replace(",", "{,}") if abs(x) >= 10000 else str(x)
def sec(x):
    return f"{x:.2f}" if x < 10 else (f"{x:.1f}" if x < 100 else num(round(x)))
def suite(c): return {"iscas89": "ISCAS89", "iscas99": "ITC99", "iwls05": "IWLS 2005"}[c.split("-")[0]]
def short(c): return c.split("-", 1)[1].replace("_", "\\_")
def tt(s): return "\\texttt{" + s.replace("_", "\\_") + "}"
def write(name, body, prov):
    open(os.path.join(OUT, name), "w").write(body + "\n"); PROV.append(f"- `{name}`: {prov}")
def mac(name, val, prov):
    MAC[name] = str(val); PROV.append(f"- `\\{name}` = {val}: {prov}")
def check(label, got, want):
    ok = (abs(got - want) < 1e-9) if isinstance(want, (int, float)) else got == want
    CHK.append(f"{'ASSERT ok ' if ok else 'ASSERT FAIL'} {label}: {got} (paper: {want})")
    assert ok, CHK[-1]
def tab(spec, head, rows, star=False, caption="", label="", size="\\footnotesize", colsep=None):
    """Table body without a float environment (caption, label, tabular); the appendix wraps it."""
    L = ["\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}", size]
    if colsep: L.append(f"\\setlength{{\\tabcolsep}}{{{colsep}}}")
    L += [f"\\begin{{tabular}}{{{spec}}}", "\\toprule", head + " \\\\", "\\midrule"]
    L += [r if r == "\\midrule" else r + " \\\\" for r in rows]
    L += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(L)

# ---------------------------------------------------------------- A1 benchmarks
z = bench[bench.init == "zero"].copy(); z["suite"] = z.circuit.map(suite)
rr = bench[bench.init == "rand"].set_index("circuit")
assert all((z.set_index("circuit")[c] == rr[c]).all() for c in ("pi", "po", "lat", "and", "lev"))
order = {"ISCAS89": 0, "ITC99": 1, "IWLS 2005": 2}
z = z.assign(o=z.suite.map(order)).sort_values(["o", "lat", "and"]).reset_index(drop=True)
cells = [f"{short(r.circuit)} & {num(r.pi)} & {num(r.po)} & {num(r.lat)} & {num(r['and'])} & {num(r.lev)}" for _, r in z.iterrows()]
n3 = 20
rows = []
for i in range(n3):
    rows.append(" & ".join(cells[i + n3 * j] for j in range(3)))
head = " & ".join(["circuit & PI & PO & reg. & AND & depth"] * 3)
write("tab_bench.tex", tab("lrrrrr@{\\hspace{14pt}}lrrrrr@{\\hspace{14pt}}lrrrrr", head, rows, star=True,
      caption="The 60 benchmark circuits as And-Inverter Graphs: primary inputs and outputs, registers, AND vertices and AND depth. "
              "Order: ISCAS89 (26), ITC99 (20), IWLS~2005 (14), each by register count.",
      label="tab:bench", colsep="4.6pt"),
      "benchmarks.csv, rows with init == zero (columns pi, po, lat, and, lev; identical for init == rand, asserted)")
check("circuits", len(z), 60); check("ISCAS89", int((z.suite == "ISCAS89").sum()), 26)
check("ITC99", int((z.suite == "ITC99").sum()), 20); check("IWLS", int((z.suite == "IWLS 2005").sum()), 14)
check("min registers", int(z.lat.min()), 3); check("max registers", int(z.lat.max()), 10544)

# ---------------------------------------------------------------- A2 rules
src = open(os.path.join(PKG, "seqegg/src/main.rs")).read()
rules = re.findall(r'rewrite!\("([^"]+)";\s*"([^"]+)"\s*=>\s*"([^"]+)"\)', src)
verdict = {}
for ln in open(os.path.join(R, "rules_check.txt")):
    p = ln.split()
    if len(p) >= 3 and p[1].isdigit(): verdict[p[0]] = (int(p[1]), p[2])
def sx(s):
    tok = re.findall(r"\(|\)|[^\s()]+", s); pos = 0
    def parse():
        nonlocal pos
        t = tok[pos]; pos += 1
        if t == "(":
            op = tok[pos]; pos += 1; args = []
            while tok[pos] != ")": args.append(parse())
            pos += 1; return (op, args)
        return t
    def show(e, top=True):
        if isinstance(e, str):
            return "0" if e == "c0" else e.lstrip("?")
        op, a = e
        if op == "and":
            s_ = show(a[0], False) + "\\wedge " + show(a[1], False); return s_ if top else "(" + s_ + ")"
        if op == "not":
            x = a[0]
            return "\\neg " + (show(x, False) if isinstance(x, str) or x[0] != "and" else show(x, False))
        return "\\mathsf{r}_{%s}(%s)" % (op[1], show(a[0], True))
    return "$" + show(parse()) + "$"
def rrow(n, l, r):
    D, v = verdict[n]
    return f"\\textsf{{{n}}} & {sx(l)} & {sx(r)} & {D} & {'valid' if v == 'VALID' else '\\textbf{invalid}'}"
aware = [x for x in rules if not x[0].startswith("ag-")]; agn = [x for x in rules if x[0].startswith("ag-")]
left = [rrow(*x) for x in aware[:15]]
right = [rrow(*x) for x in aware[15:]] + ["\\multicolumn{5}{@{}l}{\\emph{reset-agnostic set (RQ5): always initial value 0}}"] + [rrow(*x) for x in agn]
while len(right) < len(left): right.append(" & & & & ")
rows = [a + " & " + b for a, b in zip(left, right)]
head = "rule & left side & right side & $D$ & check & rule & left side & right side & $D$ & check"
write("tab_rules.tex", tab("llllc@{\\hspace{24pt}}llllc", head, rows, star=True,
      caption="The rule library: 12 combinational rules, 11 register rules, and the seven register rules of the reset-agnostic set. "
              "$D$ is the register depth; check is the result of the $D{+}1$ checks of Lemma~\\ref{lem:rules}.",
      label="tab:rules", colsep="4.6pt"),
      "rule text parsed from seqegg/src/main.rs (rewrite! macros); D and verdict from results/full/rules_check.txt")
check("reset-aware rules", len(aware), 23); check("register rules", sum(1 for n, _, _ in aware if verdict[n][0] == 1), 11)
check("agnostic rules", len(agn), 7); check("invalid agnostic rules", sum(1 for n, _, _ in agn if verdict[n][1] != "VALID"), 3)
check("max D", max(d for d, _ in verdict.values()), 1)
check("invalid aware rules", sum(1 for n, _, _ in aware if verdict[n][1] != "VALID"), 0)

# ---------------------------------------------------------------- A3 baseline flows
flows = cfg["stage1"]["qor_flows"]
names = {"comb_dc2": "dc2", "comb_resyn2": "resyn2", "scorr": "scorr", "scorr_dretime": "scorr + min-register retiming",
         "vss_like": "VSS style", "mindelay_ret": "scorr + min-delay retiming", "iter3": "3 $\\times$ (scorr, dretime)"}
vq = qor[(qor.flow != "orig") & qor.verify.eq("EQ") & qor.map_area.notna()]
ceil = vq.groupby(KEY).map_area.min()
SEQ = ["scorr", "scorr_dretime", "vss_like", "mindelay_ret", "iter3"]
hasseq = vq[vq.flow.isin(SEQ)].set_index(KEY).index.unique()
rows = []
for f, script in flows.items():
    s = qor[qor.flow == f].set_index(KEY); okv = s[s.verify.eq("EQ")]
    neq = int(s.verify.eq("NEQ").sum()); und = len(s) - len(okv) - neq
    best = int((okv.map_area <= ceil.loc[okv.index] + 1e-9).sum())
    rows.append(f"{names[f]} & {tt(script)} & {len(okv)} & {neq} & {und} & {pct(gm(okv.map_area / o.loc[okv.index].map_area))} & "
                f"{pct(gm(okv.lat / o.loc[okv.index].lat))} & {pct(gm(okv.map_delay / o.loc[okv.index].map_delay))} & {best}")
write("tab_flows.tex", tab("l>{\\raggedright\\arraybackslash}p{6.6cm}rrrrrrr",
      "flow & ABC script (after \\texttt{strash}) & EQ & NEQ & undec. & area & reg. & delay & best", rows, star=True,
      caption="The seven ABC flows behind the ABC ceiling, on 120 instances. EQ, NEQ, undec.: results that \\texttt{dsec} or \\texttt{pdr} proves equivalent "
              "from reset, proves inequivalent, or does not decide within 600\\,s. Area, registers and delay: geometric means over the EQ results, relative to the input. "
              "Best: instances on which the flow attains the ceiling.",
      label="tab:flows", colsep="5pt"),
      "stage1_qor.csv (flow, verify, map_area, lat, map_delay) vs benchmarks.csv; scripts from config/full.json stage1.qor_flows; "
      "ceiling = min map_area over flows with verify == EQ per (circuit, init)")
check("flows", len(flows), 7); check("instances with a ceiling", len(ceil), 118); check("instances with verified sequential result", len(hasseq), 114)
mac("nCeil", len(ceil), "instances with at least one verified ABC flow (stage1_qor.csv, verify == EQ)")
mac("nMindelayNEQ", int(qor[qor.flow == "mindelay_ret"].verify.eq("NEQ").sum()), "stage1_qor.csv, flow mindelay_ret, verify == NEQ")
noseq = sorted(set(map(tuple, bench[KEY].values)) - set(hasseq))
check("instances without verified sequential result", len(noseq), 6)
mac("listNoSeq", ", ".join(f"{short(c)} ({'all-zero' if i == 'zero' else 'random'})" for c, i in noseq),
    "instances (circuit, init) with no sequential flow (scorr, scorr_dretime, vss_like, mindelay_ret, iter3) verified EQ in stage1_qor.csv")
noany = sorted(set(map(tuple, bench[KEY].values)) - set(ceil.index))
mac("listNoCeil", ", ".join(f"{short(c)} ({'all-zero' if i == 'zero' else 'random'})" for c, i in noany), "instances with no verified ABC flow at all")

# ---------------------------------------------------------------- B1 hazard per command
hc = cfg["stage3"]["hazard_commands"]
rows = []
tot = dict(n=0, neq=0)
allbad = haz[haz.verify.eq("NEQ")]
for c in list(hc) + ["chain1", "chain2", "chain4", "chain6"]:
    d = haz[haz.command == c]
    lab = tt(hc[c]) if c in hc else f"chain, $K={c[5:]}$"
    neq = d[d.verify.eq("NEQ")]; und = int(d.verify.isin(["TIMEOUT", "UNDECIDED"]).sum()); none = int(d.verify.isna().sum())
    fb = int((d.init_fallback > 0).sum()); nofb = int((neq.init_fallback == 0).sum())
    rows.append(f"{lab} & {len(d) - none} & {int(d.verify.eq('EQ').sum())} & {len(neq)} & {neq.circuit.nunique()} & {und} & {fb} & {nofb}")
    tot["n"] += len(d) - none; tot["neq"] += len(neq)
rows.append("\\midrule")
for f in cfg["stage3_yosys"]["flows"]:
    d = yos[yos.flow == f]; none = int(d.verify.isna().sum())
    rows.append(f"{tt(f)} & {len(d) - none} & {int(d.verify.eq('EQ').sum())} & {int(d.verify.eq('NEQ').sum())} & 0 & "
                f"{int(d.verify.isin(['TIMEOUT', 'UNDECIDED']).sum())} & {int((d.init_fallback > 0).sum())} & 0")
write("tab_hazard.tex", tab("lrrrrrrr", "command & res. & EQ & NEQ & circ. & und. & fb. & w/o", rows,
      caption="RQ1 per command on 540 instances. Res.: circuits written and checked by \\texttt{dsec} (300\\,s); EQ: proved equivalent from reset; NEQ and circ.: corrupted results and the circuits they occur on; und.: undecided; "
              "fb.: results after ABC's don't-care fallback; w/o: corrupted results without the fallback. Chains run $K$ rounds of "
              "\\texttt{retime -M 4; dc2; dretime; dc2; retime -M 1; dc2}. The last three rows are Yosys passes that call ABC.",
      label="tab:hazard", colsep="4pt"),
      "stage3_hazard.csv (command, verify, init_fallback, circuit) and stage3_yosys.csv (flow, verify, init_fallback); command strings from config/full.json stage3")
inst_bad = allbad.groupby(KEY).size()
check("corrupted results", len(allbad), 599); check("corrupted instances", len(inst_bad), 295); check("corrupted circuits", allbad.circuit.nunique(), 45)
check("corrupted all-zero instances", int((inst_bad.reset_index().init == "zero").sum()), 21)
check("retime -M 2 NEQ", int(haz[(haz.command == "retime_M2")].verify.eq("NEQ").sum()), 269)
check("retime -M 2 circuits", haz[(haz.command == "retime_M2") & haz.verify.eq("NEQ")].circuit.nunique(), 42)
check("retime default NEQ", int(haz[(haz.command == "retime")].verify.eq("NEQ").sum()), 132)
check("retime default circuits", haz[(haz.command == "retime") & haz.verify.eq("NEQ")].circuit.nunique(), 18)
check("chain NEQ", [int(haz[haz.command == f"chain{k}"].verify.eq("NEQ").sum()) for k in (1, 2, 4, 6)], [2, 9, 25, 29])
check("NEQ without fallback", int((allbad.init_fallback == 0).sum()), 0)
check("dretime NEQ", int(haz[haz.command.str.startswith("dretime")].verify.eq("NEQ").sum()), 0)
check("mode 6 NEQ", int(haz[haz.command == "retime_M6"].verify.eq("NEQ").sum()), 0)
check("Yosys NEQ", int(yos.verify.eq("NEQ").sum()), 0)
mac("nHazResults", num(tot["n"]), "checked results over all ABC commands and chains in stage3_hazard.csv")
mac("nYosysMismatch", int((yos.status == "INTERFACE_MISMATCH").sum() // 3), "instances per Yosys flow with status INTERFACE_MISMATCH (stage3_yosys.csv)")
iw = z[z.suite == "IWLS 2005"].circuit
check("IWLS circuits corrupted", int(allbad[allbad.circuit.isin(iw)].circuit.nunique()), 11)
# per suite
ps = []
for s_ in ("ISCAS89", "ITC99", "IWLS 2005"):
    cs = set(z[z.suite == s_].circuit); b = allbad[allbad.circuit.isin(cs)]
    ps.append(f"{s_}: {b.circuit.nunique()} of {len(cs)} circuits, {b.groupby(KEY).ngroups} of {9 * len(cs)} instances")
mac("hazPerSuite", "; ".join(ps), "stage3_hazard.csv, verify == NEQ grouped by suite")

# ---------------------------------------------------------------- B2 chains per K
def chain_rows(chains, verif, latcol, origlat, label):
    out = []; T = dict(n=0, eq=0, neq=0, und=0, dsec=0, pdr=0, dprove=0)
    for k in sorted(chains.k.unique()):
        c = chains[(chains.k == k) & (chains.status == "OK")].set_index(KEY)
        v = verif[verif.k == k]
        dec = v[v.status.isin(["EQ", "NEQ"])]
        st = v.groupby(KEY).status.agg(lambda s: "NEQ" if (s == "NEQ").any() else ("EQ" if (s == "EQ").any() else "UND"))
        assert len(st) == len(c), (label, k, len(st), len(c))
        per = {m: int(dec[dec.method == m].groupby(KEY).ngroups) for m in ("dsec", "pdr", "dprove")}
        ratio = gm(c[latcol] / origlat(c))
        e, n_, u = int((st == "EQ").sum()), int((st == "NEQ").sum()), int((st == "UND").sum())
        out.append(f"{label} & {k} & {len(c)} & {e} & {n_} & {u} & {per['dsec']} & {per['dprove']} & {per['pdr']} & {1 + ratio:.2f}$\\times$")
        if k >= 2:
            for a, b_ in zip(("n", "eq", "neq", "und", "dsec", "pdr", "dprove"), (len(c), e, n_, u, per["dsec"], per["pdr"], per["dprove"])): T[a] += b_
    c = chains[(chains.k >= 2) & (chains.status == "OK")].set_index(KEY)
    T["ratio"] = gm(c[latcol] / origlat(c)); T["med"] = float((c[latcol] / origlat(c)).median())
    out.append(f"{label} & $\\ge 2$ & {T['n']} & {T['eq']} & {T['neq']} & {T['und']} & {T['dsec']} & {T['dprove']} & {T['pdr']} & {1 + T['ratio']:.2f}$\\times$")
    return out, T
r1, T1 = chain_rows(ch, v1, "t_lat", lambda c: o.loc[c.index].lat, "interleaved")
r3, T3 = chain_rows(bc, v3, "lat", lambda c: c.o_lat, "register-bounded")
write("tab_chains.tex", tab("lrrrrrrrrr", "chain & $K$ & chains & EQ & NEQ & undec. & \\texttt{dsec} & \\texttt{dprove} & \\texttt{pdr} & reg.", r1 + ["\\midrule"] + r3, star=True,
      caption="RQ2 per number of rounds $K$ on 120 instances: chains that ABC completes, chains proved equivalent, proved inequivalent or decided by no engine within 600\\,s, "
              "chains decided by each engine, and registers relative to the input (geometric mean). Interleaved round: \\texttt{" + cfg["stage1"]["verif_round"].replace("strash; ", "") +
              "}; register-bounded round: \\texttt{" + cfg["stage3"]["bounded_round"].replace("strash; ", "") + "}. The paper reports $K\\ge 2$.",
      label="tab:chains", colsep="5pt"),
      "stage1_chains.csv (status == OK, t_lat) + stage1_verif.csv (status per method); stage3_bounded_chains.csv (lat, o_lat) + stage3_bounded_verif.csv; "
      "a chain is EQ / NEQ if any engine returns it, undecided otherwise; rounds from config/full.json (strash omitted in the caption)")
check("chains K>=2", T1["n"], 441); check("chains undecided", T1["und"], 33); check("chains NEQ", T1["neq"], 16)
check("dsec decides", T1["dsec"], 407); check("dprove decides", T1["dprove"], 407); check("pdr decides", T1["pdr"], 294)
check("bounded chains", T3["n"], 360); check("bounded undecided", T3["und"], 29)
check("7.5%", round(100 * T1["und"] / T1["n"], 1), 7.5); check("8.1%", round(100 * T3["und"] / T3["n"], 1), 8.1)
check("3.8x", round(1 + T1["ratio"], 1), 3.8); check("2.5%", round(100 * T3["ratio"], 1), 2.5)
und1 = v1[v1.k >= 2].groupby(KEY + ["k"]).status.agg(lambda s: not s.isin(["EQ", "NEQ"]).any()); und1 = und1[und1].reset_index()
dz = z.set_index("circuit").lat
check("designs of undecided chains", und1.circuit.nunique(), 7)
mac("listUndChains", ", ".join(f"{short(c)} ({n})" for c, n in und1.groupby("circuit").size().sort_index(key=lambda s: s.map(dz)).items()),
    "undecided interleaved chains (K >= 2) per circuit, stage1_verif.csv")
check("smallest design of undecided chains", int(dz[und1.circuit.unique()].min()), 534); check("largest", int(dz[und1.circuit.unique()].max()), 10544)
und3 = v3[v3.k >= 2].groupby(KEY + ["k"]).status.agg(lambda s: not s.isin(["EQ", "NEQ"]).any()); und3 = und3[und3].reset_index()
mac("listUndBounded", ", ".join(f"{short(c)} ({n})" for c, n in und3.groupby("circuit").size().sort_index(key=lambda s: s.map(dz)).items()),
    "undecided register-bounded chains (K >= 2) per circuit, stage3_bounded_verif.csv")
fail = ch[(ch.k >= 2) & (ch.status != "OK")]
check("chains not completed", len(fail), 39)
mac("listChainFail", ", ".join(f"{short(c)} ({n})" for c, n in fail.groupby("circuit").size().sort_index(key=lambda s: s.map(dz)).items()),
    "interleaved chains with status CHAIN_FAIL (K >= 2) per circuit, stage1_chains.csv")

# ---------------------------------------------------------------- recheck
rr_ = pd.read_csv(os.path.join(RC, "recheck_runs.csv")); it = pd.read_csv(os.path.join(RC, "recheck_items.csv")); ld = pd.read_csv(os.path.join(RC, "load.csv"))
rows = []
for cat, lab, total in (("chains", "interleaved chains", T1["n"]), ("bounded", "bounded chains", T3["n"]), ("outputs", "\\sysname{} results", 1295)):
    d = rr_[rr_.category == cat]; n_items = int((it.category == cat).sum())
    decided = d[d.status.isin(["EQ", "NEQ"])].idx.nunique()
    rows.append(f"{lab} & {total} & {n_items} & {len(d)} & {int((d.status == 'TIMEOUT').sum())} & {int((d.status == 'UNDECIDED').sum())} & {decided}")
write("tab_recheck.tex", tab("lrrrrrr", "category & total & items & runs & timeout & undec. & decided", rows,
      caption="Rerun of all SEC-undecided items with \\texttt{dsec}, \\texttt{pdr} and \\texttt{dprove} (600\\,s each) at 50 concurrent jobs on two EPYC~7282 CPUs. Items: undecided in the paper; runs: three engines per item, ending in a timeout or without a verdict.",
      label="tab:recheck", colsep="3pt"),
      "results/recheck/recheck_items.csv and recheck_runs.csv (category, status); totals from the tables above")
check("recheck items", len(it), 104); check("recheck runs", len(rr_), 312); check("recheck decided", int(rr_.status.isin(["EQ", "NEQ"]).sum()), 0)
cr = rr_[rr_.time > 10].cpu_ratio.astype(float)
mac("recheckCpuMin", f"{cr.min():.3f}", "min CPU time / wall time over rerun SEC runs longer than 10 s (recheck_runs.csv, cpu_ratio)")
mac("recheckLoadMax", f"{ld.load1.max():.1f}", "max 1-min load average during the rerun (load.csv)")
mac("recheckLoadMed", f"{ld.load1.median():.1f}", "median 1-min load average during the rerun (load.csv)")

# ---------------------------------------------------------------- C1 configurations
def cfgrow(lab, rs, note=""):
    s = eg[(eg.ruleset == rs) & eg.dc2_map_area.notna()].set_index(KEY)
    k = s.index.intersection(hasseq)
    acc = int((s.cert_verdict == "ACCEPT").sum())
    r = dict(n=len(s), acc=acc, area=gm(s.dc2_map_area / o.loc[s.index].map_area), reg=gm(s.dc2_lat / o.loc[s.index].lat),
             delay=gm(s.dc2_map_delay / o.loc[s.index].map_delay), lib=gm(s.dc2_lib_area / o.loc[s.index].lib_area),
             nceil=len(k), ceil=gm(s.loc[k].dc2_map_area / ceil.loc[k]), below=int((s.loc[k].dc2_map_area < ceil.loc[k] - 1e-9).sum()),
             t=float(s.total_time.median()))
    cert = str(acc) if acc else "n/a"
    return (f"{lab} & {r['n']} & {cert} & {pct(r['area'])} & {pct(r['reg'])} & {pct(r['delay'])} & {pct(r['lib'])} & "
            f"{pct(r['ceil'])} & {r['below']}/{r['nceil']} & {sec(r['t'])}"), r
CONF = [("\\sysname{} (three rounds, all rules, inductive merges, \\texttt{dc2})", "comb+retime+ind"),
        ("one round", "abl:1 round"),
        ("no \\texttt{dc2} between rounds", "abl:no dc2 between rounds"),
        ("no retiming rules", "abl:no retiming rules"),
        ("no saturation (inductive merges and \\texttt{dc2} only)", "abl:ind+dc2, no saturation"),
        ("no inductive merges, combinational rules, one round", "comb"),
        ("no inductive merges, all rules, one round", "comb+retime"),
        ("\\quad the same without history recording", "ovh:no history"),
        ("\\quad the same, started from the result of 3 $\\times$ (scorr, dretime)", "comb+retime@abc")]
rows, RES = [], {}
for lab, rs in CONF:
    r_, RES[rs] = cfgrow(lab, rs); rows.append(r_)
write("tab_configs.tex", tab("lrrrrrrrrr", "configuration & runs & cert. & area & reg. & delay & NanGate & vs.\\ ceiling & below & time (s)", rows, star=True,
      caption="RQ3 configurations on 120 instances, without a clock-period bound. Area, registers, delay (generic library) and NanGate~45\\,nm area are geometric means relative to the input; "
              "vs.\\ ceiling and below: mapped area against the ABC ceiling on the instances with a verified ABC sequential result; cert.: runs with an accepted certificate; time: median wall time of a run. "
              "The last row starts from the result of the flow 3 $\\times$ (scorr, dretime) on the 112 instances where it is verified.",
      label="tab:configs", colsep="5pt"),
      "stage2_egraph.csv per ruleset label (dc2_map_area, dc2_lat, dc2_map_delay, dc2_lib_area, cert_verdict, total_time) vs benchmarks.csv; ceiling from stage1_qor.csv")
m = RES["comb+retime+ind"]
check("area", round(100 * m["area"], 1), -36.3); check("registers", round(100 * m["reg"], 1), -22.4); check("delay", round(100 * m["delay"], 1), -19.5)
check("vs ceiling", round(100 * m["ceil"], 1), 0.2); check("below ceiling", m["below"], 42); check("ceiling n", m["nceil"], 114)
check("comb+retime vs ceiling", round(100 * RES["comb+retime"]["ceil"], 1), 29.4)
check("no saturation vs ceiling", round(100 * RES["abl:ind+dc2, no saturation"]["ceil"], 1), 0.7)
check("one round vs ceiling", round(100 * RES["abl:1 round"]["ceil"], 1), 3.0)
check("median run time", round(m["t"]), 762)
ov = eg[eg.ruleset == "comb+retime"].set_index(KEY).eg_saturation_time / eg[eg.ruleset == "ovh:no history"].set_index(KEY).eg_saturation_time
check("history overhead", round(float(np.exp(np.log(ov).mean())), 2), 1.30)
mac("histOverhead", f"{float(np.exp(np.log(ov).mean())):.2f}", "geometric mean over 120 instances of eg_saturation_time, ruleset comb+retime / ovh:no history")
# seeds
sd = {}
for rs in ("comb+retime+ind", "seed:2", "seed:3"):
    sd[rs] = eg[(eg.ruleset == rs)].set_index(KEY).dc2_map_area
k = sd["seed:2"].index
A = pd.concat([sd[r_].loc[k] for r_ in sd], axis=1); spread = (A.max(axis=1) / A.min(axis=1) - 1)
check("seed instances", len(k), 20); check("seed spread", round(100 * float(spread.median()), 2), 1.35)
mac("seedSpreadMed", pct(float(spread.median()), 2, False), "median over 20 instances of max/min - 1 of dc2_map_area across rulesets comb+retime+ind, seed:2, seed:3")
mac("seedSpreadMax", pct(float(spread.max()), 1, False), "max of the same spread")
mac("seedCircuits", ", ".join(short(c) for c in cfg["stage2"]["ablations"][4]["circuits"]), "config/full.json, ablation seed:2, circuits")
# six instances without verified sequential ABC result
s6 = eg[(eg.ruleset == "comb+retime+ind")].set_index(KEY).loc[noseq]
check("six certified", int((s6.cert_verdict == "ACCEPT").sum()), 6)
und6 = int((~s6[["sec_dsec", "sec_pdr", "sec_dprove"]].isin(["EQ", "NEQ"]).any(axis=1)).sum()); check("six: undecided by SEC", und6, 4)

# ---------------------------------------------------------------- C2 period bounds
md = qor[(qor.flow == "mindelay_ret") & qor.verify.eq("EQ")].set_index(KEY)
rows, PER = [], {}
for f, P in ((1.0, "P1"), (0.85, "P0.85"), (0.7, "P0.7")):
    for lab, base in (("all rules", "comb+retime+ind"), ("no retiming rules", "abl:no retiming rules")):
        a = eg[eg.ruleset == f"{base}|{P}"]
        if len(a) == 0: continue
        p = a[a.dc2_map_area.notna()].set_index(KEY); k = p.index.intersection(md.index)
        inf, unk = int((a.ex_status == "INFEASIBLE").sum()), int((a.ex_status == "UNKNOWN").sum())
        g = lambda src, col, ref: gm(src.loc[k][col] / o.loc[k][ref])
        d = dict(met=len(p), inf=inf, unk=unk, pair=len(k), od=g(p, "dc2_map_delay", "map_delay"), oa=g(p, "dc2_map_area", "map_area"),
                 ad=g(md, "map_delay", "map_delay"), aa=g(md, "map_area", "map_area"), old=g(p, "dc2_lib_delay", "lib_delay"), ola=g(p, "dc2_lib_area", "lib_area"),
                 ald=g(md, "lib_delay", "lib_delay"), ala=g(md, "lib_area", "lib_area"),
                 faster=int((p.loc[k].dc2_map_delay < md.loc[k].map_delay - 1e-9).sum()), smaller=int((p.loc[k].dc2_map_area < md.loc[k].map_area - 1e-9).sum()))
        PER[(f, lab)] = d
        rows.append(f"${f:g}\\times$ & {lab} & {d['met']} & {inf} & {unk} & {d['pair']} & {pct(d['od'])} / {pct(d['oa'])} & {pct(d['ad'])} / {pct(d['aa'])} & "
                    f"{d['faster']} / {d['smaller']} & {pct(d['old'])} / {pct(d['ola'])} & {pct(d['ald'])} / {pct(d['ala'])}")
write("tab_period.tex", tab("llrrrrccccc", "bound & rules & met & infeas. & unkn. & paired & \\sysname{}: delay / area & ABC: delay / area & faster / smaller & \\sysname{}, NanGate & ABC, NanGate", rows, star=True,
      caption="Clock-period bounds $T=\\lfloor\\varphi L\\rfloor$ of the last round, with $L$ the AND depth of the input of this round and $\\varphi$ in the first column, 120 instances. Met: extraction returns a circuit within the bound; infeas.: CP-SAT proves that the e-graph "
              "contains none; unknown: neither within the time limit. Paired: instances that meet the bound and have ABC's min-delay retiming flow verified; reductions are geometric means "
              "on these, relative to the input, with the generic library and with NanGate~45\\,nm; faster / smaller counts the paired instances on which \\sysname{} is strictly better.",
      label="tab:period", colsep="2pt"),
      "stage2_egraph.csv, rulesets comb+retime+ind|P* and abl:no retiming rules|P* (ex_status, dc2_map_delay, dc2_map_area, dc2_lib_*) vs stage1_qor.csv flow mindelay_ret with verify == EQ")
d = PER[(0.7, "all rules")]
check("0.7x met", d["met"], 44); check("0.7x infeasible", d["inf"], 71); check("0.7x paired", d["pair"], 41)
check("0.7x ours delay", round(100 * d["od"], 1), -29.3); check("0.7x ours area", round(100 * d["oa"], 1), -35.0)
check("0.7x ABC delay", round(100 * d["ad"], 1), -27.8); check("0.7x ABC area", round(100 * d["aa"], 1), -31.5)
check("0.7x faster", d["faster"], 22); check("0.7x smaller", d["smaller"], 27)
check("NanGate ours", [round(100 * d["old"], 1), round(100 * d["ola"], 1)], [-28.0, -15.5]); check("NanGate ABC", [round(100 * d["ald"], 1), round(100 * d["ala"], 1)], [-22.3, -8.1])
d1 = PER[(1.0, "all rules")]; check("1x ABC delay", round(100 * d1["ad"], 1), -24.3); check("1x ours delay", round(100 * d1["od"], 1), -19.6); check("1x paired", d1["pair"], 108)
check("0.7x met without retiming rules", PER[(0.7, "no retiming rules")]["met"], 14); check("0.85x met", PER[(0.85, "all rules")]["met"], 69)
for f_ in (0.85, 1.0):   # RQ3: "at 0.85x and 1x, ABC is faster ... and SeqCert smaller"
    check(f"{f_:g}x: ABC faster, SeqCert smaller (geometric means)", PER[(f_, "all rules")]["ad"] < PER[(f_, "all rules")]["od"] and PER[(f_, "all rules")]["oa"] < PER[(f_, "all rules")]["aa"], True)
check("0.85x met without", PER[(0.85, "no retiming rules")]["met"], 56); check("0.85 paired", PER[(0.85, "all rules")]["pair"], 65)
# the bound as it was run (scripts/stage2.py): only the extraction of the last round, T = max(1, floor(phi * L)) with L = AND depth
# of the circuit entering that round (column orig_depth); L_C = AND depth of the input circuit of the run (benchmarks.csv, lev)
import math
from fractions import Fraction
BND = {}
for f, P in ((1.0, "P1"), (0.85, "P0.85"), (0.7, "P0.7")):
    a_ = eg[eg.ruleset == f"comb+retime+ind|{P}"].set_index(KEY)
    LC, Lr, used = o.loc[a_.index].lev.astype(int), a_.orig_depth.astype(int), a_.period.astype(int)
    fl = lambda x: math.floor(Fraction(str(f)) * int(x))
    assert (used == [max(1, fl(x)) for x in Lr]).all(), "bound used is not max(1, floor(phi * depth of the last round's input))"
    stated = pd.Series([fl(x) for x in LC], index=a_.index)
    p_ = a_[a_.dc2_map_area.notna()]
    assert (p_.out_depth <= p_.period).all()
    rat = Lr / LC
    BND[f] = dict(n=len(a_), eq=int((used == stated).sum()), strict=int((used < stated).sum()), loose=int((used > stated).sum()),
                  ratio=float(np.exp(np.log(rat).mean())), rmin=float(rat.min()), rmax=float(rat.max()), met=len(p_),
                  ext_in=int((p_.out_depth <= stated.loc[p_.index]).sum()), fin_in=int((p_.dc2_lev <= stated.loc[p_.index]).sum()),
                  fin_below=int((p_.dc2_lev < LC.loc[p_.index]).sum()),
                  ext_gm=float(np.exp(np.log(p_.out_depth / LC.loc[p_.index]).mean())), fin_gm=float(np.exp(np.log(p_.dc2_lev / LC.loc[p_.index]).mean())))
b7, b85, b1 = BND[0.7], BND[0.85], BND[1.0]
src_b = "stage2_egraph.csv, ruleset comb+retime+ind|P0.7 (period = bound used, orig_depth = AND depth of the last round's input, out_depth = AND depth of the extraction, dc2_lev = AND depth after the final dc2) and benchmarks.csv (lev = AND depth L_C of the input circuit)"
check("0.7x: bound used = max(1, floor(0.7 L)) on all runs", b7["n"], 120); check("0.7x extractions within the bound used", b7["met"], 44)
mac("bndRatio", f"{b7['ratio']:.2f}", "geometric mean over 120 instances of orig_depth / lev; " + src_b)
mac("bndRatioMin", f"{b7['rmin']:.2f}", "minimum of the same ratio"); mac("bndRatioMax", f"{b7['rmax']:.2f}", "maximum of the same ratio")
mac("bndEq", b7["eq"], "instances with period == floor(0.7 lev); " + src_b); mac("bndStrict", b7["strict"], "instances with period < floor(0.7 lev)"); mac("bndLoose", b7["loose"], "instances with period > floor(0.7 lev)")
mac("bndExtIn", b7["ext_in"], "of the 44 results: out_depth <= floor(0.7 lev)"); mac("bndFinIn", b7["fin_in"], "of the 44 results: dc2_lev <= floor(0.7 lev)")
mac("bndFinBelow", b7["fin_below"], "of the 44 results: dc2_lev < lev")
mac("bndExtGm", f"{b7['ext_gm']:.2f}", "geometric mean over the 44 results of out_depth / lev"); mac("bndFinGm", f"{b7['fin_gm']:.2f}", "geometric mean over the 44 results of dc2_lev / lev")
mac("bndExtInB", b85["ext_in"], "ruleset comb+retime+ind|P0.85, of the 69 results: out_depth <= floor(0.85 lev)"); mac("bndFinInB", b85["fin_in"], "same, dc2_lev <= floor(0.85 lev)")
mac("bndExtInC", b1["ext_in"], "ruleset comb+retime+ind|P1, of the 120 results: out_depth <= lev"); mac("bndFinInC", b1["fin_in"], "same, dc2_lev <= lev")
w = eg[(eg.ruleset == "comb+retime+ind|P0.7") & eg.dc2_map_area.notna()].set_index(KEY); wo = eg[(eg.ruleset == "abl:no retiming rules|P0.7") & eg.dc2_map_area.notna()].set_index(KEY)
kk = w.index.intersection(wo.index); check("0.7x common", len(kk), 12)
check("0.7x common delay with", round(100 * gm(w.loc[kk].dc2_map_delay / o.loc[kk].map_delay), 1), -32.5)
check("0.7x common delay without", round(100 * gm(wo.loc[kk].dc2_map_delay / o.loc[kk].map_delay), 1), -22.1)
check("no retiming rules vs ceiling", round(100 * RES["abl:no retiming rules"]["ceil"], 1), 0.0)

# ---------------------------------------------------------------- C3 register cost
ws = pd.read_csv(os.path.join(RW, "wsens_table.csv"))
rows = []
for _, r in ws.iterrows():
    lab = "3 (paper run)" if "paper" in str(r.w_reg) else f"{float(r.w_reg):g}"
    rows.append(f"{lab} & {int(r.cert_accept)} & {pct(r.vs_input_area)} & {pct(r.vs_input_regs)} & {pct(r.vs_input_delay)} & {pct(r.vs_ceiling)} & {int(r.below_ceiling)} & "
                f"{int(r.p07_met)} & {pct(r.p07_ours_delay)} / {pct(r.p07_ours_area)}")
pr = ws[ws.w_reg.astype(str).str.contains("paper")].iloc[0]
check("register-cost table, paper-run row = RQ3 area", round(100 * pr.vs_input_area, 1), -36.3)
check("register-cost table, paper-run row = RQ3 registers", round(100 * pr.vs_input_regs, 1), -22.4)
check("register-cost table, paper-run row = RQ3 delay", round(100 * pr.vs_input_delay, 1), -19.5)
write("tab_wreg.tex", tab("lrrrrrrrc", "$w_{\\mathrm{reg}}$ & cert. & area & reg. & delay & vs.\\ ceiling & below & $0.7\\times$ met & $0.7\\times$: delay / area", rows, star=True,
      caption="Register cost $w_{\\mathrm{reg}}$: 4.25 and 5.67 are the NanGate~45\\,nm area ratios of a flip-flop to an AND2 and to a NAND2 gate. Columns as in \\cref{tab:configs}; "
              "the last column is the $0.7\\times$ result on the " + str(int(ws.p07_paired.iloc[0])) + " paired instances that meet the bound for every cost, where ABC's min-delay retiming reaches "
              + pct(ws.p07_abc_delay.iloc[0]) + " / " + pct(ws.p07_abc_area.iloc[0]) + ". The first four rows are a separate run of all costs on one server.",
      label="tab:wreg", colsep="6pt"),
      "results/wsens/wsens_table.csv (all columns as written by wsens_summary.py); cost ratios from scripts/make_wsens_config.py (4.522/1.064, 4.522/0.798)")
check("wreg max |vs ceiling|", round(100 * float(ws.vs_ceiling.abs().max()), 1), 0.3)
assert (ws.p07_ours_delay < ws.p07_abc_delay).all() and (ws.p07_ours_area < ws.p07_abc_area).all(); CHK.append("ASSERT ok  0.7x gains over ABC persist for every register cost")

# ---------------------------------------------------------------- C4 run time of the main configuration
M = eg[eg.ruleset == "comb+retime+ind"]
def q3(x):
    x = pd.to_numeric(x, errors="coerce").dropna(); return f"{sec(x.median())} & {sec(x.quantile(.9))} & {sec(x.max())}"
rows = [f"inductive invariant, round 1 & {q3(M.r0_ind_time)}", f"inductive invariant, round 2 & {q3(M.r1_ind_time)}", f"inductive invariant, round 3 & {q3(M.ind_time)}",
        f"saturation, round 3 & {q3(M.eg_saturation_time)}", f"extraction (CP-SAT), round 3 & {q3(M.ex_solve_time)}",
        f"certificate emission, round 3 & {q3(M.cert_emit_time)}", f"certificate checking, all rounds & {q3(M.cert_check_time)}",
        f"whole run (three rounds) & {q3(M.total_time)}"]
write("tab_time.tex", tab("lrrr", "step & median & 90th pct. & max", rows,
      caption="Wall time in seconds of the main configuration on 120 instances. Saturation, extraction and emission are recorded for the last round, the invariant for every round, checking for all rounds together.",
      label="tab:time", colsep="4pt"),
      "stage2_egraph.csv, ruleset comb+retime+ind: r0_ind_time, r1_ind_time, ind_time, eg_saturation_time, ex_solve_time, cert_emit_time, cert_check_time (sum over rounds), total_time")
stop = M.eg_stop_reason.str.extract(r"Some\((\w+)")[0].value_counts()
check("node limit", int(stop.get("NodeLimit", 0)), 19); check("iteration limit", int(stop.get("IterationLimit", 0)), 101)
check("extraction FEASIBLE", int((M.ex_status == "FEASIBLE").sum()), 70)
mac("nExOptimal", int((M.ex_status == "OPTIMAL").sum()), "main configuration, last round, ex_status == OPTIMAL")
allc = eg[(eg.ruleset != "comb+retime_agnostic") & eg.cert_verdict.notna() & (eg.ruleset != "ovh:no history")]
check("saturation max", round(float(allc.eg_saturation_time.max()), 1), 4.3); check("saturation below 5 s on all certified runs", bool(allc.eg_saturation_time.max() < 5), True)
it1 = M[(M.eg_iterations <= 1) & M.eg_stop_reason.str.contains("NodeLimit")]
mac("listOneIter", ", ".join(sorted({short(c) for c in it1.circuit})), "main configuration, circuits whose last-round saturation stops at the node limit with eg_iterations <= 1")
ind = pd.concat([M.r0_ind_status, M.r1_ind_status, M.ind_status])
check("induction rounds", len(ind), 360)
mac("nIndLatch", int((ind == "OK_LATCH").sum()), "main configuration, rounds with *_ind_status == OK_LATCH (register-level fallback)")
mac("nIndTimeout", int((ind == "TIMEOUT").sum()), "main configuration, rounds with *_ind_status == TIMEOUT (no inductive merges)")

# ---------------------------------------------------------------- D certificates
C = allc.copy(); C["size"] = [o.loc[(c, i), "lat"] + o.loc[(c, i), "and"] for c, i in zip(C.circuit, C.init)]
def best(r):
    ts = [r[f"sec_{m_}_time"] for m_ in ("dsec", "pdr", "dprove") if r[f"sec_{m_}"] in ("EQ", "NEQ")]
    return min(ts) if ts else np.nan
C["sec_best"] = C.apply(best, axis=1); C["und"] = C.sec_best.isna()
check("certified results", len(C), 1295); check("accepted", int((C.cert_verdict == "ACCEPT").sum()), 1295); check("undecided results", int(C.und.sum()), 42)
check("undecided circuits", C[C.und].circuit.nunique(), 8); check("check median", round(float(C.cert_check_time.median()), 1), 1.3)
check("check p90", round(float(C.cert_check_time.quantile(.9)), 1), 7.7); check("checks > 600 s", int((C.cert_check_time > 600).sum()), 16)
check("circuits > 600 s", sorted(short(c) for c in C[C.cert_check_time > 600].circuit.unique()), ["b19", "ethernet"])
check("fastest SEC median", round(float(C.sec_best.median()), 2), 0.15); check("undecided check median", round(float(C[C.und].cert_check_time.median()), 1), 4.9)
check("steps median", int(round(C.cert_steps.median(), -3)), 30000); check("size median MB", round(float(C.cert_bytes.median()) / 1e6, 1), 2.8)
sl = np.polyfit(np.log10(C["size"]), np.log10(C.cert_bytes), 1)[0]; check("log-log slope", round(float(sl), 2), 0.26)
check("NEQ among certified", int(C.verify.astype(str).str.startswith("NEQ").sum()), 0)
G = [("all results", C), ("\\quad decided by SEC", C[~C.und]), ("\\quad undecided by SEC", C[C.und]), ("\\quad main configuration", C[C.ruleset == "comb+retime+ind"])]
rows = []
for lab, d in G:
    x = d.cert_check_time
    rows.append(f"{lab} & {len(d)} & {sec(x.median())} & {sec(x.quantile(.9))} & {sec(x.max())} & {int((x > 600).sum())} & {num(d.cert_steps.median())} & {d.cert_bytes.median() / 1e6:.1f} & {d.cert_bytes.max() / 1e6:.1f}")
x = comb.check_time
rows.append("\\midrule")
rows.append(f"\\texttt{{dc2}} certificates, first run & {len(comb)} & {sec(comb.time.median())} & {sec(comb.time.quantile(.9))} & {sec(comb.time.max())} & {int((comb.time > 600).sum())} & n/a & n/a & n/a")
# which dc2 certificates belong to reported results
# results whose final step was redone from the checker's circuit (scripts/final_redo.py): their rounds
# are those of the run in rounds_path, their final dc2 certificate is the one of the redo
C["redo"] = C.final_step.astype(str).eq("dc2 from checker circuit")
C["rpath"] = np.where(C.redo, C.rounds_path.astype(str), C.path.astype(str))
C["wd"] = C.rpath.str.extract(r"work/([a-z]+)")[0]
fin = lambda p: re.sub(r"\.aig$", ".comb.json", p.split("/")[-1])
F = C[C.wd == "full"].copy(); F["fin"] = F.rpath.map(fin); cidx = comb.set_index("certificate")
assert F.fin.isin(cidx.index).all()
redone_fin = set(F[F.redo].fin)
T3r = F[(F["rounds"] == 3) & (F.ruleset != "abl:no dc2 between rounds")]
inter = [re.sub(r"\.aig$", f".{r}.comb.json", p.split("/")[-1]) for p in T3r.rpath for r in ("r0", "r1")]
assert all(i in cidx.index for i in inter)
used = set(F[~F.redo].fin) | set(inter)
restc = comb[~comb.certificate.isin(used)]
lab = restc.certificate.str.extract(r"^(.+?)__(?:zero|rand)__(.*?)(?:\.r\d)?\.comb\.json$")
BIG = ["iscas99-b17", "iscas99-b18", "iscas99-b19", "iwls05-ac97_ctrl", "iwls05-ethernet", "iwls05-mem_ctrl", "iwls05-pci", "iwls05-tv80", "iwls05-wb_conmax"]
isred = restc.certificate.isin(redone_fin)
n_agn = int((lab[1] == "comb+retime_agnostic").sum()); n_big = int((lab[0].isin(BIG) & (lab[1] != "comb+retime_agnostic")).sum())
n_red = int(isred.sum()); n_fail = len(restc) - n_agn - n_big - n_red
check("final dc2 step certified", int((C.dc2_certified == "ACCEPT").sum()), 1295)
mac("nResFirst", num(len(F)), "certified results whose files are in work/full (path column of stage2_egraph.csv)")
mac("nResRerun", len(C) - len(F), "certified results from the second run (work/big, work/pabl)")
mac("nCombOnResults", num(len(used)), "rechecked dc2 certificates (recheck_comb.csv) that are a final or between-round step of one of these results (file names matched)")
mac("nCombOther", len(restc), "rechecked dc2 certificates not on the chain of a reported result")
mac("nCombAgn", n_agn, "of these: reset-agnostic runs"); mac("nCombSuperseded", n_big, "of these: first runs of the nine designs of the second run, later rerun (config/big.json)")
mac("nCombRedone", n_red, "of these: final dc2 steps of first-run results whose final step was redone from the checker's circuit")
mac("nResRedo", int(C.redo.sum()), "certified results whose final step was redone from the checker's circuit (final_step column)")
mac("nResRedoFirst", int(F.redo.sum()), "of these: results whose rounds ran in the first run")
mac("nCombFailedBound", n_fail, "of these: between-round steps of runs whose last round did not meet the clock-period bound")
# link certificates (scripts/link_cert.py) and the redo of the last step (scripts/final_redo.py)
LK = pd.read_csv(os.path.join(PKG, "results", "link", "full_link_cert.csv"))
LK = LK.set_index(["circuit", "init", "ruleset"])
Ck = C.set_index(["circuit", "init", "ruleset"])
lk = LK.loc[Ck.index]
linked = (lk.status == "OK") & (lk.final_identical.astype(str) == "True")
assert ((~linked) == Ck.redo.values).all(), "every certified result is either linked or redone"
assert (Ck[Ck.redo].dc2_certified == "ACCEPT").all()
lv = lk[linked].level
mac("nLinked", num(int(linked.sum())), "certified results whose last cleanup is proved by link certificates (results/link/full_link_cert.csv, status OK, final circuit identical)")
mac("nLinkRules", num(int((lv == "rules").sum())), "of these: found with rules only (level rules)")
mac("nLinkInv", int(lv.isin(["registers", "signals"]).sum()), "of these: with an inductive invariant (level registers or signals)")
mac("nLinkNormal", int((lv == "normal form").sum()), "of these: through a common reduced circuit (level normal form)")
check("linked + redone", int(linked.sum()) + int(Ck.redo.sum()), 1295)
WS = pd.read_csv(os.path.join(RW, "stage2_egraph.csv"), low_memory=False)
WL = pd.read_csv(os.path.join(PKG, "results", "link", "wsens_link_cert.csv")).rename(columns={"status": "link"})
wa = WS[WS.cert_verdict == "ACCEPT"].merge(WL[["circuit", "init", "ruleset", "link"]], on=["circuit", "init", "ruleset"], how="left")
wopen = wa[wa.link != "OK"]
assert (wopen.cert_same_as_output == "EQ").all(), "unlinked register-cost results: dsec must confirm the cleanup"
mac("nWsAcc", len(wa), "register-cost run (results/wsens): accepted result certificates")
mac("nWsLinked", int((wa.link == "OK").sum()), "of these: last cleanup proved by link certificates (results/link/wsens_link_cert.csv)")
mac("nWsOpen", len(wopen), "the others; for all of them cert_same_as_output == EQ (dsec)")
mac("listWsOpen", " and ".join(sorted({short(c) for c in wopen.circuit})), "their circuits")
old = pd.read_csv(os.path.join(R, "stage2_egraph.csv.run2"), low_memory=False).set_index(["circuit", "init", "ruleset"])
kb = ("iscas99-b19", "zero", "comb+retime+ind")
mac("redoBnineteenOld", num(int(old.loc[kb, "dc2_lat"])), "b19, all-zero reset state, main configuration: registers of the result before the redo (stage2_egraph.csv.run2)")
mac("redoBnineteenNew", num(int(Ck.loc[kb, "dc2_lat"])), "the same after the redo (stage2_egraph.csv)")
rd_ = Ck[Ck.redo]; od_ = old.loc[rd_.index]
check("redo: reference verdicts unchanged", bool((rd_.verify.astype(str).values == od_.verify.astype(str).values).all()), True)
check("redo: SEC outcomes unchanged", bool(all((rd_[c].astype(str).values == od_[c].astype(str).values).all() for c in ("sec_dsec", "sec_pdr", "sec_dprove"))), True)
slow = comb[comb.time > 600]; sl_lab = slow.certificate.str.extract(r"^(.+?)__")[0]
mac("nCombSlow", len(slow), "rechecked dc2 certificates with time > 600 s"); mac("listCombSlow", ", ".join(sorted(short(c) for c in sl_lab.unique())), "their circuits")
assert not slow.certificate.isin(used).any(); CHK.append("ASSERT ok  no dc2 certificate above 600 s lies on the chain of a first-run result")
F["tot"] = F.cert_check_time + np.where(F.redo, pd.to_numeric(F.final_dc2_check_time, errors="coerce"), F.fin.map(cidx.check_time))
assert F.tot.notna().all()
mac("firstTotMed", sec(float(F.tot.median())), "first-run results: median of cert_check_time + check_time of the final dc2 certificate")
mac("firstTotNinety", sec(float(F.tot.quantile(.9))), "the same, 90th percentile"); mac("firstTotMax", sec(float(F.tot.max())), "the same, maximum")
mac("firstMed", sec(float(F.cert_check_time.median())), "first-run results: median cert_check_time")
write("tab_certs.tex", tab("lrrrrrrrr", "certificates & count & median & 90th pct. & max & $>600$\\,s & steps & MB & max MB", rows, star=True,
      caption="RQ4: certificate checking time in seconds (totals over the rounds of a run), and median number of steps and size of the certificates. All are accepted.",
      label="tab:certs", colsep="6pt"),
      "stage2_egraph.csv, all rows with a certificate except rulesets comb+retime_agnostic and ovh:no history (cert_check_time, cert_steps, cert_bytes, sec_*); "
      "recheck_comb.csv (time = wall time of the checker process per dc2 certificate)")
check("dc2 certificates", len(comb), 2781); check("dc2 accepted", int((comb.verdict == "ACCEPT").sum()), 2781); check("dc2 median", round(float(comb.time.median()), 2), 0.16)
mac("listUndResults", ", ".join(f"{short(c)} ({n})" for c, n in C[C.und].groupby("circuit").size().sort_index(key=lambda s: s.map(dz)).items()),
    "SEC-undecided certified results per circuit (no engine among sec_dsec, sec_pdr, sec_dprove returns EQ or NEQ)")
mac("nUndMain", int(C[(C.ruleset == "comb+retime+ind") & C.und].shape[0]), "SEC-undecided results of the main configuration")
mac("maxCheck", num(round(C.cert_check_time.max())), "max cert_check_time over the 1295 certified results")
mac("minCheckSlow", num(round(C[C.cert_check_time > 600].cert_check_time.min())), "min cert_check_time among the 16 checks above 600 s")
mac("fracFaster", pct(float((C.cert_check_time < C.sec_best).mean()), 1, False), "share of the 1295 results whose check is faster than the fastest SEC verdict")
for m_ in ("dsec", "pdr", "dprove"):
    mac("nSec" + m_.capitalize(), num(int(C["sec_" + m_].isin(["EQ", "NEQ"]).sum())), f"certified results decided by {m_} within 600 s")
check("configurations sum", sorted(C.groupby("ruleset").size().items())[0][1] > 0, True)
mac("certConfigCounts", "; ".join(f"{k_}: {v_}" for k_, v_ in C.groupby("ruleset").size().items()).replace("|P", " at ").replace("_", "\\_"), "certified results per configuration label")
# DRAT
check("DRAT certificates", len(drat), 30); check("DRAT accepted", int((drat.drat_verdict == "ACCEPT").sum()), 30); check("UNSAT answers verified", int(drat.drat_drat_verified.sum()), 23)
check("DRAT all queries verified", int(drat.drat_queries.sum()), int(drat.drat_drat_verified.sum()))
mac("dratOut", int(drat.certificate.str.endswith(".cert.json").sum()), "stage4_drat.csv, certificates of e-graph rounds (.cert.json)")
mac("dratComb", int(drat.certificate.str.endswith(".comb.json").sum()), "stage4_drat.csv, dc2 certificates (.comb.json)")
mac("dratMaxTime", num(round(drat.drat_time.max())), "stage4_drat.csv, max drat_time")
msup = pd.Series(mut.certificate.unique()); msup = msup[msup.str.extract(r"^(.+?)__")[0].isin(BIG)]
mac("nMutSuperseded", len(msup), "stage4_mutation.csv: sampled certificates of the nine designs of the second run, i.e. of their superseded first runs (scripts/mutate.py samples work/<config>/stage2)")
mac("listMutSuperseded", ", ".join(sorted({short(c) for c in msup.str.extract(r"^(.+?)__")[0]})), "their circuits")
check("mutation: sampled certificates", int(mut.certificate.nunique()), 40)
dsup = drat[drat.certificate.str.extract(r"^(.+?)__")[0].isin(BIG)]
mac("nDratSuperseded", len(dsup), "stage4_drat.csv certificates of the nine designs of the second run: drawn from work/full, i.e. from their superseded first runs (scripts/drat_check.py samples work/<config>/stage2)")
mac("listDratSuperseded", ", ".join(sorted({short(c) for c in dsup.certificate.str.extract(r"^(.+?)__")[0]})), "their circuits")
mac("dratMaxCirc", short(drat.loc[drat.drat_time.idxmax()].certificate.split("__")[0]), "circuit of the slowest DRAT check")
check("slowest DRAT check is superseded", bool(drat.loc[drat.drat_time.idxmax()].certificate.split("__")[0] in BIG), True)
check("no DRAT certificate replaced by the redo", bool(drat.certificate.isin(set(F[F.redo].fin)).any()), False)
mac("dratMedTime", sec(float(drat.drat_time.median())), "stage4_drat.csv, median drat_time")

# ---------------------------------------------------------------- E mutation and reset-agnostic rules
KN = {"rule_rename": "rename the rule of a step", "step_retarget": "retarget a step", "step_drop": "drop a step", "union_inject": "inject a merge step",
      "table_rewire": "rewire a table entry", "init_flip": "flip an initial value", "invariant_tamper": "tamper with $R$", "choice_swap": "swap a selected e-node"}
rows = []; T = [0, 0, 0, 0, 0]
for k, lab in KN.items():
    d = mut[mut.kind == k]; na = int((d.verdict == "NOT_APPLICABLE").sum()); rej = int((d.verdict == "REJECT").sum()); acc = d[d.verdict == "ACCEPT"]
    eq = int((acc.followup == "EQ").sum())
    rows.append(f"{lab} & {len(d)} & {na} & {rej} & {len(acc)} & {eq}")
    for i, v_ in enumerate((len(d), na, rej, len(acc), eq)): T[i] += v_
rows += ["\\midrule", f"total & {T[0]} & {T[1]} & {T[2]} & {T[3]} & {T[4]}"]
write("tab_mut.tex", tab("lrrrrr", "mutation & mutants & n/a & rejected & accepted & EQ", rows,
      caption="RQ5: 200 mutants of each of " + str(mut.certificate.nunique()) + " certificates of the main configuration. n/a: the mutation has no target in the certificate; "
              "EQ: the circuit written for an accepted mutant is proved equivalent from reset by \\texttt{dsec}.",
      label="tab:mut", colsep="4pt"),
      "stage4_mutation.csv (kind, verdict, followup)")
check("mutants", T[0], 8000); check("applicable", T[0] - T[1], 7248); check("rejected", T[2], 6338); check("accepted", T[3], 910); check("accepted EQ", T[4], 910)
check("step_drop accepted", int(((mut.kind == "step_drop") & (mut.verdict == "ACCEPT")).sum()), 907)
A = eg[eg.ruleset == "comb+retime_agnostic"].copy()
A["unsound"] = A.audit_conflict_classes.fillna(0) > 0
A["sec"] = np.select([A.verify.eq("EQ"), A.verify.astype(str).str.startswith("NEQ")], ["equivalent", "inequivalent"], "undecided")
rows = []
for s_ in ("inequivalent", "undecided", "equivalent"):
    d = A[A.sec == s_]
    rows.append(f"{s_} & {len(d)} & {int(d.unsound.sum())} & {int((d.cert_verdict == 'REJECT').sum())} & {int((d.cert_verdict == 'ACCEPT').sum())}")
rows += ["\\midrule", f"total & {len(A)} & {int(A.unsound.sum())} & {int((A.cert_verdict == 'REJECT').sum())} & {int((A.cert_verdict == 'ACCEPT').sum())}"]
write("tab_agnostic.tex", tab("lrrrr", "extracted circuit (SEC) & runs & false merges & rejected & accepted", rows,
      caption="RQ5: the reset-agnostic rule set on 60 instances (one per circuit, random reset state). False merges: simulation from reset finds an e-class "
              "whose members differ; rejected and accepted: verdict of the checker.",
      label="tab:agnostic", colsep="5pt"),
      "stage2_egraph.csv, ruleset comb+retime_agnostic (verify, audit_conflict_classes, cert_verdict)")
check("agnostic runs", len(A), 60); check("false merges", int(A.unsound.sum()), 56); check("agnostic NEQ", int((A.sec == "inequivalent").sum()), 34)
check("agnostic rejected", int((A.cert_verdict == "REJECT").sum()), 44); check("agnostic accepted", int((A.cert_verdict == "ACCEPT").sum()), 16)
check("accepted all EQ", int(((A.cert_verdict == "ACCEPT") & (A.sec == "equivalent")).sum()), 16)
check("NEQ all rejected", int(((A.cert_verdict == "REJECT") & (A.sec == "inequivalent")).sum()), 34)
check("aware false merges", int((allc.audit_conflict_classes.fillna(0) > 0).sum()), 0)
mac("auditCycles", cfg["stage2"]["audit_cycles"], "config/full.json stage2.audit_cycles (clock cycles of the simulation that looks for false merges)")
mac("listAgnosticSound", ", ".join(sorted(short(c) for c in A[~A.unsound].circuit)), "reset-agnostic runs without a false merge")

# ---------------------------------------------------------------- setup macros
s2 = cfg["stage2"]
for n_, v_, p_ in (("cfgSeed", cfg["seed"], "config seed"), ("cfgIndLimit", num(s2["ind_time_limit"]), "stage2.ind_time_limit"),
                   ("cfgIndLatchLimit", num(s2["ind_latch_time_limit"]), "stage2.ind_latch_time_limit"), ("cfgCertTimeout", num(s2["cert_timeout"]), "stage2.cert_timeout"),
                   ("cfgFlowTimeout", num(cfg["stage1"]["flow_timeout"]), "stage1.flow_timeout"), ("cfgHazTimeout", cfg["stage3"]["timeout"], "stage3.timeout"),
                   ("cfgHazVerify", cfg["stage3"]["verify_timeout"], "stage3.verify_timeout"), ("cfgMutVerify", cfg["stage4"]["verify_timeout"], "stage4.verify_timeout")):
    mac(n_, v_, "config/full.json " + p_)

STATIC = """## Constants written directly in the appendix text (source in the package)
- LogicBenchmarks release 1.0.2, hdl-benchmarks commit 10c3fb5, ABC commit 0d3399a, DRAT-trim commit 2e3b2dc: setup.sh.
- egg 0.9.5: seqegg/Cargo.toml. OR-Tools 9.15, PySAT 1.9: requirements.txt (ortools==9.15.6755, python-sat==1.9.dev21).
- Glucose 4 and CaDiCaL 1.5.3: scripts/certcheck.py (PySAT solver names g4, cd153).
- IWLS conversion (registers start at 0, async2sync, reset as an input): scripts/iwls_convert.sh.
- init -z, init -S with a generator seeded by "<seed>:<circuit>", strash: scripts/prep_benchmarks.py, scripts/stage3.py.
- print_stats; read_library generic.genlib; map (INV area 1, NAND2 2, AND2 3: lib/generic.genlib); read_lib; strash; dch; map; topo; stime
  plus one DFF_X1 per register: scripts/common.py (measure).
- dsec -T; miter + pdr -T; miter + dprove -T; flow verification by dsec, then pdr: scripts/common.py (verify), scripts/stage1.py.
- Meaning of the retime modes and dretime options: output of `retime -h` and `dretime -h` of the ABC binary at the pinned commit.
- strash before every flow and chain; RQ1 chains use stage1.verif_round: scripts/stage1.py, scripts/stage3.py.
- egg Runner::default with node, iteration and time limits, explanations enabled: seqegg/src/main.rs.
- CP-SAT num_workers 8 (config extract_workers), random_seed 0 (extract_seed default), 40% feasibility phase, hints: scripts/extract.py, scripts/stage2.py.
- 256 patterns, 64 cycles for invariant candidates: scripts/induct.py (prove: width, cycles).
- 64 patterns in the search for false merges: scripts/audit.py (audit: width); cycles from config stage2.audit_cycles.
- First-run limit of 600 s for R, nine designs of the second run, what the second run added: config/full.json (notes), run_second.sh, results/full/run_second.log.
- 40 certificates x 200 mutants = 25 per kind, 8 kinds; samples drawn with seed 2027 from last-round (and, for DRAT, final dc2) certificates of the
  main configuration: config/full.json (stage4, stage4_drat), scripts/mutate.py, scripts/drat_check.py.
- Numbers repeated from the paper (540, 120, 600 s, 23, 599, 39, 480, 33, 29, 1295, 2781, 42, 16, 30, 23, 101, 19, 70, 360, 114, six, four): asserted below.

## Not recorded in the result files (cannot be stated exactly)
- Versions of Yosys, Rust, Python and the operating system on the servers.
- Between-round dc2 certificates of the 224 second-run results (number and check time), and the check time of their final dc2 step.

## Findings while tracing (2026-11-17)
1. The 2781 dc2 certificates are those of the first run (work/full), re-checked with the final checker (recheck_comb.csv). 2193 are steps of
   1071 of the 1295 reported results; the other 588 are 182 between-round steps of runs that missed their bound, 60 steps of reset-agnostic
   runs and 346 steps of the superseded first runs of the nine designs of the second run.
2. cert_check_time of a result covers its round certificates and the dc2 steps between rounds, not the final dc2 step.
3. The min-delay retiming baseline flow returns 3 results that dsec proves inequivalent from reset (excluded from the ceiling).
"""
open(os.path.join(OUT, "numbers.tex"), "w").write("% generated by analysis/gen_appendix.py; do not edit\n" + "\n".join(f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in MAC.items()) + "\n")
open(os.path.join(OUT, "PROVENANCE.md"), "w").write("# Appendix: provenance of every table and number\n\nGenerated by analysis/gen_appendix.py from results/full (first and second run), results/wsens, results/recheck and the sources of this repository.\n\n"
    "## Tables and macros\n" + "\n".join(PROV) + "\n\n" + STATIC + "\n## Numbers of the 6-page paper re-derived by the same script\n" + "\n".join("- " + c for c in CHK) + "\n")
print(len(PROV), "tables/macros;", len(CHK), "assertions, all ok")
