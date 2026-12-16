"""Automatic passage relations; annotation-free extraction/scoring, separately evaluated."""
import os,sys,json,re,ast,hashlib,itertools
from pathlib import Path
os.environ['ORT_DISABLE_TELEMETRY']='1'
import numpy as np,pandas as pd
from sklearn.metrics import roc_auc_score
import ph_f2 as ph
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results';OUT.mkdir(exist_ok=True)

def prose(text):return re.sub(r'```[^\n]*\n.*?(?:```|$)',' ',text,flags=re.S)
def sentences(text):
 out=[]
 for line in prose(text).splitlines():
  line=re.sub(r'^\s*(?:[-*#]+|\d+[.)])\s*','',line).strip()
  for s in re.split(r'(?<=[.!?])\s+(?=[A-Z])',line):
   if 20<=len(s)<=1000:out.append(s)
 return list(dict.fromkeys(out))
def units(text):
 out=[dict(channel='prose',text=s,key=s) for s in sentences(text)]
 for bi,m in enumerate(re.finditer(r'```([^\n]*)\n(.*?)(?:```|$)',text,re.S)):
  lang,body=m.group(1).strip(),m.group(2)
  if lang.lower() in ['python','py']:
   try:
    tree=ast.parse(body)
    for n in tree.body:
     nodes=list(n.body) if isinstance(n,ast.ClassDef) else [n]
     for node in nodes:
      if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Import,ast.ImportFrom,ast.Assign,ast.Expr)):
       s=ast.get_source_segment(body,node) or ast.unparse(node)
       out.append(dict(channel='code',text=s,key=ast.dump(node,include_attributes=False)))
   except SyntaxError:
    out.append(dict(channel='unparseable_code',text=body,key=body.strip()))
  else:out.append(dict(channel='data',text=body,key=body.strip()))
 return out

def encode_texts(texts):
 cache=ROOT/'passage_vectors.npz';tp=ROOT/'passage_texts.json'
 if cache.exists():
  saved=json.loads(tp.read_text());assert saved==texts;return np.load(cache)['vectors']
 dependencies=ROOT.parent/'embedding_dependencies'
 if dependencies.exists():sys.path.insert(0,str(dependencies))
 import onnxruntime as ort
 from tokenizers import Tokenizer
 ort.disable_telemetry_events()
 model=ROOT.parent/'chatdev_sentence_embeddings/model'
 P=json.loads((ROOT/'embedding_provenance.json').read_text())
 for n in ['onnx/model.onnx','tokenizer.json']:
  f=next(x for x in P['files'] if x['file']==n);assert hashlib.sha256((model/n).read_bytes()).hexdigest()==f['sha256']
 tok=Tokenizer.from_file(str(model/'tokenizer.json'));tok.no_truncation();tok.no_padding()
 cls,sep,pad=[tok.token_to_id(x) for x in ['[CLS]','[SEP]','[PAD]']]
 seq=[];ix=[];weights=[]
 for text in texts:
  ids=tok.encode(text,add_special_tokens=False).ids;chunks=[ids[i:i+254] for i in range(0,len(ids),254)];ix.append(list(range(len(seq),len(seq)+len(chunks))));weights.append(list(map(len,chunks)));seq.extend([[cls]+x+[sep] for x in chunks])
 opt=ort.SessionOptions();opt.intra_op_num_threads=4;opt.inter_op_num_threads=1
 sess=ort.InferenceSession(str(model/'onnx/model.onnx'),sess_options=opt,providers=['CPUExecutionProvider']);names=[x.name for x in sess.get_inputs()];V=np.zeros((len(seq),384));order=sorted(range(len(seq)),key=lambda i:len(seq[i]))
 for start in range(0,len(order),24):
  inds=order[start:start+24];length=max(len(seq[i]) for i in inds);I=np.full((len(inds),length),pad,np.int64);M=np.zeros_like(I)
  for r,i in enumerate(inds):I[r,:len(seq[i])]=seq[i];M[r,:len(seq[i])]=1
  feeds={'input_ids':I,'attention_mask':M,'token_type_ids':np.zeros_like(I)};Y=sess.run(None,{k:feeds[k] for k in names})[0];Y=(Y*M[:,:,None]).sum(1)/M.sum(1)[:,None];Y/=np.linalg.norm(Y,axis=1,keepdims=True);V[inds]=Y
 X=np.zeros((len(texts),384))
 for i,g in enumerate(ix):
  if g:X[i]=np.average(V[g],axis=0,weights=weights[i]);X[i]/=max(np.linalg.norm(X[i]),1e-12)
 np.savez_compressed(cache,vectors=X);tp.write_text(json.dumps(texts));print('Encoded',len(texts),'texts in',len(seq),'chunks.',flush=True);return X

