"""Every number shown in a figure is computed here from results/full/*.csv.

Run `python figdata.py <results/full>` to print the numbers quoted in the paper.
"""
import os
import sys

import numpy as np
import pandas as pd


def gm(x):
    x = np.asarray(x, float)
    return float(np.exp(np.mean(np.log(x))) - 1)


def suite(c):
    return {"iscas89": "ISCAS89", "iscas99": "ITC99", "itc99": "ITC99", "iwls05": "IWLS 2005"}[c.split("-")[0]]


def short(c):
    return c.split("-", 1)[1]


class Data:
    def __init__(self, R):
        self.R = R
        rd = lambda f: pd.read_csv(os.path.join(R, f))
        self.bench = rd("benchmarks.csv")
        self.haz = rd("stage3_hazard.csv")
        self.v1 = rd("stage1_verif.csv")
        self.v3 = rd("stage3_bounded_verif.csv")
        self.eg = rd("stage2_egraph.csv")
        self.qor = rd("stage1_qor.csv")
        self.mut = rd("stage4_mutation.csv")

    # ---------------- RQ1 ----------------
    def hazard(self):
        h = self.haz.copy()
        h["bad"] = h["verify"].eq("NEQ")
        circ = (self.bench[self.bench.init == "zero"][["circuit", "lat"]]
                .assign(suite=lambda d: d.circuit.map(suite)))
        order = {"ISCAS89": 0, "ITC99": 1, "IWLS 2005": 2}
        circ = circ.sort_values(["suite", "lat"], key=lambda s: s.map(order) if s.name == "suite" else s)
        circuits = list(circ.circuit)
        inits = ["zero"] + [f"rand{i}" for i in range(1, 9)]
        # cell state: 2 = corrupted by default retime, 1 = only by another command or chain, 0 = none
        cell = np.zeros((len(inits), len(circuits)), int)
        fastest_bad = np.zeros_like(cell, bool)
        ok = h[(h.status == "OK")].dropna(subset=["map_delay"])
        for (c, i), d in h.groupby(["circuit", "init"]):
            r, j = inits.index(i), circuits.index(c)
            if d[d.command == "retime"].bad.any():
                cell[r, j] = 2
            elif d.bad.any():
                cell[r, j] = 1
        deltas = []
        for (c, i), d in ok.groupby(["circuit", "init"]):
            if not d.bad.any():
                continue
            m = d.map_delay.min()
            if d[d.map_delay == m].bad.all():
                fastest_bad[inits.index(i), circuits.index(c)] = True
            b, g = d[d.bad], d[~d.bad]
            bd, gd = b.map_delay.min(), g.map_delay.min()
            ba = b[b.map_delay == bd].map_area.min()
            ga = g[g.map_delay == gd].map_area.min()
            deltas.append((c, i, bd / gd - 1, ba / ga - 1))
        deltas = pd.DataFrame(deltas, columns=["circuit", "init", "ddelay", "darea"])
        cmd = (h.groupby("command")
               .agg(runs=("bad", "size"), neq=("bad", "sum"),
                    circuits=("circuit", lambda s: s[h.loc[s.index, "bad"]].nunique()),
                    fallback=("init_fallback", "sum")))
        cmd["neq_wo_fallback"] = h[h.bad & (h.init_fallback == 0)].groupby("command").size()
        cmd = cmd.fillna(0)
        bad_inst = (cell > 0)
        return dict(circuits=circuits, suites=list(circ.suite), lat=list(circ.lat), inits=inits,
                    cell=cell, fastest_bad=fastest_bad, deltas=deltas, cmd=cmd,
                    n_inst=cell.size, n_bad=int(bad_inst.sum()),
                    n_circ_bad=int(bad_inst.any(0).sum()), n_circ=len(circuits),
                    n_zero_bad=int(bad_inst[0].sum()), n_fastest_bad=int(fastest_bad.sum()),
                    iwls_bad=int(sum(bad_inst[:, j].any() for j, s in enumerate(circ.suite) if s == "IWLS 2005")),
                    iwls=int(sum(s == "IWLS 2005" for s in circ.suite)))

    # ---------------- RQ2 ----------------
    def sec_curves(self, which):
        v = self.v1 if which == "chains" else self.v3
        v = v[v.k >= 2].copy()
        dec = v.status.isin(["EQ", "NEQ"])
        v["t"] = np.where(dec, v.time, np.inf)
        key = ["circuit", "init", "k"]
        per = {m: v[v.method == m].set_index(key).t for m in ("dsec", "pdr", "dprove")}
        best = pd.concat(per.values(), axis=1).min(axis=1)
        neq = v[v.status == "NEQ"].groupby(key).size()
        per["best"] = best
        return dict(per=per, n=len(best), undecided=int(np.isinf(best).sum()), n_neq=len(neq))

    # ---------------- RQ3 ----------------
    def audit(self):
        a = self.eg[self.eg.ruleset == "comb+retime_agnostic"].copy()
        a["unsound"] = a.audit_conflict_classes.fillna(0) > 0
        a["out"] = np.select([a.verify.eq("EQ"), a.verify.astype(str).str.startswith("NEQ")],
                             ["EQ", "NEQ"], "UND")
        aware = self.eg[(self.eg.ruleset != "comb+retime_agnostic") & self.eg.cert_verdict.notna()
                        & (self.eg.ruleset != "ovh:no history")]
        return dict(a=a, n=len(a), unsound=int(a.unsound.sum()),
                    neq=int((a.out == "NEQ").sum()), eq=int((a.out == "EQ").sum()),
                    und=int((a.out == "UND").sum()),
                    flows=a.groupby(["unsound", "out", "cert_verdict"]).size(),
                    aware_unsound=int((aware.audit_conflict_classes.fillna(0) > 0).sum()),
                    aware_n=len(aware))

    # ---------------- RQ5 ----------------
    def certs(self):
        e = self.eg[(self.eg.ruleset != "comb+retime_agnostic") & self.eg.cert_verdict.notna()
                    & (self.eg.ruleset != "ovh:no history")].copy()
        b = self.bench.set_index(["circuit", "init"])
        e["size"] = [b.loc[(c, i), "lat"] + b.loc[(c, i), "and"] for c, i in zip(e.circuit, e.init)]

        def best(r):
            ts = [r[f"sec_{m}_time"] for m in ("dsec", "pdr", "dprove") if r[f"sec_{m}"] in ("EQ", "NEQ")]
            return min(ts) if ts else np.nan
        e["sec_best"] = e.apply(best, axis=1)
        e["undecided"] = e.sec_best.isna()
        return e

    # ---------------- RQ4 ----------------
    def qor_vs_ceiling(self, ruleset="comb+retime+ind"):
        q = self.qor
        v = q[(q.flow != "orig") & q.verify.eq("EQ") & q.map_area.notna()]
        ceil = v.groupby(["circuit", "init"]).map_area.min()
        s = self.eg[self.eg.ruleset == ruleset].set_index(["circuit", "init"])
        j = s.join(ceil.rename("ceil"), how="inner").dropna(subset=["dc2_map_area"])
        r = (j.dc2_map_area / j.ceil).rename("ratio").reset_index()
        b = self.bench.set_index(["circuit", "init"])
        r["size"] = [b.loc[(c, i), "lat"] + b.loc[(c, i), "and"] for c, i in zip(r.circuit, r.init)]
        return r

    def period(self):
        q, e = self.qor, self.eg
        o = self.bench.set_index(["circuit", "init"])
        md = q[(q.flow == "mindelay_ret") & q.verify.eq("EQ")].set_index(["circuit", "init"])
        out = []
        for P, f in (("P1", 1.0), ("P0.85", 0.85), ("P0.7", 0.7)):
            p = e[(e.ruleset == "comb+retime+ind|" + P) & e.dc2_map_area.notna()].set_index(["circuit", "init"])
            k = p.index.intersection(md.index)
            rec = dict(f=f, n_met=len(p), n_pair=len(k))
            for lab, src, ad, aa in (("ours", p.loc[k], "dc2_map_delay", "dc2_map_area"),
                                     ("abc", md.loc[k], "map_delay", "map_area")):
                rec[lab + "_d"] = gm(src[ad] / o.loc[k].map_delay)
                rec[lab + "_a"] = gm(src[aa] / o.loc[k].map_area)
            for lab, src, ad, aa in (("ours", p.loc[k], "dc2_lib_delay", "dc2_lib_area"),
                                     ("abc", md.loc[k], "lib_delay", "lib_area")):
                rec[lab + "_ld"] = gm(src[ad] / o.loc[k].lib_delay)
                rec[lab + "_la"] = gm(src[aa] / o.loc[k].lib_area)
            rec["ours_all_d"] = gm(p.dc2_map_delay / o.loc[p.index].map_delay)
            rec["ours_all_a"] = gm(p.dc2_map_area / o.loc[p.index].map_area)
            out.append(rec)
        return pd.DataFrame(out)

    def period_ablation(self):
        e, o = self.eg, self.bench.set_index(["circuit", "init"])
        out = []
        for P, f in (("P0.85", 0.85), ("P0.7", 0.7)):
            w = e[(e.ruleset == "comb+retime+ind|" + P) & e.dc2_map_area.notna()].set_index(["circuit", "init"])
            wo = e[(e.ruleset == "abl:no retiming rules|" + P) & e.dc2_map_area.notna()].set_index(["circuit", "init"])
            k = w.index.intersection(wo.index)
            out.append(dict(f=f, with_n=len(w), without_n=len(wo), both=len(k),
                            with_d=gm(w.loc[k].dc2_map_delay / o.loc[k].map_delay),
                            without_d=gm(wo.loc[k].dc2_map_delay / o.loc[k].map_delay),
                            with_a=gm(w.loc[k].dc2_map_area / o.loc[k].map_area),
                            without_a=gm(wo.loc[k].dc2_map_area / o.loc[k].map_area)))
        return pd.DataFrame(out)


if __name__ == "__main__":
    D = Data(sys.argv[1])
    H = D.hazard()
    print("RQ1", {k: H[k] for k in ("n_inst", "n_bad", "n_circ", "n_circ_bad", "n_zero_bad",
                                   "n_fastest_bad", "iwls_bad", "iwls")})
    print(H["cmd"])
    for w in ("chains", "bounded"):
        s = D.sec_curves(w)
        print("RQ2", w, s["n"], s["undecided"], s["n_neq"], f"{s['undecided'] / s['n']:.2%}")
    A = D.audit()
    print("RQ3", {k: A[k] for k in ("n", "unsound", "neq", "eq", "und", "aware_unsound", "aware_n")})
    print(A["flows"])
    C = D.certs()
    print("RQ5 certs", len(C), (C.cert_verdict == "ACCEPT").sum(), "undecided", C.undecided.sum())
    r = D.qor_vs_ceiling()
    print("RQ4 vs ceiling", len(r), f"{gm(r.ratio):.2%}", (r.ratio < 1 - 1e-9).sum())
    print(D.period().round(4).to_string())
    print(D.period_ablation().round(4).to_string())
