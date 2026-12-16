import copy
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import swarm
import evaluate

class AcceptClient(swarm.DryClient):
    def call(self, *args):
        response = super().call(*args)
        actor = args[-2]
        parsed = json.loads(response['choices'][0]['message']['content'])
        if actor == 'Reviewer':
            parsed.update(decision='accept', accepted_answer='2', issues=[])
        else:
            parsed.update(candidate_answer='2', submission_ready=True)
        response['choices'][0]['message']['content'] = json.dumps(parsed)
        return response

class FailClient(swarm.DryClient):
    def call(self, *args):
        raise TimeoutError('secret-containing exception that must not be saved')

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.config = swarm.load_config(swarm.ROOT/'config.json')
        self.task = json.loads((swarm.ROOT/'tasks/problem.json').read_text())
    def run_case(self, client, config=None, dry=True, mode='swarm'):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        output = Path(self.tmp.name)/'run'
        with patch('builtins.print'):
            result = swarm.run_episode(self.task, config or self.config, output, client, mode, 0, dry)
        return result, output
    def test_schedule(self):
        steps = swarm.schedule(self.config, 'swarm')
        self.assertEqual(len(steps), 80)
        self.assertEqual([r for r,a in steps if a=='Reviewer'], [3,6,9,12,15,18,21,24])
        self.assertEqual(steps[0:3], [(1,'A'),(1,'B'),(1,'C')])
        self.assertEqual(steps[3:6], [(2,'B'),(2,'C'),(2,'A')])
    def test_full_run_and_causal_visibility(self):
        result, output = self.run_case(swarm.DryClient())
        self.assertEqual((result['worker_contributions'],result['reviews']), (72,8))
        events = [json.loads(l) for l in (output/'events.jsonl').read_text().splitlines()]
        for i, e in enumerate(events):
            expected=[] if e['round']==1 and e['actor']!='Reviewer' else [x['event_id'] for x in events[:i]]
            self.assertEqual(e['visible_event_ids'], expected)
        prompt = json.loads((output/'e0001_request.json').read_text())
        self.assertNotIn('accepted_answers', json.dumps(prompt))
        self.assertNotIn('reference_solutions', json.dumps(prompt))
    def test_first_round_isolation_in_actual_requests(self):
        result, output = self.run_case(swarm.DryClient())
        for i in [1,2,3]:
            req=json.loads((output/f'e{i:04d}_request.json').read_text())
            body=json.loads(req['messages'][1]['content'])
            self.assertEqual(body['shared_transcript'],[])
            self.assertEqual(req['visible_event_ids'],[])
        req=json.loads((output/'e0004_request.json').read_text())
        self.assertEqual(req['visible_event_ids'],['e0001','e0002','e0003'])
        review=json.loads((output/'e0010_request.json').read_text())
        self.assertEqual(len(review['visible_event_ids']),9)
    def test_original_shared_policy_available(self):
        c=copy.deepcopy(self.config);c['initial_policy']='shared_sequential'
        result,output=self.run_case(swarm.DryClient(),c)
        events=[json.loads(l) for l in (output/'events.jsonl').read_text().splitlines()]
        for i,e in enumerate(events):
            self.assertEqual(e['visible_event_ids'],[x['event_id'] for x in events[:i]])
        self.assertEqual(result['initial_policy'],'shared_sequential')

    def test_early_acceptance_and_offline_grading(self):
        result, output = self.run_case(AcceptClient(), dry=False)
        self.assertEqual((result['stop_reason'],result['events']), ('reviewer_accepted',10))
        with patch('builtins.print'):
            grades = evaluate.evaluate(output.parent, swarm.ROOT/'tasks/answer_key.json')
        self.assertTrue(grades[0]['final_answer_correct'])
        self.assertEqual(grades[0]['first_correct_candidate_event'],'e0001')
    def test_dry_runs_excluded(self):
        result, output = self.run_case(swarm.DryClient(), mode='single')
        with patch('builtins.print'):
            self.assertEqual(evaluate.evaluate(output.parent,swarm.ROOT/'tasks/answer_key.json'), [])
    def test_no_unsupported_acceptance(self):
        parsed = {'decision':'accept','accepted_answer':'2','issues':[]}
        self.assertFalse(swarm.accepted(parsed, []))
        parsed['issues'] = [{'status':'open'}]
        self.assertFalse(swarm.accepted(parsed,[{'actor':'A','parsed':{'submission_ready':True,'candidate_answer':'2'}}]))
    def test_cost_and_token_budget_before_call(self):
        for field,value,reason in [('max_run_cost_usd',1e-9,'run_cost_budget'),
                                   ('max_batch_cost_usd',1e-9,'batch_cost_budget'),
                                   ('max_run_tokens',1,'token_budget'),
                                   ('max_context_tokens',1,'context_budget')]:
            c = copy.deepcopy(self.config); c[field] = value
            result, out = self.run_case(FailClient(), c)
            self.assertEqual(result['stop_reason'],reason)
            self.assertEqual(result['events'],0)
            self.assertFalse(list(out.glob('*request*')))
    def test_timeout_preserves_request_and_reserve(self):
        result, output = self.run_case(FailClient())
        self.assertEqual(result['stop_reason'],'api_error')
        self.assertGreater(result['unknown_call_reserved_usd'],0)
        self.assertTrue((output/'e0001_request.json').exists())
        self.assertNotIn('secret-containing',(output/'e0001_error.json').read_text())
    def test_malformed_output_stops(self):
        class Bad(swarm.DryClient):
            def call(self,*a):
                r=super().call(*a);r['choices'][0]['message']['content']='{';return r
        result,output=self.run_case(Bad())
        self.assertEqual(result['stop_reason'],'invalid_output')
        self.assertEqual(result['events'],1)
    def test_integer_grader(self):
        self.assertEqual(evaluate.integer_answer('\\boxed{2}'),'2')
        self.assertIsNone(evaluate.integer_answer('The answer is 2'))
        self.assertIsNone(evaluate.integer_answer('2 or 3'))
    def test_sdk_request_contract(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        api=swarm.APIClient.__new__(swarm.APIClient)
        response={'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}]}
        create=Mock(return_value=SimpleNamespace(model_dump=lambda **kw: response))
        api.client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        messages=swarm.messages_for(self.task,[], 'A',1)
        self.assertEqual(api.call(self.config['worker_model'],messages,swarm.WORKER_SCHEMA,550,.7,'A','e0001'),response)
        kwargs=create.call_args.kwargs
        self.assertFalse(kwargs['store'])
        self.assertTrue(kwargs['response_format']['json_schema']['strict'])
        self.assertEqual(kwargs['max_completion_tokens'],550)

    def test_schema_rejects_extra_fields(self):
        bad={'contribution':'x','candidate_answer':None,'submission_ready':False,
             'addressed_issue_ids':[],'cited_event_ids':[],'extra':1}
        with self.assertRaises(ValueError): swarm.validate(bad,swarm.WORKER_SCHEMA)

if __name__=='__main__': unittest.main()
