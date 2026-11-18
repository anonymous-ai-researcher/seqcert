"""Register-weight sensitivity: config `wsens` = `full` stage 2 restricted to
SeqCert (comb+retime+ind, 3 rounds) with w_reg in {1, 3, 4.25, 5.67}, without a bound and
under the 0.7x clock-period bound. w_reg = 3 is rerun as well, so that every weight runs on
the same machine under the same load (results/full stays the reference of the paper).

  4.25 = NanGate 45 nm DFF_X1 / AND2_X1 area (4.522 / 1.064)
  5.67 = NanGate 45 nm DFF_X1 / NAND2_X1 area (4.522 / 0.798)
  3    = the paper setting (rerun here for a same-machine comparison)
  1    = a register costs as much as one AND

SEC engines are skipped (not needed for this question); every run is still verified by
dsec (+ pdr, + BMC for NEQ) and certified by the independent checker, exactly as in the main runs.

  python scripts/make_wsens_config.py [--base full] [--name wsens]
"""
import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEIGHTS = (1.0, 3.0, 4.25, 5.67)
PERIODS = (None, 0.7)

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="full")
ap.add_argument("--name", default="wsens")
a = ap.parse_args()

c = json.load(open(os.path.join(ROOT, "config", f"{a.base}.json")))
c["description"] = f"register-weight sensitivity (w_reg in {list(WEIGHTS)}) on {a.base}"
s2 = c["stage2"]
abl = []
for w in WEIGHTS:
    for p in PERIODS:
        t = {"name": f"w_reg:{w:g}", "ruleset": "comb+retime+ind", "overrides": {"w_reg": w}}
        if p is not None:
            t["period"] = p
        abl.append(t)
s2.update({"rulesets": [], "agnostic_ablation": False, "seed_flow": None, "periods": [],
           "sec_engines": [], "ablations": abl})
for k in ("stage1", "stage3", "stage3_yosys", "stage4", "stage4_drat"):
    c.pop(k, None)
json.dump(c, open(os.path.join(ROOT, "config", f"{a.name}.json"), "w"), indent=1)
n = len(s2["circuits"]) * len(c.get("init_modes", s2.get("init_modes", []))) * len(abl)
print(f"config/{a.name}.json: {len(abl)} variants x {len(s2['circuits'])} circuits "
      f"x {len(s2['init_modes'])} reset modes = {len(abl) * len(s2['circuits']) * len(s2['init_modes'])} runs")
