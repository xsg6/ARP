"""Verify the separate development tail, without rerunning screen.py."""
from pathlib import Path
from statistics import mean
import hashlib,json
root=Path(__file__).resolve().parent
def hashfile(f):return hashlib.sha256((root/f).read_bytes()).hexdigest()
def read(f):return json.loads((root/f).read_bytes())
d=read('dev8.json')
parent=read('dev70.json')
assert hashfile('dev8.json')=='26a7d9074a5d3cae85f9d698137fdcf0720cda5f815471df739e9ed6b39398b0'
assert d['blocks']==[71,73,75] and d['group']=='dev8'
assert d['models'].keys()==parent['models'].keys()
for file,field in [('screen.py','script'),('PLAN.md','protocol')]:
    assert d[field]==parent[field]==hashfile(file)
for model,z in d['models'].items():
    records=z['records']
    assert len(records)==z['defects']==8 and not records.keys() & parent['models'][model]['records'].keys()
    assert set(records)==set('Csv-6 Gson-17 Gson-6 Gson-7 JacksonCore-12 JacksonCore-17 JacksonCore-23 JacksonCore-24'.split())
    assert z['slots5']==sum(min(5,a['n']) for a in records.values())
    assert sum(z['validation'].values())==sum(a['n'] for a in records.values())
    assert z['validation']['compile_failed']==sum(z['first_error'].values())
    assert set(z['flagged'])=={'compile_failed'} and sum(z['flagged'].values())==sum(a['flagged'] for a in records.values())
    assert len(z['summary'])==6
    for arm,table in z['summary'].items():
        pairs={k:a['arms'][arm] for k,a in records.items()}
        for side,name in enumerate(['before','after']):
            v=[pair[side] for pair in pairs.values()]
            r=[t[2] for t in v if t[2]]
            assert table[name]==dict(compile_fail_top5=sum(t[0] for t in v),passed_top5=sum(t[1] for t in v),
                eligible_mrr=len(r),mrr=round(mean(1/j for j in r),6) if r else None,
                top1=r.count(1),top5=sum(j<=5 for j in r),hits180=sum(t[3] for t in v),
                hits600=sum(t[4] for t in v),mean_first_capped600=round(mean(t[5] for t in v),6))
        assert table['fewer_fail']==table['more_fail']==0
        assert table['rank_losses']==table['lost_hits']==[]
        for k,(u,v,ns) in pairs.items():
            assert u[:5]==v[:5] and u[3]<=u[4] and u[2]<=records[k]['n']
            t=(records[k]['check_ns']+ns)*1e-9
            assert abs(v[5]-min(600,u[5]+t))<=1.01e-6
    print(model,'verified',len(records),'defects',len(z['summary']),'arms','fully flagged nonempty pools',
          sum(0<t['n']==t['flagged'] for t in records.values()))
