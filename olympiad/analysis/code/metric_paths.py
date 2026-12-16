"""Describe metric-state residence, returns and actor/anchor trajectories."""
import json,csv,collections,itertools
import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score
import geometry_ml as g
import profile_clusters as p
R=g.R;O=R/'results_metric_paths'
def integrate(v,family='cost'):
 w=p.quadrature(np.log(g.sm.SCALES)) if family=='magnitude' else p.quadrature(p.COSTS)
 v=np.asarray(v,float)
 return float(v@w) if np.isfinite(v).all() else None
def movement(v,family='cost'):
 z=integrate(np.asarray(v)**2,family);return None if z is None else float(np.sqrt(z))
def path_description(rounds,labels):
 if not len(labels):return {'spells':[],'returns':[]}
 spells=[];start=0
 for i in range(1,len(labels)+1):
  if i==len(labels) or labels[i]!=labels[start] or rounds[i]!=rounds[i-1]+1:
   spells.append(dict(state=int(labels[start]),start_round=int(rounds[start]),end_round=int(rounds[i-1]),observed_endpoints=i-start,left_truncated=start==0,right_censored=i==len(labels)));start=i
 seen={};returns=[]
 for i,s in enumerate(spells):
  state=s['state']
  if i and s['start_round']!=spells[i-1]['end_round']+1:seen={}
  if state in seen:returns.append(dict(state=state,leave_round=spells[seen[state]]['end_round'],return_round=s['start_round'],intervening_states=[x['state'] for x in spells[seen[state]+1:i]]))
  seen[state]=i
 return dict(spells=spells,returns=returns)
def actor_delta(cache,run,start,end,actor):
 z0=cache[run,start];z1=cache[run,end];parts=[];weights=[]
 selected=[k for k in sorted(z0) if len(k.split('|'))>1 and k.split('|')[1]==actor and '|peer_' not in k]
 counts=collections.Counter(k.split('|')[0] for k in selected)
 for key in selected:
  family=key.split('|')[0];v=z1[key]-z0[key];w=p.quadrature(np.log(g.sm.SCALES)) if family=='magnitude' else p.quadrature(p.COSTS)
  parts.extend(v);weights.extend(w/counts[family])
 return np.array(parts),np.array(weights)
def coordination(deltas,weights):
 # Only coordinates observed for all actors; never turn a missing anchor into zero motion.
 D=np.asarray(deltas);mask=np.isfinite(D).all(0);D=D[:,mask];w=weights[mask]
 if not D.size:return dict(cancellation=None,activity=None,pair_cosines={})
 norm=lambda x:float(np.sqrt(np.sum(x*x*w)))
 norms=[norm(d) for d in D];total=sum(norms);pair={}
 for i,j in itertools.combinations(range(3),2):
  denom=norms[i]*norms[j];pair[g.ACTORS[i]+g.ACTORS[j]]=float(np.sum(D[i]*D[j]*w)/denom) if denom>1e-12 else None
 return dict(cancellation=1-norm(D.sum(0))/total if total>1e-12 else None,activity=total/3,pair_cosines=pair)
def alignment(reference,predicted):
 labels=sorted(set(reference)|set(predicted));C=np.array([[sum((reference==i)&(predicted==j)) for j in labels] for i in labels]);ii,jj=linear_sum_assignment(-C)
 lookup={labels[j]:labels[i] for i,j in zip(ii,jj)};return np.array([lookup[x] for x in predicted])
