"""ARIS W1.5. Development only. py3.12 inside the existing TYY venv, no GPU required."""
import argparse,os,sys,math,json,time,collections,tempfile,traceback,fcntl
from pathlib import Path
A=Path(__file__).resolve().parent
D=A.parent/'budgeted-repair-20261213'
sys.path.insert(0,str(D))
import common as c
import policy as p
from evaluate import cohort
from sklearn.ensemble import ExtraTreesClassifier
import numpy as np
from statistics import mean
p.torch.set_num_threads(1)
clock=time.perf_counter
ARMS=['B1','B2','B3','B4','O1','O2','CLOCK','O3','MEAN','FIX','O4']
LEGACY=dict(B1='generation',B2='light',B3='light_cost',B4='gate_cost')
BUDGETS=(30,60,90,120,180,600)
TAGS=('historical',*c.GEN)
SEED=20261215

def training():
    c.verify()
    hist=c.lines(D/'historical.jsonl')
    parts=[{r['defect'] for r in hist if r['part']==k} for k in ('fit','validation','target')]
    assert list(map(len,parts))==[158,40,197] and sum(map(len,parts))==len(set.union(*parts))
    clean=[r for r in hist if r['part']=='fit' and r['status'] in ('compile_failed','tests_failed','passed') and r['label_basis']!='control_unverified_or_failed']
    compiled=[r for r in clean if r['status']!='compile_failed']
    assert len(clean)==3823 and len(compiled)==708 and sum(r['status']=='passed' for r in compiled)==41
    trained=set()
    for source in [hist,c.lines(D/'semantic.jsonl')]:
        trained.update(c.semantic_id(r) for r in source if r['part'] in ('fit','validation'))
    def estimate(data,y):
        return ExtraTreesClassifier(n_estimators=150,min_samples_leaf=6,random_state=20261213,n_jobs=1).fit([p.cheap(c.public_input(r)) for r in data],y)
    stage1=estimate(clean,[int(r['status']!='compile_failed') for r in clean])
    stage2=estimate(compiled,[int(r['status']=='passed') for r in compiled])
    light=p.joblib.load(D/'light.joblib')
    return (stage1,stage2,light,p.load_heads('multi')),trained,parts

def inputs(tag,trained,parts):
    assert tag in TAGS
    rows,bugs=cohort(tag)
    assert len(bugs)==len(set(bugs))==(197 if tag=='historical' else 78)
    assert len(rows)=={'historical':4493,c.GEN[0]:866,c.GEN[1]:166}[tag]
    assert len({r['id'] for r in rows})==len(rows)
    assert not (set(bugs)&(parts[0]|parts[1]))
    assert all(r['defect'] in bugs and r['seconds']>0 and math.isfinite(r['seconds']) for r in rows)
    order={(r['defect'],r['arm']):r['order'] for r in c.lines(D/'replay'/tag/'orders.jsonl') if r['arm'] in LEGACY.values()}
    return c.groups(rows),sorted(bugs),order,{r['id'] for r in rows if c.semantic_id(r) in trained}

def cached(candidates):
    # Cached contextual vectors and time to extract. No outcomes or label features.
    vectors={};times={}
    for r in candidates:
        assert set(r)=={'id','defect','original','patch','gen_score','window'}
        with np.load(D/'cache'/(c.semantic_id(r)+'.npz'),allow_pickle=False) as q:
            vectors[r['id']]=q['v'].astype('float32');times[r['id']]=float(q['seconds'])
        assert times[r['id']]>=0 and np.isfinite(vectors[r['id']]).all()
    return vectors,times

