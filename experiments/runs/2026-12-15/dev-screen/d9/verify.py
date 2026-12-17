"""Read-only cross-check from the published D7 and D8 snapshots and D9 records."""
import json,hashlib,math,sys
from pathlib import Path
from statistics import fmean
D=Path(__file__).resolve().parent
def get(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(a,b):
    assert math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-8),(a,b)
def verify():
    assert not sys.flags.optimize
    run=get(D/'run.json')
    lock=get(D/'lock.json')
    assert run['phase']=='development' and run['budgets']==[180,600]
    assert 10<=run['nice']<=19 and run['cpu_processes']==1 and not run['gpu']
    assert sha(D/'PLAN.md')==run['plan']==lock['plan']
    assert sha(D/'slots.py')==run['script']==lock['script']
    assert run['start']<=lock['locked']<=run['evaluation_started']<=run['finished']
    assert all(sha(D/n)==h for n,h in run['artifacts'].items())
    report=dict(phase='development',run_sha256=sha(D/'run.json'),models={})
    full=get(D/'summary.json')
    keep=True
    for name in ['qwen','deepseek']:
        fname=name+'.json'
        d7=get(D.parent/'d7'/fname)
        d8=get(D.parent/'d8'/fname)
        new=get(D/fname)
        trace=get(D.parent/'d8'/(name+'_trace.json'))
        scores=get(D.parent/'d8'/(name+'_scores.json'))
        path=D/(name+'_orders.json')
        assert sha(path)==lock['orders'][name]
        order=get(path)
        assert d7['input_hash']==d8['input_hash']==lock['input_hash'][name]==new['input_hash']
        assert new['blocks']==d8['blocks']==d7['blocks'] and max(new['blocks'])<70
        assert d7['phase']==d8['phase']==new['phase']=='development'
        rows=new['records']
        assert len(order)==70 and order.keys()==trace.keys()==scores.keys()==rows.keys()==d7['records'].keys()==d8['records'].keys()
        s=full[name]
        methods={'light','gate_multi','gate_cost','light_cost','d9','light_d9'}
        assert s['arms'].keys()==methods and s['paired'].keys()==methods-{'d9'}
        assert sum(a['n'] for a in order.values())==s['candidates']
        assert sum(len(a['selected']) for a in order.values())==s['calls']
        assert sum(bool(a['selected']) for a in order.values())==s['triggered']
        changed=0
        hits=[]
        for b,o in order.items():
            ids=trace[b]['selected']
            assert o['selected']==ids
            n=o['n']
            ev=rows[b]['events']
            z=rows[b]['arms']
            assert trace[b]['n']==n==len(ev)==len(scores[b]['cost'])
            assert all(t>=0 and math.isfinite(t) and h in (0,1) for t,h in ev)
            assert o['order'].keys()==o['prep'].keys()==methods==z.keys()
            cost=scores[b]['cost']
            fused=cost.copy()
            for c,v in zip(ids,scores[b]['fused'],strict=True):fused[c]=v
            base=sorted(range(n),key=lambda i:-cost[i])
            original=sorted(range(n),key=lambda i:-fused[i])
            assert original==o['order']['gate_cost']==trace[b]['gate_cost']['order']
            assert base==o['order']['light_d9']==o['order']['light_cost']==trace[b]['light_cost']['order']
            pos=sorted(base.index(i) for i in ids)
            updated=base.copy()
            for j,c in zip(pos,[i for i in original if i in ids],strict=True):updated[j]=c
            assert updated==o['order']['d9']
            changed+=updated!=original
            for m,prior in [('d9','gate_cost'),('light_d9','light_cost')]:
                assert type(o['ns'][m]) is int and o['ns'][m]>=0
                assert o['prep'][m]==o['prep'][prior]+o['ns'][m]/1e9
            for m,seq in o['order'].items():
                assert sorted(seq)==list(range(n))
                k=next((j for j,i in enumerate(seq,1) if ev[i][1]),0)
                t=math.fsum(ev[i][0] for i in seq[:k]) if k else math.inf
                total=t+o['prep'][m]
                assert z[m][:3]==[k,int(total<=180),int(total<=600)]
                for j,bud in enumerate((180,600)):eq(z[m][3+j],min(total,bud))
                eq(z[m][5],o['prep'][m])
                if k:eq(z[m][6],t)
                else:assert z[m][6] is None
                if m not in ('d9','light_d9'):
                    assert z[m]==d7['records'][b]['arms'][m]
                    if m in ('gate_cost','light_cost'):assert z[m]==d8['records'][b]['arms'][m]
            if z['d9'][0]:hits.append(b)
        for m,arm in s['arms'].items():
            v=[r['arms'][m] for r in rows.values()]
            k=[a[0] for a in v if a[0]]
            assert len(k)==arm['known']==len(hits)
            assert k.count(1)==arm['top1'] and sum(i<=5 for i in k)==arm['top5']
            eq(fmean(1/i for i in k),arm['mrr'])
            eq(fmean(a[5] for a in v)*1000,arm['prep_ms'])
            eq(fmean(p['ns'].get(m,0) for p in order.values())/1000,arm['dispatch_us'])
            for j,bud in enumerate((180,600)):
                assert arm['hit'][j]==sum(a[1+j] for a in v)
                eq(fmean(a[3+j] for a in v),arm['capped_s'][j])
                eq(fmean(min(a[6],bud) if a[0] else bud for a in v),arm['validation_only_s'][j])
        ok=True
        for m,p in s['paired'].items():
            assert p['different_orders']==sum(o['order'][m]!=o['order']['d9'] for o in order.values())
            v={b:(r['arms'][m],r['arms']['d9']) for b,r in rows.items()}
            assert p['earlier']==[b for b,(a,d) in v.items() if a[0]>d[0]]
            assert p['later']==[b for b,(a,d) in v.items() if a[0]<d[0]]
            assert p['prefix_change']=={b:[a[0],d[0],a[6],d[6]] for b,(a,d) in v.items() if (a[0],a[6])!=(d[0],d[6])}
            for j,bud in enumerate((180,600)):
                u=p['budgets'][str(bud)]
                assert u['lost']==[b for b,(a,d) in v.items() if a[j+1]>d[j+1]]
                assert u['gained']==[b for b,(a,d) in v.items() if a[j+1]<d[j+1]]
                diff={b:round(a[3+j]-d[3+j],8) for b,(a,d) in v.items()}
                assert u['slower_s']=={b:-x for b,x in diff.items() if x<0}
                eq(fmean(diff.values()),u['saved_s'])
                total=math.fsum(diff.values())
                omit={b:(total-x)/69 for b,x in diff.items()}
                assert omit.keys()==u['loo_s'].keys()
                for b,t in omit.items():eq(t,u['loo_s'][b])
                eq(min(omit.values()),u['min_loo_s'])
                eq(max(omit.values()),u['max_loo_s'])
                eq(omit[u['omit_min']],u['min_loo_s'])
                if m in ('light_cost','gate_cost'):
                    ok=ok and not p['later'] and not u['lost'] and min(omit.values())>0 and total>0
        assert s['advance']==ok
        keep=keep and ok
        report['models'][name]=dict(defects=len(rows),candidates=s['candidates'],complete_orders=6*len(rows),
            fixed_score_recovered=len(rows),orders_changed_vs_gate=changed,known_defects=len(hits),
            budget_checks=len(rows)*6*2,leave_one_out=len(rows)*5*2,advance=ok)
    assert sum(s['candidates'] for s in full.values())==2773
    assert run['decision']==('timing_hypothesis' if keep else 'stop')
    report['decision']=run['decision']
    return report
if __name__=='__main__':
    r=verify()
    if sys.argv[1:]==['write']:
        with (D/'verification.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(r,f,indent=2)
            f.write('\n')
    else:
        assert not sys.argv[1:] and get(D/'verification.json')==r
    print(json.dumps(r))
