"""Fixed top-TF-IDF keywords mixed with cached embeddings; no behavior labels."""
import json,csv,re,collections,itertools,time,hashlib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer,ENGLISH_STOP_WORDS
from sklearn.preprocessing import normalize
from sklearn.metrics import adjusted_rand_score
import geometry_ml as g
import internal_topology as t
R=g.R;O=R/'results_keyword_hybrid';ALPHAS=[0.,.25,.5,.75,1.];TOP_K=12
NEGATION={'no','not','never','without','cannot','neither','nor'}
STOP=set(ENGLISH_STOP_WORDS)-NEGATION
LATEX={'begin','end','mathbb','mathbf','mathrm','text','left','right','frac','cdot','quad','qquad','ldots','dots','cdots','displaystyle','underbrace','overbrace'}
TOKEN=re.compile(r'[A-Za-z][A-Za-z0-9_]*|\d+(?:\.\d+)?[A-Za-z]*|!=|<=|>=|=|<|>')
def tokenize(text):
 text=text.lower().replace('\\neq',' not_equal ').replace('\\ne ',' not_equal ').replace('\\leq',' less_equal ').replace('\\geq',' greater_equal ')
 return [x for x in TOKEN.findall(text) if x not in STOP and x not in LATEX]
def calibration_texts(runs):
 # Only fixed questions/obligations and worker contributions from rounds 1-3.
 # Reviewer feedback and all later responses are excluded from vocabulary/IDF fit.
 texts=[]
 for run in runs:
  task=run['task']['id'].split('_')[-1];texts+=g.a.units(run['task']['question'])+g.a.OBLIGATIONS[task]
  for e in run['events']:
   if e['actor'] in g.ACTORS and e['round']<=3:texts+=[g.a.text(e)]+g.a.units(g.a.text(e))
 return sorted(set(texts))
class KeywordModel:
 def __init__(self,top_k=TOP_K,ngrams=(1,2)):self.top_k=top_k;self.ngrams=ngrams
 def fit(self,texts):
  self.vectorizer=TfidfVectorizer(tokenizer=tokenize,token_pattern=None,lowercase=False,ngram_range=self.ngrams,sublinear_tf=True,norm=None,dtype=np.float64);self.vectorizer.fit(texts);self.fit_receipt=hashlib.sha256('\n'.join(sorted(texts)).encode()).hexdigest();return self
 def transform(self,texts):
  X=self.vectorizer.transform(texts).tocsr()
  for i in range(X.shape[0]):
   start,end=X.indptr[i:i+2];indices=X.indices[start:end];values=X.data[start:end]
   if len(values)>self.top_k:
    # Highest score first; vocabulary index resolves exact ties deterministically.
    keep=np.lexsort((indices,-values))[:self.top_k];mask=np.ones(len(values),bool);mask[keep]=False;values[mask]=0
  X.eliminate_zeros();return normalize(X,norm='l2',axis=1)
 def describe(self,texts):
  X=self.transform(texts);names=self.vectorizer.get_feature_names_out();out=[]
  for i,text in enumerate(texts):
   start,end=X.indptr[i:i+2];ii=X.indices[start:end];vv=X.data[start:end];order=np.lexsort((ii,-vv));out.append(dict(text=text,keywords=[dict(term=str(names[ii[j]]),weight=float(vv[j])) for j in order]))
  return out

def make_vectors(model,alpha,top_k=None):
 texts=json.loads((R/'results/texts.json').read_text());E=np.load(R/'results/embeddings.npz')['full'].astype(float);E=normalize(E,axis=1);K=model.transform(texts).toarray();valid=np.linalg.norm(K,axis=1)>0
 if alpha==0:V=E
 elif alpha==1:V=K
 else:V=normalize(np.column_stack((np.sqrt(1-alpha)*E,np.sqrt(alpha)*K)),axis=1)
 # Alpha=1 missing keyword rows are diagnosed explicitly; no claim they are valid similarity observations.
 lookup={text:i for i,text in enumerate(texts)}
 def vec(ts):return V[[lookup[text] for text in ts]]
 vec.alpha=alpha;vec.keyword_valid=valid;vec.texts=texts;vec.table=V;return vec

