"""Barcode-shape descriptors and exact H0/H1 multiway Dowker /reviewer pilot.
All scores use cached message embeddings. No semantic labels or paid calls.
"""
import json,csv,itertools,collections,time
import numpy as np
from sklearn.metrics import adjusted_rand_score
import geometry_ml as g
import profile_clusters as p
import support_math as sm
R=g.R;O=R/'results_higher_order'
DESCRIPTORS=['finite_count_normalized','total_lifetime_normalized','entropy_normalized','dominance','birth_mean_normalized','lifetime_mean_normalized','lifetime_max_normalized']
def barcode_shape(bars,n,dim):
 finite=np.array([[b,d] for b,d in bars if d is not None and d>b+1e-10],float).reshape(-1,2)
 bound=max(1,n-1) if dim==0 else max(1,(n-1)*(n-2)/2)
 if not len(finite):return np.array([0.,0.,np.nan,np.nan,np.nan,np.nan,np.nan])
 life=finite[:,1]-finite[:,0];prob=life/life.sum();entropy=-float(prob@np.log(prob));hn=entropy/np.log(len(life)) if len(life)>1 else 0.
 return np.array([len(life)/bound,life.sum()/(2*bound),hn,float(prob.max()),finite[:,0].mean()/2,life.mean()/2,life.max()/2])
def tensor_cost(W,V,Q,visible):
 """Conjunctive proximity, not verified reasoning support. Missing visibility is inf."""
 C=np.maximum(np.maximum(g.a.distance(W,V)[:,:,None],g.a.distance(W,Q)[:,None,:]),g.a.distance(V,Q)[None,:,:])
 return np.where(np.asarray(visible,bool)[:,:,None],C,np.inf)
def ternary_filtrations(T):
 """Exact 2-skeleton of Dowker_/reviewer on (worker,obligation) pairs.
 birth(sigma)=min_j max_{i in proj_W sigma,k in proj_O sigma} T[i,j,k].
 Flattened comparator requires only the listed pairs, without their rectangular hull.
 """
 n,m,q=T.shape;vertices=[(i,k) for i in range(n) for k in range(q)];joint={};flat={}
 for size in [1,2,3]:
  for ids in itertools.combinations(range(len(vertices)),size):
   pairs=[vertices[v] for v in ids];I=sorted({i for i,k in pairs});K=sorted({k for i,k in pairs})
   bj=float(np.min(np.max(T[np.ix_(I,range(m),K)],axis=(0,2)))) if m else np.inf
   bf=float(np.min(np.max(np.array([T[i,:,k] for i,k in pairs]),axis=0))) if m else np.inf
   if np.isfinite(bj):joint[ids]=bj
   if np.isfinite(bf):flat[ids]=bf
 return joint,flat,vertices
def curve_summary(F,n):
 D=sm.persistence(F);out={}
 out['support']=np.array([sum(len(s)==1 and b<=t for s,b in F.items())/max(1,n) for t in p.COSTS])
 for dim in [0,1]:
  # H0 includes essential components here because visibility can disconnect them.
  bound=max(1,n) if dim==0 else max(1,(n-1)*(n-2)/2)
  out['H'+str(dim)]=p.betti_curve(D,dim)/bound
 return out,D

def completed_windows(run,width=3,visibility_policy='latest'):
 eventmap={e['event_id']:e for e in run['events']};own=collections.defaultdict(list);current=[]
 for e in run['events']:
  if e['actor']=='Reviewer':continue
  own[e['actor']].append(e);current.append(e)
  if len(current)!=3:continue
  n=e['round'];assert len({x['actor'] for x in current})==3
  if all(len(own[a])>=width for a in g.ACTORS):
   workers=[v for a in g.ACTORS for v in own[a][-width:]];review=[];allowed=[]
   for v in workers:
    seen=[eventmap[i] for i in v['visible_event_ids'] if eventmap[i]['actor']=='Reviewer'];latest=seen[-1] if seen else None;chosen=seen if visibility_policy=='all_visible' else ([latest] if latest else []);allowed.append([x['event_id'] for x in chosen] if visibility_policy=='all_visible' else (latest['event_id'] if latest else None))
    for rv in chosen:
     if rv['event_id'] not in [r['event_id'] for r in review]:review.append(rv)
   yield n,workers,review,allowed,current.copy()
  current=[]
