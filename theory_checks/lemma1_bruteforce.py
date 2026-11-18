"""Exhaustive sanity check of Lemma 1 on small circuits.
Vertices: input 'x', constant 'c0', ('and',a,b), ('not',a), ('r0',a), ('r1',a) with arguments = vertex indices.
For a horizon T, the solution equations at clock cycles < T only mention clock cycles < T, so the set of
length-T prefixes of solutions is contained in the set of solutions of the truncated system; for a guarded
circuit the lemma predicts exactly one truncated solution for every input prefix."""
import itertools, random, collections
def guarded(V):
    n=len(V); comb={i:[a for a in V[i][1:]] for i in range(n) if V[i][0] in('and','not')}
    state={}
    def dfs(u):
        state[u]=1
        for w in comb.get(u,[]):
            if state.get(w)==1: return False
            if w not in state and not dfs(w): return False
        state[u]=2; return True
    return all(dfs(u) for u in range(n) if u not in state)
def nsol(V,T,sig):
    n=len(V); cnt=0
    for bits in itertools.product((0,1),repeat=n*T):
        nu=lambda v,t: bits[v*T+t]
        ok=True
        for v in range(n):
            op=V[v][0]
            for t in range(T):
                if op=='x': want=sig[v][t]
                elif op=='c0': want=0
                elif op=='and': want=nu(V[v][1],t)&nu(V[v][2],t)
                elif op=='not': want=1-nu(V[v][1],t)
                else: want=(1 if op=='r1' else 0) if t==0 else nu(V[v][1],t-1)
                if nu(v,t)!=want: ok=False;break
            if not ok: break
        cnt+=ok
    return cnt
random.seed(7); T=3; res=collections.Counter(); ex={}
for trial in range(4000):
    n=random.randint(1,4); V=[]
    for i in range(n):
        op=random.choice(['x','c0','and','and','not','r0','r1'])
        if op in('x','c0'): V.append((op,))
        elif op=='and': V.append((op,random.randrange(n),random.randrange(n)))
        else: V.append((op,random.randrange(n)))
    sig={v:[random.randint(0,1) for _ in range(T)] for v in range(n) if V[v][0]=='x'}
    g=guarded(V); k=nsol(V,T,sig); key=(g, '1' if k==1 else ('0' if k==0 else '>1'))
    res[key]+=1; ex.setdefault(key,V)
for k in sorted(res): print(k,res[k],'e.g.',ex[k])
assert all(k[1]=='1' for k in res if k[0]), "Lemma 1 violated"
print("guarded circuits: exactly one solution in all cases")
