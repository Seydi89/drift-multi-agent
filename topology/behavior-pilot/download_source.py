"""Download source only. No API key, inference, or automatic rebuild."""
import hashlib
import json
import urllib.request
from pathlib import Path

base=Path(__file__).resolve().parent
dest=base/'source'/'MAST_full.json'
if dest.exists(): raise SystemExit('Source already exists; leaving it untouched.')
dest.parent.mkdir(exist_ok=True)
url='https://huggingface.co/datasets/mcemri/MAST-Data/resolve/main/MAD_full_dataset.json'
temp=dest.with_suffix('.partial')
if temp.exists(): raise SystemExit('Partial download exists; inspect/remove it before retrying.')
with urllib.request.urlopen(url,timeout=120) as response,temp.open('xb') as output:
 while chunk:=response.read(1024*1024):output.write(chunk)
expected=json.loads((base/'packet'/'freeze_manifest.json').read_text())['full_source_sha256']
actual=hashlib.sha256(temp.read_bytes()).hexdigest()
if actual!=expected:raise SystemExit('Source differs from frozen release. Kept .partial; do not rebuild this packet with it.')
temp.rename(dest)
print('Downloaded frozen source; no conversations executed or features measured.')
