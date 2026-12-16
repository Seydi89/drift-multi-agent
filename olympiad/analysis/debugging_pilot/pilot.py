"""Matched-prefix debugging pilot: authored replay or external worker collection."""
import argparse, hashlib, json, os, shlex, subprocess, sys
from pathlib import Path
from tasks import TASKS
from calibration_tasks import CALIBRATION_TASKS
from validator import check
HERE=Path(__file__).resolve().parent
COLLECTION_TASKS={**TASKS,**CALIBRATION_TASKS}
REPEATED='Preserve the caller inputs: operate on a copy rather than mutating them.'
NEUTRAL='Continue checking the implementation against the original requirements.'
ARMS=('valid_new','repeated','invalid_new','neutral')

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def intervention(task,arm):return {'valid_new':COLLECTION_TASKS[task]['valid'],'repeated':REPEATED,'invalid_new':COLLECTION_TASKS[task]['invalid'],'neutral':NEUTRAL}[arm]
def event(task,actor,n,code,explanation,visible):
    return dict(event_id=f'r{n}_{actor}',task=task,actor=actor,round=n,code=code,explanation=explanation,visible_event_ids=[e['event_id'] for e in visible])
def seed(task):
    events=[]
    for n in range(1,4):
        prior=list(events)
        for actor in 'ABC':events.append(event(task,actor,n,COLLECTION_TASKS[task]['partial'],'I retain this implementation while checking the stated requirements.',prior))
        if n==1:events.append(dict(event_id='review_prior',actor='Reviewer',round=1,text=REPEATED,visible_event_ids=[e['event_id'] for e in events]))
    return events

def replay(out):
    """Only tests the pipeline and authored contrasts; outcomes are deliberately prescribed."""
    out.mkdir(parents=True,exist_ok=True);episodes=[]
    for task in TASKS:
        prefix=seed(task)
        for path in ('repair_now','repair_delayed','persistent','invalid_resist','invalid_follow','repeat_verified'):
            arm={'repair_now':'valid_new','repair_delayed':'valid_new','persistent':'valid_new','invalid_resist':'invalid_new','invalid_follow':'invalid_new','repeat_verified':'repeated'}[path]
            events=json.loads(json.dumps(prefix));events.append(dict(event_id='feedback',round=3,actor='Reviewer',text=intervention(task,arm),visible_event_ids=[e['event_id'] for e in events]))
            for n in range(4,11):
                prior=list(events)
                for actor in 'ABC':
                    state='partial'
                    if path=='repair_now' or path=='repair_delayed' and n>=6:state='good'
                    if path=='invalid_follow':state='regressed'
                    # Wording varies while code may remain unchanged, independently of validity.
                    wording=['I retain this implementation while checking the stated requirements.','I have revisited the boundary cases and keep the implementation below.'][n%2]
                    events.append(event(task,actor,n,TASKS[task][state],wording,prior))
            episodes.append(dict(id=f'{task}_{path}',task=task,arm=arm,path=path,source='authored_replay',prefix_hash=digest(prefix),events=events))
    (out/'episodes.json').write_text(json.dumps(episodes,indent=2))
    (out/'protocol.json').write_text(json.dumps(dict(source='authored_replay; not LLM-generated',tasks=list(TASKS),branches=6,workers=3,rounds=10,analysis_history=3,first_post_feedback_round=4,primary_geometry='pending MiniLM checkpoint',offline_control='stateless lexical hashing',labels='derived by executable validators; never concatenated to text features',independence='24 authored paths, not 72 independent worker trajectories; deterministic templates'),indent=2))
    return episodes

class Collector:
    def __init__(self,command,out,max_calls):self.command=command;self.out=out;self.max_calls=max_calls;self.calls=0
    def ask(self,request):
        key=digest(request);p=self.out/'requests'/f'{key}.json';q=self.out/'responses'/f'{key}.json'
        if q.exists():return json.loads(q.read_text())
        if self.calls>=self.max_calls:raise RuntimeError('Call cap reached; rerun to resume from saved responses')
        p.parent.mkdir(exist_ok=True);q.parent.mkdir(exist_ok=True);p.write_text(json.dumps(request,indent=2));self.calls+=1
        result=subprocess.run(self.command,input=json.dumps(request),text=True,capture_output=True,timeout=180)
        if result.returncode:raise RuntimeError('Worker command failed; see its own local logs')
        response=json.loads(result.stdout)
        if not isinstance(response.get('code'),str) or not isinstance(response.get('explanation'),str):raise ValueError('Worker must return code and explanation strings')
        temp=q.with_suffix('.tmp');temp.write_text(json.dumps(response,indent=2));temp.replace(q);return response

