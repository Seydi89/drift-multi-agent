"""Unsupervised weighted PCA + clustering, using only geometry/support profiles."""
import json,csv,collections,itertools
import numpy as np
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import adjusted_rand_score,silhouette_score
import analyze as a
import profile_clusters as p
import support_math as sm
R=a.ROOT;O=R/'results_geometry_ml';ACTORS=['A','B','C'];FAMILIES=['magnitude','Dowker','PH','temporal']
def load_vectors():
 texts=json.loads((R/'results/texts.json').read_text());V=np.load(R/'results/embeddings.npz')['full'];index={t:i for i,t in enumerate(texts)}
 return lambda texts:V[[index[t] for t in texts]]
def relation(X,W):
 C=a.distance(X,W);D=sm.persistence(sm.filtration(list(range(len(X))),C))
 finite={'0':[b for b in D['0'] if b[1] is not None],'1':D['1']}
 return {'support':np.array([(C.min(1)<=t).mean() for t in p.COSTS]),
  'H0':p.betti_curve(finite,0)/max(1,len(X)-1),
  'H1':p.betti_curve(D,1)/max(1,(len(X)-1)*(len(X)-2)/2)}
def round_cache(runs,vec):
 cache={};rel_cache={};mag_cache={}
 def mag(ts):
  ts=tuple(ts)
  if ts not in mag_cache:mag_cache[ts]=p.magnitude_curve(vec(ts),len(ts))
  return mag_cache[ts]
 def rel(ts,ws):
  key=(tuple(ts),tuple(ws))
  if key not in rel_cache:rel_cache[key]=relation(vec(ts),vec(ws))
  return rel_cache[key]
 def put(z,channel,ts,ws):
  if not ws:
   z['Dowker|'+channel]=np.full(41,np.nan)
   for dim in ['H0','H1']:z['PH|'+channel+'|'+dim]=np.full(41,np.nan)
   return
  rr=rel(ts,ws);z['Dowker|'+channel]=rr['support']
  for dim in ['H0','H1']:z['PH|'+channel+'|'+dim]=rr[dim]
 for run in runs:
  own=collections.defaultdict(list);reviews=[];round_records={};event_map={e['event_id']:e for e in run['events']};task=run['task']['id'].split('_')[-1]
  question=a.units(run['task']['question']);obligations=a.OBLIGATIONS[task]
  for e in run['events']:
   if e['actor']=='Reviewer':reviews.append(e);continue
   actor=e['actor'];ts=a.units(a.text(e));z={};own[actor].append(e)
   z['magnitude|'+actor+'|message']=mag(ts)
   owntexts=[a.text(v) for v in own[actor][-3:]];z['magnitude|'+actor+'|own']=mag(owntexts)
   put(z,actor+'|question',ts,question);put(z,actor+'|obligations',ts,obligations)
   # Witnesses must be visible at the time of this worker message.
   visible=[event_map[x] for x in e.get('visible_event_ids',[]) if x in event_map]
   other=[]
   for who in ACTORS:
    if who==actor:continue
    vv=[v for v in visible if v['actor']==who]
    ws=a.units(a.text(vv[-1])) if vv else []
    put(z,actor+'|peer_'+who,ts,ws)
    other.extend(ws)
   put(z,actor+'|teammates',ts,other)
   vr=[v for v in visible if v['actor']=='Reviewer']
   put(z,actor+'|reviewer',ts,a.review_segments(vr[-1]) if vr else [])
   # Within-agent topology uses own recent messages as vertices and witnesses.
   rr=rel(owntexts,owntexts)
   for dim in ['H0','H1']:z['PH|'+actor+'|internal|'+dim]=rr[dim]
   round_records[actor]=z
   if len(round_records)<3:continue
   n=e['round']
   if n>=3:
    out={k:v for who in ACTORS for k,v in round_records[who].items()}
    team=[a.text(v) for who in ACTORS for v in own[who][-3:]]
    out['magnitude|team']=mag(team)
    for name,ws in [('question',question),('obligations',obligations),('reviewer',a.review_segments(reviews[-1]) if reviews else [])]:put(out,'team|'+name,team,ws)
    rr=rel(team,team)
    for dim in ['H0','H1']:out['PH|team|internal|'+dim]=rr[dim]
    reviewtexts=[a.text(v) for v in reviews[-3:]]
    out['magnitude|reviewer|own']=mag(reviewtexts) if reviewtexts else np.full(9,np.nan)
    if reviewtexts:
     rr=rel(reviewtexts,reviewtexts)
     for dim in ['H0','H1']:out['PH|reviewer|internal|'+dim]=rr[dim]
    else:
     for dim in ['H0','H1']:out['PH|reviewer|internal|'+dim]=np.full(41,np.nan)
    cache[run['id'],n]=out
   round_records={}
 return cache
