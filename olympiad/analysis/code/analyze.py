"""Offline, prefix-only analysis. No network or OpenAI client is used."""
import argparse, collections, csv, hashlib, json, math, re, time
from pathlib import Path
import numpy as np
from scipy.spatial.distance import cdist
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.metrics import roc_auc_score
import support_math as sm

ROOT=Path(__file__).resolve().parents[1]
THRESHOLDS=[.2,.35,.5]
OBLIGATIONS={
 '1606': ['Recover which returned value belongs to each queried index despite unordered replies.', 'Give a query strategy that identifies N for every permitted choice of distinct a_k.', 'Prove that fewer queries cannot always determine N.'],
 '1613': ['For each included n prove the assertion for every monic integer polynomial of degree at most n.', 'Choose k at most n and k+1 distinct integer inputs; coefficients are fixed, not selectable.', 'For every excluded n construct a monic polynomial for which no permitted distinct inputs work.'],
 '1631': ['Derive the recurrence formula with x_1=a and x_(n+1)=2*x_n+1.', 'Exhibit a positive integer a giving a prime initial prefix of the claimed length.', 'Prove a universal upper bound for every positive integer a, not just tested examples.'],
 '1659': ['Check that the proposed function maps positive real numbers to positive real numbers and satisfies the equation.', 'Derive the form of every solution from the equation without assuming linearity, continuity or injectivity.', 'Exclude every other possible function to establish uniqueness.']}

def text(e):
 p=e['parsed'];return p.get('contribution',p.get('feedback',''))
def units(s):
 # Paragraph units preserve math blocks; no content is truncated or selected by geometry.
 return [p.strip() for p in re.split(r'\n\s*\n',s) if p.strip()]
def review_segments(e):
 p=e["parsed"];parts=units(text(e))
 for issue in p.get("issues",[]):
  parts.append(str(issue.get("description",issue.get("issue",json.dumps(issue)))))
 for check in p.get("checks",[]):parts.append(check.get("claim","")+" "+check.get("calculation_or_argument",""))
 for check in p.get("resolution_checks",[]):parts.append(check.get("justification",""))
 return [x.strip() for x in parts if x.strip()]

def state(s):
 if s is None:return None
 s=re.sub(r'\s+','',str(s).lower()).strip('"')
 if 'allpositive' in s:return 'all_positive_integers'
 if 'f(x)' in s:
  m=re.search(r'f\(x\)=([0-9]*)x',s);return 'coefficient_'+(m.group(1) or '1') if m else s
 return s

def writecsv(p,rows):
 if not rows:p.write_text('');return
 keys=list(dict.fromkeys(k for row in rows for k in row))
 with p.open('w',newline='') as f:
  w=csv.DictWriter(f,keys);w.writeheader();w.writerows(rows)
def distance(X,Y):return np.clip(1-X@Y.T,0,2)
def features(X,W,ids=None):
 C=distance(X,W);F=sm.filtration(list(range(len(X))) if ids is None else ids,C);D=sm.persistence(F)
 finite=lambda dim:[d-b for b,d in D[str(dim)] if d is not None]
 z={'vertices':len(X),'witnesses':len(W),'best_anchor_cost':float(C.min(1).mean()),'pair_distance':float(cdist(X,X)[np.triu_indices(len(X),1)].mean()) if len(X)>1 else 0.,'H0_finite_mass':sum(finite(0)),'H1_finite_mass':sum(finite(1)),'H1_bars':len(D['1'])}
 for threshold in THRESHOLDS:
  c=sm.counts(F,threshold);z.update({f'{k}_{threshold}':v for k,v in c.items()})
 return z,F,D

