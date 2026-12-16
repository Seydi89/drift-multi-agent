"""Exact, cutoff-free temporal support kernels; no semantic labels or paid calls."""
import collections, hashlib, json
import numpy as np
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import adjusted_rand_score
import scale_event_diagnostics as d
import scale_calibration as s

g=s.k.g; O=s.R/'results_exact_temporal'

def atom(t,w=1.):
    return (np.asarray(t,float).reshape(-1),np.broadcast_to(w,np.asarray(t).shape).astype(float).reshape(-1))
def add(profiles,weights):
    return (np.concatenate([p[0] for p in profiles]),np.concatenate([p[1]*w for p,w in zip(profiles,weights)]))
def inner(a,b):
    return float(a[1]@np.minimum(a[0][:,None],b[0][None,:])@b[1])
def profile(costs,kind):
    c=np.asarray(costs,float)
    if len(c)==0 or not np.isfinite(c).all() or min(c)<0:raise ValueError('Invalid costs')
    if kind=='instant':return atom(c[-1:])
    if kind=='suffix':return atom(np.maximum.accumulate(c[::-1]),np.ones(len(c))/len(c))
    if kind=='occupancy':return atom(c,np.ones(len(c))/len(c))
    raise ValueError(kind)
def evaluate(p,grid):return (p[1][:,None]*(np.asarray(grid)[None,:]<p[0][:,None])).sum(0)
def streams(support):
    out=collections.defaultdict(dict)
    for r in support:
        key=r['run_id'],r['pair'];n=int(r['round']);v=float(r['cosine_cost'])
        if n in out[key] and abs(out[key][n]-v)>1e-12:raise ValueError('Conflicting threshold duplicates')
        out[key][n]=v
    return out

def features(rows,support,horizon=6,mode='both',kinds=('instant','suffix'),seed=None):
    ss=streams(support);out=[];parts={'both':['level','net'],'levels':['level'],'changes':['net']}[mode]
    for row in rows:
        channels=[]
        for pair in ['AB','AC','BC']:
            for kind in kinds:
                pp=[]
                for n in range(row['start_round'],row['end_round']+1):
                    c=[ss[row['run_id'],pair][t] for t in range(n-horizon+1,n+1)]
                    if seed is not None:
                        digest=hashlib.sha256(f"{row['run_id']}|{pair}|{n}|{seed}".encode()).digest()
                        rng=np.random.default_rng(int.from_bytes(digest[:8],'little'));c=list(rng.permutation(c[:-1]))+c[-1:]
                    pp.append(profile(c,kind))
                for part in parts:channels.append(add(pp,np.ones(len(pp))/len(pp)) if part=='level' else add([pp[-1],pp[0]],[1,-1]))
        out.append(channels)
    return out

def gram(P,Q=None,grid=None):
    Q=P if Q is None else Q;den=2*len(P[0])
    if grid is not None:
        # Fixed thresholds give equal weights; sampled curves use trapezoid quadrature.
        w=np.ones(len(grid))/len(grid) if len(grid)==3 else g.p.quadrature(grid)
        A=np.array([np.concatenate([evaluate(p,grid)*np.sqrt(w/len(row)) for p in row]) for row in P])
        B=np.array([np.concatenate([evaluate(p,grid)*np.sqrt(w/len(row)) for p in row]) for row in Q])
        return A@B.T
    return np.array([[sum(inner(a,b) for a,b in zip(x,y))/den for y in Q] for x in P])

class Model:
    def fit(self,X,w,rows,T):
        self.imputer=SimpleImputer(strategy='median',keep_empty_features=True)
        self.w=w;self.Z=self.imputer.fit_transform(X)*w if X.shape[1] else X.copy()
        self.rw=g.run_weights(rows);self.rw/=self.rw.sum()
        K=self.Z@self.Z.T+T;self.km=K@self.rw;self.mu=float(self.rw@self.km)
        C=K-self.km[:,None]-self.km[None,:]+self.mu
        val,U=np.linalg.eigh(np.sqrt(self.rw)[:,None]*C*np.sqrt(self.rw)[None,:])
        keep=np.where(val>1e-12*max(1,float(val.max())))[0][::-1][:10]
        self.A=np.sqrt(self.rw)[:,None]*U[:,keep]/np.sqrt(val[keep])
        scores=C@self.A;self.rank=len(keep)
        distinct=len(np.unique(np.round(scores,10),axis=0))
        self.cluster=KMeans(n_clusters=min(3,distinct),n_init=20,random_state=173).fit(scores if self.rank else np.zeros((len(X),1)),sample_weight=self.rw*len(rows))
        self.total_variance=float(np.trace(C*np.sqrt(self.rw)[:,None]*np.sqrt(self.rw)[None,:]))
        self.temporal_variance=float(self.rw@np.diag(T)-self.rw@T@self.rw)
        return self
    def predict(self,X,T):
        Z=self.imputer.transform(X)*self.w if X.shape[1] else X
        K=Z@self.Z.T+T;C=K-(K@self.rw)[:,None]-self.km[None,:]+self.mu
        scores=C@self.A
        return self.cluster.predict(scores if self.rank else np.zeros((len(X),1)))

def predict_saved(X,Tcross,state):
    """Tcross is the exact kernel against the saved ordered training profiles."""
    Z=np.where(np.isnan(X),state['medians'],X)*state['weights']
    K=Z@state['Z'].T+Tcross
    C=K-(K@state['rw'])[:,None]-state['km'][None,:]+state['mu']
    scores=C@state['A']
    return np.argmin(((scores[:,None,:]-state['centers'][None,:,:])**2).sum(2),axis=1)

