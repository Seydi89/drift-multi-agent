"""Exact H0/H1 of a common-witness filtration; geometry and diagram movement."""
import itertools
import numpy as np
from scipy.spatial.distance import cdist
from scipy.optimize import linear_sum_assignment
import ph_f2 as ph
SCALES=np.geomspace(.1,10,9)

def filtration(ids,C):
    F={};C=np.asarray(C)
    if not C.shape[1]:return F
    for i,a in enumerate(ids):
        F[(a,)]=float(C[i].min())
        for j in range(i+1,len(ids)):
            ab=np.maximum(C[i],C[j]);F[tuple(sorted((a,ids[j])))]=float(ab.min())
            for k in range(j+1,len(ids)):F[tuple(sorted((a,ids[j],ids[k])))]=float(np.maximum(ab,C[k]).min())
    return F

def persistence(F):
    order=sorted(F,key=lambda s:(F[s],len(s),s));index={s:i for i,s in enumerate(order)};red={};paired=set();born=set();D={'0':[],'1':[]}
    for j,s in enumerate(order):
        col=0
        if len(s)>1:
            for face in itertools.combinations(s,len(s)-1):col^=1<<index[face]
        while col and col.bit_length()-1 in red:col^=red[col.bit_length()-1]
        if col:
            low=col.bit_length()-1;red[low]=col;paired.add(low);dim=len(order[low])-1
            if dim<2 and F[s]-F[order[low]]>1e-10:D[str(dim)].append([F[order[low]],F[s]])
        else:born.add(j)
    for j in born-paired:
        dim=len(order[j])-1
        if dim<2:D[str(dim)].append([F[order[j]],None])
    return D

def mag(X):
    X=np.unique(np.asarray(X,dtype=float),axis=0)
    if not len(X):return np.full(9,np.nan),np.nan,0
    d=cdist(X,X);p=[]
    for scale in SCALES:
        K=np.exp(-scale*d);p.append(float(np.linalg.solve(K,np.ones(len(X))).sum()) if np.linalg.cond(K)<1e12 else np.nan)
    return np.array(p),float(np.trapezoid(p,x=np.log(SCALES))/np.log(100)),len(X)

def mass(D):return sum((1 if d is None else d)-b for b,d in D)

def w1(A,B):
    result=0.
    for dim in ['0','1']:
        a=np.array([x for x in A[dim] if x[1] is not None]).reshape(-1,2);b=np.array([x for x in B[dim] if x[1] is not None]).reshape(-1,2);ae=sorted(x[0] for x in A[dim] if x[1] is None);be=sorted(x[0] for x in B[dim] if x[1] is None)
        if len(ae)!=len(be):return np.nan
        n,m=len(a),len(b);C=np.full((n+m,n+m),np.inf)
        if n and m:C[:n,:m]=abs(a[:,None]-b[None,:]).max(2)
        if n:C[np.arange(n),m+np.arange(n)]=(a[:,1]-a[:,0])/2
        if m:C[n+np.arange(m),np.arange(m)]=(b[:,1]-b[:,0])/2
        C[n:,m:]=0
        result+=float(C[linear_sum_assignment(C)].sum()) if n+m else 0.
        result+=sum(abs(x-y) for x,y in zip(ae,be))
    return result

def counts(F,cost):
    K={s for s,b in F.items() if b<=cost+1e-12};vertices=[s[0] for s in K if len(s)==1];parent={v:v for v in vertices}
    def root(v):
        while parent[v]!=v:parent[v]=parent[parent[v]];v=parent[v]
        return v
    for s in K:
        if len(s)==2:parent[root(s[0])]=root(s[1])
    h0=len({root(v) for v in vertices});edges=sum(len(s)==2 for s in K);triangles=sum(len(s)==3 for s in K)
    return dict(supported_vertices=len(vertices),edges=edges,triangles=triangles,H0=h0)

def zigzag(Fs,cost,dim):
    snapshots=[frozenset(s for s,b in F.items() if b<=cost+1e-12) for F in Fs];nodes=[]
    for i,K in enumerate(snapshots):
        nodes.append(K)
        if i+1<len(snapshots):nodes.append(K|snapshots[i+1])
    spaces=[ph.homology(K,dim) for K in nodes];dims=[x['betti'] for x in spaces];arrows=[]
    for i in range(0,len(nodes)-2,2):
        for s,t in [(i,i+1),(i+2,i+1)]:
            A=ph.inclusion(spaces[s],spaces[t]) if dims[s] and dims[t] else np.zeros((dims[t],dims[s]),dtype=np.uint8);arrows.append((s,t,A))
    bars=ph.decompose(dims,arrows) if any(dims) else []
    return dict(dims=dims,bars=bars)

def tests():
    C=np.array([[0,1,1,0],[0,0,1,1],[1,0,0,1],[1,1,0,0]],float)
    F=filtration(list(range(4)),C);D=persistence(F);assert D['1']==[[0.,1.]]
    assert ph.homology(frozenset(s for s,b in F.items() if b<=.5),1)['betti']==1
    G=filtration(list(range(4)),np.zeros((4,1)));assert not persistence(G)['1']
    assert all(G[f]<=b for s,b in G.items() for n in range(1,len(s)) for f in itertools.combinations(s,n))
    zz=zigzag([F,F],.5,1);assert zz['bars']==[dict(birth=0,death=3,right_censored=True)]
    assert np.allclose(mag(np.array([[1,0],[1,0]]))[0],1)
    assert w1(D,D)==0
    return dict(square_cycle_verified=True,single_witness_simplex_verified=True,identity_zigzag_verified=True,magnitude_dedup_verified=True)