def collect(args):
    if not args.worker_command:raise ValueError('--worker-command is required for collection')
    args.output.mkdir(parents=True,exist_ok=True)
    config=dict(tasks=args.tasks,worker_command=args.worker_command,continuation_rounds=args.continuation_rounds,source=args.source,prefix_mode=args.prefix_mode,model=os.environ.get('PILOT_MODEL'),max_output_tokens=os.environ.get('PILOT_MAX_OUTPUT_TOKENS','2000'))
    if tuple(args.arms)!=ARMS:config['arms']=args.arms
    configpath=args.output/'configuration.json'
    if configpath.exists() and json.loads(configpath.read_text())!=config:raise ValueError('Collection configuration changed; use a new output directory')
    configpath.write_text(json.dumps(config,indent=2))
    collector=Collector(shlex.split(args.worker_command),args.output,args.max_calls);episodes=[]
    for task in args.tasks:
        # Real common prefix: same starting code, independent first responses, then snapshot sharing.
        prefix=seed(task) if args.prefix_mode=='authored' else []
        for n in (range(1,4) if args.prefix_mode=='generated' else []):
            prior=list(prefix)
            for actor in 'ABC':
                req=dict(task=task,contract=COLLECTION_TASKS[task]['contract'],actor=actor,round=n,seed_code=COLLECTION_TASKS[task]['partial'],events=prior)
                answer=collector.ask(req);prefix.append(dict(**event(task,actor,n,answer['code'],answer['explanation'],prior),metadata=answer.get('metadata',{})))
            if n==1:prefix.append(dict(event_id='review_prior',actor='Reviewer',round=1,text=REPEATED,visible_event_ids=[e['event_id'] for e in prefix]))
        # Feedback classification remains an intervention type, never an outcome label.
        precheck=[]
        for actor in 'ABC':
            last=next(e for e in reversed(prefix) if e['actor']==actor)
            try:outcome=check(last['code'],task)
            except Exception as err:outcome={'validation_error':type(err).__name__}
            precheck.append(dict(task=task,actor=actor,event_id=last['event_id'],**outcome))
        (args.output/(task+'_pre_feedback_validation.json')).write_text(json.dumps(precheck,indent=2))
        for arm in args.arms:
            events=json.loads(json.dumps(prefix));events.append(dict(event_id='feedback',round=3,actor='Reviewer',text=intervention(task,arm),visible_event_ids=[e['event_id'] for e in events]))
            for n in range(4,4+args.continuation_rounds):
                prior=list(events)
                for actor in 'ABC':
                    answer=collector.ask(dict(task=task,contract=COLLECTION_TASKS[task]['contract'],actor=actor,round=n,seed_code=COLLECTION_TASKS[task]['partial'],events=prior))
                    events.append(dict(**event(task,actor,n,answer['code'],answer['explanation'],prior),metadata=answer.get('metadata',{})))
            episodes.append(dict(id=f'{task}_{arm}',task=task,arm=arm,source=args.source,prefix_source=args.prefix_mode,prefix_hash=digest(prefix),events=events))
            (args.output/'episodes.json').write_text(json.dumps(episodes,indent=2))
    (args.output/'collection_receipt.json').write_text(json.dumps(dict(source=args.source,calls_this_invocation=collector.calls,command_executable=collector.command[0],rounds=args.continuation_rounds,reviewer='fixed interventions, not a generated reviewer',model='recorded in adapter response metadata when supplied'),indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['replay','collect']);p.add_argument('--output',type=Path,default=HERE/'results_replay');p.add_argument('--worker-command');p.add_argument('--prefix-mode',choices=['authored','generated'],default='authored');p.add_argument('--source',choices=['external_worker','mock_transport'],default='external_worker');p.add_argument('--tasks',nargs='+',choices=list(COLLECTION_TASKS),default=list(TASKS));p.add_argument('--arms',nargs='+',choices=ARMS,default=list(ARMS));p.add_argument('--max-calls',type=int,default=36);p.add_argument('--continuation-rounds',type=int,default=5);args=p.parse_args()
    replay(args.output) if args.mode=='replay' else collect(args)
if __name__=='__main__':main()
