import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import swarm,study

class ContinuationTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
 def stopped_fixture(self):
  plan=study.make_plan();plan['jobs']=plan['jobs'][:1];job=plan['jobs'][0];job['config']['rounds']=6
  review=json.loads((Path(__file__).parent/'fixtures/reviewer_missing_obligation.json').read_text())
  class BadReview(swarm.DryClient):
   def call(self,*args):
    receipt=super().call(*args)
    if args[-2]=='Reviewer':receipt['choices'][0]['message']['content']=json.dumps(review)
    return receipt
  folder=self.root/'study'
  with patch('builtins.print'):study.run_plan(plan,folder,True,client=BadReview())
  run=folder/job['cell_id'];events=[json.loads(l) for l in (run/'events.jsonl').read_text().splitlines()][:10]
  # Synthetic legacy snapshot for resume testing; not research data.
  (run/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
  for f in run.glob('e*_*.json'):
   if int(f.name[1:5])>10:f.unlink()
  summary=json.loads((run/'summary.json').read_text());summary.update(stop_reason='invalid_review_audit',events=10,worker_contributions=9,reviews=1,completed_round=3,
   cost_usd=sum(e['cost_usd'] for e in events),tokens=sum(e['usage']['total_tokens'] for e in events),recorded_acceptances=[],elapsed_seconds=events[-1]['elapsed_seconds'])
  swarm.write_json(run/'summary.json',summary)
  return plan,folder,run,events
 def test_recorded_live_failure_reproduces_missing_obligation(self):
  r=json.loads((Path(__file__).parent/'fixtures/reviewer_missing_obligation.json').read_text())
  previous=[{'event_id':f'e{i:04d}','actor':'A','parsed':{'candidate_answer':'5','submission_ready':True}} for i in range(1,10)]
  self.assertEqual(swarm.review_audit_errors(r,previous),['missing_required_acceptance_checks'])
 def test_resume_starts_round4_preserves_prefix_and_original_summary(self):
  plan,folder,run,es=self.stopped_fixture();prefix=(run/'events.jsonl').read_bytes();saved_receipt=(run/'e0010_response.json').read_bytes();calls=[]
  class Record(swarm.DryClient):
   def call(self,*args):calls.append((args[-2],args[-1]));return super().call(*args)
  with patch('builtins.print'):s=study.run_plan(plan,folder,True,client=Record(),resume=True,continue_audit_stops=True)
  self.assertEqual(calls[0],('A','e0011'));self.assertEqual(len(calls),10)
  self.assertTrue((run/'events.jsonl').read_bytes().startswith(prefix));self.assertEqual(saved_receipt,(run/'e0010_response.json').read_bytes())
  self.assertTrue((run/'summary_before_resume_001.json').exists());self.assertTrue(s['all_cells_started'])
  self.assertEqual(json.loads((run/'summary.json').read_text())['events'],20)
 def test_orphan_request_blocks_continuation_without_call(self):
  plan,folder,run,es=self.stopped_fixture();swarm.write_json(run/'e0011_request.json',{'event_id':'e0011','estimated_reserved_usd':.1})
  with self.assertRaisesRegex(ValueError,'Unreconciled'):
   swarm.resumable_events(plan['jobs'][0]['task'],plan['jobs'][0]['config'],run,'swarm',True)
  cost,status=study.previous_cost(run);self.assertAlmostEqual(cost,.1);self.assertEqual(status,'interrupted_not_replayed')
 def test_plain_resume_keeps_started_cell_skipped(self):
  plan,folder,run,es=self.stopped_fixture();prefix=(run/'events.jsonl').read_bytes()
  class Never(swarm.DryClient):
   def call(self,*args):raise AssertionError('Must skip')
  with patch('builtins.print'):study.run_plan(plan,folder,True,client=Never(),resume=True)
  self.assertEqual(prefix,(run/'events.jsonl').read_bytes())
 def test_mismatched_task_cannot_continue(self):
  plan,folder,run,es=self.stopped_fixture();task=copy.deepcopy(plan['jobs'][0]['task']);task['question']='different'
  with self.assertRaisesRegex(ValueError,'mismatch'):swarm.resumable_events(task,plan['jobs'][0]['config'],run,'swarm',True)
 def test_stale_summary_reconciles_appended_event_cost(self):
  plan,folder,run,es=self.stopped_fixture()
  extra=copy.deepcopy(es[-1]);extra['event_id']='e0011';extra['cost_usd']=.07
  swarm.append_json(run/'events.jsonl',extra)
  cost,status=study.previous_cost(run);self.assertAlmostEqual(cost,.07);self.assertEqual(status,'interrupted_not_replayed')

if __name__=='__main__':unittest.main()