def segments(cache,support,width=3,mode='both',omit=None,omit_anchor=None):
 keys=sorted(next(iter(cache.values())));keys=[k for k in keys if k.split('|')[0]!=omit]
 if omit_anchor:
  keys=[k for k in keys if not ((omit_anchor in k.split('|')) if omit_anchor!='peers' else ('teammates' in k or '|peer_' in k))]
 rows=[];X=[];names=[];weights=[];cw=np.sqrt(p.quadrature(p.COSTS));mw=np.sqrt(p.quadrature(np.log(sm.SCALES)))
 parts={'levels':['level'],'changes':['net'],'both':['level','net']}[mode]
 counts=collections.Counter(k.split('|')[0] for k in keys)
 for key in keys:
  family=key.split('|')[0];w=mw if family=='magnitude' else cw
  for part in parts:
   for j,ww in enumerate(w):names.append(f'{key}|{part}|{j}');weights.append(ww/np.sqrt(counts[family]*len(parts)))
 if omit!='temporal':
  for pair in ['AB','AC','BC']:
   for threshold in [.2,.35,.5]:
    for part in parts:
     for measure in ['supported','streak']:names.append(f'temporal|{pair}|{threshold}|{part}|{measure}');weights.append(1/np.sqrt(9*len(parts)*2))
 ss={(r['run_id'],int(r['round']),r['pair'],float(r['threshold'])):r for r in support}
 for run,end in sorted(cache):
  start=end-width+1
  if start<3 or any((run,n) not in cache for n in range(start,end+1)):continue
  v=[]
  for key in keys:
   values=np.array([cache[run,n][key] for n in range(start,end+1)])
   for part in parts:v.extend(values.mean(0) if part=='level' else values[-1]-values[0])
  if omit!='temporal':
   for pair in ['AB','AC','BC']:
    for threshold in [.2,.35,.5]:
     streak=np.array([float(ss[run,n,pair,threshold]['consecutive_supported_rounds']) for n in range(start,end+1)])
     values=np.column_stack([streak>0,np.log1p(streak)/np.log(25)])
     for part in parts:v.extend(values.mean(0) if part=='level' else values[-1]-values[0])
  rows.append(dict(run_id=run,task=run.split('_')[1],start_round=start,end_round=end));X.append(v)
 return rows,np.asarray(X),names,np.asarray(weights)
def run_weights(rows):
 counts=collections.Counter(r['run_id'] for r in rows)
 return np.array([1/counts[r['run_id']] for r in rows])
def predict_frozen(X,state):
 """Apply exported physical-preprocessing model; never learn from inference data."""
 Z=np.where(np.isnan(X),state['imputer_medians'],X)*state['weights']
 scores=(Z-state['mean'])@state['components'].T
 return np.argmin(np.sum((scores[:,None,:]-state['centers'][None,:,:])**2,axis=2),axis=1)
class GeometryModel:
 def __init__(self,components=10,groups=3,scaling='physical'):
  self.n=components;self.k=groups;self.scaling=scaling
 def fit(self,X,weights,rows):
  self.weights=weights;self.imputer=SimpleImputer(strategy='median',keep_empty_features=True);Z=self.imputer.fit_transform(X)
  self.scaler=StandardScaler().fit(Z) if self.scaling=='standard' else None
  if self.scaler is not None:Z=self.scaler.transform(Z)
  Z=Z*weights;rw=run_weights(rows);rw=rw/rw.sum();self.mean=np.sum(Z*rw[:,None],axis=0)
  # Equal total influence per training run for PCA and clustering.
  _,singular,V=np.linalg.svd((Z-self.mean)*np.sqrt(rw[:,None]),full_matrices=False)
  count=min(self.n,len(rows)-1,Z.shape[1]);self.components=V[:count];self.variance=(singular[:count]**2).sum()/max(1e-15,(singular**2).sum())
  scores=(Z-self.mean)@self.components.T
  self.cluster=KMeans(n_clusters=self.k,n_init=20,random_state=173).fit(scores,sample_weight=rw*len(rows))
  return self
 def transform(self,X):
  Z=self.imputer.transform(X)
  if self.scaler is not None:Z=self.scaler.transform(Z)
  Z=Z*self.weights;return Z,(Z-self.mean)@self.components.T
 def predict(self,X):return self.cluster.predict(self.transform(X)[1])
 def diagnostics(self,X):
  Z,T=self.transform(X);residual=Z-self.mean-T@self.components
  return dict(reconstruction_error=float(np.sum(residual**2)/max(1e-15,np.sum((Z-self.mean)**2))),center_error=float(np.mean(np.min(self.cluster.transform(T)**2,axis=1))))