def extract(runs,vec,width=3):
 cache={};audit=[];diagrams=[];receipt=[];memo={}
 def shape(ts,ws):
  if not ts or not ws:return {str(dim):np.full(7,np.nan) for dim in [0,1]},None
  key=(tuple(ts),tuple(ws))
  if key not in memo:
   D=sm.persistence(sm.filtration(list(range(len(ts))),g.a.distance(vec(ts),vec(ws))));memo[key]=({str(dim):barcode_shape(D[str(dim)],len(ts),dim) for dim in [0,1]},D)
  return memo[key]
 for run in runs:
  task=run['task']['id'].split('_')[-1];obligations=g.a.OBLIGATIONS[task];eventmap={e['event_id']:e for e in run['events']}
  for n,workers,reviews,allowed,current in completed_windows(run,width):
   out={};team=[g.a.text(e) for e in workers];reviewtexts=[g.a.text(e) for e in run['events'] if e['actor']=='Reviewer' and e['round']<n][-width:]
   channels={a+'|own':([g.a.text(e) for e in workers if e['actor']==a],)*2 for a in g.ACTORS}
   channels['team|own']=(team,team);channels['reviewer|own']=(reviewtexts,reviewtexts)
   for e in current:
    a=e['actor'];ts=g.a.units(g.a.text(e));seen=[eventmap[i] for i in e['visible_event_ids']];rv=[v for v in seen if v['actor']=='Reviewer'];peers=[]
    for other in g.ACTORS:
     pp=[v for v in seen if v['actor']==other and other!=a]
     if pp:peers+=g.a.units(g.a.text(pp[-1]))
    for label,ws in [('question',g.a.units(run['task']['question'])),('obligations',obligations),('reviewer',g.a.review_segments(rv[-1]) if rv else []),('teammates',peers)]:channels[a+'|'+label]=(ts,ws)
   for label,ws in [('question',g.a.units(run['task']['question'])),('obligations',obligations),('reviewer',g.a.review_segments(reviews[-1]) if reviews else [])]:channels['team|'+label]=(team,ws)
   for channel,(ts,ws) in channels.items():
    shapes,D=shape(ts,ws)
    for dim,values in shapes.items():out['barcode|'+channel+'|H'+dim]=values
    if D is not None:diagrams.append(dict(run_id=run['id'],round=n,channel=channel,diagram=D))
   rt=[];rids=[]
   for e in reviews:
    for text in g.a.review_segments(e):rt.append(text);rids.append(e['event_id'])
   visible=np.array([[rid==allow for rid in rids] for allow in allowed],bool).reshape(len(workers),len(rt))
   if rt:
    T=tensor_cost(vec(team),vec(rt),vec(obligations),visible);F,G,vertices=ternary_filtrations(T);joint,Dj=curve_summary(F,len(vertices));flat,Df=curve_summary(G,len(vertices))
    for label,result in [('joint',joint),('flattened',flat)]:
     for feature,curve in result.items():out['ternary|'+label+'|'+feature]=curve
    for dim in [0,1]:out['ternary|difference|H'+str(dim)]=joint['H'+str(dim)]-flat['H'+str(dim)]
    for k in range(len(obligations)):
     supported=T[:,:,k].min(1)
     out[f'ternary|obligation{k}|support']=np.array([(supported<=t).mean() for t in p.COSTS])
    # Different obligations per worker allowed here: a projection comparator.
    Dp=sm.persistence(sm.filtration(list(range(len(workers))),T.min(2)))
    for dim in [0,1]:out['ternary|projected_worker|H'+str(dim)]=p.betti_curve(Dp,dim)/max(1,len(workers) if dim==0 else (len(workers)-1)*(len(workers)-2)/2)
    edges=np.array([sum(len(s)==2 and b<=t for s,b in F.items()) for t in p.COSTS]);flat_edges=np.array([sum(len(s)==2 and b<=t for s,b in G.items()) for t in p.COSTS])
    out['ternary|coherence|edge_fraction']=np.divide(edges,flat_edges,out=np.full(41,np.nan),where=flat_edges>0)
    audit.append(dict(run_id=run['id'],round=n,rectangle_edge_delay_max=max((F.get(s,2)-b for s,b in G.items() if len(s)==2),default=0),exact_joint_flat_barcode_W1=sm.w1(Dj,Df),H0_difference_area=float(np.abs(joint['H0']-flat['H0'])@p.quadrature(p.COSTS)),H1_difference_area=float(np.abs(joint['H1']-flat['H1'])@p.quadrature(p.COSTS)),reviewer_visible_fraction=float(visible.any(1).mean()),joint_essential_H1=sum(d is None for b,d in Dj['1'])))
    diagrams.extend([dict(run_id=run['id'],round=n,channel='ternary|'+label,diagram=D) for label,D in [('joint',Dj),('flattened',Df),('projected_worker',Dp)]])
   else:
    for label in ['joint','flattened']:
     for feature in ['support','H0','H1']:out['ternary|'+label+'|'+feature]=np.full(41,np.nan)
    for dim in [0,1]:out['ternary|difference|H'+str(dim)]=np.full(41,np.nan);out['ternary|projected_worker|H'+str(dim)]=np.full(41,np.nan)
    for k in range(len(obligations)):out[f'ternary|obligation{k}|support']=np.full(41,np.nan)
    out['ternary|coherence|edge_fraction']=np.full(41,np.nan)
   cache[run['id'],n]=out
   receipt.append(dict(run_id=run['id'],round=n,worker_event_ids=[e['event_id'] for e in workers],reviewer_event_ids=[e['event_id'] for e in reviews],visible_latest_review_by_worker=allowed,reviewer_segment_event_ids=rids,events_sha256=run['events_sha256']))
 return cache,audit,diagrams,receipt

