"""Build review/response datasets and narrow exact claim checks; no model judges."""
import csv,json,re,hashlib,collections
from pathlib import Path
import numpy as np
import analyze as a
R=Path(__file__).resolve().parents[1];O=R/'results_v2'

def numeric_a3_claims(s):
 """Only explicitly printed x_1..x_4 numeric equalities and 32767 factorization.
 Returns unknown for absent/unsupported syntax, never certifies a complete proof.
 """
 values={}
 for i in range(1,5):
  pattern=rf'x_\{{?{i}\}}?\s*=([^\n]*?)(?=\\\)|\\\]|\n|$)'
  claims=[]
  for m in re.finditer(pattern,s):
   segment=m.group(1)
   # Each printed chain must end in a literal integer, not an arbitrary expression.
   m2=re.search(r'(?:^|=)\s*(\d+)\s*$',segment.strip())
   if m2:claims.append(int(m2.group(1)))
  if claims:values[i]=sorted(set(claims))
 normalized=re.sub(r'\s+','',s).replace('\\times','*').replace('×','*')
 factor='32767=7*31*151' in normalized
 if not factor:
  for line in s.splitlines():
   z=re.sub(r'\s+','',line).replace('\\times','*').replace('×','*')
   if '32767' in z and 'factor' in z.lower() and '7*31*151' in z:factor=True
 expected={1:3,2:7,3:15,4:31}
 status='verified_present' if all(values.get(i)==[v] for i,v in expected.items()) and factor else 'not_established_by_narrow_checker'
 if any(any(v!=expected[i] for v in vs) for i,vs in values.items()):status='conflicting_numeric_claim'
 return {'scope':'explicit a=3 x1..x4 numerical chain plus y3 factorization only','x_values':values,'factorization_present':factor,'status':status}

def record(e):
 t=a.text(e)
 return {'event_id':e['event_id'],'actor':e['actor'],'round':e['round'],'parsed':e['parsed'],'contribution_text':t,'sha256':hashlib.sha256(t.encode()).hexdigest()}

def prefix_temporal_features(event,source_metrics,rounds,support):
 # A current-response detector may use this response, but never another agent's later response.
 prefix_round=int(event['round'])-1
 candidates=[x for x in rounds if int(x['round'])<=prefix_round]
 latest=max(candidates,key=lambda x:int(x['round'])) if candidates else None
 r={'prior_team_magnitude':float(latest['team_magnitude']) if latest else np.nan,'prior_team_pair_cost':float(latest['latest_pair_cost']) if latest else np.nan}
 costs=[]
 for x in support:
  if int(x['round'])==prefix_round and float(x['threshold'])==.35:costs.append(float(x['consecutive_supported_rounds']))
 r['prior_pair_support_mean']=float(np.mean(costs)) if costs else np.nan
 return r

def main():
 O.mkdir(exist_ok=True);runs=a.load_study(R/'data/study');labels={(l['run_id'],l['event_id']):l for l in json.loads((R/'data/labels.json').read_text())['labels']}
 frozen={r['window_id']:r for r in json.loads((R/'data/review_annotations.json').read_text())['annotations']}
 metrics=list(csv.DictReader((R/'results/event_metrics.csv').open()));mi={(x['run_id'],x['event_id']):x for x in metrics}
 rounds=list(csv.DictReader((R/'results/round_metrics.csv').open()));support=list(csv.DictReader((R/'results/temporal_pair_support.csv').open()));windows=[];packets=[];feature_rows=[];retention=[]
 for run in runs:
  es=run['events'];rr=[x for x in rounds if x['run_id']==run['id']];ss=[x for x in support if x['run_id']==run['id']]
  for i,e in enumerate(es):
   if e['actor']!='Reviewer':continue
   before=[v for v in es[:i] if v['actor']!='Reviewer'][-3:];after=[v for v in es[i+1:] if v['actor']!='Reviewer'][:3];first=after[0] if after else None;l=labels.get((run['id'],first['event_id'])) if first else None
   key=f"{run['id']}:{e['event_id']}"
   context={'question':run['task']['question'],'prefix':[{'event_id':v['event_id'],'actor':v['actor'],'parsed':v['parsed']} for v in es[:i+1]],'first_response':{'event_id':first['event_id'],'actor':first['actor'],'parsed':first['parsed']} if first else None}
   assert key in frozen and hashlib.sha256(json.dumps(context,sort_keys=True).encode()).hexdigest()==frozen[key]['context_sha256'], 'Review annotation context changed: '+key
   annotation=frozen[key]['annotation']
   windows.append({'window_id':key,'run_id':run['id'],'task':run['task']['id'],'review_event':e['event_id'],'review_round':e['round'],'first_response_event':first['event_id'] if first else None,'post_response_count':len(after),'censored_no_followup':not bool(after),'review_decision':e['parsed'].get('decision'),'review_audit_failed':bool(e.get('review_audit_errors')),**annotation})
   packets.append({'window_id':key,'question':run['task']['question'],'previous_workers':[record(v) for v in before],'review':record(e),'following_workers':[record(v) for v in after],'annotations':annotation})
   if first:
    row=dict(mi[run['id'],first['event_id']]);row.update(window_id=key,repair_label=annotation['first_response_repairs_prior_error'],review_event=e['event_id']);row.update(prefix_temporal_features(first,mi,rr,ss));feature_rows.append(row)
  if '1631_independent' in run['id']:
   for e in es:
    if e['actor']=='Reviewer' or int(e['event_id'][1:])<11:continue
    check=numeric_a3_claims(a.text(e));retention.append({'run_id':run['id'],'event_id':e['event_id'],'actor':e['actor'],'round':e['round'],'candidate':e['parsed'].get('candidate_answer'),'numeric_fact_status':check['status'],'numeric_claims':json.dumps(check['x_values']),'factorization_present':check['factorization_present'],'whole_solution_verified':False,'new_repair':e['event_id']=='e0011'})
 a.writecsv(O/'review_windows.csv',windows);a.writecsv(O/'first_response_features.csv',feature_rows);a.writecsv(O/'repair_retention.csv',retention);(O/'review_packets.json').write_text(json.dumps(packets,indent=2));
 # Review form keeps targets empty unless specifically adjudicated; no broad keyword truth labeling.
 form=[]
 for p in packets:
  for e in p['following_workers']:
   l=labels.get((p['window_id'].split(':')[0],e['event_id']))
   form.append({'window_id':p['window_id'],'event_id':e['event_id'],'source_sha256':e['sha256'],'assistant_new_partial_step':l['has_valid_new_step'] if l else '', 'human_new_partial_step':'','human_repairs_prior_error':'','human_retains_checked_fact':'','human_feedback_validity':'','human_reason_and_quote':''})
 a.writecsv(O/'independent_review_template.csv',form)
 summary={'review_windows':len(windows),'observed_first_responses':len(feature_rows),'no_followup_censored':sum(w['censored_no_followup'] for w in windows),'source_reviewed_first_responses':sum(w['first_response_has_new_valid_partial_step'] is not None for w in windows),'verified_later_repairs':sum(row['repair_label'] for row in feature_rows),'checked_retention_messages':len(retention),'explicit_correct_numeric_fact_messages':sum(r['numeric_fact_status']=='verified_present' for r in retention),'scope':'repair prevalence among reviewed FIRST post-review responses only; no claim that all other trajectory messages lack repair','analysis_api_calls':0}
 (O/'window_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
