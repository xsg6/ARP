import sys,os,collections,time,hashlib,json,tempfile,traceback,subprocess,csv,textwrap,fcntl,re
from pathlib import Path
X=Path(__file__).resolve().parent
D=X.parent/'budgeted-repair-20261213'
E=X.parent/'external-baselines-20261213'
sys.path.insert(0,str(D))
from common import HOME,BASE,POOL,NEW,GEN,MODEL,SEEDS,read,save,lines,jsonl,digest,sha,now,groups,fullsuite,gpu,semantic_id,public_input
fs=fullsuite()
# Resolve the budgeted evaluator rather than the older homonymous file.
sys.path.remove(str(D));sys.path.insert(0,str(D))
def log(what,**kw):
    row=dict(utc=now(),what=what,**kw)
    with (X/'events.jsonl').open('a') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)
def dirs(root,*names):
    for name in names:(root/name).mkdir(exist_ok=True,parents=True)
def lock(name):
    handle=(X/(name+'.lock')).open('a')
    fcntl.flock(handle,fcntl.LOCK_NB|fcntl.LOCK_EX)
    return handle
def data(tag):return X/'pools'/tag
def view(item):
    # White list model-facing fields. No developer implementation, labels, outcomes or future timings.
    return dict(id=item['id'],failure=item['failure'],regions=[{k:r[k] for k in ('id','file','context','original','start','stop')} for r in item['regions']])
def verify():
    spec=read(X/'freeze.json')
    for k,v in spec['files'].items():assert sha(HOME/k)==v,k
    token=read(X/'registration.json')
    assert token['freeze_sha256']==sha(X/'freeze.json') and len(token['commit'])==40
def normalize(s):return textwrap.dedent(s.replace('\r\n','\n')).strip('\n')
def exact(c,ref):return [normalize(s) for s in c['replacements']]==[normalize(s) for s in ref]
def checked(args,repo,logfile,timeout=240):
    rc,_=fs.timed(list(map(str,args)),repo,timeout,logfile,fs.ENV)
    if rc:raise ValueError(f'{logfile.name} rc {rc}')
    return logfile.read_text(errors='replace')
def reference_root(item):
    return NEW if item['phase']=='development' else X/'roster-data'
def subjects():
    return lines(X/'subjects.jsonl')
def hashorder(b):return digest('20261214-fixed:'+b)
def device_summary():
    return dict(cuda=os.getenv('CUDA_VISIBLE_DEVICES',''),batch=int(os.getenv('DRAW_BATCH','2')))
