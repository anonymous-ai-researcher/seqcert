"""Fuzz test of the certificate checker (Theorem 3): random small circuits, random certificates built from
rule instances, optional Def steps, invariant pairs and random extractions. Every certificate that
scripts/certcheck.py accepts is compared with its input circuit by an exact product-machine traversal
(all reachable joint states, all input vectors), which decides equivalence from reset.
Usage: python thm3_fuzz.py <dir with certcheck.py> <number of circuits>"""
import sys, random, itertools, collections
sys.path.insert(0, sys.argv[1]); import certcheck as cc

def rand_circuit(rnd):
    ni=rnd.randint(1,2); nl=rnd.randint(0,3); na=rnd.randint(1,6); base=1+ni+nl; ands=[]
    for k in range(na):
        hi=2*(base+k); ands.append([hi, rnd.randrange(hi), rnd.randrange(hi)])
    top=2*(base+na)
    lat=[{"init":rnd.randint(0,1),"next":rnd.randrange(top)} for _ in range(nl)]
    outs=[rnd.randrange(top) for _ in range(rnd.randint(1,2))]
    return {"inputs":[f"i{k}" for k in range(ni)],"latches":lat,"outputs":outs,"ands":ands}

def norm(c):   # (ni, [(next,init)], outputs, [(lhs,a,b)])
    if c["latches"] and isinstance(c["latches"][0],dict): lat=[(l["next"],l["init"]) for l in c["latches"]]
    else: lat=[tuple(l) for l in c["latches"]]
    return len(c["inputs"]), lat, list(c["outputs"]), [tuple(a) for a in c["ands"]]

def step(c, state, inp):
    ni,lat,outs,ands=c; val=[0]+list(inp)+list(state)
    for lhs,a,b in ands:
        f=lambda l: val[l>>1]^(l&1)
        val.append(f(a)&f(b))
    f=lambda l: val[l>>1]^(l&1)
    return tuple(f(n) for n,_ in lat), tuple(f(o) for o in outs)

def equivalent(c1,c2):
    c1,c2=norm(c1),norm(c2); assert c1[0]==c2[0]
    s0=(tuple(i for _,i in c1[1]),tuple(i for _,i in c2[1])); seen={s0}; todo=[s0]
    while todo:
        s1,s2=todo.pop()
        for inp in itertools.product((0,1),repeat=c1[0]):
            n1,o1=step(c1,s1,inp); n2,o2=step(c2,s2,inp)
            if o1!=o2: return False
            if (n1,n2) not in seen: seen.add((n1,n2)); todo.append((n1,n2))
    return True

class Tab:
    def __init__(s): s.t=[]; s.ix={}
    def add(s,op,*ch):
        k=(op,tuple(ch))
        if k not in s.ix: s.ix[k]=len(s.t); s.t.append([op,list(ch)])
        return s.ix[k]

def build(rnd,circ,stats):
    ni,nl=len(circ["inputs"]),len(circ["latches"]); T=Tab()
    var=[T.add("c0")]+[T.add(f"pi:{n}") for n in circ["inputs"]]+[T.add(f"ph:{k}") for k in range(nl)]
    def lit(x):
        v=var[x>>1]; return T.add("not",v) if x&1 else v
    for lhs,a,b in circ["ands"]: var.append(T.add("and",lit(a),lit(b)))
    regs=[T.add(f"r{l['init']}",lit(l["next"])) for l in circ["latches"]]
    for o in circ["outputs"]: lit(o)
    steps=[]
    for k in range(nl):
        if rnd.random()<0.85: steps.append([regs[k],var[1+ni+k],f"latch:{k}"])       # sometimes omitted
        else: stats['Def omitted']+=1
    c0=var[0]
    def inst(pat,sub):
        if isinstance(pat,str): return c0 if pat=="c0" else sub[pat]
        return T.add(pat[0],*[inst(p,sub) for p in pat[1:]])
    def vars_of(pat,acc):
        if isinstance(pat,str):
            if pat.startswith("?"): acc.add(pat)
        else:
            for p in pat[1:]: vars_of(p,acc)
        return acc
    for _ in range(rnd.randint(2,14)):
        name=rnd.choice(list(cc.PATTERNS)); l,r=cc.PATTERNS[name]
        sub={v:rnd.randrange(len(T.t)) for v in sorted(vars_of(l,set())|vars_of(r,set()))}
        i=inst(l,sub); j=inst(r,sub); steps.append([i,j,name])
    # invariant candidates: literals of the circuit; the checker decides whether they are inductive
    nv=1+ni+nl+len(circ["ands"]); inv=[]
    if rnd.random()<0.4:
        for _ in range(rnd.randint(1,2)): inv.append([rnd.randrange(2*nv),rnd.randrange(2*nv)])
    return T,steps,inv,lit

