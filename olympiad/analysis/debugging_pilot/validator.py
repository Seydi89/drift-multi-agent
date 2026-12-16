"""Restricted pure-Python execution in a resource-limited subprocess.
This is defense in depth, not a general-purpose hostile-code sandbox.
"""
import ast, json, subprocess, sys
from pathlib import Path
from tasks import validate
from calibration_tasks import CALIBRATION_TASKS, validate_calibration
SAFE={'range':range,'len':len,'sum':sum,'min':min,'max':max,'list':list,'set':set,'dict':dict,'tuple':tuple,'sorted':sorted,'enumerate':enumerate,'zip':zip,'all':all,'any':any,'abs':abs,'int':int,'float':float,'bool':bool,'ValueError':ValueError}
ATTRS={'append','extend','sort','pop','remove','add','discard','get','items','keys','values','copy','count','index'}

def compile_candidate(code):
    tree=ast.parse(code)
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef) or tree.body[0].name!='solve':raise ValueError('Exactly one solve function required')
    f=tree.body[0]
    if f.decorator_list or f.returns or f.args.defaults or f.args.kw_defaults or any(a.annotation for a in f.args.args):raise ValueError('No decorators, annotations or defaults')
    for n in ast.walk(tree):
        if isinstance(n,(ast.Import,ast.ImportFrom,ast.ClassDef,ast.Global,ast.Nonlocal,ast.With,ast.AsyncFunctionDef,ast.Lambda)):raise ValueError('Unsupported syntax')
        if isinstance(n,ast.Name) and n.id.startswith('__'):raise ValueError('Private names rejected')
        if isinstance(n,ast.Attribute) and n.attr not in ATTRS:raise ValueError('Attribute rejected')
        if isinstance(n,ast.Call) and not isinstance(n.func,(ast.Name,ast.Attribute)):raise ValueError('Call rejected')
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id not in SAFE and n.func.id!='solve':raise ValueError('Unknown callable')
    env={'__builtins__':SAFE};exec(compile(tree,'<candidate>','exec'),env);return env['solve']

def check(code,task):
    proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child'],input=json.dumps(dict(code=code,task=task)),text=True,capture_output=True,timeout=8)
    if proc.returncode:raise RuntimeError('Validator exited without a result')
    return json.loads(proc.stdout)

if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(3,3));resource.setrlimit(resource.RLIMIT_AS,(256*1024**2,256*1024**2));resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    p=json.load(sys.stdin)
    try:
        judge=validate_calibration if p['task'] in CALIBRATION_TASKS else validate
        result=judge(compile_candidate(p['code']),p['task'])
    except Exception as e:result={'all_pass':False,'validation_error':str(e),'passed':0,'total':0}
    print(json.dumps(result))
