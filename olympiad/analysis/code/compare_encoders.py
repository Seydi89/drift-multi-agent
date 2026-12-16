"""Matched encoder comparison. Only geometry enters unsupervised models."""
import csv,json,time,os
import numpy as np
from scipy.stats import spearmanr
from sklearn.preprocessing import normalize
from sklearn.metrics import adjusted_rand_score,normalized_mutual_info_score
import keyword_hybrid as k
from encode_qwen import fingerprint,validate
R=k.R;BASE=R/'results_encoder_comparison';NEW_ENCODER=os.environ.get('SWARM_ENCODER','bge');O=BASE/(NEW_ENCODER+'_comparison')
if NEW_ENCODER not in ['bge','qwen']:raise ValueError('Unknown encoder')
def load_embeddings():
 texts=json.loads((R/'results/texts.json').read_text());f=np.load(BASE/f'{NEW_ENCODER}_embeddings.npz');receipt=json.loads(str(f['receipt']));V=f['full']
 if receipt['texts_sha256']!=fingerprint(texts) or not validate(V,texts,768 if NEW_ENCODER=='bge' else 1024).all():raise ValueError('Encoder checkpoint is incomplete or text order differs')
 return texts,V,receipt
def vectors(texts,E,km,alpha):
 E=normalize(E.astype(float),axis=1);K=km.transform(texts).toarray() if alpha else None
 V=E if not alpha else normalize(np.column_stack((np.sqrt(1-alpha)*E,np.sqrt(alpha)*K)),axis=1)
 index={t:i for i,t in enumerate(texts)}
 def vec(ts):return V[[index[t] for t in ts]]
 return vec
def load_cache(tag):
 cache={(r['run_id'],r['round']):{c:np.array(v) for c,v in r.items() if c not in ['run_id','round']} for r in json.loads((R/f'results_keyword_hybrid/round_channels_{tag}.json').read_text())}
 with (R/f'results_keyword_hybrid/temporal_support_{tag}.csv').open() as f:
  support=[dict(run_id=r['run_id'],round=int(r['round']),pair=r['pair'],threshold=float(r['threshold']),cosine_cost=float(r['cosine_cost']),consecutive_supported_rounds=int(r['consecutive_supported_rounds'])) for r in csv.DictReader(f)]
 return cache,support
def geometry(runs,vec):return k.extend_internal(k.g.round_cache(runs,vec),runs,vec),k.temporal_support(runs,vec)
def save_cache(name,cache,support):
 (O/f'{name}_channels.json').write_text(json.dumps([dict(run_id=rid,round=n,**{c:v.tolist() for c,v in z.items()}) for (rid,n),z in cache.items()]));k.g.a.writecsv(O/f'{name}_support.csv',support)
