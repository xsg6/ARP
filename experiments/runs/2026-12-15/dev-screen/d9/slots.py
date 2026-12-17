"""D9. Development only. Standard library, one CPU process. Usage: see PLAN.md."""
from pathlib import Path
from statistics import mean
from datetime import datetime, timezone
import json, os, sys, platform, time, hashlib, math
D=Path(__file__).resolve().parent
X=D.parent.parent/'expanded-validation-20261214'
REG='686c496663db2128d8514538c407b465166482d9c2de65f10f7a77c7985dba28'
MODELS={'qwen':'Qwen2.5-Coder-7B-Instruct','deepseek':'deepseek-coder-6.7b-instruct'}
INPUT={'qwen':'abcc8c8d6d27696174c916eed6918d086f22aa91f7123cb58daef649d9fe388b',
       'deepseek':'f7aa28204cdf9a67aad65480076abccfae7cff2d923c0646fb1f757bf468f597'}
B=(180,600)
COST=('gate_cost','light_cost')
BASE=COST+('gate_multi','light')
ARMS=BASE+('light_d9','d9')
def stamp():
    return datetime.now(timezone.utc).isoformat()
def dump(name,obj):
    with (D/name).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(obj,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_bytes())
def rows(path):
    return [json.loads(s) for s in path.read_bytes().splitlines() if s.strip()]
def merge(base,chosen,scores):
    tic=time.perf_counter_ns()
    inside=set(chosen)
    it=iter(sorted(chosen,key=lambda i:(-scores[i],i)))
    output=[next(it) if c in inside else c for c in base]
    return output,time.perf_counter_ns()-tic
def freeze(rows_for_bug):
    eligible=[v for v in rows_for_bug if v['arm'] in BASE]
    by={v['arm']:v for v in eligible}
    assert set(by)==set(BASE) and len(eligible)==len(BASE)
    s={m:v['audit']['scores'] for m,v in by.items()}
    ids=sorted(s['light_cost'])
    idx={c:i for i,c in enumerate(ids)}
    orders={m:by[m]['order'] for m in BASE}
    prep={m:float(by[m]['resident']) for m in BASE}
    assert all(math.isfinite(v) and v>=0 for v in prep.values())
    for m in BASE:
        assert sorted(s[m])==ids and all(math.isfinite(v) for v in s[m].values())
        assert orders[m]==sorted(ids,key=lambda i:(-s[m][i],i))
    chosen=by['gate_cost']['audit']['selected']
    k=len(chosen)
    assert k in (0,min(len(ids),5)) and by['gate_cost']['audit']['calls']==k
    assert chosen==by['gate_multi']['audit']['selected']==orders['light'][:k]
    co=orders['light_cost']
    ns={}
    for m,src in [('d9','gate_cost'),('light_d9','light_cost')]:
        orders[m],ns[m]=merge(co,chosen,s[src])
        prep[m]=prep[src]+ns[m]/1e9
    assert orders['light_d9']==co
    assert [i for i in orders['d9'] if i in chosen]==[i for i in orders['gate_cost'] if i in chosen]
    assert all(i==j or (i in chosen and j in chosen) for i,j in zip(co,orders['d9']))
    assert sorted(orders['d9'])==ids
    return dict(n=len(ids),selected=[idx[c] for c in chosen],ns=ns,prep=prep,
                order={m:[idx[c] for c in v] for m,v in orders.items()})
def evaluate(seq,prep,events):
    rank=0
    end=None
    for j,i in enumerate(seq,1):
        if events[i][1]:
            rank=j
            end=sum(events[z][0] for z in seq[:j])
            break
    total=prep+end if rank else math.inf
    return [rank,int(total<=180),int(total<=600),round(min(180,total),8),
            round(min(600,total),8),round(prep,10),round(end,8) if rank else None]
def stats(plans,record):
    out={'defects':len(plans),'candidates':sum(p['n'] for p in plans.values()),
         'triggered':sum(bool(p['selected']) for p in plans.values()),
         'calls':sum(len(p['selected']) for p in plans.values()),'arms':{},'paired':{}}
    for m in ARMS:
        v=[r['arms'][m] for r in record.values()]
        ranks=[r[0] for r in v if r[0]]
        out['arms'][m]=dict(known=len(ranks),top1=ranks.count(1),top5=sum(k<=5 for k in ranks),
            mrr=mean(1/k for k in ranks),hit=[sum(r[j] for r in v) for j in (1,2)],
            capped_s=[mean(r[j] for r in v) for j in (3,4)],prep_ms=1000*mean(r[5] for r in v),
            validation_only_s=[mean(min(r[6],b) if r[0] else b for r in v) for b in B],
            dispatch_us=mean(p['ns'].get(m,0) for p in plans.values())/1000)
    advance=True
    for m in BASE+('light_d9',):
        pair={b:(r['arms'][m],r['arms']['d9']) for b,r in record.items()}
        c=dict(different_orders=sum(p['order'][m]!=p['order']['d9'] for p in plans.values()),
               earlier=[b for b,(a,n) in pair.items() if a[0]>n[0]],
               later=[b for b,(a,n) in pair.items() if a[0]<n[0]],
               prefix_change={b:[a[0],n[0],a[6],n[6]] for b,(a,n) in pair.items() if a[0]!=n[0] or a[6]!=n[6]},
               budgets={})
        for j,t in enumerate(B):
            diff={b:round(a[3+j]-n[3+j],8) for b,(a,n) in pair.items()}
            loo={b:mean(v for k,v in diff.items() if k!=b) for b in diff}
            lost=[b for b,(a,n) in pair.items() if a[j+1]>n[j+1]]
            c['budgets'][str(t)]=dict(lost=lost,gained=[b for b,(a,n) in pair.items() if a[j+1]<n[j+1]],
                saved_s=mean(diff.values()),slower_s={b:-v for b,v in diff.items() if v<0},
                min_loo_s=min(loo.values()),max_loo_s=max(loo.values()),omit_min=min(loo,key=loo.get),loo_s=loo)
            if m in COST and (lost or c['later'] or mean(diff.values())<=0 or min(loo.values())<=0):
                advance=False
        out['paired'][m]=c
    out['advance']=advance
    return out
