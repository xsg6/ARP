"""Recompute D4 by project from the published, code-free records."""
import json,hashlib,math
from pathlib import Path
from statistics import mean
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def same(x,y):assert math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-7),(x,y)
def validate_stats(rows,s):
    assert len(rows)==s['defects']
    same(sum(a['actual'] for a in rows),s['actual'])
    for key in ('compile','other'):
        for j in range(4):same(sum(a[key][j] for a in rows),s[key][j])
    for k in ('raw','scale','count'):
        err=[a[k]-a['actual'] for a in rows if a['n']]
        assert len(err)==s['nonempty']
        if err:same(mean(map(abs,err)),s[k]['mae'])
        else:assert s[k]['mae'] is None
        same(sum(err),s[k]['bias'])
        assert sum(x>0 for x in err)==s[k]['over']
s=read(D/'summary.json')
for k,p in [('script','forecast.py'),('plan','PLAN.md'),('d1','../dev70.json'),('d2','../d2/summary.json'),('d3','../d3/summary.json')]:
    assert sha(D/p)==s[k]
for tag,m in s['models'].items():
    f=tag+'.json';r=read(D/f)
    assert sha(D/f)==m['sha256']
    p2=D.parent/'d2'/f;p3=D.parent/'d3'/f
    assert sha(p2)==read(p2.parent/'summary.json')['models'][tag]['records_sha256']
    assert sha(p3)==read(p3.parent/'summary.json')['models'][tag]['sha256']
    d2,d3=read(p2),read(p3)
    assert set(r)==set(d2)==set(d3) and len(r)==70
    validate_stats(list(r.values()),m['all'])
    for key in ['project','bucket']:
        for k,table in m[key].items():validate_stats([v for v in r.values() if v[key]==k],table)
    for bug,x in r.items():
        assert x['project']==bug.split('-')[0]
        assert x['n']==d3[bug]['n']==x['compile'][0]+x['other'][0]
        for j,key,ref in [(1,'raw','sum'),(2,'actual','actual')]:
            same(x[key],x['compile'][j]+x['other'][j]);same(x[key],d3[bug][ref])
        train=[v for k,v in d3.items() if k.split('-')[0]!=x['project']]
        actual=sum(y['actual'] for y in train)
        same(x['scale'],x['raw']*actual/sum(y['sum'] for y in train))
        same(x['count'],x['n']*actual/sum(y['n'] for y in train))
        for arm,ent in x['orders'].items():
            base=d2[bug]['raw_'+arm]
            assert ent['rank']==base[2];same(ent['prep'],base[8])
            for b,row in ent['budgets'].items():
                t=int(b);dt=x['ns']*1e-9
                assert row[0]==int(x['actual']+base[8]>t)
                assert row[1]=={k:int(x[k]+base[8]+(dt if k=='scale' else 0)>t) for k in ['raw','count','scale']}
                assert row[2]==base[3 if t==180 else 4]
                assert row[3]==int(bool(base[2]) and base[5]+dt<=t)
                same(row[4],min(t,base[5]));same(row[5],min(t,base[5]+dt))
    for arm,metrics in m['budgets'].items():
        vs=[v['orders'][arm] for v in r.values()]
        ranks=[v['rank'] for v in vs if v['rank']]
        assert len(ranks)==metrics['positive'] and ranks.count(1)==metrics['top1']
        same(mean(1/i for i in ranks),metrics['mrr'])
        same(1000*mean(v['prep'] for v in vs),metrics['prep_ms'])
        same(mean(x['ns'] for x in r.values()),metrics['scale_ns'])
        for b in ['180','600']:
            tab=[v['budgets'][b] for v in vs];z=metrics[b]
            assert sum(a[0] for a in tab)==z['actual_tight']
            for k in ['raw','scale','count']:
                assert sum(int(t[1][k]>t[0]) for t in tab)==z[k]['fp']
                assert sum(int(t[1][k]<t[0]) for t in tab)==z[k]['fn']
            assert z['hits']==[sum(a[j] for a in tab) for j in [2,3]]
            for j in [0,1]:same(mean(a[4+j] for a in tab),z['mean_capped'][j])
    print(tag,'verified: 70 defects, four projects, two budget levels')
print('summary',sha(D/'summary.json'))
