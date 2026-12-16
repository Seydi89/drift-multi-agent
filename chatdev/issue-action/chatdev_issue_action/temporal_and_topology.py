import json,itertools,re
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.metrics import roc_auc_score
import issue_action as a,embedding_and_baseline as emb,ph_f2 as ph
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results'

def prior_intervals():
 L=pd.read_csv(ROOT/'prior_score_table.csv');g=L[L.implementation!='not_applicable'].dropna(subset=['whole_cosine','prose_cosine','code_cosine','echo_max']);episodes=sorted(g.episode.unique());rng=np.random.default_rng(771);weights=[]
 for _ in range(2000):
  draw=rng.choice(episodes,len(episodes),replace=True);weights.append(g.episode.map({e:int((draw==e).sum()) for e in episodes}).to_numpy())
 rows=[]
 for target in ['substantive_prose','implementation']:
  y=(g.substantive_prose.eq('yes') if target=='substantive_prose' else g.implementation.eq('visible_change')).to_numpy()
  for score in ['changed_code_unit_count','prose_cosine','code_cosine']:
   s=g[score].to_numpy();values=[]
   for w in weights:
    ok=w>0
    if len(np.unique(y[ok]))==2:values.append(roc_auc_score(y[ok],s[ok],sample_weight=w[ok]))
   rows.append(dict(target=target,score=score,records=len(g),episodes=len(episodes),positives=int(y.sum()),auc=roc_auc_score(y,s),low=float(np.quantile(values,.025)),high=float(np.quantile(values,.975)),defined_draws=len(values),total_draws=2000))
 C=pd.DataFrame(rows);C.to_csv(OUT/'prior_common_cohort_cluster_intervals.csv',index=False);print(C.to_string(index=False));return C

def beta(K):
 V={s[0] for s in K if len(s)==1};edges=sorted(s for s in K if len(s)==2);positions={s:i for i,s in enumerate(edges)};parent={v:v for v in V}
 def find(v):
  while parent[v]!=v:v=parent[v]
  return v
 for x,y in edges:parent[find(x)]=find(y)
 h0=len({find(v) for v in V});basis={}
 for tri in sorted(s for s in K if len(s)==3):
  c=0
  for e in itertools.combinations(tri,2):c^=1<<positions[e]
  while c and c.bit_length()-1 in basis:c^=basis[c.bit_length()-1]
  if c:basis[c.bit_length()-1]=c
 return h0,len(edges)-len(V)+h0-len(basis)

def selection_ablation(E,B,A):
 texts=json.loads((ROOT/'passage_texts.json').read_text());V=dict(zip(texts,np.load(ROOT/'passage_vectors.npz')['vectors']));rows=[];details=[]
 for e in E:
  eid=e['episode'];annotations=[x for x in A if x['episode']==eid];ends=sorted({x['response_turn'] for x in annotations})
  for end in ends:
   requests={x['issue_id']:x['request'] for x in annotations if x['issue_id'] and x['request_turn']<end};qs=list(requests.values())
   if not qs:continue
   turns=[m['turn'] for m in e['messages'][:end] if m['agent']=='Programmer'][-2:];vertices=[dict(turn=t,**u) for t in turns for u in a.action_units(B[eid]['messages'][t-1]['text']) if u['kind']!='unparseable']
   if not vertices:continue
   costs=np.array([[(1-float(np.clip(V[u['text']]@V[q],-1,1)))/2 for q in qs] for u in vertices]);allrows=list(range(len(vertices)))
   for mode in ['top1','top3','top5','uncapped']:
    if mode=='uncapped':ids=allrows
    else:
     k=int(mode[3:]);ids=sorted({i for t in turns for qi in range(len(qs)) for i in sorted([n for n,u in enumerate(vertices) if u['turn']==t],key=lambda n:costs[n,qi])[:k]})
    C=costs[ids];F={s:float(C[list(s)].max(0).min()) for n in [1,2,3] for s in itertools.combinations(range(len(ids)),n)};D=emb.persistence(F)
    for cos in [.35,.5,.65]:
     cutoff=(1-cos)/2;K=frozenset(s for s,b in F.items() if b<=cutoff+1e-12);h0,h1=beta(K);assert h0==sum(b<=cutoff and (d is None or cutoff<d) for b,d in D['0']);assert h1==sum(b<=cutoff and (d is None or cutoff<d) for b,d in D['1'])
     rows.append(dict(episode=eid,end_turn=end,sample='fresh_extension' if any(x.get('selection')=='fresh_extension' for x in annotations) else 'development',selection=mode,cosine=cos,vertices=len(ids),all_vertices=len(vertices),issue_queries=len(qs),beta0=h0,beta1=h1,edges=sum(len(s)==2 for s in K),triangles=sum(len(s)==3 for s in K),incidences=int((C<=cutoff).sum()),source_truncated=any(B[eid]['messages'][t-1]['text'].count('```')%2 for t in turns)))
    details.append(dict(episode=eid,end_turn=end,selection=mode,selected=[dict(index=i,**vertices[i]) for i in ids],queries=requests,diagrams=D))
 T=pd.DataFrame(rows);T.to_csv(OUT/'selection_ablation.csv',index=False);(OUT/'selection_details.json').write_text(json.dumps(details));print('Selection ablation',len(T),'states; H1-positive by selection:\n',T.groupby('selection').beta1.apply(lambda x:int((x>0).sum())).to_string());return T

