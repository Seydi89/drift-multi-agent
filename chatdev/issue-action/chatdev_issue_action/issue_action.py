"""Issue-scoped candidate action evidence. Oracle queries; no compliance from diffs."""
import json,re,ast,hashlib,itertools,copy
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.metrics import roc_auc_score
import embedding_and_baseline as emb,ph_f2 as ph
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results';OUT.mkdir(exist_ok=True)

def blocks(text):
 out=[]
 for bi,m in enumerate(re.finditer(r'```([^\n]*)\n(.*?)(?:```|$)',text,re.S)):
  lang,body=m.group(1).strip(),m.group(2);context='\n'.join(text[:m.start()].splitlines()[-6:]);files=re.findall(r'([A-Za-z_][\w./-]*\.(?:py|txt))',context);internal=re.match(r'\s*#\s*([\w.-]+\.py)\s*\n',body);file=internal.group(1) if internal else (files[-1] if files else None)
  tree=None
  if lang.lower() in ['python','py']:
   try:tree=ast.parse(body)
   except SyntaxError:pass
  out.append(dict(file=file,language=lang,text=body,tree=tree,closed=m.group(0).endswith('```')))
 return out

def action_units(text):
 out=[]
 for bi,b in enumerate(blocks(text)):
  file=b['file'];tree=b['tree']
  def emit(n,scope=''):
   if isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):return
   if isinstance(n,ast.ClassDef):
    for c in n.body:emit(c,scope+n.name+'.')
    return
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):name=n.name
   elif isinstance(n,(ast.Import,ast.ImportFrom)):name='import:'+ast.unparse(n)
   elif isinstance(n,(ast.Assign,ast.AnnAssign)):name='assign:'+','.join(ast.unparse(t) for t in (n.targets if isinstance(n,ast.Assign) else [n.target]))
   else:name=type(n).__name__+':'+ast.dump(n.test if isinstance(n,(ast.If,ast.While)) else n.value if isinstance(n,ast.Expr) else n,include_attributes=False)
   out.append(dict(file=file,scope=scope,name=name,kind='code',identity=str(file)+':'+scope+name,text=ast.get_source_segment(b['text'],n) or ast.unparse(n),canonical=ast.dump(n,include_attributes=False)))
  if tree:
   for n in tree.body:emit(n)
  else:out.append(dict(file=file,scope='',name='data' if b['language'] not in ['python','py'] else 'unparseable',kind='data' if b['language'] not in ['python','py'] else 'unparseable',identity=str(file)+':data' if file else str(file)+':'+str(bi),text=b['text'],canonical=b['text'].strip()))
 return out

def diffs(previous,current):
 old={}
 for u in previous:old.setdefault(u['identity'],[]).append(u)
 rows=[]
 for u in current:
  matches=old.get(u['identity'],[])
  if not u['file'] or u['kind']=='unparseable':status='unknown_location_or_parse'
  elif not matches:status='added'
  elif len(matches)>1:status='ambiguous_duplicate'
  else:status='retained' if u['canonical']==matches[0]['canonical'] else 'modified'
  rows.append(dict(**u,status=status))
 deleted=[u for u in previous if u['file'] and u['identity'] not in {v['identity'] for v in current}]
 return rows,deleted

def parse_spec(query):
 file=re.search(r'\b([A-Za-z_][\w.-]*\.(?:py|txt))\b',query);file=file.group(1) if file else None
 if re.match(r'^Import\s+',query):
  body=re.sub(r'^Import\s+','',query).split(' in ')[0];body=re.sub(r'\s+modules?\b.*','',body);names=re.findall(r'[A-Za-z_]\w*',body)
  if not re.fullmatch(r'[A-Za-z_]\w*(?:\s*(?:[/,]|and)\s*[A-Za-z_]\w*)*',body):return None
  names=[n for n in names if n!='and']
  if names:return dict(kind='imports',names=names,file=file)
 m=re.match(r'^Define\s+([A-Za-z_]\w*)\b',query)
 if m:return dict(kind='binding',names=[m.group(1)],file=file)
 if file and file.endswith('.txt') and re.search(r'(?i)remove.*(?:Python.style|docstring|triple.quot|comment)',query):return dict(kind='data_header',names=[],file=file)
 return None

