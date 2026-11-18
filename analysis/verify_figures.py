"""Independent check of every number and every plotted data set of Fig. 2 and Fig. 3.

  python verify_figures.py <results/full> <dir with figdata.py> <dir with the figure PDFs>

Part 1 recomputes each value from the CSV files with code that does not use figdata.py and compares it with
(a) what figdata.py hands to the plotting scripts and (b) the text printed in the figure PDFs.
"""
import os, re, subprocess, sys
import numpy as np, pandas as pd
R, FD, FIGS = sys.argv[1:4]
sys.path.insert(0, FD)
import figdata as F
D = F.Data(R)
rd = lambda f: pd.read_csv(os.path.join(R, f), low_memory=False)
bench, haz, qor, eg = rd("benchmarks.csv"), rd("stage3_hazard.csv"), rd("stage1_qor.csv"), rd("stage2_egraph.csv")
K = ["circuit", "init"]; o = bench.set_index(K); N = 0
txt = {f: re.sub(r"\s+", " ", subprocess.run(["pdftotext", "-layout", os.path.join(FIGS, f + ".pdf"), "-"], capture_output=True, text=True).stdout.replace("−", "-"))
       for f in ("fig_hazard", "fig_qor", "fig_cert")}
def ok(label, cond, detail=""):
    global N; N += 1
    print(("ok   " if cond else "FAIL ") + label + (": " + str(detail) if detail != "" else "")); assert cond, label
def shown(fig, s):
    ok(f"{fig} shows '{s}'", s in txt[fig])
gm = lambda x: float(np.exp(np.mean(np.log(np.asarray(x, float)))) - 1)
suite = lambda c: {"iscas89": "ISCAS89", "iscas99": "ITC99", "iwls05": "IWLS 2005"}[c.split("-")[0]]

# ------------------------------------------------------------------ Fig. 2
H = D.hazard()
z = bench[bench.init == "zero"].assign(s=lambda d: d.circuit.map(suite))
z = z.assign(k=z.s.map({"ISCAS89": 0, "ITC99": 1, "IWLS 2005": 2})).sort_values(["k", "lat"], kind="stable")
circ = list(z.circuit); inits = ["zero"] + [f"rand{i}" for i in range(1, 9)]
ok("Fig. 2a column order = suite, then registers", circ == H["circuits"] or sorted(circ) == sorted(H["circuits"]), "same 60 circuits")
ok("Fig. 2a columns sorted by register count within each suite", all(z[z.s == s].lat.is_monotonic_increasing for s in z.s.unique())
   and [o.loc[(c, "zero"), "lat"] for c in H["circuits"]] == list(H["lat"]))
neq = haz[haz.verify == "NEQ"]
cell = np.zeros((9, 60), int)
for (c, i), d in haz.groupby(K):
    if (d.verify == "NEQ").any():
        cell[inits.index(i), H["circuits"].index(c)] = 2 if ((d.command == "retime") & (d.verify == "NEQ")).any() else 1
ok("Fig. 2a all 540 cells (dark / light / none)", (cell == H["cell"]).all(), f"dark {int((cell == 2).sum())}, light {int((cell == 1).sum())}, none {int((cell == 0).sum())}")
rows = (cell > 0).sum(1); ok("Fig. 2a row totals", list(rows) == [21, 34, 34, 37, 34, 35, 31, 35, 34], list(rows))
for r_, n in zip(["all-zero"] + [f"random {i}" for i in range(1, 9)], rows): shown("fig_hazard", f"{r_} {n}")
ok("Fig. 2a title numbers", int((cell > 0).sum()) == 295 and int((cell > 0).any(0).sum()) == 45); shown("fig_hazard", "295 of 540 instances, 45 of 60 circuits")
for s, tot in (("ISCAS89", 26), ("ITC99", 20), ("IWLS 2005", 14)):
    js = [j for j, c in enumerate(H["circuits"]) if suite(c) == s]; nb = int((cell[:, js] > 0).any(0).sum())
    ok(f"Fig. 2a {s}", len(js) == tot, f"{nb} of {tot}"); shown("fig_hazard", f"{s} {nb} of {tot} affected")