def extras(cache,rows,blocks,mode):
 keys=sorted(k for k in next(iter(cache.values())) if k.split('|')[0] in blocks);parts=['level'] if mode=='levels' else ['net'] if mode=='changes' else ['level','net'];weights=[];names=[]
 counts=collections.Counter(k.split('|')[0] for k in keys)
 for key in keys:
  size=len(next(iter(cache.values()))[key]);cw=np.ones(size)/size if key.startswith('barcode|') else p.quadrature(p.COSTS)
  for part in parts:
   names.extend(f'{key}|{part}|{j}' for j in range(size));weights.extend(np.sqrt(cw/(counts[key.split('|')[0]]*len(parts))))
 X=[]
 for r in rows:
  values=[]
  for key in keys:
   vv=np.array([cache[r['run_id'],n][key] for n in range(r['start_round'],r['end_round']+1)])
   for part in parts:values.extend(vv.mean(0) if part=='level' else vv[-1]-vv[0])
  X.append(values)
 return np.asarray(X),np.asarray(weights),names

def paths(rows,labels):
 import metric_paths as m
 out=[]
 for run in sorted({r['run_id'] for r in rows}):
  ids=[i for i,r in enumerate(rows) if r['run_id']==run];d=m.path_description([rows[i]['end_round'] for i in ids],labels[ids]);out.append(dict(run_id=run,changes=len(d['spells'])-1,returns=len(d['returns']),longest=max(s['observed_endpoints'] for s in d['spells'])))
 return out