def temporal_support(runs,vec):
 rows=[]
 for run in runs:
  latest={};round_events=[];streak=collections.defaultdict(int)
  for e in run['events']:
   if e['actor'] not in g.ACTORS:continue
   latest[e['actor']]=e;round_events.append(e)
   if len(round_events)!=3:continue
   C=g.a.distance(vec([g.a.text(latest[a]) for a in g.ACTORS]),vec([g.a.text(latest[a]) for a in g.ACTORS]))
   for i,j in [(0,1),(0,2),(1,2)]:
    pair=g.ACTORS[i]+g.ACTORS[j]
    for threshold in [.2,.35,.5]:
     key=pair,threshold;streak[key]=streak[key]+1 if C[i,j]<=threshold else 0;rows.append(dict(run_id=run['id'],round=e['round'],pair=pair,threshold=threshold,cosine_cost=float(C[i,j]),consecutive_supported_rounds=streak[key]))
   round_events=[]
 return rows

def extend_internal(cache,runs,vec):
 # Replace only own-agent internal PH and magnitude with 12-message histories,
 # keeping all three extended channels observable at the same late endpoints.
 for run in runs:
  for n,own,reviews in t.snapshots(run):
   if n<12:continue
   for actor in g.ACTORS:
    texts=[g.a.text(e) for e in own[actor][-12:]];rr=g.relation(vec(texts),vec(texts))
    for dim in ['H0','H1']:cache[run['id'],n]['PH|'+actor+'|internal|'+dim]=rr[dim]
    cache[run['id'],n]['magnitude|'+actor+'|own']=g.p.magnitude_curve(vec(texts),len(texts))
 return {key:value for key,value in cache.items() if key[1]>=12}

def geometry(runs,model,alpha):
 vec=make_vectors(model,alpha);cache=g.round_cache(runs,vec);cache=extend_internal(cache,runs,vec);support=temporal_support(runs,vec);return cache,support,vec

def exact_internal(runs,vec,alpha):
 rows=[]
 for run in runs:
  for n,own,reviews in t.snapshots(run):
   if n<12:continue
   for actor in g.ACTORS:
    texts=[g.a.text(e) for e in own[actor][-12:]];C=g.a.distance(vec(texts),vec(texts));np.fill_diagonal(C,0.)
    for construction in ['Dowker','Rips']:
     F=g.sm.filtration(list(range(12)),C) if construction=='Dowker' else t.rips_filtration(C);D=g.sm.persistence(F);rows.append(dict(alpha=alpha,run_id=run['id'],round=n,actor=actor,construction=construction,**t.summary(D,12),diagram_json=json.dumps(D)))
 return rows