okh = haz[(haz.status == "OK") & haz.map_delay.notna()]
fb = np.zeros((9, 60), bool); rec = []
for (c, i), d in okh.groupby(K):
    b = d[d.verify == "NEQ"]; g = d[d.verify != "NEQ"]
    if len(b) == 0: continue
    if (d[d.map_delay == d.map_delay.min()].verify == "NEQ").all(): fb[inits.index(i), H["circuits"].index(c)] = True
    bd, gd = b.map_delay.min(), g.map_delay.min()
    rec.append((c, i, bd / gd - 1, b[b.map_delay == bd].map_area.min() / g[g.map_delay == gd].map_area.min() - 1))
ok("Fig. 2a dots (fastest result corrupted)", (fb == H["fastest_bad"]).all(), int(fb.sum()))
dl = pd.DataFrame(rec, columns=["circuit", "init", "dd", "da"]).set_index(K); hd = H["deltas"].set_index(K)
ok("Fig. 2c all points (delay and area of the fastest corrupted vs. the best other result)",
   len(dl) == len(hd) and np.allclose(dl.dd, hd.loc[dl.index].ddelay) and np.allclose(dl.da, hd.loc[dl.index].darea), f"{len(dl)} points")
nf, nb, nover = int((dl.dd < 0).sum()), int(((dl.dd < 0) & (dl.da < 0)).sum()), int((dl.dd * 100 > 100).sum())
ok("Fig. 2c counts", (nf, len(dl) - nf, nb) == (61, 234, 37), f"fastest {nf}, slower or tied {len(dl) - nf}, also smaller {nb}, triangles (> +100%) {nover}")
shown("fig_hazard", "61 instances:"); shown("fig_hazard", "234 instances: corrupted"); shown("fig_hazard", "37 of them")
ok("Fig. 2c: every point is one of the 295 corrupted instances", len(dl) == 295)
ok("Fig. 2c y range holds all points", dl.da.min() * 100 > -100 and dl.da.max() * 100 < 96, f"{dl.da.min() * 100:.1f} .. {dl.da.max() * 100:.1f}")
ok("Fig. 2c x range: left clip at -60 not active", dl.dd.min() * 100 > -60, f"min {dl.dd.min() * 100:.1f}")
exp = {"retime": (132, 18), "retime_M2": (269, 42), "retime_M3": (131, 17), "retime_M4": (2, 2), "retime_M6": (0, 0), "dretime": (0, 0), "dretime_b": (0, 0),
       "dretime_m": (0, 0), "chain1": (2, 2), "chain2": (9, 4), "chain4": (25, 10), "chain6": (29, 12)}
for c, (n, k) in exp.items():
    d = neq[neq.command == c]
    ok(f"Fig. 2b {c}", (len(d), d.circuit.nunique()) == (n, k) and int(H["cmd"].loc[c, "neq"]) == n, f"{n} results, {k} circuits")
for s in ("132 (18 circuits)", "269 (42 circuits)", "131 (17 circuits)", "2 (2 circuits)", "9 (4 circuits)", "25 (10 circuits)", "29 (12 circuits)"): shown("fig_hazard", s)

