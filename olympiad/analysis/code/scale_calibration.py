"""Training-only uniform metric calibration; no labels or fitted text model."""
import collections,contextlib,hashlib,json,time
from pathlib import Path
import numpy as np
from sklearn.metrics import adjusted_rand_score
from sklearn.preprocessing import normalize
import keyword_hybrid as k
import compare_encoders as c

R=k.R;O=R/'results_scale_calibration'
ENCODERS=('minilm','bge')

def load_vectors(encoder):
    texts=json.loads((R/'results/texts.json').read_text())
    if encoder=='minilm':
        data=np.load(R/'results/embeddings.npz')['full']
    elif encoder=='bge':
        data=np.load(R/'results_encoder_comparison/bge_embeddings.npz')
        receipt=json.loads(str(data['receipt']))
        if receipt['texts_sha256']!=hashlib.sha256(json.dumps(texts).encode()).hexdigest():
            raise ValueError('Text order changed')
        data=data['full']
    else:raise ValueError(encoder)
    if len(data)!=len(texts) or not np.isfinite(data).all():raise ValueError('Incomplete encoding')
    V=normalize(data.astype(float),axis=1);lookup={t:i for i,t in enumerate(texts)}
    def vec(ts):return V[[lookup[t] for t in ts]]
    return vec

def early_pairs(runs):
    """Same-round peers and adjacent own messages from rounds 1--3 only."""
    records=[]
    for run in runs:
        early=[e for e in run['events'] if e['actor'] in k.g.ACTORS and e['round']<=3]
        for actor in k.g.ACTORS:
            own=[e for e in early if e['actor']==actor]
            for a,b in zip(own,own[1:]):records.append((run['id'],'consecutive',a,b))
        for n in range(1,4):
            es=[e for e in early if e['round']==n]
            for i,a in enumerate(es):
                for b in es[i+1:]:records.append((run['id'],'peer',a,b))
    return records

def pair_costs(records,vec):
    # Explicit dot products: independent of any temporarily calibrated adapter.
    return np.array([np.clip(1-float(vec([k.g.a.text(a)])[0]@vec([k.g.a.text(b)])[0]),0,2)
                     for _,_,a,b in records])

def balanced_quantile(values,run_ids,q):
    counts=collections.Counter(run_ids)
    w=np.array([1/counts[r] for r in run_ids],float);w/=w.sum()
    order=np.argsort(values,kind='stable');v=np.asarray(values)[order];w=w[order]
    return float(np.interp(q,np.cumsum(w)-w/2,v))

def fit_scale(training_runs,reference_vec,target_vec,q=.9):
    pairs=early_pairs(training_runs)
    if not pairs:raise ValueError('No early training pairs')
    reference=pair_costs(pairs,reference_vec);target=pair_costs(pairs,target_vec)
    ids=[r for r,_,_,_ in pairs]
    rq=balanced_quantile(reference,ids,q);tq=balanced_quantile(target,ids,q)
    if min(rq,tq)<=1e-12:raise ValueError('Degenerate calibration quantile; do not tune a fallback')
    receipt=dict(quantile=q,reference_quantile=rq,target_quantile=tq,factor=rq/tq,
                 training_run_ids=sorted(set(ids)),training_task_ids=sorted({r['task']['id'] for r in training_runs}),
                 pairs=[dict(run_id=r,kind=kind,event_a=a['event_id'],event_b=b['event_id'],
                             round_a=a['round'],round_b=b['round'],reference_cost=float(x),target_cost=float(y))
                        for (r,kind,a,b),x,y in zip(pairs,reference,target)])
    return receipt

@contextlib.contextmanager
def calibrated_geometry(factor):
    """Single-process adapter, restoring globals even on failure.

    Cosine cost is multiplied by f. Euclidean chord distance is multiplied by
    sqrt(f), keeping magnitude's kernel consistent with C=d^2/2. No clipping of
    rescaled costs to 2: exact filtrations retain their true upper tail.
    """
    if not np.isfinite(factor) or factor<=0:raise ValueError('Positive finite scale required')
    old_distance=k.g.a.distance;old_magnitude=k.g.p.magnitude_curve
    try:
        k.g.a.distance=lambda X,Y:factor*old_distance(X,Y)
        k.g.p.magnitude_curve=lambda X,n:old_magnitude(np.sqrt(factor)*X,n)
        yield
    finally:
        k.g.a.distance=old_distance;k.g.p.magnitude_curve=old_magnitude