def main():
 O.mkdir(exist_ok=True);vec=load_vectors();runs=a.load_study(R/'data/study');cache=round_cache(runs,vec)
 (O/'round_channels.json').write_text(json.dumps([dict(run_id=k[0],round=k[1],**{c:v.tolist() for c,v in z.items()}) for k,z in cache.items()]))
 with (R/'results/temporal_pair_support.csv').open() as f:support=list(csv.DictReader(f))
 summaries=[];folds=[];assignments=[];controls=[];loadings=[];transitions=[];descriptions=[]
 for mode in ['levels','changes','both']:
  rows,X,names,w=segments(cache,support,mode=mode);model=GeometryModel().fit(X,w,rows);L=model.predict(X);Z,T=model.transform(X)
  np.savez_compressed(O/(mode+'_features.npz'),features=X,weights=w,scores=T,labels=L,components=model.components,mean=model.mean)
  (O/(mode+'_feature_names.json')).write_text(json.dumps(names,indent=2))
  # Portable frozen numeric model, without executable serialization.
  np.savez_compressed(O/(mode+'_model.npz'),imputer_medians=model.imputer.statistics_,weights=w,components=model.components,mean=model.mean,centers=model.cluster.cluster_centers_)
  state=np.load(O/(mode+'_model.npz'));assert np.array_equal(predict_frozen(X,state),L)
  groups=[int(sum(L==l)) for l in range(3)]
  summaries.append(dict(mode=mode,segments=len(rows),features=X.shape[1],components=len(model.components),variance_retained=float(model.variance),group_sizes=groups,silhouette=float(silhouette_score(T,L))))
  for r,l,t in zip(rows,L,T):assignments.append(dict(mode=mode,**r,cluster=int(l)+1,PC1=float(t[0]),PC2=float(t[1])))
  for cluster in range(3):
   prefix_of=lambda name:name if name.startswith('temporal|') else name.rsplit('|',1)[0]
   for prefix in dict.fromkeys(prefix_of(name) for name in names):
    jj=[i for i,name in enumerate(names) if prefix_of(name)==prefix]
    ww=p.quadrature(np.log(sm.SCALES)) if prefix.startswith('magnitude|') else p.quadrature(p.COSTS) if len(jj)==41 else np.ones(len(jj))/len(jj)
    values=X[:,jj]@ww;run_means=[]
    for run in sorted({r['run_id'] for r,l in zip(rows,L) if l==cluster}):
     vv=[v for v,r,l in zip(values,rows,L) if l==cluster and r['run_id']==run and np.isfinite(v)]
     if vv:run_means.append(float(np.mean(vv)))
    descriptions.append(dict(mode=mode,cluster=cluster+1,channel=prefix,equal_run_mean=float(np.mean(run_means)) if run_means else None,runs_with_measure=len(run_means)))
  for pc,component in enumerate(model.components[:3],1):
   contribution=collections.defaultdict(float)
   for name,val in zip(names,component):contribution['|'.join(name.split('|')[:-1])]+=float(val**2)
   for name,val in sorted(contribution.items(),key=lambda kv:-kv[1])[:12]:loadings.append(dict(mode=mode,PC=pc,channel=name,squared_loading=val))
  for family in ['run_id','task']:
   for value in sorted({r[family] for r in rows}):
    train=np.array([r[family]!=value for r in rows]);test=~train
    fit=GeometryModel().fit(X[train],w,[r for r,b in zip(rows,train) if b]);pred=fit.predict(X)
    held=fit.diagnostics(X[test]);trained=fit.diagnostics(X[train]);nc=len(set(L[test]));npred=len(set(pred[test]))
    folds.append(dict(mode=mode,holdout=family,value=value,train_segments=int(train.sum()),held_segments=int(test.sum()),full_partition_groups=nc,held_predicted_groups=npred,held_ARI_vs_full_fit=float(adjusted_rand_score(L[test],pred[test])) if nc>1 and npred>1 else None,all_endpoint_ARI_vs_full_fit=float(adjusted_rand_score(L,pred)),train_reconstruction=trained['reconstruction_error'],held_reconstruction=held['reconstruction_error'],center_error_ratio=held['center_error']/max(1e-15,trained['center_error'])))
  for control,args,kwargs in [('width4',{'width':4},{}),('width6',{'width':6},{}),('PCA5',{}, {'components':5}),('PCA20',{}, {'components':20}),('standard_scaling',{}, {'scaling':'standard'}),('groups2',{}, {'groups':2}),('groups4',{}, {'groups':4})]+[('omit_'+fam,{'omit':fam},{}) for fam in FAMILIES]+[('omit_anchor_'+anchor,{'omit_anchor':anchor},{}) for anchor in ['question','reviewer','peers']]:
   rr,Y,nn,ww=segments(cache,support,mode=mode,**args);fit=GeometryModel(**kwargs).fit(Y,ww,rr);other=fit.predict(Y);lookup={(r['run_id'],r['end_round']):int(l) for r,l in zip(rows,L)}
   controls.append(dict(mode=mode,control=control,segments=len(rr),ARI=float(adjusted_rand_score([lookup[r['run_id'],r['end_round']] for r in rr],other))))
  for run in sorted({r['run_id'] for r in rows}):
   seq=[(r,l) for r,l in zip(rows,L) if r['run_id']==run]
   for (prev,lp),(cur,lc) in zip(seq,seq[1:]):transitions.append(dict(mode=mode,run_id=run,from_round=prev['end_round'],to_round=cur['end_round'],from_group=int(lp)+1,to_group=int(lc)+1))
  print(json.dumps(summaries[-1]),flush=True)
 a.writecsv(O/'assignments.csv',assignments);a.writecsv(O/'holdouts.csv',folds);a.writecsv(O/'controls.csv',controls);a.writecsv(O/'loadings.csv',loadings);a.writecsv(O/'transitions.csv',transitions);a.writecsv(O/'group_channels.csv',descriptions)
 (O/'summary.json').write_text(json.dumps(summaries,indent=2));report(summaries,folds,controls);inspect_numeric_models(assignments)
 plot(assignments)
