"""Inductive signal correspondence (van Eijk) on an AIG with explicit initial values.

Finds pairs of signals that are equal (up to complement) in every cycle from
reset, proved by 1-step induction:
  base: in the reset state, every pair is equal for all inputs;
  step: if every pair is equal in a cycle, every pair is equal in the next one.
Candidates come from random simulation from reset; counterexamples of the two
SAT checks refine them until both checks are UNSAT. The proved relation is
passed to the e-graph as merges and recorded in the certificate, where the
checker re-proves base and step itself (certcheck.check_invariant).

Literals are AIGER literals (2*var + phase). Output: list of [a, b] meaning
stream(a) == stream(b) from reset.
"""
from __future__ import annotations

import random
import time
from typing import Dict, List, Tuple

import aiger


def simulate_words(aig: aiger.Aig, cycles: int, width: int, seed: int,
                   start=None) -> List[List[int]]:
    """Bit-parallel simulation: value[v] per cycle as `width`-bit ints, from reset
    or from the register values `start` (0/1 per latch, same in every bit)."""
    rng = random.Random(seed)
    mask = (1 << width) - 1
    nv = aig.max_var + 1
    ni = aig.num_inputs
    if start is None:
        state = [mask if i == 1 else 0 for _, i in aig.latches]
    else:
        state = [mask if b else 0 for b in start]
    trace = [[] for _ in range(nv)]
    for _ in range(cycles):
        val = [0] * nv
        for k in range(ni):
            val[1 + k] = rng.getrandbits(width)
        for k in range(len(aig.latches)):
            val[1 + ni + k] = state[k]

        def lit(x: int) -> int:
            v = val[x >> 1]
            return v ^ mask if x & 1 else v

        for a, b, c in aig.ands:
            val[a >> 1] = lit(b) & lit(c)
        state = [lit(n) for n, _ in aig.latches]
        for v in range(nv):
            trace[v].append(val[v])
    return trace


class Cnf:
    """Two time frames of the AIG: frame 0 has free state, frame 1 follows it."""

    def __init__(self, aig: aiger.Aig, frames: int, init: bool):
        self.aig = aig
        self.nv = aig.max_var + 1
        self.clauses: List[List[int]] = []
        self.top = 0
        self.x = []  # x[f][v] = CNF var of AIG var v in frame f (0 for constant)
        ni = aig.num_inputs
        for f in range(frames):
            xs = [0] * self.nv
            for v in range(1, self.nv):
                self.top += 1
                xs[v] = self.top
            self.x.append(xs)
            # constant false: CNF var 1 reserved? use explicit unit on a fresh var
        self.top += 1
        self.false = self.top
        self.clauses.append([-self.false])
        for f in range(frames):
            for a, b, c in aig.ands:
                o, p, q = self.x[f][a >> 1], self.lit(f, b), self.lit(f, c)
                self.clauses += [[-o, p], [-o, q], [o, -p, -q]]
            if f > 0:
                for k, (n, _) in enumerate(aig.latches):
                    s, d = self.x[f][1 + ni + k], self.lit(f - 1, n)
                    self.clauses += [[-s, d], [s, -d]]
        if init:
            for k, (_, i) in enumerate(aig.latches):
                s = self.x[0][1 + ni + k]
                self.clauses.append([s] if i == 1 else [-s])

    def lit(self, f: int, x: int) -> int:
        v = self.x[f][x >> 1] if x >> 1 else self.false
        return -v if x & 1 else v

    def new(self) -> int:
        self.top += 1
        return self.top


def eq_clauses(a: int, b: int, act: int) -> List[List[int]]:
    """act -> (a <-> b)."""
    return [[-act, -a, b], [-act, a, -b]]


def diff_clauses(a: int, b: int, z: int) -> List[List[int]]:
    """z -> (a xor b)."""
    return [[-z, a, b], [-z, -a, -b]]


def classes_from_sim(aig: aiger.Aig, cycles: int, width: int, seed: int,
                     latches_only: bool = False):
    trace = simulate_words(aig, cycles, width, seed)
    mask = (1 << width) - 1
    ni = aig.num_inputs
    groups: Dict[tuple, List[Tuple[int, int]]] = {}
    last = 1 + ni + len(aig.latches) if latches_only else aig.max_var + 1
    cand = [0] + list(range(1 + ni, last))  # constant, latches (and ANDs)
    for v in cand:
        sig = tuple(trace[v])
        ph = sig[0] & 1
        if ph:
            sig = tuple(w ^ mask for w in sig)
        groups.setdefault(sig, []).append((v, ph))
    return [g for g in groups.values() if len(g) > 1]


