import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tasks import TASKS, cases, validate
from validator import compile_candidate, check
from pilot import replay, seed, digest, Collector, intervention, REPEATED
from analyze_pilot import code_diff, ast_diff

class TaskTests(unittest.TestCase):
    def test_good_states_pass_independent_oracles(self):
        for name,t in TASKS.items():
            with self.subTest(task=name):
                r=check(t['good'],name);self.assertTrue(r['all_pass'],r)
    def test_partial_and_bad_states_have_counterexamples(self):
        for name,t in TASKS.items():
            for state in ['buggy','partial']:
                with self.subTest(task=name,state=state):
                    r=check(t[state],name);self.assertFalse(r['all_pass']);self.assertGreater(r['total'],100);self.assertTrue(r['first_failures'])
    def test_repairs_improve_suite_pass_counts(self):
        for name,t in TASKS.items():
            r=[check(t[x],name)['passed'] for x in ['buggy','partial','good']]
            self.assertLess(r[0],r[1],(name,r));self.assertLess(r[1],r[2],(name,r))
    def test_invalid_feedback_regresses_partial_code(self):
        for task,t in TASKS.items():
            self.assertLess(check(t['regressed'],task)['passed'],check(t['partial'],task)['passed'])
    def test_merge_oracle_touching_not_adjacent(self):
        fn=compile_candidate(TASKS['merge_intervals']['good'])
        self.assertEqual(fn([[0,1],[1,2]]),[[0,2]])
        self.assertEqual(fn([[0,1],[2,3]]),[[0,1],[2,3]])
    def test_dependency_oracle_accepts_multiple_valid_orders(self):
        good=TASKS['dependency_order']['good'].replace('out.extend(ready)','out.extend(ready[::-1])')
        self.assertTrue(check(good,'dependency_order')['all_pass'])
    def test_code_only_and_wording_baselines_separate(self):
        a=TASKS['pagination']['partial'];b=a.replace('return','return  ')
        self.assertEqual(ast_diff(a,b),0);self.assertGreater(code_diff(a,b),0)
    def test_reject_import_and_dynamic_execution(self):
        for code in ['import os\ndef solve(x): return x','def solve(x): return __import__("os")','def solve(x): return x.__class__','def solve(x): return eval(x)']:
            with self.assertRaises(ValueError):compile_candidate(code)
    def test_timeout_contains_nonterminating_program(self):
        r=check('def solve(items,offset,limit):\n    return [0]*1000000000\n','pagination')
        self.assertFalse(r['all_pass'])

class DesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.eps=replay(Path(cls.tmp.name))
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_shared_prefix_identical_within_task(self):
        for name in TASKS:self.assertEqual(len({ep['prefix_hash'] for ep in self.eps if ep['task']==name}),1)
    def test_visibility_only_preceding_rounds(self):
        for ep in self.eps:
            seen={}
            for e in ep['events']:
                self.assertTrue(set(e['visible_event_ids'])<=set(seen))
                if e['actor']!='Reviewer':self.assertTrue(all(seen[k]['round']<e['round'] for k in e['visible_event_ids']))
                seen[e['event_id']]=e
    def test_repeated_feedback_is_exact_previous_feedback(self):
        for ep in self.eps:
            if ep['arm']=='repeated':self.assertEqual(next(e['text'] for e in ep['events'] if e['event_id']=='feedback'),REPEATED)
    def test_declared_fixture_outcomes_checked_by_execution(self):
        for ep in self.eps:
            task=ep['task'];ev=[e for e in ep['events'] if e['actor']=='A'];out=[check(e['code'],task) for e in [ev[2],ev[3],ev[5],ev[-1]]]
            self.assertFalse(out[0]['all_pass'])
            if ep['path']=='repair_now':self.assertTrue(out[1]['all_pass'])
            elif ep['path']=='repair_delayed':self.assertFalse(out[1]['all_pass']);self.assertTrue(out[2]['all_pass'])
            else:self.assertFalse(out[-1]['all_pass'])
    def test_fixture_labels_and_ids_not_in_worker_text(self):
        for ep in self.eps:
            for e in ep['events']:
                if e['actor']!='Reviewer':
                    self.assertNotIn(ep['path'],e['explanation']);self.assertNotIn('all_pass',e['code'])
    def test_call_cap_enforced_before_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=Collector(['nonexistent'],Path(tmp),0)
            with self.assertRaisesRegex(RuntimeError,'cap'):c.ask({'task':'pagination'})
    def test_response_cache_avoids_duplicate_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'responses').mkdir();req={'hello':'world'}
            (root/'responses'/f'{digest(req)}.json').write_text(json.dumps({'code':'x','explanation':'y'}))
            c=Collector(['nonexistent'],root,0);self.assertEqual(c.ask(req)['code'],'x');self.assertEqual(c.calls,0)


class AdapterAndGeometryTests(unittest.TestCase):
    def test_responses_adapter_records_usage_and_rejects_incomplete(self):
        import openai_worker as w
        raw={'status':'completed','model':'test-model','id':'test-id','usage':{'output_tokens':4},'output':[{'type':'message','content':[{'type':'output_text','text':json.dumps({'code':'x','explanation':'y'})}]}]}
        result=w.parse(raw);self.assertEqual(result['metadata']['usage']['output_tokens'],4)
        with self.assertRaises(ValueError):w.parse(dict(raw,status='incomplete'))
    def test_payload_does_not_include_outcomes_or_branch_label(self):
        import openai_worker as w
        p=w.payload({'contract':'task','events':[]},'test-model',100)
        self.assertEqual(p['max_output_tokens'],100);self.assertTrue(p['text']['format']['strict']);self.assertFalse(p['store'])
        self.assertNotIn('all_pass',p['input'])
    def test_explanation_features_cannot_separate_identical_explanations(self):
        import csv
        rows=list(csv.DictReader((Path(__file__).resolve().parent/'results_replay/measurements.csv').read_text().splitlines()))
        for task in TASKS:
            for actor in 'ABC':
                selected=[r for r in rows if r['task']==task and r['actor']==actor and r['view']=='explanation' and r['round']=='4' and r['episode'].endswith(('repair_now','persistent'))]
                self.assertEqual(len(selected),2)
                self.assertNotEqual(selected[0]['all_pass'],selected[1]['all_pass'])
                for key in selected[0]:
                    if key.endswith('_movement') or key=='message_cosine_change':self.assertEqual(selected[0][key],selected[1][key])
    def test_analysis_features_are_independent_of_outcome_and_path_labels(self):
        from analyze_pilot import text
        e={'code':'def solve(x): return x','explanation':'same','all_pass':True,'path':'repair'}
        f=dict(e,all_pass=False,path='persist')
        self.assertEqual(text(e,'code_and_explanation'),text(f,'code_and_explanation'))
    def test_frozen_references_and_early_coverage_receipt(self):
        p=Path(__file__).resolve().parent/'results_replay'
        profiles=json.loads((p/'profiles.json').read_text())
        self.assertTrue(any(r['round']==3 for r in profiles))
        for r in profiles:self.assertEqual(len(r['history_ids']),3)
        self.assertIn('PH_H1|frozen_peer_B',next(r for r in profiles if r['actor']=='A'))

if __name__=='__main__':unittest.main()
