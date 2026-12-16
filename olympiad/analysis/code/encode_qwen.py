"""Pinned Qwen embeddings of existing units, with atomic resumable checkpoints."""
import argparse,hashlib,json,os,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
MODEL='Qwen/Qwen3-Embedding-0.6B'
REVISION='97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3'
def fingerprint(texts):return hashlib.sha256(json.dumps(texts).encode()).hexdigest()
def validate(V,texts,expected_dim=1024):
 if V.shape!=(len(texts),expected_dim):raise ValueError('Embedding shape mismatch')
 good=np.isfinite(V).all(axis=1)
 if np.any(np.isfinite(V).any(axis=1)!=good):raise ValueError('Partially written rows')
 if not np.allclose(np.linalg.norm(V[good],axis=1),1,atol=2e-5):raise ValueError('Non-unit embedding')
 return good
def save(path,V,receipt):
 temp=path.with_suffix('.tmp.npz');np.savez_compressed(temp,full=V,receipt=json.dumps(receipt));os.replace(temp,path)
def main():
 p=argparse.ArgumentParser();p.add_argument('--batch-size',type=int,default=8);p.add_argument('--device',default='cpu');p.add_argument('--threads',type=int,default=4);p.add_argument('--limit',type=int);p.add_argument('--dtype',choices=['float32','bfloat16'],default='float32');args=p.parse_args()
 import torch,transformers
 from transformers import AutoTokenizer,AutoModel
 torch.set_num_threads(args.threads)
 texts=json.loads((ROOT/'results/texts.json').read_text());out=ROOT/'results_encoder_comparison';out.mkdir(exist_ok=True);path=out/'qwen_embeddings.npz'
 receipt=dict(model=MODEL,revision=REVISION,texts_sha256=fingerprint(texts),prompt='',pooling='last non-padding token, L2 normalized',dtype=args.dtype,truncation=False,max_context=32768,torch=torch.__version__,transformers=transformers.__version__,device=args.device)
 V=np.full((len(texts),1024),np.nan,np.float32)
 if path.exists():
  old=np.load(path);previous=json.loads(str(old['receipt']))
  if any(previous[k]!=receipt[k] for k in ['model','revision','texts_sha256','prompt','pooling','dtype','truncation']):raise ValueError('Incompatible checkpoint')
  V=old['full']
 done=validate(V,texts)
 if done.all():print('Qwen cache already complete');return
 if path.exists() and any(previous[key]!=receipt[key] for key in ['device','torch','transformers']):raise ValueError('Partial checkpoint runtime differs; keep it separate and start a new cache')
 tokenizer=AutoTokenizer.from_pretrained(MODEL,revision=REVISION,padding_side='left')
 lengths=[len(tokenizer.encode(t,add_special_tokens=True)) for t in texts]
 if max(lengths)>32768:raise ValueError('Context exceeds model capacity; no silent truncation')
 receipt.update(token_lengths=lengths,max_tokens=max(lengths),total_tokens=sum(lengths))
 todo=sorted(np.flatnonzero(~done),key=lambda i:lengths[i]);todo=todo[:args.limit] if args.limit else todo
 if not todo:print('Already complete',flush=True);return
 model=AutoModel.from_pretrained(MODEL,revision=REVISION,torch_dtype=getattr(torch,args.dtype),attn_implementation='sdpa').to(args.device).eval();start=time.time()
 with torch.inference_mode():
  for b in range(0,len(todo),args.batch_size):
   ii=todo[b:b+args.batch_size];inputs=tokenizer([texts[i] for i in ii],padding=True,truncation=False,return_tensors='pt').to(args.device)
   h=model(**inputs,use_cache=False).last_hidden_state[:,-1,:];Y=torch.nn.functional.normalize(h.float(),p=2,dim=1).cpu().numpy();V[ii]=Y
   save(path,V,receipt)
   print(f'{int(np.isfinite(V).all(1).sum())}/{len(texts)} units; {time.time()-start:.1f}s; batch max {max(lengths[i] for i in ii)} tokens',flush=True)
 receipt['complete']=bool(validate(V,texts).all());save(path,V,receipt);(out/'encoding.json').write_text(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
