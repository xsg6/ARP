"""E1. Development only. Standard library, one CPU process. Usage: see PLAN.md."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import json, os, sys, platform, time, hashlib, math
D=Path(__file__).resolve().parent
X=D.parent.parent/'expanded-validation-20261214'
REG='d084368d97abfea96720041c0fa0005fa032c163bda918857eae235a5b8c2eed'
MODELS={'qwen':'Qwen2.5-Coder-7B-Instruct','deepseek':'deepseek-coder-6.7b-instruct'}
INPUT={'qwen':'abcc8c8d6d27696174c916eed6918d086f22aa91f7123cb58daef649d9fe388b',
       'deepseek':'f7aa28204cdf9a67aad65480076abccfae7cff2d923c0646fb1f757bf468f597'}
B=(180,600)
OLD=D.parent/'d10'
PROJECTS={'Gson','Codec','Csv','JacksonCore'}
FULL=('light','light_cost','gate_multi','gate_cost')
REL=('light','single','mean','multi','gate_multi')
USE=FULL+('single','mean','multi')
TEST='multi_rel'
REF=('light','light_rel','light_k')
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
def proj(b): return b.split('-')[0]

def policy(v):
    scores=v['score']
    maximum=max(scores,default=0)
    return [s/maximum if maximum else 1.0 for s in scores]

def calibrate(training):
    # Only scores and passing flags from the other three projects enter here.
    points=[]
    for scores,passed in training:
        first=next((j for j,c in enumerate(scores['order']) if passed[c]),None)
        if first is not None:
            points.append((first+1,policy(scores)[scores['order'][first]]))
    return dict(positive=len(points),k=max((z[0] for z in points),default=None),
                threshold=min((z[1] for z in points),default=0.))

def plan(v,rule,cal):
    start=time.perf_counter_ns()
    if rule=='rel':
        n=sum(x>=cal['threshold'] for x in policy(v))
    elif rule=='k':
        n=min(cal['k'],len(v['order'])) if cal['k'] else len(v['order'])
    else:
        assert rule=='full'
        return dict(n=len(v['order']),extra_ns=0)
    return dict(n=n,extra_ns=time.perf_counter_ns()-start)

def intake():
    dev={r['id'] for r in rows(X/'subjects.jsonl') if r['phase']=='development'}
    blocks=read(X/'blocks.json')
    idx=[i for i,v in enumerate(blocks[:70]) if v and set(v)<=dev]
    bugs=[b for i in idx for b in blocks[i]]
    assert len(dev)==78 and len(idx)==24 and len(bugs)==len(set(bugs))==70
    assert set(map(proj,bugs))==PROJECTS
    jobs=read(X/'experiment_queue'/'20261214T103102Z'/'queue_state.json')['jobs']
    assert len(jobs)==630
    def source(g,name,i,op):
        job=jobs[f'{op}-{g}-{i}']
        sub={'predict':'predictions','validate':'validated'}[op]
        p=X/'pools'/MODELS[name]/sub/f'{i}.jsonl'
        assert i in idx and set(blocks[i])<=dev
        assert job['status']=='completed' and sha(p)==job['sha256']
        data=rows(p)
        assert all(r['defect'] in blocks[i] for r in data)
        return data
    assert sha(OLD/'lock.json')=='1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1'
    old=read(OLD/'lock.json')
    assert old['input_hash']==INPUT
    indices={}
    for g,name in enumerate(MODELS):
        hs=''.join(jobs[f'{op}-{g}-{i}']['sha256'] for i in idx for op in ('predict','validate'))
        assert hashlib.sha256(hs.encode()).hexdigest()==INPUT[name]
        p=OLD/(name+'_scores.json')
        assert sha(p)==old['scores'][name]
        frozen=read(p)
        assert set(frozen)==set(bugs)
        raw={}
        for i in idx:
            pred=source(g,name,i,'predict')
            for b in blocks[i]:
                part=[r for r in pred if r['defect']==b and r['arm'] in USE]
                by={v['arm']:v for v in part}
                assert len(part)==len(USE) and set(by)==set(USE)
                ids=indices[name,b]=sorted(by['light']['audit']['scores'])
                raw[b]={}
                for m in USE:
                    r=by[m]
                    a=r['audit']
                    assert sorted(a['scores'])==ids
                    values=[a['scores'][c] for c in ids]
                    assert all(math.isfinite(x) and x>=0 for x in values)
                    if m in FULL: assert values==frozen[b][m]
                    order=sorted(range(len(ids)),key=lambda j:(-values[j],j))
                    assert r['order']==[ids[k] for k in order]
                    cost=r['resident']
                    assert math.isfinite(cost) and cost>=0
                    n=a['calls']
                    assert n==len(a['selected']) and a['selected']==by['light']['order'][:n]
                    if m.startswith('gate_'): assert n in (0,min(5,len(ids)))
                    else: assert n==(0 if m.startswith('light') else len(ids))
                    raw[b][m]=dict(score=values,order=order,prep=cost,calls=n)
        dump(name+'_frozen.json',raw)
    dump('lock.json',dict(time=stamp(),input_hash=INPUT,plan=REG,script=sha(Path(__file__)),
         frozen={name:sha(D/(name+'_frozen.json')) for name in MODELS},blocks=idx))
    for g,name in enumerate(MODELS):
        events={}
        for i in idx:
            for_b=source(g,name,i,'validate')
            for b in blocks[i]:
                records=sorted((r for r in for_b if r['defect']==b),key=lambda r:r['id'])
                assert [r['id'] for r in records]==indices[name,b]
                events[b]=[[r['seconds'],r['status'],r['correct']] for r in records]
                assert all(math.isfinite(t) and t>=0 and (k!=1 or s=='passed') for t,s,k in events[b])
        dump(name+'_events.json',events)

def folds(data,passed):
    result={}
    for held in sorted(PROJECTS):
        train=[b for b in data if proj(b)!=held]
        assert set(map(proj,train))==PROJECTS-{held}
        start=time.perf_counter_ns()
        params={m:calibrate([(data[b][m],passed[b]) for b in train]) for m in REL}
        f=result[held]=dict(calibration=params,fit_ns=time.perf_counter_ns()-start,plans={})
        for b in data:
            if proj(b)!=held: continue
            pp=f['plans'][b]={}
            for m in FULL: pp[m]=plan(data[b][m],'full',None)
            for m in REL: pp[m+'_rel']=plan(data[b][m],'rel',params[m])
            for m in ('light','multi'): pp[m+'_k']=plan(data[b][m],'k',params[m])
    return result

def base(arm):
    return arm.rsplit('_',1)[0] if arm.endswith(('_k','_rel')) else arm

def simulate(v,p,ev,limit):
    prep=v['prep']+p['extra_ns']/1e9
    spent=min(prep,limit)
    finished=0
    passed=known=0
    first=limit
    for c in v['order'][:p['n']]:
        t,s,k=ev[c]
        if spent>=limit or spent+t>limit:
            spent=limit
            break
        spent+=t
        finished+=1
        if not passed and s=='passed': passed=finished
        if not known and k==1: known=finished; first=spent
    return dict(done=finished,plausible=passed,known=known,spent=spent,capped=first)

def compare(a,b):
    diff={k:b[k]['spent']-a[k]['spent'] for k in a}
    gain=math.fsum(diff.values())
    missing={attr:sorted(k for k in a if b[k][attr] and not a[k][attr])
             for attr in ('known','plausible')}
    return dict(saved=gain,min_delete_one=gain-max(diff.values()),missed=missing,
                paired_seconds=diff,delete_one={k:gain-x for k,x in diff.items()},
                advance=not any(missing.values()) and gain>max(0,max(diff.values())))

def report(name):
    data=read(D/(name+'_frozen.json'))
    ev=read(D/(name+'_events.json'))
    plans=read(D/(name+'_plans.json'))
    by={b:plans[proj(b)]['plans'][b] for b in data}
    res=dict(candidates=sum(map(len,ev.values())),statuses=Counter(s for rr in ev.values() for _,s,_ in rr),
             feasible=[b for b in data if any(s=='passed' for _,s,k in ev[b])],
             confirmed=[b for b in data if any(k==1 for _,s,k in ev[b])],arm={},paired={})
    allrows={}
    for arm in by[next(iter(data))]:
        v={b:data[b][base(arm)] for b in data}
        p={b:by[b][arm] for b in data}
        result=res['arm'][arm]=dict(selected=sum(z['n'] for z in p.values()),
              calls=sum(z['calls'] for z in v.values()),decision_ns=sum(z['extra_ns'] for z in p.values()),
              scoring=sum(z['prep'] for z in v.values()))
        for cap in B:
            trials=allrows.setdefault(cap,{})[arm]={b:simulate(v[b],p[b],ev[b],cap) for b in data}
            r=result[cap]={attr:sum(row[attr] for row in trials.values()) for attr in ['spent','done','capped']}
            for attr in ('known','plausible'):
                r[attr]=sorted(b for b,s in trials.items() if s[attr])
    for cap,s in allrows.items():
        res['paired'][cap]={m:compare(s[TEST],s[m]) for m in REF}
    res['first_pass_light']={b:next(j for j,c in enumerate(data[b]['light']['order'],1)
                if ev[b][c][1]=='passed') for b in res['feasible']}
    res['advance']=all(v['advance'] for r in res['paired'].values() for v in r.values())
    dump(name+'_replay.json',allrows)
    return res

def sanity():
    v=dict(order=[1,2,0],score=[0.,1.,.5],prep=1.)
    cal=calibrate([(v,[False,False,True])])
    assert cal==dict(positive=1,k=2,threshold=.5)
    assert plan(v,'rel',cal)['n']==plan(v,'k',cal)['n']==2
    assert plan(v,'k',calibrate([]))['n']==3
    assert plan(dict(order=[],score=[]),'rel',cal)['n']==0
    assert plan(dict(order=[0,1],score=[0,0]),'rel',cal)['n']==2
    e=[[4,'tests_failed',0],[3,'passed',None],[2,'passed',1]]
    p=dict(n=3,extra_ns=0)
    assert simulate(v,p,e,6)==dict(done=2,plausible=1,known=2,spent=6,capped=6)
    assert simulate(v,p,e,5)==dict(done=1,plausible=1,known=0,spent=5,capped=5)
    print('M0 OK',stamp())

def run():
    assert not sys.flags.optimize and os.nice(0)>=10 and os.environ.get('CUDA_VISIBLE_DEVICES')==''
    assert sha(D/'PLAN.md')==REG and not list(D.glob('*.json'))
    status=dict(run_id='run_20261217_c7b9fd94',start=stamp(),python=platform.python_version(),nice=os.nice(0),
                phase='development',gpu=False,budgets=B,plan=REG,script=sha(Path(__file__)))
    intake()
    print('M1 OK',stamp())
    for name in MODELS:
        passed={b:[s=='passed' for t,s,k in row] for b,row in read(D/(name+'_events.json')).items()}
        dump(name+'_plans.json',folds(read(D/(name+'_frozen.json')),passed))
    dump('sealed.json',dict(time=stamp(),inputs={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    status['evaluation']=stamp()
    summary={n:report(n) for n in MODELS}
    assert sum(x['candidates'] for x in summary.values())==2773
    dump('summary.json',summary)
    status.update(finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))},
                  decision='advance' if all(r['advance'] for r in summary.values()) else 'stop')
    dump('run.json',status)
    print('M2 OK',status['decision'],stamp())

if __name__=='__main__':
    assert not sys.flags.optimize and sys.argv[1:] in (['sanity'],['run'])
    if sys.argv[1]=='sanity': sanity()
    else: run()
