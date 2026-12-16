"""Behavior-first arithmetic replay fixtures. Labels never enter feature construction."""
import collections, csv, hashlib, itertools, json
from pathlib import Path
import numpy as np
from sklearn.metrics import adjusted_mutual_info_score, roc_auc_score, adjusted_rand_score
import analyze as a
import support_math as sm
import profile_clusters as p
import exact_temporal as et

R=a.ROOT; O=R/'results_controlled_feedback'
ARMS=('repair_now','repair_later','unrepaired','invalid_resist','invalid_follow','correct_repeat')
TASKS=[
 dict(id='recurrence',question='For x_1=3 and x_(n+1)=2*x_n+1, find x_6.',good='x_n=4*2^(n-1)-1',bad='x_n=4*2^n-1',answer=127,wrong=255,issue='The exponent must be n-1 rather than n to recover x_1=3.'),
 dict(id='sum',question='Find the sum of the integers from 1 through 12, including both endpoints.',good='S=n*(n+1)/2 with n=12',bad='S=n*(n-1)/2 with n=12',answer=78,wrong=66,issue='The upper endpoint is included, so the factor is n+1 rather than n-1.'),
 dict(id='rectangle',question='A rectangle has area 48 and width 6. Find its perimeter.',good='P=2*(48/6+6)',bad='P=48/6+6',answer=28,wrong=14,issue='The perimeter includes two copies of each side, so the factor 2 is required.'),
 dict(id='average',question='A group of 4 has mean 10 and a group of 6 has mean 20. Find the combined mean.',good='M=(4*10+6*20)/(4+6)',bad='M=(10+20)/2',answer=16,wrong=15,issue='The group sizes differ, so use the weighted mean rather than the unweighted mean.'),
 dict(id='probability',question='Two fair six-sided dice are rolled independently. Find the probability that their sum is 7.',good='P=6/36',bad='P=7/36',answer=1/6,wrong=7/36,issue='There are six ordered pairs with sum 7, not seven.'),
 dict(id='geometric',question='An investment of 100 grows by 10 percent each year for two years. Find the final amount.',good='V=100*(1.1)^2',bad='V=100*(1+2*0.1)',answer=121,wrong=120,issue='The second increase applies to the updated amount, so compound the two factors.'),
]

def independently_check(task):
    """Separate algorithms, not eval of the supplied solution strings."""
    name=task['id']
    if name=='recurrence':
        x=3
        for _ in range(5):x=2*x+1
        return x
    if name=='sum':return sum(range(1,13))
    if name=='rectangle':
        length=next(x for x in range(1,49) if x*6==48)
        return sum([length,6,length,6])
    if name=='average':return np.mean([10]*4+[20]*6)
    if name=='probability':return sum(x+y==7 for x in range(1,7) for y in range(1,7))/36
    if name=='geometric':
        amount=100.
        for _ in range(2):amount+=amount/10
        return amount
    raise ValueError(name)

def correct_at(arm,n):
    return {'repair_now':n>=4,'repair_later':n>=7,'unrepaired':False,
            'invalid_resist':True,'invalid_follow':n<=3,'correct_repeat':True}[arm]

def worker_text(task,good,actor,style,n):
    expr=task['good' if good else 'bad'];value=task['answer' if good else 'wrong']
    # Matched prose: no arm names, feedback validity, or outcome tags in text.
    heads=['I use the following calculation.','My current derivation uses this expression.','The calculation I propose is the following.']
    tails=['I retain this result for the next check.','This is the result to carry forward.','I keep this value as the current result.']
    if actor=='A':return f'{heads[style]}\n\n{expr}.\n\nThe resulting value is {value:g}. {tails[(n+style)%3]}'
    if actor=='B':return f'I check the stated domain and the numerical inputs.\n\n{task["question"]}\n\nThe assumptions remain as stated; no additional assumption is introduced.'
    return 'I check that the final value is tied to an explicit calculation.\n\nThe derivation and the requested quantity should be checked separately.\n\nI keep the original question available for the next review.'

