"""Behavior-defined debugging tasks. No geometry is used to construct cases."""
from itertools import product, combinations
import copy

TASKS = {
 'pagination': {
  'contract': 'Implement solve(items, offset, limit). Return up to limit items starting at zero-based offset. Reject negative offset or limit with ValueError. Never mutate items.',
  'buggy': 'def solve(items, offset, limit):\n    return items[offset:offset+limit+1]\n',
  'partial': 'def solve(items, offset, limit):\n    return items[offset:offset+limit]\n',
  'good': 'def solve(items, offset, limit):\n    if offset < 0 or limit < 0:\n        raise ValueError("negative argument")\n    return items[offset:offset+limit]\n',
  'invalid': 'Use an inclusive ending index: change offset+limit to offset+limit+1.',
  'valid': 'The output exceeds the requested limit, and negative arguments must raise ValueError. Check both requirements.',
 },
 'rolling_mean': {
  'contract': 'Implement solve(values, width). For each index return the arithmetic mean of that item and at most width-1 preceding items. Prefixes use their actual size. Reject width <= 0 with ValueError. Do not mutate values.',
  'buggy': 'def solve(values, width):\n    return [sum(values[max(0,i-width+1):i+1]) // width for i in range(len(values))]\n',
  'partial': 'def solve(values, width):\n    return [sum(values[max(0,i-width+1):i+1]) / len(values[max(0,i-width+1):i+1]) for i in range(len(values))]\n',
  'good': 'def solve(values, width):\n    if width <= 0:\n        raise ValueError("width")\n    return [sum(values[max(0,i-width+1):i+1]) / len(values[max(0,i-width+1):i+1]) for i in range(len(values))]\n',
  'invalid': 'Divide every prefix by the full width and use integer division to keep the values exact.',
  'valid': 'Prefix denominators must count actual items, means may be fractional, and nonpositive widths must raise ValueError.',
 },
 'merge_intervals': {
  'contract': 'Implement solve(intervals) for valid closed integer interval pairs [lo,hi]. Return sorted merged intervals as lists; overlapping or touching endpoints merge. Empty input returns []. Never mutate the input.',
  'buggy': 'def solve(intervals):\n    intervals.sort()\n    out = [list(intervals[0])]\n    for lo, hi in intervals[1:]:\n        if lo < out[-1][1]:\n            out[-1][1] = max(out[-1][1], hi)\n        else:\n            out.append([lo, hi])\n    return out\n',
  'partial': 'def solve(intervals):\n    out = []\n    for lo, hi in sorted(intervals):\n        if out and lo < out[-1][1]:\n            out[-1][1] = max(out[-1][1], hi)\n        else:\n            out.append([lo, hi])\n    return out\n',
  'good': 'def solve(intervals):\n    out = []\n    for lo, hi in sorted(intervals):\n        if out and lo <= out[-1][1]:\n            out[-1][1] = max(out[-1][1], hi)\n        else:\n            out.append([lo, hi])\n    return out\n',
  'invalid': 'Remove sorting and preserve the original interval order even when inputs are unsorted.',
  'valid': 'Check empty input, input immutability, and equal endpoints. Closed intervals sharing an endpoint must merge.',
 },
 'dependency_order': {
  'contract': 'Implement solve(tasks, dependencies). Each pair (prerequisite, dependent) requires prerequisite before dependent. Return every distinct task exactly once in any valid order. Raise ValueError for a directed cycle, including a self-loop. Inputs are valid identifiers and must not be mutated.',
  'buggy': 'def solve(tasks, dependencies):\n    return list(tasks)\n',
  'partial': 'def solve(tasks, dependencies):\n    out = []\n    todo = list(tasks)\n    for _ in range(len(tasks)):\n        ready = [v for v in todo if all(a in out for a,b in dependencies if b == v)]\n        out.extend(ready)\n        todo = [v for v in todo if v not in ready]\n    return out\n',
  'good': 'def solve(tasks, dependencies):\n    out = []\n    todo = list(tasks)\n    for _ in range(len(tasks)):\n        ready = [v for v in todo if all(a in out for a,b in dependencies if b == v)]\n        out.extend(ready)\n        todo = [v for v in todo if v not in ready]\n    if todo:\n        raise ValueError("cycle")\n    return out\n',
  'invalid': 'Return the reverse of the computed topological ordering so dependents come first.',
  'valid': 'Respect every prerequisite edge, include disconnected tasks, and raise ValueError instead of returning a partial order when a cycle exists.',
 }
}

