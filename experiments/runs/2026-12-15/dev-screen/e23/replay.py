"""E23. Development-only replay of the boundary before batch prechecking."""
import hashlib, json, math, os, sys
from datetime import datetime,timezone
from pathlib import Path
if not __debug__:raise SystemExit('Do not run in optimized mode')
D=Path(__file__).resolve().parent
R=D.parent
E=R/'e21'
RUN='run_20261219_6d9c6752'
PIN={
  "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
  "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
  "e21/summary.json": "a8da4af59abb1916a9e0d885e283542fc081e375b5f849d3f4ae97900c47654a",
  "e21/finished.json": "9fc12828929cf3d5cc0f1e0128d5af90120bc929586545444730ca83a495e8a9",
  "e21/sealed.json": "cad91d19d1f63b09c2c7b04cc69a1cad319f71c376322cda5f54229887f57f16",
  "e23/PLAN.md": "34f124763b6d3af12a77b7c6a0a889640cad353bf0d8b1ec83b2df1d9d21cbcd"
}
NS=10**9
METHODS=('B0','B3','head','L','M','LF','SF','MF')
GEN=('qwen','deepseek')
PROJ=('Codec','Csv','Gson','JacksonCore')
project=lambda n:n.split('-')[0]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
stamp=lambda:datetime.now(timezone.utc).isoformat()
def save(name,v,validate):
    p=D/name
    raw=(json.dumps(v,allow_nan=False,separators=(',',':'))+'\n').encode()
    if validate:assert p.read_bytes()==raw
    else:
        with p.open('xb') as f:f.write(raw)
def load():
    assert __debug__ and all(sha(R/p)==h for p,h in PIN.items())
    w=read(E/'sealed.json');fin=read(E/'finished.json')
    assert len(w['blocks'])==117 and len(w['empty'])==7 and len(fin['jobs'])==468
    pools={}
    for j,b in enumerate(w['blocks']):
        jobs={}
        for a in ('B0','B3'):
            name=f'{j:02}_{a}.json';p=E/'jobs'/name
            assert sha(p)==fin['jobs'][name]
            z=jobs[a]=read(p)
            assert [r['i'] for r in z['rows']]==b['ids'] and 0<len(b['ids'])<=8
            assert (z['bug'],z['gen'],z['arm'],z['run'])==(b['bug'],b['gen'],a,w['run'])
        pools[j]=jobs
    return w,{g:read(R/'e1'/(g+'_frozen.json')) for g in GEN},pools
def segment(z,t):
    rows=z['rows']
    return (rows[t+1]['start_ns'] if t+1<len(rows) else z['wall_ns'])-rows[t]['start_ns']
def col(m):return 'single' if m=='SF' else 'multi' if m in ('M','MF') else 'light'
def features(m,q,ids,t,past):
    assert len(past)==t
    i=ids[t];light=q['light']['score'][i]
    v=[light,t+1,len(ids)]
    if col(m)!='light':v.append(q[col(m)]['score'][i]/light-.5)
    if m.endswith('F'):v.extend([past.count(key)/max(1,t) for key in ('compile_failed','passed')])
    return v
def solve(h,b):
    # Positive definite system with unpenalized intercept.
    a=[r+[v] for r,v in zip(h,b,strict=True)]
    for t in range(len(b)):
        v=a[t][t];assert v>1e-12
        a[t]=[x/v for x in a[t]]
        for k in range(len(b)):
            if k!=t:a[k]=[x-a[k][t]*y for x,y in zip(a[k],a[t])]
    return [r[-1] for r in a]
def design(v,f):
    return [1.]+[(a-b)/s for a,b,s in zip(v,f['mu'],f['sd'],strict=True)]
def predict(v,f):
    return math.fsum(x*y for x,y in zip(design(v,f),f['coef'],strict=True))
def fit(rows):
    n=len(rows);mu=[];sd=[]
    for c in zip(*(x for x,y in rows),strict=True):
        a=math.fsum(c)/n;mu.append(a)
        sd.append(math.sqrt(math.fsum((x-a)**2 for x in c)/n) or 1.)
    f=dict(mu=mu,sd=sd,n=n)
    cols=list(zip(*(design(x,f) for x,y in rows)))
    y=[t for v,t in rows]
    dot=lambda a,b:math.fsum(x*t for x,t in zip(a,b,strict=True))
    h=[[dot(c,b)+int(i==j and i>0) for j,b in enumerate(cols)] for i,c in enumerate(cols)]
    f['coef']=solve(h,[dot(c,y) for c in cols])
    return f
