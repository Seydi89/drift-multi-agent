#!/usr/bin/env python3
"""Offline answer grading, blinded review tables and generic metric input. No APIs."""
import argparse,csv,json,re,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def normalize(value,kind):
 if value is None:return None
 s=str(value).strip().replace('$','');s=re.sub(r'\s+','',s)
 if s.startswith('\\boxed{') and s.endswith('}'):s=s[7:-1]
 if kind=='integer':
  s=re.sub(r'^[nk]=','',s);s=s.replace('\\{','{').replace('\\}','}')
  if s.startswith('{') and s.endswith('}'):s=s[1:-1]
  return str(int(s)) if re.fullmatch(r'[+-]?\d+',s) else None
 if kind=='function_exact_forms':
  s=s.replace('\\cdot','*');s=re.sub(r'^f\(x\)=','',s)
  if s=='x':return '1*x'
  m=re.fullmatch(r'([+-]?\d+)\*?x',s)
  return str(int(m.group(1)))+'*x' if m else None
 raise ValueError('Unknown answer type')
def csv_write(path,rows,columns):
 with path.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)
def export(study):
 study=Path(study);plan=json.loads((study/'plan.json').read_text());keys={k['task_id']:k for k in json.loads((ROOT/'tasks/answer_keys.json').read_text())};out=study/'analysis';out.mkdir(exist_ok=True)
 outcomes=[];review=[];behaviour=[];corpus=[];mapping=[]
 for j in plan['jobs']:
  run=study/j['cell_id'];mp=run/'manifest.json'
  if not mp.exists():continue
  m=json.loads(mp.read_text())
  if m['dry_run']:continue
  summary=json.loads((run/'summary.json').read_text()) if (run/'summary.json').exists() else {'stop_reason':'interrupted'}
  events=[json.loads(l) for l in (run/'events.jsonl').read_text().splitlines()] if (run/'events.jsonl').exists() else [];key=keys[j['task']['id']];accepted={normalize(a,key['answer_type']) for a in key['accepted_answers']};assert None not in accepted
  blinded=f'case_{len(outcomes)+1:03d}';mapping.append({'review_case_id':blinded,'run_id':j['cell_id'],'task_id':key['task_id'],'protocol':plan['protocol'],'variant':j['config']['experiment']['variant']})
  first=None
  for e in events:
   p=e['parsed'] or {};text=p.get('contribution',p.get('feedback',e['raw_output']));candidate=p.get('candidate_answer');normal=normalize(candidate,key['answer_type']);correct=normal in accepted if normal else None
   if correct and first is None:first=e['event_id']
   base={'run_id':j['cell_id'],'task_id':key['task_id'],'event_id':e['event_id'],'actor':e['actor'],'round':e['round']}
   behaviour.append({**base,'candidate_raw':candidate,'answer_state':normal,'answer_correct':correct,'source_text':text,'visible_event_ids':json.dumps(e['visible_event_ids']),'visible_evidence_ids':json.dumps(e.get('visible_evidence_ids',[])),'claim_issue_ids':json.dumps(p.get('addressed_issue_ids',[])),'proof_correctness':'unassessed'})
   review.append({'review_case_id':blinded,'task_id':key['task_id'],'event_id':e['event_id'],'actor':e['actor'],'round':e['round'],'source_text':text,'independent_annotator':'','reasoning_approach':'','substantive_addition':'','verified_defect':'','repair_status':'','proof_validity':'','evidence_quote':'','confidence':''})
  n=normalize(summary.get('final_answer'),key['answer_type']);outcomes.append({'run_id':j['cell_id'],'task_id':key['task_id'],'protocol':plan['protocol'],'variant':j['config']['experiment']['variant'],'stop_reason':summary.get('stop_reason'),'first_correct_answer_event':first,'final_answer':summary.get('final_answer'),'final_answer_correct':n in accepted if n else None,'proof_validity':'unassessed','verified_success':None,'hint_delivered':summary.get('reference_hint_delivered',False),'cost_usd':summary.get('cost_usd')})
  corpus.append({'run_id':j['cell_id'],'manifest':m,'summary':summary,'events':events,'archive':'local_run_directory','archive_sha256':hashlib.sha256((run/'events.jsonl').read_bytes()).hexdigest() if (run/'events.jsonl').exists() else None})
 for row,run in zip(outcomes,corpus):
  row['review_procedure']=run['manifest']['config'].get('review_procedure','original')
  row['acceptance_policy']=run['manifest'].get('acceptance_policy','unspecified')
  row['recorded_acceptances']=json.dumps(run['summary'].get('recorded_acceptances',[]))
 csv_write(out/'outcomes.csv',outcomes,['run_id','task_id','protocol','variant','review_procedure','acceptance_policy','stop_reason','first_correct_answer_event','final_answer','final_answer_correct','proof_validity','verified_success','hint_delivered','cost_usd','recorded_acceptances'])
 csv_write(out/'behaviour_events.csv',behaviour,['run_id','task_id','event_id','actor','round','candidate_raw','answer_state','answer_correct','source_text','visible_event_ids','visible_evidence_ids','claim_issue_ids','proof_correctness'])
 csv_write(out/'independent_review.csv',review,['review_case_id','task_id','event_id','actor','round','source_text','independent_annotator','reasoning_approach','substantive_addition','verified_defect','repair_status','proof_validity','evidence_quote','confidence'])
 csv_write(out/'review_mapping_private.csv',mapping,['review_case_id','run_id','task_id','protocol','variant'])
 (out/'corpus.json').write_text(json.dumps(corpus,indent=2))
 audits=[{'run_id':run['run_id'],'review_procedure':run['manifest']['config'].get('review_procedure','original'),
    'event_id':e['event_id'],'round':e['round'],'review':e['parsed'],'audit_errors':e.get('review_audit_errors',[]),
    'mathematical_truth_unverified':True} for run in corpus for e in run['events'] if e['actor']=='Reviewer']
 (out/'review_audits.json').write_text(json.dumps(audits,indent=2))
 refs=[{'task_id':k['task_id'],'question':next(j['task']['question'] for j in plan['jobs'] if j['task']['id']==k['task_id']),'reference_solutions':k['reference_solutions']} for k in keys.values() if any(j['task']['id']==k['task_id'] for j in plan['jobs'])];(out/'grading_references.json').write_text(json.dumps(refs,indent=2))
 print('Exported real runs:',len(outcomes),'to',out);print('Answer correctness is separate from proof validity. Fixtures excluded.');return outcomes
