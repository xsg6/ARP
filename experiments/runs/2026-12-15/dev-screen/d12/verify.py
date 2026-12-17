"""Independent D12 audit. Uses only D10 and D12 publication folders. No model calls."""
import hashlib,json,math,sys
from pathlib import Path
from statistics import fmean
D=Path(__file__).resolve().parent
OLD=D.parent/'d10'
def get(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(x,y):
    assert math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-8),(x,y)
def check():
    assert not sys.flags.optimize
    run=get(D/'run.json')
    lock=get(D/'lock.json')
    old=get(OLD/'lock.json')
    assert run['phase']=='development' and run['budgets']==[180,600]
    assert run['cpu_processes']==1 and run['nice']==15 and run['gpu'] is False
    assert run['start']<=lock['locked']<=run['evaluation_started']<=run['finished']
    assert sha(D/'PLAN.md')==lock['plan']==run['plan']
    assert sha(D/'pair.py')==lock['script']==run['script']
    assert sha(OLD/'lock.json')==lock['input_lock']
    assert all(sha(D/k)==h for k,h in run['artifacts'].items())
    assert lock['input_hash']==old['input_hash'] and max(lock['blocks'])<70
    report=dict(phase='development',run_sha256=sha(D/'run.json'),checks={})
    summary=get(D/'summary.json')
    orig=['light','gate_multi','gate_cost','light_cost']
    new={'d12':('gate_multi','gate_cost'),'light_d12':('light','light_cost')}
    arms=set(orig+list(new))
    advance=True
    for g in ('qwen','deepseek'):
        assert sha(OLD/(g+'.json'))==run['event_files'][g]
        src=get(OLD/(g+'.json'))
        assert src['phase']=='development' and src['input_hash']==old['input_hash'][g] and src['blocks']==lock['blocks']
        assert sha(OLD/(g+'_scores.json'))==old['scores'][g]
        assert sha(OLD/(g+'_orders.json'))==old['orders'][g]
        assert sha(D/(g+'_orders.json'))==lock['orders'][g]
        inputs=get(OLD/(g+'_scores.json'))
        prev=get(OLD/(g+'_orders.json'))
        orders=get(D/(g+'_orders.json'))
        results=get(D/(g+'.json'))
        assert results.keys()==summary[g].keys()=={'180','600'}
        assert len(prev)==70 and sum(x['n'] for x in prev.values())==lock['candidates'][g]
        assert sum(len(x['selected']) for x in prev.values())==lock['calls'][g]
        assert sum(bool(x['selected']) for x in prev.values())==lock['triggered'][g]
        report['checks'][g]={}
        for j,key in enumerate(('180','600')):
            B=int(key)
            res=results[key]
            plan=orders
            s=summary[g][key]
            assert plan.keys()==res.keys()==prev.keys()==inputs.keys()==src['records'].keys()
            for bug,z in res.items():
                o=plan[bug]
                v=inputs[bug]
                ref=src['records'][bug]
                ev=ref['events']
                n=len(ev)
                assert n==prev[bug]['n'] and z.keys()==o['order'].keys()==o['prep'].keys()==arms
                ct=[p/u for p,u in zip(v['light'],v['light_cost'],strict=True)]
                assert len(ct)==n
                for i in range(n):
                    assert abs(ct[i]-v['gate_multi'][i]/v['gate_cost'][i])<1e-12
                for m in orig:
                    assert o['order'][m]==prev[bug]['order'][m]==sorted(range(n),key=lambda i:-v[m][i])
                    assert o['prep'][m]==prev[bug]['prep'][m]
                    a=ref['arms'][m]
                    assert z[m]==[a[0],a[1+j],a[3+j],a[5],a[6]]
                for m,(q,c) in new.items():
                    assert type(o['ns'][m]) is int and o['ns'][m]>=0
                    assert o['prep'][m]==prev[bug]['prep'][c]+o['ns'][m]/1e9
                    left=set(range(n))
                    result=o['order'][m]
                    emitted=0
                    while left:
                        first_q=min(left,key=lambda i:(-v[q][i],i))
                        first_c=min(left,key=lambda i:(-v[c][i],i))
                        assert result[emitted]==first_c
                        left.remove(first_c)
                        emitted+=1
                        if first_q!=first_c:
                            assert result[emitted]==first_q
                            left.remove(first_q)
                            emitted+=1
                    assert emitted==len(result)==n
                    # Check the bound separately at every single output position.
                    for t in range(n):
                        leader=min(result[t:],key=lambda i:(-v[q][i],i))
                        assert leader in result[t:t+2]
                for m in arms:
                    seq=o['order'][m]
                    assert sorted(seq)==list(range(n))
                    k=next((t for t,i in enumerate(seq,1) if ev[i][1]),0)
                    elapsed=math.fsum(ev[i][0] for i in seq[:k]) if k else math.inf
                    end=elapsed+o['prep'][m]
                    assert z[m][:2]==[k,int(end<=B)]
                    eq(z[m][2],min(B,end))
                    eq(z[m][3],o['prep'][m])
                    if k:eq(z[m][4],elapsed)
                    else:assert z[m][4] is None
            assert s['arms'].keys()==arms and s['pairs'].keys()==arms-{'d12'}
            for m,a in s['arms'].items():
                v=[z[m] for z in res.values()]
                k=[x[0] for x in v if x[0]]
                assert len(k)==a['known'] and sum(x[1] for x in v)==a['hits']
                assert a['top1']==k.count(1) and a['top5']==sum(i<=5 for i in k)
                eq(a['mrr'],fmean(1/i for i in k))
                eq(a['capped_s'],fmean(x[2] for x in v))
                eq(a['prep_ms'],1000*fmean(x[3] for x in v))
                eq(a['first_s_among_hits'],fmean(x[3]+x[4] for x in v if x[1]))
                eq(a['validation_only_s'],fmean(min(B,x[4]) if x[0] else B for x in v))
                eq(a['extra_dispatch_us'],fmean(x['ns'].get(m,0) for x in plan.values())/1000)
            keep=True
            for m,a in s['pairs'].items():
                p={k:(z[m],z['d12']) for k,z in res.items()}
                assert a['changed']==sum(o['order'][m]!=o['order']['d12'] for o in plan.values())
                assert a['earlier']==[k for k,(x,y) in p.items() if x[0]>y[0]]
                assert a['later']==[k for k,(x,y) in p.items() if x[0]<y[0]]
                assert a['lost']==[k for k,(x,y) in p.items() if x[1]>y[1]]
                assert a['gained']==[k for k,(x,y) in p.items() if x[1]<y[1]]
                assert a['prefix_changes']=={k:[x[0],y[0],x[4],y[4]] for k,(x,y) in p.items() if (x[0],x[4])!=(y[0],y[4])}
                diff={k:round(x[2]-y[2],8) for k,(x,y) in p.items()}
                assert diff==a['delta_s']
                total=math.fsum(diff.values())
                eq(a['mean_saved_s'],total/70)
                loo={k:(total-d)/69 for k,d in diff.items()}
                assert loo.keys()==a['loo_s'].keys()
                for k,t in loo.items():eq(t,a['loo_s'][k])
                eq(min(loo.values()),a['min_loo_s'])
                eq(max(loo.values()),a['max_loo_s'])
                eq(loo[a['worst_omission']],a['min_loo_s'])
                if a['lost'] or a['later']:keep=False
                if m!='gate_multi' and (total<=0 or min(loo.values())<=0):keep=False
            assert keep==s['advance']
            advance=advance and keep
            report['checks'][g][key]=dict(defects=70,candidates=lock['candidates'][g],
                wait_bounds_rechecked=2*lock['candidates'][g],orders_and_budget_rows=70*6,leave_one_out=70*5,advance=keep)
    assert sum(lock['candidates'].values())==2773
    assert run['decision']==('timing_hypothesis' if advance else 'stop')
    report['decision']=run['decision']
    return report
if __name__=='__main__':
    data=check()
    if sys.argv[1:]==['write']:
        with (D/'verification.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(data,f,indent=2)
            f.write('\n')
    else:assert not sys.argv[1:] and get(D/'verification.json')==data
    print(json.dumps(data))
