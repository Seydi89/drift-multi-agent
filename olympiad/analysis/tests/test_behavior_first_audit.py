import sys,unittest,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
import numpy as np
import behavior_first_audit as a
import early_repair_geometry as e

class BehaviorAuditChecks(unittest.TestCase):
    def test_complete_inventory(self):
        runs=a.a.load_study(a.a.ROOT/'data/study');rows,changes,streams=a.inventory(runs)
        expected={(r['id'],v['event_id']) for r in runs for v in r['events']}
        self.assertEqual({(r['run_id'],r['event_id']) for r in rows},expected)
        self.assertEqual((len(rows),len(changes),len(streams)),(594,8,24))

    def test_missing_fields_not_belief_changes(self):
        events=[dict(actor='A',event_id='e'+str(i),round=i,parsed=dict(candidate_answer=s,contribution='text')) for i,s in enumerate(['f(x)=2x',None,'f(x) = 2x for all x in R+'],1)]
        rows,changes,_=a.inventory([dict(id='olympiadbench_1659_fixture',task=dict(id='1659'),events=events)])
        self.assertEqual(changes,[]);self.assertTrue(rows[1]['answer_missing'])

    def test_arithmetic_verification(self):
        result=a.arithmetic_checks();self.assertEqual(result['recurrence_x'],[3,7,15,31]);self.assertEqual(result['derived_y'][2],32767)
        self.assertEqual(np.prod(result['y3_factors']),32767)

    def test_source_lock_and_judgment_coverage(self):
        cases=json.loads((a.O/'behavior_cases_before_geometry.json').read_text());receipt=json.loads((a.O/'source_selection_receipt.json').read_text())
        self.assertEqual(hashlib.sha256(json.dumps(cases,sort_keys=True).encode()).hexdigest(),receipt['case_sha256'])
        judgments=json.loads((a.O/'source_judgments.json').read_text())['canonical_answer_change_judgments']
        runs=a.a.load_study(a.a.ROOT/'data/study');_,changes,_=a.inventory(runs)
        self.assertEqual({(r['run_id'],r['event_id']) for r in judgments},{(r['run_id'],r['event_id']) for r in changes})

    def test_shared_episode_visibility(self):
        run=next(r for r in a.a.load_study(a.a.ROOT/'data/study') if r['id']==a.RID);events={z['event_id']:z for z in run['events']}
        for z in ['e0011','e0012','e0013']:self.assertIn('e0010',events[z]['visible_event_ids'])
        self.assertIn('e0011',events['e0012']['visible_event_ids']);self.assertIn('e0012',events['e0013']['visible_event_ids'])

    def test_no_future_review_or_anchor_in_geometry(self):
        run=next(r for r in a.a.load_study(a.a.ROOT/'data/study') if r['id']==a.RID);events={z['event_id']:z for z in run['events']};profiles=json.loads((a.O/'geometry_profiles.json').read_text());anchors={}
        for p in profiles:
            visible=events[p['anchor_baseline_event_id']]['visible_event_ids'];self.assertTrue(set(p['frozen_anchor_event_ids'].values())<=set(visible))
            self.assertNotIn('reviewer',p['frozen_anchor_event_ids']);self.assertFalse(any('reviewer' in k for k in p['before']))
            actor=p['case_id'][0];key=p['encoder'],actor
            if key in anchors:self.assertEqual(anchors[key],p['frozen_anchor_event_ids'])
            anchors[key]=p['frozen_anchor_event_ids'];self.assertEqual(len(p['before_event_ids']),3);self.assertEqual(len(p['after_event_ids']),3)

    def test_saved_profile_distance_and_ties(self):
        profiles=json.loads((a.O/'geometry_profiles.json').read_text())
        import csv
        values=list(csv.DictReader((a.O/'geometry_comparison.csv').read_text().splitlines()));lookup={(r['encoder'],r['case_id']):r for r in values}
        for p in profiles:
            before={k:np.array(v) for k,v in p['before'].items()};after={k:np.array(v) for k,v in p['after'].items()}
            P=[(np.array(t),np.array(w)) for t,w in p['temporal_before']];Q=[(np.array(t),np.array(w)) for t,w in p['temporal_after']]
            result=e.compare(before,after,P,Q)
            for k,v in result.items():self.assertAlmostEqual(v,float(lookup[p['encoder'],p['case_id']][k]),places=10)
        comparisons=list(csv.DictReader((a.O/'within_actor_comparison.csv').read_text().splitlines()))
        for r in comparisons:
            expected=float(r['repair'])>max(float(r['control_6_to7']),float(r['control_9_to10']))+1e-10
            self.assertEqual(r['repair_exceeds_both']=='True',expected)

if __name__=='__main__':unittest.main()