def compute_geometry(runs,vec,factor):
    with calibrated_geometry(factor):
        cache=k.extend_internal(k.g.round_cache(runs,vec),runs,vec)
        support=k.temporal_support(runs,vec)
    return cache,support

def save_geometry(tag,cache,support):
    (O/f'{tag}_channels.json').write_text(json.dumps([
        dict(run_id=run,round=n,**{c:v.tolist() for c,v in z.items()}) for (run,n),z in cache.items()]))
    k.g.a.writecsv(O/f'{tag}_support.csv',support)

def save_model(path,fit,weights):
    np.savez_compressed(path,imputer_medians=fit.imputer.statistics_,weights=weights,
                        components=fit.components,mean=fit.mean,centers=fit.cluster.cluster_centers_)

def support_summary(encoder,setting,factor,support):
    rows=[]
    for scope in ['all','late_12_plus']:
        values=[r for r in support if r['threshold']==.2 and (scope=='all' or r['round']>=12)]
        rows.append(dict(encoder=encoder,setting=setting,factor=factor,scope=scope,pairs=len(values),
                         fraction_supported_0p2=float(np.mean([r['cosine_cost']<=.2 for r in values])),
                         median_cost=float(np.median([r['cosine_cost'] for r in values]))))
    return rows

def main():
    O.mkdir(exist_ok=True);runs=k.g.a.load_study(R/'data/study');reference=load_vectors('minilm')
    receipts=[];summaries=[];controls=[];assignments=[];fold_assignments=[];support_stats=[];all_data={};labels={};start=time.time()
    for encoder in ENCODERS:
        vec=load_vectors(encoder)
        for setting,q in [('raw',None),('q90',.9),('q50_sensitivity',.5)]:
            receipt=dict(factor=1.,training_run_ids=[],quantile=None) if q is None else fit_scale(runs,reference,vec,q)
            receipts.append(dict(encoder=encoder,setting=setting,fold='full_descriptive',**receipt))
            f=receipt['factor']
            cache,support=all_data.get((encoder,'raw'),(None,None)) if f==1 else (None,None)
            if cache is None:cache,support=compute_geometry(runs,vec,f)
            all_data[encoder,setting]=(cache,support);save_geometry(encoder+'_'+setting,cache,support)
            support_stats+=support_summary(encoder,setting,f,support)
            for mode in ['levels','changes','both']:
                rows,X,names,w=k.g.segments(cache,support,mode=mode)
                fit=k.g.GeometryModel().fit(X,w,rows);L=fit.predict(X);labels[encoder,setting,mode]=L
                summaries.append(dict(encoder=encoder,setting=setting,mode=mode,factor=f,segments=len(rows),
                    sizes=np.bincount(L,minlength=3).tolist(),ARI_raw=float(adjusted_rand_score(labels[encoder,'raw',mode],L)),
                    ARI_minilm_raw=float(adjusted_rand_score(labels['minilm','raw',mode],L))))
                assignments.extend(dict(**r,encoder=encoder,setting=setting,mode=mode,cluster=int(l)+1) for r,l in zip(rows,L))
                save_model(O/f'{encoder}_{setting}_{mode}_model.npz',fit,w)
                for width in [4,6]:
                    rr,Y,nn,ww=k.g.segments(cache,support,width=width,mode=mode)
                    P=k.g.GeometryModel().fit(Y,ww,rr).predict(Y);lookup={(r['run_id'],r['end_round']):l for r,l in zip(rows,L)}
                    controls.append(dict(encoder=encoder,setting=setting,mode=mode,control='width'+str(width),
                                         ARI=float(adjusted_rand_score([lookup[r['run_id'],r['end_round']] for r in rr],P))))
            print('full scale',encoder,setting,round(f,3),'elapsed',round(time.time()-start,1),flush=True)
        # Pure MiniLM has factor=1 in every fold; BGE q90 is refitted without held questions.
        for task in sorted({r['task']['id'].split('_')[-1] for r in runs}):
            train_runs=[r for r in runs if r['task']['id'].split('_')[-1]!=task]
            receipt=fit_scale(train_runs,reference,vec,.9)
            receipts.append(dict(encoder=encoder,setting='q90',fold='held_'+task,**receipt))
            for setting in ['raw','q90']:
                f=1. if setting=='raw' else receipt['factor']
                cache,support=all_data[encoder,'raw'] if f==1 else compute_geometry(runs,vec,f)
                rows,X,names,w=k.g.segments(cache,support,mode='both');train=np.array([r['task']!=task for r in rows])
                fit=k.g.GeometryModel().fit(X[train],w,[r for r,b in zip(rows,train) if b]);P=fit.predict(X)
                ref=labels[encoder,setting,'both']
                ref_groups=len(set(ref[~train]));pred_groups=len(set(P[~train]))
                controls.append(dict(encoder=encoder,setting=setting,mode='both',control='held_'+task,factor=f,
                    ARI=float(adjusted_rand_score(ref,P)),
                    ARI_held=float(adjusted_rand_score(ref[~train],P[~train])) if min(ref_groups,pred_groups)>1 else None,
                    ARI_held_raw=float(adjusted_rand_score(ref[~train],P[~train])),
                    held_reference_groups=ref_groups,held_predicted_groups=pred_groups))
                fold_assignments.extend(dict(**row,encoder=encoder,setting=setting,held_task=task,
                    is_held=not bool(b),reference_cluster=int(a)+1,predicted_cluster=int(p)+1)
                    for row,b,a,p in zip(rows,train,ref,P))
                save_model(O/f'{encoder}_{setting}_held_{task}_model.npz',fit,w)
            print('held scale',encoder,task,flush=True)
    (O/'calibration_receipts.json').write_text(json.dumps(receipts,indent=2))
    (O/'summary.json').write_text(json.dumps(summaries,indent=2));k.g.a.writecsv(O/'assignments.csv',assignments)
    k.g.a.writecsv(O/'controls.csv',controls);k.g.a.writecsv(O/'support_diagnostics.csv',support_stats)
    k.g.a.writecsv(O/'fold_assignments.csv',fold_assignments)
    report(summaries,controls,support_stats)

