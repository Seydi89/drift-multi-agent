"""Transport test only: NOT a language model or a model of swarm behavior."""
import json,sys
from pilot import COLLECTION_TASKS as TASKS
if __name__=='__main__':
    p=json.load(sys.stdin);state='partial' if p['round']<4 else 'good'
    print(json.dumps(dict(code=TASKS[p['task']][state],explanation='Deterministic transport check.',metadata={'source':'mock_transport'})))
