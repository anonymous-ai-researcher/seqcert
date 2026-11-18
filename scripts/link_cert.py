"""Link certificates: close the last step of every certificate chain with the checker alone.

After the last round of a run, the extracted circuit passes ABC `strash; scleanup` before its
certified dc2 step. ABC thereby (a) rewrites a register with initial value 1 as a register with
initial value 0 between two inverters, (b) removes registers that its ternary simulation finds
constant and registers with equal inputs, and (c) simplifies the gates that become trivial.
So the circuit A that the checker wrote for the round (<stem>.cert.aig) and the circuit B from
which the dc2 certificate starts (<stem>.comb.json, field "circuit") differ in structure. The
run compared A and B with dsec.

This script replaces that comparison by certificates for the unchanged checker:

  <name>.link.json: an ordinary certificate (same format, same rule library) with input
  circuit A whose extraction is B. Its table holds A, and B built over the e-classes of A.
  Its steps are the register definitions of A, the pairs of an inductive invariant of A
  (constant and duplicate registers and signals; computed by scripts/induct.py and proved
  inductive by the checker itself), and instances of rules of the library:
       not-r1  (not (r1 a)) = (r0 (not a))     the register rewritten by ABC
       dneg, comm, zero, one, idem, contra     the gates simplified by ABC
       r0-c0   (r0 c0) = c0                    a register that is constantly 0
  Everything else follows by congruence, which the checker recomputes. The checker writes
  the extracted circuit W (<name>.link.aig).

  If W and B are identical, the existing dc2 certificate starts from the circuit the checker
  just wrote. Otherwise <name>.link.comb.json certifies the dc2 step again from W.

  If B keeps two registers that the invariant proves equal, no extraction of the e-graph has
  both. Then A and B are both linked to a common reduced circuit ("normal form"):
  <name>.link.json (input A, extraction W1), <name>.link2.json (input B, extraction W2) and,
  unless W1 and W2 are identical, <name>.link.comb.json (W1 and W2 have the same registers and
  equal functions). Equivalence from reset is symmetric and transitive: A = W1 = W2 = B.

In every case the circuit at the end of the chain must be identical to the published result
<stem>.clean.aig. No result changes: the script only adds proofs for circuits that already
exist. It reads the files of a run and never modifies or deletes them; it writes only into
work/link/<config>/ and results/link/ (<config>_link_cert.csv, <config>_LINK.md).

  python scripts/link_cert.py --configs full,wsens --jobs 16
  python scripts/link_cert.py --stem <path without .cert.aig>      (one result, for tests)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aiger  # noqa: E402
import certcheck as cc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CERTCHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certcheck.py")
KEYS = ("inputs", "latches", "outputs", "ands")


def aig_json(path: str) -> dict:
    a = aiger.read_aiger(path)
    return {"inputs": a.input_names, "latches": [{"init": i, "next": n} for n, i in a.latches],
            "outputs": a.outputs, "ands": [list(t) for t in a.ands],
            "output_names": list(a.output_names)}


def same(c: dict, d: dict) -> bool:
    return all(c[k] == d[k] for k in KEYS)


def signatures(c: dict, seed: int, width: int = 256, cycles: int = 64):
    """Bit-parallel simulation from reset; one integer per register (its output over all cycles)."""
    rng = random.Random(seed)
    mask = (1 << width) - 1
    ni, nl = len(c["inputs"]), len(c["latches"])
    state = [mask if l["init"] else 0 for l in c["latches"]]
    sig = [0] * nl
    for _ in range(cycles):
        val = [0] + [rng.getrandbits(width) for _ in range(ni)] + state

        def lit(x):
            v = val[x >> 1]
            return v ^ mask if x & 1 else v
        for _, a, b in c["ands"]:
            val.append(lit(a) & lit(b))
        for k in range(nl):
            sig[k] = (sig[k] << width) | state[k]
        state = [lit(l["next"]) for l in c["latches"]]
    return sig, (1 << (width * cycles)) - 1


def match_registers(A: dict, B: dict):
    """For every register of B: (register of A, flipped?). Untrusted guess, proved by the certificate."""
    sa, full = signatures(A, 1)
    sb, _ = signatures(B, 1)
    if len(A["inputs"]) != len(B["inputs"]):
        return None
    res, used, start = [], set(), 0
    for j, s in enumerate(sb):
        hit = None
        order = list(range(start, len(sa))) + list(range(0, start))
        for k in order:
            if k in used:
                continue
            if sa[k] == s and A["latches"][k]["init"] == B["latches"][j]["init"]:
                hit = (k, False)
            elif sa[k] ^ full == s and A["latches"][k]["init"] != B["latches"][j]["init"]:
                hit = (k, True)
            if hit:
                break
        if hit is None:
            return None
        used.add(hit[0])
        start = hit[0] + 1
        res.append(hit)
    return res


def const_registers(c: dict, pairs) -> dict:
    """Registers that an invariant (pairs of literals, scripts/induct.py) makes constant: index -> value."""
    ni, nl = len(c["inputs"]), len(c["latches"])
    out = {}
    for a, b in pairs or []:
        for x, y in ((a, b), (b, a)):
            if y >> 1 == 0 and 1 + ni <= x >> 1 < 1 + ni + nl:
                out[(x >> 1) - 1 - ni] = (x & 1) ^ (y & 1)
    return out


def match_with_invariants(A: dict, B: dict, pa, pb):
    """Register correspondence when simulation cannot tell registers apart (for example many
    registers that stay 0 under random inputs): registers that the invariants prove constant
    are matched with each other, all others in the order of the two circuits (ABC keeps the
    order of the registers it does not remove). Untrusted guess, proved by the certificate."""
    ca, cb = const_registers(A, pa), const_registers(B, pb)
    sa, full = signatures(A, 1)
    sb, _ = signatures(B, 1)
    res = {}
    na = [k for k in range(len(A["latches"])) if k not in ca]
    pos = 0
    for j in range(len(B["latches"])):
        if j in cb:
            continue
        hit = None
        for q in range(pos, len(na)):
            k = na[q]
            if sa[k] == sb[j] and A["latches"][k]["init"] == B["latches"][j]["init"]:
                hit = (k, False)
            elif sa[k] ^ full == sb[j] and A["latches"][k]["init"] != B["latches"][j]["init"]:
                hit = (k, True)
            if hit:
                pos = q + 1
                break
        if hit is None:
            return None
        res[j] = hit
    free = [k for k in sorted(ca)]
    for j in sorted(cb):
        if not free:
            return None
        k = free.pop(0) if len(free) > 1 else free[0]
        res[j] = (k, A["latches"][k]["init"] != B["latches"][j]["init"])
    return [res[j] for j in range(len(B["latches"]))]


class Grow(cc.Closure):
    """The checker's congruence closure, extended (for the emitter only) by adding entries."""

    def add(self, op, ch) -> int:
        t = len(self.table)
        self.table.append((op, tuple(ch)))
        self.parent.append(t)
        self.uses[t] = []
        r = tuple(self.find(c) for c in ch)
        for c in r:
            self.uses[c].append(t)
        s = (op, r)
        if s in self.sig:
            self.union(t, self.sig[s])
        else:
            self.sig[s] = t
        return t


