"""Chapter 4, D7. Python 3.10+, standard library only. Never launch a solver or compiler."""
from pathlib import Path
import os, time, datetime, math, sys, json, hashlib, platform
from statistics import mean
from collections import Counter

D = Path(__file__).resolve().parent
X = D.parent.parent / 'expanded-validation-20261214'
REG = '2710920bdd11db3adaaaff4185253a6e25abcbc68f33fca7b4b6227b982dd3ff'
MODELS = ['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
NAMES = ['qwen','deepseek']
B = [180,600]
BASE = ['gate_cost','light_cost','gate_multi','light']
ARMS = BASE + ['d7','light_d7','d7_stress']
def load(p):
    return json.loads(p.read_bytes())
def rows(p):
    return [json.loads(x) for x in p.read_bytes().splitlines() if x.strip()]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def put(name,d):
    with (D/name).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(d,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        f.write('\n')
def order(scores):
    return sorted(scores,key=lambda i:(-scores[i],i))
def apply(cost,ids,ratio):
    s=cost.copy()
    for cid in ids:
        s[cid] *= ratio(cid)
    return order(s)
def select(cost_order,k):
    return cost_order[:k]
def first(seq,labels):
    t=0.
    for pos,i in enumerate(seq,1):
        t+=labels[i][0]
        if labels[i][1]:return pos,t
    return 0,None
def compute(rank,elapsed,prep):
    t=elapsed+prep if rank else math.inf
    return [rank,int(t<=180),int(t<=600),round(min(180,t),8),round(min(600,t),8),
            round(prep,10),round(elapsed,8) if rank else None]
def smoke():
    v={'a':2.,'b':3.,'c':1.}
    assert apply(v,select(order(v),1),lambda _:0.5)==['a','b','c']
    assert apply(v,[],lambda _:1)==order(v) and select([],4)==[]
    assert compute(1,179,1)[:5]==[1,1,1,180,180]
    assert compute(0,None,0)[:5]==[0,0,0,180,600]
    assert compute(2,600,1)[1:3]==[0,0]
    assert first(['a','b'],{'a':(10,False),'b':(20,True)})==(2,30)
def plan(by):
    scores=lambda m:by[m]['audit']['scores']
    L,C,U=map(scores,['light','light_cost','multi'])
    for m in BASE+['multi']:
        assert by[m]['order']==order(scores(m))
        assert set(scores(m))==set(C) and len(by[m]['order'])==len(C)
    assert all(L[i]>0 and C[i]>0 for i in L)
    old=by['gate_cost']['audit']['selected']
    k=len(old); co=by['light_cost']['order']
    assert old==by['gate_multi']['audit']['selected']==by['light']['order'][:k]
    assert k in (0,min(len(C),5)) and by['gate_cost']['audit']['calls']==k
    assert by['multi']['audit']['calls']==len(L)
    def ratio(i):return U[i]/L[i]
    assert all(0.499999<=ratio(i)<=1.500001 for i in C)
    # Numerical differences between batched and five-item predictions may affect ties.
    assert apply(C,old,ratio)==by['gate_cost']['order']
    assert apply(L,old,ratio)==by['gate_multi']['order']
    t=time.perf_counter_ns()
    chosen=select(co,k)
    new=apply(C,chosen,ratio)
    ns=time.perf_counter_ns()-t
    t=time.perf_counter_ns()
    light_pick=select(co,k)
    light=apply(C,light_pick,lambda _:1.)
    lns=time.perf_counter_ns()-t
    assert light_pick==chosen and light==co
    orders={m:by[m]['order'] for m in BASE}
    orders.update(d7=new,light_d7=light,d7_stress=new)
    charges={m:float(by[m]['resident']) for m in BASE}
    charges.update(d7=charges['gate_cost']+ns/1e9,light_d7=charges['light_cost']+lns/1e9,
                   d7_stress=charges['light_cost']+float(by['multi']['resident'])+ns/1e9)
    assert all(v>=0 and math.isfinite(v) for v in charges.values())
    meta=dict(n=len(C),k=k,replaced=len(set(chosen)-set(old)),
              top_missed=int(bool(old) and co[0] not in old),
              reordered=int(new!=orders['gate_cost']),ns=ns,light_ns=lns)
    return orders,charges,meta
def stats(allr):
    d=dict(defects=len(allr))
    for key in ['n','k','replaced','top_missed','reordered']:
        d[key]=sum(r[key] for r in allr.values())
    d['triggered']=sum(r['k']>0 for r in allr.values())
    d['list_changed']=sum(r['replaced']>0 for r in allr.values())
    d['arms']={}
    for m in ARMS:
        v=[r['arms'][m] for r in allr.values()]
        ranks=[x[0] for x in v if x[0]]
        d['arms'][m]=dict(known=len(ranks),mrr=mean(1/k for k in ranks) if ranks else None,
            top1=ranks.count(1),top5=sum(k<=5 for k in ranks),hit=[sum(r[j] for r in v) for j in (1,2)],
            capped=[mean(r[j] for r in v) for j in (3,4)],prep_ms=1000*mean(r[5] for r in v),
            only_validation=[mean(min(b,r[6]) if r[0] else b for r in v) for b in B])
    d['paired']={}
    for m in BASE+['light_d7']:
        a={b:(r['arms'][m],r['arms']['d7']) for b,r in allr.items()}
        gain={b:round(o[4]-n[4],8) for b,(o,n) in a.items()}
        loo={b:mean(v for k,v in gain.items() if k!=b) for b in a}
        d['paired'][m]=dict(wins=[b for b,(o,n) in a.items() if o[0]>n[0]],
           losses=[b for b,(o,n) in a.items() if o[0]<n[0]],
           lost=[[b for b,(o,n) in a.items() if o[j]>n[j]] for j in (1,2)],
           gained=[[b for b,(o,n) in a.items() if o[j]<n[j]] for j in (1,2)],
           saved_s=mean(gain.values()),min_loo_s=min(loo.values()),omit=min(loo,key=loo.get),
           prefix_changes={b:[o[0],n[0],o[6],n[6]] for b,(o,n) in a.items() if o[6]!=n[6] or o[0]!=n[0]})
    d['advance']=all(p['saved_s']>0 and p['min_loo_s']>0 and not p['losses'] and not any(p['lost'])
                     for p in (d['paired'][m] for m in ['gate_cost','light_cost']))
    return d
def run():
    assert sys.flags.optimize==0 and os.nice(0)>=10 and os.environ.get('CUDA_VISIBLE_DEVICES')==''
    assert sha(D/'PLAN.md')==REG
    assert not any((D/f).exists() for f in ['qwen.json','deepseek.json','summary.json','run.json'])
    runlog=dict(phase='development',name='D7',start=now(),python=platform.python_version(),nice=os.nice(0),
                cpu_processes=1,gpu=False,plan=REG,script=sha(Path(__file__)),
                command='CUDA_VISIBLE_DEVICES= nice -n 15 python3 -B shortlist.py run')
    blocks=load(X/'blocks.json')
    dev={r['id'] for r in rows(X/'subjects.jsonl') if r['phase']=='development'}
    idx=[i for i,t in enumerate(blocks) if i<70 and t and set(t)<=dev]
    bugs=[b for i in idx for b in blocks[i]]
    assert len(dev)==78 and len(set(bugs))==len(bugs)==70
    jobs=load(X/'experiment_queue'/'20261214T103102Z'/'queue_state.json')['jobs']
    assert len(jobs)==630
    def source(g,i,op):
        assert i in idx
        job=jobs[f'{op}-{g}-{i}']
        p=X/'pools'/MODELS[g]/{'predict':'predictions','validate':'validated'}[op]/f'{i}.jsonl'
        assert job['status']=='completed' and sha(p)==job['sha256']
        return rows(p)
    plans={}
    for g in range(2):
        for i in idx:
            pred=source(g,i,'predict')
            assert {r['defect'] for r in pred}==set(blocks[i])
            for b in blocks[i]:
                plans[g,b]=plan({r['arm']:r for r in pred if r['defect']==b})
    runlog['frozen_orders_sha256']=hashlib.sha256(json.dumps([p[0] for p in plans.values()],sort_keys=True).encode()).hexdigest()
    runlog['locked_before_labels']=now()
    res={}
    for g,name in enumerate(NAMES):
        rec={}
        for i in idx:
            data=source(g,i,'validate')
            assert {r['defect'] for r in data}<=set(blocks[i])
            for b in blocks[i]:
                orders,charges,meta=plans[g,b]
                truth={r['id']:(float(r['seconds']),r['correct']==1) for r in data if r['defect']==b}
                assert len(truth)==sum(r['defect']==b for r in data)
                assert all(r['correct']!=1 or r['status']=='passed' for r in data)
                assert all(x[0]>=0 and math.isfinite(x[0]) for x in truth.values())
                assert all(set(seq)==set(truth) and len(seq)==len(truth) for seq in orders.values())
                rec[b]=dict(**meta,arms={m:compute(*first(orders[m],truth),charges[m]) for m in ARMS})
        assert set(rec)==set(bugs)
        h=hashlib.sha256(''.join(jobs[f'{op}-{g}-{i}']['sha256'] for i in idx for op in ('predict','validate')).encode()).hexdigest()
        res[name]=stats(rec)
        put(name+'.json',dict(phase='development',blocks=idx,input_hash=h,records=rec))
    put('summary.json',res)
    runlog.update(finished=now(),artifacts={f:sha(D/f) for f in ['qwen.json','deepseek.json','summary.json']},
                  decision='replicate_separately' if all(r['advance'] for r in res.values()) else 'stop')
    put('run.json',runlog)
    print(runlog['decision'])
if __name__=='__main__':
    smoke()
    if sys.argv[1]=='run':run()
    else:assert sys.argv[1]=='test'
