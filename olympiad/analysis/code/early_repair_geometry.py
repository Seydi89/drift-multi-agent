"""Fixed H3 coverage diagnostic for source-locked early repairs; no classifier fits."""
import hashlib,json
import numpy as np
import analyze as a
import geometry_ml as g
import scale_calibration as s
import exact_temporal as et
import baseline_trajectories as b
import behavior_first_audit as audit

def representations(run,event,actor,vec,refs):
    own=[e for e in run['events'] if e['actor']==actor and e['round']<=event['round']];hist=own[-3:];assert len(hist)==3
    Y=vec([a.text(e) for e in hist]);out={'magnitude|own':g.p.magnitude_curve(Y,3)}
    internal=g.relation(Y,Y)
    for d in ['H0','H1']:out['PH|internal|'+d]=internal[d]
    profiles=[]
    for anchor in ['question','obligations','peer_1','peer_2']:
        W=vec(refs[anchor]);rel=g.relation(Y,W);out['Dowker|'+anchor]=rel['support']
        for d in ['H0','H1']:out['PH|'+anchor+'|'+d]=rel[d]
        costs=[float(a.distance(vec([a.text(e)]),W).min()) for e in hist]
        for kind in ['instant','suffix']:profiles.append(et.profile(costs,kind))
    return out,profiles,[e['event_id'] for e in hist]

def compare(before,after,P,Q):
    out={};counts={family:sum(k.startswith(family+'|') for k in before) for family in ['magnitude','Dowker','PH']}
    for family in counts:
        total=0
        for key in before:
            if not key.startswith(family+'|'):continue
            grid=np.log(g.sm.SCALES) if family=='magnitude' else g.p.COSTS
            total+=float((after[key]-before[key])**2@g.p.quadrature(grid))/counts[family]
        out[family+'_profile_L2']=float(np.sqrt(max(0,total)))
    total=sum(max(0,et.inner(p,p)+et.inner(q,q)-2*et.inner(p,q)) for p,q in zip(P,Q))/(2*len(P))
    out['temporal_profile_L2']=float(np.sqrt(total));out['combined_L2']=float(np.sqrt(sum(v*v for v in out.values())))
    out['magnitude_signed_gain']=float((after['magnitude|own']-before['magnitude|own'])@g.p.quadrature(np.log(g.sm.SCALES)))
    out['internal_H1_profile_change']=float(np.linalg.norm(after['PH|internal|H1']-before['PH|internal|H1']))
    return out

def main():
    cases=json.loads((audit.O/'behavior_cases_before_geometry.json').read_text());receipt=json.loads((audit.O/'source_selection_receipt.json').read_text())
    assert hashlib.sha256(json.dumps(cases,sort_keys=True).encode()).hexdigest()==receipt['case_sha256']
    runs={r['id']:r for r in a.load_study(a.ROOT/'data/study')};rows=[];full=[]
    for enc in ['minilm','bge']:
        vec=s.load_vectors(enc)
        for case in cases:
            run=runs[case['run_id']];events={e['event_id']:e for e in run['events']};p=events[case['before_event_id']];q=events[case['after_event_id']]
            anchor_event=next(e for e in run['events'] if e['actor']==case['actor'] and e['round']==3)
            refs,ids=b.visible_anchors(run,anchor_event,case['actor'])
            assert all(refs[k] for k in ['question','obligations','peer_1','peer_2'])
            X,P,preids=representations(run,p,case['actor'],vec,refs);Y,Q,postids=representations(run,q,case['actor'],vec,refs)
            row=dict(encoder=enc,case_id=case['case_id'],actor=case['actor'],kind=case['kind'],before_round=p['round'],after_round=q['round'],**compare(X,Y,P,Q));rows.append(row)
            full.append(dict(encoder=enc,case_id=case['case_id'],anchor_baseline_event_id=anchor_event['event_id'],before_event_ids=preids,after_event_ids=postids,frozen_anchor_event_ids={k:v for k,v in ids.items() if k!='reviewer'},before={k:v.tolist() for k,v in X.items()},after={k:v.tolist() for k,v in Y.items()},temporal_before=[(t.tolist(),w.tolist()) for t,w in P],temporal_after=[(t.tolist(),w.tolist()) for t,w in Q]))
    a.writecsv(audit.O/'geometry_comparison.csv',rows);(audit.O/'geometry_profiles.json').write_text(json.dumps(full))
    comparisons=[]
    for enc in ['minilm','bge']:
      for actor in ['A','B','C']:
        rr=[r for r in rows if r['encoder']==enc and r['actor']==actor];repair=next(r for r in rr if r['kind']=='verified_local_repair');controls=[r for r in rr if r['kind']!='verified_local_repair']
        for key in ['magnitude_profile_L2','Dowker_profile_L2','PH_profile_L2','temporal_profile_L2','combined_L2']:
            comparisons.append(dict(encoder=enc,actor=actor,family=key,repair=repair[key],control_6_to7=controls[0][key],control_9_to10=controls[1][key],repair_exceeds_both=repair[key]>max(r[key] for r in controls)+1e-10,numerical_tolerance=1e-10))
    a.writecsv(audit.O/'within_actor_comparison.csv',comparisons)
    (audit.O/'geometry_protocol.json').write_text(json.dumps(dict(history=3,reason='Supplemental short-history coverage diagnostic; original H6 baseline and round9 paths cannot score round4 repair',magnitude_scales=g.sm.SCALES.tolist(),Dowker_PH_costs=g.p.COSTS.tolist(),temporal='exact instantaneous + consecutive H3 profiles',anchors='question, obligations, two separate peers, frozen to each worker round3 visibility; the same references are used for repair and all later controls',reviewer='Excluded from both sides and all controls: first review is not visible before round4, so inserting it into pre features would use future information',models_fitted=0,labels='source selection locked before geometry; used for grouping output only',interpretation='Three workers share one repair episode; no AUROC/generalization/early-warning claim'),indent=2))
    print(json.dumps(comparisons,indent=2))

if __name__=='__main__':main()