def prepare(arm,public,models,cache):
    stage1,stage2,light,heads=models
    vec,dt=cache
    ids=[r['id'] for r in public]
    start=clock()
    if not ids:return dict(order=[],calls=[],charge=0.)
    if arm in LEGACY:
        def cb(rows,mode):
            assert mode=='multi'
            return p.semantic(heads,[vec[r['id']] for r in rows])
        order,audit=p.schedule(public,LEGACY[arm],light,cb)
        calls=audit['selected']
        out=dict(order=order)
    else:
        x=[p.cheap(r) for r in public]
        comp=stage1.predict_proba(x)[:,1]
        benefit=comp*stage2.predict_proba(x)[:,1]
        cost=np.ones(len(ids)) if arm=='O1' else np.maximum(1,np.expm1(light[1].predict(x)))
        calls=[]
        if arm in ('MEAN','O4') and len(ids)>1:
            prior=benefit/(cost**.25)
            if p.gap(prior)<=light[2]:
                subset=sorted(range(len(ids)),key=lambda j:(-prior[j],ids[j]))[:5]
                calls=[ids[i] for i in subset]
                q=np.stack([p.semantic([h],[vec[i] for i in calls]) for h in heads])
                multiplier=.5+q.mean(0)-(q.std(0) if arm=='O4' else 0.)
                benefit[subset]*=np.maximum(.25,multiplier)
        assert np.isfinite(benefit).all() and np.isfinite(cost).all()
        if arm in ('O1','O2','FIX'):
            alpha={'O1':0.,'O2':.25,'FIX':1.}[arm]
            priority=benefit/(cost**alpha)
            out=dict(order=[ids[i] for i in sorted(range(len(ids)),key=lambda j:(-priority[j],ids[j]))])
        else:
            out=dict(items={cid:(float(benefit[i]),float(cost[i]),int(comp[i]>=.5)) for i,cid in enumerate(ids)})
    total=clock()-start+sum(dt[i] for i in calls)
    return dict(**out,calls=calls,charge=float(total))

def choose(items,scale,remaining,budget):
    alpha=.25+.5*(1.-remaining/budget)
    def key(i):
        value,est,group=items[i]
        return (-value/max(1.,est*scale[group])**alpha,i)
    return min(items,key=key)

def update(scale,item,observed):
    _,pred,bucket=item
    scale[bucket]=.5*scale[bucket]+.5*max(.25,min(4.,observed/pred))

def play(plan,truth,arm,budget):
    # Feedback starts only after a complete execution. Correctness used post hoc.
    upfront=plan['charge'];used=upfront
    static='order' in plan
    items={} if static else plan['items'].copy()
    order=plan.get('order',[])
    scales=[1.,1.];sequence=[];stamps=[];interrupted=None;overhead=0.
    while used<budget and (len(sequence)<len(order) if static else items):
        t=clock()
        i=order[len(sequence)] if static else choose(items,scales,budget-used,budget)
        elapsed=clock()-t;overhead+=elapsed;used+=elapsed
        if used>=budget:break
        seconds=float(truth[i]['seconds'])
        if used+seconds>budget:
            interrupted=i;used=budget;break
        used+=seconds;sequence.append(i);stamps.append(used)
        if not static:
            t=clock()
            item=items.pop(i)
            if arm!='CLOCK':update(scales,item,seconds)
            elapsed=clock()-t;overhead+=elapsed;used+=elapsed
    first=next((j for j,i in enumerate(sequence) if truth[i]['status']=='passed' and truth[i]['correct']==1),None)
    return dict(hit=int(first is not None),capped=budget if first is None else stamps[first],
        first_attempt=None if first is None else first+1,attempted=len(sequence)+int(interrupted is not None),
        completed=len(sequence),unknown=sum(truth[i]['status']=='passed' and truth[i]['correct'] is None for i in sequence),
        archived_timeouts=sum(truth[i]['status'].endswith('_timeout') for i in sequence),
        interrupted=interrupted,seconds=min(used,budget),decision=overhead,setup=upfront,semantic_calls=len(plan['calls']),
        trace=sequence)

def sanity():
    db={'x':dict(seconds=4.,status='passed',correct=None),'y':dict(seconds=6.,status='passed',correct=1)}
    a=dict(order=['x','y'],charge=1.,calls=[])
    assert play(a,db,'B1',10)['hit']==0 and play(a,db,'B1',12)['hit']==1
    assert play(dict(order=[],charge=0.,calls=[]),{},'B1',2)['capped']==2
    scale=[1.,1.];items={'x':(.7,4.,0),'y':(.6,4.,1)}
    assert choose(items,scale,100,100)=='x'
    update(scale,items['x'],16.)
    assert choose(items,scale,100,100)=='y'
    b=dict(items=items,charge=0.,calls=[])
    seq=play(b,db,'O3',20)['trace']
    db['x']['correct']=1
    assert play(b,db,'O3',20)['trace']==seq and len(seq)==2
    db['first']=dict(seconds=16.,status='compile_failed',correct=0)
    tri=dict(items={'first':(.99,4.,0),**items},charge=0.,calls=[])
    assert play(tri,db,'O3',100)['trace']==['first','y','x']
    assert play(tri,db,'CLOCK',100)['trace']==['first','x','y']