def refine_trace(classes, trace, width) -> list:
    """Split classes by simulation words (all cycles, all bits)."""
    mask = (1 << width) - 1
    out = []
    for cl in classes:
        parts: Dict[tuple, list] = {}
        for v, ph in cl:
            sig = tuple(w ^ mask if ph else w for w in trace[v])
            parts.setdefault(sig, []).append((v, ph))
        out += [p for p in parts.values() if len(p) > 1]
    return out


def refine(classes, values) -> list:
    """Split classes by a concrete assignment values[v] in {0, 1}."""
    out = []
    for cl in classes:
        parts: Dict[int, list] = {}
        for v, ph in cl:
            parts.setdefault(values[v] ^ ph, []).append((v, ph))
        out += [p for p in parts.values() if len(p) > 1]
    return out


def prove(aig: aiger.Aig, cycles: int = 64, width: int = 256, seed: int = 1,
          time_limit: float = 600.0, solver_name: str = "cd153", latches_only: bool = False):
    from pysat.solvers import Solver
    t0 = time.time()
    classes = classes_from_sim(aig, cycles, width, seed, latches_only)
    info = {"sim_classes": len(classes), "sim_pairs": sum(len(c) - 1 for c in classes)}
    rounds = {"base": 0, "step": 0}
    for phase, frames, init, chk in (("base", 1, True, 0), ("step", 2, False, 1)):
        cnf = Cnf(aig, frames, init)
        s = Solver(name=solver_name, bootstrap_with=cnf.clauses)
        top = cnf.top
        # activation/difference variables are created once per candidate pair and
        # reused across refinement rounds (only the assumptions change); the
        # fixpoint is the unique greatest inductive relation, so this changes speed only
        act: Dict[Tuple[int, int], int] = {}
        dif: Dict[Tuple[int, int], int] = {}
        while classes:
            if time.time() - t0 > time_limit:
                s.delete()
                info.update({"status": "TIMEOUT", "rounds": rounds,
                             "time": round(time.time() - t0, 2)})
                return [], info
            assume = []
            ors = []
            for cl in classes:
                r, rp = cl[0]
                for v, ph in cl[1:]:
                    lr, lv = 2 * r + rp, 2 * v + ph
                    key = (lv, lr)
                    if phase == "step":
                        if key not in act:
                            top += 1
                            s.append_formula(eq_clauses(cnf.lit(0, lv), cnf.lit(0, lr), top))
                            act[key] = top
                        assume.append(act[key])
                    if key not in dif:
                        top += 1
                        s.append_formula(diff_clauses(cnf.lit(chk, lv), cnf.lit(chk, lr), top))
                        dif[key] = top
                    ors.append(dif[key])
            top += 1
            s.add_clause([-top] + ors)
            assume.append(top)
            rounds[phase] += 1
            if not s.solve(assumptions=assume):
                break
            model = s.get_model()
            pos = set(x for x in model if x > 0)
            values = [0] + [1 if cnf.x[chk][v] in pos else 0 for v in range(1, cnf.nv)]
            classes = refine(classes, values)
            if phase == "step" and classes:
                # simulate forward from the counterexample's next state: one SAT call
                # then refutes many candidates at once (still only removes candidates)
                ni = aig.num_inputs
                st = [values[1 + ni + k] for k in range(len(aig.latches))]
                classes = refine_trace(classes, simulate_words(aig, 4, 64, rounds["step"], st), 64)
        s.delete()
    pairs = []
    for cl in classes:
        r, rp = cl[0]
        for v, ph in cl[1:]:
            pairs.append([2 * v + ph, 2 * r + rp])
    info.update({"status": "OK", "pairs": len(pairs), "classes": len(classes),
                 "rounds": rounds, "time": round(time.time() - t0, 2)})
    return pairs, info


def prove_staged(aig: aiger.Aig, time_limit: float = 600.0, latch_time_limit: float = 1200.0):
    """Signal correspondence over all nodes (as before, same budget); if that does
    not reach a fixpoint in time, register correspondence (candidates: registers
    and the constant only, as ABC's lcorr) with its own budget. Both results are
    inductive invariants that the checker re-proves; the second is only weaker."""
    pairs, info = prove(aig, time_limit=time_limit)
    if info.get("status") == "OK":
        return pairs, info
    lpairs, linfo = prove(aig, time_limit=latch_time_limit, latches_only=True)
    linfo["node_level"] = info.get("status")
    linfo["time"] = round(info.get("time", 0) + linfo.get("time", 0), 2)
    if linfo.get("status") == "OK":
        linfo["status"] = "OK_LATCH"
    return lpairs, linfo


if __name__ == "__main__":
    import json
    import sys
    a = aiger.read_aiger(sys.argv[1])
    p, i = prove(a)
    print(json.dumps(i))