def main():
 O.mkdir(exist_ok=True)
 saved=json.loads((g.O/'round_channels.json').read_text());cache={(r['run_id'],r['round']):{k:np.array(v,float) for k,v in r.items() if k not in ['run_id','round']} for r in saved}
 with (R/'results/temporal_pair_support.csv').open() as f:support=list(csv.DictReader(f))
 rows,X,names,w=g.segments(cache,support,mode='levels');state=np.load(g.O/'levels_model.npz');L=g.predict_frozen(X,state)+1
 state_lookup={(r['run_id'],r['end_round']):int(l) for r,l in zip(rows,L)}
 paths=[];spells=[];returns=[];windows=[];controls=[];fits=[]
 for run in sorted({r['run_id'] for r in rows}):
  seq=[(r,l) for r,l in zip(rows,L) if r['run_id']==run];rounds=[r['end_round'] for r,l in seq];labels=[int(l) for r,l in seq];desc=path_description(rounds,labels)
  rr=[r for r in rows if r['run_id']==run]
  paths.append(dict(run_id=run,states=labels,rounds=rounds,longest_observed_residence=max(s['observed_endpoints'] for s in desc['spells']),state_changes=len(desc['spells'])-1,returns=len(desc['returns'])))
  spells.extend([dict(run_id=run,**s) for s in desc['spells']]);returns.extend([dict(run_id=run,**r) for r in desc['returns']])
  # Path existence after subsampling disjoint three-round segments, no adjacency assumption.
  indices=list(range(0,len(seq),3));sub=[int(labels[i]) for i in indices];compressed=[v for i,v in enumerate(sub) if i==0 or v!=sub[i-1]]
  controls.append(dict(run_id=run,control='nonoverlapping_stride3',state_changes=len(compressed)-1,returns=len(compressed)-len(set(compressed)),sampled_states=sub))
 for r in rows:
  run=r['run_id'];start=r['start_round'];end=r['end_round'];z0=cache[run,start];z1=cache[run,end]
  ds=[actor_delta(cache,run,start,end,actor) for actor in g.ACTORS];cc=coordination([v for v,w in ds],ds[0][1]);out=dict(**r,state=state_lookup[run,end],joint_actor_activity=cc['activity'],actor_cancellation=cc['cancellation'])
  for pair,val in cc['pair_cosines'].items():out['direction_cosine_'+pair]=val
  acts=[]
  for actor,(v,weights) in zip(g.ACTORS,ds):
   mask=np.isfinite(v);out[actor+'_activity']=float(np.sqrt(np.sum(v[mask]**2*weights[mask])))
   acts.append(out[actor+'_activity']);d=z1['magnitude|'+actor+'|own']-z0['magnitude|'+actor+'|own'];out[actor+'_own_magnitude_net']=integrate(d,'magnitude')
  out['most_moving_actor']=g.ACTORS[int(np.argmax(acts))] if max(acts)>1e-12 else None
  out['team_magnitude_net']=integrate(z1['magnitude|team']-z0['magnitude|team'],'magnitude')
  out['team_magnitude_movement']=movement(z1['magnitude|team']-z0['magnitude|team'],'magnitude')
  for channel in ['team|question','team|obligations','team|reviewer']+[actor+'|'+panel for actor in g.ACTORS for panel in ['question','reviewer','teammates']]:
   key='Dowker|'+channel;delta=z1[key]-z0[key]
   out[channel+'_support_net']=integrate(delta);out[channel+'_support_loss']=integrate(np.maximum(-delta,0));out[channel+'_support_gain']=integrate(np.maximum(delta,0))
  for who in [*g.ACTORS,'team','reviewer']:
   for dim in ['H0','H1']:
    key=f'PH|{who}|internal|{dim}';out[key+'_movement']=movement(z1[key]-z0[key])
  # Per-round activity determines first metric movement in the segment, not causal attribution.
  onset={}
  for actor in g.ACTORS:
   onset[actor]=None
   for n in range(start+1,end+1):
    v,ww=actor_delta(cache,run,n-1,n,actor);finite=np.isfinite(v)
    if np.sum(v[finite]**2*ww[finite])>1e-20:onset[actor]=n;break
  known=[v for v in onset.values() if v is not None];first=min(known) if known else None
  out['first_moving_actors']=','.join(actor for actor in g.ACTORS if first is not None and onset[actor]==first);out['first_movement_round']=first
  windows.append(out)
 # Refit states at different durations and in whole-run holdouts, then align identities.
 for width in [4,6]:
  rr,Y,nn,ww=g.segments(cache,support,width=width,mode='levels');fit=g.GeometryModel().fit(Y,ww,rr);pred=fit.predict(Y)+1;ref=np.array([state_lookup[r['run_id'],r['end_round']] for r in rr]);pred=alignment(ref,pred)
  for run in sorted({r['run_id'] for r in rr}):
   ids=[i for i,r in enumerate(rr) if r['run_id']==run];desc=path_description([rr[i]['end_round'] for i in ids],pred[ids]);fits.append(dict(run_id=run,control='width'+str(width),ARI=float(adjusted_rand_score(ref[ids],pred[ids])) if len(set(ref[ids]))>1 and len(set(pred[ids]))>1 else None,changes=len(desc['spells'])-1,returns=len(desc['returns']),longest=max(s['observed_endpoints'] for s in desc['spells'])))
 for run in sorted({r['run_id'] for r in rows}):
  train=np.array([r['run_id']!=run for r in rows]);fit=g.GeometryModel().fit(X[train],w,[r for r,b in zip(rows,train) if b]);pred=fit.predict(X)+1
  aligned_train=alignment(L[train],pred[train]);mapping={int(a):int(b) for a,b in zip(pred[train],aligned_train)};held=np.array([mapping[int(x)] for x in pred[~train]])
  rr=[r for r,b in zip(rows,train) if not b];desc=path_description([r['end_round'] for r in rr],held)
  fits.append(dict(run_id=run,control='held_run_frozen_training_states',ARI=float(adjusted_rand_score(L[~train],held)) if len(set(L[~train]))>1 and len(set(held))>1 else None,changes=len(desc['spells'])-1,returns=len(desc['returns']),longest=max(s['observed_endpoints'] for s in desc['spells'])))
 a=g.a;a.writecsv(O/'paths.csv',paths);a.writecsv(O/'spells.csv',spells);a.writecsv(O/'returns.csv',returns);a.writecsv(O/'window_dynamics.csv',windows);a.writecsv(O/'nonoverlap_controls.csv',controls);a.writecsv(O/'refit_path_controls.csv',fits)
 # Rank representatives without imposing alarm cutoffs or selecting by correctness.
 reps=[]
 def pick(reason,records,key):
  valid=[r for r in records if key(r) is not None and np.isfinite(key(r))]
  if valid:reps.append(dict(reason=reason,**max(valid,key=key)))
 pick('longest residence',paths,lambda r:r['longest_observed_residence'])
 pick('most repeated state returns',paths,lambda r:r['returns'])
 pick('strongest question-support loss',windows,lambda r:r['team|question_support_loss'])
 # Prioritize actual opposing activity, rather than high cancellation from tiny motion.
 pick('opposing actor movement',windows,lambda r:None if r['actor_cancellation'] is None else r['actor_cancellation']*r['joint_actor_activity'])
 pick('largest actor activity',windows,lambda r:r['joint_actor_activity'])
 (O/'representatives.json').write_text(json.dumps(reps,indent=2));(O/'summary.json').write_text(json.dumps(paths,indent=2));report(paths,spells,returns,controls,fits,reps)
 plot(paths,windows);print(json.dumps(paths,indent=2));print('Representative selections:',[(r['reason'],r['run_id'],r.get('end_round')) for r in reps])
