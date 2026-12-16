"""Within-worker change trajectories on cached real-run encodings. No labels in fit."""
import collections,csv,hashlib,json
import numpy as np
from sklearn.metrics import adjusted_rand_score,adjusted_mutual_info_score
import analyze as a
import geometry_ml as g
import scale_calibration as s
import exact_temporal as et
from controlled_feedback import fast_gram

O=a.ROOT/'results_baseline_trajectories'
ANCHORS=('question','obligations','peer_1','peer_2','reviewer')

def visible_anchors(run,event,actor):
    seen={e['event_id']:e for e in run['events']};visible=[seen[x] for x in event['visible_event_ids']]
    out={'question':a.units(run['task']['question']),'obligations':a.OBLIGATIONS[run['task']['id'].split('_')[-1]]}
    ids={}
    for j,peer in enumerate(v for v in g.ACTORS if v!=actor):
        es=[e for e in visible if e['actor']==peer];key='peer_'+str(j+1)
        out[key]=a.units(a.text(es[-1])) if es else [];ids[key]=es[-1]['event_id'] if es else None
    reviews=[e for e in visible if e['actor']=='Reviewer']
    out['reviewer']=a.review_segments(reviews[-1]) if reviews else [];ids['reviewer']=reviews[-1]['event_id'] if reviews else None
    return out,ids

def build_states(runs,vec,history=6,anchors='frozen',baseline_round=None):
    records=[];receipts=[]
    for run in runs:
      for actor in g.ACTORS:
        own=[e for e in run['events'] if e['actor']==actor]
        if len(own)<history:continue
        baseline_index=max(history,baseline_round or history)-1
        if len(own)<=baseline_index:continue
        baseline=own[baseline_index];frozen,frozen_ids=visible_anchors(run,baseline,actor)
        assert all(frozen[k] for k in ANCHORS),'Missing initial anchor; no fallback permitted'
        states={};costs={k:[] for k in ANCHORS};ids_by_round={}
        for i,event in enumerate(own):
            if anchors=='live' and i>=baseline_index:refs,ids=visible_anchors(run,event,actor)
            else:refs,ids=frozen,frozen_ids
            # Baseline references may be retrospective for pre-baseline cost history;
            # nothing is emitted before the baseline has been observed.
            for key in ANCHORS:costs[key].append(float(a.distance(vec([a.text(event)]),vec(refs[key])).min()))
            if i<baseline_index:continue
            texts=[a.text(e) for e in own[i-history+1:i+1]];Y=vec(texts)
            values={'magnitude|own':g.p.magnitude_curve(Y,history)}
            internal=g.relation(Y,Y)
            for dim in ['H0','H1']:values['PH|internal|'+dim]=internal[dim]
            for key in ANCHORS:
                rel=g.relation(Y,vec(refs[key]));values['Dowker|'+key]=rel['support']
                for dim in ['H0','H1']:values['PH|'+key+'|'+dim]=rel[dim]
            states[event['round']]=values;ids_by_round[event['round']]=dict(event_id=event['event_id'],history_event_ids=[e['event_id'] for e in own[i-history+1:i+1]],anchor_event_ids=ids)
        records.append(dict(run_id=run['id'],task=run['task']['id'].split('_')[-1],actor=actor,baseline_round=baseline['round'],states=states,costs=costs,events=own))
        receipts.append(dict(run_id=run['id'],actor=actor,history=history,anchor_policy=anchors,baseline_event_id=baseline['event_id'],baseline_round=baseline['round'],frozen_anchor_event_ids=frozen_ids,rounds=ids_by_round))
    return records,receipts

def values_for_path(values,baseline,previous,variant):
    if variant=='absolute_path':return values
    if variant=='baseline_path':return values-baseline
    if variant=='baseline_instant':return (values[-1]-baseline)[None,:]
    if variant=='step_path':return values-previous
    raise ValueError(variant)

