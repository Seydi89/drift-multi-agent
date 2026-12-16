#!/usr/bin/env python3
"""Matched multi-question collection. Keys stay offline except declared partial hints."""
import argparse,copy,getpass,hashlib,json,os,random,socket,time,uuid
from pathlib import Path
import swarm
ROOT=Path(__file__).resolve().parent
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def make_plan(protocol='strict',repeats=1,budget=5.0,order_seed=17):
 if protocol not in {'natural','feedback','strict','reviewer_comparison'}:raise ValueError('Unknown protocol')
 if repeats<1 or budget<=0:raise ValueError('Positive repeat count and budget required')
 config=swarm.load_config(ROOT/'config.json');config['max_batch_cost_usd']=budget
 catalog=json.loads((ROOT/'tasks/catalog.json').read_text());keys={x['task_id']:x for x in json.loads((ROOT/'tasks/answer_keys.json').read_text())}
 rng=random.Random(order_seed);blocks=[]
 for rep in range(1,repeats+1):
  for t in catalog:
   task=json.loads((ROOT/t['path']).read_text());task={k:task[k] for k in ['id','question','source']};jobs=[]
   policies=['independent_first_round','shared_sequential']
   variants=policies if protocol in {'natural','strict'} else (['ordinary','reference_hint'] if protocol=='feedback' else [p+'__'+r for p in policies for r in ['original','strict_v2']])
   for variant in variants:
    c=copy.deepcopy(config);c['initial_policy']=variant if protocol in {'natural','strict'} else (variant.split('__')[0] if protocol=='reviewer_comparison' else 'independent_first_round')
    c['stop_on_reviewer_acceptance']=protocol=='natural'
    c['review_procedure']='strict_v2' if protocol=='strict' else (variant.split('__')[1] if protocol=='reviewer_comparison' else 'original')
    # The feedback comparison shares the same 24-round observation horizon.
    if variant=='reference_hint':c['reference_hint']={'id':'reference_hint_1','text':keys[t['id']]['reference_hint'],'source':'analyst_curated_partial_reference_hint','available_from_round':4}
    cell=f"{t['id']}_{variant}_rep{rep:02d}";block=f"{t['id']}_rep{rep:02d}"
    c['experiment']={'protocol':protocol,'cell_id':cell,'block_id':block,'replicate':rep,'variant':variant,'provider_random_seed':None,'matched_randomness':False}
    jobs.append({'cell_id':cell,'block_id':block,'task':task,'config':c,'task_sha256':digest(task)})
   rng.shuffle(jobs);blocks.append(jobs)
 rng.shuffle(blocks)
 return {'version':1,'protocol':protocol,'budget_usd':budget,'order_seed':order_seed,'repeats':repeats,'jobs':[j for b in blocks for j in b],'answer_key_in_plan':False,'reference_hint_in_plan':protocol=='feedback','estimated_cost_is_not_provider_spend_limit':True}
def previous_cost(folder):
 """Conservatively reconcile interrupted calls; never replay a started cell."""
 path=folder/'summary.json'
 if path.exists():
  s=json.loads(path.read_text())
  recorded=[json.loads(l) for l in (folder/'events.jsonl').read_text().splitlines()] if (folder/'events.jsonl').exists() else []
  known_ids={e['event_id'] for e in recorded}
  request_ids={p.stem.split('_')[0] for p in folder.glob('*_request.json')}
  if s.get('events',0)==len(recorded) and request_ids.issubset(known_ids):
   return s.get('cost_usd',0)+s.get('unknown_call_reserved_usd',0),s.get('stop_reason','unknown')
 spent=0.;known=set();events=folder/'events.jsonl'
 if events.exists():
  for line in events.read_text().splitlines():
   e=json.loads(line);spent+=e['cost_usd'];known.add(e['event_id'])
 for request in folder.glob('*_request.json'):
  r=json.loads(request.read_text())
  if r['event_id'] not in known:spent+=r['estimated_reserved_usd']
 return spent,'interrupted_not_replayed'
