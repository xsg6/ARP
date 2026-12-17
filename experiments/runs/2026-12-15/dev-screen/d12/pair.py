"""Chapter 4 D12. Frozen development data only, one low-priority CPU process."""
import hashlib,json,math,os,platform,sys,time
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean
D=Path(__file__).resolve().parent
OLD=D.parent/'d10'
X=D.parent.parent/'expanded-validation-20261214'
REG='d8f077028ea2c3ba6ec3af5cdddf3b8d51166f6a0a8dc0708b4b019505df9c60'
LOCK='1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1'
EVENT={'qwen':'3792c7f92a3e9f66196135be8dd4f37dbbe403a5aa31a6d21e4614747474774d',
       'deepseek':'7579bfc8a93cfd4ed122ecd0852fd552e28c7b0960b7dfa90c3dc4853fcf9d6c'}
BUDGET=(180,600)
BASE=('gate_cost','light_cost','gate_multi','light')
PAIRS={'d12':('gate_multi','gate_cost'),'light_d12':('light','light_cost')}
ALL=BASE+tuple(PAIRS)
def at():return datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def write(f,x):
    with (D/f).open('x',encoding='utf-8',newline='\n') as out:
        json.dump(x,out,allow_nan=False,separators=(',',':'))
        out.write('\n')
def schedule(quality,cost):
    start=time.perf_counter_ns()
    n=len(quality)
    qa=sorted(range(n),key=lambda i:(-quality[i],i))
    ca=sorted(range(n),key=lambda i:(-cost[i],i))
    used=[False]*n
    i=j=0
    seq=[]
    while len(seq)<n:
        while used[qa[i]]:i+=1
        while used[ca[j]]:j+=1
        q,c=qa[i],ca[j]
        seq.append(c)
        used[c]=True
        if q!=c:
            seq.append(q)
            used[q]=True
    return seq,time.perf_counter_ns()-start
def freeze(v,o):
    n=o['n']
    assert all(len(v[m])==n and all(math.isfinite(x) and x>0 for x in v[m]) for m in BASE)
    for a,c,s,d in zip(*(v[m] for m in ('light','light_cost','gate_multi','gate_cost')),strict=True):
        assert math.isclose(a/c,s/d,rel_tol=1e-12,abs_tol=1e-12) and a/c>=1
    order={m:o['order'][m] for m in BASE}
    prep={m:o['prep'][m] for m in BASE}
    for m in BASE:
        assert order[m]==sorted(range(n),key=lambda i:-v[m][i])
        assert math.isfinite(prep[m]) and prep[m]>=0
    ns={}
    for method,(q,c) in PAIRS.items():
        order[method],ns[method]=schedule(v[q],v[c])
        assert sorted(order[method])==list(range(n))
        prep[method]=prep[c]+ns[method]/1e9
    return dict(order=order,ns=ns,prep=prep)
def evaluate(seq,events,prep,b):
    t=0.
    for j,i in enumerate(seq,1):
        s,correct=events[i]
        t+=s
        if correct:
            return [j,int(t+prep<=b),round(min(b,t+prep),8),round(prep,10),round(t,8)]
    return [0,0,b,round(prep,10),None]
def summarize(o,r,b):
    out={'arms':{},'pairs':{}}
    for m in ALL:
        v=[a[m] for a in r.values()]
        k=[row[0] for row in v if row[0]]
        out['arms'][m]=dict(known=len(k),top1=k.count(1),top5=sum(i<=5 for i in k),
            mrr=mean(1/i for i in k),hits=sum(a[1] for a in v),
            capped_s=mean(a[2] for a in v),prep_ms=mean(a[3] for a in v)*1000,
            validation_only_s=mean(min(a[4],b) if a[0] else b for a in v),
            first_s_among_hits=mean(a[4]+a[3] for a in v if a[1]),
            extra_dispatch_us=mean(x['ns'].get(m,0) for x in o.values())/1000)
    ok=True
    for m in BASE+('light_d12',):
        v={k:(a[m],a['d12']) for k,a in r.items()}
        delta={k:round(x[2]-y[2],8) for k,(x,y) in v.items()}
        drop={k:mean(d for a,d in delta.items() if a!=k) for k in v}
        p=dict(changed=sum(a['order'][m]!=a['order']['d12'] for a in o.values()),
               earlier=[k for k,(x,y) in v.items() if x[0]>y[0]],
               later=[k for k,(x,y) in v.items() if x[0]<y[0]],
               gained=[k for k,(x,y) in v.items() if x[1]<y[1]],
               lost=[k for k,(x,y) in v.items() if x[1]>y[1]],
               prefix_changes={k:[x[0],y[0],x[4],y[4]] for k,(x,y) in v.items() if (x[0],x[4])!=(y[0],y[4])},
               delta_s=delta,mean_saved_s=mean(delta.values()),loo_s=drop,
               worst_omission=min(drop,key=drop.get),min_loo_s=min(drop.values()),max_loo_s=max(drop.values()))
        if p['later'] or p['lost'] or (m!='gate_multi' and min(p['mean_saved_s'],p['min_loo_s'])<=0):
            ok=False
        out['pairs'][m]=p
    out['advance']=ok
    return out
