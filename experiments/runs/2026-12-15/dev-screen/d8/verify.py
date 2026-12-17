"""Audit saved development traces without loading models, source text or validation caches."""
import json, hashlib, math, statistics, sys
from pathlib import Path
D=Path(__file__).resolve().parent
def load(name):
    return json.loads((D/name).read_bytes())
def sha(name):
    return hashlib.sha256((D/name).read_bytes()).hexdigest()
def compact(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def check(x,y,tol=1e-7):
    assert abs(x-y)<=tol,(x,y)
def verify_trace(m,p,e):
    obs=p[m]
    base=e['cost']
    chosen=p['selected'] if m=='gate_cost' else []
    exact=dict(zip(chosen,e['fused'])) if chosen else {}
    assert len(chosen)==len(exact) and len(e['fused'])==len(p['selected'])
    ids=list(range(p['n']))
    assert len(base)==p['n'] and sorted(obs['order'])==ids
    final=sorted(ids,key=lambda i:(-exact.get(i,base[i]),i))
    assert compact(final)==e['archived'][m] and final==obs['order']
    for c,v in exact.items():
        margin=max(1e-14,base[c]*1e-6)
        assert 0.5*base[c]-margin<=v<=1.5*base[c]+margin
    times=obs['clock']
    assert len(times)==len(ids) and [0]+times+[obs['ns']]==sorted([0]+times+[obs['ns']])
    # Independently form the set of possible winners. A singleton must be emitted.
    seen=set()
    cursor=0
    for pos,actual in enumerate(final,1):
        while True:
            low,high={},{}
            for i in ids:
                if i in exact and i not in seen:
                    eps=max(1e-14,base[i]*1e-6)
                    low[i],high[i]=0.5*base[i]-eps,1.5*base[i]+eps
                else:
                    low[i]=high[i]=exact[i] if i in seen else base[i]
            best=max((v,-i) for i,v in low.items())
            possible=[i for i in ids if (high[i],-i)>=best]
            if len(possible)==1:
                assert possible==[actual]
                ids.remove(actual)
                break
            _,rev=max((high[i],-i) for i in possible if i in exact and i not in seen)
            assert obs['trace'][cursor]==[pos,-rev]
            seen.add(-rev)
            cursor+=1
    assert len(obs['trace'])==len(seen)==cursor
    return len(seen)

assert sys.flags.optimize==0
run,lock,summary=map(load,['run.json','lock.json','summary.json'])
assert run['plan']==lock['plan']==sha('PLAN.md') and run['script']==sha('lazy.py')
assert run['start']<=lock['locked']<run['evaluation_started']<=run['finished']
assert run['phase']=='development' and run['budgets']==[180,600] and run['cpu_processes']==1
assert run['nice']>=10 and not run['gpu']
assert len(run['artifacts'])==8 and all(sha(k)==v for k,v in run['artifacts'].items())
traces={m:load(m+'_trace.json') for m in ['qwen','deepseek']}
assert compact(traces)==lock['orders_traces_and_clocks']
counts=dict(rows=0,orders=0,candidates=0,queries=0)
for name,expected in [('qwen',(1509,45,222)),('deepseek',(1264,40,199))]:
    t=traces[name]
    evidence=load(name+'_scores.json')
    base=load('../d7/'+name+'.json')
    d=load(name+'.json')
    r,s=d['records'],summary[name]
    assert d['phase']=='development' and d['blocks']==base['blocks'] and d['input_hash']==base['input_hash']
    assert len(r)==s['defects']==70 and r.keys()==t.keys()==base['records'].keys()==evidence.keys()
    assert not s['invalid']
    calls=s['calls']
    assert (s['n'],calls['eager_batches'],calls['eager'])==expected
    assert sum(p['n'] for p in t.values())==s['n']
    counts['candidates']+=s['n']
    upfront=serial=positions=0
    later,never={},{}
    for b,p in t.items():
        prior=base['records'][b]
        assert p['n']==prior['n'] and len(p['selected'])==prior['k']
        assert not r[b]['invalid'] and not r[b]['changed']
        a=r[b]['arms']
        assert len(a)==6
        for m in ('gate_cost','light_cost'):
            q=verify_trace(m,p,evidence[b])
            counts['orders']+=1
            counts['queries']+=q
            if m=='gate_cost':
                x=[j for j,c in p[m]['trace']]
                serial+=q
                positions+=len(set(x))
                upfront+=x.count(1)
                if q<prior['k']:never[b]=prior['k']-q
                if q>x.count(1):later[b]=q-x.count(1)
            else:assert q==0
            assert a[m]==prior['arms'][m]
            for suffix in ['','_lazy','_prefix']:
                rank,h1,h2,y1,y2,c,sec=a[m+suffix]
                assert rank==a[m][0] and sec==a[m][6]
                assert (rank>0)==(sec is not None) and 0<=rank<=p['n']
                ns=p[m]['clock'][rank-1] if rank and suffix=='_prefix' else p[m]['ns']
                check(c-a[m][5],ns/1e9 if suffix else 0,2e-10)
                elapsed=math.inf if sec is None else sec+c
                assert [h1,h2]==[int(elapsed<=180),int(elapsed<=600)]
                check(y1,min(elapsed,180));check(y2,min(elapsed,600))
                counts['rows']+=1
    assert calls['eager_batches']==sum(bool(p['selected']) for p in t.values())
    assert sum(len(p['selected']) for p in t.values())==calls['eager']==serial+sum(never.values())
    assert calls['before_first']==upfront and calls['serial']==serial and calls['query_positions']==positions
    assert calls['never_by_defect']==never and calls['later_by_defect']==later
    assert calls['never']==sum(never.values()) and calls['later']==serial-upfront
    assert calls['not_needed_for_first']==calls['eager']-upfront
    assert calls['min_omit_one']==min(sum(never.values())-never.get(b,0) for b in r)
    for m,v in s['arms'].items():
        data=[x['arms'][m] for x in r.values()]
        ranks=[x[0] for x in data if x[0]]
        assert v['known']==len(ranks) and v['top1']==ranks.count(1) and v['top5']==sum(i<=5 for i in ranks)
        check(v['mrr'],statistics.mean(1/i for i in ranks))
        check(v['prep_ms'],statistics.mean(x[5]*1000 for x in data))
        for j,budget in enumerate([180,600]):
            assert v['hit'][j]==sum(x[j+1] for x in data)
            check(v['capped'][j],statistics.mean(x[j+3] for x in data))
            check(v['only_validation'][j],statistics.mean(min(x[6],budget) if x[0] else budget for x in data))
    for m,v in s['pairs'].items():
        assert not v['order_changes'] and not v['rank_changes']
        check(v['dispatch_mean_us'],statistics.mean(p[m]['ns'] for p in t.values())/1000)
        check(v['dispatch_max_us'],max(p[m]['ns'] for p in t.values())/1000)
        for j in (0,1):
            left={b for b,x in r.items() if x['arms'][m][1+j]}
            right={b for b,x in r.items() if x['arms'][m+'_lazy'][1+j]}
            assert set(v['lost'][j])==left-right and set(v['gained'][j])==right-left
            check(v['delta_capped_s'][j],s['arms'][m+'_lazy']['capped'][j]-s['arms'][m]['capped'][j])
    assert s['advance']==(calls['min_omit_one']>0 and all(not any(p['lost']) for p in s['pairs'].values()))
assert (run['decision']=='stop')==any(not s['advance'] for s in summary.values())
print(json.dumps(dict(verified=counts,decision=run['decision'],run=sha('run.json'),verifier=sha('verify.py'))))
