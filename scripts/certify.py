"""Certificate emitter (untrusted): turns the merge history written by seqegg and
the extractor's choice into a certificate for scripts/certcheck.py.

egg records which unions were justified by which rule, but not in a global
order. The emitter replays them with the checker's own congruence closure and
emits each union as soon as it is justified by the unions emitted before it,
until a fixpoint. Unions that are never justified are dropped (the checker will
reject the certificate if the extraction depended on them).
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Dict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import certcheck as cc  # noqa: E402


def order_steps(table, unions, circ):
    cl = cc.Closure(table)
    var, latch_def, _, litf = cc.input_circuit(circ, table)
    inv_nodes = [(litf(a), litf(b)) for a, b in circ.get("merges") or []]
    c0 = var[0]
    pending = [(int(i), int(j), r) for i, j, r in unions]
    steps = []
    passes = 0
    while pending:
        passes += 1
        rest = []
        for i, j, r in pending:
            if (r.startswith("latch:") and cc.def_ok(cl, i, j, int(r[6:]), latch_def)) or \
                    (r.startswith("ind:") and cc.pair_ok(cl, i, j, *inv_nodes[int(r[4:])])) or \
                    (r in cc.PATTERNS and cc.step_ok(cl, i, j, r, c0)):
                steps.append([i, j, r])
                cl.union(i, j)
            else:
                rest.append((i, j, r))
        if len(rest) == len(pending):
            break
        pending = rest
    return steps, len(pending), passes


def emit(circ: dict, history_path: str, graph: dict, choice: Dict[int, dict]) -> dict:
    """Build the certificate dict; `choice` maps class index -> chosen e-node (graph JSON)."""
    t0 = time.time()
    h = json.load(open(history_path))
    table = cc.load_table(h["table"])
    cls = h["class"]
    key = {}
    for t, (op, ch) in enumerate(table):
        key.setdefault((cls[t], op, tuple(cls[c] for c in ch)), t)
    ids = []
    for c, n in choice.items():
        k = (c, n["op"], tuple(n["children"]))
        if k not in key:
            raise RuntimeError(f"chosen node {k} has no table entry")
        ids.append(key[k])
    steps, dropped, passes = order_steps(table, h["unions"], circ)
    cert = {"circuit": {k: v for k, v in circ.items() if k != "merges"}, "table": h["table"],
            "steps": steps, "choice": ids, "invariant": circ.get("merges") or []}
    info = {"emit_time": round(time.time() - t0, 3), "unions": len(h["unions"]),
            "dropped": dropped, "passes": passes}
    return cert, info


if __name__ == "__main__":
    # certify.py <in.json> <history.json> <graph.json> <choice.json> <cert.json>
    circ = json.load(open(sys.argv[1]))
    g = json.load(open(sys.argv[3]))
    ch = {int(k): v for k, v in json.load(open(sys.argv[4])).items()}
    cert, info = emit(circ, sys.argv[2], g, ch)
    json.dump(cert, open(sys.argv[5], "w"))
    print(info)