def run():
    assert not sys.flags.optimize and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=10
    assert sha(D/'PLAN.md')==REG and not list(D.glob('*.json')) and sha(OLD/'lock.json')==LOCK
    log=dict(start=at(),name='D12',phase='development',python=platform.python_version(),
        plan=REG,script=sha(D/'pair.py'),budgets=BUDGET,nice=os.nice(0),cpu_processes=1,gpu=False,
        command='CUDA_VISIBLE_DEVICES= nice -n 15 python3 -B pair.py run')
    dev={x['id'] for x in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if x['phase']=='development'}
    blocks=load(X/'blocks.json')
    idx=[i for i,t in enumerate(blocks[:70]) if t and set(t)<=dev]
    bugs=[b for i in idx for b in blocks[i]]
    assert len(dev)==78 and len(bugs)==len(set(bugs))==70
    frozen=load(OLD/'lock.json')
    jobs=load(X/'experiment_queue/20261214T103102Z/queue_state.json')['jobs']
    assert len(jobs)==630
    lock=dict(plan=REG,script=log['script'],input_lock=LOCK,input_hash=frozen['input_hash'],blocks=idx,
              orders={},candidates={},calls={},triggered={})
    for g,name in enumerate(EVENT):
        js=[jobs[f'{op}-{g}-{i}'] for i in idx for op in ('predict','validate')]
        assert all(j['status']=='completed' for j in js)
        assert hashlib.sha256(''.join(j['sha256'] for j in js).encode()).hexdigest()==frozen['input_hash'][name]
        for part in ['orders','scores']:
            assert sha(OLD/(name+'_'+part+'.json'))==frozen[part][name]
        orders=load(OLD/(name+'_orders.json'))
        scores=load(OLD/(name+'_scores.json'))
        assert orders.keys()==scores.keys()==set(bugs)
        lock['candidates'][name]=sum(a['n'] for a in orders.values())
        lock['calls'][name]=sum(len(a['selected']) for a in orders.values())
        lock['triggered'][name]=sum(bool(a['selected']) for a in orders.values())
        plans={k:freeze(scores[k],orders[k]) for k in bugs}
        path=name+'_orders.json'
        write(path,plans)
        lock['orders'][name]=sha(D/path)
    assert sum(lock['candidates'].values())==2773
    lock['locked']=at()
    write('lock.json',lock)
    assert load(D/'lock.json')==lock
    log['evaluation_started']=at()
    summary={}
    for name,h in EVENT.items():
        assert sha(OLD/(name+'.json'))==h
        source=load(OLD/(name+'.json'))
        assert source['phase']=='development' and source['blocks']==idx and source['input_hash']==lock['input_hash'][name]
        assert source['records'].keys()==set(bugs)
        path=D/(name+'_orders.json')
        assert sha(path)==lock['orders'][name]
        plans=load(path)
        record={}
        summary[name]={}
        for b in BUDGET:
            out={}
            for k,p in plans.items():
                ev=source['records'][k]['events']
                assert len(ev)==len(p['order']['d12']) and all(t>=0 and math.isfinite(t) and c in (0,1) for t,c in ev)
                out[k]={m:evaluate(p['order'][m],ev,p['prep'][m],b) for m in ALL}
            record[b]=out
            summary[name][b]=summarize(plans,out,b)
        write(name+'.json',record)
    write('summary.json',summary)
    log.update(finished=at(),event_files=EVENT,artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))},
        decision='timing_hypothesis' if all(r['advance'] for a in summary.values() for r in a.values()) else 'stop')
    write('run.json',log)
    print(log['decision'])
if __name__=='__main__':
    assert schedule([],[])[0]==[]
    assert schedule([1],[1])[0]==[0]
    assert schedule([1,1,1],[1,1,1])[0]==[0,1,2]
    assert schedule([5,4,3,2,1],[1,2,3,4,5])[0]==[4,0,3,1,2]
    assert schedule([3,2,1,2],[3,1,2,2])[0]==[0,2,1,3]
    assert schedule([1,2,5,4],[5,4,1,2])[0]==[0,2,1,3]
    assert evaluate([0,1],[[100,0],[78,1]],2,180)==[2,1,180,2,178]
    assert evaluate([0],[[180,1]],1,180)==[1,0,180,1,180]
    assert evaluate([],[],0,600)==[0,0,600,0,None]
    if sys.argv[1:]==['run']:run()
    else:assert sys.argv[1:]==['test']
