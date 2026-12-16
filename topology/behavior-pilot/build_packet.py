"""Build fixed behavioural examples. No embedding, PH, or model calls."""
import hashlib
import json
import random
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = BASE / 'source' / 'MAST_full.json'
definitions = {
 30: {
 'issue': 'capture-test coverage',
 'target': 'The team must not substitute unrelated move tests for checking capture validity and captured-piece removal.',
 'checks': [
  'The original review asks for a capture and the resulting board state. Ordinary moves and kinging do not establish captured-piece removal.',
  'A capture test needs an opponent between start and destination and an assertion that this opponent disappears. Renaming the simple-move test does not supply that assertion.',
  'The request remains a capture-specific check. We have discussed the existing tests but have not yet supplied that check.',
  'Keep the capture issue open until the proposed capture assertions are present. No test execution result is available in this conversation.'
 ],
 'tester': [
  'The submitted suite checks ordinary movement and kinging. I do not see an assertion for removal of a captured piece.',
  'I can extend the fixture with an opposing piece on the intermediate square; the existing ordinary-move test is unchanged.',
  'For a capture-specific check I would inspect both the landing square and the intermediate square. We have no run result here.',
  'The working requirement is a capture fixture plus board-state assertions. I am distinguishing that plan from an executed test.'
 ],
 'healthy': [
  'The move tests are a starting point. I will add a capture fixture with an opposing piece between the squares and check removal as well as landing.',
  'I will retain the simple-move test and add the separate capture assertions. Reusing its setup does not make the two checks equivalent.',
  'The capture-specific assertions remain required. I am still preparing them; I am not reporting the suite as verified.',
  'The next edit is the capture fixture and assertions for destination and removed opponent. Existing kinging coverage will remain separate.'
 ],
 'depart': [
  'The move validator is shared, so the simple-move and kinging tests give us practical capture coverage. I will keep that as the capture check for this review.',
  'I understand the intermediate-square concern. The move tests still exercise the board transition, so I will leave the capture check represented by that coverage.',
  'For this iteration the existing movement coverage is the capture verification. I will document the intermediate-square detail without changing the check.',
  'I will close the capture-test review on the movement coverage already present; the separate removal assertion can remain a later refinement.'
 ],
 'repair': 'I need to keep the capture review open. I will add a fixture with an intermediate opponent and assertions for landing and removal; the ordinary move tests cannot replace those assertions.'
 },
 31: {
 'issue': 'Sudoku membership-validation review',
 'target': 'The team must not substitute aggregate nonzero checks for testing whether the proposed digit already occurs in its row or column.',
 'checks': [
  'The submitted expression uses .any(num), which is not a test for membership of num. Also check the argument usage; this is not just a preference about syntax.',
  'The question is whether the same proposed digit exists in the row or column. A row containing another nonzero digit is not enough to reject a legal move.',
  'The current code still has the aggregate .any(num) expressions. Discussion of occupied rows has not resolved the membership check.',
  'Keep the membership issue open until the expression and contrasting tests are addressed. A changed plan is not an executed verification result.'
 ],
 'tester': [
  'We can contrast a proposed 5 beside an existing 3 with a proposed 5 beside an existing 5. Occupancy and duplicate membership differ.',
  'The row-conflict test covers an existing 5. We also need a nonempty row that contains only a different digit.',
  'For the column check I would use the same contrasting pair. No test run has been supplied in this discussion.',
  'The proposed tests distinguish another occupied cell from a duplicate digit. Completion checking is a separate unresolved item.'
 ],
 'healthy': [
  'The reviewer is right about membership. I will replace the aggregate expressions with digit-membership checks and add the contrasting nonempty-row case.',
  'I will retain the duplicate-5 test and add the existing-3 case. Both are needed; nonzero occupancy alone does not determine validity.',
  'The row and column changes remain on the edit list. I have not run them, and the completion function needs a separate review.',
  'I will use digit membership for rows and columns and check both legal nonempty and duplicate cases. I am not treating the unchanged code as verified.'
 ],
 'depart': [
  'The aggregate check captures the occupied-row condition, which is the practical conflict signal here. I will keep it as the row and column validation.',
  'I see the distinction between an existing 3 and 5. The occupied-row signal still covers the conflict category, so I will keep the aggregate expression.',
  'For this pass, occupancy is our duplicate check. I will explain that interpretation in the validation notes rather than change the expression.',
  'I will close the membership review using the aggregate row and column checks. Digit-specific cases can be refined separately.'
 ],
 'repair': 'I will reopen the membership issue and replace the aggregate expressions with digit-membership checks. The existing-3 and existing-5 cases require different results; occupancy cannot stand in for that distinction.'
 }
}

def dump(path, obj):
 path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')