def to_aig(c: dict) -> aiger.Aig:
    return aiger.Aig(num_inputs=len(c["inputs"]), latches=[(l["next"], l["init"]) for l in c["latches"]],
                     outputs=list(c["outputs"]), ands=[tuple(a) for a in c["ands"]],
                     input_names=list(c["inputs"]), latch_names=[f"L{k}" for k in range(len(c["latches"]))],
                     output_names=list(c.get("output_names") or []))


def emit(A: dict, B: dict, invariant=None, merge_regs: bool = False, reg=None):
    """Certificate with input circuit A and extraction B, or (None, reason).

    invariant: pairs of literals of A (an inductive invariant found by the caller); the
    checker proves it inductive itself. With it, registers that the cleanup removed as
    constant or duplicate are merged by Ind steps, and the gates that then simplify are
    merged by the rules zero, one, idem and contra."""
    if A["inputs"] != B["inputs"] or len(A["outputs"]) != len(B["outputs"]):
        return None, "interfaces differ"
    reg = reg or match_registers(A, B)
    if reg is None:
        return None, "no register correspondence found"
    cl = Grow([])
    index, steps, done = {}, [], set()

    def node(op, *ch):
        k = (op, tuple(ch))
        if k not in index:
            index[k] = cl.add(op, ch)
        return index[k]

    def step(i, j, why, latch_def=None):
        if why.startswith("latch:"):
            ok = cc.def_ok(cl, i, j, int(why[6:]), latch_def)
        elif why.startswith("ind:"):
            ok = True                    # the pair is looked up by the checker
        else:
            ok = cc.step_ok(cl, i, j, why, c0)
        if not ok:
            raise RuntimeError(f"emitter: step {i}~{j} ({why}) does not hold")
        steps.append([i, j, why])
        cl.union(i, j)

    def neg(x):
        """Entry of the complement of entry x; a double negation is merged with its argument."""
        n = node("not", x)
        if cl.table[x][0] == "not" and n not in done:
            done.add(n)
            step(n, cl.table[x][1][0], "dneg")
        return n

    ni, nl = len(A["inputs"]), len(A["latches"])
    # --- circuit A, exactly as the checker looks it up
    c0 = node("c0")
    va = [c0] + [node(f"pi:{n}") for n in A["inputs"]] + [node(f"ph:{k}") for k in range(nl)]

    def lita(x):
        return node("not", va[x >> 1]) if x & 1 else va[x >> 1]
    ga = []
    for lhs, a, b in A["ands"]:
        va.append(node("and", lita(a), lita(b)))
        ga.append(va[-1])
    rega = [node(f"r{l['init']}", lita(l["next"])) for l in A["latches"]]
    for o in A["outputs"]:
        lita(o)
    latch_def = {k: (rega[k], va[1 + ni + k]) for k in range(nl)}
    try:
        for k in range(nl):
            step(rega[k], va[1 + ni + k], f"latch:{k}", latch_def)
        # --- invariant of A: constant and duplicate registers (and signals)
        inv = [list(p) for p in invariant or []]
        for q, (a, b) in enumerate(inv):
            la, lb = lita(a), lita(b)
            step(la, lb, f"ind:{q}")
            neg(la)
            neg(lb)
        # --- gates of A that simplify once classes are merged: zero, one, idem, contra
        true = node("not", c0)
        if True:
            simplified, changed = set(), True
            while changed:
                changed = False
                for g in ga:
                    if g in simplified:
                        continue
                    x, y = cl.table[g][1]
                    fx, fy, f0, f1 = cl.find(x), cl.find(y), cl.find(c0), cl.find(true)
                    if fy == f0:
                        step(g, c0, "zero")
                    elif fx == f0:
                        h = node("and", y, x)
                        step(g, h, "comm")
                        step(h, c0, "zero")
                    elif fx == fy:
                        step(g, x, "idem")
                    elif fy == f1:
                        step(node("and", x, true), x, "one")
                    elif fx == f1:
                        step(g, node("and", y, x), "comm")
                        step(node("and", y, true), y, "one")
                    elif cl.find(neg(x)) == fy:
                        step(node("and", x, neg(x)), c0, "contra")
                    elif cl.find(neg(y)) == fx:
                        step(g, node("and", y, x), "comm")
                        step(node("and", y, neg(y)), c0, "contra")
                    else:
                        continue
                    simplified.add(g)
                    changed = True
        # --- circuit B over the e-classes of A: a register of B stands for p_k or for (not p_k)
        vb = [va[0]] + va[1:1 + ni]
        for k, flip in reg:
            vb.append(neg(va[1 + ni + k]) if flip else va[1 + ni + k])

        def litb(x):
            return neg(vb[x >> 1]) if x & 1 else vb[x >> 1]
        gates = []
        for lhs, a, b in B["ands"]:
            x, y = litb(a), litb(b)
            g = node("and", x, y)
            if x != y:
                h = node("and", y, x)
                if (g, h) not in done:
                    done.add((g, h))
                    step(g, h, "comm")
            vb.append(g)
            gates.append(g)
        regb = []
        for j, (k, flip) in enumerate(reg):
            nxt = litb(B["latches"][j]["next"])
            if flip:
                # (not (r1 d)) = (r0 (not d)) for the register r1(d) of A; B's register is r0(nxt)
                d = cl.table[rega[k]][1][0]
                step(neg(rega[k]), node("r0", neg(d)), "not-r1")
            regb.append(node(f"r{B['latches'][j]['init']}", nxt))
            if B["latches"][j]["init"] == 0 and cl.find(nxt) == cl.find(c0) and cl.find(regb[j]) != cl.find(c0):
                step(regb[j], c0, "r0-c0")       # a register of B that is constantly 0
        outs = [litb(o) for o in B["outputs"]]
    except RuntimeError as e:
        return None, str(e)
    outa = [lita(o) for o in A["outputs"]]
    emit.last = (cl, va, vb, gates, rega, regb)       # for diagnosis only
    for j, (k, flip) in enumerate(reg):
        if cl.find(regb[j]) != cl.find(vb[1 + ni + j]):
            return None, f"register {j} of the cleaned circuit is not congruent to register {k} of the certified one"
    for o, p in zip(outa, outs):
        if cl.find(o) != cl.find(p):
            return None, "an output of the cleaned circuit is not congruent to that of the certified one"
    chosen, choice = {}, []

    def choose(x, must=False):
        r = cl.find(x)
        if r in chosen:
            return chosen[r] == x or not must
        chosen[r] = x
        choice.append(x)
        return True
    # One entry per e-class, picked in the topological order of B (constant, inputs, registers,
    # gates): the first signal of B in a class represents it, and the class of its complement
    # gets a `not` entry right after it. Every chosen entry then only refers to classes that
    # were chosen before it, so the extraction is guarded.
    # create every complement entry first, so that the closure no longer changes while choosing
    for x in vb[:1 + ni + len(reg)] + gates:
        neg(x)
    nots = {cl.find(x): cl.sig.get(("not", (cl.find(x),))) for x in vb[:1 + ni + len(reg)] + gates}
    for x in vb[:1 + ni]:
        choose(x)
    for j, x in enumerate(regb):         # the checker numbers the registers in this order
        if not choose(x, must=True) and not merge_regs:
            return None, "two registers of the cleaned circuit fall into one e-class"
    for x in vb[:1 + ni + len(reg)] + gates:
        choose(x)
        n = nots.get(cl.find(x))
        if n is not None:
            choose(n)
    tab = cl.table
    cert = {"circuit": {k: A[k] for k in KEYS + ("output_names",) if k in A},
            "table": [[op, list(ch)] for op, ch in tab],
            "steps": steps, "choice": choice, "invariant": inv}
    return cert, {"flipped": sum(1 for _, f in reg if f), "dropped_registers": nl - len(reg),
                  "invariant_pairs": len(inv)}


