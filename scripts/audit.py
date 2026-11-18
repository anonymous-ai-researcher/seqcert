"""Semantic audit of a sequential e-graph by stream simulation.

Every e-class should denote ONE Boolean stream from the initial state. We
simulate W random input patterns (bit-parallel, Python ints) for T cycles:
at each cycle a class value is computed from any of its e-nodes whose inputs
are known (combinational children at the same cycle, register children at
the previous cycle). If two computable e-nodes of the same class disagree at
some cycle, the e-graph contains an unsound union, and we report a witness.
Rules that respect initial values can never trigger this; init-agnostic
retiming rules can.
"""
from __future__ import annotations

import random
from typing import Dict, List, Optional

REG = ("r0", "r1")


def audit(graph: dict, cycles: int = 32, width: int = 64, seed: int = 1) -> dict:
    rng = random.Random(seed)
    mask = (1 << width) - 1
    classes = {c["id"]: c["nodes"] for c in graph["classes"]}
    pis = sorted({n["op"] for ns in classes.values() for n in ns if n["op"].startswith("pi:")})
    prev: Dict[int, int] = {}
    conflicts = set()
    witness: Optional[dict] = None
    known_total = 0
    for t in range(cycles):
        pi_val = {p: rng.getrandbits(width) for p in pis}
        cur: Dict[int, int] = {}
        changed = True
        while changed:
            changed = False
            for c, nodes in classes.items():
                for n in nodes:
                    op, ch = n["op"], n["children"]
                    if op.startswith("ph:"):
                        continue
                    if op == "c0":
                        v = 0
                    elif op.startswith("pi:"):
                        v = pi_val[op]
                    elif op in REG:
                        if t == 0:
                            v = mask if op == "r1" else 0
                        elif ch[0] in prev:
                            v = prev[ch[0]]
                        else:
                            continue
                    elif op == "not":
                        if ch[0] not in cur:
                            continue
                        v = cur[ch[0]] ^ mask
                    elif op == "and":
                        if ch[0] not in cur or ch[1] not in cur:
                            continue
                        v = cur[ch[0]] & cur[ch[1]]
                    else:
                        continue
                    if c not in cur:
                        cur[c] = v
                        changed = True
                    elif cur[c] != v:
                        conflicts.add(c)
                        if witness is None:
                            witness = {"cycle": t, "class": c, "op": op}
        known_total += len(cur)
        prev = cur
    return {"audit_conflict_classes": len(conflicts), "audit_witness": witness,
            "audit_known_frac": round(known_total / max(1, cycles * len(classes)), 3)}