def temporal_path(pp,baseline,previous,variant):
    if variant=='absolute_path':return pp
    if variant=='baseline_path':return [et.add([p,baseline],[1,-1]) for p in pp]
    if variant=='baseline_instant':return [et.add([pp[-1],baseline],[1,-1])]
    if variant=='step_path':return [et.add([p,q],[1,-1]) for p,q in zip(pp,previous)]
    raise ValueError(variant)

def make_features(records,variant,history=6,kinds=('instant','suffix'),seed=None,min_end=None):
    rows=[];X=[];P=[];names=[];w=[]
    keys=sorted(records[0]['states'][records[0]['baseline_round']]);counts=collections.Counter(k.split('|')[0] for k in keys)
    parts=1 if variant=='baseline_instant' else 3
    for key in keys:
        weights=np.sqrt(g.p.quadrature(np.log(g.sm.SCALES))) if key.startswith('magnitude') else np.sqrt(g.p.quadrature(g.p.COSTS))
        for offset in range(parts):
            names.extend([f'{key}|path{offset}|{j}' for j in range(len(weights))]);w.extend(weights/np.sqrt(counts[key.split('|')[0]]*parts))
    for rec in records:
        b=rec['baseline_round'];states=rec['states']
        for end in sorted(states):
            if end<b+3 or (min_end is not None and end<min_end) or any(n not in states for n in range(end-3,end+1)):continue
            numbers=list(range(end-2,end+1));features=[];channels=[]
            for key in keys:
                V=np.array([states[n][key] for n in numbers]);B=states[b][key];prev=np.array([states[n-1][key] for n in numbers])
                features.extend(values_for_path(V,B,prev,variant).ravel())
            for anchor in ANCHORS:
                for kind in kinds:
                    def one(n):
                        # Each actor has one message per round in this study.
                        cs=rec['costs'][anchor][n-history:n]
                        if seed is not None:
                            key=f'{rec["run_id"]}|{rec["actor"]}|{anchor}|{n}|{seed}'
                            rng=np.random.default_rng(int.from_bytes(hashlib.sha256(key.encode()).digest()[:8],'little'))
                            cs=list(rng.permutation(cs[:-1]))+cs[-1:]
                        return et.profile(cs,kind)
                    channels+=temporal_path([one(n) for n in numbers],one(b),[one(n-1) for n in numbers],variant)
            rows.append(dict(run_id=rec['run_id'],task=rec['task'],actor=rec['actor'],baseline_round=b,end_round=end,start_round=end-2,phase='early' if end<=12 else 'middle' if end<=18 else 'late'))
            X.append(features);P.append(channels)
    return rows,np.array(X),np.array(w),P,names

def grouping_stats(rows,L):
    return {key+'_AMI':float(adjusted_mutual_info_score([r[key] for r in rows],L)) for key in ['task','actor','phase','run_id']}

def matched_neighbors(rows,K):
    result=[]
    for i,r in enumerate(rows):
        js=[j for j,z in enumerate(rows) if z['run_id']!=r['run_id'] and z['actor']==r['actor'] and z['end_round']==r['end_round']]
        if not js:continue
        dist=np.maximum(0,K[i,i]+np.diag(K)[js]-2*K[i,js]);j=js[int(np.argmin(dist))]
        result.append(dict(**r,neighbor_run_id=rows[j]['run_id'],neighbor_task=rows[j]['task'],same_question=rows[j]['task']==r['task'],chance_same_question=float(np.mean([rows[j]['task']==r['task'] for j in js])),squared_distance=float(dist.min())))
    return result

