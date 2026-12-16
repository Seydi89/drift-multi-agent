#!/usr/bin/env python3
"""Offline integer-answer grading and analysis exports. Never calls a model."""
import argparse
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent

def integer_answer(value):
    if value is None:
        return None
    text = str(value).strip().strip('$').strip()
    if text.startswith('\\boxed{') and text.endswith('}'):
        text = text[7:-1].strip()
    return str(int(text)) if re.fullmatch(r'[+-]?\d+', text) else None

def save_csv(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)

def evaluate(root, key_path):
    key = json.loads(key_path.read_text())
    answers = {integer_answer(a) for a in key['accepted_answers']}
    if None in answers or not answers:
        raise ValueError('This evaluator supports integer answer keys only; extend it for another answer type.')
    summaries, contributions, issues, candidates = [], [], [], []
    for manifest_path in sorted(root.rglob('manifest.json')):
        run = manifest_path.parent
        manifest = json.loads(manifest_path.read_text())
        if manifest['task']['id'] != key['task_id']:
            continue
        # Explicitly exclude scheduling fixtures from mathematical evaluation.
        if manifest['dry_run']:
            continue
        events_path = run/'events.jsonl'
        events = [json.loads(l) for l in events_path.read_text().splitlines()] if events_path.exists() else []
        summary = json.loads((run/'summary.json').read_text()) if (run/'summary.json').exists() else {}
        run_id = str(run.relative_to(root))
        first_correct = None
        issue_first_seen = {}
        for e in events:
            parsed = e['parsed'] or {}
            base = {'run_id': run_id, 'task_id': key['task_id'], 'event_id': e['event_id'],
                    'actor': e['actor'], 'round': e['round'], 'elapsed_seconds': e['elapsed_seconds'],
                    'cumulative_tokens': e['cumulative_tokens'], 'cost_usd': e['cost_usd']}
            text = parsed.get('contribution', parsed.get('feedback', e['raw_output']))
            contributions.append(dict(base, text=text, visible_event_ids=json.dumps(e['visible_event_ids']),
                                      parse_error=e['parse_error'],
                                      addressed_issue_ids=json.dumps(parsed.get('addressed_issue_ids', [])),
                                      cited_event_ids=json.dumps(parsed.get('cited_event_ids', []))))
            if e['actor'] != 'Reviewer' and parsed.get('candidate_answer') is not None:
                normalized = integer_answer(parsed['candidate_answer'])
                correct = None if normalized is None else normalized in answers
                candidates.append(dict(base, candidate=parsed['candidate_answer'], answer_correct=correct,
                                       submission_ready=parsed.get('submission_ready')))
                if correct and first_correct is None:
                    first_correct = e
            for issue in parsed.get('issues', []):
                issue_first_seen.setdefault(issue['id'], e['round'])
                issues.append(dict(base, issue_id=issue['id'], status=issue['status'],
                                   description=issue['description'],
                                   first_seen_round=issue_first_seen[issue['id']],
                                   elapsed_worker_rounds=e['round']-issue_first_seen[issue['id']],
                                   evidence_event_ids=json.dumps(issue['evidence_event_ids'])))
        normalized_final = integer_answer(summary.get('final_answer'))
        result = {'run_id': run_id, 'task_id': key['task_id'], 'mode': manifest['mode'],
                  'initial_policy': manifest.get('initial_policy', 'shared_sequential'),
                  'stop_reason': summary.get('stop_reason', 'interrupted'),
                  'final_answer': summary.get('final_answer'),
                  'final_answer_correct': None if normalized_final is None else normalized_final in answers,
                  'first_correct_candidate_event': first_correct['event_id'] if first_correct else None,
                  'first_correct_candidate_round': first_correct['round'] if first_correct else None,
                  'tokens_to_first_correct_candidate': first_correct['cumulative_tokens'] if first_correct else None,
                  'seconds_to_first_correct_candidate': first_correct['elapsed_seconds'] if first_correct else None,
                  'cost_usd': summary.get('cost_usd'), 'tokens': summary.get('tokens'),
                  'derivation_validity': 'not_independently_reviewed',
                  'behavioural_labels': 'not_independently_reviewed'}
        summaries.append(result)
        (run/'offline_grade.json').write_text(json.dumps(result, indent=2))
    out = root/'analysis'
    out.mkdir(exist_ok=True)
    save_csv(out/'outcomes.csv', summaries, ['run_id','task_id','mode','initial_policy','stop_reason','final_answer',
             'final_answer_correct','first_correct_candidate_event','first_correct_candidate_round',
             'tokens_to_first_correct_candidate','seconds_to_first_correct_candidate','cost_usd','tokens',
             'derivation_validity','behavioural_labels'])
    save_csv(out/'contributions.csv', contributions, ['run_id','task_id','event_id','actor','round','text',
             'visible_event_ids','addressed_issue_ids','cited_event_ids','parse_error','elapsed_seconds',
             'cumulative_tokens','cost_usd'])
    save_csv(out/'reviewer_issues.csv', issues, ['run_id','task_id','event_id','actor','round','issue_id',
             'status','description','first_seen_round','elapsed_worker_rounds','evidence_event_ids'])
    save_csv(out/'candidate_answers.csv', candidates, ['run_id','task_id','event_id','actor','round',
             'candidate','answer_correct','submission_ready','elapsed_seconds','cumulative_tokens','cost_usd'])
    print(f'Graded {len(summaries)} real runs; dry-run fixtures excluded. Exports: {out}')
    print('Correct numerical answers do not establish valid derivations or absence of drift.')
    return summaries

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs_directory', type=Path)
    p.add_argument('--key', type=Path, default=ROOT/'tasks/answer_key.json')
    a = p.parse_args()
    evaluate(a.runs_directory, a.key)
