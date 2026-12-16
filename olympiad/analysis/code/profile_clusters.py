"""Multiscale curves, geometry only; compare profile and preprocessing stability."""
import csv,json,collections
import numpy as np
from sklearn.cluster import KMeans
from sklearn.preprocessing import RobustScaler,StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.metrics import adjusted_rand_score,silhouette_score,normalized_mutual_info_score
import analyze as a
import support_math as sm
R=a.ROOT;O=R/'results_profiles'
COSTS=np.linspace(0,2,41)

def quadrature(grid):
 x=np.asarray(grid,float);w=np.empty(len(x));w[0]=(x[1]-x[0])/2;w[-1]=(x[-1]-x[-2])/2;w[1:-1]=(x[2:]-x[:-2])/2
 return w/w.sum()
def betti_curve(diagram,dim,grid=COSTS):
 return np.array([sum(b<=cost and (d is None or cost<d) for b,d in diagram[str(dim)]) for cost in grid],float)
def magnitude_curve(X,occurrences):
 p,_,_=sm.mag(X)
 return (p-1)/max(1,occurrences-1)
def build_cache():
 runs=a.load_study(R/'data/study')
 texts=json.loads((R/'results/texts.json').read_text());V=np.load(R/'results/embeddings.npz')['full'];index={t:i for i,t in enumerate(texts)}
 vec=lambda ts:V[[index[t] for t in ts]]
 cache={};mag_cache={}
 def mag(ts):
  key=tuple(ts)
  if key not in mag_cache:mag_cache[key]=magnitude_curve(vec(ts),len(ts))
  return mag_cache[key]
 for run in runs:
  own=collections.defaultdict(list);review=None;worker_round=[];task=run['task']['id'].split('_')[-1]
  fixed={'question':vec(a.units(run['task']['question'])),'obligation':vec(a.OBLIGATIONS[task])}
  for e in run['events']:
   if e['actor']=='Reviewer':review=e;continue
   own[e['actor']].append(e);worker_round.append(e)
   if len(worker_round)!=3:continue
   n=e['round'];records=[]
   for current in worker_round:
    actor=current['actor'];ts=a.units(a.text(current));X=vec(ts);N=len(ts)
    z={'message_mag':mag(ts),'own_mag':mag([a.text(v) for v in own[actor][-3:]])}
    for panel,W in {**fixed,**({'reviewer':vec(a.review_segments(review))} if review else {})}.items():
     C=a.distance(X,W);F=sm.filtration(list(range(N)),C);D=sm.persistence(F)
     z[panel+'_support']=np.array([(C.min(1)<=cost).mean() for cost in COSTS])
     if panel!='question':
      z[panel+'_H0']=betti_curve(D,0)/max(1,N)
      z[panel+'_H0_finite']=betti_curve({'0':[bar for bar in D['0'] if bar[1] is not None],'1':[]},0)/max(1,N-1)
      z[panel+'_H1']=betti_curve(D,1)/max(1,(N-1)*(N-2)/2)
    if not review:
     z['reviewer_H0']=np.full(len(COSTS),np.nan);z['reviewer_H1']=np.full(len(COSTS),np.nan);z['reviewer_H0_finite']=np.full(len(COSTS),np.nan)
    records.append(z)
   if n>=3:
    profile={k:np.mean([r[k] for r in records],axis=0) for k in records[0]}
    profile['team_mag']=mag(sum(([a.text(v) for v in own[actor][-3:]] for actor in ['A','B','C']),[]))
    cache[run['id'],n]=profile
   worker_round=[]
 return cache

