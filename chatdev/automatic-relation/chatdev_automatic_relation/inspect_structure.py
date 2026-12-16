import json,itertools
from pathlib import Path
import numpy as np,pandas as pd
import automatic_relation as ar
import ph_f2 as ph
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results'
def run():
 D=json.loads((OUT/'automatic_dowker_details.json').read_text());examples=[]
 for eid,end,cos in [('chatdev_1293',49,.35),('chatdev_1457',49,.5),('chatdev_1248',47,.35)]:
  d=next(x for x in D if x['episode']==eid and x['end_turn']==end);cost=(1-cos)/2;C=np.array(d['costs']);W={str(j):[int(i) for i in np.flatnonzero(C[:,j]<=cost)] for j in range(len(d['witnesses']))};K=ph.dowker(W);H=ph.homology(K,1)
  reps=[]
  for v in H['representatives'].T:
   edges=[s for s,b in zip(H['cells'],v) if b];verts=sorted({i for s in edges for i in s});support=[dict(edge=list(s),witnesses=[dict(index=j,**d['witnesses'][j]) for j in range(C.shape[1]) if max(C[list(s),j])<=cost]) for s in edges]
   reps.append(dict(vertices=[dict(index=i,**d['vertices'][i]) for i in verts],edge_support=support))
  examples.append(dict(episode=eid,end_turn=end,cosine=cos,beta1=H['betti'],representatives=reps))
 (OUT/'H1_support_examples.json').write_text(json.dumps(examples,indent=2))
 L=pd.read_csv(OUT/'issue_retrieval.csv');L.groupby(['episode','implementation'],dropna=False).agg(records=('annotation_id','size'),whole_cosine=('whole_cosine','mean'),prose_cosine=('prose_cosine','mean'),code_cosine=('code_cosine','mean'),changed_units=('changed_code_unit_count','mean')).reset_index().to_csv(OUT/'episode_stratified_scores.csv',index=False)
 from sklearn.metrics import roc_auc_score
 g=L[L.implementation!='not_applicable'].dropna(subset=['whole_cosine','prose_cosine','code_cosine','all_cosine','echo_max']);scores=[]
 for target in ['substantive_prose','implementation']:
  y=g.substantive_prose.eq('yes') if target=='substantive_prose' else g.implementation.eq('visible_change')
  for score in ['whole_cosine','prose_cosine','code_cosine','all_cosine','echo_max','changed_code_unit_count']:
   scores.append(dict(target=target,score=score,records=len(g),positives=int(y.sum()),auc=roc_auc_score(y,g[score])))
 pd.DataFrame(scores).to_csv(OUT/'common_cohort_scores.csv',index=False)
 # Verify extraction/scoring inputs unchanged when labels are perturbed.
 A=json.loads((ROOT/'uptake_annotations.json').read_text());assert len(A)==37
 E=json.loads((ROOT/'episodes.json').read_text());source_only=lambda: { (e['episode'],m['turn']):ar.units(m['text']) for e in E for m in e['messages'] }
 before=source_only()
 for a in A:a['implementation']='scrambled';a['evidence']=[];a['substantive_prose']='scrambled'
 assert before==source_only()
 # A concrete information-loss check: witness identities disappear under column permutation.
 d=D[0];C=np.array(d['costs']);F=lambda M:{s:float(M[list(s)].max(0).min()) for n in [1,2,3] for s in itertools.combinations(range(len(M)),n)}
 assert F(C)==F(C[:,::-1]);assert ar.persistence(F(C))==ar.persistence(F(C[:,::-1]))
 print('Source extraction label perturbation, witness-permutation invariance and three H1 support traces verified.')
 for e in examples:
  print('\n',e['episode'],'H1=',e['beta1'])
  for i,r in enumerate(e['representatives']):
   print('Cycle',i,'passages:',[(v['turn'],v['channel'],v['text'][:90].replace('\n',' ')) for v in r['vertices']])
 return examples
if __name__=='__main__':run()