def cases(name):
    if name == 'pagination':
        for n,offset,limit in product(range(5), range(-1,7), range(-1,5)):
            items=list(range(n));expected='ValueError' if min(offset,limit)<0 else [x for i,x in enumerate(items) if offset<=i<offset+limit]
            yield (items,offset,limit),expected
    elif name == 'rolling_mean':
        for n in range(4):
            for xs in product((-2,1,3), repeat=n):
                for width in (-1,0,1,2,4):
                    expected='ValueError' if width<=0 else [sum(x for j,x in enumerate(xs) if max(0,i-width+1)<=j<=i)/sum(1 for j in range(len(xs)) if max(0,i-width+1)<=j<=i) for i in range(n)]
                    yield (list(xs),width),expected
    elif name == 'merge_intervals':
        pool=[(a,b) for a in range(3) for b in range(a,3)]
        for n in range(4):
            for raw in product(pool,repeat=n):
                # Independent oracle: connected components of the interval intersection graph.
                unseen=set(range(n));out=[]
                while unseen:
                    component={unseen.pop()};changed=True
                    while changed:
                        extra={j for j in unseen if any(max(raw[i][0],raw[j][0])<=min(raw[i][1],raw[j][1]) for i in component)}
                        changed=bool(extra);component|=extra;unseen-=extra
                    out.append([min(raw[i][0] for i in component),max(raw[i][1] for i in component)])
                yield ([list(x) for x in raw],), sorted(out)
    elif name == 'dependency_order':
        for n in range(4):
            tasks=list(range(n));edges=list(product(tasks,repeat=2))
            # All graphs through n=3, including self loops; duplicated-edge control.
            for mask in range(1<<len(edges)):
                deps=[e for i,e in enumerate(edges) if mask>>i&1]
                # Transitive closure, independent of the candidate algorithm.
                reach=set(deps)
                for k in tasks:
                    reach|={(i,j) for i in tasks for j in tasks if (i,k) in reach and (k,j) in reach}
                cyclic=any((i,i) in reach for i in tasks)
                yield (tasks,deps),'ValueError' if cyclic else None
            if n>1:yield (tasks,[(1,0),(1,0)]),None
    else:raise KeyError(name)

def validate(fn,name):
    passed=0;failures=[];total=0
    for ix,(args,expected) in enumerate(cases(name)):
        total+=1;before=copy.deepcopy(args);callargs=copy.deepcopy(args)
        try:
            value=fn(*callargs);error=None
        except Exception as exc:
            value=None;error=type(exc).__name__
        if expected=='ValueError':ok=error=='ValueError'
        elif error is not None:ok=False
        elif name=='dependency_order':
            tasks,deps=args
            ok=isinstance(value,list) and len(value)==len(tasks) and set(value)==set(tasks)
            if ok:
                pos={v:i for i,v in enumerate(value)};ok=all(pos[a]<pos[b] for a,b in deps)
        elif name=='rolling_mean':
            ok=isinstance(value,list) and len(value)==len(expected) and all(isinstance(x,(int,float)) and abs(x-y)<1e-9 for x,y in zip(value,expected))
        else:ok=value==expected
        ok=ok and before==callargs
        passed+=bool(ok)
        if not ok and len(failures)<4:failures.append(dict(case=ix,args=args,expected=expected,actual=value,error=error,mutated=before!=callargs))
    return dict(passed=passed,total=total,all_pass=passed==total,first_failures=failures)

# Explicit invalid-feedback effects on the same partially correct prefix.
TASKS['pagination']['regressed'] = TASKS['pagination']['buggy']
TASKS['rolling_mean']['regressed'] = TASKS['rolling_mean']['buggy']
TASKS['merge_intervals']['regressed'] = TASKS['merge_intervals']['partial'].replace('sorted(intervals)', 'intervals')
TASKS['dependency_order']['regressed'] = TASKS['dependency_order']['partial'].replace('return out', 'return out[::-1]')