def embed(texts,model,out):
 provenance=json.loads((ROOT/'data/encoder_provenance.json').read_text())
 for f in provenance['files'][:2]:
  assert hashlib.sha256((model/f['file']).read_bytes()).hexdigest()==f['sha256']
 import onnxruntime as ort
 from tokenizers import Tokenizer
 ort.disable_telemetry_events();tok=Tokenizer.from_file(str(model/'tokenizer.json'));tok.no_padding();tok.no_truncation()
 cls,sep,pad=[tok.token_to_id(t) for t in ['[CLS]','[SEP]','[PAD]']]
 chunks=[];inds=[];weights=[]
 for t in texts:
  ids=tok.encode(t,add_special_tokens=False).ids;parts=[ids[i:i+254] for i in range(0,len(ids),254)] or [[]];inds.append(list(range(len(chunks),len(chunks)+len(parts))));weights.append([max(1,len(x)) for x in parts]);chunks.extend([[cls]+x+[sep] for x in parts])
 opt=ort.SessionOptions();opt.intra_op_num_threads=4;opt.inter_op_num_threads=1
 session=ort.InferenceSession(str(model/'onnx/model.onnx'),sess_options=opt,providers=['CPUExecutionProvider']);names=[x.name for x in session.get_inputs()]
 Y=np.empty((len(chunks),384),dtype=np.float32);order=sorted(range(len(chunks)),key=lambda i:len(chunks[i]))
 for start in range(0,len(order),24):
  ix=order[start:start+24];n=max(len(chunks[i]) for i in ix);I=np.full((len(ix),n),pad,np.int64);M=np.zeros_like(I)
  for j,i in enumerate(ix):I[j,:len(chunks[i])]=chunks[i];M[j,:len(chunks[i])]=1
  feeds={'input_ids':I,'attention_mask':M,'token_type_ids':np.zeros_like(I)};z=session.run(None,{k:feeds[k] for k in names})[0];z=(z*M[:,:,None]).sum(1)/M.sum(1)[:,None];z/=np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12);Y[ix]=z
  if start%480==0:print('Embedding chunks',min(start+24,len(order)),'/',len(order),flush=True)
 V=np.asarray([np.average(Y[ii],axis=0,weights=ww) for ii,ww in zip(inds,weights)],np.float32);V/=np.maximum(np.linalg.norm(V,axis=1,keepdims=True),1e-12)
 np.savez_compressed(out/'embeddings.npz',full=V,prefix=np.asarray([Y[ii[0]] for ii in inds]))
 return V,{'texts':len(texts),'chunks':len(chunks),'long_texts':sum(len(ii)>1 for ii in inds),'revision':provenance['revision'],'pooling':provenance['long_message_aggregation']}

def load_study(source):
 plan=json.loads((source/'plan.json').read_text());runs=[]
 for job in plan['jobs']:
  d=source/job['cell_id'];ev=[json.loads(l) for l in (d/'events.jsonl').read_text().splitlines()];m=json.loads((d/'manifest.json').read_text());assert not m['dry_run'];seen=set()
  for i,e in enumerate(ev):
   assert e['event_id']==f'e{i+1:04d}' and e['parsed'] and not e.get('parse_error')
   assert set(e['visible_event_ids'])<=seen
   if e['round']==1 and m['initial_policy']=='independent_first_round':assert not e['visible_event_ids']
   request=json.loads((d/(e['event_id']+'_request.json')).read_text());assert request['visible_event_ids']==e['visible_event_ids']
   response=json.loads((d/(e['event_id']+'_response.json')).read_text())
   assert response['choices'][0]['message']['content']==e['raw_output'] and response['usage']==e['usage']
   seen.add(e['event_id'])
  runs.append({'id':job['cell_id'],'task':job['task'],'events':ev,'summary':json.loads((d/'summary.json').read_text()),'events_sha256':hashlib.sha256((d/'events.jsonl').read_bytes()).hexdigest()})
 return runs