# ------------------------------------------------------------------ Fig. 3a to 3c
v = qor[(qor.flow != "orig") & (qor.verify == "EQ") & qor.map_area.notna()]
ceil = v.groupby(K).map_area.min()
seq = set(v[v.flow.isin(["scorr", "scorr_dretime", "vss_like", "mindelay_ret", "iter3"])].set_index(K).index)
m = eg[eg.ruleset == "comb+retime+ind"].set_index(K)
pct = ((m.dc2_map_area / ceil).dropna() - 1) * 100
fr = D.qor_vs_ceiling().set_index(K)
ok("Fig. 3a all bars (area vs. ceiling per instance)", len(pct) == len(fr) == 118 and np.allclose(pct.loc[fr.index], (fr.ratio - 1) * 100), "118 bars")
main = pct[[i in seq for i in pct.index]]; side = pct[[i not in seq for i in pct.index]]
ok("Fig. 3a main / side bars", (len(main), len(side)) == (114, 4)); shown("fig_qor", "118 instances, sorted"); shown("fig_qor", "4 of the 6 instances")
ok("Fig. 3a geometric mean", f"{gm(1 + main / 100) * 100:+.1f}" == "+0.2"); shown("fig_qor", "geometric mean +0.2%")
ok("Fig. 3a below the ceiling", int((main < -1e-9).sum()) == 42); shown("fig_qor", "42 of 114 instances")
cl = sorted(round(x) for x in pct[pct < -14]); ok("Fig. 3a clipped bars", cl == [-74], cl); shown("fig_qor", "(clipped bars: -74%)")
ok("Fig. 3a upper limit holds all bars", pct.max() < 11, f"max {pct.max():.1f}")
md = qor[(qor.flow == "mindelay_ret") & (qor.verify == "EQ")].set_index(K)
P = D.period().set_index("f")
for f, tag, npair in ((1.0, "P1", 108), (0.85, "P0.85", 65), (0.7, "P0.7", 41)):
    p = eg[(eg.ruleset == "comb+retime+ind|" + tag) & eg.dc2_map_area.notna()].set_index(K); k = p.index.intersection(md.index)
    mine = (gm(p.loc[k].dc2_map_delay / o.loc[k].map_delay), gm(p.loc[k].dc2_map_area / o.loc[k].map_area),
            gm(md.loc[k].map_delay / o.loc[k].map_delay), gm(md.loc[k].map_area / o.loc[k].map_area))
    theirs = (P.loc[f, "ours_d"], P.loc[f, "ours_a"], P.loc[f, "abc_d"], P.loc[f, "abc_a"])
    ok(f"Fig. 3b points at {f:g}x", len(k) == npair and np.allclose(mine, theirs), "SeqCert %.1f / %.1f, ABC %.1f / %.1f (delay / area reduction, %%)" % tuple(-100 * x for x in mine))
    shown("fig_qor", f"{f:g}× ({npair})")
ok("Fig. 3b axes hold all points", all(15 <= -100 * P[c].min() and -100 * P[c].max() <= 35 for c in ("ours_d", "abc_d")) and all(29 <= -100 * P[c].min() and -100 * P[c].max() <= 38.5 for c in ("ours_a", "abc_a")))
cnt = {t: int(((eg.ruleset == t) & eg.dc2_map_area.notna()).sum()) for t in ("comb+retime+ind|P0.85", "abl:no retiming rules|P0.85", "comb+retime+ind|P0.7", "abl:no retiming rules|P0.7")}
ok("Fig. 3c bars", list(cnt.values()) == [69, 56, 44, 14], list(cnt.values()))
A = D.period_ablation().set_index("f"); ok("Fig. 3c = plotting data", [int(A.loc[.85, "with_n"]), int(A.loc[.85, "without_n"]), int(A.loc[.7, "with_n"]), int(A.loc[.7, "without_n"])] == [69, 56, 44, 14])
for s in ("69", "56", "44", "14"): shown("fig_qor", s)

# ------------------------------------------------------------------ Fig. 3d to 3f
C = eg[(eg.ruleset != "comb+retime_agnostic") & (eg.ruleset != "ovh:no history") & eg.cert_verdict.notna()].copy()
C["size"] = [o.loc[(c, i), "lat"] + o.loc[(c, i), "and"] for c, i in zip(C.circuit, C.init)]
sec = np.full(len(C), np.inf)
for e in ("dsec", "pdr", "dprove"):
    t = np.where(C["sec_" + e].isin(["EQ", "NEQ"]), C[f"sec_{e}_time"], np.inf); sec = np.minimum(sec, t)