def main():
 O.mkdir(exist_ok=True);runs=g.a.load_study(R/'data/study');vec=g.load_vectors();start=time.time();cache,audit,diagrams,receipt=extract(runs,vec)
 (O/'round_channels.json').write_text(json.dumps([dict(run_id=run,round=n,**{k:v.tolist() for k,v in z.items()}) for (run,n),z in cache.items()]));(O/'diagrams.json').write_text(json.dumps(diagrams));(O/'visibility_receipts.json').write_text(json.dumps(receipt,indent=2));g.a.writecsv(O/'ternary_audit.csv',audit)
 print('Extracted',len(cache),'rounds in',round(time.time()-start,1),'seconds',flush=True)
 base_saved=json.loads((g.O/'round_channels.json').read_text());base={(r['run_id'],r['round']):{k:np.array(v) for k,v in r.items() if k not in ['run_id','round']} for r in base_saved}
 with (R/'results/temporal_pair_support.csv').open() as f:support=list(csv.DictReader(f))
 summaries=[];assignments=[];folds=[];pathrows=[];stability=[]
 for mode in ['levels','changes','both']:
  rows,B,names,bw=g.segments(base,support,mode=mode);baseline=g.GeometryModel().fit(B,bw,rows).predict(B)
  for variant,blocks,keepbase in [('barcode_added',['barcode'],True),('ternary_added',['ternary'],True),('both_added',['barcode','ternary'],True),('new_only',['barcode','ternary'],False)]:
   E,ew,en=extras(cache,rows,blocks,mode);X=np.column_stack((B,E)) if keepbase else E;weights=np.r_[bw,ew] if keepbase else ew
   model=g.GeometryModel().fit(X,weights,rows);L=model.predict(X);summary=dict(mode=mode,variant=variant,segments=len(rows),dimensions=X.shape[1],variance_retained=float(model.variance),ARI_existing=float(adjusted_rand_score(baseline,L)),sizes=np.bincount(L,minlength=3).tolist());summaries.append(summary)
   np.savez_compressed(O/f'{mode}_{variant}_model.npz',imputer_medians=model.imputer.statistics_,weights=weights,components=model.components,mean=model.mean,centers=model.cluster.cluster_centers_)
   (O/f'{mode}_{variant}_feature_names.json').write_text(json.dumps(names+en if keepbase else en));assignments.extend(dict(**r,mode=mode,variant=variant,cluster=int(l)+1) for r,l in zip(rows,L));pathrows.extend(dict(mode=mode,variant=variant,**r) for r in paths(rows,L+1))
   for task in sorted({r['task'] for r in rows}):
    train=np.array([r['task']!=task for r in rows]);fit=g.GeometryModel().fit(X[train],weights,[r for r,b in zip(rows,train) if b]);pred=fit.predict(X);folds.append(dict(mode=mode,variant=variant,held_task=task,ARI_all_vs_full=float(adjusted_rand_score(L,pred)),ARI_held_vs_full=float(adjusted_rand_score(L[~train],pred[~train])) if len(set(L[~train]))>1 and len(set(pred[~train]))>1 else None))
   for width in [4,6]:
    rr,BB,nn,ww=g.segments(base,support,width=width,mode=mode);EE,we,ne=extras(cache,rr,blocks,mode);XX=np.column_stack((BB,EE)) if keepbase else EE;weights2=np.r_[ww,we] if keepbase else we;pp=g.GeometryModel().fit(XX,weights2,rr).predict(XX);lookup={(r['run_id'],r['end_round']):int(l) for r,l in zip(rows,L)};ref=np.array([lookup[r['run_id'],r['end_round']] for r in rr]);stability.append(dict(mode=mode,variant=variant,control='width'+str(width),ARI=float(adjusted_rand_score(ref,pp))));
   print(mode,variant,round(summary['ARI_existing'],3),summary['sizes'],flush=True)
 g.a.writecsv(O/'assignments.csv',assignments);g.a.writecsv(O/'holdouts.csv',folds);g.a.writecsv(O/'paths.csv',pathrows);g.a.writecsv(O/'duration_controls.csv',stability);(O/'summary.json').write_text(json.dumps(summaries,indent=2));report(summaries,folds,stability,audit,diagrams)
 plot(summaries,stability,diagrams)
 print('Completed in',round(time.time()-start,1),'seconds')