def run(n,seed=0):
    rnd=random.Random(seed); stats=collections.Counter()
    for it in range(n):
        circ=rand_circuit(rnd); T,steps,inv,lit=build(rnd,circ,stats)
        # keep an invariant only if the checker's two SAT queries pass (otherwise every certificate is rejected)
        if inv:
            try: cc.check_invariant(circ,[tuple(p) for p in inv]); stats['invariant accepted']+=1
            except cc.Reject: inv=[]; stats['invariant rejected']+=1
        if inv:
            for k,(a,b) in enumerate(inv): steps.append([lit(a),lit(b),f"ind:{k}"])
        rnd.shuffle(steps)        # arbitrary order: steps that are not yet justified make the checker reject
        table=[list(e) for e in T.t]
        # classes after a replay, only to propose extractions; steps that the checker refuses are dropped here
        cl=cc.Closure(cc.load_table(table)); var,latch_def,outs,litf=cc.input_circuit(circ,cc.load_table(table))
        inv_nodes=[(litf(a),litf(b)) for a,b in inv]; good=[]
        for i,j,why in steps:
            ok=(why.startswith("latch:") and cc.def_ok(cl,i,j,int(why[6:]),latch_def)) or \
               (why.startswith("ind:") and cc.pair_ok(cl,i,j,*inv_nodes[int(why[4:])])) or \
               (why in cc.PATTERNS and cc.step_ok(cl,i,j,why,var[0]))
            if ok: good.append([i,j,why]); cl.union(i,j)
            else: stats['step dropped (order)']+=1
        members=collections.defaultdict(list)
        for t,(op,_) in enumerate(table):
            if not op.startswith("ph:"): members[cl.find(t)].append(t)
        for attempt in range(12):
            pick={}; todo=[cl.find(o) for o in outs]; bad=False
            while todo:
                c=todo.pop()
                if c in pick: continue
                if not members[c]: bad=True; break
                pick[c]=rnd.choice(members[c]); todo+= [cl.find(x) for x in table[pick[c]][1]]
            if bad: stats['no extraction (placeholder class)']+=1; break
            cert={"circuit":circ,"table":table,"steps":good,"invariant":inv,"choice":list(pick.values())}
            try: st,out=cc.check(cert)
            except cc.Reject as e:
                stats['rejected: '+str(e).split(':')[0][:28]]+=1; continue
            stats['accepted']+=1
            if any(len(table[x][1])>0 and x not in range(len(circ["inputs"])+1) for x in pick.values()): pass
            assert equivalent(circ,out), ("ACCEPTED BUT NOT EQUIVALENT",cert)
            if out["ands"]!=[tuple(a) for a in circ["ands"]] or [tuple(l) for l in out["latches"]]!=[(l["next"],l["init"]) for l in circ["latches"]]: stats['accepted, structure differs from input']+=1
    return stats
if __name__=="__main__":
    st=run(int(sys.argv[2]))
    for k in sorted(st): print(f"{st[k]:7d}  {k}")
