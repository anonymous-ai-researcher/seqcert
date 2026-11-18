"""Replays the certificate chain of a three-round SeqCert run on ISCAS89 s27 (all-zero reset state)
with the independent checker, then shows what the checker says about tampered certificates.

  python examples/s27/demo.py          (from the repository root; needs python-sat)
"""
import copy, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import aiger  # noqa: E402  (reader of AIGER files, used only to compare circuits below)

CHECKER = os.path.join(ROOT, "scripts", "certcheck.py")
TMP = tempfile.mkdtemp()


def check(cert_path):
    """Run the checker in its own process; returns (report, path of the circuit it wrote)."""
    out = os.path.join(TMP, os.path.basename(cert_path) + ".aig")
    r = subprocess.run([sys.executable, CHECKER, cert_path, out], capture_output=True, text=True)
    return json.loads(r.stdout.strip().splitlines()[-1]), out


def circuit(path):
    a = aiger.read_aiger(path)
    return {"inputs": a.input_names, "latches": [{"init": i, "next": n} for n, i in a.latches],
            "outputs": a.outputs, "ands": [list(t) for t in a.ands]}


def same(c, d):
    return all(c[k] == d[k] for k in ("inputs", "latches", "outputs", "ands"))


def show(name, rep):
    if rep["verdict"] == "ACCEPT":
        extra = f"{rep.get('steps', '-')} steps" if "steps" in rep else "resynthesis step"
        print(f"  {name:<18} ACCEPT   {extra}, checked in {rep['check_time']} s")
    else:
        print(f"  {name:<18} REJECT   {rep['reason'][:88]}")


print("1. Certificate chain: s27.aig -> round 1 -> dc2 -> round 2 -> dc2 -> round 3 -> dc2 -> result.aig\n")
prev = circuit(os.path.join(HERE, "s27.aig"))
ok = True
for rd in (1, 2, 3):
    cert = json.load(open(os.path.join(HERE, f"round{rd}.cert.json")))
    link = same(cert["circuit"], prev)
    rep, written = check(os.path.join(HERE, f"round{rd}.cert.json"))
    show(f"round{rd}.cert.json", rep)
    print(f"  {'':<18} its input circuit is the circuit of the previous step: {link}")
    comb = json.load(open(os.path.join(HERE, f"round{rd}.dc2.json")))
    w = circuit(written)
    if same(comb["circuit"], w):
        print(f"  {'':<18} the dc2 step starts from the circuit the checker just wrote: True")
    else:
        # last round: the pipeline passes the extracted circuit through ABC `strash; scleanup` first
        print(f"  {'':<18} the dc2 step starts from round{rd}.cleaned.aig (ABC strash; scleanup of the extraction),")
        print(f"  {'':<18} which the pipeline compares with the checker's circuit by dsec (cert_same_as_output)")
    rep2, written2 = check(os.path.join(HERE, f"round{rd}.dc2.json"))
    show(f"round{rd}.dc2.json", rep2)
    ok &= link and rep["verdict"] == "ACCEPT" and rep2["verdict"] == "ACCEPT"
    prev = circuit(written2)
final = same(prev, circuit(os.path.join(HERE, "result.aig")))
print(f"\n  result.aig is the circuit written by the checker for the last dc2 step: {final}")
a, b = aiger.read_aiger(os.path.join(HERE, "s27.aig")), aiger.read_aiger(os.path.join(HERE, "result.aig"))
print(f"  s27.aig: {len(a.latches)} registers, {len(a.ands)} AND vertices   result.aig: {len(b.latches)} registers, {len(b.ands)} AND vertices")

print("\n2. Tampered copies of round1.cert.json\n")
base = json.load(open(os.path.join(HERE, "round1.cert.json")))
RULES = sorted({s[2] for s in base["steps"] if ":" not in s[2]})


def tampered(name, fn):
    c = copy.deepcopy(base)
    fn(c)
    p = os.path.join(TMP, name + ".json")
    json.dump(c, open(p, "w"))
    rep, _ = check(p)
    show(name, rep)
    return rep["verdict"]


def flip_init(c):               # claim a different reset state of the input circuit
    c["circuit"]["latches"][0]["init"] ^= 1


def rename_rule(c):             # justify a merge by another rule of the library
    k = next(i for i, s in enumerate(c["steps"]) if ":" not in s[2])
    c["steps"][k][2] = next(r for r in RULES if r != c["steps"][k][2])


def false_merge(c):             # merge the constant 0 with the first primary input
    c["steps"].insert(0, [0, 1, RULES[0]])


def swap_choice(c):             # select the constant 0 instead of the e-node of an output
    c["choice"][0] = 0


v = [tampered("wrong reset state", flip_init), tampered("renamed rule", rename_rule),
     tampered("false merge", false_merge), tampered("swapped e-node", swap_choice)]
ok &= final and all(x == "REJECT" for x in v)
print("\nDEMO:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