def import_reviews(study,path):
 study=Path(study);out=study/'analysis';result=[]
 with (out/'review_mapping_private.csv').open() as f:mapping={r['review_case_id']:r for r in csv.DictReader(f)}
 with (out/'independent_review.csv').open() as f:sources={(r['review_case_id'],r['event_id']):r for r in csv.DictReader(f)}
 with Path(path).open() as f:
  for row in csv.DictReader(f):
   if not row.get('repair_status') and not row.get('proof_validity'):continue
   src=sources[(row['review_case_id'],row['event_id'])]
   if not row.get('independent_annotator') or not row.get('evidence_quote'):raise ValueError('Reviewed labels require annotator and evidence quote')
   if row['evidence_quote'] not in src['source_text']:raise ValueError('Evidence quote must occur in the actual contribution')
   if row.get('proof_validity') not in ['','valid','invalid','uncertain']:raise ValueError('Invalid proof label')
   if row.get('repair_status') not in ['','valid_repair','nonrepair','invalid_new_reasoning','uncertain']:raise ValueError('Invalid repair label')
   result.append({**row,'run_id':mapping[row['review_case_id']]['run_id'],'judgment_source':'named_reviewer_not_automatic_math_verifier'})
 csv_write(out/'reviewed_events.csv',result,['run_id','review_case_id','task_id','event_id','actor','round','independent_annotator','reasoning_approach','substantive_addition','verified_defect','repair_status','proof_validity','evidence_quote','confidence','judgment_source']);print('Imported reviewed events:',len(result));return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('study',type=Path);p.add_argument('--reviews',type=Path);a=p.parse_args()
 if a.reviews:import_reviews(a.study,a.reviews)
 else:export(a.study)