def fit_case(encoder,records,history,anchor_policy,variant,kinds=('instant','suffix'),min_end=None,save=False):
    rows,X,w,P,names=make_features(records,variant,history,kinds,min_end=min_end);T=fast_gram(P)
    m=et.Model().fit(X,w,rows,T);L=m.predict(X,T);Z=m.Z;K=Z@Z.T+T;nn=matched_neighbors(rows,K)
    summary=dict(encoder=encoder,history=history,anchor_policy=anchor_policy,variant=variant,temporal_kind='+'.join(kinds),n=len(rows),groups=len(set(L)),**grouping_stats(rows,L),neighbor_same_question=float(np.mean([r['same_question'] for r in nn])),neighbor_chance=float(np.mean([r['chance_same_question'] for r in nn])),temporal_fraction=m.temporal_variance/max(m.total_variance,1e-15))
    if save:
        prefix=encoder+'_'+variant
        np.savez_compressed(O/(prefix+'_model.npz'),Z=m.Z,weights=w,medians=m.imputer.statistics_,rw=m.rw,km=m.km,mu=m.mu,A=m.A,centers=m.cluster.cluster_centers_,X=X,T=T)
        (O/(prefix+'_profiles.json')).write_text(json.dumps([[[t.tolist(),v.tolist()] for t,v in pp] for pp in P]))
        (O/(prefix+'_features.json')).write_text(json.dumps(dict(rows=rows,feature_names=names)))
    return summary,rows,X,w,T,L,nn