def plot(assignments):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,3,figsize=(13,4))
 for ax,mode in zip(axes,['levels','changes','both']):
  rr=[r for r in assignments if r['mode']==mode]
  for run in sorted({r['run_id'] for r in rr}):
   seq=[r for r in rr if r['run_id']==run];ax.plot([r['PC1'] for r in seq],[r['PC2'] for r in seq],alpha=.25,color='gray')
  for cluster,color in [(1,'#440154'),(2,'#21918c'),(3,'#d5b600')]:
   points=[r for r in rr if int(r['cluster'])==cluster]
   ax.scatter([r['PC1'] for r in points],[r['PC2'] for r in points],s=18,color=color,label=f'Group {cluster}')
  ax.set(title=mode,xlabel='PC1',ylabel='PC2');ax.legend(fontsize=8)
 fig.suptitle('Geometry-only PCA: run paths and descriptive groups');fig.tight_layout();fig.savefig(O/'pca_paths.png',dpi=160);plt.close(fig)
def inspect_numeric_models(assignments):
 family=[];representatives=[]
 for mode in ['levels','changes','both']:
  names=json.loads((O/(mode+'_feature_names.json')).read_text());data=np.load(O/(mode+'_features.npz'));state=np.load(O/(mode+'_model.npz'));rr=[r for r in assignments if r['mode']==mode]
  for i,component in enumerate(data['components'][:3],1):
   for f in FAMILIES:family.append(dict(mode=mode,PC=i,family=f,squared_loading=float(sum(v*v for name,v in zip(names,component) if name.split('|')[0]==f))))
  for cluster in range(3):
   ids=np.flatnonzero(data['labels']==cluster);rank=sorted(ids,key=lambda i:np.sum((data['scores'][i]-state['centers'][cluster])**2));seen=set()
   for i in rank:
    if rr[i]['run_id'] in seen:continue
    seen.add(rr[i]['run_id']);representatives.append(dict(mode=mode,cluster=cluster+1,run_id=rr[i]['run_id'],start_round=int(rr[i]['start_round']),end_round=int(rr[i]['end_round']),distance_to_center=float(np.linalg.norm(data['scores'][i]-state['centers'][cluster]))))
    if len(seen)==2:break
 a.writecsv(O/'PC_family_loadings.csv',family);a.writecsv(O/'numeric_representatives.csv',representatives)
 lines=['','## Numerical patterns to inspect','', 'The first level PC loads chiefly on individual-message magnitude profiles (about 56% of squared loading collectively for A/B/C) and temporal support. Removing PH changes the level and combined partitions little, whereas the changes-only partition responds strongly to removing PH. Dowker and anchor channels are retained even where they have little influence on a particular fit. This is evidence of different numerical roles, not grounds to discard any family.',
  '', 'The changes-only fit puts 113/146 segments in one group, with smaller groups of 11 and 22. It is sensitive to segment duration, preprocessing and PCA dimension. It should be inspected as a contrasting dynamics view rather than treated as three established regimes. The level and combined partitions are substantially more stable under whole-run/question omission, but standard scaling still changes them.',
  '', 'PC_family_loadings.csv records all family contributions to the first three PCs. group_channels.csv gives equal-run averages of named geometry channels for each group; numeric_representatives.csv selects up to two distinct-run examples nearest each centroid. None is assigned a behavioral meaning here.']
 with (R/'GEOMETRY_ML_RESULTS.md').open('a') as f:f.write('\n'.join(lines)+'\n')