def run():
    assert not sys.flags.optimize and os.nice(0)>=10 and os.environ.get('CUDA_VISIBLE_DEVICES')==''
    assert sha(D/'PLAN.md')==REG and not list(D.glob('*.json'))
    meta=dict(phase='development',name='D9',start=stamp(),python=platform.python_version(),
        nice=os.nice(0),cpu_processes=1,gpu=False,plan=REG,script=sha(D/'slots.py'),budgets=B,
        command='CUDA_VISIBLE_DEVICES= nice -n 15 python3 -B slots.py run')
    dev={r['id'] for r in rows(X/'subjects.jsonl') if r['phase']=='development'}
    blocks=read(X/'blocks.json')
    idx=[i for i,v in enumerate(blocks[:70]) if v and set(v)<=dev]
    bugs=[b for i in idx for b in blocks[i]]
    assert len(dev)==78 and len(bugs)==len(set(bugs))==70
    jobs=read(X/'experiment_queue'/'20261214T103102Z'/'queue_state.json')['jobs']
    assert len(jobs)==630
    def src(g,name,i,op):
        assert i in idx and set(blocks[i])<=dev
        meta=jobs[f'{op}-{g}-{i}']
        sub={'predict':'predictions','validate':'validated'}[op]
        p=X/'pools'/MODELS[name]/sub/f'{i}.jsonl'
        assert meta['status']=='completed' and sha(p)==meta['sha256']
        data=rows(p)
        assert {r['defect'] for r in data}<=set(blocks[i])
        return data
    ids={}
    for g,name in enumerate(MODELS):
        hs=''.join(jobs[f'{op}-{g}-{i}']['sha256'] for i in idx for op in ('predict','validate'))
        assert hashlib.sha256(hs.encode()).hexdigest()==INPUT[name]
        plans={}
        for i in idx:
            pred=src(g,name,i,'predict')
            for b in blocks[i]:
                sub=[r for r in pred if r['defect']==b]
                plans[b]=freeze(sub)
                ids[name,b]=sorted(next(r for r in sub if r['arm']=='light_cost')['audit']['scores'])
        assert set(plans)==set(bugs)
        dump(name+'_orders.json',plans)
    dump('lock.json',dict(locked=stamp(),plan=REG,script=meta['script'],input_hash=INPUT,
         orders={n:sha(D/(n+'_orders.json')) for n in MODELS}))
    meta['evaluation_started']=stamp()
    summary={}
    for g,name in enumerate(MODELS):
        path=D/(name+'_orders.json')
        assert sha(path)==read(D/'lock.json')['orders'][name]
        plans=read(path)
        record={}
        for i in idx:
            data=src(g,name,i,'validate')
            assert all(r['correct']!=1 or r['status']=='passed' for r in data)
            for b in blocks[i]:
                part=[r for r in data if r['defect']==b]
                truth={r['id']:[float(r['seconds']),int(r['correct']==1)] for r in part}
                assert len(part)==len(truth) and sorted(truth)==ids[name,b]
                ev=[truth[c] for c in ids[name,b]]
                assert all(math.isfinite(s) and s>=0 for s,_ in ev)
                p=plans[b]
                record[b]=dict(events=ev,arms={m:evaluate(p['order'][m],p['prep'][m],ev) for m in ARMS})
        dump(name+'.json',dict(phase='development',blocks=idx,input_hash=INPUT[name],records=record))
        summary[name]=stats(plans,record)
    assert sum(v['candidates'] for v in summary.values())==2773
    dump('summary.json',summary)
    meta.update(finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))},
        decision='timing_hypothesis' if all(r['advance'] for r in summary.values()) else 'stop')
    dump('run.json',meta)
    print(meta['decision'])
if __name__=='__main__':
    assert merge([],[],{})[0]==[]
    assert merge([2,4,1,3],[4,3],{4:1,3:1})[0]==[2,3,1,4]
    assert merge([0,1,2],[],{})[0]==[0,1,2]
    assert evaluate([0,1],1,[[169,0],[10,1]])[:5]==[2,1,1,180,180]
    assert evaluate([],0,[])[:5]==[0,0,0,180,600]
    if sys.argv[1]=='run':run()
    else:assert sys.argv[1]=='test'