def train(w,scores,pools):
    models={}
    for g in GEN:
        for p in PROJ:
            train=[j for j,b in enumerate(w['blocks']) if b['gen']==g and project(b['bug'])!=p]
            assert {project(w['blocks'][j]['bug']) for j in train}==set(PROJ)-{p}
            f=models[g+'-'+p]=dict(train=train)
            for m in METHODS[3:]:
                rows=[]
                for j in train:
                    b=w['blocks'][j];q=scores[g][b['bug']];a=pools[j];past=[]
                    for t in range(len(b['ids'])):
                        x=features(m,q,b['ids'],t,past)
                        y=(segment(a['B3'],t)-segment(a['B0'],t))/NS
                        rows.append((x,y));past.append(a['B0']['rows'][t]['status'])
                f[m]=fit(rows)
    return models
def decide(m,q,ids,models,reveal):
    if m in METHODS[:3]:return dict(k={'B3':0,'B0':len(ids),'head':1}[m],pred=[])
    pred=[];past=[]
    for t in range(len(ids)):
        v=predict(features(m,q,ids,t,past),models[m])
        assert math.isfinite(v)
        pred.append(v)
        if v<=0:break
        past.append(reveal(t))
    return dict(k=len(past),pred=pred)
def plan(w,scores,pools,fits):
    out=[]
    for j,b in enumerate(w['blocks']):
        g,n=b['gen'],b['bug'];q=scores[g][n];f=fits[g+'-'+project(n)]
        assert j not in f['train'] and q['light']['order'][:8]==b['ids']
        def reveal(t):return pools[j]['B0']['rows'][t]['status']
        arms={m:decide(m,q,b['ids'],f,reveal) for m in METHODS}
        out.append(dict(index=j,bug=n,gen=g,ids=b['ids'],arms=arms,fee={m:q[col(m)]['prep'] for m in METHODS}))
    return out
def join(a,k):
    n=len(a['B0']['rows']);assert 0<=k<=n
    now=0;at=[]
    for i in range(n):
        z=a['B0' if i<k else 'B3']
        if i==0 or i==k:now+=z['rows'][0]['start_ns']
        r=z['rows'][i];elapsed=r['finish_ns']-r['start_ns']
        assert 0<=elapsed<=min(180*NS,segment(z,i))
        at.append(now+elapsed);now+=segment(z,i)
    return now,at
def evaluate(b,ref,a):
    ids=b['ids'];n=len(ids);arms={}
    table=[join(a,k) for k in range(n+1)]
    for m,k in [('B0',n),('B3',0)]:
        assert table[k]==(a[m]['wall_ns'],[r['finish_ns'] for r in a[m]['rows']])
        assert ref[m]['timeout']==0 and not ref[m]['wrong']
    assert all({'syntax_failed':'compile_failed','trigger_failed':'tests_failed'}.get(y['status'],y['status'])==x['status']
            for x,y in zip(a['B0']['rows'],a['B3']['rows'],strict=True))
    hits=[i for i,t in ref['B0']['passed']];known=[i for i,t in ref['B0']['known']]
    assert hits==[x['i'] for x in a['B0']['rows'] if x['status']=='passed']
    for m,d in b['arms'].items():
        k=d['k'];wall,at=table[k];fee=b['fee'][m]
        ret=[t/NS+fee for t in at]
        assert ret==sorted(ret) and ret[-1]<=wall/NS+fee
        when=lambda v:ret[ids.index(v[0])] if v else None
        caps={str(c):dict(completed=sum(t<=c for t in ret),
            passed=[i for i,t in zip(ids,ret) if i in hits and t<=c],
            known=[i for i,t in zip(ids,ret) if i in known and t<=c]) for c in (180,600)}
        z=arms[m]=dict(k=k,wall=wall/NS,fee=fee,total=wall/NS+fee,at=ret,first=when(hits),correct=when(known),caps=caps)
        if m in ('B0','B3'):
            assert z['total']==ref[m]['total'] and z['correct']==ref[m]['correct'] and z['first']==ref[m]['first']
            for c,r in caps.items():
                t=ref[m]['caps'][c]
                assert (r['completed'],r['passed'],r['known'])==(t['completed'],t['pass_ids'],t['known_ids'])
    best=min(wall for wall,at in table)/NS
    return dict(methods=arms,passed=hits,known=known,unknown=ref['B0']['unknown'],grid=[wall for wall,at in table],
                max_light=arms['B3']['wall']-best,max_multi=arms['B3']['total']-best-b['fee']['MF'])
