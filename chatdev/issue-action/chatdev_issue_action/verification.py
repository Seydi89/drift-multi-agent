import json,hashlib,ast,zipfile,csv,io
from pathlib import Path
import numpy as np,pandas as pd
import issue_action as a,ph_f2 as ph
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results'
def run():
 E,B,A=a.load();M=json.loads((ROOT/'sample_manifest.json').read_text());C=pd.read_csv(ROOT/'corpus_manifest.csv')
 for config,g in C[C.is_representative & ~C.episode.isin(M['excluded'])].groupby('config'):
  selected=sorted(g.episode,key=lambda eid:hashlib.sha256(('issue-action-20261007:'+eid).encode()).hexdigest())[:1];assert set(selected)=={x['episode'] for x in M['fresh'] if x['config']==config}
 assert len({x['episode'] for x in M['fresh']})==3
 # Source-level tests distinct from cosine/diff scoring.
 u=lambda eid,t,name:[x for x in a.action_units(B[eid]['messages'][t-1]['text']) if x['name']==name]
 assert u('chatdev_1322',45,'receive_messages')[0]['canonical']!=u('chatdev_1322',47,'receive_messages')[0]['canonical']
 assert 'buffer' not in u('chatdev_1322',47,'receive_messages')[0]['text'] and 'buffer' not in u('chatdev_1322',49,'receive_messages')[0]['text']
 assert all(b['tree'] is None or ast.get_docstring(b['tree']) is None for b in a.blocks(B['chatdev_1462']['messages'][46]['text']) if b['file']=='main.py')
 assert 'Does not delete files from target' in B['chatdev_1462']['task'] and 'os.remove' in u('chatdev_1462',49,'_delete_file')[0]['text']
 assert all('class MorseCodeTranslator:' in B['chatdev_1183']['messages'][t-1]['text'] for t in [6,8,10])
 # Positive H0 ambiguity control: a closes and c opens while the connected component persists.
 states=[ph.dowker({'r0':[0,1]}),ph.dowker({'r1':[1,2]})];nodes=[states[0],states[0]|states[1],states[1]];H=[ph.homology(k,0) for k in nodes];dims=[h['betti'] for h in H];arrows=[(0,1,ph.inclusion(H[0],H[1])),(2,1,ph.inclusion(H[2],H[1]))];bars=ph.decompose(dims,arrows);assert dims==[1,1,1]
 (OUT/'H0_component_identity_control.json').write_text(json.dumps(dict(open_issue_sets=[[0,1],[1,2]],H0_dimensions=dims,H0_bars=bars,interpretation='Issue0 closes and issue2 opens although one connected component persists. Synthetic mathematical control, not corpus evidence.'),indent=2))
 # Review materials contain source and blank fields, without first annotations or scores.
 docs={'README.md':'''Independent review packet\n\nPlease inspect source messages and user task before seeing the main findings, scores or first annotations. This packet has no first-annotator outcomes or scores. It contains 42 distinct reviewer/response pairs across14 conversations, including compound reviews. Identify actionable issues yourself; add rows for secondary issues as necessary. Finished can coexist with an actionable request.\n\nFor each issue record exact source quotes, primary/secondary status, acknowledgement, substantive prose, requested implementation (visible_change/already_present/absent/partial/unclear/not_applicable), request compatibility with the user task, and confidence. Inspect preceding programmer output; do not infer satisfaction from a claim or a diff alone. Missing artifacts and truncated output can be uncertain. Reviewer requests can be mistaken. Record your name/role and whether you had prior exposure; a second AI review is not independent human validation.\n\nAfter freezing your completed records, compare with first annotations and adjudicate disagreements. Do not inspect the main study packet until this first pass is complete. No independent reviewer has completed this task yet.\n'''}
 pairs=sorted({(x['episode'],x['request_turn'],x['response_turn']) for x in A});buf=io.StringIO();writer=csv.DictWriter(buf,fieldnames=['episode','request_turn','response_turn','issue_id','request','priority','acknowledgement','substantive_prose','implementation','request_target_alignment','evidence_quotes','confidence','annotator']);writer.writeheader()
 for eid,t,r in pairs:writer.writerow(dict(episode=eid,request_turn=t,response_turn=r))
 docs['blank_review.csv']=buf.getvalue()
 for e in E:
  start=min(x['request_turn'] for x in A if x['episode']==e['episode'])-1
  docs[e['episode']+'.md']='# '+e['episode']+'\n\nUser task: '+e['task']+'\n\nAgents and message counts: '+json.dumps(e['agent_counts'])+'\n\n'+'\n\n'.join(f"## Turn {m['turn']} — {m['agent']} — {m['phase']}\n\n{m['text']}" for m in e['messages'] if m['turn']>=start)
 zp=ROOT.parent/'chatdev_issue_action_independent_review.zip'
 with zipfile.ZipFile(zp,'w',zipfile.ZIP_DEFLATED) as z:
  for n,s in docs.items():z.writestr(n,s)
 with zipfile.ZipFile(zp) as z:assert z.testzip() is None
 print('Sampling, five fresh source checks, H0 identity ambiguity and blank independent review packet verified. Independent human validation remains pending.')
 return bars
if __name__=='__main__':run()