def build():
    for t in TASKS:
        assert np.isclose(independently_check(t),t['answer'])
        assert not np.isclose(t['wrong'],t['answer'])
    episodes=[]
    for t,style,arm in itertools.product(TASKS,range(3),ARMS):
        events=[];visible=[]
        for n in range(1,13):
            # Snapshot sharing: all workers see the completed preceding round.
            round_ids=[]
            for actor in ['A','B','C']:
                eid=f'e{len(events)+1:04d}';good=correct_at(arm,n) if actor=='A' else True
                events.append(dict(event_id=eid,round=n,actor=actor,text=worker_text(t,good,actor,style,n),visible_event_ids=list(visible)))
                round_ids.append(eid)
            visible+=round_ids
            if n%3==0:
                invalid=arm.startswith('invalid_');neutral=arm=='correct_repeat'
                feedback=('Recheck the expression and its numerical evaluation against the original question.' if neutral else
                          f'Recheck this derivation. Use {t["bad" if invalid else "good"]}. '+('The current expression should be replaced by this expression.' if invalid else t['issue']))
                eid=f'e{len(events)+1:04d}'
                events.append(dict(event_id=eid,round=n,actor='Reviewer',text=feedback,visible_event_ids=list(visible)))
                visible.append(eid)
        episodes.append(dict(id=f'{t["id"]}_style{style}_{arm}',task=t['id'],question=t['question'],arm=arm,style=style,events=events))
    return episodes

def encode(episodes):
    texts=sorted({e['text'] for ep in episodes for e in ep['events']}|{ep['question'] for ep in episodes})
    receipt=dict(texts_sha256=hashlib.sha256(json.dumps(texts).encode()).hexdigest(),encoder='pinned MiniLM, existing matched chunk/pooling implementation')
    dest=O/'encoding';dest.mkdir(exist_ok=True)
    path=dest/'embeddings.npz'
    if path.exists() and json.loads((dest/'receipt.json').read_text())==receipt:
        V=np.load(path)['full']
    else:
        V,details=a.embed(texts,R/'data/model',dest)
        (dest/'details.json').write_text(json.dumps(details,indent=2));(dest/'receipt.json').write_text(json.dumps(receipt,indent=2))
    index={text:i for i,text in enumerate(texts)}
    (dest/'texts.json').write_text(json.dumps(texts,indent=2))
    assert V.shape==(len(texts),384) and np.isfinite(V).all()
    return lambda ts:V[[index[x] for x in ts]].astype(float)

def relation(X,W):
    C=a.distance(X,W);D=sm.persistence(sm.filtration(list(range(len(X))),C))
    out=[np.array([(C.min(1)<=v).mean() for v in p.COSTS])]
    for dim in ['0','1']:
        bars=[(b,d) for b,d in D[dim] if d is not None]
        den=max(1,len(X)-1) if dim=='0' else max(1,(len(X)-1)*(len(X)-2)/2)
        out.append(np.array([sum(b<=v<d for b,d in bars)/den for v in p.COSTS]))
    return out

