"""Guarded-cycle extraction from a sequential e-graph with CP-SAT.

An extraction picks one e-node per used e-class. Cycles are allowed only if
they pass through a register node (r0/r1): every combinational edge must go
from a higher to a strictly lower level (Leiserson-Saxe condition W2, i.e. no
combinational loop). Cost = AND count + w_reg * register count, counted on the
DAG (shared nodes are paid once). The original circuit is supplied as a hint,
so the result is never worse than the input under this cost.

Clock-period constraint (optional `period` = P): every chosen node gets an
arrival time in [0, P] in the unit-delay model (AND = 1, inverter = 0,
registers and inputs start at 0), with arrival(node) >= arrival(child) + d on
every combinational edge. So every register-to-register, input-to-register and
input-to-output path has at most P AND levels.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aiger  # noqa: E402

REG_OPS = ("r0", "r1")


def reachable(classes: Dict[int, list], roots: List[int]) -> List[int]:
    seen, stack = set(), list(roots)
    while stack:
        c = stack.pop()
        if c in seen:
            continue
        seen.add(c)
        for n in classes[c]:
            if n["op"].startswith("ph:"):
                continue
            stack.extend(n["children"])
    return sorted(seen)


def original_choice(classes: Dict[int, list], roots: List[int], live_set):
    """Rebuild the input circuit as an extraction (one 'orig' node per class)
    with consistent combinational levels; used as a complete solver hint."""
    pick: Dict[int, int] = {}
    stack = list(roots)
    while stack:
        c = stack.pop()
        if c in pick:
            continue
        ks = [k for k, n in enumerate(classes[c]) if n.get("orig")
              and not n["op"].startswith("ph:")
              and all(ch in live_set for ch in n["children"])]
        if not ks:
            return None
        pick[c] = ks[0]
        stack.extend(classes[c][ks[0]]["children"])
    levels: Dict[int, int] = {}
    state: Dict[int, int] = {}

    def level(c: int) -> int:
        # iterative DFS over combinational edges only
        todo = [(c, False)]
        while todo:
            cur, done = todo.pop()
            if cur in levels:
                continue
            n = classes[cur][pick[cur]]
            comb = [] if n["op"] in REG_OPS else n["children"]
            if not done:
                if state.get(cur) == 1:
                    raise RecursionError("combinational cycle in hint")
                state[cur] = 1
                todo.append((cur, True))
                todo.extend((ch, False) for ch in comb if ch not in levels)
            else:
                levels[cur] = 1 + max((levels[ch] for ch in comb), default=-1)
                state[cur] = 2
        return levels[c]

    try:
        for c in pick:
            level(c)
    except (RecursionError, KeyError):
        return None
    return pick, levels


def and_depth(classes, pick: Dict[int, int]) -> int:
    """Longest combinational path (AND levels) of an extraction."""
    arr: Dict[int, int] = {}

    def get(c: int) -> int:
        todo = [(c, False)]
        while todo:
            cur, done = todo.pop()
            if cur in arr:
                continue
            n = classes[cur][pick[cur]]
            comb = [] if n["op"] in REG_OPS else n["children"]
            if not done:
                todo.append((cur, True))
                todo.extend((ch, False) for ch in comb if ch not in arr)
            else:
                arr[cur] = max((arr[ch] for ch in comb), default=0) + (n["op"] == "and")
        return arr[c]

    return max((get(c) for c in pick), default=0)


def solution_cost(classes, pick: Dict[int, int], w_reg: float) -> float:
    cost = 0.0
    for c, k in pick.items():
        op = classes[c][k]["op"]
        cost += 1.0 if op == "and" else (w_reg if op in REG_OPS else 0.0)
    return cost


def extract(graph: dict, w_reg: float, time_limit: float, workers: int = 1,
            period: float = None, seed: int = 0):
    """`period`: None, an absolute AND-depth bound, or a negative number -f meaning
    f times the AND depth of the input circuit (e.g. -1.0 = no slower than input)."""
    from ortools.sat.python import cp_model

    classes = {c["id"]: c["nodes"] for c in graph["classes"]}
    roots = graph["roots"]
    live = reachable(classes, roots)
    live_set = set(live)
    m = cp_model.CpModel()
    y = {c: m.NewBoolVar(f"y{c}") for c in live}
    lev = {c: m.NewIntVar(0, len(live), f"l{c}") for c in live}
    x: Dict[Tuple[int, int], object] = {}
    cost_terms = []
    hint = {}
    orig_choice = original_choice(classes, roots, live_set)
    orig_depth = and_depth(classes, orig_choice[0]) if orig_choice else None
    P = None
    if period is not None:
        P = int(period) if period >= 0 else (int(-period * orig_depth) if orig_depth else None)
    arr = {c: m.NewIntVar(0, P, f"a{c}") for c in live} if P is not None else None
    for c in live:
        vs = []
        for k, n in enumerate(classes[c]):
            op = n["op"]
            if op.startswith("ph:"):
                continue  # placeholders are never extracted
            if any(ch not in live_set for ch in n["children"]):
                continue
            v = m.NewBoolVar(f"x{c}_{k}")
            x[(c, k)] = v
            vs.append(v)
            for ch in n["children"]:
                m.AddImplication(v, y[ch])
                if op not in REG_OPS:
                    if ch == c:
                        m.Add(v == 0)
                    else:
                        m.Add(lev[c] >= lev[ch] + 1).OnlyEnforceIf(v)
                        if arr is not None:
                            m.Add(arr[c] >= arr[ch] + (1 if op == "and" else 0)).OnlyEnforceIf(v)
            if op == "and":
                cost_terms.append((v, 1.0))
            elif op in REG_OPS:
                cost_terms.append((v, w_reg))
            hint[v] = 1 if n.get("orig") else 0
        if not vs:
            m.Add(y[c] == 0)
        else:
            m.Add(sum(vs) == y[c])
    for r in roots:
        m.Add(y[r] == 1)
    scale = 100
    obj_expr = sum(int(round(w * scale)) * v for v, w in cost_terms)
    m.Minimize(obj_expr)
    if orig_choice is not None:
        pick, levels = orig_choice
        for (c, k), v in x.items():
            m.AddHint(v, 1 if pick.get(c) == k else 0)
        for c in live:
            m.AddHint(y[c], 1 if c in pick else 0)
            m.AddHint(lev[c], levels.get(c, 0))
    else:
        for v, h in hint.items():
            m.AddHint(v, h)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = int(seed)
    feas_time = 0.0
    if P is not None and not (orig_choice is not None and orig_depth is not None
                              and orig_depth <= P):
        # tight period bound: the input circuit is not a feasible hint, so first look
        # for any extraction that meets the bound (no objective), then optimize from it
        m.ClearObjective()
        solver.parameters.max_time_in_seconds = time_limit * 0.4
        st0 = solver.Solve(m)
        feas_time = solver.WallTime()
        m.Minimize(obj_expr)
        if st0 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            m.ClearHints()
            for v in list(x.values()) + list(y.values()) + list(lev.values()) + \
                    (list(arr.values()) if arr else []):
                m.AddHint(v, solver.Value(v))
    solver.parameters.max_time_in_seconds = max(1.0, time_limit - feas_time)
    st = solver.Solve(m)
    orig_cost = solution_cost(classes, orig_choice[0], w_reg) if orig_choice else None
    info = {"status": solver.StatusName(st), "live_classes": len(live),
            "orig_cost": orig_cost, "solve_time": round(solver.WallTime(), 3),
            "orig_depth": orig_depth, "period": P, "feas_time": round(feas_time, 3)}
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        info["objective"] = solver.ObjectiveValue() / scale
        info["bound"] = solver.BestObjectiveBound() / scale
    orig_ok = orig_choice is not None and (P is None or (orig_depth is not None and orig_depth <= P))
    use_solver = st in (cp_model.OPTIMAL, cp_model.FEASIBLE) and \
        (not orig_ok or info["objective"] <= orig_cost + 1e-9)
    if use_solver:
        choice = {c: classes[c][k] for (c, k), v in x.items() if solver.Value(v)}
        info["source"] = "solver"
    elif orig_ok:
        # solver found nothing better within the limit: keep the input circuit
        choice = {c: classes[c][k] for c, k in orig_choice[0].items()}
        info["source"] = "fallback_original"
        info["objective"] = orig_cost
    else:
        return None, info
    info["depth"] = and_depth(classes, {c: classes[c].index(n) for c, n in choice.items()})
    return choice, info


def to_aig(choice: Dict[int, dict], roots: List[int], spec: aiger.Aig) -> aiger.Aig:
    """Turn the chosen nodes into an AIGER network (latches keep their init)."""
    pi_index = {name: k for k, name in enumerate(spec.input_names)}
    regs = [c for c, n in choice.items() if n["op"] in REG_OPS]
    reg_var = {c: 1 + spec.num_inputs + k for k, c in enumerate(regs)}
    lit: Dict[int, int] = {}
    ands: List[Tuple[int, int, int]] = []
    next_var = [1 + spec.num_inputs + len(regs)]

    def get(c: int) -> int:
        stack = [(c, False)]
        while stack:
            cur, expanded = stack.pop()
            if cur in lit:
                continue
            n = choice[cur]
            op = n["op"]
            if op in REG_OPS:
                lit[cur] = 2 * reg_var[cur]
                continue
            if op == "c0":
                lit[cur] = 0
                continue
            if op.startswith("pi:"):
                lit[cur] = 2 * (1 + pi_index[op[3:]])
                continue
            if not expanded:
                stack.append((cur, True))
                for ch in n["children"]:
                    if ch not in lit:
                        stack.append((ch, False))
                continue
            if op == "not":
                lit[cur] = lit[n["children"][0]] ^ 1
            elif op == "and":
                a, b = lit[n["children"][0]], lit[n["children"][1]]
                v = next_var[0]
                next_var[0] += 1
                ands.append((2 * v, max(a, b), min(a, b)))
                lit[cur] = 2 * v
            else:
                raise ValueError(op)
        return lit[c]

    outs = [get(r) for r in roots]
    latches = []
    for c in regs:
        n = choice[c]
        nxt = get(n["children"][0])
        latches.append((nxt, 1 if n["op"] == "r1" else 0))
    res = aiger.Aig(num_inputs=spec.num_inputs, latches=latches, outputs=outs,
                    ands=ands, input_names=list(spec.input_names),
                    latch_names=[f"L{k}" for k in range(len(regs))],
                    output_names=list(spec.output_names))
    return res


if __name__ == "__main__":
    g = json.load(open(sys.argv[1]))
    spec = aiger.read_aiger(sys.argv[2])
    ch, info = extract(g, float(sys.argv[4]) if len(sys.argv) > 4 else 3.0, 30)
    print(info)
    if ch is not None:
        aiger.write_aiger(to_aig(ch, g["roots"], spec), sys.argv[3])
