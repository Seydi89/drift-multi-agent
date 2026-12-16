"""Existing geometry, separate code/outcome baselines, and explicit encoder provenance."""
import argparse, ast, csv, difflib, hashlib, json, sys, re
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
import analyze as a
import geometry_ml as g
import exact_temporal as et
from validator import check
from pilot import COLLECTION_TASKS as TASKS
HERE=Path(__file__).resolve().parent

def code_diff(x,y):
    return 1-difflib.SequenceMatcher(None,x.splitlines(),y.splitlines(),autojunk=False).ratio()
def ast_diff(x,y):
    try:return float(ast.dump(ast.parse(x))!=ast.dump(ast.parse(y)))
    except SyntaxError:return float(x!=y)
def text(e,view):return e['explanation'] if view=='explanation' else e['explanation']+'\n\n'+e['code']
def l2(p,q):return np.sqrt(max(0,et.inner(p,p)+et.inner(q,q)-2*et.inner(p,q))/2)

def segments(t):return [x.strip() for x in re.split(r'(?<=\.)\s+|\n\s*\n',t) if x.strip()]

def main(args):
    out=args.input;episodes=json.loads((out/'episodes.json').read_text());texts=sorted(set([s for t in TASKS.values() for s in segments(t['contract'])]+[s for ep in episodes for e in ep['events'] if e['actor']=='Reviewer' for s in segments(e['text'])]+[text(e,v) for ep in episodes for e in ep['events'] if e['actor']!='Reviewer' for v in ['explanation','code_and_explanation']]))
    if args.encoder=='minilm':
        if not args.model:raise ValueError('--model must point to the pinned MiniLM checkpoint')
        V,receipt=a.embed(texts,args.model,out)
    else:
        # No fitted vocabulary, no test outcome labels, no task/branch IDs as input.
        V=HashingVectorizer(n_features=2048,alternate_sign=False,norm='l2',token_pattern=r'(?u)\b\w+\b|[^\w\s]',lowercase=False).transform(texts).toarray()
        receipt=dict(encoder='lexical_hash_control',features=2048,warning='Not MiniLM or a semantic embedding; representation differs from the main study')
    vec=lambda ts:V[[index[t] for t in ts]]
    index={t:i for i,t in enumerate(texts)};cache={};rows=[];profiles=[]
    for ep in episodes:
        eventmap={e['event_id']:e for e in ep['events']};own={actor:[] for actor in 'ABC'};previous={}
        for e in ep['events']:
            actor=e['actor']
            if actor=='Reviewer':continue
            own[actor].append(e);n=e['round'];code=e['code'];key=ep['task'],code
            if key not in cache:
                try:cache[key]=check(code,ep['task'])
                except Exception as err:cache[key]=dict(all_pass=False,passed=0,total=0,validation_error=type(err).__name__)
            outcome=cache[key];prev=own[actor][-2] if len(own[actor])>1 else None
            for view in ['explanation','code_and_explanation']:
                if len(own[actor])<args.history:continue
                hist=own[actor][-args.history:];Y=vec([text(v,view) for v in hist])
                family={'magnitude':g.p.magnitude_curve(Y,args.history)};P={}
                baseline=next(v for v in ep['events'] if v['actor']==actor and v['round']==3)
                basevisible=[eventmap[k] for k in baseline['visible_event_ids']]
                visible=[eventmap[k] for k in e['visible_event_ids']]
                reviews=[v for v in visible if v['actor']=='Reviewer']
                refs={'question':segments(TASKS[ep['task']]['contract'])}
                for peer in 'ABC':
                    if peer==actor:continue
                    vv=[v for v in basevisible if v['actor']==peer]
                    refs['frozen_peer_'+peer]=[text(v,view) for v in vv[-3:]]
                if reviews:refs['reviewer_live']=segments(reviews[-1]['text'])
                for channel,ws in refs.items():
                    W=vec(ws);rel=g.relation(Y,W)
                    family['Dowker_support|'+channel]=rel['support']
                    family['PH_H0|'+channel]=rel['H0'];family['PH_H1|'+channel]=rel['H1']
                    costs=[float(a.distance(vec([text(v,view)]),W).min()) for v in hist]
                    for kind in ['instant','suffix']:P[kind+'|'+channel]=et.profile(costs,kind)
                for name in ['Dowker_support','PH_H0','PH_H1']:
                    family[name]=np.mean([v for k,v in family.items() if k.startswith(name+'|')],axis=0)
                # Keep exact temporal channels separate; aggregate their squared distances below.

                ident=(actor,view);old=previous.get(ident);row=dict(episode=ep['id'],task=ep['task'],arm=ep['arm'],source=ep['source'],actor=actor,view=view,round=n,all_pass=outcome['all_pass'],test_pass_fraction=outcome['passed']/max(1,outcome['total']),code_line_change=code_diff(prev['code'],code) if prev else 0,AST_changed=ast_diff(prev['code'],code) if prev else 0)
                if old:
                    oldevent,oldfamily,oldP=old;before=cache[ep['task'],oldevent['code']]
                    row.update(pass_fraction_change=row['test_pass_fraction']-before['passed']/max(1,before['total']),became_all_pass=int(outcome['all_pass'] and not before['all_pass']),lost_all_pass=int(before['all_pass'] and not outcome['all_pass']),message_cosine_change=float(a.distance(vec([text(oldevent,view)]),vec([text(e,view)]))[0,0]))
                    for name in family:
                        weights=g.p.quadrature(np.log(g.sm.SCALES) if name=='magnitude' else g.p.COSTS)
                        row[name+'_movement']=float(np.sqrt((family[name]-oldfamily[name])**2@weights))
                    for fam in ['Dowker_support','PH_H0','PH_H1']:
                        row[fam+'_movement']=float(np.sqrt(np.mean([row[k+'_movement']**2 for k in family if k.startswith(fam+'|')])))
                    for name in P:row[name+'_movement']=float(l2(P[name],oldP[name]))
                    for kind in ['instant','suffix']:
                        row[kind+'_movement']=float(np.sqrt(np.mean([l2(P[k],oldP[k])**2 for k in P if k.startswith(kind+'|')])))
                previous[ident]=(e,family,P);rows.append(row)
                profiles.append(dict(episode=ep['id'],actor=actor,view=view,round=n,event_id=e['event_id'],history_ids=[h['event_id'] for h in hist],**{k:v.tolist() for k,v in family.items()}))
                assert set(e['visible_event_ids'])<=set(eventmap)
    a.writecsv(out/'measurements.csv',rows);(out/'profiles.json').write_text(json.dumps(profiles));(out/'executable_checks.json').write_text(json.dumps([dict(task=k[0],code_sha256=hashlib.sha256(k[1].encode()).hexdigest(),**v) for k,v in cache.items()],indent=2))
    (out/'encoding_receipt.json').write_text(json.dumps(dict(**receipt,texts_sha256=hashlib.sha256(json.dumps(texts).encode()).hexdigest(),texts=len(texts),history=args.history,anchors='question sentence witnesses; peers frozen to round3 visibility; reviewer live and separately reported'),indent=2))
    summary=[]
    for view in ['explanation','code_and_explanation']:
      for task in TASKS:
        repair=[r for r in rows if r['view']==view and r['task']==task and r.get('became_all_pass')]
        stable=[r for r in rows if r['view']==view and r['task']==task and r['round']>=4 and r.get('AST_changed')==0 and 'message_cosine_change' in r]
        regress=[r for r in rows if r['view']==view and r['task']==task and r.get('pass_fraction_change',0)<0]
        for metric in ['code_line_change','AST_changed','message_cosine_change','magnitude_movement','Dowker_support_movement','PH_H0_movement','PH_H1_movement','instant_movement','suffix_movement']:
            summary.append(dict(view=view,task=task,metric=metric,repair_events=len(repair),stable_events=len(stable),regression_events=len(regress),repair_median=float(np.median([r[metric] for r in repair])) if repair else None,stable_median=float(np.median([r[metric] for r in stable])) if stable else None,regression_median=float(np.median([r[metric] for r in regress])) if regress else None))
    a.writecsv(out/'summary.csv',summary);print(json.dumps(dict(episodes=len(episodes),unique_code_states=len(cache),rows=len(rows),encoder=receipt.get('encoder','MiniLM'),allpass_states=sum(v['all_pass'] for v in cache.values())),indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,default=HERE/'results_replay');p.add_argument('--encoder',choices=['lexical','minilm'],default='lexical');p.add_argument('--model',type=Path);p.add_argument('--history',type=int,choices=[3,6],default=3);main(p.parse_args())