def main():
 O.mkdir(exist_ok=True);texts,E,receipt=load_embeddings();runs=k.g.a.load_study(R/'data/study');km=k.KeywordModel().fit(k.calibration_texts(runs));summary=[];controls=[];assign=[];barrows=[];families=[];labels={};stored={};row_receipt=None;start=time.time()
 for name,alpha in [('minilm',0.),('minilm_keywords',.5),(NEW_ENCODER,0.),(NEW_ENCODER+'_keywords',.5)]:
  if name.startswith('minilm'):cache,support=load_cache('0p0' if not alpha else '0p5')
  else:
   vec=vectors(texts,E,km,alpha);cache,support=geometry(runs,vec);save_cache(name,cache,support);barrows.extend(dict(encoder=name,**r) for r in k.exact_internal(runs,vec,alpha))
  stored[name]=(cache,support)
  for mode in ['levels','changes','both']:
   rows,X,names,w=k.g.segments(cache,support,mode=mode)
   if row_receipt is None:row_receipt=rows
   if rows!=row_receipt:raise ValueError('Unmatched representation endpoints')
   fit=k.g.GeometryModel().fit(X,w,rows);L=fit.predict(X);labels[name,mode]=L
   if name.startswith('minilm'):
    with (R/'results_keyword_hybrid/assignments.csv').open() as f:previous=[z for z in csv.DictReader(f) if float(z['alpha'])==alpha and z['mode']==mode]
    lookup={(z['run_id'],int(z['end_round'])):int(z['cluster']) for z in previous};baseline=[lookup[r['run_id'],r['end_round']] for r in rows]
    if adjusted_rand_score(baseline,L)!=1:raise ValueError('Cached MiniLM baseline did not reproduce')
   summary.append(dict(encoder=name,mode=mode,segments=len(rows),sizes=np.bincount(L,minlength=3).tolist(),ARI_minilm=float(adjusted_rand_score(labels['minilm',mode],L)),NMI_question=float(normalized_mutual_info_score([r['task'] for r in rows],L)),NMI_harness=float(normalized_mutual_info_score(['independent' in r['run_id'] for r in rows],L))))
   assign.extend(dict(**r,encoder=name,mode=mode,cluster=int(l)+1) for r,l in zip(rows,L));np.savez_compressed(O/f'{name}_{mode}_model.npz',imputer_medians=fit.imputer.statistics_,weights=w,components=fit.components,mean=fit.mean,centers=fit.cluster.cluster_centers_)
   for width in [4,6]:
    rr,Y,nn,ww=k.g.segments(cache,support,width=width,mode=mode);P=k.g.GeometryModel().fit(Y,ww,rr).predict(Y);lookup={(r['run_id'],r['end_round']):l for r,l in zip(rows,L)};controls.append(dict(encoder=name,mode=mode,control='width'+str(width),ARI=float(adjusted_rand_score([lookup[r['run_id'],r['end_round']] for r in rr],P))))
   if mode=='both' and name in ['minilm',NEW_ENCODER]:
    for task in sorted(set(r['task'] for r in rows)):
     train=np.array([r['task']!=task for r in rows]);P=k.g.GeometryModel().fit(X[train],w,[r for r,b in zip(rows,train) if b]).predict(X);controls.append(dict(encoder=name,mode=mode,control='held_question_'+task,ARI=float(adjusted_rand_score(L,P)),ARI_held=float(adjusted_rand_score(L[~train],P[~train]))))
  print(name,'complete',round(time.time()-start,1),'s',flush=True)
  k.g.a.writecsv(O/'assignments.csv',assign);k.g.a.writecsv(O/'controls.csv',controls);k.g.a.writecsv(O/'internal_exact.csv',barrows);(O/'summary.json').write_text(json.dumps(summary,indent=2));(O/'endpoint_receipt.json').write_text(json.dumps(row_receipt,indent=2))
 with (R/'results_keyword_hybrid/question_holdouts.csv').open() as f:
  for z in csv.DictReader(f):controls.append(dict(encoder='minilm_keywords',mode='both',control='held_question_'+z['held_task'],ARI=float(z['ARI_all_vs_full']),ARI_held=float(z['ARI_held_vs_full'])))
 # Refit both lexical calibration and geometry on training questions for hybrid holdouts.
 ref=labels[NEW_ENCODER+'_keywords','both']
 for task in sorted({r['task']['id'].split('_')[-1] for r in runs}):
  trainruns=[r for r in runs if r['task']['id'].split('_')[-1]!=task];foldkm=k.KeywordModel().fit(k.calibration_texts(trainruns));cache,support=geometry(runs,vectors(texts,E,foldkm,.5));rows,X,nn,w=k.g.segments(cache,support,mode='both');train=np.array([r['task']!=task for r in rows]);assert rows==row_receipt;P=k.g.GeometryModel().fit(X[train],w,[r for r,b in zip(rows,train) if b]).predict(X);controls.append(dict(encoder=NEW_ENCODER+'_keywords',mode='both',control='held_question_'+task,ARI=float(adjusted_rand_score(ref,P)),ARI_held=float(adjusted_rand_score(ref[~train],P[~train]))));print('held question',task,flush=True)
 # Family comparisons describe trajectory agreement; values can change with encoder calibration.
 # Compare the same geometry feature ordering across representations.
 for name,(cache,support) in stored.items():
  rows,X,names,w=k.g.segments(cache,support,mode='both');_,B,bnames,bw=k.g.segments(*stored['minilm'],mode='both');assert names==bnames
  for family in k.g.FAMILIES:
   ii=[i for i,n in enumerate(names) if n.split('|')[0]==family or ('|'+family+'|') in n];xx=X[:,ii].ravel();bb=B[:,ii].ravel();good=np.isfinite(xx)&np.isfinite(bb)
   families.append(dict(encoder=name,family=family,columns=len(ii),spearman=float(spearmanr(xx[good],bb[good]).statistic) if good.sum()>1 and np.std(xx[good])>0 else None))
 k.g.a.writecsv(O/'controls.csv',controls);k.g.a.writecsv(O/'family_agreement.csv',families)
 pairs=[]
 packets=json.loads((R/'results_keyword_hybrid/source_packets.json').read_text()) if (R/'results_keyword_hybrid/source_packets.json').exists() else []
 for packet in packets:
  ts=[e['text'] for e in packet['events']]
  for encoder,V in [('minilm',np.load(R/'results/embeddings.npz')['full']),(NEW_ENCODER,E)]:
   for alpha in [0.,.5]:
    v=vectors(texts,V,km,alpha)(ts);pairs.append(dict(packet_id=packet['packet_id'],encoder=encoder,alpha=alpha,cosine_cost=float(k.g.a.distance(v[:1],v[1:])[0,0])))
 k.g.a.writecsv(O/'fixed_source_pairs.csv',pairs);report(summary,controls,barrows,pairs,receipt)