def report(summaries,folds,controls):
 lines=['# Geometry-only unsupervised ML','',
  'Weighted PCA (10 components) followed by three-group k-means uses only magnitude, Dowker support, PH and temporal support. Magnitude has nine inverse scales; support and H0/H1 have 41 cosine-cost filtration values. Agent A/B/C channels remain separate. Message/own/team/reviewer magnitude, worker-to-question/obligations/each-visible-peer/pooled-teammates/reviewer relations, own/team/reviewer internal self-witness Dowker PH and labelled AB/AC/BC temporal support are retained. These are embedding relations, not logical agreement.',
  '', 'No paragraph-count feature, length, repetition score, candidate answer, correctness, progress annotation, task/run identifier or raw round number enters the model. Counts are used solely in the existing natural curve normalization. Metadata is retained for grouping holdouts and plotting. Fixed task obligation wording is part of the anchor representation. Reviewer internal channels contain up to three feedback messages; missing reviewer curves are imputed using training medians.',
  '', 'Internal PH uses recent messages as both vertices and witnesses. H0 curves exclude essential bars; H1 is normalized by the graph cycle bound. Team curves use nine recent worker messages, own curves three. Teammate/reviewer witnesses for each worker must be visible at its event, respecting sequential and independent-first protocols. The team snapshot uses information available at the completed worker round, before that round’s review.',
  '', 'Each segment is three completed rounds starting no earlier than round 3: 146 overlapping segments from eight runs. Levels = mean curve; changes = end minus start; both weights these equally. This earlier endpoint design includes rounds 5 onward, unlike the previous 122-endpoint consensus; it still misses the initial round-4 repair. All inverse-scale and filtration quadrature and family weights are fixed in advance. Primary preprocessing is median imputation and natural block weighting, followed by centering. PCA and k-means give each training run equal total weight. Standard scaling is a control, not a selected best setting.',
  '', '| Representation | Groups | PCA variance retained | Median run-holdout agreement | Median task-holdout agreement |','|---|---|---:|---:|---:|']
 for s in summaries:
  vals=lambda f:[x['all_endpoint_ARI_vs_full_fit'] for x in folds if x['mode']==s['mode'] and x['holdout']==f]
  lines.append(f"| {s['mode']} | {'/'.join(map(str,s['group_sizes']))} | {s['variance_retained']:.1%} | {np.median(vals('run_id')):.3f} | {np.median(vals('task')):.3f} |")
 lines+=['', 'Agreement columns compare each refitted holdout model’s assignments to the descriptive full-data partition on all endpoints. They measure partition sensitivity, not held-out accuracy or ground truth. Separate held-only ARIs are saved but left undefined when either partition has only one held group, avoiding misleading trivial ARI=1. Held reconstruction and distance-to-centroid diagnostics are also saved. Every fold fits imputation, optional scaling, PCA and centroids on training data only; entire runs/questions are held out together.',
  '', '| Representation | Control | Partition ARI |','|---|---|---:|']
 for x in controls:lines.append(f"| {x['mode']} | {x['control']} | {x['ARI']:.3f} |")
 lines+=['', 'ARI near 1 means similar assignments up to renaming; near 0 is chance-level partition agreement. Ablation removes a metric family before refitting PCA and clustering. These comparisons measure influence and stability, not behavioral utility. Group-count controls have different numbers of groups by design.',
  '', 'PC loadings and group transitions are saved for inspecting combinations and paths; cluster IDs are separate between representations. A path in PCA space or repeated group transition is not proof of a behavioral cycle. Overlap can induce persistence. Missing reviewer information, anchor updates, geometry normalization and temporal streaks may affect the groups. Three natural behavioral regimes, generalization, failure prediction and an NN advantage are not established.',
  '', 'Reproduce with python code/geometry_ml.py. No API key, extra collection or annotation is needed. The experiment is a PCA-based unsupervised ML fit, not an NN or supervised detector. Frozen numeric models retain training medians, quadrature/family weights, PCA means/components and cluster centroids; predict_frozen applies them without refitting.']
 (R/'GEOMETRY_ML_RESULTS.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':main()
