"""Per-worker, reviewer-aligned profile trajectories; retrospective, not causal."""
import collections,csv,hashlib,json,time
import numpy as np
from sklearn.metrics import adjusted_rand_score
import scale_calibration as s

R=s.R;O=R/'results_reviewer_events';OFFSETS=(-2,-1,0,1,2,3)

def case_inventory(runs,history=6):
    cases=[];audit=[]
    for run in runs:
        events=run['events'];positions={e['event_id']:i for i,e in enumerate(events)}
        reviews=[e for e in events if e['actor']=='Reviewer']
        own={actor:[e for e in events if e['actor']==actor] for actor in s.k.g.ACTORS}
        for j,review in enumerate(reviews):
            rp=positions[review['event_id']]
            nextp=positions[reviews[j+1]['event_id']] if j+1<len(reviews) else len(events)
            for actor in s.k.g.ACTORS:
                before=[e for e in own[actor] if positions[e['event_id']]<rp]
                after=[e for e in own[actor] if rp<positions[e['event_id']]<nextp]
                reasons=[]
                if len(before)<history+2:reasons.append('left_censored_fixed_history')
                if len(after)<3:reasons.append('right_censored_post3')
                if any(review['event_id'] not in e['visible_event_ids'] for e in after[:3]):reasons.append('review_not_visible')
                row=dict(case_id=run['id']+'|'+review['event_id']+'|'+actor,run_id=run['id'],
                         task=run['task']['id'].split('_')[-1],actor=actor,review_event_id=review['event_id'],
                         review_round=review['round'],history=history,eligible=not reasons,
                         reason=';'.join(reasons),available_pre=len(before),available_post=len(after))
                audit.append(row)
                if reasons:continue
                chosen=before[-3:]+after[:3]
                # Freeze to information already available at the earliest pre-review sample.
                # Selecting peers at offset 0 would leak newer peers into offsets -2 and -1.
                visible=[events[positions[v]] for v in chosen[0]['visible_event_ids']]
                frozen_peers=[]
                for who in s.k.g.ACTORS:
                    vv=[e for e in visible if e['actor']==who]
                    if who!=actor and vv:frozen_peers.append(vv[-1])
                cases.append(dict(meta=row,run=run,review=review,previous_review=reviews[j-1] if j else None,
                    reviewer_history=reviews[max(0,j-2):j+1],events=chosen,
                    histories=[[e for e in own[actor] if positions[e['event_id']]<=positions[current['event_id']]][-history:] for current in chosen],
                    frozen_peers=frozen_peers,positions=positions))
    return cases,audit

class EventGeometry:
    def __init__(self,vec,factor=1.):
        self.vec=vec;self.factor=factor;self.relations={};self.magnitudes={}
    def costs(self,ts,ws):
        return self.factor*np.clip(1-self.vec(ts)@self.vec(ws).T,0,2)
    def magnitude(self,ts):
        key=tuple(ts)
        if key not in self.magnitudes:
            self.magnitudes[key]=s.k.g.p.magnitude_curve(np.sqrt(self.factor)*self.vec(ts),len(ts))
        return self.magnitudes[key]
    def relation(self,ts,ws):
        key=tuple(ts),tuple(ws)
        if key not in self.relations:
            if not ws:
                self.relations[key]=dict(support=np.full(41,np.nan),H0=np.full(41,np.nan),H1=np.full(41,np.nan))
            else:
                C=self.costs(ts,ws);D=s.k.g.sm.persistence(s.k.g.sm.filtration(list(range(len(ts))),C))
                finite={'0':[b for b in D['0'] if b[1] is not None],'1':D['1']}
                self.relations[key]=dict(support=np.array([(C.min(1)<=t).mean() for t in s.k.g.p.COSTS]),
                    H0=s.k.g.p.betti_curve(finite,0)/max(1,len(ts)-1),
                    H1=s.k.g.p.betti_curve(D,1)/max(1,(len(ts)-1)*(len(ts)-2)/2))
        return self.relations[key]
    def latest_cost(self,text,ws):
        return float(self.costs([text],ws).min()) if ws else np.nan

