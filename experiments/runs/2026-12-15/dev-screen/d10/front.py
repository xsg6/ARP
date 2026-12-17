"""D10. Development only. Standard library, one CPU process. Usage: see PLAN.md."""
from pathlib import Path
from statistics import mean
from datetime import datetime, timezone
import heapq, json, os, sys, platform, time, hashlib, math
D=Path(__file__).resolve().parent
X=D.parent.parent/'expanded-validation-20261214'
REG='7699bb9e492f0b9ea1b7e642991e8dfc97f77b1cc822762de865068fef0490c6'
MODELS={'qwen':'Qwen2.5-Coder-7B-Instruct','deepseek':'deepseek-coder-6.7b-instruct'}
INPUT={'qwen':'abcc8c8d6d27696174c916eed6918d086f22aa91f7123cb58daef649d9fe388b',
       'deepseek':'f7aa28204cdf9a67aad65480076abccfae7cff2d923c0646fb1f757bf468f597'}
B=(180,600)
COST=('gate_cost','light_cost')
BASE=COST+('gate_multi','light')
ARMS=BASE+('light_d10','d10')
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
def schedule(gen,quality,cost):
    start=time.perf_counter_ns()
    ids=list(cost)
    indeg=dict.fromkeys(ids,0)
    edges={k:[] for k in ids}
    for i in ids:
        for j in ids:
            if gen[i]>gen[j] and quality[i]>quality[j]:
                edges[i].append(j)
                indeg[j]+=1
    queue=[(-cost[i],i) for i in ids if indeg[i]==0]
    heapq.heapify(queue)
    order=[]
    while queue:
        i=heapq.heappop(queue)[1]
        order.append(i)
        for j in edges[i]:
            indeg[j]-=1
            if not indeg[j]:
                heapq.heappush(queue,(-cost[j],j))
    return order,time.perf_counter_ns()-start

def freeze(rows_for_bug):
    need=BASE+('generation',)
    eligible=[v for v in rows_for_bug if v['arm'] in need]
    by={v['arm']:v for v in eligible}
    assert set(by)==set(need) and len(eligible)==len(need)
    scores={m:by[m]['audit']['scores'] for m in need}
    ids=sorted(scores['generation'])
    idx={c:i for i,c in enumerate(ids)}
    for m,v in scores.items():
        assert sorted(v)==ids and all(math.isfinite(t) for t in v.values())
        assert sorted(ids,key=lambda k:(-v[k],k))==by[m]['order']
    assert all(t<=0 for t in scores['generation'].values())
    chosen=by['gate_cost']['audit']['selected']
    k=len(chosen)
    assert k in (0,min(len(ids),5)) and by['gate_cost']['audit']['calls']==k
    assert chosen==by['gate_multi']['audit']['selected']==by['light']['order'][:k]
    orders={m:by[m]['order'] for m in BASE}
    prep={m:float(by[m]['resident']) for m in BASE}
    assert all(math.isfinite(v) and v>=0 for v in prep.values())
    ns={}
    for m,q,c in [('d10','gate_multi','gate_cost'),('light_d10','light','light_cost')]:
        orders[m],ns[m]=schedule(scores['generation'],scores[q],scores[c])
        assert sorted(orders[m])==ids
        prep[m]=prep[c]+ns[m]/1e9
    return (dict(n=len(ids),selected=[idx[c] for c in chosen],ns=ns,prep=prep,
                order={m:[idx[c] for c in v] for m,v in orders.items()}),
            {m:[scores[m][i] for i in ids] for m in need})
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
    for m in BASE+('light_d10',):
        pair={b:(r['arms'][m],r['arms']['d10']) for b,r in record.items()}
        c=dict(different_orders=sum(p['order'][m]!=p['order']['d10'] for p in plans.values()),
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
            if lost or c['later'] or (m!='gate_multi' and (mean(diff.values())<=0 or min(loo.values())<=0)):
                advance=False
        out['paired'][m]=c
    out['advance']=advance
    return out
def run():
    assert not sys.flags.optimize and os.nice(0)>=10 and os.environ.get('CUDA_VISIBLE_DEVICES')==''
    assert sha(D/'PLAN.md')==REG and not list(D.glob('*.json'))
    meta=dict(phase='development',name='D10',start=stamp(),python=platform.python_version(),
        nice=os.nice(0),cpu_processes=1,gpu=False,plan=REG,script=sha(D/'front.py'),budgets=B,
        command='CUDA_VISIBLE_DEVICES= nice -n 15 python3 -B front.py run')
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
        plans,evidence={},{}
        for i in idx:
            pred=src(g,name,i,'predict')
            for b in blocks[i]:
                sub=[r for r in pred if r['defect']==b]
                plans[b],evidence[b]=freeze(sub)
                ids[name,b]=sorted(next(r for r in sub if r['arm']=='light_cost')['audit']['scores'])
        assert set(plans)==set(bugs)
        dump(name+'_orders.json',plans)
        dump(name+'_scores.json',evidence)
    dump('lock.json',dict(locked=stamp(),plan=REG,script=meta['script'],input_hash=INPUT,
         scores={n:sha(D/(n+'_scores.json')) for n in MODELS},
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
    assert schedule({},{},{})[0]==[]
    def toy(g,q,c):
        return schedule(*[dict(enumerate(x)) for x in (g,q,c)])[0]
    assert toy([3,2,1],[1,2,3],[2,3,1])==[1,0,2]
    assert toy([3,2,1],[3,2,1],[1,2,3])==[0,1,2]
    assert toy([2,2,1],[2,1,1],[1,3,4])==[1,0,2]
    assert toy([2,1],[1,1],[1,2])==[1,0]
    assert toy([2,2],[2,1],[1,2])==[1,0]
    assert toy([1,2],[2,1],[1,1])==[0,1]
    assert toy([3,2,1],[3,1,2],[2,4,3])==[0,1,2]
    assert evaluate([0,1],1,[[169,0],[10,1]])[:5]==[2,1,1,180,180]
    assert evaluate([],0,[])[:5]==[0,0,0,180,600]
    if sys.argv[1:]==['run']:run()
    else:assert sys.argv[1:]==['test']
