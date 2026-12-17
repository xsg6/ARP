"""E3. Project-cross-fitted distillation of compilation confidence."""
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean
from time import perf_counter_ns as tic
import math, hashlib, json, os, platform, sys
D=Path(__file__).resolve().parent
G=('qwen','deepseek')
P=('Codec','Csv','Gson','JacksonCore')
M=('cheap','self','kd')
B=(180,600)
REG='34e9042c7c02d9cdf3db9afb8acce9ee5336dab5205af57068cefce708a4ee35'
INPUT={
  "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
  "e1/qwen_events.json": "a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87",
  "d10/qwen_scores.json": "58db116e29a34a4854a6d8408cc107a8e2021ec6e764bb315e03ff0a4db0ad88",
  "e1/stop.py": "f048eb037ac9b2d069921200d6f19a9b34c2981551e6f44a51cc7120b3744dab",
  "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
  "e1/deepseek_events.json": "5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94",
  "d10/deepseek_scores.json": "66d604909a23256423661464309c956198d4e5e596e4ece870fb9bfa97c5d760",
  "e2/deepseek_plans.json": "739c7a2c8a45d17d081e454025983143a788594c8940ec23e588828b8824ca46",
  "e2/qwen_plans.json": "3e0bb7036a5c445ad36e59668807dda4d3e6147696f5b8b34533a4fde0b78bf6"
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_bytes())
def save(k,o):
    with (D/(k+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(o,separators=(',',':'),allow_nan=False)+'\n')
def project(b):return b.split('-')[0]
def sigmoid(x):
    z=math.exp(-abs(x))
    return 1/(1+z) if x>=0 else z/(1+z)
def dot(u,v):return sum(x*y for x,y in zip(u,v))
def features(raw,m):
    l=raw['light']['score']
    c=raw['light_cost']['score']
    cols=[raw['generation'],l,[a/b for a,b in zip(l,c)]]
    if m!='cheap':cols.append([a/b-.5 for a,b in zip(raw[m]['score'],l)])
    return list(zip(*cols))
def standard(row,f):
    return [1.]+[(x-m)/s for x,m,s in zip(row,f['mu'],f['sd'])]
def predict(f,row):return sigmoid(dot(f['coef'],standard(row,f)))
def solve(h,g):
    a=[r[:]+[x] for r,x in zip(h,g)]
    for j,row in enumerate(a):
        pivot=row[j]
        assert pivot>1.e-14
        a[j]=[v/pivot for v in row]
        for i in range(len(a)):
            if i!=j:a[i]=[x-a[i][j]*y for x,y in zip(a[i],a[j])]
    return [r[-1] for r in a]
def fit(examples):
    cols=list(zip(*(x for x,y in examples)))
    mu=[mean(z) for z in cols]
    sd=[math.sqrt(mean((x-m)**2 for x in z)) or 1. for m,z in zip(mu,cols)]
    w=[0.]*(len(mu)+1)
    f=dict(mu=mu,sd=sd,coef=w,rows=len(examples))
    rows=[(standard(x,f),y) for x,y in examples]
    n=len(w)
    assert all(0<=y<=1 for x,y in rows) and 0<sum(y for x,y in rows)<len(rows)
    for step in range(61):
        grad=[0.]+w[1:]
        h=[[float(i==j and i>0) for j in range(n)] for i in range(n)]
        for x,y in rows:
            p=sigmoid(dot(x,w))
            for i,xi in enumerate(x):
                grad[i]+=(p-y)*xi
                wt=p*(1-p)*xi
                for j,xj in enumerate(x):h[i][j]+=wt*xj
        err=max(map(abs,grad))
        if err<1e-7:
            f.update(steps=step,gradient=err)
            return f
        if step==60:raise ValueError('did not converge')
        update=solve(h,grad)
        for i in range(n):w[i]-=update[i]

def load_scores(g):
    data=read(D.parent/'e1'/(g+'_frozen.json'))
    d10=read(D.parent/'d10'/(g+'_scores.json'))
    assert data.keys()==d10.keys() and len(data)==70 and set(map(project,data))==set(P)
    for b,d in data.items():
        r=d10[b]
        d['generation']=r['generation']
        n=len(r['generation'])
        for m in ('light','light_cost'):
            assert r[m]==d[m]['score'] and len(r[m])==n and all(x>0 for x in r[m])
        assert d['light']['order']==sorted(range(n),key=lambda i:(-r['light'][i],i))
        x=features(d,'cheap')
        assert len(x)==n and all(math.isfinite(v) for row in x for v in row)
    return data
def outcomes(g):
    ev=read(D.parent/'e1'/(g+'_events.json'))
    assert {s for row in ev.values() for _,s,k in row}<={'passed','tests_failed','test_timeout','compile_failed'}
    return ev
def compiles(ev):
    return {b:[int(s!='compile_failed') for t,s,k in v] for b,v in ev.items()}
def restrict(r):
    return {k:r[k] for k in ('generation','light','light_cost')}

def student(training,y,method):
    projects=sorted(set(map(project,training)))
    assert len(projects) in (2,3) and training.keys()==y.keys()
    mode={'self':'cheap','kd':'multi'}[method]
    inputs={b:features(row,mode) for b,row in training.items()}
    for b,rows in inputs.items():
        assert len(rows)==len(y[b]) and all(math.isfinite(x) for r in rows for x in r)
        if mode=='multi':assert all(0<=r[-1]<=1 for r in rows)
    teachers={}
    for pr in projects:
        teachers[pr]=fit([(v,z) for b,row in inputs.items() if project(b)!=pr
                          for v,z in zip(row,y[b])])
    targets=[]
    for b,row in inputs.items():
        f=teachers[project(b)]
        for v,z in zip(row,y[b]):
            targets.append((v[:3],.5*(z+predict(f,v))))
    return dict(**fit(targets),teachers=teachers)

def train(other,y,method):
    train_projects=set(map(project,other))
    assert len(train_projects)==3
    inner={}
    for hold in sorted(train_projects):
        train_rows={b:v for b,v in other.items() if project(b)!=hold}
        f=student(train_rows,{b:y[b] for b in train_rows},method)
        good=[predict(f,v) for b,r in other.items() if project(b)==hold
              for v,z in zip(features(restrict(r),'cheap'),y[b]) if z]
        inner[hold]=dict(model=f,success=len(good),minimum=min(good,default=1.))
    limit=min((t['minimum'] for t in inner.values() if t['success']),default=0.)
    return dict(inner=inner,cut=limit,outer=student(other,y,method))

def decide(r,m,fold):
    assert set(r)=={'generation','light','light_cost'}
    order=r['light']['order']
    if m=='light':return dict(keep=order,extra_ns=0,prep=r['light']['prep'])
    start=tic()
    p=[predict(fold['outer'],x) for x in features(r,'cheap')]
    keep=[i for i in order if p[i]>=fold['cut']]
    elapsed=tic()-start
    return dict(p=p,keep=keep,extra_ns=elapsed,prep=r['light_cost']['prep'])

def plan(g,raw,y):
    baseline=read(D.parent/'e2'/(g+'_plans.json'))
    assert y.keys()==raw.keys() and all(len(y[b])==len(v['generation']) for b,v in raw.items())
    assert sum(map(len,y.values()))=={'qwen':1509,'deepseek':1264}[g]
    plans={}
    for held in P:
        other={b:r for b,r in raw.items() if project(b)!=held}
        training={b:y[b] for b in other}
        fits={'cheap':baseline[held]['fits']['cheap']}
        for m in ('self','kd'):
            start=tic()
            f=train(other if m=='kd' else {b:restrict(r) for b,r in other.items()},training,m)
            fits[m]=dict(**f,fit_ns=tic()-start)
        # Only student coefficients, scaling and threshold leave the fit stage.
        serving={m:dict(outer={k:f['outer'][k] for k in ('mu','sd','coef')},cut=f['cut'])
                 for m,f in fits.items()}
        choices={b:{m:decide(restrict(r),m,serving.get(m)) for m in ('light',)+M}
                 for b,r in raw.items() if project(b)==held}
        for b,t in choices.items():
            for key in ('p','keep'):assert t['cheap'][key]==baseline[held]['choices'][b]['cheap'][key]
        cost={m:sum(r[m]['prep'] for r in other.values()) for m in ('light_cost','multi')}
        plans[held]=dict(fits=fits,choices=choices,training_cache_seconds=cost)
    save(g+'_plans',plans)
def auc(p,t):
    a=[z for z,y in zip(p,t) if y]
    b=[z for z,y in zip(p,t) if not y]
    if a and b:return sum((x>y)+.5*(x==y) for x in a for y in b)/(len(a)*len(b))
def classify(pred,target):
    by={b:auc(pred[b],target[b]) for b in pred}
    values=[v for v in by.values() if v is not None]
    pairs=[(p,y) for b,v in pred.items() for p,y in zip(v,target[b])]
    bins=[[(p,y) for p,y in pairs if min(int(p*10),9)==j] for j in range(10)]
    return dict(auc=mean(values) if values else None,eligible=len(values),per_bug=by,n=len(pairs),
        brier=mean((p-y)**2 for p,y in pairs),pred=mean(p for p,y in pairs),
        true=mean(y for p,y in pairs),ece=sum(abs(sum(p-y for p,y in row)) for row in bins)/len(pairs))
def measure(g,simulate,compare):
    ev=outcomes(g)
    y=compiles(ev)
    fs=read(D/(g+'_plans.json'))
    def replay(z,v,c):
        return simulate(dict(order=z['keep'],prep=z['prep']),
                        dict(n=len(z['keep']),extra_ns=z['extra_ns']),v,c)
    table={}
    result={}
    for m in ('light',)+M:
        selected={b:fs[project(b)]['choices'][b][m] for b in ev}
        r=result[m]=dict(prep=sum(t['prep'] for t in selected.values()),
                online_ns=sum(t['extra_ns'] for t in selected.values()),selected=sum(len(t['keep']) for t in selected.values()))
        if m!='light':
            r['classification']={pr:classify({b:v['p'] for b,v in selected.items() if pr=='all' or project(b)==pr},y)
                                 for pr in ('all',)+P}
        skipped={key:{b:[i for i,(t,s,k) in enumerate(v) if i not in selected[b]['keep'] and cond(s,k)]
                     for b,v in ev.items()} for key,cond in (
            ('failed',lambda s,k:s=='compile_failed'),('compilable',lambda s,k:s!='compile_failed'),
            ('passed',lambda s,k:s=='passed'),('known',lambda s,k:k==1))}
        r['removed']={k:sum(map(len,v.values())) for k,v in skipped.items()}
        r['cases']={k:{b:a for b,a in v.items() if a} for k,v in skipped.items() if k!='failed'}
        for c in B:
            rows=table.setdefault(c,{})[m]={b:replay(v,ev[b],c) for b,v in selected.items()}
            block=r[c]={k:sum(z[k] for z in rows.values()) for k in ('done','spent','capped')}
            for attr in ('plausible','known'):block[attr]=sorted(b for b,v in rows.items() if v[attr])
            block['projects']={pr:sum(z['spent'] for b,z in rows.items() if project(b)==pr) for pr in P}
    paired={c:{m:compare(v['kd'],v[m]) for m in ('light','cheap','self')} for c,v in table.items()}
    main=result['kd']['classification']['all']
    ok=not result['kd']['removed']['known']
    for m in ('cheap','self'):
        control=result[m]['classification']['all']
        ok=ok and main['auc']>control['auc'] and main['brier']<=control['brier']
    ok=ok and all(w['advance'] for v in paired.values() for w in v.values())
    save(g+'_replay',table)
    return dict(arms=result,paired=paired,advance=ok)
def sanity():
    assert auc([1,0,1],[1,0,0])==.75 and auc([1],[0]) is None
    f=fit([([1],1),([1],0),([1],1)])
    assert abs(predict(f,[1])-2/3)<1e-8
    soft=fit([([1],.1),([1],.5),([1],.3)])
    assert abs(predict(soft,[1])-.3)<1e-8
    raw=dict(light=dict(order=[1,0],score=[1,1],prep=1.),generation=[0,0],
             light_cost=dict(score=[1,1],prep=2.))
    fake=dict(outer=dict(mu=[0]*3,sd=[1]*3,coef=[0]*4),cut=.5)
    assert decide(raw,'cheap',fake)['keep']==[1,0]
    fake['cut']=.51
    assert not decide(raw,'cheap',fake)['keep']
    assert compiles({'x':[[4,'test_timeout',None],[3,'compile_failed',0]]})['x']==[1,0]
    print('M0 OK',stamp())
def run():
    assert not list(D.glob('*.json')) and os.nice(0)>=10 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sha(D/'PLAN.md')==REG
    for path,h in INPUT.items():assert sha(D.parent/path)==h
    sys.path.insert(0,str(D.parent/'e1'))
    from stop import simulate,compare
    meta=dict(run_id='run_20261217_781a60f8',started=stamp(),phase='development',nice=os.nice(0),gpu=False,
              python=platform.python_version(),budgets=B,plan=REG,script=sha(Path(__file__)))
    raw={g:load_scores(g) for g in G}
    assert raw['qwen'].keys()==raw['deepseek'].keys()
    save('lock',dict(locked=stamp(),inputs=INPUT,plan=REG,script=meta['script']))
    for g in G:plan(g,raw[g],compiles(outcomes(g)))
    save('sealed',dict(sealed=stamp(),plans={g:sha(D/(g+'_plans.json')) for g in G}))
    print('M1 OK',stamp())
    meta['evaluation']=stamp()
    summary={g:measure(g,simulate,compare) for g in G}
    save('summary',summary)
    meta.update(decision='advance' if all(v['advance'] for v in summary.values()) else 'stop',
                finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))})
    save('run',meta)
    print('M2 OK',meta['decision'],stamp())
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in (['sanity'],['run'])
    if sys.argv[1]=='sanity':sanity()
    else:run()