def report(paths,spells,returns,controls,fits,reps):
 lines=['# Paths through metric states','', 'Primary state sequence applies the frozen level-profile PCA model from the preceding geometry-only ML experiment. It is a descriptive model fitted on all eight runs, not a prospectively validated online detector. Separate held-run models below are trained without their evaluated run. No answers, progress labels, repetition scores or text-size features define the states or dynamics.',
  '', '| Run | State changes | Returns after leaving | Longest observed residence |','|---|---:|---:|---:|']
 for r in paths:lines.append(f"| {r['run_id']} | {r['state_changes']} | {r['returns']} | {r['longest_observed_residence']} |")
 lines+=['', 'Residence counts consecutive segment endpoints in the same state. Return means revisiting a previously occupied state after leaving, after collapsing adjacent identical labels. Neither is proof of a reasoning loop or failure. All final spells are right-censored by collection ending; initial spells are left-truncated because the state sequence begins at round 5. The segments overlap, so residence is checked after stride-three subsampling of disjoint segments.',
  '', '| Run | Changes in disjoint segments | Returns in disjoint segments |','|---|---:|---:|']
 for r in controls:lines.append(f"| {r['run_id']} | {r['state_changes']} | {r['returns']} |")
 lines+=['','## Geometry dynamics','', 'Each three-round segment retains own-agent and team magnitude-profile changes, question/obligation/reviewer/teammate support gains and losses over the full cost filtration, and within-agent/team/reviewer PH-curve movement. Gain/loss integrates positive/negative coordinate changes; simultaneous gains and losses at different costs are retained. PH movement is a weighted distance between Betti curves, not a Wasserstein barcode distance.',
  '', 'Actor coordination compares naturally weighted changes of corresponding magnitude, support and PH channels. Individual peer-specific channels are excluded only from this direction comparison because their role identities differ; they remain inputs to the state model. Pair direction cosines use coordinates observed for all agents. Negative values mean opposing movement in metric space, not semantic disagreement.',
  '', 'Cancellation = 1 - norm(sum of actor-change vectors)/sum of their norms. It is undefined when all changes are zero. It quantifies cancellation in matched actor channels, not an identity decomposing team magnitude. Activity-weighted cancellation ranks opposing-movement examples without a detection threshold. First moving actors are the earliest nonzero metric changes between completed-round snapshots, with ties retained; numerical tolerance is not an alarm cutoff. The temporal resolution cannot establish who changed first within a round or causal influence.',
  '', '## Path sensitivity controls','', '| Run | Control | Changes | Returns | Longest |','|---|---|---:|---:|---:|']
 for r in fits:lines.append(f"| {r['run_id']} | {r['control']} | {r['changes']} | {r['returns']} | {r['longest']} |")
 lines+=['', 'Width controls refit states and align arbitrary group IDs using common endpoints for descriptive comparison. Held-run controls refit preprocessing/PCA/centroids on the other runs and align state IDs using training endpoints only. These are stability checks, not ground-truth behavior scores.',
  '', 'representatives.json ranks examples for residence, returns, question-support loss, opposing movement and activity using the metrics only. These rankings do not automatically label drift. The same path may represent several patterns. Source interpretation is kept separate; no thresholds or behavior labels are fitted here.']
 (R/'METRIC_PATH_RESULTS.md').write_text('\n'.join(lines)+'\n')
def plot(paths,windows):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(8,1,figsize=(11,12),sharex=True)
 for ax,path in zip(axes,paths):
  ax.step(path['rounds'],path['states'],where='mid',color='#3949ab');ax.scatter(path['rounds'],path['states'],s=13,color='#3949ab');ax.set_yticks([1,2,3]);ax.set_ylim(.7,3.3)
  ax.set_title(path['run_id'].replace('olympiadbench_','').replace('_rep01',''),loc='left',fontsize=9);ax.grid(alpha=.2)
 axes[-1].set_xlabel('Completed round endpoint (three-round segments)');fig.suptitle('Metric states over time — descriptive, not behavior labels');fig.tight_layout();fig.savefig(O/'state_paths.png',dpi=150);plt.close(fig)
if __name__=='__main__':main()
