"""Chapter 4, D8. Python 3.10+, standard library only. Never launch a solver or compiler."""
from pathlib import Path
import os, time, datetime, math, sys, json, hashlib, platform
from statistics import mean

D = Path(__file__).resolve().parent
X = D.parent.parent / 'expanded-validation-20261214'
REG = '3bda19a21173d89ec25d999dd6154079bfb382062e4c15c25a7ec13a5d76dc24'
MODELS = ['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
NAMES = ['qwen','deepseek']
B = [180,600]
BASE = ['gate_cost','light_cost']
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

def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def bounds(v):
    eps=max(1e-14,abs(v)*1e-6)
    return 0.5*v-eps,1.5*v+eps

def dispatch(cost,eligible,query):
    start=time.perf_counter_ns()
    remain=set(cost)
    unresolved=set(eligible)
    assert unresolved<=remain and len(unresolved)==len(eligible)
    lo,hi=cost.copy(),cost.copy()
    for c in unresolved:
        lo[c],hi[c]=bounds(cost[c])
    emitted,trace,clock=[],[],[]
    while remain:
        lead=min(remain,key=lambda c:(-lo[c],c))
        worst=(-lo[lead],lead)
        if all(c==lead or worst<=(-hi[c],c) for c in remain):
            emitted.append(lead)
            remain.remove(lead)
            unresolved.discard(lead)
            clock.append(time.perf_counter_ns()-start)
        else:
            options=[c for c in unresolved if c==lead or (-hi[c],c)<worst]
            pick=min(options,key=lambda c:(-hi[c],c))
            trace.append((len(emitted)+1,pick))
            lo[pick]=hi[pick]=query(pick)
            unresolved.remove(pick)
    return emitted,trace,clock,time.perf_counter_ns()-start

def smoke():
    def fail(c):
        raise AssertionError(c)
    assert dispatch({},[],fail)[:2]==([],[])
    assert dispatch({'b':1.,'a':1.},[],fail)[:2]==(['a','b'],[])
    assert dispatch({'a':10.,'b':1.},['a','b'],fail)[:2]==(['a','b'],[])
    v={'c':1.,'b':1.,'a':1.}
    assert dispatch(v,['b','a'],v.__getitem__)[:2]==(['a','b','c'],[(1,'a'),(1,'b')])
    v={'b':2.,'a':1.,'c':20.}
    assert dispatch(v,['a','b'],{'b':1.,'a':1.}.__getitem__)[:2]==(['c','a','b'],[(2,'b'),(2,'a')])
    assert compute(1,179,1)[:5]==[1,1,1,180,180]
    assert compute(0,None,0)[:5]==[0,0,0,180,600]

def getarms(pred,b):
    rows=[r for r in pred if r['defect']==b and r['arm'] in BASE]
    assert len(rows)==2
    return {r['arm']:r for r in rows}

def freeze(by):
    cost=by['light_cost']['audit']['scores']
    assert all(math.isfinite(v) and v>0 for v in cost.values())
    selected=by['gate_cost']['audit']['selected']
    enum={c:i for i,c in enumerate(sorted(cost))}
    plan=dict(n=len(cost),selected=[enum[c] for c in selected])
    for m in BASE:
        eligible=selected if m=='gate_cost' else []
        seen=set()
        def ask(c):
            assert m=='gate_cost' and c in eligible and c not in seen
            seen.add(c)
            return by[m]['audit']['scores'][c]
        seq,trace,clock,ns=dispatch(cost,eligible,ask)
        assert len(seen)==len(trace)
        plan[m]=dict(order=[enum[c] for c in seq],trace=[[p,enum[c]] for p,c in trace],
                     clock=clock,ns=ns)
    return plan

def evaluate(by,truth,plan):
    ids=sorted(truth)
    assert len(ids)==plan['n']
    cost=by['light_cost']['audit']['scores']
    assert sorted(cost)==ids
    selected=by['gate_cost']['audit']['selected']
    assert [ids[i] for i in plan['selected']]==selected
    assert len(selected)==by['gate_cost']['audit']['calls']
    assert len(selected) in (0,min(len(ids),5))
    fused=by['gate_cost']['audit']['scores']
    evidence=dict(cost=[cost[c] for c in ids],fused=[fused[c] for c in selected],archived={})
    invalid=[]
    for j,c in enumerate(ids):
        low,high=bounds(cost[c]) if c in selected else (cost[c],cost[c])
        if not low<=fused[c]<=high:invalid.append(j)
    record=dict(invalid=invalid,arms={},changed=[])
    for m in BASE:
        original=by[m]['order']
        assert original==order(by[m]['audit']['scores']) and sorted(original)==ids
        evidence['archived'][m]=digest([ids.index(c) for c in original])
        lazy=[ids[j] for j in plan[m]['order']]
        assert sorted(lazy)==ids
        if lazy!=original:record['changed'].append(m)
        prep=float(by[m]['resident'])
        assert math.isfinite(prep) and prep>=0
        rank,sec=first(lazy,truth)
        full=plan[m]['ns']/1e9
        prefix=plan[m]['clock'][rank-1]/1e9 if rank else full
        record['arms'][m]=compute(*first(original,truth),prep)
        record['arms'][m+'_lazy']=compute(rank,sec,prep+full)
        record['arms'][m+'_prefix']=compute(rank,sec,prep+prefix)
    return record,evidence

def metrics(v):
    ranks=[x[0] for x in v if x[0]]
    return dict(known=len(ranks),mrr=mean(1/k for k in ranks) if ranks else None,
        top1=ranks.count(1),top5=sum(k<=5 for k in ranks),hit=[sum(r[j] for r in v) for j in (1,2)],
        capped=[mean(r[j] for r in v) for j in (3,4)],prep_ms=1000*mean(r[5] for r in v),
        only_validation=[mean(min(b,r[6]) if r[0] else b for r in v) for b in B])

def stats(plans,records):
    out=dict(defects=len(records),n=sum(p['n'] for p in plans.values()),arms={},pairs={})
    out['invalid']=[b for b,r in records.items() if r['invalid']]
    for m in BASE:
        for suffix in ('','_lazy','_prefix'):
            a=m+suffix
            out['arms'][a]=metrics([r['arms'][a] for r in records.values()])
        pairs={b:(r['arms'][m],r['arms'][m+'_lazy']) for b,r in records.items()}
        out['pairs'][m]=dict(
            order_changes=[b for b,r in records.items() if m in r['changed']],
            rank_changes=[b for b,(a,z) in pairs.items() if a[0]!=z[0]],
            lost=[[b for b,(a,z) in pairs.items() if a[j]>z[j]] for j in (1,2)],
            gained=[[b for b,(a,z) in pairs.items() if a[j]<z[j]] for j in (1,2)],
            delta_capped_s=[mean(z[j]-a[j] for a,z in pairs.values()) for j in (3,4)],
            dispatch_mean_us=mean(p[m]['ns'] for p in plans.values())/1000,
            dispatch_max_us=max(p[m]['ns'] for p in plans.values())/1000)
    k={b:len(p['selected']) for b,p in plans.items()}
    q={b:p['gate_cost']['trace'] for b,p in plans.items()}
    never={b:k[b]-len(t) for b,t in q.items() if k[b]>len(t)}
    later={b:sum(j>1 for j,c in t) for b,t in q.items() if any(j>1 for j,c in t)}
    serial=sum(map(len,q.values()))
    out['calls']=dict(eager_batches=sum(v>0 for v in k.values()),eager=sum(k.values()),
        serial=serial,query_positions=sum(len(set(j for j,c in t)) for t in q.values()),
        before_first=serial-sum(later.values()),later=sum(later.values()),never=sum(never.values()),
        not_needed_for_first=sum(later.values())+sum(never.values()),
        never_by_defect=never,later_by_defect=later,
        min_omit_one=sum(never.values())-max(never.values(),default=0),
        all_deferred_but_no_omission=[b for b,t in q.items() if t and t[0][0]>1 and b not in never],
        all_needed_upfront=[b for b,t in q.items() if t and t[-1][0]==1 and b not in never])
    out['advance']=bool(len(never)>=2 and not out['invalid'] and
        all(not p['order_changes'] and not any(p['lost']) for p in out['pairs'].values()))
    return out

def run():
    assert sys.flags.optimize==0 and os.nice(0)>=10 and os.environ.get('CUDA_VISIBLE_DEVICES')==''
    assert sha(D/'PLAN.md')==REG and not list(D.glob('*.json'))
    runlog=dict(phase='development',name='D8',start=now(),python=platform.python_version(),nice=os.nice(0),
                cpu_processes=1,gpu=False,plan=REG,script=sha(Path(__file__)),budgets=B,
                command='CUDA_VISIBLE_DEVICES= nice -n 15 python3 -B lazy.py run')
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
    for g,name in enumerate(NAMES):
        plans[name]={}
        for i in idx:
            pred=source(g,i,'predict')
            assert {r['defect'] for r in pred}==set(blocks[i])
            for b in blocks[i]:
                plans[name][b]=freeze(getarms(pred,b))
    put('lock.json',dict(locked=now(),orders_traces_and_clocks=digest(plans),plan=REG))
    runlog['evaluation_started']=now()
    res={}
    for g,name in enumerate(NAMES):
        rec,ev={},{}
        for i in idx:
            pred=source(g,i,'predict')
            data=source(g,i,'validate')
            assert {r['defect'] for r in data}<=set(blocks[i])
            assert all(r['correct']!=1 or r['status']=='passed' for r in data)
            for b in blocks[i]:
                truth={r['id']:(float(r['seconds']),r['correct']==1) for r in data if r['defect']==b}
                assert len(truth)==sum(r['defect']==b for r in data)
                assert all(x[0]>=0 and math.isfinite(x[0]) for x in truth.values())
                rec[b],ev[b]=evaluate(getarms(pred,b),truth,plans[name][b])
        assert set(rec)==set(bugs)
        h=hashlib.sha256(''.join(jobs[f'{op}-{g}-{i}']['sha256'] for i in idx for op in ('predict','validate')).encode()).hexdigest()
        res[name]=stats(plans[name],rec)
        put(name+'_trace.json',plans[name])
        put(name+'_scores.json',ev)
        put(name+'.json',dict(phase='development',blocks=idx,input_hash=h,records=rec))
    assert digest(plans)==load(D/'lock.json')['orders_traces_and_clocks']
    assert sum(v['n'] for v in res.values())==2773
    put('summary.json',res)
    runlog.update(finished=now(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))},
                  decision='separate_timing_hypothesis' if all(r['advance'] for r in res.values()) else 'stop')
    put('run.json',runlog)
    print(runlog['decision'])

if __name__=='__main__':
    smoke()
    if sys.argv[1]=='run':run()
    else:assert sys.argv[1]=='test'
