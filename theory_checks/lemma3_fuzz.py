"""Fuzz test of the check of resynthesis certificates (kind "comb", Lemma 3): random circuit A, target B that
is either a restructured copy of A or an independent random circuit with the same inputs, registers and
initial values. Every accepted pair is compared by exact product-machine traversal.
Usage: python lemma3_fuzz.py <dir with certcheck.py> <number of pairs>"""
import sys, random, collections
sys.path.insert(0, sys.argv[1]); import certcheck as cc
sys.argv=[sys.argv[0],sys.argv[1],'0']
import thm3_fuzz as F

def restructure(rnd,a):
    """equivalent copy: AND inputs swapped, some gates duplicated through x = x AND x"""
    ni,nl=len(a["inputs"]),len(a["latches"]); base=1+ni+nl; m={v:2*v for v in range(base)}; ands=[]
    def lit(l): return m[l>>1]^(l&1)
    for lhs,p,q in a["ands"]:
        p2,q2=lit(p),lit(q)
        if rnd.random()<0.5: p2,q2=q2,p2
        v=base+len(ands); ands.append([2*v,p2,q2]); cur=2*v
        if rnd.random()<0.3:
            v=base+len(ands); ands.append([2*v,cur,cur]); cur=2*v
        m[lhs>>1]=cur
    return {"inputs":list(a["inputs"]),"latches":[{"init":l["init"],"next":lit(l["next"])} for l in a["latches"]],
            "outputs":[lit(o) for o in a["outputs"]],"ands":ands}
def random_target(rnd,a):
    b=F.rand_circuit(rnd)
    while len(b["inputs"])!=len(a["inputs"]) or len(b["latches"])!=len(a["latches"]) or len(b["outputs"])!=len(a["outputs"]): b=F.rand_circuit(rnd)
    for l,k in zip(b["latches"],a["latches"]): l["init"]=k["init"]
    b["inputs"]=list(a["inputs"]); return b
rnd=random.Random(1); st=collections.Counter()
for it in range(int(sys.argv[2]) if len(sys.argv)>2 else 0): pass
N=int(__import__('os').environ.get('N','3000'))
for it in range(N):
    a=F.rand_circuit(rnd); kind='restructured' if rnd.random()<0.5 else 'random'
    b=restructure(rnd,a) if kind=='restructured' else random_target(rnd,a)
    try: info,out=cc.check_comb({"kind":"comb","circuit":a,"target":b})
    except cc.Reject: st[kind+': rejected']+=1; assert kind=='random' or False, 'restructured copy rejected'; continue
    st[kind+': accepted']+=1
    assert F.equivalent(a,out), ("ACCEPTED BUT NOT EQUIVALENT",a,b)
for k in sorted(st): print(f"{st[k]:6d}  {k}")
# how often is a rejected random target nevertheless equivalent from reset (the check is sufficient, not necessary)?
rnd=random.Random(2); eq=0; tot=0
for it in range(1500):
    a=F.rand_circuit(rnd); b=random_target(rnd,a)
    try: cc.check_comb({"kind":"comb","circuit":a,"target":b})
    except cc.Reject:
        tot+=1; eq+=F.equivalent(a,b)
print(f"{eq} of {tot} rejected random targets are equivalent from reset anyway")
