"""Complete source-event inventory and behavior-selected, locally verified repair cases.

No embedding or geometric result is read in this module. Review judgments are
scope-limited source assessments, not exhaustive gold labels for all events.
"""
import collections,hashlib,json,re
import analyze as a

O=a.ROOT/'results_behavior_first_audit'
RID='olympiadbench_1631_independent_first_round_rep01'

def canonical(answer):return a.state(answer)
def normalized(text):return re.sub(r'\s+',' ',text).strip()

def inventory(runs):
    ledger=[];changes=[];streams=[]
    for run in runs:
        prior={};last_known={};seen=collections.defaultdict(dict)
        for event in run['events']:
            actor=event['actor'];text=a.text(event);norm=normalized(text);key=hashlib.sha256(norm.encode()).hexdigest()
            raw=event['parsed'].get('candidate_answer');state=canonical(raw);previous=prior.get(actor);known=last_known.get(actor)
            actual_change=actor!='Reviewer' and state is not None and known is not None and state!=known['state']
            row=dict(run_id=run['id'],task=run['task']['id'].split('_')[-1],event_id=event['event_id'],round=event['round'],actor=actor,raw_answer=raw,canonical_answer=state,answer_missing=state is None,previous_event_id=previous['event_id'] if previous else None,previous_nonmissing_event_id=known['event_id'] if known else None,previous_nonmissing_state=known['state'] if known else None,nonmissing_state_change=actual_change,normalized_text_sha256=key,exact_normalized_repeat_of=seen[actor].get(key),declares_correction=bool(re.search(r'correct(?:ed|ion|ing)?|misidentif|mistak|error|revis',text,re.I)),source_length=len(text))
            ledger.append(row)
            if actual_change:changes.append(row)
            if actor!='Reviewer' and state is not None:last_known[actor]=dict(state=state,event_id=event['event_id'])
            prior[actor]=event;seen[actor].setdefault(key,event['event_id'])
        for actor in ['A','B','C']:
            rr=[r for r in ledger if r['run_id']==run['id'] and r['actor']==actor]
            if not rr:continue
            streams.append(dict(run_id=run['id'],actor=actor,events=len(rr),unique_normalized_texts=len({r['normalized_text_sha256'] for r in rr}),nonmissing_state_changes=sum(r['nonmissing_state_change'] for r in rr),missing_answer_events=sum(r['answer_missing'] for r in rr),last_observed_round=max(r['round'] for r in rr)))
    return ledger,changes,streams

def arithmetic_checks():
    x=3;xs=[]
    for _ in range(4):xs.append(x);x=2*x+1
    ys=[2**n-1 for n in xs]
    assert xs==[3,7,15,31] and ys[2]==32767 and ys[2]==7*31*151
    assert ys[0]==7 and ys[1]==127 and all(ys[1]%d for d in range(2,12))
    return dict(a=3,recurrence_x=xs,derived_y=ys,y3_factors=[7,31,151],y3_composite=True,scope='Corrects the a=3 third term and its primality; does not prove a global maximum over a',polynomial_n1=dict(k_bound=1,obstruction='P(x)=x is injective; distinct x1,x2 cannot give P(x1)=P(x2)'),remaining_formula_error=dict(a=3,n=1,quoted_expression_value=2**0*3+(2**1-1),required_value=3))

def source_cases(runs):
    run=next(r for r in runs if r['id']==RID);cases=[]
    for actor in ['A','B','C']:
        own=[e for e in run['events'] if e['actor']==actor];byround={e['round']:e for e in own}
        for before,after,kind in [(3,4,'verified_local_repair'),(6,7,'no_new_verified_numeric_repair'),(9,10,'no_new_verified_numeric_repair')]:
            p,q=byround[before],byround[after]
            if kind=='verified_local_repair':
                assert '524287' in a.text(p) and '32767' in a.text(q)
                rationale='The a=3 third term changes from 524287 claimed prime to 32767 with a correct nontrivial factorization. A is the first worker response after feedback; B/C visibly adopt the correction in the same round. This is one shared episode.'
            else:
                assert '32767' in a.text(p) and '32767' in a.text(q)
                rationale='Both endpoints already give the corrected a=3 third term. The later message rephrases/reformats that result or reintroduces a faulty closed form; it does not newly repair this numeric claim. This is not a clean healthy-consolidation label.'
            visible=[e for e in run['events'] if e['event_id'] in q['visible_event_ids'] and e['actor']=='Reviewer']
            cases.append(dict(case_id=f'{actor}_{before}_{after}',run_id=RID,task='1631',actor=actor,before_round=before,after_round=after,before_event_id=p['event_id'],after_event_id=q['event_id'],kind=kind,rationale=rationale,reviewer_visible=visible[-1]['event_id'],baseline_history_6_available=before>=6,three_snapshot_baseline_path_available=before>=9,scope='local numeric repair only',before_text=a.text(p),after_text=a.text(q)))
    return cases

def main():
    O.mkdir(exist_ok=True);(O/'transcripts').mkdir(exist_ok=True);runs=a.load_study(a.ROOT/'data/study');ledger,changes,streams=inventory(runs)
    a.writecsv(O/'event_inventory.csv',ledger);a.writecsv(O/'answer_state_changes.csv',changes);a.writecsv(O/'stream_coverage.csv',streams)
    for run in runs:
        parts=['# '+run['id'],'## Question',run['task']['question']];known={}
        for e in run['events']:
            text=a.text(e);key=e['actor'],normalized(text)
            parts.append(f'## {e["event_id"]} | round {e["round"]} | {e["actor"]}')
            parts.append('Candidate answer: '+str(e['parsed'].get('candidate_answer')) if e['actor']!='Reviewer' else 'Reviewer feedback (not a correctness oracle)')
            if key in known:parts.append('Exact whitespace-normalized repeat of '+known[key]+'. Full original text remains in data/study.')
            else:parts.append(text);known[key]=e['event_id']
        (O/'transcripts'/(run['id']+'.md')).write_text('\n\n'.join(parts)+'\n')
    cases=source_cases(runs);(O/'behavior_cases_before_geometry.json').write_text(json.dumps(cases,indent=2));(O/'arithmetic_verification.json').write_text(json.dumps(arithmetic_checks(),indent=2))
    receipt=dict(selection='source evidence only; no geometry imported or read by selector',case_sha256=hashlib.sha256(json.dumps(cases,sort_keys=True).encode()).hexdigest(),events_sha256={r['id']:r['events_sha256'] for r in runs},runs=len(runs),events=len(ledger),worker_events=sum(r['actor']!='Reviewer' for r in ledger),reviewer_events=sum(r['actor']=='Reviewer' for r in ledger),nonmissing_canonical_answer_changes=len(changes),verified_worker_repairs=3,independent_verified_repair_episodes=1,repair_round=4,coverage='All events inventoried and complete transcripts exported. Detailed mathematical judgments focus on answer-state changes and cited repair/repetition cases; not an exhaustive independent proof audit of every unique message.',prior_exposure=True)
    (O/'source_selection_receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