def run_plan(plan,study,dry_run=False,limit=None,client=None,resume=False,continue_audit_stops=False):
 study=Path(study)
 if continue_audit_stops and not resume:raise ValueError('Audit continuation requires --resume')
 if resume:
  saved=json.loads((study/'plan.json').read_text());assert digest(saved)==digest(plan),'Plan changed'
  assert json.loads((study/'study_manifest.json').read_text())['dry_run']==dry_run,'Cannot mix fixtures and live runs'
 else:
  study.mkdir(parents=True,exist_ok=False);swarm.write_json(study/'plan.json',plan)
  swarm.write_json(study/'study_manifest.json',{'version':1,'plan_sha256':digest(plan),'dry_run':dry_run,'fixture_outputs_are_not_research_data':dry_run,'key_saved':False,'created_unix':time.time()})
 lock=study/'.running';fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 os.write(fd,json.dumps({'pid':os.getpid(),'host':socket.gethostname()}).encode());os.close(fd)
 try:
  client=client or (swarm.DryClient() if dry_run else swarm.APIClient());rows=[];spent=0.;executed=0
  # Include *all* existing starts before assigning money to new calls.
  for j in plan['jobs']:
   folder=study/j['cell_id']
   if folder.exists():cost,status=previous_cost(folder);spent+=cost;rows.append({'cell_id':j['cell_id'],'status':status,'cost_including_unknown_reserve':cost,'previously_started':True})
  existing={r['cell_id'] for r in rows}
  for j in plan['jobs']:
   old=next((r for r in rows if r['cell_id']==j['cell_id']),None)
   continue_cell=bool(old and continue_audit_stops and old['status']=='invalid_review_audit')
   if j['cell_id'] in existing and not continue_cell:continue
   if limit is not None and executed>=limit:break
   if spent>=plan['budget_usd']:break
   config=copy.deepcopy(j['config']);config['max_batch_cost_usd']=plan['budget_usd']
   prior_cost=old['cost_including_unknown_reserve'] if continue_cell else 0
   s=swarm.run_episode(j['task'],config,study/j['cell_id'],client,'swarm',spent-prior_cost,dry_run,resume=continue_cell)
   cost=s['cost_usd']+s['unknown_call_reserved_usd'];spent+=cost-prior_cost;executed+=1
   row={'cell_id':j['cell_id'],'status':s['stop_reason'],'cost_including_unknown_reserve':cost,
       'previously_started':continue_cell,'continued_audit_stop':continue_cell}
   if continue_cell:rows[rows.index(old)]=row
   else:rows.append(row)
   print('Stop reason:',j['cell_id'],s['stop_reason'],'Audit failures:',s.get('review_audit_failure_count',0),flush=True)
   swarm.write_json(study/'study_summary.json',{'requested_cells':len(plan['jobs']),'started_cells':len(rows),'cost_including_unknown_reserve':spent,'cells':rows,'dry_run':dry_run})
   if s['stop_reason'] in ['batch_cost_budget','api_error','missing_usage','invalid_output','invalid_acceptance','invalid_review_audit']:break
  missing=[j['cell_id'] for j in plan['jobs'] if j['cell_id'] not in {r['cell_id'] for r in rows}]
  summary={'requested_cells':len(plan['jobs']),'started_cells':len(rows),'unstarted_cells':missing,'cost_including_unknown_reserve':spent,'cells':rows,'dry_run':dry_run,'all_cells_started':not missing}
  swarm.write_json(study/'study_summary.json',summary);return summary
 finally:lock.unlink(missing_ok=True)
def unlock(study):
 p=study/'.running';info=json.loads(p.read_text())
 if info['host']!=socket.gethostname():raise ValueError('Lock belongs to another host; check that process before removing it')
 try:os.kill(info['pid'],0)
 except ProcessLookupError:p.unlink();return
 raise ValueError('Collector process is still running; lock retained')
def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
 a=sub.add_parser('plan');a.add_argument('--protocol',choices=['natural','feedback','strict','reviewer_comparison'],default='strict');a.add_argument('--repeats',type=int,default=1);a.add_argument('--budget',type=float,default=5);a.add_argument('--order-seed',type=int,default=17);a.add_argument('--out',type=Path,default=ROOT/'plans/strict.json')
 a=sub.add_parser('run');a.add_argument('--plan',type=Path,default=ROOT/'plans/strict.json');a.add_argument('--resume',type=Path);a.add_argument('--out',type=Path,default=ROOT/'runs');a.add_argument('--dry-run',action='store_true');a.add_argument('--ask-key',action='store_true');a.add_argument('--limit',type=int)
 a.add_argument('--continue-audit-stops',action='store_true',help='Continue fully receipted fixed-horizon audit stops without replaying saved events')
 a=sub.add_parser('unlock');a.add_argument('study',type=Path)
 args=p.parse_args()
 if args.action=='plan':
  plan=make_plan(args.protocol,args.repeats,args.budget,args.order_seed);args.out.parent.mkdir(parents=True,exist_ok=True);swarm.write_json(args.out,plan);print('Plan:',args.out,'Cells:',len(plan['jobs']),'Global estimated-cost cap: $',plan['budget_usd']);return
 if args.action=='unlock':unlock(args.study);return
 if args.limit is not None and args.limit<1:p.error('--limit must be positive')
 if args.continue_audit_stops and not args.resume:p.error('--continue-audit-stops requires --resume')
 plan=json.loads((args.resume/'plan.json' if args.resume else args.plan).read_text())
 if not args.dry_run:
  if args.ask_key and not os.environ.get('OPENAI_API_KEY'):os.environ['OPENAI_API_KEY']=getpass.getpass('OpenAI API key (hidden): ')
  if not os.environ.get('OPENAI_API_KEY'):p.error('Provide a key via --ask-key or environment; never put it in a plan')
  import tiktoken
 study=args.resume or args.out/('study_'+time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
 result=run_plan(plan,study,args.dry_run,args.limit,resume=bool(args.resume),continue_audit_stops=args.continue_audit_stops);print('Saved:',study);print('Started:',result['started_cells'],'/',result['requested_cells'],'Cost including unknown reserves: $',result['cost_including_unknown_reserve'])
 if not result['all_cells_started']:print('Incomplete matrix; inspect study_summary.json before comparisons.')
if __name__=='__main__':main()
