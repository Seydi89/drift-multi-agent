import copy,csv,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import swarm,study,export_study
class StudyTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
 def test_balanced_blocks_and_order(self):
  p=study.make_plan('natural');self.assertEqual(len(p['jobs']),8);self.assertEqual(p,study.make_plan('natural'))
  for i in range(0,8,2):
   a,b=p['jobs'][i:i+2];self.assertEqual(a['block_id'],b['block_id']);self.assertEqual(a['task'],b['task']);self.assertNotEqual(a['config']['initial_policy'],b['config']['initial_policy'])
 def test_public_task_allowlist_and_offline_keys(self):
  for j in study.make_plan()['jobs']:
   self.assertEqual(set(j['task']),{'id','question','source'});self.assertNotIn('reference_hint',j['config'])
   msg=swarm.messages_for(j['task'],[],'A',1);s=json.dumps(msg);self.assertNotIn('reference_solutions',s);self.assertNotIn('accepted_answers',s)
 def test_hint_is_partial_and_visible_only_after_round3(self):
  p=study.make_plan('feedback');self.assertEqual(len(p['jobs']),8)
  j=next(j for j in p['jobs'] if j['config'].get('reference_hint'));c=copy.deepcopy(j['config']);c['rounds']=4
  with patch('builtins.print'):s=swarm.run_episode(j['task'],c,self.root/'hint',swarm.DryClient(),'swarm',0,True)
  self.assertTrue(s['reference_hint_delivered'])
  for req in (self.root/'hint').glob('*_request.json'):
   q=json.loads(req.read_text());body=json.loads(q['messages'][1]['content']);self.assertEqual(bool(q['visible_evidence_ids']),q['round']>=4)
   self.assertEqual('experiment_evidence' in body,q['round']>=4)
 def test_acceptance_does_not_end_fixed_horizon(self):
  class Accept(swarm.DryClient):
   def call(self,*args):
    r=super().call(*args);p=json.loads(r['choices'][0]['message']['content'])
    if args[-2]=='Reviewer':p.update(decision='accept',accepted_answer='2',issues=[])
    else:p.update(candidate_answer='2',submission_ready=True)
    r['choices'][0]['message']['content']=json.dumps(p);return r
  j=study.make_plan('feedback')['jobs'][0];c=copy.deepcopy(j['config']);c['rounds']=6
  with patch('builtins.print'):s=swarm.run_episode(j['task'],c,self.root/'fixed',Accept(),'swarm',0,True)
  self.assertEqual(s['stop_reason'],'round_limit');self.assertEqual(s['completed_round'],6);self.assertEqual(len(s['recorded_acceptances']),2)
 def test_resume_never_replays_started_cells(self):
  p=study.make_plan();p['jobs']=p['jobs'][:2]
  for j in p['jobs']:j['config']['rounds']=1
  with patch('builtins.print'):
   study.run_plan(p,self.root/'s',True,limit=1);before=(self.root/'s'/p['jobs'][0]['cell_id']/'events.jsonl').read_bytes();r=study.run_plan(p,self.root/'s',True,resume=True)
  self.assertTrue(r['all_cells_started']);self.assertEqual(before,(self.root/'s'/p['jobs'][0]['cell_id']/'events.jsonl').read_bytes())
  with self.assertRaises(AssertionError):study.run_plan(p,self.root/'s',False,resume=True)
 def test_interrupted_attempt_is_reserved_not_replayed(self):
  f=self.root/'interrupted';f.mkdir();swarm.write_json(f/'e0001_request.json',{'event_id':'e0001','estimated_reserved_usd':.123})
  cost,status=study.previous_cost(f);self.assertAlmostEqual(cost,.123);self.assertEqual(status,'interrupted_not_replayed')
 def test_global_budget_stops_before_call(self):
  p=study.make_plan(budget=1e-9)
  class NoCalls(swarm.DryClient):
   def call(self,*args):raise AssertionError('Budget must stop before call')
  with patch('builtins.print'):r=study.run_plan(p,self.root/'budget',True,client=NoCalls())
  self.assertEqual(len(r['cells']),1);self.assertEqual(r['cells'][0]['status'],'batch_cost_budget')
 def test_fixture_export_excluded(self):
  p=study.make_plan();p['jobs']=p['jobs'][:1];p['jobs'][0]['config']['rounds']=1
  with patch('builtins.print'):study.run_plan(p,self.root/'dry',True);result=export_study.export(self.root/'dry')
  self.assertEqual(result,[]);self.assertEqual(json.loads((self.root/'dry/analysis/corpus.json').read_text()),[])
 def test_answer_matching_is_not_proof_grading(self):
  self.assertEqual(export_study.normalize('\\boxed{n=2}','integer'),'2');self.assertEqual(export_study.normalize('{2}','integer'),'2');self.assertIsNone(export_study.normalize('2 or 3','integer'))
  self.assertEqual(export_study.normalize('f(x)=2 x','function_exact_forms'),'2*x');self.assertEqual(export_study.normalize('f(x)=3x','function_exact_forms'),'3*x');self.assertIsNone(export_study.normalize('I think f(x)=2x','function_exact_forms'))
 def test_reference_witnesses(self):
  # Exact arithmetic boundary checks supplement the written reference proof;
  # they do not certify generated model derivations.
  self.assertEqual(17*18*19,5814)
  self.assertEqual((2**11-1),23*89)
  self.assertEqual([2**n-1 for n in [2,5]],[3,31])
  for c in range(-20,21):
   x,y,z=c-1,c+1,3*c;self.assertEqual(len({x,y,z}),3);self.assertEqual((x+c)+(y+c),z+c)
  for q in range(-20,21):
   x=abs(q)+1;y=-x-q;self.assertNotEqual(x,y);self.assertEqual(x*x+q*x,y*y+q*y)
  for x in range(1,6):
   for y in range(1,6):self.assertEqual(2*(x+2*y),2*(x+y)+2*y)
 def review_fixture(self):
  # Mock transport in a temporary test directory: never collected research data.
  p=study.make_plan();p['jobs']=p['jobs'][:1];p['jobs'][0]['config']['rounds']=1
  s=self.root/'mock_review'
  with patch('builtins.print'):
   study.run_plan(p,s,False,client=swarm.DryClient());outcomes=export_study.export(s)
  self.assertEqual(outcomes[0]['proof_validity'],'unassessed');self.assertIsNone(outcomes[0]['verified_success'])
  f=s/'analysis/independent_review.csv'
  with f.open() as handle:rows=list(csv.DictReader(handle))
  rows[0].update(independent_annotator='test reviewer',proof_validity='invalid',repair_status='nonrepair',evidence_quote=rows[0]['source_text'][:20])
  reviewed=s/'reviewed.csv';export_study.csv_write(reviewed,rows,list(rows[0]))
  return s,reviewed,rows
 def test_review_import_preserves_unassessed_final_success(self):
  s,f,rows=self.review_fixture()
  with patch('builtins.print'):labels=export_study.import_reviews(s,f)
  self.assertEqual(len(labels),1);self.assertEqual(labels[0]['proof_validity'],'invalid')
  with (s/'analysis/outcomes.csv').open() as handle:self.assertEqual(next(csv.DictReader(handle))['verified_success'],'')
 def test_review_import_rejects_invented_evidence(self):
  s,f,rows=self.review_fixture();rows[0]['evidence_quote']='invented quotation absent from transcript'
  export_study.csv_write(f,rows,list(rows[0]))
  with self.assertRaisesRegex(ValueError,'Evidence quote'):export_study.import_reviews(s,f)
if __name__=='__main__':unittest.main()
