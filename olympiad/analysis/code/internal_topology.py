"""Fixed-history internal PH, same cosine dissimilarities for Dowker and Rips."""
import json,csv,itertools,collections,time
import numpy as np
import geometry_ml as g
import higher_order as h
R=g.R;O=R/'results_internal_topology';WIDTHS=[3,6,9,12]
def rips_filtration(C):
 C=np.asarray(C,float);F={(i,):0. for i in range(len(C))}
 for i,j in itertools.combinations(range(len(C)),2):F[i,j]=float(C[i,j])
 for i,j,k in itertools.combinations(range(len(C)),3):F[i,j,k]=float(max(C[i,j],C[i,k],C[j,k]))
 return F

def summary(D,n):
 finite=[(b,d) for b,d in D['1'] if d is not None];life=[d-b for b,d in finite];sh=h.barcode_shape(D['1'],n,1)
 return dict(H1_bars=len(finite),essential_H1=sum(d is None for b,d in D['1']),H1_total_lifetime=sum(life),H1_max_lifetime=max(life,default=0),H1_entropy=None if not np.isfinite(sh[2]) else float(sh[2]),H1_dominance=None if not np.isfinite(sh[3]) else float(sh[3]),H0_finite_bars=sum(d is not None for b,d in D['0']))
def snapshots(run):
 own=collections.defaultdict(list);reviews=[];current=[]
 for e in run['events']:
  if e['actor']=='Reviewer':reviews.append(e);continue
  own[e['actor']].append(e);current.append(e)
  if len(current)==3:
   assert len({v['actor'] for v in current})==3
   yield e['round'],{a:v.copy() for a,v in own.items()},reviews.copy();current=[]
def main():
 O.mkdir(exist_ok=True);start=time.time();runs=g.a.load_study(R/'data/study');vec=g.load_vectors();rows=[];diagrams=[];curves=[];receipts=[];memo={}
 def topology(texts,construction):
  key=(tuple(texts),construction)
  if key not in memo:
   C=g.a.distance(vec(texts),vec(texts));np.fill_diagonal(C,0.);F=g.sm.filtration(list(range(len(texts))),C) if construction=='Dowker' else rips_filtration(C);memo[key]=g.sm.persistence(F)
  return memo[key]
 for run in runs:
  eventmap={e['event_id']:e for e in run['events']};task=run['task']['id'].split('_')[-1]
  for n,own,reviews in snapshots(run):
   for actor in [*g.ACTORS,'reviewer','team']:
    history=reviews if actor=='reviewer' else own.get(actor,[])
    widths=[3,6] if actor in ['team','reviewer'] else WIDTHS
    for width in widths:
     if actor=='team':
      if not all(len(own[a])>=width for a in g.ACTORS):continue
      events=[e for a in g.ACTORS for e in own[a][-width:]]
     else:
      if len(history)<width:continue
      events=history[-width:]
     texts=[g.a.text(e) for e in events];base=dict(run_id=run['id'],round=n,actor=actor,history_per_actor=width,vertices=len(texts))
     for construction in ['Dowker','Rips']:
      D=topology(texts,construction);rows.append(dict(**base,construction=construction,**summary(D,len(texts))));diagrams.append(dict(**base,construction=construction,diagram=D))
      curves.append(dict(**base,construction=construction,H0=g.p.betti_curve(D,0).tolist(),H1=g.p.betti_curve(D,1).tolist()))
     # Anchors stay separate from internal topology and are visible at this snapshot.
     if actor in g.ACTORS:
      last=own[actor][-1];visible=[eventmap[i] for i in last['visible_event_ids'] if eventmap[i]['actor']=='Reviewer'];rv=visible[-1] if visible else None
      for anchor,ws in [('question',g.a.units(run['task']['question'])),('obligations',g.a.OBLIGATIONS[task]),('reviewer',g.a.review_segments(rv) if rv else [])]:
       if not ws:continue
       key=(tuple(texts),'anchor',tuple(ws))
       if key not in memo:memo[key]=g.sm.persistence(g.sm.filtration(list(range(len(texts))),g.a.distance(vec(texts),vec(ws))))
       D=memo[key];diagrams.append(dict(**base,construction='anchor_'+anchor,diagram=D));rows.append(dict(**base,construction='anchor_'+anchor,**summary(D,len(texts))))
      receipts.append(dict(**base,worker_event_ids=[e['event_id'] for e in events],reference_event_id=last['event_id'],reviewer_event_id=rv['event_id'] if rv else None,events_sha256=run['events_sha256']))
 g.a.writecsv(O/'snapshot_metrics.csv',rows);(O/'diagrams.json').write_text(json.dumps(diagrams));(O/'curves.json').write_text(json.dumps(curves));(O/'visibility_receipts.json').write_text(json.dumps(receipts,indent=2))
 aggregates=[]
 for actor in [*g.ACTORS,'team','reviewer']:
  widths=[3,6] if actor in ['team','reviewer'] else WIDTHS
  for width in widths:
   for construction in ['Dowker','Rips']:
    for population in ['available','matched_end12']:
     rr=[r for r in rows if r['actor']==actor and r['history_per_actor']==width and r['construction']==construction and (population=='available' or (actor!='reviewer' and r['round']>=12))]
     if not rr:continue
     aggregates.append(dict(actor=actor,width=width,construction=construction,population=population,snapshots=len(rr),runs=len({r['run_id'] for r in rr}),nonempty_H1=sum(r['H1_bars']>0 for r in rr),mean_total_lifetime=float(np.mean([r['H1_total_lifetime'] for r in rr])),max_lifetime=max(r['H1_max_lifetime'] for r in rr)))
 g.a.writecsv(O/'aggregates.csv',aggregates)
 # Fixed choices, selected after calculation by geometry only.
 reps=[]
 for construction in ['Dowker','Rips']:
  eligible=[r for r in rows if r['actor'] in g.ACTORS and r['construction']==construction and r['history_per_actor']>=6]
  reps.append(dict(reason='largest internal H1 lifetime: '+construction,**max(eligible,key=lambda r:r['H1_max_lifetime'])))
 (O/'representatives.json').write_text(json.dumps(reps,indent=2));report(aggregates,rows,reps);plot(aggregates);print(json.dumps(reps,indent=2));print('Completed in',round(time.time()-start,1),'seconds')