def compare(a,b,key):
    diff=np.asarray([x[key]-y[key] for x,y in zip(a,b,strict=True)],dtype=float)
    boot=np.random.default_rng(SEED).choice(diff,(3000,len(diff))).mean(1)
    win=diff if key=='hit' else -diff
    return dict(n=len(diff),delta=float(diff.mean()),ci95=np.quantile(boot,[.025,.975]).tolist(),
                win=int(sum(win>0)),tie=int(sum(win==0)),loss=int(sum(win<0)))

def summarize(records,bugs):
    out={}
    for t in BUDGETS:
        r={k:sorted([a for a in records if a['budget']==t and a['arm']==k],key=lambda x:x['bug']) for k in ARMS}
        assert all([a['bug'] for a in v]==bugs for v in r.values())
        metrics={k:dict(hits=sum(a['hit'] for a in v),mean_capped=mean(a['capped'] for a in v),
               queries=sum(a['semantic_calls'] for a in v),attempted=sum(a['attempted'] for a in v),
               truncated=sum(a['interrupted'] is not None for a in v),mean_setup=mean(a['setup'] for a in v)) for k,v in r.items()}
        pairs=[('O4',b) for b in ('B1','B2','B3','B4','O3','MEAN')]+[('O3','CLOCK'),('O3','O2'),('O2','O1'),('O1','B2'),('FIX','O2')]
        out[str(t)]=dict(metrics=metrics,paired={a+'-'+b:{k:compare(r[a],r[b],k) for k in ('hit','capped')} for a,b in pairs})
    return out

def evaluate(tag,engine,folder,smoke):
    models,trained,parts=engine
    groups,bugs,original,overlap=inputs(tag,trained,parts)
    if smoke:
        bugs=sorted(set([bugs[0],next(b for b in bugs if len(groups.get(b,[]))>1),max(bugs,key=lambda b:len(groups.get(b,[]))),min(bugs,key=lambda b:len(groups.get(b,[])))]))
        positives=sorted(b for b,v in groups.items() if any(r['status']=='passed' and r['correct']==1 for r in v))
        if positives:bugs=sorted(set(bugs+[positives[0]]))
    records=[];plans=[];num=0;known=0
    for pos,b in enumerate(bugs):
        truth={r['id']:r for r in groups.get(b,[])}
        known+=any(r['correct']==1 and r['status']=='passed' for r in truth.values());num+=len(truth)
        public=[c.public_input(r) for r in truth.values()]
        features=cached(public)
        for arm in ARMS[pos%len(ARMS):]+ARMS[:pos%len(ARMS)]:
            plan=prepare(arm,public,models,features)
            if arm in LEGACY:assert original[b,LEGACY[arm]]==plan['order'],(tag,b,arm)
            assert set(plan.get('order',plan.get('items')))==set(truth)
            plans.append(dict(bug=b,arm=arm,queried=plan['calls'],charge=plan['charge']))
            for budget in BUDGETS:
                v=play(plan,truth,arm,budget)
                assert 0<=v['capped']<=budget and len(set(v['trace']))==v['completed']
                records.append(dict(bug=b,arm=arm,budget=budget,**v))
        if pos%20==0:print(c.now(),tag,pos,len(bugs),flush=True)
    result=dict(tag=tag,n=len(bugs),candidates=num,known_repairable=known,
                fit_validation_window_matches=sum(r['id'] in overlap for b in bugs for r in groups.get(b,[])),
                budgets=summarize(records,bugs))
    c.jsonl(folder/(tag+'.plans.jsonl'),plans)
    c.jsonl(folder/(tag+'.trace.jsonl'),records)
    c.jsonl(folder/(tag+'.pairs.jsonl'),[{k:v for k,v in row.items() if k not in ('trace','interrupted')} for row in records])
    c.save(folder/(tag+'.json'),result)
    return result