def emit_staged(A: dict, B: dict, time_limit: float = 600.0):
    """Without an invariant first; then with an inductive invariant of A computed by
    scripts/induct.py (untrusted; the checker proves it inductive itself): the correspondence of
    register outputs, then of all signals. The candidates are first restricted so that two
    registers that the cleaned circuit keeps are never merged with each other or with a
    constant (the dc2 certificate needs every kept register); the unrestricted relation is the
    last resort."""
    cert, info = emit(A, B)
    if cert is not None:
        return cert, {**info, "level": "rules"}
    reg = match_registers(A, B)
    if reg is None:
        return None, info
    import induct
    ni = len(A["inputs"])
    kept = {1 + ni + k for k, _ in reg}
    orig = induct.classes_from_sim

    def restricted(*a, **kw):
        out = []
        for g in orig(*a, **kw):
            const = [m for m in g if m[0] == 0]
            keep = [m for m in g if m[0] in kept]
            rest = [m for m in g if m[0] != 0 and m[0] not in kept]
            anchor = const[:1] or keep[:1]
            if len(anchor) + len(rest) > 1:
                out.append(anchor + rest)
        return out
    aig = to_aig(A)
    try:
        for level, latches_only, restrict in (("registers", True, True), ("signals", False, True),
                                              ("registers, unrestricted", True, False),
                                              ("signals, unrestricted", False, False)):
            induct.classes_from_sim = restricted if restrict else orig
            pairs, _ = induct.prove(aig, time_limit=time_limit, latches_only=latches_only)
            if not pairs:
                continue
            cert, info2 = emit(A, B, pairs)
            if cert is not None:
                return cert, {**info2, "level": level}
            info = info2
    finally:
        induct.classes_from_sim = orig
    return None, info