def trajectories(cases,vec,factor):
    engine=EventGeometry(vec,factor);curves={};diagnostics=[];reviewer_rows=[]
    for case in cases:
        meta=case['meta'];run=case['run'];review=case['review'];question=s.k.g.a.units(run['task']['question'])
        obligations=s.k.g.a.OBLIGATIONS[meta['task']];feedback=s.k.g.a.review_segments(review)
        prior=s.k.g.a.review_segments(case['previous_review']) if case['previous_review'] else []
        frozen=[s.k.g.a.text(e) for e in case['frozen_peers']];event_map={e['event_id']:e for e in run['events']}
        records=[];review_streak=np.zeros(41);peer_streak=np.zeros(41)
        for offset,event,history in zip(OFFSETS,case['events'],case['histories']):
            ts=[s.k.g.a.text(e) for e in history];current=s.k.g.a.text(event)
            z={'magnitude|own':engine.magnitude(ts)}
            internal=engine.relation(ts,ts)
            for dim in ['H0','H1']:z['PH|internal|'+dim]=internal[dim]
            anchors=[('question',question),('obligations',obligations),('frozen_peers',frozen)]
            for name,ws in anchors:
                rr=engine.relation(ts,ws);z['Dowker|'+name]=rr['support']
                for dim in ['H0','H1']:z['PH|'+name+'|'+dim]=rr[dim]
            pc=engine.latest_cost(current,frozen);peer_streak=np.where(pc<=s.k.g.p.COSTS,peer_streak+1,0)
            z['temporal|frozen_peer_streak']=peer_streak/len(OFFSETS)
            if offset>0:
                assert review['event_id'] in event['visible_event_ids']
                rr=engine.relation(ts,feedback);z['Dowker|reviewer']=rr['support']
                for dim in ['H0','H1']:z['PH|reviewer|'+dim]=rr[dim]
                rc=engine.latest_cost(current,feedback);review_streak=np.where(rc<=s.k.g.p.COSTS,review_streak+1,0)
                z['temporal|reviewer_streak']=review_streak/3
            else:
                # The current review did not exist yet. Never embed it into pre-review features.
                rc=np.nan
            visible=[event_map[v] for v in event['visible_event_ids']]
            live=[]
            for who in s.k.g.ACTORS:
                vv=[e for e in visible if e['actor']==who]
                if who!=meta['actor'] and vv:live.append(s.k.g.a.text(vv[-1]))
            diagnostics.append(dict(**meta,offset=offset,event_id=event['event_id'],
                history_event_ids=[e['event_id'] for e in history],
                question_latest_cost=engine.latest_cost(current,question),reviewer_latest_cost=rc,
                previous_reviewer_latest_cost=engine.latest_cost(current,prior),
                frozen_peer_latest_cost=pc,live_peer_latest_cost=engine.latest_cost(current,live)))
            records.append(z)
        curves[meta['case_id']]=records
        # Reviewer-only geometry is recorded separately, never pooled into worker inputs.
        if len(case['reviewer_history'])==3 and meta['actor']=='A':
            ts=[s.k.g.a.text(e) for e in case['reviewer_history']]
            reviewer_rows.append(dict(run_id=run['id'],review_event_id=review['event_id'],
                review_round=review['round'],magnitude_profile=engine.magnitude(ts).tolist(),
                **{dim:engine.relation(ts,ts)[dim].tolist() for dim in ['H0','H1']}))
    return curves,diagnostics,reviewer_rows