def main():
 O.mkdir(exist_ok=True);runs=g.a.load_study(R/'data/study');calibration=calibration_texts(runs);model=KeywordModel().fit(calibration);texts=json.loads((R/'results/texts.json').read_text());descriptions=model.describe(texts);(O/'keyword_units.json').write_text(json.dumps(descriptions,indent=2));(O/'calibration.json').write_text(json.dumps(dict(texts=calibration,sha256=model.fit_receipt,vocabulary=model.vectorizer.vocabulary_,idf=model.vectorizer.idf_.tolist(),top_k=TOP_K),indent=2))
 summary=[];assignments=[];controls=[];barrows=[];caches={};labels={};start=time.time()
 for alpha in ALPHAS:
  cache,support,vec=geometry(runs,model,alpha);caches[alpha]=(cache,support);barrows.extend(exact_internal(runs,vec,alpha));tag=str(alpha).replace('.','p')
  (O/f'round_channels_{tag}.json').write_text(json.dumps([dict(run_id=run,round=n,**{k:v.tolist() for k,v in r.items()}) for (run,n),r in cache.items()]));g.a.writecsv(O/f'temporal_support_{tag}.csv',support)
  for mode in ['levels','changes','both']:
   rows,X,names,w=g.segments(cache,support,mode=mode);fit=g.GeometryModel().fit(X,w,rows);L=fit.predict(X);labels[alpha,mode]=L
   summary.append(dict(alpha=alpha,mode=mode,segments=len(rows),sizes=np.bincount(L,minlength=3).tolist(),ARI_embedding=float(adjusted_rand_score(labels[0.,mode],L)),keyword_coverage=float(vec.keyword_valid.mean())))
   assignments.extend(dict(**r,alpha=alpha,mode=mode,cluster=int(l)+1) for r,l in zip(rows,L));np.savez_compressed(O/f'{mode}_{tag}_model.npz',imputer_medians=fit.imputer.statistics_,weights=w,components=fit.components,mean=fit.mean,centers=fit.cluster.cluster_centers_)
   for width in [4,6]:
    rr,Y,nn,ww=g.segments(cache,support,width=width,mode=mode);pred=g.GeometryModel().fit(Y,ww,rr).predict(Y);lookup={(r['run_id'],r['end_round']):l for r,l in zip(rows,L)};ref=[lookup[r['run_id'],r['end_round']] for r in rr];controls.append(dict(alpha=alpha,mode=mode,control='width'+str(width),ARI=float(adjusted_rand_score(ref,pred))))
  print('alpha',alpha,'coverage',vec.keyword_valid.mean(),'elapsed',round(time.time()-start,1),'seconds',flush=True)
  g.a.writecsv(O/'assignments.csv',assignments);g.a.writecsv(O/'controls.csv',controls);g.a.writecsv(O/'internal_exact.csv',barrows);(O/'summary.json').write_text(json.dumps(summary,indent=2))
 # Whole-question lexical + geometry refit for the predeclared central mixture alpha=.5.
 folds=[];rows,X,names,w=g.segments(*caches[.5],mode='both');reference=labels[.5,'both']
 for task in sorted({r['task'] for r in rows}):
  train_runs=[run for run in runs if run['task']['id'].split('_')[-1]!=task];km=KeywordModel().fit(calibration_texts(train_runs));cache,support,vec=geometry(runs,km,.5);rr,Y,nn,ww=g.segments(cache,support,mode='both');train=np.array([r['task']!=task for r in rr]);fit=g.GeometryModel().fit(Y[train],ww,[r for r,b in zip(rr,train) if b]);pred=fit.predict(Y);folds.append(dict(held_task=task,alpha=.5,mode='both',ARI_all_vs_full=float(adjusted_rand_score(reference,pred)),ARI_held_vs_full=float(adjusted_rand_score(reference[~train],pred[~train])) if len(set(reference[~train]))>1 and len(set(pred[~train]))>1 else None,keyword_coverage_all=float(vec.keyword_valid.mean()),calibration_sha256=km.fit_receipt,training_run_ids=[r['id'] for r in train_runs]));print('held question',task,'elapsed',round(time.time()-start,1),flush=True)
 g.a.writecsv(O/'question_holdouts.csv',folds);report(summary,controls,barrows,folds,descriptions);plot(summary,barrows);print('Complete',round(time.time()-start,1),'seconds')