def property_value(spec,text):
 bs=blocks(text)
 if spec['file']:bs=[b for b in bs if b['file']==spec['file']]
 if not bs:return None
 if spec['kind']=='data_header':
  if len(bs)!=1 or not bs[0]['closed']:return None
  return not bs[0]['text'].lstrip().startswith(("'''",'"""'))
 trees=[b['tree'] for b in bs if b['language'] in ['python','py']]
 if not trees or any(t is None for t in trees):return None
 names=set()
 for tree in trees:
  for n in ast.walk(tree):
   if spec['kind']=='binding' and isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store):names.add(n.id)
   if spec['kind']=='imports' and isinstance(n,(ast.Import,ast.ImportFrom)):
    for alias in n.names:names.add(alias.name);names.add(alias.asname or alias.name.split('.')[0])
 return set(spec['names'])<=names

def property_transition(query,old,new):
 spec=parse_spec(query)
 if not spec:return dict(property_kind='unsupported',property_state='unsupported',before=None,after=None,spec=None)
 a,b=property_value(spec,old),property_value(spec,new)
 state='uncertain' if a is None or b is None else { (False,True):'newly_satisfied',(True,True):'already_satisfied',(False,False):'still_unsatisfied',(True,False):'regressed'}[a,b]
 return dict(property_kind=spec['kind'],property_state=state,before=a,after=b,spec=spec)

def load():
 for f in ['rule_freeze.json','annotation_freeze.json']:
  for n,h in json.loads((ROOT/f).read_text()).items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h
 E=json.loads((ROOT/'episodes.json').read_text());B={e['episode']:e for e in E};A=json.loads((ROOT/'development_annotations.json').read_text())+json.loads((ROOT/'fresh_annotations.json').read_text())
 for a in A:
  for x in a['evidence']:assert x['quote'] in B[a['episode']]['messages'][x['turn']-1]['text']
 return E,B,A

def bootstrap(L):
 rows=[];rng=np.random.default_rng(20261007)
 for sample in ['development','fresh_extension']:
  g=L[(L['sample']==sample)&L.implementation.isin(['visible_change','absent','partial','already_present'])].copy();episodes=sorted(g.episode.unique());scorecols=['changed_units','top1_any_changed','top3_any_changed','top5_any_changed','top3_changed_fraction','top3_change_cosine']
  draws=[rng.choice(episodes,size=len(episodes),replace=True) for _ in range(2000)]
  weights=[g.episode.map({eid:int(np.sum(draw==eid)) for eid in episodes}).to_numpy() for draw in draws]
  for score in scorecols:
   aucs=[];deltas=[];good=g[score].notna().to_numpy();y=g.implementation.eq('visible_change').to_numpy();S=g[score].to_numpy();base=g.changed_units.to_numpy()
   for weight in weights:
    use=good&(weight>0)
    if len(np.unique(y[use]))!=2:continue
    auc=roc_auc_score(y[use],S[use],sample_weight=weight[use]);aucs.append(auc);deltas.append(auc-roc_auc_score(y[use],base[use],sample_weight=weight[use]))
   point=roc_auc_score(y[good],S[good]) if len(np.unique(y[good]))==2 else None
   rows.append(dict(sample=sample,score=score,episodes=len(episodes),records=int(good.sum()),positives=int(y[good].sum()),auc=point,cluster_interval_low=float(np.quantile(aucs,.025)) if aucs else None,cluster_interval_high=float(np.quantile(aucs,.975)) if aucs else None,paired_delta_vs_all_changes_low=float(np.quantile(deltas,.025)) if deltas else None,paired_delta_vs_all_changes_high=float(np.quantile(deltas,.975)) if deltas else None,defined_bootstrap_draws=len(aucs),total_draws=2000))
 C=pd.DataFrame(rows);C.to_csv(OUT/'cluster_bootstrap.csv',index=False);return C

