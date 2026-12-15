"""Verify the published offline replay, no source corpora or network needed. Python 3 and NumPy."""
import json,hashlib,sys,collections,math
from pathlib import Path
from zipfile import ZipFile
import numpy as np
d=Path(__file__).resolve().parent
def read(p):return json.loads((d/p).read_bytes())
def sha(data):return hashlib.sha256(data).hexdigest()
def eq(x,y):
    if x is None or y is None:assert x==y
    else:assert np.allclose(x,y,rtol=0,atol=1e-12),(x,y)
def check():
    a=read('audit.json')
    assert a['packaging']==sha((d/'package_replay.py').read_bytes())
    assert a['archive_sha256']==sha((d/'replay.zip').read_bytes())
    assert a['checksums_checked']==628 and not a['live_complete']
    archive=ZipFile(d/'replay.zip');assert archive.testzip() is None
    assert set(archive.namelist())|{'independent-summary.json','report.md'}==set(a['files'])
    for f,s in a['files'].items():
        assert sha(archive.read(f) if f in archive.namelist() else (d/f).read_bytes())==s
    def j(n):return json.loads(archive.read(n))
    jobs=j('checks/jobs.json');assert len(jobs)==628
    assert collections.Counter(k.split('-')[0] for k in jobs)==a['phase_counts']
    assert j('config/registration.json')['commit']==a['frozen_commit']
    assert len(set(j('config/timing-cohort.json')))==40
    summary=read('independent-summary.json')
    ids=j('config/partitions.json')
    assert collections.Counter(ids.values())==dict(independent=323,development=78,seen_project=43)
    groups=0;rows=0;intervals=0
    for directory,ref in a['groups'].items():
        phase,model,kind,*extra=directory.split('/')
        mi=directory+'/metrics.json';m=j(mi)
        if not extra:assert jobs['report-%d-%s-%s'%(a['models'].index(model),phase,kind)]['sha256']==sha(archive.read(mi))
        raw=[json.loads(b) for b in archive.read(directory+'/by-defect.jsonl').splitlines()]
        bugs=sorted(k for k,v in ids.items() if v==phase)
        assert len(raw)==ref['rows']==len(bugs)*11 and len(m['metrics'])==11
        assert sum(m['candidate_statuses'].values())==m['n']==ref['n']
        by={(v['arm'],v['defect']):v for v in raw}
        assert len(by)==len(raw)
        if phase=='independent' and not extra:
            record=summary[model][kind]
            assert all(record[k]==m[k] for k in record if k!='overlap')
            assert record['overlap']==j(directory+'/overlap.json')['count']
        for arm,met in m['metrics'].items():
            rr=[]
            for b in bugs:
                v=by[arm,b];r=v['correct_ranks']
                assert r==sorted(set(r)) and all(1<=n<=v['n'] for n in r)
                eq(v['rr'],1/r[0] if r else None)
                assert v['top1']==int(1 in r) and v['top5']==int(bool(r) and r[0]<=5)
                if r:rr.append(1/r[0])
                for c in ['resident','validation_only']:
                    assert 0<=v[c+'180']<=v[c+'600']<=v[c+'1800']<=int(bool(r))
                for t in ['180','600','1800']:assert v['resident'+t]<=v['validation_only'+t]
            assert len(rr)==m['known_repairable'] and sum(len(by[arm,b]['correct_ranks']) for b in bugs)==m['positives']
            assert sum(by[arm,b]['n'] for b in bugs)==m['n']
            eq(met['mrr'],np.mean(rr) if rr else None)
            for k,n in met.items():
                if k!='mrr':assert sum(by[arm,b][k] for b in bugs)==n
        for pair,metrics in m['comparisons'].items():
            left,right=pair.split('-vs-')
            for k,stat in metrics.items():
                diff=np.array([float(by[left,b][k])-float(by[right,b][k]) for b in bugs
                               if by[left,b][k] is not None and by[right,b][k] is not None])
                assert len(diff)==stat['n']
                if not len(diff):assert stat['delta'] is None;continue
                eq(diff.mean(),stat['delta'])
                assert [stat[v] for v in ('win','tie','loss')]==[int(f.sum()) for f in (diff>0,diff==0,diff<0)]
                sampled=np.random.default_rng(20261214).choice(diff,(3000,len(diff))).mean(axis=1)
                eq(np.quantile(sampled,[.025,.975]),stat['ci95'])
                intervals+=1
        groups+=1;rows+=len(raw)
    assert groups>=12 and rows>=19536
    print('OK',groups,'groups',rows,'defect-policy records',intervals,'paired intervals',np.__version__)
if __name__=='__main__':check()