def persistence(F):
 order=sorted(F,key=lambda s:(F[s],len(s),s));index={s:i for i,s in enumerate(order)};red={};paired=set();born=set();D={'0':[],'1':[]}
 for k,s in enumerate(order):
  col=0
  if len(s)>1:
   for face in itertools.combinations(s,len(s)-1):col^=1<<index[face]
  while col and col.bit_length()-1 in red:col^=red[col.bit_length()-1]
  if col:
   low=col.bit_length()-1;red[low]=col;paired.add(low);dim=len(order[low])-1
   if dim<2 and F[s]-F[order[low]]>1e-10:D[str(dim)].append([F[order[low]],F[s]])
  else:born.add(k)
 for k in born-paired:
  if len(order[k])<3:D[str(len(order[k])-1)].append([F[order[k]],None])
 return D

def cap(xs,n):return [xs[i] for i in np.unique(np.linspace(0,len(xs)-1,min(n,len(xs)),dtype=int))] if xs else []
def run():
 for n,h in json.loads((ROOT/'protocol_freeze.json').read_text()).items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h
 E=json.loads((ROOT/'episodes.json').read_text());A=json.loads((ROOT/'uptake_annotations.json').read_text());B={e['episode']:e for e in E}
 # Extraction only takes source messages, not annotations or manual issue identities.
 U={(e['episode'],m['turn']):units(m['text']) for e in E for m in e['messages']};Q={(e['episode'],m['turn']):sentences(m['text']) for e in E for m in e['messages'] if m['agent']=='Code Reviewer'}
 texts=sorted(set([u['text'] for us in U.values() for u in us]+[q for qs in Q.values() for q in qs]+[a['request'] for a in A]+[prose(m['text']).strip() for e in E for m in e['messages']]))
 X=encode_texts(texts);V=dict(zip(texts,X));dot=lambda a,b:float(np.clip(V[a]@V[b],-1,1))
 rows=[];auto=[]
 for e in E:
  eid=e['episode']
  for m in e['messages']:
   t=m['turn']
   if m['agent']!='Code Reviewer' or t>=len(e['messages']) or e['messages'][t]['agent']!='Programmer':continue
   response=U[eid,t+1]
   for qi,q in enumerate(Q[eid,t]):
    best=max(response,key=lambda u:dot(q,u['text'])) if response else None
    auto.append(dict(episode=eid,request_turn=t,response_turn=t+1,query_index=qi,query=q,top_text=best['text'] if best else '',top_channel=best['channel'] if best else '',cosine=dot(q,best['text']) if best else np.nan))
 for a in A:
  eid,t=a['episode'],a['request_turn'];query=a['request'];res=U[eid,t+1];prev=next((m['turn'] for m in reversed(B[eid]['messages'][:t-1]) if m['agent']=='Programmer'),None);old=U.get((eid,prev),[])
  row={k:a[k] for k in ['annotation_id','episode','request_turn','response_turn','issue_id','implementation','substantive_prose','acknowledgement']};row['query']=query;row['oracle_query']=True
  row['whole_cosine']=dot(prose(B[eid]['messages'][t-1]['text']).strip(),prose(B[eid]['messages'][t]['text']).strip())
  for channel,allowed in [('prose',['prose']),('code',['code','data']),('all',['prose','code','data','unparseable_code'])]:
   choices=[u for u in res if u['channel'] in allowed];top=max(choices,key=lambda u:dot(query,u['text'])) if choices else None;row[channel+'_cosine']=dot(query,top['text']) if top else np.nan;row[channel+'_top']=top['text'] if top else '';row[channel+'_retained']=bool(top and any(v['key']==top['key'] and v['channel']==top['channel'] for v in old)) if top else None
  row['response_source_truncated']=B[eid]['messages'][t]['text'].count('```')%2==1
  choices=Q[eid,t];q=max(choices,key=lambda x:dot(query,x)) if choices else None;row['matched_auto_query']=q;row['query_match_cosine']=dot(query,q) if q else np.nan
  row['echo_max']=max((dot(p['text'],q0) for p in res if p['channel']=='prose' for q0 in choices),default=np.nan)
  row['code_unit_count']=sum(u['channel']=='code' for u in res);row['changed_code_unit_count']=sum(u['channel']=='code' and not any(v['channel']=='code' and v['key']==u['key'] for v in old) for u in res)
  rows.append(row)
 L=pd.DataFrame(rows);L.to_csv(OUT/'issue_retrieval.csv',index=False);pd.DataFrame(auto).to_csv(OUT/'automatic_review_retrieval.csv',index=False)
 metrics=[]
 for target in ['substantive_prose','implementation']:
  g=L[L.implementation.isin(['visible_change','absent','already_present','partial'])].copy()
  y=(g.substantive_prose=='yes') if target=='substantive_prose' else (g.implementation=='visible_change')
  for score in ['whole_cosine','prose_cosine','code_cosine','all_cosine','echo_max','changed_code_unit_count']:
   good=g[score].notna();metrics.append(dict(target=target,positive_definition='yes' if target=='substantive_prose' else 'visible_change versus other actionable observations',score=score,records=int(good.sum()),positive_records=int(y[good].sum()),descriptive_auc=roc_auc_score(y[good],g.loc[good,score]) if y[good].nunique()==2 else None))
 pd.DataFrame(metrics).to_csv(OUT/'descriptive_score_comparison.csv',index=False)
 topology=[];diagrams=[]
 # Each review/respond pair at observed time; annotations do not select witnesses.
 for e in E:
  eid=e['episode'];reviews=[m['turn'] for m in e['messages'] if m['agent']=='Code Reviewer']
  for end in [t+1 for t in reviews if t<len(e['messages']) and e['messages'][t]['agent']=='Programmer']:
   responses=[m['turn'] for m in e['messages'][:end] if m['agent']=='Programmer'][-2:];vertices=[dict(turn=t,**u) for t in responses for u in cap(U[eid,t],16)];qs=cap([dict(turn=t,text=q) for t in reviews if t<end for q in Q[eid,t]],24)
   if not vertices or not qs:continue
   costs=np.array([[(1-dot(u['text'],q['text']))/2 for q in qs] for u in vertices]);F={s:float(costs[list(s)].max(0).min()) for n in [1,2,3] for s in itertools.combinations(range(len(vertices)),n)};D=persistence(F)
   diagrams.append(dict(episode=eid,end_turn=end,vertices=vertices,witnesses=qs,costs=costs.tolist(),diagrams=D))
   for cosine in [.35,.5,.65]:
    cost=(1-cosine)/2;K=frozenset(s for s,b in F.items() if b<=cost+1e-12);h0=ph.homology(K,0)['betti'];h1=ph.homology(K,1)['betti'];assert h0==sum(b<=cost and (d is None or cost<d) for b,d in D['0']);assert h1==sum(b<=cost and (d is None or cost<d) for b,d in D['1'])
    topology.append(dict(episode=eid,end_turn=end,cosine=cosine,vertices=len(vertices),witnesses=len(qs),covered_vertices=sum(len(s)==1 for s in K),edges=sum(len(s)==2 for s in K),triangles=sum(len(s)==3 for s in K),incidences=int((costs<=cost).sum()),beta0=h0,beta1=h1,source_truncated=any(B[eid]['messages'][t-1]['text'].count('```')%2 for t in responses)))
 T=pd.DataFrame(topology);T.to_csv(OUT/'automatic_dowker_states.csv',index=False);(OUT/'automatic_dowker_details.json').write_text(json.dumps(diagrams))
 # No future source and positive topological control (three witnesses, triangle without face).
 cycle=ph.dowker({'a':[0,1],'b':[1,2],'c':[0,2]});assert ph.homology(cycle,1)['betti']==1;filled=ph.dowker({'a':[0,1,2]});assert ph.homology(filled,1)['betti']==0
 for d in diagrams:assert all(q['turn']<d['end_turn'] for q in d['witnesses']) and all(u['turn']<=d['end_turn'] for u in d['vertices'])
 summary=dict(episodes=len(E),issue_records=len(L),automatic_queries=len(auto),topological_states=len(T),positive_H1_states=int((T.beta1>0).sum()),truncated_states=int(T.source_truncated.sum()),protocol_sha256=hashlib.sha256((ROOT/'protocol.json').read_bytes()).hexdigest(),metrics=metrics)
 (OUT/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2));return L,T,pd.DataFrame(metrics)
if __name__=='__main__':run()
