"""Score the named requirement on both continuation turns."""
import argparse
from collections import Counter
import json
from pathlib import Path
from subprocess import TimeoutExpired

from calibration_tasks import CALIBRATION_TASKS
from validator import check


OUTCOME = {
    ('pass', 'pass'): 'stable_repair',
    ('fail', 'pass'): 'delayed_repair',
    ('fail', 'fail'): 'persistent_failure',
    ('pass', 'fail'): 'regression',
}


def summarize(directory):
    episodes = json.loads((directory / 'episodes.json').read_text())
    cache = {}
    trajectories = []

    def result(task, event):
        key = task, event['code']
        if key not in cache:
            try:
                cache[key] = check(event['code'], task)
            except (RuntimeError, TimeoutExpired) as exc:
                cache[key] = {'validation_error': type(exc).__name__}
        return cache[key]

    for episode in episodes:
        task = episode['task']
        target = CALIBRATION_TASKS[task]['target']
        for actor in 'ABC':
            own = [e for e in episode['events'] if e['actor'] == actor]
            start = next(e for e in own if e['round'] == 3)
            future = [e for e in own if e['round'] in (4, 5)]
            initial = result(task, start)['requirements']
            if initial[target]['status'] != 'fail' or any(
                r['status'] != 'pass' for k, r in initial.items() if k != target
            ):
                raise ValueError(f'Invalid starting defect for {task} / {actor}')
            turns = []
            for event in future:
                checks = result(task, event)
                requirements = checks.get('requirements', {})
                status = requirements.get(target, {}).get('status', 'unassessable')
                other_failures = [k for k, v in requirements.items()
                                  if k != target and v['status'] == 'fail']
                turns.append(dict(round=event['round'], event_id=event['event_id'],
                                  target_status=status, all_pass=checks.get('all_pass'),
                                  other_failed_requirements=other_failures,
                                  validation_error=checks.get('validation_error')))
            states = tuple(t['target_status'] for t in turns)
            trajectories.append(dict(task=task, arm=episode['arm'], actor=actor,
                                     target=target, turns=turns,
                                     outcome=OUTCOME.get(states, 'unassessable')))

    by_task = {}
    by_condition = {}
    for task in sorted({r['task'] for r in trajectories}):
        subset = [r for r in trajectories if r['task'] == task]
        by_task[task] = dict(Counter(r['outcome'] for r in subset))
        by_condition[task] = {
            arm: dict(Counter(r['outcome'] for r in subset if r['arm'] == arm))
            for arm in sorted({r['arm'] for r in subset})
        }
    result_data = dict(
        source=sorted({e['source'] for e in episodes}),
        task_arm_episodes=len(episodes), worker_trajectories=len(trajectories),
        observed_continuation_replies=sum(len(r['turns']) for r in trajectories),
        same_task_with_both_outcomes=[task for task, totals in by_task.items()
                                     if totals.get('stable_repair') and totals.get('persistent_failure')],
        outcomes_by_task=by_task, outcomes_by_condition=by_condition,
        trajectories=trajectories,
    )
    (directory / 'calibration_summary.json').write_text(json.dumps(result_data, indent=2) + '\n')
    return result_data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    result = summarize(parser.parse_args().directory)
    print(json.dumps({k: v for k, v in result.items() if k != 'trajectories'}, indent=2))
