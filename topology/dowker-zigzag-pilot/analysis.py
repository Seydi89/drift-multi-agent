"""Causal analysis reads conversations and fixed relations, never outcome labels."""
import argparse
import csv
import hashlib
import json
from itertools import combinations
from pathlib import Path
from zigzag import dowker, zigzag

BASE=Path(__file__).resolve().parent
WINDOW=6
CUTOFFS=(6,9,12,15)
CHANNELS=('addressing','proposing','maintaining','revising','clarifying')

def load_inputs():
    episodes=json.loads((BASE/'data/episodes.json').read_text())
    relation=json.loads((BASE/'relations.json').read_text())
    assert relation['window_messages']==WINDOW and tuple(relation['cutoffs'])==CUTOFFS
    return episodes,relation

def validate(episode, annotation):
    messages={m['turn']:m for m in episode['messages']}
    vertices=annotation['vertices']
    for v in vertices.values():
        assert v['turn'] in messages
        assert v['quote']==messages[v['turn']]['text']
    for row in annotation['responses']:
        t=row['turn']; assert t in messages and row['quote']==messages[t]['text']
        assert row['act'] in CHANNELS
        for member in row['members']:
            assert member in vertices and vertices[member]['turn']<=t
        assert row['justification'] and row['certainty'] in ('direct','context_inferred')

def ledger_at(annotation, cutoff, channel='addressing'):
    """Window selects response events. Older referred-to vertices remain admissible."""
    lower=max(3,cutoff-WINDOW+1)
    return {row['witness_id']:frozenset(row['members']) for row in annotation['responses']
            if lower<=row['turn']<=cutoff and (channel=='addressing' or row['act']==channel)}

def raw_summary(witnesses,k):
    vals=[set(x) for x in witnesses.values()]
    return {'witness_instances':len(vals),'incidences':sum(map(len,vals)),
            'vertices':sum(len(s)==1 for s in k),'edges':sum(len(s)==2 for s in k),
            'triangles':sum(len(s)==3 for s in k),
            'witness_sizes':sorted(map(len,vals)),
            'overlap_sizes':sorted(len(a&b) for a,b in combinations(vals,2))}

def signature(intervals):return sorted((i['birth'],i['death']) for i in intervals)

def analyze_episode(episode,annotation,cutoff=15):
    episode={**episode,'messages':[m for m in episode['messages'] if m['turn']<=cutoff]}
    annotation={**annotation,'vertices':{k:v for k,v in annotation['vertices'].items() if v['turn']<=cutoff},
                'responses':[r for r in annotation['responses'] if r['turn']<=cutoff]}
    validate(episode,annotation)
    times=[t for t in CUTOFFS if t<=cutoff]
    if not times:raise ValueError('First snapshot is available at turn 6')
    outputs=[]
    for channel in CHANNELS:
        ledgers=[ledger_at(annotation,t,channel) for t in times]
        zz=zigzag([dowker(w) for w in ledgers],ledgers,times)
        nodes=[]
        for index,node in enumerate(zz['nodes']):
            nodes.append({'node':index,'kind':node['kind'],'available_at':node['cutoff'],
                          'witnesses':{k:sorted(v) for k,v in node['witnesses'].items()},
                          'simplices':[list(s) for s in sorted(node['complex'])],
                          'raw':raw_summary(node['witnesses'],node['complex']),
                          'H0':zz['channels'][0]['betti'][index],'H1':zz['channels'][1]['betti'][index]})
        outputs.append({'channel':channel,'available_at':zz['available_at'],'snapshot_cutoffs':times,
                        'nodes':nodes,'H0_intervals':zz['channels'][0]['intervals'],'H1_intervals':zz['channels'][1]['intervals']})
    return {'episode_id':episode['episode_id'],'root_id':episode['root_id'],'available_at':times[-1],
            'representations':outputs,'causal_acts':[{'turn':r['turn'],'act':r['act']} for r in annotation['responses'] if r['turn']<=cutoff]}

def run(output):
    episodes,relation=load_inputs()
    output=Path(output)
    if output.exists():raise FileExistsError(f'{output} already exists; choose a new output directory')
    results=[analyze_episode(e,relation['episodes'][e['episode_id']]) for e in episodes]
    prefixes=[analyze_episode(e,relation['episodes'][e['episode_id']],t) for e in episodes for t in CUTOFFS]
    output.mkdir(parents=True)
    (output/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    (output/'causal_prefixes.json').write_text(json.dumps(prefixes,indent=2)+'\n')
    rows=[]
    for e in results:
        for rep in e['representations']:
            for node in rep['nodes']:
                rows.append({'episode_id':e['episode_id'],'root_id':e['root_id'],'channel':rep['channel'],
                             **{k:node[k] for k in ('node','kind','available_at','H0','H1')},
                             **{k:node['raw'][k] for k in ('witness_instances','incidences','vertices','edges','triangles')}})
    with (output/'node_summaries.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (output/'run_manifest.json').write_text(json.dumps({'window_messages':WINDOW,'cutoffs':CUTOFFS,'channels':CHANNELS,
      'input_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE/'data/episodes.json',BASE/'relations.json')},
      'labels_loaded_by_analysis':False,'coefficients':'F2','homology':'ordinary H0,H1','interval_endpoints':'half-open node indices; observation-end bars right-censored','software':'tiny exact dense algebra; not a scalable production library'},indent=2)+'\n')
    print(f'Saved {len(results)} episodes and {len(prefixes)} independently computed causal prefixes to {output}.')
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='results')
    args=parser.parse_args();run(args.output)
