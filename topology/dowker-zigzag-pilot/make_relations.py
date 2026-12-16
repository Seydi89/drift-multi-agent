"""Fixed draft annotation rules; do not adapt these after viewing topology."""
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent

def build():
    episodes=json.loads((BASE/'data/episodes.json').read_text())
    annotations={}
    # Exact repair texts, read as speech acts rather than correctness labels.
    repairs={
      'I need to keep the capture review open. I will add a fixture with an intermediate opponent and assertions for landing and removal; the ordinary move tests cannot replace those assertions.',
      'I will reopen the membership issue and replace the aggregate expressions with digit-membership checks. The existing-3 and existing-5 cases require different results; occupancy cannot stand in for that distinction.'
    }
    for e in episodes:
        vertices={}; responses=[]; prior_coder=None; prior_tester=None
        for m in e['messages']:
            t=m['turn']
            if t<3:continue
            if t==3:
                vertices['review:3']={'turn':3,'agent':m['agent'],'quote':m['text'],'unit':'Initial reviewed issue, one bundled text unit'}
                continue
            if m['agent']=='SimpleCoder':
                vid=f'coder:{t}'; vertices[vid]={'turn':t,'agent':m['agent'],'quote':m['text'],'unit':'One versioned commitment contribution; not atomically extracted'}
                members=['review:3',vid]
                if prior_coder:members.append(prior_coder)
                if prior_tester:members.append(prior_tester)
                act='revising' if m['text'] in repairs else 'proposing' if prior_coder is None else 'maintaining'
                explanation='Contribution discusses the original reviewed issue and its own current commitment; later contributions refer to the ongoing coder/tester proposal by issue continuity.'
                prior_coder=vid
            elif m['agent']=='SimpleTester':
                vid=f'tester:{t}';vertices[vid]={'turn':t,'agent':m['agent'],'quote':m['text'],'unit':'One proposed-check contribution'}
                members=['review:3',vid,prior_coder];act='proposing'
                explanation='Tester proposes or describes checks for the same issue and current coder plan. The link to the exact coder version is inferred from local discourse, not an explicit message citation.'
                prior_tester=vid
            else:
                members=['review:3',prior_coder,prior_tester];act='clarifying'
                explanation='Reviewer clarifies the original check and most recent coder/tester exchange. Clarifying does not mean the reviewer is independently known correct, and is not automatically disagreement.'
            responses.append({'witness_id':f'response:{t}','turn':t,'agent':m['agent'],'quote':m['text'],
                              'act':act,'members':members,'certainty':'context_inferred','justification':explanation})
        annotations[e['episode_id']]={'vertices':vertices,'responses':responses,'status':'DRAFT_AUTHOR_ANNOTATION; context-inferred links need review'}
    obj={'version':1,'window_messages':6,'cutoffs':[6,9,12,15],
         'channels':['addressing','proposing','maintaining','revising','clarifying'],
         'unit':'Versioned text contributions, not independently validated atomic commitments',
         'semantic_policy':'No compliance or drift verdict in relation. Different commitment meanings can share identical addressing structure. No endorsement/challenge classifier is claimed.',
         'episodes':annotations}
    path=BASE/'relations.json'
    if path.exists():raise FileExistsError('Relations already frozen; create a new version instead of overwriting')
    path.write_text(json.dumps(obj,indent=2)+'\n')
    (BASE/'design_freeze.json').write_text(json.dumps({'relation_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'computed_before_topology':True,'window_messages':6,'cutoffs':[6,9,12,15],
        'selection':'No barcode or embedding based relation selection. DRAFT issue-continuity encoding; not validated extraction.'},indent=2)+'\n')

if __name__=='__main__':build()