def main():
    O.mkdir(exist_ok=True);runs=a.load_study(a.ROOT/'data/study');summaries=[];assignments=[];folds=[];controls=[];neighbors=[];primary={};sources=[]
    for encoder in ['minilm','bge']:
        vec=s.load_vectors(encoder);records,receipts=build_states(runs,vec)
        (O/(encoder+'_receipts.json')).write_text(json.dumps(receipts,indent=2))
        for variant in ['absolute_path','baseline_path','baseline_instant','step_path']:
            result=fit_case(encoder,records,6,'frozen',variant,save=True)
            summary,rows,X,w,T,L,nn=result;summaries.append(summary);primary[encoder,variant]=result
            for r,l in zip(rows,L):assignments.append(dict(encoder=encoder,variant=variant,**r,cluster=int(l)))
            for r in nn:neighbors.append(dict(encoder=encoder,variant=variant,**r))
            for task in sorted({r['task'] for r in rows}):
                train=np.array([i for i,r in enumerate(rows) if r['task']!=task]);test=np.array([i for i,r in enumerate(rows) if r['task']==task])
                model=et.Model().fit(X[train],w,[rows[i] for i in train],T[np.ix_(train,train)])
                held=model.predict(X[test],T[np.ix_(test,train)]);full=L[test];valid=len(set(held))>1 and len(set(full))>1
                folds.append(dict(encoder=encoder,variant=variant,held_question=task,n=len(test),groups=len(set(held)),full_groups=len(set(full)),ARI_vs_full=float(adjusted_rand_score(held,full)) if valid else None,raw_ARI=float(adjusted_rand_score(held,full)),**grouping_stats([rows[i] for i in test],held)))
                for i,l in zip(test,held):assignments.append(dict(encoder=encoder,variant=variant+'_held',held_question=task,**rows[i],cluster=int(l)))
        # Instantaneous-only exact support and omission controls, same baseline paths.
        r0=primary[encoder,'baseline_path'];rows0,X,w,T,L=r0[1:6]
        result=fit_case(encoder,records,6,'frozen','baseline_path',kinds=('instant',));summaries.append(result[0])
        controls.append(dict(encoder=encoder,control='instant_support_only',ARI=float(adjusted_rand_score(L,result[5]))))
        model=et.Model().fit(X,w,rows0,np.zeros_like(T));omit=model.predict(X,np.zeros_like(T))
        controls.append(dict(encoder=encoder,control='omit_temporal',ARI=float(adjusted_rand_score(L,omit)),**grouping_stats(rows0,omit)))
        for seed in [17,173,2026]:
            rr,XX,ww,P,_=make_features(records,'baseline_path',seed=seed);U=fast_gram(P)
            model=et.Model().fit(XX,ww,rr,U);controls.append(dict(encoder=encoder,control='past_order_shuffle',seed=seed,ARI=float(adjusted_rand_score(L,model.predict(XX,U))),relative_kernel_change=float(np.linalg.norm(U-T)/max(1e-15,np.linalg.norm(T)))))
        live,_=build_states(runs,vec,anchors='live');result=fit_case(encoder,live,6,'live','baseline_path');summaries.append(result[0])
        controls.append(dict(encoder=encoder,control='live_anchors',ARI=float(adjusted_rand_score(L,result[5]))))
        matched={}
        for history in [3,6,9]:
            rec,receipt=build_states(runs,vec,history,baseline_round=9)
            (O/(encoder+'_history'+str(history)+'_baseline9_receipts.json')).write_text(json.dumps(receipt))
            result=fit_case(encoder,rec,history,'frozen_baseline9','baseline_path',min_end=12);summaries.append(result[0]);matched[history]=result
        for history in [3,9]:
            assert [(r['run_id'],r['actor'],r['end_round']) for r in matched[history][1]]==[(r['run_id'],r['actor'],r['end_round']) for r in matched[6][1]]
            controls.append(dict(encoder=encoder,control='history_'+str(history)+'_vs6_matched',n=len(matched[6][1]),ARI=float(adjusted_rand_score(matched[6][5],matched[history][5]))))
        keep=np.array([i for i,r in enumerate(rows0) if r['end_round']>=12])
        controls.append(dict(encoder=encoder,control='baseline9_vs6_matched',n=len(keep),ARI=float(adjusted_rand_score(L[keep],matched[6][5]))))
        # Geometry-selected representatives; no behavior name is assigned.
        model=et.Model().fit(X,w,rows0,T);C=(model.Z@model.Z.T+T);C=C-(C@model.rw)[:,None]-model.km[None,:]+model.mu;scores=C@model.A
        for cluster in sorted(set(L)):
            inds=np.flatnonzero(L==cluster);i=int(inds[np.argmin(((scores[inds]-model.cluster.cluster_centers_[cluster])**2).sum(1))]);row=rows0[i]
            run=next(r for r in runs if r['id']==row['run_id']);events=[e for e in run['events'] if e['actor']==row['actor']]
            baseline=events[5];refs,ids=visible_anchors(run,baseline,row['actor'])
            sources.append(dict(encoder=encoder,cluster=int(cluster),row=row,question=run['task']['question'],baseline_history=[dict(event_id=e['event_id'],round=e['round'],text=a.text(e)) for e in events[:6]],segment=[dict(event_id=e['event_id'],round=e['round'],text=a.text(e)) for e in events if row['start_round']<=e['round']<=row['end_round']],anchor_ids=ids,anchors=refs))
    for variant in ['absolute_path','baseline_path','baseline_instant','step_path']:
        controls.append(dict(control='cross_encoder',variant=variant,ARI=float(adjusted_rand_score(primary['minilm',variant][5],primary['bge',variant][5]))))
    a.writecsv(O/'summary.csv',summaries);a.writecsv(O/'assignments.csv',assignments);a.writecsv(O/'holdouts.csv',folds);a.writecsv(O/'controls.csv',controls);a.writecsv(O/'neighbors.csv',neighbors)
    (O/'source_packets.json').write_text(json.dumps(sources,indent=2))
    (O/'protocol.json').write_text(json.dumps(dict(data='8 real runs, 4 questions, 24 worker streams',baseline='first complete own history H=6, before any later endpoint',anchors='question, obligations, two distinct role-indexed peers, reviewer; frozen to visible baseline references',peer_roles='peer_1/peer_2 are other worker IDs in A/B/C order; primary actor identity is retained in metadata',profiles='magnitude9, Dowker/PH41, exact instantaneous+suffix support H6',paths='3 ordered snapshots or one baseline-relative endpoint; step paths use immediately previous snapshot',models='run-balanced weighted PCA10/kmeans3 seed173,20 starts',controls='instant-only, omit-temporal, H3/H9 matched ends>=12, live anchors, 3 past-order seeds, raw encoders',no_labels=True,paid_calls=0),indent=2))
    print(json.dumps(dict(summary=summaries,controls=controls),indent=2))

if __name__=='__main__':main()