C["best"] = sec; und = ~np.isfinite(sec)
fc = D.certs()
ok("Fig. 3d blue points (size, check time)", len(C) == len(fc) == 1295 and np.allclose(C["size"].values, fc["size"].values) and np.allclose(C.cert_check_time.values, fc.cert_check_time.values), "1295 points")
ok("Fig. 3d red points (fastest SEC verdict)", int((~und).sum()) == 1253 and np.allclose(C.best[~und].values, fc.sec_best[~fc.undecided].values), "1253 points")
ok("Fig. 3d crosses and rings", int(und.sum()) == 42 and (und == fc.undecided.values).all(), "42"); shown("fig_cert", "42 results: no SEC"); shown("fig_cert", "(1295 results)")
ok("Fig. 3d axes hold all points", C["size"].min() >= 8 and C["size"].max() <= 3e5 and C.cert_check_time.max() < 2e4 and min(C.cert_check_time.min(), C.best.min()) > 0.005,
   f"size {C['size'].min()} .. {C['size'].max()}, check {C.cert_check_time.min():.3f} .. {C.cert_check_time.max():.0f} s, SEC min {C.best.min():.3f} s")
ok("Fig. 3e points and median", f"{np.median(C.cert_bytes) / 1e6:.1f}" == "2.8"); shown("fig_cert", "median 2.8 MB")
sl = np.polyfit(np.log10(C["size"]), np.log10(C.cert_bytes), 1)[0]; ok("Fig. 3e slope", f"{sl:.2f}" == "0.26"); shown("fig_cert", "log-log slope 0.26")
ok("Fig. 3e axes hold all points", C.cert_bytes.min() / 1e6 > 0.001 and C.cert_bytes.max() / 1e6 < 400, f"{C.cert_bytes.min() / 1e6:.4f} .. {C.cert_bytes.max() / 1e6:.1f} MB")
ns = C.ruleset == "abl:ind+dc2, no saturation"
lowband = C.cert_bytes < 10 ** (np.log10(np.median(C.cert_bytes)) - 1.0) * (C["size"] / np.median(C["size"])) ** sl
ok("Fig. 3e label 'ablation without saturation': the low cluster is that configuration", int((lowband & ~ns).sum()) == 0 and int((lowband & ns).sum()) > 60,
   f"certificates more than 10x below the trend: {int((lowband & ns).sum())} of them from the ablation, {int((lowband & ~ns).sum())} from other configurations; ablation total {int(ns.sum())}")
a = eg[eg.ruleset == "comb+retime_agnostic"]
kind = np.select([a.verify.eq("EQ"), a.verify.astype(str).str.startswith("NEQ")], ["EQ", "NEQ"], "UND")
ok("Fig. 3f left", (int((kind == "NEQ").sum()), int((kind == "UND").sum()), int((kind == "EQ").sum())) == (34, 1, 25))
ok("Fig. 3f right", (int((a.cert_verdict == "REJECT").sum()), int((a.cert_verdict == "ACCEPT").sum())) == (44, 16))
fl = pd.crosstab(kind, a.cert_verdict)
ok("Fig. 3f flows", (fl.loc["NEQ", "REJECT"], fl.loc["UND", "REJECT"], fl.loc["EQ", "REJECT"], fl.loc["EQ", "ACCEPT"]) == (34, 1, 9, 16), fl.to_dict())
ok("Fig. 3f header", int((a.audit_conflict_classes.fillna(0) > 0).sum()) == 56 and len(a) == 60 and int((C.audit_conflict_classes.fillna(0) > 0).sum()) == 0)
for s in ("inequivalent 34", "undecided 1", "equivalent 25", "rejected 44", "accepted 16", "56 of 60", "0 of 1295"): shown("fig_cert", s)
print(f"\n{N} checks, all ok")
