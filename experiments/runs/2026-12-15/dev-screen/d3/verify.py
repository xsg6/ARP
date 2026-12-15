"""Offline verification. Only the published aggregate and per-defect files are required."""
from pathlib import Path
from collections import Counter
from statistics import mean
import json,hashlib
wd=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def eq(v,w):assert abs(v-w)<1e-6,(v,w)
s=read(wd/'summary.json')
assert s['script']==sha(wd/'pressure.py') and s['plan']==sha(wd/'PLAN.md')
assert s['d1']==sha(wd.parent/'dev70.json') and s['d2']==sha(wd.parent/'d2/summary.json')
for tag,m in s['models'].items():
    f=wd/(tag+'.json');g=wd.parent/'d2'/f.name
    assert sha(f)==m['sha256'] and sha(g)==read(wd.parent/'d2/summary.json')['models'][tag]['records_sha256']
    rows=read(f);d2=read(g)
    assert len(rows)==70 and set(rows)==set(d2)
    for budget,both in m['budgets'].items():
        b=int(budget)
        for arm,ss in both.items():
            count=Counter();changed=0
            assert ss['nonempty']==sum(r['n']>0 for r in rows.values())
            quality='light' if arm=='light' else 'gate_multi'
            cost=arm+'_cost'
            for bug,r in rows.items():
                p=r['plans'][arm]
                t=p['budgets'][budget]
                pred=r['sum']+p['charge']>b
                obs=r['actual']+p['charge']>b
                assert pred==t['cost']
                count[f'P{int(pred)}A{int(obs)}']+=1
                changed+=int(not pred and not p['same'])
                for method,orig in [('base',cost),('quality',quality),('switch',cost if pred else quality)]:
                    prior=d2[bug][orig];v=t[method]
                    assert v[0]==prior[2]
                    if method=='switch':eq(v[3],p['charge']+t['ns']/1e9)
                    else:eq(v[3],prior[8])
                    secs=prior[5]-prior[8]+v[3] if prior[2] else float('inf')
                    assert v[1]==int(secs<=b)
                    eq(v[2],min(secs,b))
            assert ss['matrix']==count and changed==ss['changed']
            for method in ['base','quality','switch']:
                vs=[r['plans'][arm]['budgets'][budget][method] for r in rows.values()]
                ranks=[v[0] for v in vs if v[0]]
                st=ss[method]
                assert len(ranks)==st['positive'] and st['top1']==ranks.count(1)
                eq(st['mrr'],mean(1/i for i in ranks))
                assert sum(v[1] for v in vs)==st['hits']
                eq(st['seconds'],mean(v[2] for v in vs))
                eq(st['prep_ms'],1000*mean(v[3] for v in vs))
            for k,mtr in ss.items():
                if not k.startswith('vs_'):continue
                _,other,policy=k.split('_')
                delta={};loss=[];down=[]
                for bug,r in rows.items():
                    x=r['plans'][arm]['budgets'][budget]['switch']
                    y=r['plans'][other]['budgets'][budget][policy]
                    delta[bug]=x[2]-y[2]
                    if x[0]>y[0]:down.append(bug)
                    if x[1]<y[1]:loss.append(bug)
                assert sorted(loss)==sorted(mtr['hit_losses']) and sorted(down)==sorted(mtr['rank_losses'])
                eq(mean(delta.values()),mtr['delta_s'])
                leave={bug:mean(t for a,t in delta.items() if a!=bug) for bug in rows}
                eq(max(leave.values()),mtr['max_leave_one_out_s'])
                eq(leave[mtr['omitted']],mtr['max_leave_one_out_s'])
    print('verified',tag,len(rows),'development defects, 2 budgets, 2 scorers, 3 policies')
print('summary',sha(wd/'summary.json'))
