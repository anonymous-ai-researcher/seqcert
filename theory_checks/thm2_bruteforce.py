"""Sanity check for Theorem 2 (every guarded extraction is equivalent from reset; unguarded extractions are
classified by their number of solutions). Extends thm1_bruteforce.py, whose description follows.
Theorem 1 and its strengthening (uniqueness of the model).
E-graph: list of e-nodes (op, child class ids), partition of e-nodes into classes (union-find on class ids).
Start: G_0 of a random guarded circuit. Steps: S1 (new e-node in a new class), merges, congruence closure.
Mode 'sound': merge only classes with equal streams in the current model (what S2-S4 guarantee).
Mode 'any'  : merge arbitrary classes.
Checked after every step, for a fixed input valuation and horizon T (the equations up to T mention only cycles < T):
  * number of models: exactly 1 in mode 'sound', at most 1 in mode 'any';
  * the extraction X maintained by the rule of the proof (keep the node of the class that does not reach the
    other one combinationally) is total and guarded."""
import itertools, random, collections, sys
T=2
def find(p,x):
    while p[x]!=x: x=p[x]
    return x
def classes(p): return sorted({find(p,i) for i in range(len(p))})
def canon(nodes,p): return [(op,tuple(find(p,c) for c in ch)) for op,ch in nodes]
def models(nodes,ncls,p,sig):
    cs=classes(p); idx={c:i for i,c in enumerate(cs)}; N=canon(nodes,p); out=[]
    for bits in itertools.product((0,1),repeat=len(cs)*T):
        val=lambda c,t: bits[idx[c]*T+t]; ok=True
        for k,(op,ch) in enumerate(N):
            c=find(p,ncls[k])
            for t in range(T):
                if op.startswith('x'): w=sig[op][t]
                elif op=='c0': w=0
                elif op=='and': w=val(ch[0],t)&val(ch[1],t)
                elif op=='not': w=1-val(ch[0],t)
                else: w=(1 if op=='r1' else 0) if t==0 else val(ch[0],t-1)
                if val(c,t)!=w: ok=False;break
            if not ok:break
        if ok: out.append({c:tuple(val(c,t) for t in range(T)) for c in cs})
    return out
def comb_reach(nodes,ncls,p,X,a):
    """classes reachable from class a by a nonempty path of combinational edges of C_X"""
    N=canon(nodes,p); seen=set(); st=[a]; first=True
    while st:
        c=st.pop(); op,ch=N[X[c]]
        if op in('and','not'):
            for d in ch:
                if d not in seen: seen.add(d); st.append(d)
    return seen
def guarded(nodes,p,X):
    N=canon(nodes,p); state={}
    def dfs(c):
        state[c]=1; op,ch=N[X[c]]
        if op in('and','not'):
            for d in ch:
                if state.get(d)==1: return False
                if d not in state and not dfs(d): return False
        state[c]=2; return True
    return all(dfs(c) for c in X if c not in state)
def merge(nodes,ncls,p,X,a,b,XO=None):
    a,b=find(p,a),find(p,b)
    if a==b: return
    if XO is not None:
        if a in XO and b in XO:
            ko = a if b not in comb_reach(nodes,ncls,p,XO,a) else b
            no=XO[ko]; XO.pop(b); XO[a]=no
        elif b in XO: XO[a]=XO.pop(b)
    keep = a if b not in comb_reach(nodes,ncls,p,X,a) else b     # rule of the proof
    node=X[keep]; p[b]=a; X.pop(b,None); X[a]=node
def closure(nodes,ncls,p,X,XO=None):
    ch=True
    while ch:
        ch=False; seen={}
        for k,nd in enumerate(canon(nodes,p)):
            c=find(p,ncls[k])
            if nd in seen and seen[nd]!=c: merge(nodes,ncls,p,X,seen[nd],c,XO); ch=True; break
            seen[nd]=c