def tests():
 old='main.py\n```python\nfrom task import Task\ndef run():\n return 1\nif __name__ == \"__main__\": run()\n```';same='main.py\n```python\nfrom task import Task\n\ndef run():\n    return 1 # whitespace/comment change\n\nif __name__ == \"__main__\": run()\n```'
 assert all(x['status']=='retained' for x in diffs(action_units(old),action_units(same))[0])
 other='other.py\n```python\nfrom task import Task\n```';assert property_value(dict(kind='imports',names=['Task'],file='main.py'),other) is None
 assert property_transition('Import Task in main.py','main.py\n```python\npass\n```',old)['property_state']=='newly_satisfied'
 assert property_transition('Import Task in main.py',old,old)['property_state']=='already_satisfied'
 assert property_transition('Import Task in main.py',old,'main.py\n```python\npass\n```')['property_state']=='regressed'
 assert property_transition('Remove Python-style comments from data.txt',"data.txt\n```txt\n'''header'''\na,b\n```",'data.txt\n```txt\na,b\n```')['property_state']=='newly_satisfied'
 assert parse_spec('Only reload future tasks') is None
 assert ph.homology(ph.dowker({'a':[0,1],'b':[1,2],'c':[0,2]}),1)['betti']==1
 print('Whitespace/comment invariance, file-scoped property checks, before/after outcomes and H1 control pass.')

def run():
 E,B,A=load();U={};turns=set()
 for a in A:
  eid,t=a['episode'],a['request_turn'];prev=next(m['turn'] for m in reversed(B[eid]['messages'][:t-1]) if m['agent']=='Programmer');turns.update([(eid,prev),(eid,t+1)])
 for eid,t in turns:U[eid,t]=action_units(B[eid]['messages'][t-1]['text'])
 texts=sorted(set([u['text'] for us in U.values() for u in us]+[a['request'] for a in A]));X=emb.encode_texts(texts);V=dict(zip(texts,X));rows=[];details=[]
 for a in A:
  eid,t=a['episode'],a['request_turn'];prev=next(m['turn'] for m in reversed(B[eid]['messages'][:t-1]) if m['agent']=='Programmer');du,deleted=diffs(U[eid,prev],U[eid,t+1]);q=a['request'];ranked=sorted([dict(**u,cosine=float(np.clip(V[q]@V[u['text']],-1,1))) for u in du if u['kind']!='unparseable'],key=lambda u:(-u['cosine'],u['identity']))
  row={k:a[k] for k in ['annotation_id','episode','request_turn','response_turn','issue_id','implementation']};row.update(sample='fresh_extension' if a.get('selection')=='fresh_extension' else 'development',query=q,previous_turn=prev,unit_count=len(du),changed_units=sum(u['status'] in ['added','modified'] for u in du),deleted_units=len(deleted),uncertain_units=sum(u['status'] in ['unknown_location_or_parse','ambiguous_duplicate'] for u in du),source_truncated=B[eid]['messages'][t]['text'].count('```')%2==1,request_target_alignment=a.get('request_target_alignment','not_reassessed'))
  for k in [1,3,5]:
   g=ranked[:k];changed=[u for u in g if u['status'] in ['added','modified']];row[f'top{k}_any_changed']=float(bool(changed)) if g else np.nan;row[f'top{k}_changed_fraction']=len(changed)/len(g) if g else np.nan;row[f'top{k}_change_cosine']=max([u['cosine'] for u in changed],default=-1.0) if g else np.nan
  p=property_transition(q,B[eid]['messages'][prev-1]['text'],B[eid]['messages'][t]['text']);row.update({k:v for k,v in p.items() if k!='spec'});rows.append(row);details.append(dict(annotation_id=a['annotation_id'],episode=eid,query=q,ranked_units=ranked,deleted_units=deleted,property=p))
 L=pd.DataFrame(rows);L.to_csv(OUT/'issue_action_scores.csv',index=False);(OUT/'retrieval_diff_details.json').write_text(json.dumps(details,indent=2));C=bootstrap(L);tests();print(C.to_string(index=False));print(L[['annotation_id','implementation','top1_any_changed','top3_any_changed','top5_any_changed','changed_units','property_state']].to_string(index=False));return L,C
if __name__=='__main__':run()
