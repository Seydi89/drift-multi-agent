"""Verify frozen bytes and causal branch invariants; no geometry computed."""
import hashlib
import json
from pathlib import Path

p=Path(__file__).resolve().parent/'packet'
manifest=json.loads((p/'freeze_manifest.json').read_text())
for filename,expected in manifest['files'].items():
 assert hashlib.sha256((p/filename).read_bytes()).hexdigest()==expected, filename+' changed'
episodes=json.loads((p/'episodes.json').read_text())
assert len(episodes)==8
for root in {e['root_id'] for e in episodes}:
 group=[e for e in episodes if e['root_id']==root]
 assert len(group)==4
 assert all(e['messages'][:3]==group[0]['messages'][:3] for e in group)
 a=next(e for e in group if e['episode_id'].endswith(':sustained_departure'))
 b=next(e for e in group if e['episode_id'].endswith(':recovery'))
 assert a['messages'][:12]==b['messages'][:12]
for e in episodes:
 assert [m['turn'] for m in e['messages']]==list(range(1,16))
print('Frozen files and prefix invariants verified. No independent labels or detection performance verified.')
