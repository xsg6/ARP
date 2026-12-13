from pathlib import Path
import sys, time, json, os, collections, math, hashlib
import numpy as np
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'budgeted-repair-20261213'
sys.path.insert(0,str(PREV))
from common import read,save,lines,groups,jsonl,sha,now,SRC,POOL,HOME,NEW,MODEL,SEEDS,GEN,BASE,gpu
ODS=BASE/'chapter3-supplement-20261208/ods/scores.jsonl'
C=SRC/'external/compass'
A=SRC/'external/apostle'
def getdata(tag='historical'):
    if tag=='historical':
        raw=lines(PREV/'historical.jsonl')
        a=[r for r in raw if r['part'] in ('validation','target')]
        bugs=read(SRC/'splits.json')['primary']['target_defects']
        assert len(bugs)==197 and sum(r['part']=='target' for r in a)==4493
    else:
        a=lines(NEW/tag/'pool.jsonl')
        for r in a:r['part']='target'
        bugs=[b['id'] for b in read(PREV/'new-cohort.json')]
    assert len(set(r['id'] for r in a))==len(a)
    assert all((r['defect'] in bugs)==(r['part']=='target') for r in a)
    return a,sorted(bugs)
def record(name,**info):
    r=dict(utc=now(),name=name,**info)
    print(json.dumps(r,default=str),flush=True)
    with (HERE/'events.jsonl').open('a') as f:f.write(json.dumps(r,default=str)+'\n')
def freeze():
    files=[HERE/'protocol.json',PREV/'historical.jsonl',PREV/'semantic.jsonl',PREV/'semantic-predictions.json',PREV/'apostle-scores.json',PREV/'replay/historical/orders.jsonl',PREV/'common.py',SRC/'splits.json',SRC/'apostle.py',SRC/'features.py',SRC/'compass_model.py',C/'full-scores.npz',C/'passing-scores.npz',ODS,HOME/'models'/MODEL/'download-manifest.json']
    files+=[C/('contrastive-'+str(s)+'.pt') for s in SEEDS]
    files+=list(HERE.glob('*.py'))
    checks={str(p.relative_to(HOME)):sha(p) for p in files}
    current=HERE/'inputs.json'
    if current.exists():
        for k,v in read(current)['sha256'].items(): assert checks[k]==v,k
    else:
        save(current,dict(utc=now(),versions=read(PREV/'versions.json'),sha256=checks))
    record('preflight',files=len(files))
if __name__=='__main__':freeze()
