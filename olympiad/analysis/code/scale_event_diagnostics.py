"""Interpretation controls only; no extra classifier input features."""
import collections,csv,json
import numpy as np
from sklearn.metrics import adjusted_rand_score
import scale_calibration as s
import reviewer_events as e

def read_csv(path):
    with path.open() as f:return list(csv.DictReader(f))

def load_scale_cache(tag):
    cache={(z['run_id'],z['round']):{k:np.array(v) for k,v in z.items() if k not in ['run_id','round']}
           for z in json.loads((s.O/f'{tag}_channels.json').read_text())}
    support=[dict(run_id=z['run_id'],round=int(z['round']),pair=z['pair'],threshold=float(z['threshold']),
                  cosine_cost=float(z['cosine_cost']),consecutive_supported_rounds=int(z['consecutive_supported_rounds']))
             for z in read_csv(s.O/f'{tag}_support.csv')]
    return cache,support

def main():
    assignments=read_csv(s.O/'assignments.csv');reset_controls=[];link_rows=[]
    for encoder in s.ENCODERS:
        for setting in ['raw','q90']:
            cache,support=load_scale_cache(encoder+'_'+setting);reset=[];streak=collections.defaultdict(int)
            grouped=collections.defaultdict(list)
            for row in support:
                key=row['run_id'],row['pair'],row['threshold'];r=dict(row)
                if r['round']>=12:
                    present=r['cosine_cost']<=r['threshold'];streak[key]=streak[key]+1 if present else 0
                    r['consecutive_supported_rounds']=streak[key];grouped[key].append(present)
                reset.append(r)
            for (run,pair,threshold),present in grouped.items():
                link_rows.append(dict(encoder=encoder,setting=setting,run_id=run,pair=pair,threshold=threshold,
                    late_observations=len(present),supported=sum(present),
                    late_on_off_changes=sum(a!=b for a,b in zip(present,present[1:]))))
            ref={(r['run_id'],int(r['end_round'])):int(r['cluster']) for r in assignments
                 if r['encoder']==encoder and r['setting']==setting and r['mode']=='both'}
            for control,support_values,omit in [('reset_streak_at_round12',reset,None),('omit_temporal',support,'temporal')]:
                rows,X,names,w=s.k.g.segments(cache,support_values,mode='both',omit=omit)
                L=s.k.g.GeometryModel().fit(X,w,rows).predict(X)
                reset_controls.append(dict(encoder=encoder,setting=setting,control=control,
                    ARI_full=float(adjusted_rand_score([ref[r['run_id'],r['end_round']] for r in rows],L))))
    s.k.g.a.writecsv(s.O/'late_link_diagnostics.csv',link_rows)
    s.k.g.a.writecsv(s.O/'late_streak_controls.csv',reset_controls)
    rates=read_csv(e.O/'rates.csv');run_rows=[]
    for encoder in s.ENCODERS:
        for setting in ['raw','q90']:
            rr=[r for r in rates if r['encoder']==encoder and r['setting']==setting]
            for rid in sorted({r['run_id'] for r in rr}):
                selected=[r for r in rr if r['run_id']==rid]
                run_rows.append(dict(encoder=encoder,setting=setting,run_id=rid,cases=len(selected),
                    mean_pre_movement=float(np.mean([float(r['pre_magnitude_rate']) for r in selected])),
                    mean_post_movement=float(np.mean([float(r['post_magnitude_rate']) for r in selected])),
                    mean_question_cost_change=float(np.mean([float(r['question_cost_change']) for r in selected]))))
    s.k.g.a.writecsv(e.O/'run_level_movement.csv',run_rows)
    coordination=[]
    for encoder in s.ENCODERS:
        rr=[r for r in rates if r['encoder']==encoder and r['setting']=='q90']
        groups=collections.defaultdict(list)
        for r in rr:groups[r['run_id'],r['review_event_id']].append(r)
        for (rid,rv),rs in groups.items():
            if len(rs)!=3:continue
            changes=[float(r['question_cost_change']) for r in rs]
            coordination.append(dict(encoder=encoder,run_id=rid,review_event_id=rv,
                opposing_question_proximity_changes=min(changes)<-1e-10 and max(changes)>1e-10,
                actor_changes={r['actor']:float(r['question_cost_change']) for r in rs}))
    (e.O/'opposing_agent_changes.json').write_text(json.dumps(coordination,indent=2))
    packets=json.loads((e.O/'source_packets.json').read_text());source_refs=[]
    for packet in packets:
        source_refs.append(dict(packet_id=packet['packet_id'],run_id=packet['run_id'],actor=packet['actor'],
            review_event_id=packet['review_event_id'],review_round=packet['review_round'],
            pre_event_id=packet['events'][2]['event']['event_id'],
            first_post_event_id=packet['events'][3]['event']['event_id'],last_post_event_id=packet['events'][-1]['event']['event_id']))
    (e.O/'source_references.json').write_text(json.dumps(source_refs,indent=2))
    runs=s.k.g.a.load_study(s.R/'data/study');cases,_=e.case_inventory(runs,6)
    eligible={(c['run']['id'],c['review']['event_id']) for c in cases};review_context=[]
    for run in runs:
        seen=set();seen_anchors=set();seen_parsed=set()
        for review in [v for v in run['events'] if v['actor']=='Reviewer']:
            text=s.k.g.a.text(review)
            anchor=tuple(s.k.g.a.review_segments(review));parsed=json.dumps(review['parsed'],sort_keys=True)
            review_context.append(dict(run_id=run['id'],review_event_id=review['event_id'],round=review['round'],
                decision=review['parsed']['decision'],eligible_event=(run['id'],review['event_id']) in eligible,
                exact_feedback_repeat_within_run=text in seen,
                exact_anchor_repeat_within_run=anchor in seen_anchors,
                exact_parsed_repeat_within_run=parsed in seen_parsed))
            seen.add(text);seen_anchors.add(anchor);seen_parsed.add(parsed)
    (e.O/'review_context_audit.json').write_text(json.dumps(review_context,indent=2))
    plot(run_rows)

def plot(run_rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    fig,axes=plt.subplots(1,2,figsize=(9,4),constrained_layout=True)
    colors={'1606':'tab:blue','1613':'tab:orange','1631':'tab:green','1659':'tab:red'}
    for ax,encoder in zip(axes,s.ENCODERS):
        rr=[r for r in run_rows if r['encoder']==encoder and r['setting']=='q90']
        for r in rr:
            task=r['run_id'].split('_')[1];marker='o' if 'independent' in r['run_id'] else '^'
            ax.scatter(r['mean_pre_movement'],r['mean_post_movement'],color=colors[task],marker=marker,s=55)
        high=max(max(r['mean_pre_movement'],r['mean_post_movement']) for r in rr)*1.1
        ax.plot([0,high],[0,high],color='gray',linestyle='--',linewidth=1)
        ax.set(xlim=(0,high),ylim=(0,high),title=encoder.upper()+' — calibrated',
               xlabel='Mean per-step profile movement before',ylabel='Mean per-step profile movement after')
    fig.suptitle('Each point is one run; two matched worker steps on each side of review')
    handles=[Line2D([],[],marker='o',linestyle='',color=color,label='Q'+task) for task,color in colors.items()]
    handles+=[Line2D([],[],marker=marker,linestyle='',color='black',label=label)
              for marker,label in [('o','Independent-first'),('^','Sequential')]]
    fig.legend(handles=handles,loc='outside lower center',ncol=6,frameon=False,fontsize=8)
    fig.savefig(e.O/'run_level_before_after.png',dpi=170);plt.close(fig)

if __name__=='__main__':main()