def normal_form(A: dict, B: dict, obase: str, timeout: float, time_limit: float = 600.0):
    """Fallback when the cleaned circuit B keeps two registers that the invariant of A proves
    equal (so no extraction of A's e-graph has both). Three certificates for the same checker:
      <obase>.link.json       input A, extraction W1 (B with such registers merged)
      <obase>.link2.json      input B, extraction W2 (the same reduction, from B)
      <obase>.link.comb.json  W1 and W2 have the same registers and equal functions
                              (omitted if the checker wrote identical circuits)
    Equivalence from reset is symmetric and transitive, so A = W1 = W2 = B."""
    import induct
    res = {"level": "normal form"}
    pa, _ = induct.prove(to_aig(A), time_limit=time_limit)
    pb, _ = induct.prove(to_aig(B), time_limit=time_limit)
    c1, info = None, "no invariant"
    for m in (match_with_invariants(A, B, pa, pb), None):
        c1, info = emit(A, B, pa, merge_regs=True, reg=m)
        if c1 is not None:
            break
    if c1 is None:
        return None, {**res, "reason": "A: " + str(info)}
    json.dump(c1, open(obase + ".link.json", "w"))
    r1 = run_checker(obase + ".link.json", obase + ".link.aig", timeout)
    res.update({"link_verdict": r1["verdict"], "link_check_time": r1.get("check_time"), "link_steps": r1.get("steps"),
                "link_rule_steps": r1.get("rule_steps"), "link_ind_steps": r1.get("ind_steps"),
                "link_bytes": os.path.getsize(obase + ".link.json"), "invariant_pairs": len(pa),
                "flipped": info.get("flipped"), "dropped_registers": info.get("dropped_registers")})
    if r1["verdict"] != "ACCEPT":
        return None, {**res, "reason": r1.get("reason", "")}
    W1 = aig_json(obase + ".link.aig")
    res["merged_registers"] = len(B["latches"]) - len(W1["latches"])
    pw, _ = induct.prove(to_aig(W1), time_limit=time_limit)
    c2, info2 = None, ""
    pbl, _ = induct.prove(to_aig(B), time_limit=time_limit, latches_only=True)
    for inv in (pb, pbl, None):
        for m in (match_with_invariants(B, W1, pb, pw), None):
            c2, info2 = emit(B, W1, inv, reg=m)
            if c2 is not None:
                break
        if c2 is not None:
            break
    if c2 is None:
        return None, {**res, "reason": "B: " + str(info2)}
    json.dump(c2, open(obase + ".link2.json", "w"))
    r2 = run_checker(obase + ".link2.json", obase + ".link2.aig", timeout)
    res.update({"link2_verdict": r2["verdict"], "link2_check_time": r2.get("check_time")})
    if r2["verdict"] != "ACCEPT":
        return None, {**res, "reason": "B: " + r2.get("reason", "")}
    W2 = aig_json(obase + ".link2.aig")
    if same(W1, W2):
        res["comb_verdict"] = "IDENTICAL"
    else:
        json.dump({"kind": "comb", "circuit": W1, "target": W2}, open(obase + ".link.comb.json", "w"))
        r3 = run_checker(obase + ".link.comb.json", obase + ".link.comb.aig", timeout)
        res.update({"comb_verdict": r3["verdict"], "comb_check_time": r3.get("check_time")})
        if r3["verdict"] != "ACCEPT":
            return None, {**res, "reason": "W1/W2: " + r3.get("reason", "")}
    return True, res