def features(cases,curves,view='shape',shuffle_seed=None):
    keys=sorted({key for records in curves.values() for record in records for key in record})
    counts=collections.Counter(key.split('|')[0] for key in keys);weights=[];names=[];arrays=[]
    rng=np.random.default_rng(shuffle_seed)
    for case in cases:
        records=curves[case['meta']['case_id']];values=[]
        post_order=rng.permutation([3,4,5]) if shuffle_seed is not None else None
        for key in keys:
            ix=[i for i,z in enumerate(records) if key in z]
            Z=np.array([records[i][key] for i in ix]);baseline=ix.index(2) if 2 in ix else 0
            if view=='shape':Z=Z-Z[baseline]
            elif view!='levels':raise ValueError(view)
            if shuffle_seed is not None:
                # Independently reorder post-review samples within each case, preserving values.
                post=[j for j,i in enumerate(ix) if OFFSETS[i]>0]
                if len(post)>1:Z[post]=Z[[ix.index(i) for i in post_order]]
            values.extend(Z.ravel())
        arrays.append(values)
    for key in keys:
        ix=[i for i,z in enumerate(next(iter(curves.values()))) if key in z]
        grid=np.log(s.k.g.sm.SCALES) if key.startswith('magnitude|') else s.k.g.p.COSTS
        w=np.sqrt(s.k.g.p.quadrature(grid)/(counts[key.split('|')[0]]*len(ix)))
        for i in ix:
            names.extend(f'{key}|offset{OFFSETS[i]}|{j}' for j in range(len(w)));weights.extend(w)
    rows=[dict(case_id=c['meta']['case_id'],run_id=c['meta']['run_id'],task=c['meta']['task'],actor=c['meta']['actor'],review_event_id=c['meta']['review_event_id']) for c in cases]
    return rows,np.asarray(arrays),names,np.asarray(weights)

def rate_summaries(cases,curves,diagnostics,encoder,setting):
    rows=[];indexed={(r['case_id'],r['offset']):r for r in diagnostics}
    mw=s.k.g.p.quadrature(np.log(s.k.g.sm.SCALES))
    for case in cases:
        cid=case['meta']['case_id'];p=np.array([z['magnitude|own'] for z in curves[cid]])
        # Match two adjacent transitions on each side. Comparing net displacement
        # over two steps with net displacement over three can mechanically lower
        # the latter for stationary random-walk-like motion, even after division.
        step=np.sqrt(np.sum(mw[None,:]*np.diff(p,axis=0)**2,axis=1))
        pre=float(step[:2].mean());post=float(step[2:4].mean())
        q0=indexed[cid,0]['question_latest_cost'];q3=indexed[cid,3]['question_latest_cost']
        rv1=indexed[cid,1]['reviewer_latest_cost'];rv3=indexed[cid,3]['reviewer_latest_cost']
        rows.append(dict(**case['meta'],encoder=encoder,setting=setting,pre_magnitude_rate=float(pre),
            post_magnitude_rate=float(post),post_minus_pre_rate=float(post-pre),
            post_all3_magnitude_rate=float(step[2:].mean()),post_last_step_magnitude_rate=float(step[-1]),
            question_cost_change=float(q3-q0),reviewer_cost_change_post1_to_post3=float(rv3-rv1)))
    return rows

def save_curves(tag,cases,curves):
    (O/f'{tag}_curves.json').write_text(json.dumps([
        dict(**case['meta'],profiles=[dict(offset=o,**{key:value.tolist() for key,value in z.items()})
             for o,z in zip(OFFSETS,curves[case['meta']['case_id']])]) for case in cases]))