def run(mode,seed):
    rnd=random.Random(seed)
    while True:
        n=rnd.randint(2,3); V=[]
        for i in range(n):
            op=rnd.choice(['x','c0','and','and','not','r0','r1'])
            V.append((op+str(i),()) if op=='x' else (op,()) if op=='c0' else (op,(rnd.randrange(n),rnd.randrange(n))) if op=='and' else (op,(rnd.randrange(n),)))
        nodes=list(V); p=list(range(n)); ncls=list(range(n)); X={i:i for i in range(n)}; XO={i:i for i in range(n)}; n0=n
        if guarded(nodes,p,X): break
    sig={op:[rnd.randint(0,1) for _ in range(T)] for op,_ in nodes if op.startswith('x')}
    stats=collections.Counter()
    for step in range(6):
        cs=classes(p)
        if rnd.random()<0.45 and len(cs)<5:
            op=rnd.choice(['and','not','r0','r1']); ch=tuple(rnd.choice(cs) for _ in range(2 if op=='and' else 1))
            if (op,ch) not in canon(nodes,p):
                nodes.append((op,ch)); p.append(len(p)); ncls.append(len(p)-1); X[len(p)-1]=len(nodes)-1
                # class ids and node ids coincide for new nodes because one class is created per node
        else:
            ms=models(nodes,ncls,p,sig)
            if mode=='sound':
                assert len(ms)==1,(nodes,p)
                m=ms[0]; pairs=[(a,b) for a in cs for b in cs if a<b and m[a]==m[b]]
            else: pairs=[(a,b) for a in cs for b in cs if a<b]
            if pairs:
                a,b=rnd.choice(pairs); merge(nodes,ncls,p,X,a,b,XO); closure(nodes,ncls,p,X,XO); stats['merges']+=1
        k=len(models(nodes,ncls,p,sig))
        assert set(X)==set(classes(p)) and guarded(nodes,p,X), ('extraction invariant',nodes,p,X)
        N=canon(nodes,p)
        assert all(v<n0 for v in XO.values()) and set(XO)=={find(p,i) for i in range(n0)} and all(d in XO for c in XO for d in N[XO[c]][1]) and guarded(nodes,p,XO),('input extraction',nodes,p,XO)
        assert len(set(XO.values()))<=n0
        if mode=='sound':
            assert k==1,('sound',k,nodes,p)
            if step==5: check_extractions(nodes,ncls,p,sig,n0,models(nodes,ncls,p,sig)[0])
        else: assert k<=1,('any',k,nodes,p)
        stats['models=%d'%k]+=1
    return stats

def circuit_solutions(N,X,U,sig):
    """solutions (horizon T) of the circuit C_X on the classes U"""
    U=sorted(U); idx={c:i for i,c in enumerate(U)}; out=[]
    for bits in itertools.product((0,1),repeat=len(U)*T):
        val=lambda c,t: bits[idx[c]*T+t]; ok=True
        for c in U:
            op,ch=N[X[c]]
            for t in range(T):
                if op.startswith('x'): w=sig[op][t]
                elif op=='c0': w=0
                elif op=='and': w=val(ch[0],t)&val(ch[1],t)
                elif op=='not': w=1-val(ch[0],t)
                else: w=(1 if op=='r1' else 0) if t==0 else val(ch[0],t-1)
                if val(c,t)!=w: ok=False;break
            if not ok:break
        if ok: out.append({c:tuple(val(c,t) for t in range(T)) for c in U})
    return out
EX=collections.Counter()
def check_extractions(nodes,ncls,p,sig,n0,m):
    N=canon(nodes,p); cs=classes(p); members={c:[k for k in range(len(N)) if find(p,ncls[k])==c] for c in cs}
    outs={find(p,i) for i in range(n0)}                       # every vertex of C is an output
    for choice in itertools.product(*[members[c] for c in cs]):
        X=dict(zip(cs,choice)); U=set(); st=list(outs)
        while st:
            c=st.pop()
            if c in U: continue
            U.add(c); st.extend(N[X[c]][1])
        XU={c:X[c] for c in U}; g=guarded(nodes,p,XU); sols=circuit_solutions(N,XU,U,sig)
        if g:
            assert len(sols)==1 and all(sols[0][c]==m[c] for c in outs),('Theorem 2 violated',nodes,p,XU)
            EX['guarded, unique solution, outputs equal']+=1
        else:
            if len(sols)==1:
                assert all(sols[0][c]==m[c] for c in outs); EX['unguarded, unique solution (outputs equal)']+=1
            else: EX['unguarded, %s solutions'%('no' if not sols else 'several')]+=1
tot={'sound':collections.Counter()}
for mode in tot:
    for seed in range(int(sys.argv[1])): tot[mode]+=run(mode,seed)
    print(mode,dict(tot[mode]))
print(dict(EX))