def report(summaries,folds,stability,audit,diagrams):
 lines=['# Barcode shape and ternary relational pilot','', 'Offline descriptive analysis of eight runs. Inputs remain geometry and temporal support only. No correctness/progress labels, answer fields, repetition scores or text-size features enter the fits. Embedding proximity is not verified logical support. Source interpretation is separate.', '', '## Construction','', 'Barcode shape extends H0/H1 with finite-bar count normalized by vertex/cycle bounds, total lifetime normalized by twice those bounds, entropy normalized by log(number of finite bars), largest lifetime share, mean birth /2, mean lifetime /2, and maximum lifetime /2. Essential bars are excluded from these descriptors and retained in exported diagrams. Empty finite barcodes have count and total zero but undefined entropy/dominance/lifetime statistics; missing relations are entirely NaN. Training-only median imputation handles missing descriptors. Scale is cosine cost [0,2], not rounds.', '', 'Ternary tensor uses nine recent full worker messages, paragraphs/issue segments from each message’s latest visible reviewer event, and three fixed obligations. T(w,r,o)=max(cosine_cost(w,r),cosine_cost(w,o),cosine_cost(r,o)); invisible reviewer tuples have infinite cost. Visibility is frozen at each worker event. The tensor is a conjunction of pairwise proximity; it is not an independently observed three-way logical interaction. Worker messages are full-text units to keep the product construction small. Paragraph-level and whole-message geometries are therefore distinct observation scales.', '', 'The implemented complex is the paper’s multiway Dowker /reviewer complex on worker×obligation vertices. A simplex is born at min_reviewer max_{worker in projection, obligation in projection} T: the same reviewer must witness its complete worker–obligation rectangle. Exact H0/H1 uses all vertices, edges and triangles; the 2-skeleton suffices in these dimensions. We do not implement all seven ternary homotopy types or relative persistence here.', '', 'The flattened comparator uses ordinary Dowker on listed worker–obligation pairs with reviewer witnesses, without requiring cross-pairs. Joint is a subcomplex of flattened at every cost. A further projection allows each worker a different obligation. H0 includes essential components in the ternary curves, because visibility restrictions can retain disconnection; this differs deliberately from base H0’s finite-component-only convention. Joint/flat support is identical by construction, so topology/coherence and obligation-specific support carry the differences. No claim of equivalence is made between these non-equivalent comparator constructions.', '', '## Unsupervised comparison','', 'Same weighted PCA (10 components), three-group k-means and equal total influence per run as the existing experiment. Base families keep their previous weights; each added descriptor block has total squared weight one. There is no automatic feature standardization. Level, change and combined representations are compared separately; cluster IDs are arbitrary. Full fits are descriptive, with whole-question omissions refitting all preprocessing on the remaining questions. ARI measures partition sensitivity, not prediction accuracy.', '', '| Representation | Addition | ARI with existing | Group sizes | Median question-omission ARI | Width 4 / 6 ARI |','|---|---|---:|---|---:|---|']
 for r in summaries:
  fs=[x['ARI_all_vs_full'] for x in folds if x['mode']==r['mode'] and x['variant']==r['variant']];cs=[x['ARI'] for x in stability if x['mode']==r['mode'] and x['variant']==r['variant']];lines.append(f"| {r['mode']} | {r['variant']} | {r['ARI_existing']:.3f} | {r['sizes']} | {np.median(fs):.3f} | {' / '.join(f'{x:.3f}' for x in cs)} |")
 count=len(audit);different=sum(r['H0_difference_area']>1e-10 or r['H1_difference_area']>1e-10 for r in audit)
 h1=[d for d in diagrams if d['channel']=='ternary|joint'];h1nonempty=sum(bool(d['diagram']['1']) for d in h1)
 lines+=['', '## Relational information retained','', f'{different}/{count} reviewer-available snapshots have different joint versus flattened H0/H1 curves. {h1nonempty}/{len(h1)} joint snapshots have at least one H1 bar (finite or essential). These are structural differences under the chosen relation, not evidence that the additional information identifies drift.', '', 'Files include exact barcodes, full descriptor/filtration curves, visibility receipts, assignments, frozen models, whole-question stability controls and path summaries. Count metadata in receipts/audits is not a model feature. Empty/missing structure is not treated as proof of compression. Magnitude profiles and labelled temporal-support channels remain in all added-to-base variants.', '', '## Findings for the target' , '', 'The level representation is mostly preserved by the added descriptors; this is redundancy with our existing states, not new behavioral validation. Change-based partitions respond to the additions but remain sensitive to segment duration. The current ternary observation model is not showing a rich additional H0/H1 signature. Keep obligation-specific support and edge coherence available, while treating the concentration hypothesis as untested in the many channels with no or only one finite H1 bar. No activation-space compression result has been replicated here.', '', '## Paper sources','', 'Fay et al., The Shape of Adversarial Influence: https://arxiv.org/html/2505.20435v3 — provides empirical activation-space hypotheses and barcode statistics, not validation of message-space drift.', '', 'de Silva et al., Dowker’s theorem for higher-order relations: https://link.springer.com/article/10.1007/s41468-026-00239-x — Definition 5.3.2 supplies the multiway /reviewer construction; Definition 5.1.1 supplies simplexification. The theorem concerns correctly constructed relations and maps, not the behavioral interpretation of embedding proximity.']
 finite_h1=collections.Counter(sum(d is not None for b,d in r['diagram']['1']) for r in diagrams if not r['channel'].startswith('ternary'))
 exact_different=sum(r['exact_joint_flat_barcode_W1']>1e-10 for r in audit);edge_different=sum(r['rectangle_edge_delay_max']>1e-10 for r in audit)
 lines += ['', '## Exact and sparse-barcode checks', '', f'Exact H0/H1 barcodes differ in {exact_different}/{count} joint/flattened comparisons; some individual edge is delayed in {edge_different}/{count}. A changed relation can therefore be invisible to these homology summaries. Edge coherence retains a distinct relation-level measurement.', '', f'Finite H1 multiplicities across non-ternary channel snapshots: {dict(sorted(finite_h1.items()))}. A single bar has entropy zero and dominance one by definition. Only multi-bar cases provide nontrivial concentration; missing and empty barcodes cannot establish compression.']
 if (O/'visibility_summary.json').exists():
  v=json.loads((O/'visibility_summary.json').read_text());lines += ['', '## Reviewer visibility sensitivity', '', f"Allowing every actually visible past review, rather than only each worker’s latest review, changes joint H0 curves in {v['changed_H0']}/{v['snapshots']} snapshots and H1 in {v['changed_H1']}. The alternate policy has H1 bars in {v['nonempty_H1']} snapshots. Both policies respect event-level visibility; no future review is used. Reviewer epoch restrictions can drive fragmentation independently of content. Visibility-policy choice must therefore accompany the geometry, rather than silently interpreting all disconnection as agent drift."]
 if (O/'review_notes.json').exists():
  notes=json.loads((O/'review_notes.json').read_text());packets=json.loads((O/'source_packets.json').read_text());by={n['packet_id']:n for n in notes};lines += ['', '## Post hoc source inspection', '', 'Three metric-selected contexts were inspected by the assistant after fitting, with metric results visible. This is not blinded or independent adjudication. None of these judgments enters model training.', '', '| Packet | Selection | Interpretation |','|---|---|---|']
  for packet in packets:lines.append(f"| {packet['packet_id']} | {packet['reason']} | {by[packet['packet_id']]['finding']} |")
 (R/'HIGHER_ORDER_RESULTS.md').write_text('\n'.join(lines)+'\n')