def main():
    O.mkdir(exist_ok=True);runs=s.k.g.a.load_study(R/'data/study');reference=s.load_vectors('minilm')
    cases,audit=case_inventory(runs,6);cases12,audit12=case_inventory(runs,12)
    (O/'alignment_audit.json').write_text(json.dumps(audit+audit12,indent=2))
    summary=[];assignments=[];fold_assignments=[];controls=[];rates=[];diagnostic_rows=[];source_packets=[];labels={};receipts=[];start=time.time()
    for encoder in s.ENCODERS:
        vec=s.load_vectors(encoder)
        for setting in ['raw','q90']:
            receipt=dict(factor=1.) if setting=='raw' else s.fit_scale(runs,reference,vec,.9)
            receipts.append(dict(encoder=encoder,setting=setting,fold='full_descriptive',**receipt));f=receipt['factor']
            curves,diag,reviewers=trajectories(cases,vec,f);save_curves(encoder+'_'+setting,cases,curves)
            diagnostic_rows.extend(dict(encoder=encoder,setting=setting,**r) for r in diag)
            (O/f'{encoder}_{setting}_reviewer_own.json').write_text(json.dumps(reviewers,indent=2))
            rates+=rate_summaries(cases,curves,diag,encoder,setting)
            for view in ['shape','levels']:
                rows,X,names,w=features(cases,curves,view);fit=s.k.g.GeometryModel().fit(X,w,rows);L=fit.predict(X)
                labels[encoder,setting,view]=L
                summary.append(dict(encoder=encoder,setting=setting,view=view,cases=len(rows),
                    sizes=np.bincount(L,minlength=3).tolist(),ARI_minilm_raw=float(adjusted_rand_score(labels['minilm','raw',view],L))))
                assignments.extend(dict(**r,encoder=encoder,setting=setting,view=view,cluster=int(l)+1) for r,l in zip(rows,L))
                s.save_model(O/f'{encoder}_{setting}_{view}_model.npz',fit,w)
                (O/f'{encoder}_{setting}_{view}_feature_names.json').write_text(json.dumps(names))
                if view=='shape':
                    for seed in [17,173,2026]:
                        rr,Y,nn,ww=features(cases,curves,view,seed);P=s.k.g.GeometryModel().fit(Y,ww,rr).predict(Y)
                        controls.append(dict(encoder=encoder,setting=setting,control='independent_post_order_shuffle',seed=seed,ARI=float(adjusted_rand_score(L,P))))
                    if setting=='q90':
                        T=fit.transform(X)[1];centers=fit.cluster.cluster_centers_
                        for group in range(3):
                            ii=np.flatnonzero(L==group)
                            chosen=int(ii[np.argmin(np.sum((T[ii]-centers[group])**2,axis=1))]);case=cases[chosen]
                            source_packets.append(dict(packet_id=f'{encoder}_{group+1}',cluster=group+1,**case['meta'],
                                question=case['run']['task']['question'],review=case['review'],
                                events=[dict(offset=o,event=e) for o,e in zip(OFFSETS,case['events'])],
                                frozen_peer_event_ids=[e['event_id'] for e in case['frozen_peers']],
                                events_sha256=case['run']['events_sha256']))
            # Matched-case history sensitivity; point counts intentionally differ (6 vs 12).
            curves12,_,_=trajectories(cases12,vec,f)
            common={case['meta']['case_id'] for case in cases12};matched=[case for case in cases if case['meta']['case_id'] in common]
            rr,X,nn,w=features(matched,curves,'shape');P=s.k.g.GeometryModel().fit(X,w,rr).predict(X)
            rr,Y,nn,ww=features(cases12,curves12,'shape');Q=s.k.g.GeometryModel().fit(Y,ww,rr).predict(Y)
            controls.append(dict(encoder=encoder,setting=setting,control='matched_history6_vs12',cases=len(rr),ARI=float(adjusted_rand_score(P,Q))))
            print('review trajectories',encoder,setting,'cases',len(cases),'elapsed',round(time.time()-start,1),flush=True)
        # Q90 scale and PCA are both fitted without the held question.
        for task in sorted({r['task']['id'].split('_')[-1] for r in runs}):
            train_runs=[r for r in runs if r['task']['id'].split('_')[-1]!=task]
            receipt=s.fit_scale(train_runs,reference,vec,.9);receipts.append(dict(encoder=encoder,setting='q90',fold='held_'+task,**receipt))
            curves,_,_=trajectories(cases,vec,receipt['factor']);rows,X,nn,w=features(cases,curves,'shape')
            mask=np.array([r['task']!=task for r in rows]);fit=s.k.g.GeometryModel().fit(X[mask],w,[r for r,b in zip(rows,mask) if b]);P=fit.predict(X)
            ref=labels[encoder,'q90','shape'];ref_groups=len(set(ref[~mask]));pred_groups=len(set(P[~mask]))
            controls.append(dict(encoder=encoder,setting='q90',control='held_'+task,
                ARI=float(adjusted_rand_score(ref,P)),
                ARI_held=float(adjusted_rand_score(ref[~mask],P[~mask])) if min(ref_groups,pred_groups)>1 else None,
                ARI_held_raw=float(adjusted_rand_score(ref[~mask],P[~mask])),
                held_reference_groups=ref_groups,held_predicted_groups=pred_groups))
            fold_assignments.extend(dict(**row,encoder=encoder,held_task=task,is_held=not bool(b),
                reference_cluster=int(a)+1,predicted_cluster=int(p)+1) for row,b,a,p in zip(rows,mask,ref,P))
            s.save_model(O/f'{encoder}_q90_held_{task}_model.npz',fit,w)
    (O/'summary.json').write_text(json.dumps(summary,indent=2));(O/'calibration_receipts.json').write_text(json.dumps(receipts,indent=2))
    s.k.g.a.writecsv(O/'assignments.csv',assignments);s.k.g.a.writecsv(O/'controls.csv',controls)
    s.k.g.a.writecsv(O/'fold_assignments.csv',fold_assignments)
    s.k.g.a.writecsv(O/'rates.csv',rates);(O/'diagnostics.json').write_text(json.dumps(diagnostic_rows))
    (O/'source_packets.json').write_text(json.dumps(source_packets,indent=2))
    report(summary,controls,rates,audit)