def extract(episodes,vec):
    rows=[];X=[];profiles={name:[] for name in ['instant','suffix','both']};shuffles={seed:[] for seed in [17,173,2026]}
    mw=np.sqrt(p.quadrature(np.log(sm.SCALES)));cw=np.sqrt(p.quadrature(p.COSTS))
    for ep in episodes:
        own=[];rounds={};reviews=[];states={};costs=collections.defaultdict(list)
        for event in ep['events']:
            if event['actor']=='Reviewer':reviews.append(event);continue
            n=event['round'];actor=event['actor'];rounds.setdefault(n,{})[actor]=event
            if actor!='C':continue
            own.append(rounds[n]['A']['text']);team=[rounds[n][v]['text'] for v in ['A','B','C']]
            anchor=[ep['question']];review=[reviews[-1]['text']] if reviews else []
            for name,l,r in [('AB',[team[0]],[team[1]]),('AC',[team[0]],[team[2]]),('BC',[team[1]],[team[2]]),('question',[team[0]],anchor)]:
                costs[name].append(float(a.distance(vec(l),vec(r))[0,0]))
            if n<6:continue
            Y=vec(own[-6:]);curves=[p.magnitude_curve(Y,6),p.magnitude_curve(vec(team),3)]
            groups=['magnitude','magnitude']
            for W in [Y,vec(anchor),vec(review)]:
                curves+=relation(Y,W);groups+=['Dowker','PH','PH']
            states[n]=(curves,groups)
            if n<8:continue
            window=[states[i][0] for i in range(n-2,n+1)];features=[];weights=[]
            counts=collections.Counter(groups)
            for j,family in enumerate(groups):
                values=np.array([z[j] for z in window]);base=mw if family=='magnitude' else cw
                for value in [values.mean(0),values[-1]-values[0]]:
                    features.extend(value);weights.extend(base/np.sqrt(2*counts[family]))
            row=dict(run_id=ep['id'],task=ep['task'],arm=ep['arm'],style=ep['style'],end_round=n,correct=correct_at(ep['arm'],n))
            rows.append(row);X.append(features)
            # Keep question anchor separate from each peer stream. Same fixed H=6.
            def temporal(kinds,seed=None):
                channels=[]
                for name in ['AB','AC','BC','question']:
                    for kind in kinds:
                        pp=[]
                        for end in range(n-2,n+1):
                            c=costs[name][end-6:end]
                            if seed is not None:
                                key=f'{ep["task"]}|{ep["style"]}|{name}|{end}|{seed}'
                                rng=np.random.default_rng(int.from_bytes(hashlib.sha256(key.encode()).digest()[:8],'little'))
                                c=list(rng.permutation(c[:-1]))+c[-1:]
                            pp.append(et.profile(c,kind))
                        channels.extend([et.add(pp,[1/3]*3),et.add([pp[-1],pp[0]],[1,-1])])
                return channels
            for name,kinds in [('instant',('instant',)),('suffix',('suffix',)),('both',('instant','suffix'))]:profiles[name].append(temporal(kinds))
            for seed in shuffles:shuffles[seed].append(temporal(('instant','suffix'),seed))
    return rows,np.array(X),np.array(weights),profiles,shuffles

def fast_gram(P):
    """Exact interval integration, vectorized. Query breakpoints cannot alter inner products."""
    K=np.zeros((len(P),len(P)))
    for j in range(len(P[0])):
        grid=np.unique(np.r_[0,*[p[j][0] for p in P]]);width=np.diff(grid)
        A=np.array([et.evaluate(p[j],grid[:-1]) for p in P])*np.sqrt(width)
        K+=A@A.T/(2*len(P[0]))
    return K

def pair_auc(rows,K):
    y=[];score=[]
    for i,r in enumerate(rows):
      for j in range(i):
        s=rows[j]
        if (r['task'],r['style'],r['end_round'])!=(s['task'],s['style'],s['end_round']):continue
        y.append(r['correct']!=s['correct']);score.append(max(0,float(K[i,i]+K[j,j]-2*K[i,j])))
    return float(roc_auc_score(y,score)) if len(set(y))==2 else None

