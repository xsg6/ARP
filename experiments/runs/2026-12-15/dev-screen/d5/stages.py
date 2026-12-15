"""Read-only D5 time-boundary audit for the original 70 development defects."""
from pathlib import Path
from statistics import mean
import os,sys,math,datetime,hashlib,json
D=Path(__file__).resolve().parent
P=D.parent
sys.path.insert(0,str(P))
from screen import lines,read,digest,src,q,models
D4='214bb00c1d73ffefd77eb2489027a39d69f8b1d3d3d5deabd7648acc7e637f23'
names=['checkout','compile','test','gaps','cleanup','earlier']
arms=['gate_cost','light_cost']
def near(x,y):
    assert math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-10),(x,y)
def parts(a):
    sec=[float(a['stages'].get(k,{}).get('seconds',0)) for k in names[:3]]
    assert set(a['stages'])<=set(names[:3])
    vec=sec+[a['ready_seconds']-sum(sec),a['wall_seconds']-a['ready_seconds']]
    assert all(math.isfinite(t) and t>=-1e-8 for t in vec)
    near(sum(vec),a['wall_seconds'])
    return vec
def add(data):
    data=list(data)
    return [math.fsum(r[j] for r in data) for j in range(len(names))]
def first(order,truth,duration,prep):
    t=prep
    for j,c in enumerate(order,1):
        t+=duration[c]
        if truth[c]['correct']==1:
            assert truth[c]['status']=='passed'
            return [j,int(t<=180),int(t<=600),min(t,180),min(t,600)]
    return [0,0,0,180,600]
def smoke():
    a=dict(stages=dict(checkout={'seconds':2},compile={'seconds':1}),wall_seconds=6,ready_seconds=4)
    assert parts(a)==[2,1,0,1,2]
    assert add([])==[0]*6
    truth={'a':dict(correct=None),'b':dict(correct=1,status='passed')}
    assert first(['a','b'],truth,dict(a=20,b=150),10)==[2,1,1,180,180]
    assert first([],truth,{},1)==[0,0,0,180,600]
def audit(g,root,idx,blocks,jobs,previous):
    out={}; fingerprint=hashlib.sha256()
    for i in idx:
        assert all(jobs[f'{op}-{g}-{i}']['status']=='completed' for op in ['generate','predict','validate','evidence'])
        pf=root/'predictions'/f'{i}.jsonl';vf=root/'validated'/f'{i}.jsonl'
        for op,f in [('predict',pf),('validate',vf)]:assert digest(f)==jobs[f'{op}-{g}-{i}']['sha256']
        pred={(r['defect'],r['arm']):r for r in lines(pf)}
        truth={r['id']:r for r in lines(vf)}
        assert {r['defect'] for r in truth.values()}<=set(blocks[i])
        for b in blocks[i]:
            prior=previous[b]
            ids=pred[b,'light']['order'];costs={};lower={};stages={};retried=0;executed=0
            assert len(ids)==prior['n'] and sorted(ids)==sorted(c for c,r in truth.items() if r['defect']==b)
            for c in ids:
                row=truth[c];attempts=[]
                for k in range(1,row['attempts']+1):
                    log=root/'validation-logs'/c/f'attempt-{k}.json'
                    fingerprint.update(digest(log).encode())
                    a=read(log);assert a['id']==c
                    attempts.append(parts(a))
                assert len(attempts) in (1,2) and a['status']==row['status']
                executed+=int('test' in a['stages'])
                retried+=len(attempts)-1
                stages[c]=attempts[-1]+[sum(map(sum,attempts[:-1]))]
                costs[c]=float(row['seconds']);lower[c]=sum(stages[c][:3])
                near(sum(stages[c]),costs[c]);assert lower[c]<=costs[c]+1e-8
            vec=add(stages.values())
            near(sum(vec),prior['actual'])
            bad=add(v for c,v in stages.items() if truth[c]['status']=='compile_failed')
            near(sum(bad),prior['compile'][2])
            info=dict(n=len(ids),n_test=executed,n_retry=retried,parts=vec,compile_failed=bad,
                      full=prior['actual'],lower=sum(vec[:3]),pred=prior['raw'],scaled=prior['scale'],arms={})
            for arm in arms:
                p=pred[b,arm];order=p['order'];prep=p['resident'];ref=prior['orders'][arm]
                assert sorted(order)==sorted(ids)
                near(prep,ref['prep'])
                full=first(order,truth,costs,prep);lo=first(order,truth,lower,prep)
                assert full[0]==lo[0]==ref['rank']
                for j,t in enumerate(['180','600'],1):
                    anchor=ref['budgets'][t]
                    assert full[j]==anchor[2] and lo[j]>=full[j]
                    near(full[j+2],anchor[4])
                info['arms'][arm]=dict(prep=prep,full=full,lower=lo)
            out[b]=info
    return out,fingerprint.hexdigest()
