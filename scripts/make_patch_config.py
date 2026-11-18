"""Configurations of the second run (run_second.sh).

`big` = `full` restricted to the nine large designs that the first run left without
inductive merges (limit of 600 s for the invariant); stages 3c, 4 and 4b are not part
of it (they are rerun on `full` directly).
`pabl` = clock-period-bounded extraction without retiming rules on all circuits."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AFFECTED = ["iscas99-b17", "iscas99-b18", "iscas99-b19", "iwls05-ac97_ctrl", "iwls05-ethernet",
            "iwls05-mem_ctrl", "iwls05-pci", "iwls05-tv80", "iwls05-wb_conmax"]

c = json.load(open(os.path.join(ROOT, "config", "full.json")))
keep = [x for x in AFFECTED if x in c["circuits"]]
c["description"] = "second run: rerun of " + ", ".join(keep)
c["circuits"] = keep
c["stage2"]["circuits"] = [x for x in c["stage2"].get("circuits", keep) if x in keep]
c["stage2"]["ablations"] = [a for a in c["stage2"].get("ablations", []) if "circuits" not in a]
c["stage3"]["circuits"] = ["iscas99-b19"]          # stage 3 is rerun only for b19 (its AIG was unreadable by ABC in the first run)
for k in ("stage3_yosys", "stage4", "stage4_drat"):
    c.pop(k, None)
json.dump(c, open(os.path.join(ROOT, "config", "big.json"), "w"), indent=1)
print("config/big.json:", ", ".join(keep))

# period ablation on all circuits: clock-period-constrained extraction without retiming rules
p = json.load(open(os.path.join(ROOT, "config", "full.json")))
p["description"] = "second run: clock-period-constrained extraction without retiming rules"
s2 = p["stage2"]
s2.update({"rulesets": [], "agnostic_ablation": False, "seed_flow": None, "periods": [],
           "ablations": [{"name": "abl:no retiming rules", "ruleset": "comb+ind", "period": f}
                         for f in (0.85, 0.7)]})
for k in ("stage3", "stage3_yosys", "stage4", "stage4_drat"):
    p.pop(k, None)
json.dump(p, open(os.path.join(ROOT, "config", "pabl.json"), "w"), indent=1)
print("config/pabl.json: period ablation on", len(s2["circuits"]), "circuits")