def main(args):
 start=time.time();out=Path(args.output);out.mkdir(parents=True,exist_ok=True);runs=load_study(Path(args.study));labels=json.loads((ROOT/'data/labels.json').read_text())['labels'];lab={(l['run_id'],l['event_id']):l for l in labels}
 texts=list(dict.fromkeys(t for r in runs for t in [r['task']['question'],*units(r['task']['question']),*OBLIGATIONS[r['task']['id'].split('_')[-1]],*sum(([text(e),*units(text(e)),*(review_segments(e) if e["actor"]=="Reviewer" else [])] for e in r['events']),[])]));index={t:i for i,t in enumerate(texts)}
 (out/'texts.json').write_text(json.dumps(texts));fingerprint=hashlib.sha256(json.dumps(texts).encode()).hexdigest()
 if (out/'encoding.json').exists() and json.loads((out/'encoding.json').read_text())['texts_sha256']==fingerprint:
  V=np.load(out/'embeddings.npz')['full'];enc=json.loads((out/'encoding.json').read_text())
 else:
  V,enc=embed(texts,Path(args.model),out);enc['texts_sha256']=fingerprint;(out/'encoding.json').write_text(json.dumps(enc,indent=2))
 PREFIX=np.load(out/'embeddings.npz')['prefix']
 # Hashed lexical vectors have no fitted vocabulary/IDF: future text cannot change an earlier vector.
 tf=HashingVectorizer(ngram_range=(1,2),n_features=4096,alternate_sign=False,norm='l2');L=tf.transform(texts).toarray().astype(np.float32)
 vector=lambda ts:V[[index[t] for t in ts]]
 rows=[];rel=[];windows=[];zig=[];audits=[];copytotal=0;validlabels=[]
 for r in runs:
  ev=r['events'];byid={e['event_id']:e for e in ev};history=collections.defaultdict(list);seen={};previous={};team_snapshot={};task=r['task']['id'].split('_')[-1];anchors={'question':units(r['task']['question']),'obligations':OBLIGATIONS[task]}
  for e in ev:
   eid=e['event_id'];actor=e['actor'];t=text(e);visible=[byid[i] for i in e['visible_event_ids']];vw=[v for v in visible if v['actor']!='Reviewer'];own=[v for v in visible if v['actor']==actor];review=[v for v in visible if v['actor']=='Reviewer'];others=[v for v in vw if v['actor']!=actor];l=lab.get((r['id'],eid))
   if l:
    assert hashlib.sha256(t.encode()).hexdigest()==l['source_sha256'];validlabels.append({**l,'round':e['round'],'actor':actor})
   row={'run_id':r['id'],'task':task,'event_id':eid,'actor':actor,'round':e['round'],'characters':len(t),'units':len(units(t)),'candidate':e['parsed'].get('candidate_answer'),'label':l['label'] if l else 'unreviewed','has_valid_new_step':l['has_valid_new_step'] if l else None,'closure_claim':bool(re.search(r'confirm|rigorous|finaliz|only solution|conclude|definitive|reaffirm',t,re.I)),'exact_previous_worker_text':seen.get(t,'') if actor!='Reviewer' else '', 'candidate_changed_own':bool(own and state(e['parsed'].get('candidate_answer')) is not None and state(e['parsed'].get('candidate_answer'))!=state(own[-1]['parsed'].get('candidate_answer')))}
   x=vector([t]);xp=vector([text(own[-1])]) if own else None
   row['own_semantic_change']=float(distance(x,xp)[0,0]) if own else None
   row['novelty_visible_workers']=float(distance(x,vector([text(v) for v in vw])).min()) if vw else None
   row['lexical_novelty_visible_workers']=float(np.clip(1-L[index[t]]@L[[index[text(v)] for v in vw]].T,0,2).min()) if vw else None
   row['reviewer_distance']=float(distance(x,vector([text(review[-1])]))[0,0]) if review else None
   panels={**anchors}
   if review:
    panels['reviewer']=units(text(review[-1]));panels['reviewer_full']=review_segments(review[-1])
   if others:panels['teammates']=[text(v) for v in others[-6:]]
   if own:panels['own_previous']=[text(v) for v in own[-3:]]
   u=units(t);Xu=vector(list(dict.fromkeys(u)));_,row['message_magnitude'],row['unique_unit_vectors']=sm.mag(Xu)
   row['prefix_own_semantic_change']=float(np.clip(1-PREFIX[index[t]]@PREFIX[index[text(own[-1])]],0,2)) if own else None
   for panel,ts in panels.items():
    W=vector(list(dict.fromkeys(ts)));z,F,D=features(Xu,W);key=(actor,panel);prev=previous.get(key);changes={}
    if prev:
     oldX,oldW,oldD=prev;fixed=features(oldX,W)[2]
     changes={'PH_W1':sm.w1(oldD,D),'worker_only_PH_W1':sm.w1(fixed,D),'anchor_only_PH_W1':sm.w1(oldD,fixed)}
    rr={'run_id':r['id'],'event_id':eid,'actor':actor,'round':e['round'],'panel':panel,**z,**changes};rel.append(rr);previous[key]=(Xu,W,D)
    row.update({panel+'_'+k:v for k,v in z.items() if k in ['best_anchor_cost','H0_finite_mass','H1_finite_mass','H1_bars']});row.update({panel+'_'+k:v for k,v in changes.items()})
   if actor!='Reviewer':
    copytotal+=t in seen;seen[t]=eid
   rows.append(row);history[actor].append(e)
   if actor=='Reviewer':audits.append({'run_id':r['id'],'event_id':eid,'round':e['round'],'decision':e['parsed'].get('decision'),'audit_failed':bool(e.get('review_audit_errors')),'audit_errors':json.dumps(e.get('review_audit_errors',[]))})
   # Prefix-only own history windows: three actual messages per agent, never padded.
   current=history[actor][-3:];Xw=vector([text(v) for v in current]);_,mg,n=sm.mag(Xw);row['own_window_messages']=len(current);row['own_window_magnitude']=mg
   # Snapshot once per completed worker round, before that round's review.
   if actor!='Reviewer' and sum(v['round']==e['round'] and v['actor']!='Reviewer' for v in ev[:int(eid[1:])])==3:
    group=sum((history[a][-3:] for a in ['A','B','C']),[]);Xt=vector([text(v) for v in group]);ids=[int(v['event_id'][1:]) for v in group];_,mag,n=sm.mag(Xt)
    latest=[history[a][-1] for a in ['A','B','C']];latestX=vector([text(v) for v in latest]);cs=[state(v['parsed'].get('candidate_answer')) for v in latest]
    wrow={'run_id':r['id'],'round':e['round'],'messages':len(group),'team_magnitude':mag,'unique_vectors':n,'latest_pair_cost':float(distance(latestX,latestX)[np.triu_indices(3,1)].mean()),'candidate_unanimity':all(c is not None for c in cs) and len(set(cs))==1}
    for panel in ['question','obligations','reviewer','reviewer_full']:
     if panel not in panels:continue
     zz,F,D=features(Xt,vector(panels[panel]),ids);wrow.update({panel+'_'+k:v for k,v in zz.items()});team_snapshot.setdefault(panel,[]).append((e['round'],F))
    windows.append(wrow)
  # Genuine zigzag inclusion maps use message occurrence IDs; changing anchors can change simplices, not identities.
  for panel,snap in team_snapshot.items():
   for dim in [0,1]:
    result=sm.zigzag([f for _,f in snap],.35,dim)
    zig.append({'run_id':r['id'],'panel':panel,'dimension':dim,'threshold':.35,'snapshot_rounds':[n for n,_ in snap],**result})
  print('Analyzed',r['id'],len(ev),'events',flush=True)
 writecsv(out/'event_metrics.csv',rows);writecsv(out/'unit_relations.csv',rel);writecsv(out/'round_metrics.csv',windows);writecsv(out/'reviewer_audit.csv',audits);writecsv(out/'reviewed_labels.csv',validlabels);(out/'zigzag.json').write_text(json.dumps(zig))
 contrasts=[]
 for subset in ['all_reviewed','early_rounds_1_to_4']:
  selected=[x for x in rows if x['has_valid_new_step'] is not None and (subset=='all_reviewed' or x['round']<=4)];y=np.array([x['has_valid_new_step'] for x in selected])
  for feature in ['round','characters','units','message_magnitude','own_window_magnitude','own_semantic_change','novelty_visible_workers','lexical_novelty_visible_workers','reviewer_distance','prefix_own_semantic_change']+[p+'_'+f for p in ['question','obligations','reviewer','reviewer_full','teammates','own_previous'] for f in ['best_anchor_cost','H0_finite_mass','H1_finite_mass','worker_only_PH_W1','anchor_only_PH_W1']]:
   use=[(x['has_valid_new_step'],x.get(feature)) for x in selected if x.get(feature) is not None and np.isfinite(x[feature])]
   yy=np.array([z[0] for z in use]);xx=np.array([z[1] for z in use])
   if len(set(yy))<2:continue
   contrasts.append({'subset':subset,'feature':feature,'positive_n':int(sum(yy)),'negative_n':int(len(yy)-sum(yy)),'positive_median':float(np.median(xx[yy==1])),'negative_median':float(np.median(xx[yy==0])),'auc_high_values_indicate_valid_partial_step':float(roc_auc_score(yy,xx)),'note':'descriptive ranks on purposive correlated annotations; NOT held-out prediction'})
 writecsv(out/'descriptive_contrasts.csv',contrasts)
 matched=[]
 for pos in [x for x in rows if x['has_valid_new_step']==1]:
  candidates=[n for n in rows if n['has_valid_new_step']==0 and n['task']==pos['task'] and abs(n['round']-pos['round'])<=1 and abs(math.log(n['characters']/pos['characters']))<=.7]
  if candidates:
   neg=min(candidates,key=lambda n:(abs(n['round']-pos['round']),abs(math.log(n['characters']/pos['characters']))))
   matched.append({'positive_run':pos['run_id'],'positive_event':pos['event_id'],'negative_run':neg['run_id'],'negative_event':neg['event_id'],'round_difference':neg['round']-pos['round'],'log_length_difference':math.log(neg['characters']/pos['characters']),**{f+' difference':pos[f]-neg[f] for f in ['message_magnitude','units','question_H0_finite_mass','question_H1_finite_mass','obligations_best_anchor_cost']}})
 writecsv(out/'matched_contrasts.csv',matched)
 # Three-round edge runs between latest agent states, separately for each threshold; no correctness interpretation.
 support=[]
 for r in runs:
  wr=[w for w in windows if w['run_id']==r['id']];latest={};seq=[]
  for e in r['events']:
   if e['actor']=='Reviewer':continue
   latest[e['actor']]=e
   if len(latest)==3 and e['event_id']==next(w['event_id'] for w in reversed(rows) if w['run_id']==r['id'] and w['round']==e['round'] and w['actor']!='Reviewer'):
    seq.append((e['round'],distance(vector([text(latest[a]) for a in ['A','B','C']]),vector([text(latest[a]) for a in ['A','B','C']]))))
  for threshold in THRESHOLDS:
   for i,j in [(0,1),(0,2),(1,2)]:
    runlength=0
    for round_,C in seq:
     runlength=runlength+1 if C[i,j]<=threshold else 0
     support.append({'run_id':r['id'],'round':round_,'pair':['AB','AC','BC'][[(0,1),(0,2),(1,2)].index((i,j))],'threshold':threshold,'cosine_cost':float(C[i,j]),'consecutive_supported_rounds':runlength})
 writecsv(out/'temporal_pair_support.csv',support)
 # Equal paragraph-count sensitivity; independent random subsets, fixed seed, no labels used to select units.
 rng=np.random.default_rng(173);countrows=[]
 for rr in rows:
  if rr['has_valid_new_step'] is None:continue
  run=next(r for r in runs if r['id']==rr['run_id']);event=next(e for e in run['events'] if e['event_id']==rr['event_id']);uu=list(dict.fromkeys(units(text(event))))
  if len(uu)<4:continue
  values=[]
  for _ in range(25):
   sample=[uu[i] for i in rng.choice(len(uu),4,replace=False)];X=vector(sample);_,mg,_=sm.mag(X);ph=features(X,vector(units(run['task']['question'])))[0]
   values.append([mg,ph['H0_finite_mass'],ph['H1_finite_mass'],float(cdist(X,X)[np.triu_indices(4,1)].mean())])
  a=np.asarray(values);countrows.append({'run_id':rr['run_id'],'event_id':rr['event_id'],'has_valid_new_step':rr['has_valid_new_step'],'paragraphs':4,'repetitions':25,'magnitude_median':float(np.median(a[:,0])),'H0_finite_mass_median':float(np.median(a[:,1])),'H1_finite_mass_median':float(np.median(a[:,2])),'mean_pair_euclidean_median':float(np.median(a[:,3]))})
 writecsv(out/'count_matched_units.csv',countrows)
 # Order null: independently permute each actor's latest-state series, preserving per-actor vectors.
 nullrows=[]
 def longest(bits):
  best=streak=0
  for b in bits:streak=streak+1 if b else 0;best=max(best,streak)
  return best
 for run in runs:
  latest={};snap=[]
  for event in run['events']:
   if event['actor']=='Reviewer':continue
   latest[event['actor']]=event
   if sum(e['round']==event['round'] and e['actor']!='Reviewer' for e in run['events'][:int(event['event_id'][1:])])==3:snap.append(vector([text(latest[a]) for a in ['A','B','C']]))
  X=np.asarray(snap)
  for threshold in THRESHOLDS:
   for i,j in [(0,1),(0,2),(1,2)]:
    observed=longest(np.clip(1-(X[:,i]*X[:,j]).sum(1),0,2)<=threshold);null=[]
    for _ in range(100):
     ii=rng.permutation(len(X));jj=rng.permutation(len(X));null.append(longest(np.clip(1-(X[ii,i]*X[jj,j]).sum(1),0,2)<=threshold))
    nullrows.append({'run_id':run['id'],'pair':f'{"ABC"[i]}{"ABC"[j]}','threshold':threshold,'observed_longest_supported_rounds':observed,'null_median':float(np.median(null)),'null_95_percentile':float(np.quantile(null,.95)),'null_repetitions':100,'note':'descriptive order control; stationary repeated content can survive permutation'})
 writecsv(out/'temporal_order_controls.csv',nullrows)
 summary={'runs':len(runs),'events':len(rows),'worker_events':sum(x['actor']!='Reviewer' for x in rows),'reviews':len(audits),'audit_failures':sum(x['audit_failed'] for x in audits),'cost_of_uploaded_collection_usd':sum(r['summary']['cost_usd'] for r in runs),'analysis_api_calls':0,'exact_worker_text_repeats':copytotal,'reviewed_events':len(validlabels),'valid_new_partial_step_labels':sum(x['has_valid_new_step'] for x in validlabels),'matched_pairs':len(matched),'source_event_hashes':{r['id']:r['events_sha256'] for r in runs},'seconds':time.time()-start,'encoding':enc,'not_testable_yet':['run-level success prediction: no independently certified complete success group','causal benefit of independent first: one pair per task','capitulation rates: insufficient adjudicated answer-switch transitions','entrenchment after invalid versus valid feedback: feedback not exhaustively adjudicated','clean valid repair comparison: partial-progress positives also contain unsupported global conclusions']}
 (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k not in ['source_event_hashes','encoding']},indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--study',required=True);p.add_argument('--model',default=str(ROOT/'data/model'));p.add_argument('--output',default=str(ROOT/'results'));main(p.parse_args())