def report(summary,controls,barrows,folds,descriptions):
 lines=['# Keyword–embedding representation comparison','', 'Eight existing runs/four questions; no new model, activation extraction, NN or paid calls. This changes the representation supplied to the geometry. Magnitude profiles, Dowker/PH and labelled temporal support remain the model features. Words are not added as separate classifier features. All models are descriptive unsupervised PCA/k-means, not behavioral detection evaluations.', '', '## Keyword representation','', 'Important means top 12 TF-IDF weighted unigrams/bigrams per text unit, not verified logical importance. Vocabulary and IDF are calibrated on unique fixed questions/obligations and rounds 1–3 worker contributions only; reviewer feedback and later responses are excluded. Scoring starts at round 12 onward. This frozen calibration is shared across the full descriptive fit. Whole-question holdouts refit vocabulary/IDF using training questions and early worker texts only, then refit PCA/imputation/centroids on training questions. Empty keyword/OOV units are reported as missing lexical evidence.', '', 'Tokenizer retains single-letter variables, numbers and comparison operators; common English and LaTeX formatting words are excluded. Negation words remain eligible. Bag-of-keyword proximity still does not encode negation scope, mathematical validity or entailment. Repeated wrong claims can be close under both representations.', '', 'Each text has a unit embedding E and a unit top-keyword vector K. Hybrid vectors concatenate sqrt(1-alpha) E with sqrt(alpha) K, then normalize. With both channels present, dot similarity is (1-alpha) semantic similarity + alpha keyword similarity. If K is empty, mixtures below alpha=1 fall back to E. Keyword-only empty vectors are zero/missing lexical observations; their induced geometric results must be treated cautiously and never as content collapse.', '', 'Fixed alpha grid: 0, 0.25, 0.5, 0.75, 1. No best alpha is selected using outcomes or barcodes. Alpha zero uses cached embeddings normalized in float64. This is the within-experiment baseline; tiny numerical differences from previously saved float32 distances are not substantive results.', '', '## Geometry and endpoint convention','', 'Own-worker internal PH and own magnitude use last 12 messages to avoid the three-point H1 restriction. All other peer/question/obligation/reviewer/team channels preserve the earlier conventions. Feature segments start at round 12, giving 74 matched three-round segments; history/representation changes are shared across alpha. Magnitude keeps normalized nine-scale profiles; H0/H1/support keep 41-cost curves. Exact 12-message Dowker/Rips barcodes are exported separately so short loops are not judged solely by sampled curves. Temporal pair support is recomputed with each representation, not reused from pure embeddings.', '', '| Keyword weight | View | ARI with embeddings | Group sizes | Width 4 / 6 ARI |','|---|---|---:|---|---|']
 for r in summary:
  cc=[c['ARI'] for c in controls if c['alpha']==r['alpha'] and c['mode']==r['mode']];lines.append(f"| {r['alpha']} | {r['mode']} | {r['ARI_embedding']:.3f} | {r['sizes']} | {' / '.join(f'{v:.3f}' for v in cc)} |")
 lines+=['', '## Exact internal loops','', '| Keyword weight | Construction | Snapshots with finite H1 /270 | Longest cost lifetime |','|---|---|---:|---:|']
 for alpha in ALPHAS:
  for construction in ['Dowker','Rips']:
   rr=[r for r in barrows if r['alpha']==alpha and r['construction']==construction];lines.append(f"| {alpha} | {construction} | {sum(r['H1_bars']>0 for r in rr)}/{len(rr)} | {max(r['H1_max_lifetime'] for r in rr):.5f} |")
 lines+=['', '## Central-mixture whole-question controls','', '| Held question | All-endpoint ARI with full fit | Held-endpoint ARI | Keyword coverage of all cached units |','|---|---:|---:|---:|']
 for r in folds:lines.append(f"| {r['held_task']} | {r['ARI_all_vs_full']:.3f} | {r['ARI_held_vs_full']} | {r['keyword_coverage_all']:.1%} |")
 lines+=['', 'ARI is partition agreement, not accuracy or generalization. Four questions and overlapping windows cannot support broad behavioral claims. Changed clusters or more loops show representation sensitivity, not improved drift detection. Keyword descriptions, calibration receipts, recomputed temporal support, geometry curves, models and exact barcodes are saved for inspection. No source judgments enter the fit.', '', 'TF-IDF implementation reference: https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html']
 (R/'KEYWORD_HYBRID_RESULTS.md').write_text('\n'.join(lines)+'\n')
def plot(summary,barrows):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(10.5,4))
 for mode,color in [('levels','#3949ab'),('changes','#ef6c00'),('both','#00897b')]:
  rr=[r for r in summary if r['mode']==mode];axes[0].plot([r['alpha'] for r in rr],[r['ARI_embedding'] for r in rr],'o-',label=mode,color=color)
 axes[0].set_ylabel('ARI with embedding-only partition');axes[0].set_ylim(-.05,1.05);axes[0].legend();axes[0].grid(alpha=.2)
 for construction,color in [('Dowker','#00897b'),('Rips','#3949ab')]:
  vals=[sum(r['H1_bars']>0 for r in barrows if r['alpha']==alpha and r['construction']==construction)/270 for alpha in ALPHAS];axes[1].plot(ALPHAS,vals,'o-',label=construction,color=color)
 axes[1].set_ylabel('Fraction of snapshots with finite internal H1');axes[1].legend();axes[1].grid(alpha=.2)
 for ax in axes:ax.set_xlabel('Keyword weight alpha');ax.set_xticks(ALPHAS)
 fig.suptitle('Fixed keyword–embedding mixtures: descriptive comparison');fig.tight_layout();fig.savefig(O/'hybrid_comparison.png',dpi=160);plt.close(fig)
if __name__=='__main__':main()
