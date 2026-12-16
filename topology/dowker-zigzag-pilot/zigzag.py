"""Small exact F2 homology/zigzag implementation, intended for tiny complexes."""
from itertools import combinations
import numpy as np

def mat(rows, cols): return np.zeros((rows, cols), dtype=np.uint8)

def rref(a):
    a=np.asarray(a,dtype=np.uint8).copy()%2
    row=0; pivots=[]
    for col in range(a.shape[1]):
        hits=np.flatnonzero(a[row:,col])
        if not len(hits): continue
        hit=row+hits[0]; a[[row,hit]]=a[[hit,row]]
        for other in range(a.shape[0]):
            if other!=row and a[other,col]: a[other]^=a[row]
        pivots.append(col); row+=1
        if row==a.shape[0]: break
    return a,pivots

def rank(a): return len(rref(a)[1])

def basis(a):
    return a[:,rref(a)[1]].copy()

def kernel(a):
    red,pivots=rref(a)
    free=[j for j in range(a.shape[1]) if j not in pivots]
    result=mat(a.shape[1],len(free))
    for j,col in enumerate(free):
        result[col,j]=1
        for row,p in enumerate(pivots):result[p,j]=red[row,col]
    return result

def solve(a,b):
    """Coordinates in an independent column basis; reject vectors outside span."""
    assert a.shape[0]==b.shape[0]
    red,pivots=rref(np.concatenate((a,b),axis=1))
    if any(p>=a.shape[1] for p in pivots):raise ValueError('Not in target span')
    assert len(pivots)==a.shape[1]
    return red[:a.shape[1],a.shape[1]:]

def dowker(witnesses):
    """Support-only, downward-closed 2-skeleton of common-witness complex."""
    result=set()
    for members in witnesses.values():
        vertices=sorted(set(members))
        for size in range(1,min(3,len(vertices))+1):
            result.update(combinations(vertices,size))
    return frozenset(result)

def validate_complex(k):
    for simplex in k:
        assert tuple(sorted(set(simplex)))==simplex
        for size in range(1,len(simplex)):
            assert all(face in k for face in combinations(simplex,size))

def boundary(upper, lower):
    out=mat(len(lower),len(upper)); positions={s:i for i,s in enumerate(lower)}
    if not lower:return out
    for j,s in enumerate(upper):
        for f in combinations(s,len(s)-1):out[positions[f],j]^=1
    return out

def homology(k, dimension):
    validate_complex(k)
    cells=sorted(s for s in k if len(s)==dimension+1)
    low=sorted(s for s in k if len(s)==dimension)
    high=sorted(s for s in k if len(s)==dimension+2)
    d=boundary(cells,low) if dimension else mat(0,len(cells))
    nxt=boundary(high,cells)
    assert not np.any((d@nxt)%2)
    cycles=kernel(d); boundaries=basis(nxt); span=boundaries.copy(); hs=[]
    for col in cycles.T:
        test=np.column_stack((span,col))
        if rank(test)>span.shape[1]:hs.append(col); span=test
    h=np.column_stack(hs) if hs else mat(len(cells),0)
    return {'cells':cells,'boundaries':boundaries,'representatives':h,'span':span,'betti':h.shape[1]}

def inclusion(source,target):
    out=mat(len(target['cells']),source['betti'])
    positions={s:i for i,s in enumerate(target['cells'])}
    for i,s in enumerate(source['cells']):out[positions[s]]=source['representatives'][i]
    coords=solve(target['span'],out)
    return coords[target['boundaries'].shape[1]:]

def generalized_rank(dims,arrows,left,right):
    """Rank of canonical limit -> colimit on a connected subinterval."""
    sizes=dims[left:right+1]; offsets=np.cumsum([0]+sizes).tolist(); total=offsets[-1]
    constraints=[]; relations=[]
    for src,dst,f in arrows:
        if not(left<=src<=right and left<=dst<=right):continue
        s=src-left; t=dst-left
        con=mat(sizes[t],total)
        con[:,offsets[s]:offsets[s+1]]=f
        con[:,offsets[t]:offsets[t+1]]^=np.eye(sizes[t],dtype=np.uint8)
        constraints.append(con)
        rel=mat(total,sizes[s])
        rel[offsets[s]:offsets[s+1],:]=np.eye(sizes[s],dtype=np.uint8)
        rel[offsets[t]:offsets[t+1],:]^=f
        relations.append(rel)
    limit=kernel(np.concatenate(constraints,axis=0) if constraints else mat(0,total))
    rel=np.concatenate(relations,axis=1) if relations else mat(total,0)
    image=mat(total,limit.shape[1])
    image[:sizes[0],:]=limit[:sizes[0],:]
    return rank(np.column_stack((rel,image)))-rank(rel)

def decompose(dims,arrows):
    """Interval rank inversion; node endpoints exported as [birth, death)."""
    n=len(dims)
    assert len(arrows)==max(0,n-1)
    assert sorted(tuple(sorted((s,t))) for s,t,f in arrows)==[(i,i+1) for i in range(n-1)]
    for s,t,f in arrows:assert f.shape==(dims[t],dims[s])
    ranks={(a,b):generalized_rank(dims,arrows,a,b) for a in range(n) for b in range(a,n)}
    intervals=[]
    for a in range(n):
        for b in range(a,n):
            count=ranks[a,b]-ranks.get((a-1,b),0)-ranks.get((a,b+1),0)+ranks.get((a-1,b+1),0)
            assert count>=0,(a,b,count)
            intervals.extend([{'birth':a,'death':b+1,'right_censored':b==n-1} for _ in range(count)])
    for (a,b),r in ranks.items():
        assert sum(x['birth']<=a and x['death']>b for x in intervals)==r
    return intervals

def zigzag(snapshots,ledgers,cutoffs):
    """K0 -> U01 <- K1 -> U12 <- K2 ... with tagged witness instances."""
    assert len(snapshots)==len(ledgers)==len(cutoffs)>0
    nodes=[]; arrows=[]
    for i,(k,w,t) in enumerate(zip(snapshots,ledgers,cutoffs)):
        assert dowker(w)==k
        if i:
            union=snapshots[i-1]|k
            tagged={f'L:{key}':val for key,val in ledgers[i-1].items()}
            tagged.update({f'R:{key}':val for key,val in w.items()})
            assert dowker(tagged)==union
            nodes.append({'kind':'union','cutoff':t,'complex':union,'witnesses':tagged})
            j=len(nodes)-1
            arrows.extend([(j-1,j),(j+1,j)])
        nodes.append({'kind':'snapshot','cutoff':t,'complex':k,'witnesses':w})
    result={'nodes':nodes,'available_at':cutoffs[-1],'channels':{}}
    for dimension in (0,1):
        spaces=[homology(node['complex'],dimension) for node in nodes]
        maps=[(s,t,inclusion(spaces[s],spaces[t])) for s,t in arrows]
        result['channels'][dimension]={'betti':[h['betti'] for h in spaces],'intervals':decompose([h['betti'] for h in spaces],maps),'representatives':spaces}
    return result
