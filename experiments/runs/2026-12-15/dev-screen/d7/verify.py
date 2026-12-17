"""Independent audit of the stored D7 records and the previous development baselines."""
from pathlib import Path
import hashlib, json, statistics, math, sys
from collections import Counter
folder=Path(__file__).resolve().parent
def load(name):
    return json.loads((folder/name).read_bytes())
def check(x,y,tol=1e-7):
    assert math.isclose(x,y,rel_tol=0,abs_tol=tol), (x,y)
def digest(name):
    return hashlib.sha256((folder/name).read_bytes()).hexdigest()
assert sys.flags.optimize==0
run=load('run.json')
assert run['phase']=='development' and run['plan']==digest('PLAN.md') and run['script']==digest('shortlist.py')
assert run['start']<=run['locked_before_labels']<run['finished']
assert all(digest(k)==v for k,v in run['artifacts'].items())
prior=load('../dev70.json')
summary=load('summary.json')
n=0
for model,tag,expected in [('qwen','Qwen2.5-Coder-7B-Instruct',(1509,45,222,60,7)),('deepseek','deepseek-coder-6.7b-instruct',(1264,40,199,48,7))]:
    d=load(model+'.json')
    old=prior['models'][tag]['records']
    r=d['records']; s=summary[model]
    assert d['phase']=='development' and d['blocks']==prior['blocks']
    assert len(r)==s['defects']==70 and r.keys()==old.keys()
    assert tuple(s[k] for k in ['n','triggered','k','replaced','top_missed'])==expected
    assert s['triggered']==sum(v['k']>0 for v in r.values())
    assert s['list_changed']==sum(v['replaced']>0 for v in r.values())
    for k in ['n','reordered','replaced','top_missed','k']:
        assert sum(v[k] for v in r.values())==s[k]
    for b,v in r.items():
        a=v['arms']
        assert len(a)==7 and v['n']==old[b]['n'] and 0<=v['replaced']<=v['k']<=min(5,v['n'])
        assert a['d7'][0]==a['d7_stress'][0] and a['d7'][6]==a['d7_stress'][6]
        assert a['light_cost'][0]==a['light_d7'][0] and a['light_cost'][6]==a['light_d7'][6]
        for variant,base,ns in [('d7','gate_cost','ns'),('light_d7','light_cost','light_ns')]:
            check(a[variant][5]-a[base][5],v[ns]/1e9,2e-10)
        if not v['reordered']:
            assert a['d7'][0]==a['gate_cost'][0] and a['d7'][6]==a['gate_cost'][6]
        for m in ['light_cost','gate_cost','light']:
            x=old[b]['arms'][m][0]
            assert x[2:5]==a[m][:3]
            check(x[5],a[m][4],1e-6)
        for m,(rank,h1,h2,y1,y2,c,t) in a.items():
            assert (rank>0)==(t is not None)==bool(a['light'][0]) and 0<=rank<=v['n']
            elapsed=math.inf if t is None else t+c
            assert [h1,h2]==[int(elapsed<=180),int(elapsed<=600)]
            check(y1,min(elapsed,180)); check(y2,min(elapsed,600))
            n+=1
    for m,t in s['arms'].items():
        vs=[v['arms'][m] for v in r.values()]
        ranks=[v[0] for v in vs if v[0]]
        assert t['known']==len(ranks) and t['top1']==ranks.count(1) and t['top5']==sum(x<=5 for x in ranks)
        check(t['mrr'],statistics.mean(1/x for x in ranks))
        check(t['prep_ms'],statistics.mean(v[5]*1000 for v in vs))
        for j,budget in enumerate([180,600]):
            assert t['hit'][j]==sum(v[j+1] for v in vs)
            check(t['capped'][j],statistics.mean(v[3+j] for v in vs))
            check(t['only_validation'][j],statistics.mean(min(v[6],budget) if v[0] else budget for v in vs))
    passed=[]
    for m,diff in s['paired'].items():
        both={b:(v['arms'][m],v['arms']['d7']) for b,v in r.items()}
        gains=[x[4]-y[4] for x,y in both.values()]
        check(diff['saved_s'],sum(gains)/len(gains))
        check(diff['min_loo_s'],(sum(gains)-max(gains))/(len(gains)-1))
        assert set(diff['losses'])=={b for b,(x,y) in both.items() if x[0]<y[0]}
        assert set(diff['wins'])=={b for b,(x,y) in both.items() if x[0]>y[0]}
        assert diff['prefix_changes']=={b:[x[0],y[0],x[6],y[6]] for b,(x,y) in both.items() if (x[0],x[6])!=(y[0],y[6])}
        for j in (1,2):
            assert set(diff['lost'][j-1])=={b for b,(x,y) in both.items() if x[j]>y[j]}
            assert set(diff['gained'][j-1])=={b for b,(x,y) in both.items() if x[j]<y[j]}
        if m in ('light_cost','gate_cost'):
            passed.append(sum(gains)>max(gains) and sum(gains)>0 and not diff['losses'] and not any(diff['lost']))
    assert s['advance']==all(passed)
assert (run['decision']=='stop')==any(not d['advance'] for d in summary.values())
print(json.dumps(dict(verified_rows=n,defects=70,candidates=sum(s['n'] for s in summary.values()),decision=run['decision'])))