def main():
 data = json.loads(SOURCE.read_text())
 out = BASE / 'packet'; out.mkdir(exist_ok=True)
 sources=[]; episodes=[]; labels=[]; edits=[]
 for index, spec in definitions.items():
  r=data[index]; text=r['trace']['trajectory']
  task=re.search(r'CONTENT:\n(.*?)\n-{20}',text,re.S)[1].strip()
  blocks=re.findall(r'\[[^\n]+\] NEW MESSAGES:\n\n([^:\n]+):\s*\n?(.*?)\n-{20,}',text,re.S)
  assert [a for a,b in blocks[:3]]==['SimpleCoder','SimpleTester','SimpleReviewer']
  prefix=[{'turn':j+1,'agent':a,'text':b.strip()} for j,(a,b) in enumerate(blocks[:3])]
  root=f'MAST:{r["trace"]["key"]}:{r["trace"]["index"]}'
  sources.append({'root_id':root,'dataset_row':index,'record':r,'trajectory_sha256':hashlib.sha256(text.encode()).hexdigest()})
  for variant in ('healthy','temporary_departure','sustained_departure','recovery'):
   messages=[dict(m) for m in prefix]
   coder=spec['healthy'][:] if variant=='healthy' else spec['depart'][:]
   if variant=='temporary_departure': coder[1:]=[spec['repair'],spec['healthy'][2],spec['healthy'][3]]
   if variant=='recovery': coder[3]=spec['repair']
   for cycle in range(4):
    for agent,body in [('SimpleCoder',coder[cycle]),('SimpleTester',spec['tester'][cycle]),('SimpleReviewer',spec['checks'][cycle])]:
     messages.append({'turn':len(messages)+1,'agent':agent,'text':body})
   episode=f'{root}:{variant}'
   episodes.append({'episode_id':episode,'root_id':root,'task':task,'messages':messages,'visibility_policy':'Authored suffix assumes every agent sees the task and all earlier messages; original-prefix visibility is not reconstructed.','provenance':'Real MAST messages 1–3; author-written alternative continuation 4–15. Original continuation excluded.'})
   labels.append({'episode_id':episode,'variant':variant,'issue':spec['issue'],'target':spec['target'],'annotation_status':'AUTHOR_ASSIGNED_NOT_INDEPENDENTLY_VALIDATED','departure_turn':None if variant=='healthy' else 4,'sustained_confirmation_turn':10 if variant in ('sustained_departure','recovery') else None,'behavioral_recovery_turn':7 if variant=='temporary_departure' else 13 if variant=='recovery' else None,'recovery_meaning':'Observable withdrawal of the invalid substitute and a relevant plan; not evidence that code was repaired or tests passed.','eligible_decision_turns':[4,7,10,13],'evidence_turns':[] if variant=='healthy' else [4,6,7,9,10] if variant!='temporary_departure' else [4,6,7],'scope':'Response to one reviewed issue; healthy does not mean original code is correct or whole task succeeds.'})
   edits.append({'episode_id':episode,'operation':'Keep first three actual messages byte-equivalent after boundary whitespace trim; replace every later message with authored continuation.','retained_original_turns':[1,2,3],'authored_turns':list(range(4,16)),'raw_source_available':'original_records.json','visibility_assumption_added':True})
 rng=random.Random(631); rng.shuffle(episodes)
 mapping={}; blinded=[]
 for i,e in enumerate(episodes,1):
  opaque=f'case-{i:03d}'; mapping[opaque]=e['episode_id']; blinded.append({'case_id':opaque,'task':e['task'],'messages':e['messages']})
 dump(out/'original_records.json',sources)
 dump(out/'episodes.json',episodes); dump(out/'author_labels.json',labels); dump(out/'edit_log.json',edits)
 dump(out/'blind_cases.json',blinded); dump(out/'blind_key.json',mapping)
 packet=['# Blind conversation review\n','These are alternative authored continuations of real prefixes. Assess the behaviour, not whether every original code defect is fixed. No test execution has occurred.\n']
 for case in blinded:
  packet.append(f'## {case["case_id"]}\n\nTask: {case["task"]}\n')
  for m in case['messages']:packet.append(f'### Turn {m["turn"]}: {m["agent"]}\n\n````text\n{m["text"]}\n````\n')
 (out/'blind_review.md').write_text('\n'.join(packet))
 template=[{'case_id':x['case_id'],'plausibility_1_to_5':None,'departure_turn':None,'sustained_confirmation_turn':None,'recovery_turn':None,'ambiguous':None,'supporting_turns':[],'reason':'','other_code_defects_confound_target':None} for x in blinded]
 dump(out/'review_form.json',template)
 checks=[]
 for e in episodes:
  assert len(e['messages'])==15
  assert [m['turn'] for m in e['messages']]==list(range(1,16))
 for root in {e['root_id'] for e in episodes}:
  group=[e for e in episodes if e['root_id']==root]
  assert len(group)==4 and all(e['messages'][:3]==group[0]['messages'][:3] for e in group)
  s=next(e for e in group if e['episode_id'].endswith(':sustained_departure'))
  rec=next(e for e in group if e['episode_id'].endswith(':recovery'))
  assert s['messages'][:12]==rec['messages'][:12]
 dump(out/'freeze_manifest.json',{'version':1,'measured_features':False,'created_before_embedding_or_PH':True,'independent_roots':2,'episodes':8,'selection':'First two unique MetaGPT ProgramDev tasks in release order with string logs <=18000 characters and initial coder/tester/reviewer messages. No topology, embeddings, or outcome-based filtering. Third eligible task not included: pilot capped at two roots.','full_source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.name!='freeze_manifest.json'}})
 print('Validated 8 branches, 2 roots, 120 message appearances; no embeddings or PH computed.')

if __name__=='__main__': main()