def ari(a,b):return float(adjusted_rand_score(a,b))
def main():
    O.mkdir(exist_ok=True);summary=[];assign=[];controls=[];cross={};folds=[]
    for encoder in s.ENCODERS:
      for setting in ['raw','q90']:
        tag=encoder+'_'+setting;cache,support=d.load_scale_cache(tag)
        for mode in ['levels','changes','both']:
            rows,X,_,w=g.segments(cache,support,mode=mode,omit='temporal')
            _,XL,_,wL=g.segments(cache,support,mode=mode)
            variants={};profiles={}
            for name,h,kinds,grid in [('fixed_h6',6,('instant','suffix'),np.array([.2,.35,.5])),('grid41_h6',6,('instant','suffix'),g.p.COSTS),('exact_h6',6,('instant','suffix'),None),('instant_only',6,('instant',),None),('exact_h3',3,('instant','suffix'),None),('exact_h12',12,('instant','suffix'),None)]:
                P=features(rows,support,h,mode,kinds);T=gram(P,grid=grid);profiles[name]=(P,T)
                m=Model().fit(X,w,rows,T);L=m.predict(X,T);variants[name]=L
                summary.append(dict(encoder=encoder,setting=setting,mode=mode,variant=name,n=len(rows),groups=len(set(L)),temporal_variance=m.temporal_variance,temporal_fraction=m.temporal_variance/max(m.total_variance,1e-15)))
                for row,l in zip(rows,L):assign.append(dict(encoder=encoder,setting=setting,mode=mode,variant=name,**row,cluster=int(l)))
                if name=='exact_h6' and mode=='both':
                    np.savez_compressed(O/f'{tag}_model.npz',Z=m.Z,weights=w,medians=m.imputer.statistics_,rw=m.rw,km=m.km,mu=m.mu,A=m.A,centers=m.cluster.cluster_centers_)
                    (O/f'{tag}_profiles.json').write_text(json.dumps(dict(rows=rows,profiles=[[[t.tolist(),v.tolist()] for t,v in pp] for pp in P])))
            for name,XX,ww in [('legacy',XL,wL),('none',X,w)]:
                T=np.zeros((len(rows),len(rows)));m=Model().fit(XX,ww,rows,T);variants[name]=m.predict(XX,T)
                primal=g.GeometryModel().fit(XX,ww,rows).predict(XX)
                controls.append(dict(encoder=encoder,setting=setting,mode=mode,control=name+'_dual_primal',ARI=ari(variants[name],primal)))
            for name,L in variants.items():
                controls.append(dict(encoder=encoder,setting=setting,mode=mode,control=name+'_vs_exact_h6',ARI=ari(L,variants['exact_h6'])))
            cross[encoder,setting,mode]=variants
            if mode!='both':continue
            P,T=profiles['exact_h6'];only=Model().fit(np.empty((len(rows),0)),np.empty(0),rows,T)
            controls.append(dict(encoder=encoder,setting=setting,mode=mode,control='temporal_only_rank',rank=only.rank,groups=only.cluster.n_clusters))
            for seed in [17,173,2026]:
                Q=features(rows,support,6,mode,seed=seed);U=gram(Q);m=Model().fit(X,w,rows,U)
                controls.append(dict(encoder=encoder,setting=setting,mode=mode,control='past_order_shuffle',seed=seed,ARI=ari(variants['exact_h6'],m.predict(X,U)),relative_kernel_change=float(np.linalg.norm(U-T)/max(np.linalg.norm(T),1e-15))))
            # Whole-question holdout: raw scales only, avoiding use of all-data calibration in a fold.
            if setting=='raw':
                for task in sorted({r['task'] for r in rows}):
                    tr=np.array([i for i,r in enumerate(rows) if r['task']!=task]);te=np.array([i for i,r in enumerate(rows) if r['task']==task]);labels={}
                    for name in ['fixed_h6','grid41_h6','exact_h6']:
                        U=profiles[name][1];m=Model().fit(X[tr],w,[rows[i] for i in tr],U[np.ix_(tr,tr)])
                        labels[name]=m.predict(X[te],U[np.ix_(te,tr)])
                        for i,l in zip(te,labels[name]):folds.append(dict(encoder=encoder,held_question=task,variant=name,**rows[i],cluster=int(l)))
                    for name in ['fixed_h6','grid41_h6']:
                        a,b=labels[name],labels['exact_h6'];valid=len(set(a))>1 and len(set(b))>1
                        controls.append(dict(encoder=encoder,setting=setting,mode=mode,control='held_'+name+'_vs_exact',held_question=task,ARI=ari(a,b) if valid else None,raw_ARI=ari(a,b),baseline_groups=len(set(a)),exact_groups=len(set(b))))
    for setting in ['raw','q90']:
      for mode in ['levels','changes','both']:
       for variant in ['legacy','none','fixed_h6','grid41_h6','exact_h6','instant_only']:
        controls.append(dict(setting=setting,mode=mode,control='cross_encoder',variant=variant,ARI=ari(cross['minilm',setting,mode][variant],cross['bge',setting,mode][variant])))
    g.a.writecsv(O/'summary.csv',summary);g.a.writecsv(O/'assignments.csv',assign);g.a.writecsv(O/'controls.csv',controls);g.a.writecsv(O/'holdout_assignments.csv',folds)
    (O/'protocol.json').write_text(json.dumps(dict(horizons=[3,6,12],primary=6,seeds=[17,173,2026],cutoffs=[.2,.35,.5],grid=list(g.p.COSTS),integration='exact Lebesgue L2 on [0,infinity), divided by 2 and channel count',holdout='raw encoders only; calibrated comparisons descriptive all-data fits',scope='peer snapshot support; no claim of message visibility, causal influence or behavioral validity'),indent=2))
    print('Saved',O)
if __name__=='__main__':main()