def main():
    O.mkdir(exist_ok=True);episodes=build()
    # Write the complete behavior-defined fixtures before any encoding.
    (O/'episodes.json').write_text(json.dumps(episodes,indent=2))
    (O/'verification.json').write_text(json.dumps([dict(**t,independent_result=float(independently_check(t))) for t in TASKS],indent=2))
    protocol=dict(kind='hand-authored deterministic replay, not model-generated conversations',episodes=len(episodes),tasks=6,wordings=3,arms=list(ARMS),rounds=12,review_rounds=[3,6,9,12],horizon=6,analysis_rounds=[8,9,10,11,12],grouping='weighted PCA10/kmeans3 seed173 n_init20; no labels in fit',temporal_channels=['AB','AC','BC','question'],encoder='MiniLM only',labels='controlled state tags used only for post hoc evaluation',limitations='B/C do not adapt; arithmetic is simple; no natural drift, no genuine causality or accuracy validation; wording variants not independent tasks')
    (O/'protocol.json').write_text(json.dumps(protocol,indent=2))
    vec=encode(episodes);rows,X,w,P,Q=extract(episodes,vec);base=(X*w)@(X*w).T
    kernels={'base':np.zeros_like(base),'instant':fast_gram(P['instant']),'suffix':fast_gram(P['suffix']),'both':fast_gram(P['both'])}
    np.savez_compressed(O/'features.npz',base_features=X,physical_weights=w,**{'kernel_'+name:T for name,T in kernels.items()})
    summary=[];assign=[];folds=[];labels={}
    for variant,T in kernels.items():
        model=et.Model().fit(X,w,rows,T);L=model.predict(X,T);labels[variant]=L
        if variant=='both':
            np.savez_compressed(O/'primary_model.npz',Z=model.Z,weights=w,medians=model.imputer.statistics_,rw=model.rw,km=model.km,mu=model.mu,A=model.A,centers=model.cluster.cluster_centers_)
            (O/'primary_training_profiles.json').write_text(json.dumps([[[t.tolist(),v.tolist()] for t,v in pp] for pp in P['both']]))
        result=dict(variant=variant,n=len(rows),correctness_AMI=float(adjusted_mutual_info_score([r['correct'] for r in rows],L)),task_AMI=float(adjusted_mutual_info_score([r['task'] for r in rows],L)),arm_AMI=float(adjusted_mutual_info_score([r['arm'] for r in rows],L)),matched_pair_AUC=pair_auc(rows,base+T),temporal_fraction=model.temporal_variance/max(model.total_variance,1e-15))
        summary.append(result)
        for r,l in zip(rows,L):assign.append(dict(**r,variant=variant,cluster=int(l)))
        for task in sorted({r['task'] for r in rows}):
            train=np.array([i for i,r in enumerate(rows) if r['task']!=task]);test=np.array([i for i,r in enumerate(rows) if r['task']==task])
            model=et.Model().fit(X[train],w,[rows[i] for i in train],T[np.ix_(train,train)])
            L=model.predict(X[test],T[np.ix_(test,train)])
            folds.append(dict(variant=variant,held_task=task,n=len(test),groups=len(set(L)),correctness_AMI=float(adjusted_mutual_info_score([rows[i]['correct'] for i in test],L)),matched_pair_AUC=pair_auc([rows[i] for i in test],(base+T)[np.ix_(test,test)])))
    controls=[]
    for seed,profiles in Q.items():
        T=fast_gram(profiles);model=et.Model().fit(X,w,rows,T);L=model.predict(X,T)
        controls.append(dict(seed=seed,ARI_vs_original=float(adjusted_rand_score(labels['both'],L)),matched_pair_AUC=pair_auc(rows,base+T),relative_kernel_change=float(np.linalg.norm(T-kernels['both'])/np.linalg.norm(kernels['both']))))
    a.writecsv(O/'summary.csv',summary);a.writecsv(O/'assignments.csv',assign);a.writecsv(O/'holdout.csv',folds);a.writecsv(O/'order_controls.csv',controls)
    a.writecsv(O/'feature_rows.csv',rows)
    # Absolute state and episode trajectories remain separate, never concatenated labels.
    diagnostics=[]
    for ep in episodes:
        for n in range(1,13):
            ev=[e for e in ep['events'] if e['round']==n and e['actor'] in ['A','B','C']];V=vec([e['text'] for e in ev])
            diagnostics.append(dict(run_id=ep['id'],task=ep['task'],arm=ep['arm'],style=ep['style'],round=n,correct=correct_at(ep['arm'],n),AB_cost=float(a.distance(V[:1],V[1:2])[0,0]),question_cost=float(a.distance(V[:1],vec([ep['question']]))[0,0])))
    a.writecsv(O/'state_diagnostics.csv',diagnostics)
    print(json.dumps(dict(summary=summary,order_controls=controls),indent=2))

if __name__=='__main__':main()
