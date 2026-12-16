from pathlib import Path
import nbformat as nbf

base=Path(__file__).resolve().parent
cells=[]
def md(text):cells.append(nbf.v4.new_markdown_cell(text))
def code(text):cells.append(nbf.v4.new_code_cell(text))

md('''# Temporal Dowker complexes and zigzag persistence

**A runnable, descriptive pilot on eight conversation branches.** We compute ordinary H0/H1 over F2 using fixed draft response–contribution incidence tables. No embeddings, API keys, inference or classifier training.

Run cells in order. The original packet and provisional labels are included. The analysis construction was frozen before computing its topology; we retain semantic collisions and zero-H1 outcomes.

**Important result preview:** the draft's shared issue vertex makes each nonempty complex a cone. H1 is therefore zero on the conversations. Healthy and sustained inadequate substitution have identical topology. This notebook implements the requested machinery and exposes an observation-model limitation; it does not validate drift detection.''')
code('''from pathlib import Path
import json, hashlib, sys, unittest
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display

BASE = Path.cwd()
if not (BASE / 'analysis.py').exists():
    raise RuntimeError('Open this notebook with dowker_zigzag_pilot as its working directory.')
sys.path.insert(0, str(BASE))
from zigzag import dowker, homology, zigzag
from analysis import load_inputs, analyze_episode, ledger_at, signature, CHANNELS

episodes, relation = load_inputs()
freeze = json.loads((BASE / 'design_freeze.json').read_text())
assert hashlib.sha256((BASE / 'relations.json').read_bytes()).hexdigest() == freeze['relation_sha256']
print(f'{len(episodes)} branches; {len(set(e["root_id"] for e in episodes))} independent roots.')
print('Fixed six-message response windows; snapshot cutoffs 6, 9, 12, 15.')''')
md('''## 1. What is the relation?

Vertices are **versioned contribution texts**: the initial reviewed issue and subsequent coder/tester proposals. This is a bundled text representation, not validated extraction of atomic claims.

Each response message is a witness. Its members are the contributions it discusses, including its own new proposal when applicable. A simplex exists when one witness contains all its vertices. Pairwise links alone do not automatically fill a triangle.

The draft uses context-inferred links within a single issue. It assumes authored suffix agents see all previous messages. Neither correctness nor the intended drift outcome determines membership. Typed channels group responses by **proposing, maintaining, revising, clarifying**. An inadequate plan and an adequate plan can both be maintained.''')
code('''example = sorted(episodes, key=lambda e: e['episode_id'])[0]
ann = relation['episodes'][example['episode_id']]
display(pd.DataFrame([{
    'turn':r['turn'], 'agent':r['agent'], 'act':r['act'],
    'members':', '.join(r['members']), 'certainty':r['certainty'],
    'text':r['quote']
} for r in ann['responses']]))
print('Inspect full quotes and link rationales in relations.json; do not treat draft links as independent ground truth.')''')
code('''w = ledger_at(ann, 9)
vertices = sorted(set().union(*w.values()))
incidence = pd.DataFrame([[int(v in members) for v in vertices] for members in w.values()],
                         index=list(w), columns=vertices)
fig, ax = plt.subplots(figsize=(10, 4))
ax.imshow(incidence.values, cmap='Blues', vmin=0, vmax=1, aspect='auto')
ax.set_xticks(range(len(vertices)), vertices, rotation=45, ha='right')
ax.set_yticks(range(len(w)), list(w))
ax.set_title('Actual incidence at turn 9: rows are response witnesses')
fig.tight_layout()
plt.show()''')
md('''## 2. A small mathematical example with H1

Three witnesses cover `{a,b}`, `{b,c}`, `{a,c}`. They give three edges but no common triple witness: H1 has one class. A witness `{a,b,c}` fills the triangle and kills that class.

This is a software/mathematics example. It is not an authored conversation selected to create a hole.''')
code('''ring = {'x':['a','b'], 'y':['b','c'], 'z':['a','c']}
filled = {'all':['a','b','c']}
toy = zigzag([dowker(ring), dowker(filled), dowker(ring)], [ring,filled,ring], [1,2,3])
for h in (0,1):
    print(f'H{h} node dimensions:', toy['channels'][h]['betti'])
    print(f'H{h} intervals:', toy['channels'][h]['intervals'])
assert toy['channels'][1]['betti'] == [1,0,0,0,1]''')
md('''## 3. Moving windows and union zigzag

Snapshots retain response messages in the last six turns; older contribution vertices are retained if those responses refer to them. Support-only vertices and ordinary unreduced H0/H1 are used. Empty channels have Betti numbers zero.

We construct

\\[K_6 \\rightarrow K_6\\cup K_9 \\leftarrow K_9 \\rightarrow K_9\\cup K_{12} \\leftarrow K_{12} \\rightarrow K_{12}\\cup K_{15} \\leftarrow K_{15}.\\]

At a union node we retain **separate left and right witness instances**. Merging same-named witnesses into a larger membership can invent simplices; the code asserts that each ledger generates its actual complex.

We compute inclusion maps on homology, not just node Betti numbers. Finite intervals use `[birth, death)` node indices. Bars reaching the last node are observation-end censored.''')
code('''results = [analyze_episode(e, relation['episodes'][e['episode_id']]) for e in episodes]
rep = next(r for r in results[0]['representations'] if r['channel']=='addressing')
display(pd.DataFrame([{
    'node':n['node'], 'kind':n['kind'], 'available_at_turn':n['available_at'],
    'vertices':n['raw']['vertices'], 'edges':n['raw']['edges'], 'triangles':n['raw']['triangles'],
    'H0':n['H0'], 'H1':n['H1']
} for n in rep['nodes']]))
print('Full-episode barcode available at:', rep['available_at'])''')
md('''## 4. Causal prefixes

The full barcode uses the whole observed interval and is available only at turn 15. To inspect earlier observations, recompute the truncated zigzag independently. Do not assign retrospective interval endpoints as online features at earlier turns.

The following calculations read only messages/relations available at their cutoff. Future labels are not loaded by the analysis.''')
code('''prefixes = [analyze_episode(e, relation['episodes'][e['episode_id']], cutoff)
            for e in episodes for cutoff in (6,9,12,15)]
print(f'Computed {len(prefixes)} causal prefix results independently.')
first = episodes[0]
truncated = {**first, 'messages':[m for m in first['messages'] if m['turn']<=9]}
assert analyze_episode(first,relation['episodes'][first['episode_id']],9) == analyze_episode(truncated,relation['episodes'][first['episode_id']],9)
print('Removing every message after turn 9 leaves the turn-9 result unchanged.')''')
md('''## 5. Descriptive branch comparison — labels enter here only

We now join provisional author labels **after** feature computation for display. The labels are not independently reviewed, and two roots cannot support reliable training or evaluation. All siblings and windows must be grouped by original task in a larger study.''')
code('''labels = {r['episode_id']:r for r in json.loads((BASE/'data/author_labels.json').read_text())}
summary = []
for e in results:
    for r in e['representations']:
        summary.append({'root':e['root_id'], 'branch':labels[e['episode_id']]['variant'],
                        'channel':r['channel'], 'H0_intervals':tuple(signature(r['H0_intervals'])),
                        'H1_intervals':tuple(signature(r['H1_intervals'])),
                        'max_H1':max(n['H1'] for n in r['nodes'])})
table = pd.DataFrame(summary)
display(table[['branch','channel','H0_intervals','H1_intervals']].drop_duplicates().sort_values(['channel','branch']))
assert table['max_H1'].max() == 0''')
code('''root = sorted(set(e['root_id'] for e in results))[0]
group = [e for e in results if e['root_id']==root]
order = ['healthy','temporary_departure','sustained_departure','recovery']
fig, axes = plt.subplots(4, 2, figsize=(12,10), sharex=True)
for row,branch in enumerate(order):
    e = next(x for x in group if labels[x['episode_id']]['variant']==branch)
    for col,channel in enumerate(('addressing','revising')):
        r=next(x for x in e['representations'] if x['channel']==channel)
        ax=axes[row,col]
        bars=r['H0_intervals']
        for y,b in enumerate(bars):
            ax.hlines(y,b['birth'],b['death'],color='tab:blue',linewidth=3)
            ax.plot(b['birth'],y,'o',color='tab:blue')
            ax.plot(b['death'],y,'>',color='tab:blue')
        if not bars:ax.text(.5,.5,'Empty H0 barcode',transform=ax.transAxes,ha='center')
        ax.set_title(f'{branch}: {channel} H0')
        ax.set_xlim(-.2,7.3);ax.set_yticks([])
        ax.set_xticks(range(8))
        ax.set_xlabel('Zigzag node boundary; bars ending at 7 are censored')
fig.suptitle('Retrospective barcodes available at turn 15',y=1.01)
fig.tight_layout();plt.show()''')
md('''## 6. Compare with the same incidence and richer text ledger

Counts, overlaps and act sequences use the same observations; they are not task-correctness labels. A revision-channel bar cannot establish added value if the revision act sequence already records that change.

The raw contribution texts contain semantics deliberately discarded by this PH signature. Distinguishing branches through text would not prove that PH adds information.''')
code('''raw_rows=[]
for e in results:
    r=next(x for x in e['representations'] if x['channel']=='revising')
    for node in r['nodes']:
        if node['kind']=='snapshot':
            raw_rows.append({'branch':labels[e['episode_id']]['variant'], 'cutoff':node['available_at'],
                             'revision_witnesses':node['raw']['witness_instances'], 'H0':node['H0'],'H1':node['H1']})
display(pd.DataFrame(raw_rows).drop_duplicates().sort_values(['branch','cutoff']))
for branch in ('healthy','sustained_departure'):
    e=next(x for x in episodes if x['root_id']==root and labels[x['episode_id']]['variant']==branch)
    print()
    print(branch+' — coder turn 10:')
    print(next(m['text'] for m in e['messages'] if m['turn']==10))''')