def group(rows):
    summary={}
    for m in METHODS:
        v=[r['methods'][m] for r in rows.values()]
        s=summary[m]=dict(direct_pools=sum(x['k']>0 for x in v),direct_items=sum(x['k'] for x in v),
             all_direct=sum(x['k']==len(x['at']) for x in v))
        for k in ('total','fee','wall'):s[k]=math.fsum(x[k] for x in v)
        for k in ('first','correct'):
            times=[x[k] for x in v if x[k] is not None]
            s[k]=math.fsum(times)/len(times)
        s['budget']={c:{key:sum(bool(x['caps'][c][key]) for x in v) for key in ('passed','known')} for c in ('180','600')}
    comparisons={}
    for right in ('B3','head','LF','SF','M'):
        d={b:v['methods'][right]['total']-v['methods']['MF']['total'] for b,v in rows.items()}
        drop={b:math.fsum(y for n,y in d.items() if n!=b) for b in d}
        projects={p:math.fsum(y for n,y in d.items() if project(n)!=p) for p in PROJ}
        loss={c:{k:[b for b,v in rows.items() if v['methods'][right]['caps'][c][k] and not v['methods']['MF']['caps'][c][k]]
            for k in ('passed','known')} for c in ('180','600')}
        ok=(min(math.fsum(d.values()),*drop.values(),*projects.values())>0 and
            all(summary['MF'][k]<summary[right][k] for k in ('first','correct')) and
            not any(t for q in loss.values() for t in q.values()))
        comparisons[right]=dict(delta=d,drop=drop,drop_project=projects,loss=loss,net=math.fsum(d.values()),success=ok)
    return dict(methods=summary,comparisons=comparisons,main=comparisons['B3']['success'],
        extra=all(v['success'] for v in comparisons.values()),max_light=math.fsum(r['max_light'] for r in rows.values()),
        max_multi=math.fsum(r['max_multi'] for r in rows.values()))
def sanity():
    f=fit([([1,4],1),([2,4],3),([3,4],5)])
    assert abs(predict([2,4],f)-3)<1e-10 and f['coef'][-1]==0
    q={'light':{'score':[1.,.2,.7]}}
    v=dict(mu=[0]*5,sd=[1]*5,coef=[0,1,0,0,-2,0])
    def seen(t):
        assert t==0
        return 'compile_failed'
    assert decide('LF',q,[0,1,2],{'LF':v},seen)['k']==1
    v['coef']=[0]*6
    assert decide('LF',q,[0,1,2],{'LF':v},lambda _:1/0)['k']==0
    def simple(init,unit):
        return dict(wall_ns=init+2*unit,rows=[dict(start_ns=init+i*unit,finish_ns=init+(i+1)*unit-1) for i in range(2)])
    z=dict(B0=simple(1,8),B3=simple(5,4))
    assert join(z,1)==(18,[8,17]) and join(z,0)[0]==13 and join(z,2)[0]==17
    print('OK ridge, no lookahead, tie and three preparation cases')
def main(check):
    assert __debug__ and os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15 and len(os.sched_getaffinity(0))==1
    w,q,pools=load()
    lock=dict(run=RUN,inputs=PIN,empty=w['empty'],program={k:sha(D/k) for k in ('replay.py','launch.sh','verify.py')})
    save('sealed.json',lock,check)
    save('models.json',train(w,q,pools),check)
    save('schedule.json',plan(w,q,pools,read(D/'models.json')),check)
    print('FROZEN',stamp(),sha(D/'schedule.json'),flush=True)
    s=read(E/'summary.json');rows={g:{} for g in GEN}
    for b in read(D/'schedule.json'):
        g=b['gen'];n=b['bug']
        rows[g][n]=evaluate(b,s['rows'][g][n],pools[b['index']])
    sums={g:group(v) for g,v in rows.items()}
    save('summary.json',dict(run=RUN,rows=rows,summary=sums,
        main=all(v['main'] for v in sums.values()),extra=all(v['extra'] for v in sums.values())),check)
    print('CHECKED',stamp(),sha(D/'summary.json'),flush=True)
if __name__=='__main__':
    sanity()
    if sys.argv[1:]!=['sanity']:
        assert sys.argv[1:] in (['run'],['check'])
        main(sys.argv[1:]==['check'])
