"""Decide stream validity of every seqegg rewrite rule (Lemma 2 of the paper).

A rule l -> r over {and, not, r0, r1, c0} with pattern variables is a stream
identity iff it holds at times t = 0..D for all variable streams, where D is
the maximal register nesting depth in l or r. We check this by brute force
over all 0/1 prefixes of length D+1 of every variable stream.
Rules are parsed from seqegg/src/main.rs so the check covers exactly the
rules the tool applies.
"""
from __future__ import annotations

import itertools
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse(s: str):
    toks = s.replace("(", " ( ").replace(")", " ) ").split()

    def rec(i):
        if toks[i] == "(":
            op = toks[i + 1]
            i += 2
            args = []
            while toks[i] != ")":
                a, i = rec(i)
                args.append(a)
            return (op, *args), i + 1
        return toks[i], i + 1

    t, _ = rec(0)
    return t


def depth(t) -> int:
    if isinstance(t, str):
        return 0
    op, *args = t
    d = max((depth(a) for a in args), default=0)
    return d + (1 if op in ("r0", "r1") else 0)


def vars_of(t, acc=None):
    acc = set() if acc is None else acc
    if isinstance(t, str):
        if t.startswith("?"):
            acc.add(t)
    else:
        for a in t[1:]:
            vars_of(a, acc)
    return acc


def ev(t, env, time: int) -> int:
    if isinstance(t, str):
        if t == "c0":
            return 0
        return env[t][time]
    op, *args = t
    if op == "and":
        return ev(args[0], env, time) & ev(args[1], env, time)
    if op == "not":
        return 1 - ev(args[0], env, time)
    if op in ("r0", "r1"):
        if time == 0:
            return 1 if op == "r1" else 0
        return ev(args[0], env, time - 1)
    raise ValueError(op)


def valid(lhs, rhs):
    d = max(depth(lhs), depth(rhs))
    vs = sorted(vars_of(lhs) | vars_of(rhs))
    for bits in itertools.product((0, 1), repeat=len(vs) * (d + 1)):
        env = {v: bits[k * (d + 1):(k + 1) * (d + 1)] for k, v in enumerate(vs)}
        for t in range(d + 1):
            if ev(lhs, env, t) != ev(rhs, env, t):
                return False, {"time": t, "env": env}
    return True, None


def main() -> None:
    src = open(os.path.join(ROOT, "seqegg", "src", "main.rs")).read()
    rules = re.findall(r'rewrite!\("([^"]+)";\s*"([^"]+)"\s*=>\s*"([^"]+)"\)', src, re.S)
    bad_aware = 0
    print(f"{'rule':12s} {'D':>2s}  result")
    for name, l, r in rules:
        ok, cex = valid(parse(l), parse(r))
        tag = "VALID" if ok else f"INVALID (t={cex['time']}, {cex['env']})"
        print(f"{name:12s} {max(depth(parse(l)), depth(parse(r))):>2d}  {tag}")
        if not ok and not name.startswith("ag-"):
            bad_aware += 1
    n_ag = sum(1 for n, _, _ in rules if n.startswith("ag-"))
    print(f"\n{len(rules) - n_ag} init-aware rules, {bad_aware} invalid; "
          f"{n_ag} init-agnostic ablation rules (expected to include invalid ones)")
    # the certificate checker carries its own copy of the rule library: it must be
    # exactly the init-aware rule set validated above
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import certcheck
    engine = {n: (l, r) for n, l, r in rules if not n.startswith("ag-")}
    same = engine == dict(certcheck.RULES)
    print(f"certificate checker rule library identical to the engine's init-aware rules: "
          f"{'YES' if same else 'NO'} ({len(certcheck.RULES)} rules)")
    sys.exit(1 if bad_aware or not same else 0)


if __name__ == "__main__":
    main()
