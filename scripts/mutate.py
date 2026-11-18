"""Stage 4: mutation testing of the certificate checker.

Takes a sample of accepted SeqCert certificates and applies random corruptions
(wrong rule name, retargeted or dropped step, flipped initial value, swapped
extraction choice, tampered invariant, rewired table node, injected union).
Every mutant is checked by scripts/certcheck.py. A mutant may legitimately be
accepted (e.g. a dropped step that was redundant); then the circuit the checker
certifies is compared with the circuit the certificate claims to start from,
with dsec. An accepted mutant whose certified circuit is NOT equivalent would
be a soundness bug of the checker. Output: stage4_mutation.csv.
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import certcheck as cc  # noqa: E402
from common import RESULTS, WORK, jobs_default, load_config, log, parallel_map, verify, \
    write_csv  # noqa: E402

KINDS = ["rule_rename", "step_retarget", "step_drop", "init_flip", "choice_swap",
         "invariant_tamper", "table_rewire", "union_inject"]


def mutate(cert: dict, kind: str, rng: random.Random):
    c = copy.deepcopy(cert)
    steps, table = c["steps"], c["table"]
    rules = [k for k, s in enumerate(steps) if s[2] in cc.RULES]
    names = list(cc.RULES)
    if kind == "rule_rename" and rules:
        k = rng.choice(rules)
        steps[k][2] = rng.choice([n for n in names if n != steps[k][2]])
    elif kind == "step_retarget" and steps:
        k = rng.randrange(len(steps))
        steps[k][1] = rng.randrange(len(table))
    elif kind == "step_drop" and steps:
        del steps[rng.randrange(len(steps))]
    elif kind == "init_flip" and c["circuit"]["latches"]:
        l = rng.choice(c["circuit"]["latches"])
        l["init"] ^= 1
    elif kind == "choice_swap" and c["choice"]:
        k = rng.randrange(len(c["choice"]))
        op = table[c["choice"][k]][0]
        same = [t for t, (o, _) in enumerate(table) if o == op and t != c["choice"][k]]
        if not same:
            return None
        c["choice"][k] = rng.choice(same)
    elif kind == "invariant_tamper" and c.get("invariant"):
        k = rng.randrange(len(c["invariant"]))
        nv = 1 + len(c["circuit"]["inputs"]) + len(c["circuit"]["latches"]) + len(c["circuit"]["ands"])
        c["invariant"][k][rng.randrange(2)] = rng.randrange(2 * nv)
    elif kind == "table_rewire":
        cand = [t for t, (o, ch) in enumerate(table) if ch and t > 1]
        if not cand:
            return None
        t = rng.choice(cand)
        ch = list(table[t][1])
        ch[rng.randrange(len(ch))] = rng.randrange(t)
        table[t][1] = ch
    elif kind == "union_inject":
        i, j = rng.randrange(len(table)), rng.randrange(len(table))
        steps.insert(rng.randrange(len(steps) + 1), [i, j, rng.choice(names)])
    else:
        return None
    return c


def circ_to_aig(circ: dict, path: str) -> None:
    cc.write_aig({"inputs": circ["inputs"], "latches": [(l["next"], l["init"]) for l in circ["latches"]],
                  "outputs": circ["outputs"], "ands": [tuple(a) for a in circ["ands"]],
                  "output_names": circ.get("output_names")}, path)


def run_cert(task: dict) -> list:
    cert = json.load(open(task["path"]))
    rng = random.Random(task["seed"])
    base = os.path.join(task["tmp"], os.path.basename(task["path"]).replace(".cert.json", ""))
    claim = base + ".claim.aig"
    rows = []
    for m in range(task["n"]):
        kind = KINDS[m % len(KINDS)]
        mut = mutate(cert, kind, rng)
        row = {"certificate": os.path.basename(task["path"]), "kind": kind, "mutant": m}
        if mut is None:
            row["verdict"] = "NOT_APPLICABLE"
            rows.append(row)
            continue
        cc.DRAT_STATS.update({"queries": 0, "drat_verified": 0})
        try:
            _, out = cc.check(mut)
            row["verdict"] = "ACCEPT"
        except cc.Reject as e:
            row["verdict"] = "REJECT"
            row["reason"] = str(e)[:120]
        except Exception as e:     # malformed mutant crashing the checker counts as rejected
            row["verdict"] = "REJECT"
            row["reason"] = f"error: {type(e).__name__}"
        if row["verdict"] == "ACCEPT":
            # accepted: the certified circuit must equal the circuit the mutant claims
            outp = f"{base}.m{m}.aig"
            cc.write_aig(out, outp)
            circ_to_aig(mut["circuit"], claim)
            v = verify(claim, outp, "dsec", task["timeout"])
            row["followup"] = v["status"]
            os.remove(outp)
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="quick")
    ap.add_argument("--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    cfg = load_config(args.config)
    s4 = cfg.get("stage4")
    if not s4:
        log("stage4: not configured, skipped")
        return
    tmp = os.path.join(WORK, args.config, "stage4")
    os.makedirs(tmp, exist_ok=True)
    pool = sorted(p for p in glob.glob(os.path.join(WORK, args.config, "stage2", "*.cert.json"))
                  if s4.get("ruleset", "comb+retime+ind") + ".cert.json" in os.path.basename(p))
    rng = random.Random(cfg.get("seed", 2027))
    pick = sorted(rng.sample(pool, min(len(pool), s4["certificates"])))
    log(f"stage4: {len(pick)} certificates x {s4['mutants']} mutants")
    tasks = [{"path": p, "n": s4["mutants"], "seed": k, "tmp": tmp,
              "timeout": s4.get("verify_timeout", 300)} for k, p in enumerate(pick)]
    rows = [r for rs in parallel_map(run_cert, tasks, args.jobs, "stage4")
            if isinstance(rs, list) for r in rs]
    write_csv(os.path.join(RESULTS, args.config, "stage4_mutation.csv"), rows)
    log("stage4 done")


if __name__ == "__main__":
    main()