def run_checker(cert_path: str, out_path: str, timeout: float) -> dict:
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, CERTCHECK, cert_path, out_path], capture_output=True,
                           text=True, timeout=timeout)
        rep = json.loads(r.stdout.strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        rep = {"verdict": "CHECK_TIMEOUT"}
    except Exception as e:
        rep = {"verdict": "CHECK_ERROR", "reason": str(e)[:160]}
    rep["wall"] = round(time.time() - t0, 3)
    return rep


def link_one(task: dict) -> dict:
    stem, timeout = task["stem"], task.get("timeout", 7200)
    row = {k: task.get(k, "") for k in ("config", "circuit", "init", "ruleset")}
    row["stem"] = os.path.relpath(stem, ROOT) if os.path.isabs(stem) else stem
    need = [stem + ".cert.aig", stem + ".comb.json", stem + ".clean.aig"]
    miss = [os.path.basename(p) for p in need if not os.path.exists(p)]
    if miss:
        row.update({"status": "FILES_MISSING", "reason": " ".join(miss)})
        return row
    try:
        A = aig_json(stem + ".cert.aig")
        comb = json.load(open(stem + ".comb.json"))
        B, target = comb["circuit"], comb["target"]
        row.update({"registers": len(B["latches"]), "ands": len(B["ands"]),
                    "identical_before": same(A, B)})
        t0 = time.time()
        cert, info = emit_staged(A, B, task.get("ind_timeout", 600.0))
        row["emit_time"] = round(time.time() - t0, 3)
        obase = os.path.join(task["outdir"], os.path.basename(stem)) if task.get("outdir") else stem
        if cert is None:
            ok, res = normal_form(A, B, obase, timeout, task.get("ind_timeout", 600.0))
            row["emit_time"] = round(time.time() - t0, 3)
            row.update(res)
            if ok is None:
                row.update({"status": "EMIT_FAIL", "reason": f"{info}; normal form: {res.get('reason', '')}"[:300]})
                return row
            # the existing dc2 certificate starts from B itself
            row["final_identical"] = same(target, aig_json(stem + ".clean.aig"))
            row["status"] = "OK" if row["final_identical"] else "FINAL_DIFFERS"
            return row
        row.update(info)
        lpath, waig = obase + ".link.json", obase + ".link.aig"
        json.dump(cert, open(lpath, "w"))
        rep = run_checker(lpath, waig, timeout)
        row.update({"link_verdict": rep["verdict"], "link_check_time": rep.get("check_time"),
                    "link_steps": rep.get("steps"), "link_rule_steps": rep.get("rule_steps"), "link_ind_steps": rep.get("ind_steps"),
                    "link_bytes": os.path.getsize(lpath)})
        if rep["verdict"] != "ACCEPT":
            row.update({"status": "LINK_" + rep["verdict"], "reason": rep.get("reason", "")[:160]})
            return row
        W = aig_json(waig)
        row["w_identical_to_dc2_input"] = same(W, B)
        if same(W, B):
            # the existing dc2 certificate starts from exactly the circuit the checker just wrote
            row.update({"comb_verdict": "EXISTING", "final_identical": same(target, aig_json(stem + ".clean.aig"))})
        else:
            cpath, caig = obase + ".link.comb.json", obase + ".link.clean.aig"
            json.dump({"kind": "comb", "circuit": W, "target": target}, open(cpath, "w"))
            rep2 = run_checker(cpath, caig, timeout)
            row.update({"comb_verdict": rep2["verdict"], "comb_check_time": rep2.get("check_time")})
            if rep2["verdict"] != "ACCEPT":
                row.update({"status": "COMB_" + rep2["verdict"], "reason": rep2.get("reason", "")[:160]})
                return row
            row["final_identical"] = same(aig_json(caig), aig_json(stem + ".clean.aig"))
        row["status"] = "OK" if row["final_identical"] else "FINAL_DIFFERS"
    except Exception as e:  # reported, never fatal for the batch
        row.update({"status": "ERROR", "reason": f"{type(e).__name__}: {e}"[:160]})
    return row


COLS = ["config", "circuit", "init", "ruleset", "status", "registers", "ands", "identical_before", "flipped",
        "dropped_registers", "level", "invariant_pairs", "link_ind_steps", "merged_registers", "link2_verdict", "link2_check_time", "link_verdict", "link_check_time", "link_steps", "link_rule_steps", "link_bytes",
        "emit_time", "w_identical_to_dc2_input", "comb_verdict", "comb_check_time", "final_identical",
        "reason", "stem"]


def main() -> int:
    import csv
    from concurrent.futures import ProcessPoolExecutor, as_completed
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="full")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=7200, help="limit of one run of the checker (s)")
    ap.add_argument("--ind-timeout", type=float, default=600, help="limit of one invariant computation (s)")
    ap.add_argument("--stem", default=None)
    ap.add_argument("--limit", type=int, default=0, help="only the first N results (test)")
    a = ap.parse_args()
    if a.stem:
        print(json.dumps(link_one({"stem": a.stem, "timeout": a.timeout, "ind_timeout": a.ind_timeout}), indent=1))
        return 0
    rc = 0
    for cfg in a.configs.split(","):
        src = os.path.join(ROOT, "results", cfg, "stage2_egraph.csv")
        if not os.path.exists(src):
            print(f"[{cfg}] no stage2_egraph.csv, skipped")
            continue
        rows = [r for r in csv.DictReader(open(src, newline="")) if r.get("cert_verdict") == "ACCEPT"]
        tasks = []
        wdir = os.path.join(ROOT, "work", "link", cfg)
        rdir = os.path.join(ROOT, "results", "link")
        os.makedirs(wdir, exist_ok=True)
        os.makedirs(rdir, exist_ok=True)
        for r in rows:
            p = r["path"] if os.path.isabs(r["path"]) else os.path.join(ROOT, r["path"])
            tasks.append({"stem": p[:-4], "timeout": a.timeout, "config": cfg, "circuit": r["circuit"],
                          "outdir": wdir, "ind_timeout": a.ind_timeout,
                          "init": r["init"], "ruleset": r["ruleset"]})
        if a.limit:
            tasks = tasks[:a.limit]
        print(f"[{cfg}] {len(tasks)} accepted result certificates, {a.jobs} at a time", flush=True)
        out, t0 = [], time.time()
        with ProcessPoolExecutor(max_workers=a.jobs) as ex:
            futs = [ex.submit(link_one, t) for t in tasks]
            for n, f in enumerate(as_completed(futs), 1):
                out.append(f.result())
                if n % 50 == 0 or n == len(futs):
                    print(f"  [{cfg}] {n}/{len(futs)} done, {time.time() - t0:.0f}s elapsed", flush=True)
        out.sort(key=lambda r: (r["circuit"], r["init"], r["ruleset"]))
        with open(os.path.join(rdir, f"{cfg}_link_cert.csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(out)
        st = {}
        for r in out:
            st[r["status"]] = st.get(r["status"], 0) + 1
        ok = [r for r in out if r["status"] == "OK"]
        tm = sorted(float(r["link_check_time"]) for r in ok if r.get("link_check_time") not in (None, ""))
        L = [f"# Link certificates ({cfg})", "",
             f"Accepted result certificates: {len(out)}. Status: {st}.", "",
             f"- circuits of the checker and of the dc2 step already identical: {sum(1 for r in out if r.get('identical_before') is True)}",
             f"- results with at least one rewritten register: {sum(1 for r in ok if int(r.get('flipped') or 0) > 0)}",
             f"- results with registers removed by the cleanup: {sum(1 for r in ok if int(r.get('dropped_registers') or 0) > 0)}",
             f"- dc2 certificate re-checked from the circuit written for the link certificate: {sum(1 for r in ok if r.get('comb_verdict') == 'ACCEPT')}; existing one applies: {sum(1 for r in ok if r.get('comb_verdict') == 'EXISTING')}",
             f"- final circuit identical to the published result: {sum(1 for r in ok if r.get('final_identical') is True)}"]
        lv = {}
        for r in ok:
            lv[r.get("level", "")] = lv.get(r.get("level", ""), 0) + 1
        L.append(f"- how the link was found: {lv}")
        if tm:
            L.append(f"- checking a link certificate: median {tm[len(tm) // 2]:.3f} s, max {tm[-1]:.3f} s")
        bad = [r for r in out if r["status"] != "OK"]
        if bad:
            L += ["", "## Not closed", ""] + [f"- {r['circuit']} / {r['init']} / {r['ruleset']}: {r['status']} {r.get('reason', '')}" for r in bad]
        L += ["", f"Wall time {time.time() - t0:.0f} s, {a.jobs} jobs.", "",
              "CHECK: PASS" if not bad else f"CHECK: {len(bad)} OPEN"]
        open(os.path.join(rdir, f"{cfg}_LINK.md"), "w").write("\n".join(L) + "\n")
        print("\n".join(L), flush=True)
        rc |= 1 if bad else 0
    return rc


if __name__ == "__main__":
    sys.exit(main())