def open_histories(E,B,A):
 records=[];complexes=[];runs=[]
 for e in E:
  eid=e['episode'];xs=[x for x in A if x['episode']==eid and x['issue_id'] and a.parse_spec(x['request'])];issues={x['issue_id']:x for x in sorted(xs,key=lambda x:x['request_turn'],reverse=True)};ends=sorted({x['response_turn'] for x in A if x['episode']==eid});states=[];issueorder=sorted(issues)
  for end in ends:
   opened=[];unknown=[]
   for issue,x in issues.items():
    if end<x['request_turn']:continue
    value=a.property_value(a.parse_spec(x['request']),B[eid]['messages'][end-1]['text']);records.append(dict(episode=eid,issue_id=issue,end_turn=end,property_observed=value,open_observed=(not value) if value is not None else None));
    if value is None:unknown.append(issue)
    elif not value:opened.append(issue)
   K=ph.dowker({str(end):[issueorder.index(s) for s in opened]});states.append(K);h0,h1=beta(K);complexes.append(dict(episode=eid,end_turn=end,observed_open_issues=opened,unknown_issues=unknown,beta0=h0,beta1=h1))
  for issue in issues:
   obs=[r for r in records if r['episode']==eid and r['issue_id']==issue];longest=current=0
   for r in obs:
    current=current+1 if r['open_observed'] is True else 0;longest=max(longest,current)
   runs.append(dict(episode=eid,issue_id=issue,observations=len(obs),unknown=sum(r['open_observed'] is None for r in obs),longest_consecutive_observed_open=longest))
  # Unknown observations cannot be interpreted as closure; do not zigzag such series.
  if issues and not any(c['unknown_issues'] for c in complexes if c['episode']==eid):
   nodes=[]
   for i,S in enumerate(states):
    nodes.append(S)
    if i+1<len(states):nodes.append(S|states[i+1])
   H=[ph.homology(K,0) for K in nodes];dims=[h['betti'] for h in H];arrows=[]
   for i in range(0,len(nodes)-2,2):
    for s,t in [(i,i+1),(i+2,i+1)]:arrows.append((s,t,ph.inclusion(H[s],H[t]) if dims[s] and dims[t] else np.zeros((dims[t],dims[s]),dtype=np.uint8)))
   (OUT/(eid+'_property_open_zigzag.json')).write_text(json.dumps(dict(response_turns=ends,node_dimensions=dims,H0_bars=ph.decompose(dims,arrows) if any(dims) else [],warning='Union nodes are mathematical intermediates. Components are not automatically identifiable issues.')))
 pd.DataFrame(records).to_csv(OUT/'property_open_observations.csv',index=False);pd.DataFrame(runs).to_csv(OUT/'consecutive_open_counts.csv',index=False);(OUT/'property_open_complexes.json').write_text(json.dumps(complexes,indent=2));print('Property observations:',len(records),'known:',sum(r['open_observed'] is not None for r in records),'issues:',len(runs));return runs

def extraction_audit(E,B,A):
 rows=[]
 for e in E:
  if not any(a.get('selection')=='fresh_extension' and a['episode']==e['episode'] for a in A):continue
  for m in e['messages']:
   if m['agent']!='Code Reviewer':continue
   candidates=[s for s in emb.sentences(m['text']) if re.search(r'(?i)\b(?:remove|replace|implement|add|modify|refactor|should|missing|not defined)\b',s)];ann=next(a for a in A if a['episode']==e['episode'] and a['request_turn']==m['turn']);quotes=[x['quote'] for x in ann['evidence'] if x['turn']==m['turn']];covered=any(q in c for q in quotes for c in candidates);rows.append(dict(episode=e['episode'],request_turn=m['turn'],candidate_count=len(candidates),primary_quote_coverage_proxy=covered,candidates=candidates,comment='Primary-only annotations cannot establish candidate precision; secondary requests may also be valid.'))
 (OUT/'extraction_audit.json').write_text(json.dumps(rows,indent=2));print('Candidate audit:',len(rows),'reviews; primary quote proxy',sum(r['primary_quote_coverage_proxy'] for r in rows));return rows

def run():
 E,B,A=a.load();prior_intervals();T=selection_ablation(E,B,A);R=open_histories(E,B,A);Q=extraction_audit(E,B,A)
 summary=dict(episodes=len(E),development_annotations=37,fresh_annotations=9,fresh_episodes=3,selection_states=len(T),H1_positive_by_selection=T.groupby('selection').beta1.apply(lambda x:int((x>0).sum())).to_dict(),open_issue_counts=R,extraction_primary_quote_coverage=sum(r['primary_quote_coverage_proxy'] for r in Q),extraction_reviews=len(Q),independent_human_validation=False)
 (OUT/'summary.json').write_text(json.dumps(summary,indent=2));return T,summary
if __name__=='__main__':run()