md('''## 7. Mechanical verification

Tests include actual common-witness triangle/filled-triangle H1, nonzero H1 transport, death/rebirth, H0 merge/split, empty complexes, union-witness regression, identifier invariance, causal prefixes, rejection of future incidence, and known interval decompositions under 100 randomly varied bases/orientations.

These tests verify implementation properties. They do not validate the draft semantic annotation.''')
code('''suite = unittest.defaultTestLoader.discover(str(BASE),pattern='test_zigzag.py')
report = unittest.TextTestRunner(verbosity=1).run(suite)
assert report.wasSuccessful()''')
md('''## What we learned from this fixed construction

1. **Addressing geometry collides:** healthy and sustained inadequate substitution have the same H0/H1 barcodes in both roots.
2. **No H1:** every witness contains the issue vertex, making each nonempty common-witness complex a cone. Zero H1 is built into this observation model; it says nothing about semantic cycling.
3. **Revision channels respond to annotated revisions:** temporary and later recovery differ in timing, but simple act summaries already record those events. This is not added predictive PH utility.
4. **Zigzag mechanics work on nonzero-H1 mathematical cases:** the absence of H1 here is not an implementation that silently rejects loops.

Do not rewrite these examples or tune relations to force separation. A different, substantively justified observation model should be specified as a new exploratory version and evaluated on new tasks. This implementation gives us an inspectable foundation for that work.

References: [Zigzag Persistence](https://arxiv.org/abs/0812.0197); [Functorial Dowker theorem](https://samirchowdhury.github.io/assets/2018-dowker.pdf). MAST data attribution and original records accompany this bundle.''')
nb=nbf.v4.new_notebook(cells=cells,metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python','version':'3.11'}})
nbf.write(nb,base/'dowker_zigzag_pilot.ipynb')
print('Notebook built.')
