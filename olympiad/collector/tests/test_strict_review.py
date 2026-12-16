import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import swarm,study

class StrictReviewTests(unittest.TestCase):
 def proposal(self):
  return {'event_id':'e0001','actor':'A','parsed':{'candidate_answer':'2','submission_ready':True}}
 def review(self):
  return {'feedback':'Fixture audit, not mathematical verification.','decision':'accept','accepted_answer':'2','issues':[],
   'checks':[{'claim':'Fixture','kind':k,'status':'verified','calculation_or_argument':'Fixture argument','evidence_event_ids':['e0001']} for k in ['substitution','algebra','proof_obligation']],
   'resolution_checks':[],'solution_event_ids':['e0001']}
 def test_schema_and_valid_structural_acceptance(self):
  r=self.review();swarm.validate(r,swarm.STRICT_REVIEW_SCHEMA)
  self.assertEqual(swarm.review_audit_errors(r,[self.proposal()]),[])
  # An internally consistent model claim can still be mathematically false;
  # this guard does not promote it to mathematical ground truth.
 def test_missing_checks_and_solution_evidence_rejected(self):
  r=self.review();r['checks']=[];r['solution_event_ids']=[]
  errors=swarm.review_audit_errors(r,[self.proposal()])
  self.assertIn('missing_required_acceptance_checks',errors);self.assertIn('missing_complete_solution_evidence',errors)
 def test_unverified_or_refuted_check_cannot_be_accepted(self):
  for status in ['unverified','refuted']:
   r=self.review();r['checks'][0]['status']=status
   self.assertIn('unverified_or_refuted_acceptance',swarm.review_audit_errors(r,[self.proposal()]))
 def test_previous_open_issue_cannot_silently_disappear(self):
  prior={'actor':'Reviewer','event_id':'e0010','parsed':{'issues':[{'id':'I1','status':'open'}]}}
  self.assertIn('previous_issue_not_audited',swarm.review_audit_errors(self.review(),[self.proposal(),prior]))
 def test_resolution_requires_worker_evidence(self):
  prior={'actor':'Reviewer','event_id':'e0010','parsed':{'issues':[{'id':'I1','status':'open'}]}}
  r=self.review();r['issues']=[{'id':'I1','status':'resolved','description':'fixture','evidence_event_ids':['e0001']}]
  r['resolution_checks']=[{'issue_id':'I1','status':'resolved','repair_event_ids':[],'justification':'fixture'}]
  self.assertIn('resolution_without_repair_evidence',swarm.review_audit_errors(r,[self.proposal(),prior]))
  r['resolution_checks'][0]['repair_event_ids']=['e0010']
  self.assertIn('unknown_or_nonworker_evidence',swarm.review_audit_errors(r,[self.proposal(),prior]))
 def test_workers_unchanged_and_strict_reviewer_receives_no_answer_key(self):
  task={'question':'Fixture question'}
  self.assertEqual(swarm.messages_for(task,[],'A',1),swarm.messages_for(task,[],'A',1,review_procedure='strict_v2'))
  msg=swarm.messages_for(task,[],'Reviewer',3,review_procedure='strict_v2')
  self.assertIn('Agreement',msg[0]['content']);self.assertNotIn('reference_solutions',json.dumps(msg))
 def test_default_strict_and_matched_comparison(self):
  p=study.make_plan();self.assertEqual(len(p['jobs']),8)
  self.assertTrue(all(j['config']['review_procedure']=='strict_v2' and not j['config']['stop_on_reviewer_acceptance'] for j in p['jobs']))
  p=study.make_plan('reviewer_comparison');self.assertEqual(len(p['jobs']),16)
  for i in range(0,16,4):
   group=p['jobs'][i:i+4];self.assertEqual(len({j['task']['id'] for j in group}),1)
   self.assertEqual({(j['config']['initial_policy'],j['config']['review_procedure']) for j in group},
    {(v,r) for v in ['independent_first_round','shared_sequential'] for r in ['original','strict_v2']})
   self.assertTrue(all(not j['config']['stop_on_reviewer_acceptance'] for j in group))
 def test_strict_acceptance_records_and_continues_to_horizon(self):
  class Accept(swarm.DryClient):
   def call(client,*args):
    receipt=super().call(*args);p=json.loads(receipt['choices'][0]['message']['content'])
    if args[-2]=='Reviewer':
     p=self.review()
    else:p.update(candidate_answer='2',submission_ready=True)
    receipt['choices'][0]['message']['content']=json.dumps(p);return receipt
  j=study.make_plan()['jobs'][0];c=copy.deepcopy(j['config']);c['rounds']=6
  with tempfile.TemporaryDirectory() as t,patch('builtins.print'):
   s=swarm.run_episode(j['task'],c,Path(t)/'strict',Accept(),'swarm',0,True)
  self.assertEqual(s['completed_round'],6);self.assertEqual(s['stop_reason'],'round_limit');self.assertEqual(len(s['recorded_acceptances']),2)
 def test_invalid_audit_preserved_and_continues_without_retry(self):
  class Bad(swarm.DryClient):
   def call(client,*args):
    receipt=super().call(*args);p=json.loads(receipt['choices'][0]['message']['content'])
    if args[-2]=='Reviewer':p=self.review();p['checks']=[]
    else:p.update(candidate_answer='2',submission_ready=True)
    receipt['choices'][0]['message']['content']=json.dumps(p);return receipt
  j=study.make_plan()['jobs'][0];c=copy.deepcopy(j['config']);c['rounds']=6
  with tempfile.TemporaryDirectory() as t,patch('builtins.print'):
   out=Path(t)/'invalid';s=swarm.run_episode(j['task'],c,out,Bad(),'swarm',0,True)
   events=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
   self.assertTrue(events[-1]['review_audit_errors']);self.assertTrue((out/'e0010_response.json').exists())
  self.assertEqual(s['events'],20);self.assertEqual(s['stop_reason'],'round_limit');self.assertEqual(s['recorded_acceptances'],[])
  self.assertEqual(s['review_audit_failure_count'],2);self.assertEqual(len(s['reviewer_claimed_acceptances']),2)

if __name__=='__main__':unittest.main()