def report(summary,controls,rates,audit):
    eligible=[a for a in audit if a['eligible']];events={(a['run_id'],a['review_event_id']) for a in eligible}
    lines=['# Reviewer-aligned worker trajectories','',
        f'{len(audit)} reviewer–worker opportunities; {len(eligible)} complete fixed-history-6 cases at {len(events)} review events. Three pre-review worker messages and the next three messages before the next review are aligned separately for each worker. Missing prefixes/follow-up or invisible feedback are audited, not filled in.',
        '', 'Each point-cloud uses the same six own messages; history-12 is a matched-case sensitivity control. Magnitude profiles, own Dowker PH, question/obligation/frozen-peer relations, and within-episode temporal support are retained. The primary shape view baseline-centers the pre/post trajectories; levels are a control. Workers are cases, not pooled into one cloud. Reviewer-only geometry is saved separately.',
        '', 'The new review is never used in pre-review features. Its post-review profiles are centered on the first response. Peer witnesses are frozen to messages visible to that worker at its earliest pre-review sample, avoiding future peers in the pre-period. Live-peer and prior-review distances are separate diagnostics, not classifier inputs. Whole-question controls refit both scale and PCA/k-means without the held question.',
        '', 'This remains a retrospective observational comparison. Reviews are periodic, not randomized; there is no clean three-round no-review interval in these runs. Before/after differences cannot establish that feedback caused a correction, and reviewer feedback has not been exhaustively adjudicated. Cases from the same run and nearby reviews are dependent.',
        '', '| Encoder | Scale | View | Group sizes | ARI with MiniLM raw |','|---|---|---|---|---:|']
    for r in summary:lines.append(f"| {r['encoder']} | {r['setting']} | {r['view']} | {r['sizes']} | {r['ARI_minilm_raw']:.3f} |")
    lines+=['','## Magnitude-profile movement, per worker turn','','Primary rates average adjacent profile movement over two matched worker steps before and after feedback. The third post-review step is retained separately in rates.csv. These are not net displacement divided by unequal durations, and they are not mathematical progress scores.','', '| Encoder | Scale | Median pre rate | Median post rate |','|---|---|---:|---:|']
    for encoder in s.ENCODERS:
        for setting in ['raw','q90']:
            rr=[r for r in rates if r['encoder']==encoder and r['setting']==setting]
            lines.append(f"| {encoder} | {setting} | {np.median([r['pre_magnitude_rate'] for r in rr]):.5f} | {np.median([r['post_magnitude_rate'] for r in rr]):.5f} |")
    lines+=['','History and independently shuffled post-order controls are in controls.csv. Held-question scores with fewer than two groups in either held partition are flagged as undefined; raw ARI, group counts, fold assignments and models are retained. Shuffling tests order sensitivity, not behavioral validity. Source packets are geometry-selected representatives, not labels used in fitting. No NN, paid call or new swarm collection was used.']
    (R/'REVIEWER_EVENT_RESULTS.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()