def report(summary,controls,support):
    lines=['# Training-only scale calibration','',
      'Same eight runs/four questions. Pure MiniLM and BGE only; keyword mixtures are not refitted in this experiment. No text model is trained and no behavior labels are used.',
      '', 'The primary factor matches the run-balanced 90th percentile of early worker-pair cosine costs to MiniLM. Calibration uses same-round peer pairs and adjacent own messages from rounds 1–3 only. Full descriptive fits use the eight early prefixes; each held-question fit excludes that question entirely from both calibration and PCA/k-means training. Median matching is a prespecified sensitivity control, not a selected winner.',
      '', 'Cost is multiplied by f; Euclidean magnitude distance by sqrt(f). This is a uniform change of units. It cannot change exact filtration order or genuine barcode counts; it changes which parts of the profile lie inside the sampled grid and fixed support cutoffs. Costs above 2 are retained in exact calculations, not clipped.',
      '', '| Encoder | Scale | View | Factor | ARI with own raw | ARI with MiniLM raw | Width4 / Width6 ARI |',
      '|---|---|---|---:|---:|---:|---|']
    for r in summary:
        cc=[v['ARI'] for v in controls if v['encoder']==r['encoder'] and v['setting']==r['setting'] and v['mode']==r['mode'] and v['control'].startswith('width')]
        lines.append(f"| {r['encoder']} | {r['setting']} | {r['mode']} | {r['factor']:.3f} | {r['ARI_raw']:.3f} | {r['ARI_minilm_raw']:.3f} | {' / '.join(f'{v:.3f}' for v in cc)} |")
    lines+=['','## Late peer support at cost 0.2','','| Encoder | Scale | Supported fraction | Median scaled cost |','|---|---|---:|---:|']
    for r in support:
        if r['scope']=='late_12_plus':lines.append(f"| {r['encoder']} | {r['setting']} | {r['fraction_supported_0p2']:.1%} | {r['median_cost']:.4f} |")
    lines+=['','Whole-question partition stability controls are exported in controls.csv, with fold assignments and frozen models. Held ARI is left undefined when either held partition has fewer than two groups; raw ARI and group counts are retained so a one-group/one-group score of 1 is not mistaken for strong validation. ARI measures partition agreement, not detection accuracy. Better agreement or restored variation does not establish semantic agreement, correct revision or drift detection. Four questions and overlapping segments preclude broad generalization.']
    (R/'SCALE_CALIBRATION_RESULTS.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()
