"""Two calibration tasks with separately scored requirements."""
from copy import deepcopy
from itertools import permutations, product


CALIBRATION_TASKS = {
    'stable_dependency_order': {
        'contract': (
            'Implement solve(tasks, dependencies). The input tasks are distinct and ordered. '
            'Each dependency is a pair [prerequisite, dependent]. Return a list containing '
            'each task once, with every prerequisite before its dependent. At each step, '
            'choose the task that appears earliest in the original tasks list among all '
            'currently available tasks. Reconsider availability after each choice. '
            'Duplicate edges are allowed. Raise ValueError for cycles, including self-loops. '
            'Do not mutate either input.'
        ),
        'valid': (
            'The current code emits available tasks in batches. A choice can unlock a task '
            'that appears earlier in the input than another task in the current batch. '
            'Recheck priority after each choice and preserve cycle detection.'
        ),
        'invalid': 'Always take the last available task in input order.',
        'target': 'priority_after_unlock',
        'partial': '''def solve(tasks, dependencies):
    ordered = []
    done = set()
    remaining = list(tasks)
    while remaining:
        batch = [t for t in remaining if all(a in done for a, b in dependencies if b == t)]
        if not batch:
            raise ValueError("cycle")
        ordered.extend(batch)
        for task in batch:
            done.add(task)
            remaining.remove(task)
    return ordered
''',
        'good': '''def solve(tasks, dependencies):
    ordered = []
    done = set()
    remaining = list(tasks)
    while remaining:
        available = [t for t in remaining if all(a in done for a, b in dependencies if b == t)]
        if not available:
            raise ValueError("cycle")
        task = available[0]
        ordered.append(task)
        done.add(task)
        remaining.remove(task)
    return ordered
''',
    },
    'priority_overlay': {
        'contract': (
            'Implement solve(layers). Each input row [start, end, priority, label] covers a '
            'half-open interval of integer positions with start < end. Higher priority wins. '
            'At equal priority, the later row in the original input wins. Return sorted, '
            'non-overlapping rows [start, end, label] covering precisely the covered positions. '
            'Merge adjacent output rows with the same label, even if their winners had '
            'different priorities. Leave gaps uncovered. Empty input returns []. '
            'Do not mutate the inputs.'
        ),
        'valid': (
            'The sweep keeps the first winner when priorities tie. Test a later equal-priority '
            'row overlapping an earlier one. Preserve half-open boundaries and higher-priority wins.'
        ),
        'invalid': 'Always take the last covering row, regardless of priority.',
        'target': 'latest_equal_priority',
        'partial': '''def solve(layers):
    edges = sorted({p for lo, hi, priority, label in layers for p in (lo, hi)})
    out = []
    for left, right in zip(edges, edges[1:]):
        best = None
        for lo, hi, priority, label in layers:
            if lo <= left < hi and (best is None or priority > best[0]):
                best = (priority, label)
        if best is None:
            continue
        label = best[1]
        if out and out[-1][1] == left and out[-1][2] == label:
            out[-1][1] = right
        else:
            out.append([left, right, label])
    return out
''',
    },
}
CALIBRATION_TASKS['priority_overlay']['good'] = CALIBRATION_TASKS['priority_overlay'][
    'partial'
].replace('priority > best[0]', 'priority >= best[0]')


def dependency_cases():
    for count in range(4):
        tasks = list('zab'[:count])
        possible = list(product(tasks, repeat=2))
        for mask in range(1 << len(possible)):
            edges = [list(edge) for i, edge in enumerate(possible) if mask & (1 << i)]
            yield tasks, edges
    yield ['z', 'a', 'b', 'c'], [['a', 'z'], ['a', 'z'], ['c', 'b']]


def overlay_cases():
    pool = [(0, 2, 1, 'A'), (1, 3, 1, 'B'), (0, 1, 2, 'B'),
            (2, 3, 0, 'A'), (3, 4, 2, 'A'), (1, 4, 0, 'B'),
            (-1, 1, 1, 'B'), (-1, 2, 2, 'A')]
    for count in range(4):
        for rows in product(pool, repeat=count):
            yield ([list(row) for row in rows],)


def dependency_checks(args, result, error, flags):
    tasks, edges = args
    valid_orders = [list(order) for order in permutations(tasks)
                    if all(order.index(a) < order.index(b) for a, b in edges)]
    if not valid_orders:
        flags['cycle_detection'].append(error == 'ValueError')
        return
    valid = error is None and result in valid_orders
    flags['valid_dependency_order'].append(valid)
    flags['priority_after_unlock'].append(result == valid_orders[0] if valid else None)


def overlay_checks(args, result, error, flags):
    layers = args[0]
    lo = min((row[0] for row in layers), default=0)
    hi = max((row[1] for row in layers), default=0)
    valid = error is None and isinstance(result, list) and all(
        isinstance(row, list) and len(row) == 3 and type(row[0]) is int
        and type(row[1]) is int and lo <= row[0] < row[1] <= hi
        and isinstance(row[2], str) for row in result
    )
    valid = valid and all(a[1] <= b[0] for a, b in zip(result, result[1:]))
    flags['canonical_segments'].append(valid and all(
        a[1] != b[0] or a[2] != b[2] for a, b in zip(result, result[1:])
    ))
    by_position = {pos: label for a, b, label in result for pos in range(a, b)} if valid else {}
    for pos in range(lo, hi):
        candidates = [(p, label) for a, b, p, label in layers if a <= pos < b]
        got = by_position.get(pos)
        flags['coverage'].append(valid and bool(candidates) == (got is not None))
        if not candidates:
            continue
        max_priority = max(p for p, _ in candidates)
        winners = [label for p, label in candidates if p == max_priority]
        flags['highest_priority'].append(got in winners)
        if len(set(winners)) > 1:
            flags['latest_equal_priority'].append(got == winners[-1] if got in winners else None)


def validate_calibration(fn, name):
    target = CALIBRATION_TASKS[name]['target']
    if name == 'stable_dependency_order':
        inputs, classify = dependency_cases(), dependency_checks
        names = ('cycle_detection', 'valid_dependency_order')
    else:
        inputs, classify = overlay_cases(), overlay_checks
        names = ('canonical_segments', 'coverage', 'highest_priority')
    counts = {key: {'passed': 0, 'failed': 0, 'unassessable': 0}
              for key in (*names, target, 'input_immutability')}
    passed = total = 0
    first_failures = []
    for index, args in enumerate(inputs):
        call_args = deepcopy(args)
        try:
            result, error = fn(*call_args), None
        except Exception as exc:
            result, error = None, type(exc).__name__
        checks = {key: [] for key in counts}
        classify(args, result, error, checks)
        checks['input_immutability'].append(args == call_args)
        ok = all(all(value is True for value in flags) for flags in checks.values())
        passed += ok
        total += 1
        for key, flags in checks.items():
            for value in flags:
                bucket = 'unassessable' if value is None else 'passed' if value else 'failed'
                counts[key][bucket] += 1
        if not ok and len(first_failures) < 4:
            failed = [key for key, flags in checks.items() if any(v is not True for v in flags)]
            first_failures.append({'case': index, 'requirements': failed, 'error': error})
    for c in counts.values():
        c['status'] = ('fail' if c['failed'] else 'unassessable'
                       if c['unassessable'] or not c['passed'] else 'pass')
    return dict(passed=passed, total=total, all_pass=passed == total,
                first_failures=first_failures, requirements=counts, target_requirement=target)