def report(aggregates,rows,reps):
 lines=['# Internal topology with longer fixed histories','', 'Within each agent, last 3/6/9/12 full contribution messages are points. Dowker uses the points as their own witnesses; Rips uses the identical full-dimensional cosine-cost matrix, with edge birth at pair cost and triangle birth at the maximum edge cost. No PCA is applied before PH. All vertices, edges and triangles are retained: exact H0/H1 barcodes, not sampled-grid loop detection. No lifetime cutoff beyond the existing numerical 1e-10 zero-bar tolerance.', '', 'Team control uses last 3/6 messages per worker (9/18 total vertices); reviewer control uses last 3/6 available review messages. Reviewer feedback at the current round is excluded until subsequent workers have seen it. Current question/obligation/latest-visible-reviewer anchor relations remain separate. Comparing an old worker message to the current visible reviewer is a reference-frame measurement, not a claim that this reviewer was visible when that older message was written.', '', 'Fixed history lengths were chosen before results, not adjusted until loops appear. Available-window comparisons have different endpoints; matched_end12 restricts worker/team comparisons to identical completed endpoints at round 12 onward. Reviewer comparisons cannot use this restriction to match six reviews and are reported only with their available population. Overlapping snapshots and repeated messages are not independent observations.', '', '## Matched worker histories','', '| Agent | Messages | Construction | Snapshots | With finite H1 | Mean total lifetime | Longest lifetime |','|---|---:|---|---:|---:|---:|---:|']
 for r in aggregates:
  if r['actor'] in g.ACTORS and r['population']=='matched_end12':lines.append(f"| {r['actor']} | {r['width']} | {r['construction']} | {r['snapshots']} | {r['nonempty_H1']} | {r['mean_total_lifetime']:.5f} | {r['max_lifetime']:.5f} |")
 lines+=['', '## What this distinguishes','', 'Three-vertex Rips cannot have positive-lifetime H1: its triangle arrives with its final edge. Three-point symmetric, diagonal-zero self-witness Dowker also cannot: sorted pair costs x≤y≤z give edge births x,y,y and triangle birth y. Enlarging histories removes this restriction, but does not ensure holes appear in the observed data.', '', 'The six-point ring unit test produces H1 [0.2,1.0) under self-witness Dowker. A four-point ring produces H1 [0.2,1.0) under Rips. These mathematical fixtures check the machinery; they are not added to the real dataset or used to select a construction. A zero H1 result therefore means no hole under the chosen observation model, not proven reasoning collapse or an absent conversational cycle.', '', 'Magnitude and other existing channels are unchanged. This experiment addresses internal PH observability; no new behavioral labels, cluster tuning, paid calls or NN training occurs. Cosine cost is a dissimilarity and need not satisfy the triangle inequality; Rips is still a well-defined nested clique filtration. No claim of standard metric-space stability bounds for this cost is made.', '', '## Largest geometry-selected examples','']
 for r in reps:lines.append(f"- {r['reason']}: {r['run_id']} / {r['actor']} / round {r['round']} / {r['history_per_actor']} messages; longest H1 lifetime {r['H1_max_lifetime']:.6f}.")
 (R/'INTERNAL_TOPOLOGY_RESULTS.md').write_text('\n'.join(lines)+'\n')
def plot(aggregates):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,3,figsize=(11,3.7),sharey=True)
 for actor,ax in zip(g.ACTORS,axes):
  for construction,color in [('Dowker','#00897b'),('Rips','#3949ab')]:
   rs=[r for r in aggregates if r['actor']==actor and r['construction']==construction and r['population']=='matched_end12'];ax.plot([r['width'] for r in rs],[r['nonempty_H1']/r['snapshots'] for r in rs],'o-',label=construction,color=color)
  ax.set_title('Agent '+actor);ax.set_xticks(WIDTHS);ax.set_xlabel('Recent messages');ax.grid(alpha=.2);ax.set_ylim(-.03,1.03)
 axes[0].set_ylabel('Fraction of snapshots with finite H1');axes[-1].legend();fig.suptitle('Same round endpoints, no PCA or scale tuning');fig.tight_layout();fig.savefig(O/'internal_comparison.png',dpi=160);plt.close(fig)
if __name__=='__main__':main()
