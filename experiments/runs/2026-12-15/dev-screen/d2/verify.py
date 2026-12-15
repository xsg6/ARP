"""Verify archived D2 without generator data or access to the queue."""
from pathlib import Path
from statistics import mean
import hashlib, json
from collections import Counter
wd=Path(__file__).resolve().parent
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
s=read(wd/'summary.json')
d=read(wd.parent/'dev70.json')
assert s['d1']==sha(wd.parent/'dev70.json')
assert s['script']==sha(wd/'audit.py') and s['plan']==sha(wd/'PLAN.md')
assert d['script']==sha(wd.parent/'screen.py') and d['protocol']==sha(wd.parent/'PLAN.md')
for name,info in s['models'].items():
    p=wd/(name+'.json')
    assert info['records_sha256']==sha(p)
    rec=read(p)
    ref=next(v['records'] for k,v in d['models'].items() if k.lower().startswith(name))
    assert set(rec)==set(ref) and len(rec)==70
    for bug,r in rec.items():
        assert len(r)==15
        for k,(before,after,ns) in ref[bug]['arms'].items():
            assert r['raw_'+k][:6]==before and r[k][:6]==after
        for k,w in r.items():
            assert sum(w[9].values())==w[0]
            assert w[3]<=w[4] and 0<=w[5]<=600 and w[8]>=0
            if w[2]:assert w[6]<w[2] and w[7]>=0
            else:assert w[3:8]==[0,0,600,None,None]
    for proj,table in [('all',info['all']['arms']),*info['projects'].items()]:
        subset=[r for b,r in rec.items() if proj=='all' or b.split('-')[0]==proj]
        for k,stats in table.items():
            vals=[r[k] for r in subset]
            ranks=[v[2] for v in vals if v[2]]
            assert stats['defects']==len(vals) and stats['positive']==len(ranks)
            assert stats['mrr']==(round(mean(1/r for r in ranks),6) if ranks else None)
            assert stats['top1']==ranks.count(1)
            assert stats['first_errors']==sum((Counter(v[9]) for v in vals),Counter())
            for j,x in [(0,'f5'),(1,'p5'),(3,'h180'),(4,'h600'),(6,'pre_fails'),(7,'pre_seconds'),(8,'overhead_s')]:
                assert abs(sum((v[j] or 0) for v in vals)-stats[x])<1e-8
            for t in (180,600):
                assert stats['mean'+str(t)]==round(mean(min(t,v[5]) for v in vals),6)
    for pair,v in info['all']['contrasts'].items():
        a,b=pair.split('-')
        for outcome,j in [('delta_600',5),('delta_mrr',2)]:
            ds={k:(r[a][5]-r[b][5] if j==5 else 1/r[a][2]-1/r[b][2]) for k,r in rec.items() if j==5 or r[a][2]}
            loo=[mean(x for k,x in ds.items() if k!=bug) for bug in ds]
            assert abs(v[outcome]['full']-mean(ds.values()))<1e-7
            assert abs(v[outcome]['omit_min'][1]-min(loo))<1e-7
            assert abs(v[outcome]['omit_max'][1]-max(loo))<1e-7
        assert sorted(v['rank_losses'])==sorted(k for k,r in rec.items() if r[a][2]>r[b][2])
        assert sorted(v['hit_losses'])==sorted(k for k,r in rec.items() if r[a][3]<r[b][3] or r[a][4]<r[b][4])
    print(name, 'OK', len(rec), 'development defects', len(table), 'orders', len(info['projects']), 'projects')
print('summary',sha(wd/'summary.json'))
