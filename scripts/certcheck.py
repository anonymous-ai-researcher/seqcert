"""Standalone checker for SeqCert certificates (paper Sec. III, Theorem 3).

This file is the trusted base. It does not use egg, the extractor or ABC. It
reads a certificate, replays it and, if every check passes, writes the
certified circuit as AIGER.

Certificate (JSON):
  circuit : the input circuit {inputs, latches [{init, next}], outputs, ands},
            AIGER literals, exactly as given to the synthesis run
  table   : e-node table, entry t = [op, [child ids]]; op is "and", "not",
            "r0", "r1" or a symbol "c0", "pi:<input name>", "ph:<latch index>";
            children must have smaller ids (well-founded)
  steps   : ordered unions [i, j, reason]; reason is a rule name of RULES
            (i is the left-hand side instance, j the right-hand side instance),
            "latch:k" (definition of latch k: i = r_b(next_k), j = ph:k) or
            "ind:k" (pair k of the invariant)
  invariant: optional list of literal pairs [a, b] of the input circuit that
            are claimed equal in every cycle from reset
  choice  : table ids of the extracted e-nodes (one per used class)

Checks (steps S1 to S4 of the paper; S4 = Ind steps over the invariant):
  * every node is well formed and only uses known symbols;
  * the table contains the input circuit, so every output of the input
    circuit is a table node;
  * every step is a latch definition of the input circuit, an instance of
    a rule in RULES whose two sides match the two nodes structurally, with
    variables compared modulo the equalities established by earlier steps, or
    a pair of the invariant;
  * the invariant is inductive: it holds in the reset state for all inputs
    (base) and, if it holds in a cycle, it holds in the next one (step); both
    are checked here with a SAT solver;
  * congruence closure is recomputed here and never taken from the certificate;
  * the extraction uses one node per class, never a placeholder, covers the
    children of every chosen node and every output, and is guarded (every
    cycle passes through a register).
Then the extracted circuit is equivalent to the input circuit from reset
(Theorems 1 and 2). RULES must be stream-valid; scripts/check_rules.py proves
that for this exact dictionary (Lemma 2).

A second certificate kind, {"kind": "comb", "circuit": A, "target": B}, certifies
a combinational resynthesis step by any tool: A and B have the same inputs and
the same registers with the same initial values, and every next-state function
and output of B equals that of A for all inputs and all register values (SAT,
with internal equivalences proved bottom-up as in SAT sweeping). Equivalence from reset follows directly; this is the "known
history" case of Jiang and Brayton, where resynthesis reduces to combinational
equivalence.

Usage: python certcheck.py <certificate.json> [<certified.aig>]
Exit code 0 = accepted, 1 = rejected.
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Dict, List, Tuple

# Rule library: name -> (lhs, rhs) as s-expressions. Stream-validity of every
# rule is checked by scripts/check_rules.py.
RULES: Dict[str, Tuple[str, str]] = {
    "comm": ("(and ?a ?b)", "(and ?b ?a)"),
    "assoc-l": ("(and ?a (and ?b ?c))", "(and (and ?a ?b) ?c)"),
    "assoc-r": ("(and (and ?a ?b) ?c)", "(and ?a (and ?b ?c))"),
    "dneg": ("(not (not ?a))", "?a"),
    "idem": ("(and ?a ?a)", "?a"),
    "contra": ("(and ?a (not ?a))", "c0"),
    "zero": ("(and ?a c0)", "c0"),
    "one": ("(and ?a (not c0))", "?a"),
    "absorb": ("(and ?a (not (and (not ?a) ?b)))", "?a"),
    "absorb-neg": ("(and ?a (not (and ?a ?b)))", "(and ?a (not ?b))"),
    "factor": ("(not (and (not (and ?a ?b)) (not (and ?a ?c))))",
               "(and ?a (not (and (not ?b) (not ?c))))"),
    "distrib": ("(and ?a (not (and (not ?b) (not ?c))))",
                "(not (and (not (and ?a ?b)) (not (and ?a ?c))))"),
    "fwd-00": ("(and (r0 ?a) (r0 ?b))", "(r0 (and ?a ?b))"),
    "fwd-01": ("(and (r0 ?a) (r1 ?b))", "(r0 (and ?a ?b))"),
    "fwd-11": ("(and (r1 ?a) (r1 ?b))", "(r1 (and ?a ?b))"),
    "bwd-0": ("(r0 (and ?a ?b))", "(and (r0 ?a) (r0 ?b))"),
    "bwd-1": ("(r1 (and ?a ?b))", "(and (r1 ?a) (r1 ?b))"),
    "not-r0": ("(not (r0 ?a))", "(r1 (not ?a))"),
    "not-r1": ("(not (r1 ?a))", "(r0 (not ?a))"),
    "r1-not": ("(r1 (not ?a))", "(not (r0 ?a))"),
    "r0-not": ("(r0 (not ?a))", "(not (r1 ?a))"),
    "r0-c0": ("(r0 c0)", "c0"),
    "r1-c1": ("(r1 (not c0))", "(not c0)"),
}
ARITY = {"and": 2, "not": 1, "r0": 1, "r1": 1}
REG = ("r0", "r1")


class Reject(Exception):
    pass


def parse(s: str):
    toks = s.replace("(", " ( ").replace(")", " ) ").split()
    pos = 0

    def rec():
        nonlocal pos
        t = toks[pos]
        pos += 1
        if t != "(":
            return t
        op = toks[pos]
        pos += 1
        args = []
        while toks[pos] != ")":
            args.append(rec())
        pos += 1
        return (op, *args)

    return rec()


PATTERNS = {k: (parse(a), parse(b)) for k, (a, b) in RULES.items()}


class Closure:
    """Union-find with congruence closure over a fixed e-node table."""

    def __init__(self, table: List[Tuple[str, Tuple[int, ...]]]):
        self.table = table
        self.parent = list(range(len(table)))
        self.uses: Dict[int, List[int]] = {i: [] for i in range(len(table))}
        self.sig: Dict[tuple, int] = {}
        for t, (op, ch) in enumerate(table):
            ch = tuple(self.find(c) for c in ch)
            for c in ch:
                self.uses[c].append(t)
            s = (op, ch)
            if s in self.sig:
                self.union(t, self.sig[s])
            else:
                self.sig[s] = t

    def find(self, x: int) -> int:
        p = self.parent
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a: int, b: int) -> None:
        pending = [(a, b)]
        while pending:
            x, y = pending.pop()
            rx, ry = self.find(x), self.find(y)
            if rx == ry:
                continue
            if len(self.uses[rx]) < len(self.uses[ry]):
                rx, ry = ry, rx
            self.parent[ry] = rx
            moved = self.uses.pop(ry)
            for u in moved:
                op, ch = self.table[u]
                s = (op, tuple(self.find(c) for c in ch))
                other = self.sig.get(s)
                if other is None:
                    self.sig[s] = u
                elif self.find(other) != self.find(u):
                    pending.append((u, other))
            self.uses[rx].extend(moved)


def match(cl: Closure, pat, t: int, subst: Dict[str, int], c0: int) -> bool:
    if isinstance(pat, str):
        if pat.startswith("?"):
            if pat in subst:
                return cl.find(subst[pat]) == cl.find(t)
            subst[pat] = t
            return True
        if pat == "c0":
            return cl.find(t) == cl.find(c0)
        raise Reject(f"unknown constant {pat}")
    op, ch = cl.table[t]
    if op != pat[0] or len(ch) != len(pat) - 1:
        return False
    return all(match(cl, p, c, subst, c0) for p, c in zip(pat[1:], ch))


def step_ok(cl: Closure, i: int, j: int, rule: str, c0: int) -> bool:
    lhs, rhs = PATTERNS[rule]
    s: Dict[str, int] = {}
    return match(cl, lhs, i, s, c0) and match(cl, rhs, j, s, c0)


def load_table(raw) -> List[Tuple[str, Tuple[int, ...]]]:
    table = []
    for t, (op, ch) in enumerate(raw):
        ch = tuple(int(c) for c in ch)
        if op in ARITY:
            if len(ch) != ARITY[op]:
                raise Reject(f"node {t}: wrong arity")
        elif ch:
            raise Reject(f"node {t}: symbol with children")
        if any(c < 0 or c >= t for c in ch):
            raise Reject(f"node {t}: child does not precede it")
        table.append((op, ch))
    return table


def input_circuit(circ: dict, table) -> Tuple[List[int], Dict[int, Tuple[int, int]], List[int]]:
    """Locate the input circuit in the table: (var nodes, latch definitions, outputs)."""
    ni, nl = len(circ["inputs"]), len(circ["latches"])
    allowed = {"c0"} | {f"pi:{n}" for n in circ["inputs"]} | {f"ph:{k}" for k in range(nl)}
    for t, (op, _) in enumerate(table):
        if op not in ARITY and op not in allowed:
            raise Reject(f"node {t}: unknown symbol {op}")
    first: Dict[tuple, int] = {}
    for t, nd in enumerate(table):
        first.setdefault(nd, t)

    def node(op, *ch):
        k = (op, tuple(ch))
        if k not in first:
            raise Reject(f"input circuit node {k} missing from the table")
        return first[k]

    var = [node("c0")] + [node(f"pi:{n}") for n in circ["inputs"]] + \
          [node(f"ph:{k}") for k in range(nl)]

    def lit(x: int) -> int:
        v = var[x >> 1]
        return node("not", v) if x & 1 else v

    for lhs, a, b in circ["ands"]:
        if lhs >> 1 != len(var):
            raise Reject("input circuit: AND gates not in topological order")
        var.append(node("and", lit(a), lit(b)))
    latch_def = {}
    for k, l in enumerate(circ["latches"]):
        if l["init"] not in (0, 1):
            raise Reject(f"latch {k}: initial value must be 0 or 1")
        latch_def[k] = (node(f"r{l['init']}", lit(l["next"])), var[1 + ni + k])
    return var, latch_def, [lit(o) for o in circ["outputs"]], lit


def def_ok(cl: "Closure", i: int, j: int, k: int, latch_def) -> bool:
    """Def step: one side is placeholder p_k, the other equals r_b(n_k) of latch k."""
    if k not in latch_def:
        return False
    reg, ph = latch_def[k]
    return (j == ph and cl.find(i) == cl.find(reg)) or (i == ph and cl.find(j) == cl.find(reg))


def pair_ok(cl: "Closure", i: int, j: int, a: int, b: int) -> bool:
    fi, fj, fa, fb = cl.find(i), cl.find(j), cl.find(a), cl.find(b)
    return (fi == fa and fj == fb) or (fi == fb and fj == fa)


# SAT queries (Ind base/step, comb). With DRAT_TRIM set to a drat-trim binary, every
# UNSAT answer must come with a DRAT refutation that drat-trim verifies, so the SAT
# solver leaves the trusted base; otherwise the solver's answer is trusted.
DRAT_STATS = {"queries": 0, "drat_verified": 0}


def refute(cls, what: str) -> bool:
    """True iff the CNF `cls` is unsatisfiable (DRAT-checked when configured)."""
    import subprocess
    import tempfile
    from pysat.solvers import Solver
    DRAT_STATS["queries"] += 1
    drat = os.environ.get("DRAT_TRIM")
    if not drat or not os.path.exists(drat):
        with Solver(name="g4", bootstrap_with=cls) as sv:
            return not sv.solve()
    with Solver(name="cd153", bootstrap_with=cls, with_proof=True) as sv:
        if sv.solve():
            return False
        proof = sv.get_proof()
    nv = max((abs(l) for c in cls for l in c), default=1)
    with tempfile.TemporaryDirectory() as td:
        cnf, prf = os.path.join(td, "q.cnf"), os.path.join(td, "q.drat")
        with open(cnf, "w") as fh:
            fh.write(f"p cnf {nv} {len(cls)}\n")
            fh.writelines(" ".join(map(str, c)) + " 0\n" for c in cls)
        with open(prf, "w") as fh:
            fh.writelines(line + "\n" for line in proof)
        r = subprocess.run([drat, cnf, prf, "-t", "3600"], capture_output=True, text=True)
    if "s VERIFIED" not in r.stdout:
        raise Reject(f"{what}: DRAT refutation not verified")
    DRAT_STATS["drat_verified"] += 1
    return True


def check_invariant(circ: dict, inv) -> None:
    """Base and step of 1-step induction for the literal pairs `inv` (SAT)."""
    from pysat.solvers import Solver
    ni, nl = len(circ["inputs"]), len(circ["latches"])
    nv = 1 + ni + nl + len(circ["ands"])
    for a, b in inv:
        if not (0 <= a < 2 * nv and 0 <= b < 2 * nv):
            raise Reject("invariant: literal out of range")

    def frames(n: int, init: bool):
        cls, x, top = [], [], 1          # CNF var 1 is constant false
        cls.append([-1])
        for f in range(n):
            x.append([1] + list(range(top + 1, top + nv)))
            top += nv - 1
        lit = lambda f, l: -x[f][l >> 1] if l & 1 else x[f][l >> 1]  # noqa: E731
        for f in range(n):
            for o, p, q in circ["ands"]:
                o, p, q = x[f][o >> 1], lit(f, p), lit(f, q)
                cls += [[-o, p], [-o, q], [o, -p, -q]]
            if f:
                for k, l in enumerate(circ["latches"]):
                    s_, d = x[f][1 + ni + k], lit(f - 1, l["next"])
                    cls += [[-s_, d], [s_, -d]]
        if init:
            for k, l in enumerate(circ["latches"]):
                cls.append([x[0][1 + ni + k]] if l["init"] == 1 else [-x[0][1 + ni + k]])
        return cls, lit, top

    for name, n, init in (("base", 1, True), ("step", 2, False)):
        cls, lit, top = frames(n, init)
        f = n - 1
        if name == "step":
            for a, b in inv:   # assume the invariant in frame 0
                cls += [[-lit(0, a), lit(0, b)], [lit(0, a), -lit(0, b)]]
        ors = []
        for a, b in inv:       # some pair differs in the checked frame
            top += 1
            cls += [[-top, lit(f, a), lit(f, b)], [-top, -lit(f, a), -lit(f, b)]]
            ors.append(top)
        cls.append(ors)
        if not refute(cls, f"invariant {name}"):
            raise Reject(f"invariant: {name} case fails")


def check(cert: dict):
    """Return (stats, certified circuit) or raise Reject."""
    circ = cert["circuit"]
    table = load_table(cert["table"])
    var, latch_def, outs, litf = input_circuit(circ, table)
    inv = [tuple(int(x) for x in p) for p in cert.get("invariant") or []]
    if inv:
        check_invariant(circ, inv)
    inv_nodes = [(litf(a), litf(b)) for a, b in inv]

    # replay the merge history
    cl = Closure(table)
    c0 = var[0]
    n_rule = n_latch = n_ind = 0
    for i, j, why in cert["steps"]:
        i, j = int(i), int(j)
        if why.startswith("latch:"):
            if not def_ok(cl, i, j, int(why[6:]), latch_def):
                raise Reject(f"step {i}~{j}: not the definition of latch {why[6:]}")
            n_latch += 1
        elif why.startswith("ind:"):
            k = int(why[4:])
            if not 0 <= k < len(inv_nodes) or not pair_ok(cl, i, j, *inv_nodes[k]):
                raise Reject(f"step {i}~{j}: not pair {k} of the invariant")
            n_ind += 1
        elif why in PATTERNS:
            if not step_ok(cl, i, j, why, c0):
                raise Reject(f"step {i}~{j}: rule {why} does not match")
            n_rule += 1
        else:
            raise Reject(f"step {i}~{j}: unknown rule {why}")
        cl.union(i, j)

    # extraction
    chosen: Dict[int, int] = {}
    for x in cert["choice"]:
        x = int(x)
        if not 0 <= x < len(table):
            raise Reject(f"choice {x}: no such node")
        if table[x][0].startswith("ph:"):
            raise Reject(f"choice {x}: placeholders cannot be extracted")
        r = cl.find(x)
        if r in chosen and chosen[r] != x:
            raise Reject(f"choice {x}: two nodes chosen for one class")
        chosen[r] = x
    succ: Dict[int, List[int]] = {}
    for r, x in chosen.items():
        kids = []
        for c in table[x][1]:
            rc = cl.find(c)
            if rc not in chosen:
                raise Reject(f"choice {x}: child class has no chosen node")
            kids.append(chosen[rc])
        succ[x] = kids
    for o in outs:
        if cl.find(o) not in chosen:
            raise Reject("an output class has no chosen node")
    # guardedness: no cycle through combinational edges only
    state: Dict[int, int] = {}
    for start in succ:
        if state.get(start):
            continue
        stack = [(start, iter([] if table[start][0] in REG else succ[start]))]
        state[start] = 1
        while stack:
            x, it = stack[-1]
            y = next(it, None)
            if y is None:
                state[x] = 2
                stack.pop()
                continue
            if state.get(y) == 1:
                raise Reject("extraction has a combinational cycle (not guarded)")
            if not state.get(y):
                state[y] = 1
                stack.append((y, iter([] if table[y][0] in REG else succ[y])))

    stats = {"table": len(table), "steps": len(cert["steps"]), "rule_steps": n_rule,
             "latch_steps": n_latch, "ind_steps": n_ind, "invariant": len(inv),
             "chosen": len(chosen)}
    return stats, build_circuit(circ, table, chosen, succ, [chosen[cl.find(o)] for o in outs])


def build_circuit(circ, table, chosen, succ, out_nodes):
    """The certified circuit as (inputs, latches, outputs, ands) in AIGER literals."""
    regs = [x for x in chosen.values() if table[x][0] in REG]
    ni = len(circ["inputs"])
    reg_var = {x: 1 + ni + k for k, x in enumerate(regs)}
    pi = {f"pi:{n}": 1 + k for k, n in enumerate(circ["inputs"])}
    lit: Dict[int, int] = {}
    ands: List[Tuple[int, int, int]] = []
    nxt = [1 + ni + len(regs)]

    def get(x: int) -> int:
        stack = [(x, False)]
        while stack:
            cur, done = stack.pop()
            if cur in lit:
                continue
            op = table[cur][0]
            if op in REG:
                lit[cur] = 2 * reg_var[cur]
            elif op == "c0":
                lit[cur] = 0
            elif op in pi:
                lit[cur] = 2 * pi[op]
            elif not done:
                stack.append((cur, True))
                stack.extend((k, False) for k in succ[cur] if k not in lit)
            elif op == "not":
                lit[cur] = lit[succ[cur][0]] ^ 1
            else:
                a, b = lit[succ[cur][0]], lit[succ[cur][1]]
                v = nxt[0]
                nxt[0] += 1
                ands.append((2 * v, max(a, b), min(a, b)))
                lit[cur] = 2 * v
        return lit[x]

    outputs = [get(o) for o in out_nodes]
    latches = [(get(succ[x][0]), 1 if table[x][0] == "r1" else 0) for x in regs]
    return {"inputs": list(circ["inputs"]), "latches": latches, "outputs": outputs,
            "ands": ands, "output_names": circ.get("output_names")}


def write_aig(c: dict, path: str) -> None:
    """Binary AIGER 1.9 (independent of the rest of the pipeline)."""
    ni, nl, na = len(c["inputs"]), len(c["latches"]), len(c["ands"])
    out = bytearray(f"aig {ni + nl + na} {ni} {nl} {len(c['outputs'])} {na}\n".encode())
    for n, i in c["latches"]:
        out += f"{n} {i}\n".encode() if i else f"{n}\n".encode()
    for o in c["outputs"]:
        out += f"{o}\n".encode()
    for k, (a, b, d) in enumerate(c["ands"]):
        if a != 2 * (1 + ni + nl + k) or not a > b >= d:
            raise ValueError("AND gates must be numbered consecutively and topologically")
        for delta in (a - b, b - d):
            while delta >= 0x80:
                out.append((delta & 0x7F) | 0x80)
                delta >>= 7
            out.append(delta)
    for k, n in enumerate(c["inputs"]):
        out += f"i{k} {n}\n".encode()
    for k in range(nl):
        out += f"l{k} L{k}\n".encode()
    for k, n in enumerate(c.get("output_names") or []):
        out += f"o{k} {n}\n".encode()
    with open(path, "wb") as fh:
        fh.write(out)


def check_comb(cert: dict):
    """Combinational equivalence of two circuits with identical registers.

    Both circuits are encoded faithfully (Tseitin, with structural hashing of
    identical AND gates over identical literals). Internal equivalences between
    the two circuits are proved bottom-up as in SAT sweeping: random simulation
    only proposes candidate pairs, every merge is an implication clause added
    after the solver proved it (UNSAT under assumptions), so a wrong candidate
    can cost time but never soundness. Finally every next-state function and
    output pair is checked. With DRAT_TRIM set, all UNSAT answers, including
    the merges, must form one DRAT refutation that drat-trim verifies.
    """
    import random
    from pysat.solvers import Solver
    a, b = cert["circuit"], cert["target"]
    if list(a["inputs"]) != list(b["inputs"]):
        raise Reject("comb: different inputs")
    if [l["init"] for l in a["latches"]] != [l["init"] for l in b["latches"]]:
        raise Reject("comb: registers or initial values differ")
    if len(a["outputs"]) != len(b["outputs"]):
        raise Reject("comb: different number of outputs")
    ni, nl = len(a["inputs"]), len(a["latches"])
    drat = os.environ.get("DRAT_TRIM")
    drat = drat if drat and os.path.exists(drat) else None
    sv = Solver(name="g4", with_proof=bool(drat))
    cls: List[List[int]] = []        # input clauses (definitions and miter)
    lemmas: List[Tuple[int, List[int]]] = []   # (proof position, clause) of merges

    def add(c):
        cls.append(c)
        sv.add_clause(c)

    def proof_pos() -> int:
        import pysolvers
        pysolvers.flushpr(sv.solver.prfp)
        return sv.solver.prfile.seek(0, 2)

    W = 1024                          # simulation width (heuristic only)
    mask = (1 << W) - 1
    rng = random.Random(2027)
    add([-1])                         # CNF var 1 = constant false
    top = 1 + ni + nl                 # shared inputs and register outputs: 2..
    shared = list(range(1, 2 + ni + nl))  # var index v (0 = const) -> CNF var
    sim = {1: 0}
    for v in range(2, top + 1):
        sim[v] = rng.getrandbits(W)

    def sig(l: int) -> int:
        return sim[-l] ^ mask if l < 0 else sim[l]

    cand: Dict[int, int] = {}         # normalized signature -> literal with it
    for v in range(1, top + 1):
        s0 = sig(v)
        cand.setdefault(s0 if not s0 & 1 else s0 ^ mask, v if not s0 & 1 else -v)
    strash: Dict[tuple, int] = {}     # structural hashing shared by both circuits
    stats = {"merges": 0, "merge_queries": 0}
    budget = 2000

    def implies(p: int, q: int) -> bool:
        """Prove p -> q (UNSAT of p & -q) within the budget; add it if proved."""
        stats["merge_queries"] += 1
        sv.conf_budget(budget)
        if sv.solve_limited(assumptions=[p, -q]) is not False:
            return False
        if drat:
            lemmas.append((proof_pos(), [-p, q]))
        sv.add_clause([-p, q])
        return True

    def encode(c, sweep: bool):
        nonlocal top
        x = list(shared)
        for lhs, p, q in c["ands"]:
            if lhs >> 1 != len(x):
                raise Reject("comb: AND gates not in topological order")
            lit = lambda l: -x[l >> 1] if l & 1 else x[l >> 1]  # noqa: E731
            pp, qq = sorted((lit(p), lit(q)))
            if (pp, qq) in strash:     # same AND of the same literals: same variable
                x.append(strash[(pp, qq)])
                continue
            top += 1
            n = top
            x.append(n)
            strash[(pp, qq)] = n
            add([-n, pp])
            add([-n, qq])
            add([n, -pp, -qq])
            sim[n] = sig(pp) & sig(qq)
            s0 = sim[n]
            key, ln = (s0, n) if not s0 & 1 else (s0 ^ mask, -n)
            r = cand.get(key)
            if r is None:
                cand[key] = ln
            elif sweep and implies(ln, r) and implies(r, ln):
                stats["merges"] += 1
        return lambda l: -x[l >> 1] if l & 1 else x[l >> 1]

    la, lb = encode(a, False), encode(b, True)
    sigs = [(l["next"], m["next"]) for l, m in zip(a["latches"], b["latches"])]
    sigs += list(zip(a["outputs"], b["outputs"]))
    todo = [(la(u), lb(v)) for u, v in sigs if la(u) != lb(v)]   # identical cones need no SAT
    if todo and drat:
        ors = []
        for u, v in todo:
            top += 1
            add([-top, u, v])
            add([-top, -u, -v])
            ors.append(top)
        add(ors)
        DRAT_STATS["queries"] += 1
        if sv.solve() is not False:
            raise Reject("comb: some next-state function or output differs")
        _drat_verify(cls, sv, lemmas, top, drat, "comb")
    elif todo:
        for u, v in todo:              # one incremental query per remaining pair
            top += 1
            sv.add_clause([-top, u, v])
            sv.add_clause([-top, -u, -v])
            DRAT_STATS["queries"] += 1
            if sv.solve(assumptions=[top]):
                raise Reject("comb: some next-state function or output differs")
    sv.delete()
    out = {"inputs": list(b["inputs"]), "latches": [(l["next"], l["init"]) for l in b["latches"]],
           "outputs": list(b["outputs"]), "ands": [tuple(t) for t in b["ands"]],
           "output_names": b.get("output_names")}
    return {"kind": "comb", "pairs": len(sigs), "sat_pairs": len(todo), **stats}, out


def _drat_verify(cls, sv, lemmas, nv: int, drat: str, what: str) -> None:
    """Splice the merge lemmas into the solver's proof at the positions where
    they were derived and let drat-trim verify the refutation of `cls`."""
    import subprocess
    import tempfile
    import pysolvers
    pysolvers.flushpr(sv.solver.prfp)
    sv.solver.prfile.seek(0)
    raw = sv.solver.prfile.read()
    with tempfile.TemporaryDirectory() as td:
        cnf, prf = os.path.join(td, "q.cnf"), os.path.join(td, "q.drat")
        with open(cnf, "w") as fh:
            fh.write(f"p cnf {nv} {len(cls)}\n")
            fh.writelines(" ".join(map(str, c)) + " 0\n" for c in cls)
        with open(prf, "w") as fh:
            prev = 0
            for pos, c in lemmas + [(len(raw), None)]:
                for line in raw[prev:pos].decode("ascii").splitlines():
                    if line.strip() and line.strip() != "0":   # drop empty clauses of assumption runs
                        fh.write(line + "\n")
                if c is not None:
                    fh.write(" ".join(map(str, c)) + " 0\n")
                prev = pos
            fh.write("0\n")
        r = subprocess.run([drat, cnf, prf, "-t", "3600"], capture_output=True, text=True)
    if "s VERIFIED" not in r.stdout:
        raise Reject(f"{what}: DRAT refutation not verified")
    DRAT_STATS["drat_verified"] += 1


def main() -> int:
    t0 = time.time()
    cert = json.load(open(sys.argv[1]))
    t1 = time.time()
    try:
        stats, circ = check_comb(cert) if cert.get("kind") == "comb" else check(cert)
    except Reject as e:
        print(json.dumps({"verdict": "REJECT", "reason": str(e),
                          "check_time": round(time.time() - t1, 3)}))
        return 1
    if len(sys.argv) > 2:
        write_aig(circ, sys.argv[2])
    stats.update(DRAT_STATS)
    stats.update({"verdict": "ACCEPT", "load_time": round(t1 - t0, 3),
                  "check_time": round(time.time() - t1, 3),
                  "cert_bytes": os.path.getsize(sys.argv[1]),
                  "out_latches": len(circ["latches"]), "out_ands": len(circ["ands"])})
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