def stats(rows):
    vals=list(rows.values()); active=[r for r in vals if r['n']]
    detail=dict(bugs=len(vals),nonempty=len(active),candidates=sum(t['n'] for t in vals),
                test_count=sum(r['n_test'] for r in vals),retry_count=sum(r['n_retry'] for r in vals),
                parts=add(r['parts'] for r in vals),compile_failed=add(r['compile_failed'] for r in vals),
                predicted=sum(r['pred'] for r in vals))
    for field in ['full','lower']:
        delta=[r['pred']-r[field] for r in active]
        detail[field]=dict(seconds=sum(r[field] for r in vals),over=sum(e>0 for e in delta),
                           mae=mean(map(abs,delta)) if delta else None)
    return detail
def dominant(record):
    total=sum(record['parts'])
    j=max(range(3),key=lambda i:record['parts'][i])
    return [names[j],record['parts'][j]/total] if total else None
def summarize(rows,metrics):
    result=dict(all=stats(rows),projects={},arms={})
    for proj in sorted({k.split('-')[0] for k in rows}):
        result['projects'][proj]=stats({k:r for k,r in rows.items() if k.split('-')[0]==proj})
    for arm in arms:
        data=[r['arms'][arm] for r in rows.values()]
        ranks=[v['full'][0] for v in data if v['full'][0]]
        s=dict(positive=len(ranks),top1=ranks.count(1),mrr=mean(1/r for r in ranks) if ranks else None,
               prep_ms=mean(t['prep'] for t in data)*1000)
        for field in ['full','lower']:
            s[field]=dict(hits=[sum(t[field][j] for t in data) for j in [1,2]],
                          mean_capped=[mean(t[field][j] for t in data) for j in [3,4]],
                          pools_exceeding=[sum(r[field]+r['arms'][arm]['prep']>b for r in rows.values()) for b in (180,600)])
        misses=metrics[arm]['180']['new_misses']
        subset={b:rows[b] for b in misses}
        s['misses']=dict(bugs={b:dominant(r) for b,r in subset.items()},stats=stats(subset))
        if subset:
            omit=max(subset,key=lambda k:subset[k]['full'])
            s['misses'].update(omit=omit,robust=stats({b:r for b,r in subset.items() if b!=omit}))
        result['arms'][arm]=s
    return result
def main():
    smoke()
    if sys.argv[1:]==['test']:return
    assert __debug__ and sys.argv[1:]==['run'] and os.getpriority(os.PRIO_PROCESS,0)>=15 and not os.getenv('CUDA_VISIBLE_DEVICES')
    dest=D/'summary.json'
    if dest.exists():
        assert read(dest)['script']==digest(Path(__file__))
        print('Already recorded');return
    assert digest(P/'d4/summary.json')==D4
    d4=read(P/'d4/summary.json')
    assert digest(P/'dev70.json')==d4['d1'] and digest(P/'screen.py')==read(P/'dev70.json')['script']
    blocks=read(src/'blocks.json');idx=read(P/'dev70.json')['blocks']
    cohort={b for i in idx for b in blocks[i]}
    assert max(idx)<70 and len(cohort)==70 and cohort<={r['id'] for r in lines(src/'subjects.jsonl') if r['phase']=='development'}
    jobs=read(q/'queue_state.json')['jobs']
    sources=['full-analysis-code/full_suite.py','chapter3-supplement-20261208/prepare_run.py',
             'reviewer-response-20261208/prepare.py','budgeted-repair-20261213/prepare.py',
             'budgeted-repair-20261213/policy.py','budgeted-repair-20261213/live.py','expanded-validation-20261214/validate_pool.py']
    info=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),script=digest(Path(__file__)),
              plan=digest(D/'PLAN.md'),d4=D4,python=sys.version.split()[0],fields=names,
              source_hashes={nm:digest(src.parent/nm) for nm in sources},models={})
    data={}
    for g,(model,tag) in enumerate(zip(models,['qwen','deepseek'])):
        old=P/'d4'/(tag+'.json')
        assert digest(old)==d4['models'][tag]['sha256']
        rows,h=audit(g,src/'pools'/model,idx,blocks,jobs,read(old))
        assert set(rows)==cohort
        info['models'][tag]=dict(input_logs=h,**summarize(rows,d4['models'][tag]['budgets']))
        data[tag]=rows
    for tag,rows in data.items():
        f=D/(tag+'.json')
        with f.open('x') as h:h.write(json.dumps(rows,separators=(',',':'),sort_keys=True,allow_nan=False)+'\n')
        info['models'][tag]['sha256']=digest(f)
    with dest.open('x') as h:h.write(json.dumps(info,separators=(',',':'),sort_keys=True,allow_nan=False)+'\n')
    print(info['utc'],'OK',digest(dest))
if __name__=='__main__':main()