def report(summary,controls,bars,pairs,receipt):
 lines=['# Matched encoder comparison','', 'Eight existing runs, four questions, 74 overlapping three-round late segments. This is an unsupervised representation-sensitivity study, not a validated drift detector. No behavior labels enter PCA/k-means. Own-agent/internal geometry refers to generated messages, not worker hidden activations; no native worker activations were collected.','',f"Second encoder: {receipt['model']} at {receipt['revision']}. Pooling: {receipt['pooling']}; {receipt['dtype']} inference, no instruction, identical symmetric encoding for all objects, no input truncation. MiniLM retains its existing weighted chunk-mean representation. BGE uses the same 254-content-token chunk limit and content-token-weighted aggregation, but CLS within chunks rather than mean pooling. Encoder and pooling therefore change together; this comparison cannot isolate architecture from pooling.",'','Magnitude profiles remain normalized; Dowker/PH and temporal support are recomputed. Twelve-message internal histories, visibility and all anchor channels are fixed. PCA10/k-means3 and physical feature weights are unchanged. Fixed cosine costs are not semantically calibrated across encoders; changes can reflect distance-distribution shifts. Whole-question refits measure partition stability, not predictive generalization.','', '| Representation | View | ARI vs MiniLM | Sizes | Width4 / Width6 ARI |','|---|---|---:|---|---|']
 for r in summary:
  cc=[c['ARI'] for c in controls if c['encoder']==r['encoder'] and c['mode']==r['mode'] and c['control'].startswith('width')];lines.append(f"| {r['encoder']} | {r['mode']} | {r['ARI_minilm']:.3f} | {r['sizes']} | {' / '.join(f'{v:.3f}' for v in cc)} |")
 lines+=['','Question/harness association is exported as NMI_question/NMI_harness in summary.json. These metadata are excluded from model inputs; association is descriptive and is not evidence of behavioral categories.','','## Exact internal H1','', '| Representation | Construction | Snapshots with H1 /270 | Maximum cost lifetime |','|---|---|---:|---:|']
 for name in [NEW_ENCODER,NEW_ENCODER+'_keywords']:
  for construction in ['Dowker','Rips']:
   rr=[b for b in bars if b['encoder']==name and b['construction']==construction];lines.append(f"| {name} | {construction} | {sum(b['H1_bars']>0 for b in rr)}/{len(rr)} | {max(b['H1_max_lifetime'] for b in rr):.5f} |")
 lines+=['','## Whole-question refits','', '| Representation | Held question | All-endpoint ARI | Held-endpoint ARI |','|---|---|---:|---:|']
 for c in controls:
  if c['control'].startswith('held_question'):lines.append(f"| {c['encoder']} | {c['control'].split('_')[-1]} | {c['ARI']:.3f} | {c['ARI_held']:.3f} |")
 lines+=['','Fixed source-pair costs are exported separately. These cases were selected under MiniLM hybrid geometry in the preceding experiment, not a blind test. A lower or higher distance does not establish reasoning validity. No stronger-encoder behavioral advantage can be inferred from cluster agreement, stability or number of loops alone.','', 'Official model usage: https://huggingface.co/BAAI/bge-base-en-v1.5' if NEW_ENCODER=='bge' else 'https://huggingface.co/Qwen/Qwen3-Embedding-0.6B']
 (R/('ENCODER_COMPARISON_RESULTS.md' if NEW_ENCODER=='bge' else 'QWEN_ENCODER_COMPARISON_RESULTS.md')).write_text('\n'.join(lines)+'\n')
if __name__=='__main__':main()