def refresh_report():
 def read(name):
  with (O/name).open() as f:return list(csv.DictReader(f))
 folds=read('holdouts.csv');stability=read('duration_controls.csv');audit=read('ternary_audit.csv')
 for r in folds:r['ARI_all_vs_full']=float(r['ARI_all_vs_full'])
 for r in stability:r['ARI']=float(r['ARI'])
 for r in audit:
  for k in ['H0_difference_area','H1_difference_area','exact_joint_flat_barcode_W1','rectangle_edge_delay_max']:r[k]=float(r[k])
 report(json.loads((O/'summary.json').read_text()),folds,stability,audit,json.loads((O/'diagrams.json').read_text()))
def plot(summaries,stability,diagrams):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(12,4.8))
 variants=['barcode_added','ternary_added','both_added'];colors=['#3949ab','#00897b','#ef6c00']
 for variant,color in zip(variants,colors):
  vals=[next(r['ARI_existing'] for r in summaries if r['mode']==mode and r['variant']==variant) for mode in ['levels','changes','both']]
  axes[0].plot(['Levels','Changes','Both'],vals,'o-',label=variant.replace('_added',''),color=color)
 axes[0].set_ylabel('ARI with preceding geometry partition');axes[0].set_ylim(-.05,1.05);axes[0].legend();axes[0].grid(alpha=.2);axes[0].set_title('Added descriptors mostly preserve level states')
 counts=collections.Counter(sum(d is not None for b,d in r['diagram']['1']) for r in diagrams if not r['channel'].startswith('ternary'))
 xx=sorted(counts);axes[1].bar([str(x) for x in xx],[counts[x] for x in xx],color='#546e7a');axes[1].set_yscale('log');axes[1].set_xlabel('Number of finite H1 bars');axes[1].set_ylabel('Channel snapshots (log scale)');axes[1].set_title('Nontrivial H1 concentration is sparsely observed')
 for i,x in enumerate(xx):axes[1].text(i,counts[x]*1.08,str(counts[x]),ha='center')
 axes[1].set_ylim(.7,max(counts.values())*2);fig.suptitle('Descriptive comparison: eight runs, overlapping snapshots');fig.tight_layout();fig.savefig(O/'comparison.png',dpi=160);plt.close(fig)
if __name__=='__main__':main()