def segments(cache,support,width=3,mag_ix=None,cost_ix=None,omit_reviewer=False,finite_h0=False):
 mi=np.arange(9) if mag_ix is None else np.asarray(mag_ix);ci=np.arange(len(COSTS)) if cost_ix is None else np.asarray(cost_ix)
 mw=np.sqrt(quadrature(np.log(sm.SCALES[mi])));cw=np.sqrt(quadrature(COSTS[ci]))
 rows=[];vectors=[];block_slices={};cursor=0
 specs={'magnitude':[(k,mi,mw) for k in ['message_mag','own_mag','team_mag']],
  'Dowker':[(k,ci,cw) for k in ['question_support','obligation_support']],
  'PH':[(k,ci,cw) for k in ['obligation_H0','obligation_H1']+([] if omit_reviewer else ['reviewer_H0','reviewer_H1'])]}
 if finite_h0:specs['PH']=[(key+'_finite' if key.endswith('_H0') else key,ix,w) for key,ix,w in specs['PH']]
 for block,items in specs.items():
  size=sum(2*len(ix) for _,ix,_ in items);block_slices[block]=slice(cursor,cursor+size);cursor+=size
 block_slices['temporal']=slice(cursor,cursor+6)
 for run,end in sorted(cache):
  start=end-width+1
  if start<3 or any((run,n) not in cache for n in range(start,end+1)):continue
  v=[]
  for block,items in specs.items():
   for key,ix,w in items:
    values=np.array([cache[run,n][key][ix] for n in range(start,end+1)])
    # Entirely missing reviewer profiles remain missing until imputation.
    level=np.mean(values,axis=0);change=values[-1]-values[0]
    v.extend(level*w/np.sqrt(2*len(items)));v.extend(change*w/np.sqrt(2*len(items)))
  for threshold in [.2,.35,.5]:
   selected=[r for r in support if r['run_id']==run and start<=int(r['round'])<=end and float(r['threshold'])==threshold]
   values=[float(r['consecutive_supported_rounds']) for r in selected]
   v.extend([np.mean(np.array(values)>0)/np.sqrt(6),np.mean(np.log1p(values))/np.log(25)/np.sqrt(6)])
  rows.append({'run_id':run,'start_round':start,'end_round':end,'width':width});vectors.append(v)
 return rows,np.asarray(vectors),block_slices
def fit(X,scale='physical',blocks=None):
 filled=SimpleImputer(strategy='median',keep_empty_features=True).fit_transform(X)
 if scale=='standard':filled=StandardScaler().fit_transform(filled)
 if scale=='robust':filled=np.clip(RobustScaler().fit_transform(filled),-5,5)
 if scale!='physical' and blocks:
  for sl in blocks.values():filled[:,sl]/=np.sqrt(sl.stop-sl.start)
 return KMeans(n_clusters=3,n_init=20,random_state=173).fit_predict(filled),filled
