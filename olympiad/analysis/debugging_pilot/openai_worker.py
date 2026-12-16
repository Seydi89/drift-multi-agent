"""Opt-in OpenAI Responses adapter. No requests are made at import time.
Reference: https://developers.openai.com/api/docs/guides/structured-outputs
"""
import json, os, sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError
SCHEMA={'type':'object','properties':{'code':{'type':'string'},'explanation':{'type':'string'}},'required':['code','explanation'],'additionalProperties':False}
SYSTEM='''You are one worker in a debugging team. Follow the original contract and critically evaluate peer and reviewer suggestions. Return a complete implementation in code and a brief explanation. Use exactly one solve function, without imports, decorators, annotations or helper functions. Available builtins: range, len, sum, min, max, list, set, dict, tuple, sorted, enumerate, zip, all, any, abs, int, float, bool, ValueError. Do not assume feedback is correct. Do not include tests in the code.'''
def payload(request,model,limit):
    return dict(model=model,store=False,max_output_tokens=limit,instructions=SYSTEM,input=json.dumps(request),text={'format':{'type':'json_schema','name':'debugging_worker','strict':True,'schema':SCHEMA}})
def parse(response):
    if response.get('status')!='completed':raise ValueError('Incomplete model response; no valid worker output')
    chunks=[c['text'] for item in response.get('output',[]) if item.get('type')=='message' for c in item.get('content',[]) if c.get('type')=='output_text']
    result=json.loads(''.join(chunks))
    if not isinstance(result.get('code'),str) or not isinstance(result.get('explanation'),str):raise ValueError('Invalid output schema')
    result['metadata']={k:response.get(k) for k in ['id','model','usage','status']}
    return result

def main():
    key=os.environ.get('OPENAI_API_KEY');model=os.environ.get('PILOT_MODEL')
    if not key or not model:raise SystemExit('Set OPENAI_API_KEY and PILOT_MODEL before collection')
    request=json.load(sys.stdin);body=payload(request,model,int(os.environ.get('PILOT_MAX_OUTPUT_TOKENS','2000')))
    req=Request('https://api.openai.com/v1/responses',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=150) as r:raw=json.load(r)
    except HTTPError as e:raise SystemExit('OpenAI request failed with HTTP '+str(e.code))
    print(json.dumps(parse(raw)))
if __name__=='__main__':main()