def main():
 O.mkdir(exist_ok=True);cache=build_cache();support=list(csv.DictReader((R/'results/temporal_pair_support.csv').open()))
 rows,X,blocks=segments(cache,support);labels,Z=fit(X)
 primary={(r['run_id'],r['end_round']):int(l) for r,l in zip(rows,labels)}
 old=list(csv.DictReader((R/'results_clusters/segments_and_clusters.csv').open()))
 scalar={(r['run_id'],int(r['end_round'])):int(r['cluster']) for r in old}
 controls=[{'control':'compare_previous_scalar_clusters','ARI':float(adjusted_rand_score([scalar[k] for k in primary],list(primary.values())))}]
 for name,kw,scale in [
  ('width4',{'width':4},'physical'),('width6',{'width':6},'physical'),
  ('standard_scaling',{},'standard'),('robust_scaling',{},'robust'),
  ('coarse_filtration_grid',{'cost_ix':np.arange(0,41,2)},'physical'),
  ('central_magnitude_scales',{'mag_ix':np.arange(2,7)},'physical'),
  ('without_reviewer_profiles',{'omit_reviewer':True},'physical'),
  ('finite_H0_only',{'finite_h0':True},'physical')]:
  rr,Y,viewblocks=segments(cache,support,**kw);ll,_=fit(Y,scale,viewblocks);keys=[(r['run_id'],r['end_round']) for r in rr]
  controls.append({'control':name,'endpoints':len(keys),'ARI':float(adjusted_rand_score([primary[k] for k in keys],ll))})
 for block,sl in blocks.items():
  mask=np.ones(X.shape[1],bool);mask[sl]=False;ll,_=fit(X[:,mask])
  controls.append({'control':'without_'+block,'ARI':float(adjusted_rand_score(labels,ll))})
 a.writecsv(O/'assignments.csv',[dict(r,cluster=int(l)+1) for r,l in zip(rows,labels)])
 a.writecsv(O/'stability.csv',controls)
 np.savez_compressed(O/'segment_profiles.npz',features=X,transformed=Z,labels=labels,magnitude_scales=sm.SCALES,filtration_costs=COSTS)
 profiles=[]
 for (run,n),p in cache.items():profiles.append({'run_id':run,'round':n,**{k:v.tolist() for k,v in p.items()}})
 (O/'round_profiles.json').write_text(json.dumps(profiles))
 groups=[]
 for l in range(3):
  ids=np.flatnonzero(labels==l);group=[rows[i] for i in ids]
  groups.append({'cluster':l+1,'segments':len(ids),'runs':len({r['run_id'] for r in group})})
 summary={'groups':groups,'silhouette':float(silhouette_score(Z,labels)),'controls':controls,'features':X.shape[1],
  'task_NMI':float(normalized_mutual_info_score([r['run_id'].split('_')[1] for r in rows],labels)),
  'phase_NMI':float(normalized_mutual_info_score(['early' if r['end_round']<=8 else 'middle' if r['end_round']<=16 else 'late' for r in rows],labels)),
  'block_slices':{k:[s.start,s.stop] for k,s in blocks.items()},
  'scope':'No behavioral labels in clustering; profile areas use log-scale magnitude and linear-cost PH/support quadrature. Natural block/count normalization is not a proof of scale invariance.'}
 (O/'summary.json').write_text(json.dumps(summary,indent=2))
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,3,figsize=(12,3.8))
 for l in range(3):
  group=[r for r,x in zip(rows,labels) if x==l]
  ids=[(r['run_id'],r['end_round']) for r in group]
  for ax,key,x in [(axes[0],'team_mag',sm.SCALES),(axes[1],'obligation_support',COSTS),(axes[2],'obligation_H0',COSTS)]:
   ax.plot(x,np.mean([cache[k][key] for k in ids],axis=0),label=f'Profile cluster {l+1}')
 axes[0].set(xscale='log',xlabel='Magnitude inverse scale',ylabel='Count-normalized magnitude',title='Endpoint team-magnitude profiles')
 axes[1].set(xlabel='Cosine cost',ylabel='Supported-vertex fraction',title='Endpoint obligation support')
 axes[2].set(xlabel='Cosine cost',ylabel='H0 / paragraph count',title='Endpoint obligation PH')
 axes[0].legend();fig.tight_layout();fig.savefig(O/'profiles.png',dpi=170);plt.close(fig)
 lines=['# Profile-based clustering','',
  'Instead of a single magnitude average or a few topology numbers, this experiment uses full sampled curves: nine magnitude inverse scales (0.1–10), 41 cosine-cost values (0–2) for supported-vertex coverage and H0/H1 Betti curves. Each segment retains curve levels and end-minus-start changes. Three actual own messages and nine team messages are retained from round 3 onward.',
  '', 'Magnitude profiles use (M(t)−1)/max(1, occurrence_count−1); this reduces count dependence but does not make magnitude count-independent. Identical vectors remain deduplicated in M. H0 divides by paragraph count; H1 divides by max(1,(n−1)(n−2)/2). Coverage is a fraction. The four blocks receive normalized curve-integration weights. Missing reviewer curves are median-imputed; no missing indicators enter clustering.',
  '', 'Primary distance integrates squared profile differences over log magnitude scale and linear cosine cost; no learned coordinate scaling is used. Mean curves lose witness/bar identities; Betti curves can coincide despite different diagrams. This profile view complements the saved full diagrams rather than replacing them.',
  '', '| Profile cluster | Segments | Runs |','|---|---:|---:|']
 for g in groups:lines.append(f"| {g['cluster']} | {g['segments']} | {g['runs']} |")
 lines+=['',f'Primary silhouette: {summary["silhouette"]:.3f}. Cluster numbering is separate from earlier scalar and consensus numbering.','',
  '| Control | Adjusted Rand agreement |','|---|---:|']
 for s in controls:lines.append(f"| {s['control']} | {s['ARI']:.3f} |")
 lines+=['',f'Post-fit task NMI: {summary["task_NMI"]:.3f}; phase NMI: {summary["phase_NMI"]:.3f}. The temporal streak can encode elapsed round even without an explicit round input.',
  '', 'Agreement near 1 means the same partition; near 0 means chance-level agreement. Profile use avoids selecting one kernel scale/cost but cannot eliminate preprocessing, scale-range, reference, cardinality or duration dependence. Standard/robust scaling controls retain equal block weighting after coordinate scaling. All tests are exploratory on eight runs and overlapping segments. No behavior annotations are used; no biological or behavioral meaning is assigned.',
  '', 'The profile experiment also changes count normalization and distance weighting. Greater duration robustness therefore cannot be attributed solely to keeping profiles. Curves preserve more scale information, but still lose some topology/witness identity.',
  '', 'Broad-scale H0/paragraph-count tends to 1/n when a message forms one connected component, so this normalization retains paragraph-count information. The finite-H0-only control excludes essential H0 bars and normalizes finite bars by max(1,n−1); it tests whether this broad-scale plateau drives the partition, without asserting that essential classes are irrelevant.',
  '', 'Saved numerical curves and plots can be inspected before later source interpretation. This experiment is retrospective; the overall fit uses all current segments. No paid API calls or new encoder downloads.']
 (R/'PROFILE_RESULTS.md').write_text('\n'.join(lines)+'\n');print('\n'.join(lines))
if __name__=='__main__':main()
