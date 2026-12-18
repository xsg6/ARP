"""E17. Project-held-out prediction and abstention on frozen development pools."""
import hashlib,json,math,os,platform,sys
from statistics import mean,pstdev
from time import perf_counter_ns as tick
from datetime import datetime,timezone
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_c2728aca'
PIN={
  "e17/PLAN.md": "4832577fd28311991c2cbf7b4233508f99ec50776e580db8aa9d503fa0e9dc54",
  "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
  "e2/risk.py": "7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433",
  "d10/lock.json": "1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1",
  "e15/run.json": "2f144864c59414926848800bad155262015b265f6429ce60fed523dc5a6de7d9",
  "e15/lock.json": "54b349ea000a997ff55d65f3ab139e77e238c87f7326acedb706272ace47d3ff",
  "e15/sealed.json": "eb2ddd0398a9f3bda9abf8cd2f6897c8d5172d338e9aca6809bcdae6c69820af",
  "e14/run.json": "af9b4a210ec18829f63111ed6e0b5f33137127281f69506d825a1bcca62200e7",
  "e14/lock.json": "9261b7ef2a77ad355efb99eeb1eb310059f1194c0bc7305d1c311667a7a5c666"
}
G=('qwen','deepseek')
BLOCKS={'Codec':18,'Csv':15,'Gson':15,'JacksonCore':22}
RAW=('prior','max','union')
BASE=RAW+('gen','light')
SEM=('single','mean','multi')
METHODS=BASE+SEM
FLOWS=('light','now_win')
NS=10**9
CAPS=(180,600)
def stamp():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def take(k,h):
    data=(ROOT/k).read_bytes()
    assert hashlib.sha256(data).hexdigest()==h[k],k
    return json.loads(data)
def save(k,v):
    with (D/(k+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(v,allow_nan=False,separators=(',',':'))+'\n')
def project(b):return b.split('-')[0]




# Reuse the pinned E2 ridge solver.
def sigmoid(x):
    z=math.exp(-abs(x))
    return 1/(1+z) if x>=0 else z/(1+z)
def dot(u,v):return sum(x*y for x,y in zip(u,v))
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
    assert set(y for x,y in rows)=={0,1}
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


def stats(v):return [max(v),mean(v),pstdev(v)]
def features(m,p,g,z):
    if not p or m=='prior':return []
    if m=='max':return [max(p)]
    if m=='union':return [1-math.prod(1-x for x in p)]
    f=[math.log1p(len(p))]+stats(g)
    if m=='gen':return f
    top=sorted(p,reverse=True)+[0]
    f+=stats(p)+[top[0]-top[1]]
    if m=='light':return f
    q=[s/x-0.5 for s,x in zip(z[m]['score'],p)]
    return f+stats(q)+[q[p.index(top[0])]]

def freeze():
    before=PIN.copy()
    for k,h in PIN.items():assert sha(ROOT/k)==h
    e=take('e1/lock.json',before);d=take('d10/lock.json',before)
    assert len(e['blocks'])==24 and e['input_hash']==d['input_hash']
    runs={k:take(k+'/run.json',before) for k in ('e14','e15')}
    lock=take('e15/lock.json',before)
    seal=take('e15/sealed.json',before)
    for k,r in runs.items():
        assert r['phase']=='development' and r['artifacts']['lock.json']==PIN[k+'/lock.json']
    assert runs['e15']['artifacts']['sealed.json']==PIN['e15/sealed.json']
    out={};after={}
    for g in G:
        before['e1/'+g+'_frozen.json']=e['frozen'][g]
        before['d10/'+g+'_scores.json']=d['scores'][g]
        after['e1/'+g+'_events.json']=lock['after']['e1/'+g+'_events.json']
        a=take('e1/'+g+'_frozen.json',before);scores=take('d10/'+g+'_scores.json',before)
        plans={}
        for k,r in runs.items():
            name=g+'_plans.json'
            before[k+'/'+name]=r['artifacts'][name]
            plans[k]=take(k+'/'+name,before)
            after[k+'/'+g+'_600.json']=r['artifacts'][g+'_600.json']
        assert seal['files'][name]==before['e15/'+name]
        db=out[g]={}
        assert len(a)==70 and set(a)==set(scores)==set(plans['e14'])==set(plans['e15'])
        for b,z in a.items():
            p=z['light']['score'];gg=scores[b]['generation'];n=len(p)
            assert p==scores[b]['light'] and len(gg)==n and all(0<x<=1 for x in p)
            assert all(math.isfinite(v) for v in gg)
            arms=plans['e15'][b]['arms']
            assert arms['light']==plans['e14'][b]['arms']['light']
            assert arms['light']['base']==z['light']['prep']
            assert arms['light']['full']==z['light']['order'] and plans['e15'][b]['n']==n
            for m in ('light',)+SEM:
                v=z[m]['score']
                assert len(v)==n and sorted(range(n),key=lambda i:(-v[i],i))==z[m]['order']
                if m in SEM:assert all(0<=s/x-0.5<=1 for s,x in zip(v,p))
            x={};cost={}
            for m in METHODS:
                t=tick();x[m]=features(m,p,gg,z);ns=tick()-t
                score=0 if m in ('prior','gen') else z[m if m in SEM else 'light']['prep']
                cost[m]=[score,ns] if n else [0,0]
            flow={}
            for k in FLOWS:
                v=arms[k]
                assert v['order']==v['full'][:20] and v['prep']==v['base']+(v['prefix_ns']+v['sort_ns'])/NS
                flow[k]=[v['order'],v['prep'],v['base']]
            db[b]=dict(n=n,x=x,cost=cost,flow=flow)
        assert sum(r['n'] for r in db.values())==dict(qwen=1509,deepseek=1264)[g]
    assert set(out[G[0]])==set(out[G[1]])
    ids=sorted(out[G[0]])
    folds={k:[b for b in ids if project(b)==k] for k in BLOCKS}
    assert {k:len(v) for k,v in folds.items()}==BLOCKS
    return out,folds,before,after

def prob(m,f,x):
    if m in ('max','union'):return x[0]
    return f['constant'] if 'constant' in f else predict(f,x)
def vote(ps,ts):
    v=[p<t for p,t in zip(ps,ts) if t is not None]
    return len(v)>=2 and all(v)
def outer(db,folds,y,k,m):
    records=[]
    for cal in folds:
        if cal==k:continue
        tr=[b for p in folds if p not in (k,cal) for b in folds[p] if db[b]['n']]
        ca=[b for b in folds[cal] if db[b]['n']]
        t=tick()
        ny=sum(y[b] for b in tr)
        f={} if m in ('max','union') else (
            dict(constant=(ny+1)/(len(tr)+2)) if m=='prior' or ny in (0,len(tr))
            else fit([(db[b]['x'][m],y[b]) for b in tr]))
        pos=[prob(m,f,db[b]['x'][m]) for b in ca if y[b]]
        th=min(pos,default=None)
        records.append(dict(train=tr,cal=ca,project=cal,npos=ny,cpos=len(pos),fit=f,threshold=th,fit_cal_ns=tick()-t))
    pred={}
    for b in folds[k]:
        if not db[b]['n']:
            pred[b]=dict(p=0,skip=False,ps=[],ns=0)
            continue
        t=tick()
        ps=[prob(m,r['fit'],db[b]['x'][m]) for r in records]
        p=mean(ps);skip=vote(ps,[r['threshold'] for r in records])
        pred[b]=dict(p=p,skip=skip,ps=ps,ns=tick()-t)
    return records,pred

def replay(arm,events,fees,cap,gate,skip,share):
    ids,prep,base=arm
    down=0 if skip else prep-(base if share else 0)
    t=gate+down
    assert 0<=t<cap
    done=[];cut=None;hit=None;pay=0
    if not skip:
        for i,fee in zip(ids,fees):
            dt=events[i][0]
            if t>=cap or t+dt>cap:
                if t<cap:cut=i
                t=cap;break
            t+=dt
            done.append([i,t])
            charge=min(cap-t,fee/NS);pay+=charge;t+=charge
            if events[i][1]=='passed':
                hit=[i,len(done),done[-1][1],events[i][2]]
                break
    return dict(skip=skip,gate=gate,down=down,done=done,fees=pay,cut=cut,spent=t,hit=hit)
def bounds(a,b):
    # Correct coverage of a minus b. At most one pass in either method.
    if a and b and a[0]==b[0]:return [0,0]
    def val(h,hi):return 0 if not h else hi if h[-1] is None else h[-1]
    return [val(a,0)-val(b,1),val(a,1)-val(b,0)]
def sanity():
    assert not vote([0,0,0],[None,None,1]) and vote([0,0,0],[None,1,1])
    assert not vote([0,1,0],[None,1,1])
    assert features('multi',[],[],{})==[] and features('light',[0.4],[2],{})[-1]==0.4
    assert abs(features('mean',[.2,.2],[1,1],{'mean':{'score':[.14,.16]}})[-1]-.2)<1e-10
    ev=[[3,'test_timeout',0],[2,'passed',None]]
    def r(c):return replay([[0,1],0,0],ev,[0,1],c,0,False,False)
    assert r(4)['cut']==1 and not r(4)['hit'] and r(5)['hit']==[1,2,5,None]
    assert bounds(r(5)['hit'],r(5)['hit'])==[0,0] and bounds(None,r(5)['hit'])==[-1,0]
    folds={p:[p+str(i) for i in range(3)] for p in 'abcd'}
    db={b:dict(n=int(b[1]!='2'),x={'light':[float(b[1])]}) for ids in folds.values() for b in ids}
    y={b:int(b[1]=='1') for b in db}
    def run():
        rec,pr=outer(db,folds,y,'a','light')
        return [(r['fit'],r['threshold']) for r in rec],[(v['p'],v['skip']) for v in pr.values()]
    a=run();y['a1']=0;y['a0']=1
    assert a==run() and a[1][-1]==(0,False)
    y['c1']=y['d1']=0
    rec,pr=outer(db,folds,y,'a','light')
    assert 'constant' in rec[0]['fit'] and not any(v['skip'] for v in pr.values())
    print('OK synthetic only: empty singleton tie abstention timeout deadline interruption shared unknown outer label flip one-class')

def run():
    assert os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15
    start=stamp();data,folds,before,after=freeze()
    for g in G:save(g+'_inputs',data[g])
    pins={k:sha(D/k) for k in ['pool.py','report.py','verify.py','PLAN.md','sanity.log']+[g+'_inputs.json' for g in G]}
    save('lock',dict(run_id=RUN,phase='development',start=start,locked=stamp(),folds=folds,before=before,after=after,files=pins))
    labels={};events={}
    for g in G:
        ev=events[g]=take('e1/'+g+'_events.json',after)
        db=data[g]
        assert set(db)==set(ev) and all(len(ev[b])==db[b]['n'] for b in db)
        # Only binary observations reach the fitting stage.
        y=labels[g]={b:int(any(kind=='passed' for dt,kind,l in rows)) for b,rows in ev.items()}
        models={};pred={}
        for m in METHODS:
            models[m]={};pred[m]={}
            for k in folds:
                r,t=outer(db,folds,y,k,m)
                models[m][k]=r;pred[m].update(t)
        save(g+'_models',models);save(g+'_predictions',pred)
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    for g in G:
        pred=read(D/(g+'_predictions.json'));ev=events[g]
        for k,src in zip(FLOWS,['e14','e15']):
            old=take(src+'/'+g+'_600.json',after)[k]
            for c in CAPS:
                records={m:{} for m in ('no_gate',)+METHODS}
                for b,v in data[g].items():
                    arm=v['flow'][k];row=old[b];t=arm[1];fees=[];hit=False
                    assert row['interrupted'] is None and row['spent']<600
                    for j,(i,at,fee) in enumerate(row['completed']):
                        dt,kind,l=ev[b][i]
                        assert not hit and i==arm[0][j] and dt>=0 and abs(t+dt-at)<1e-7 and fee>=0
                        t=at+fee/NS;fees.append(fee);hit=kind=='passed'
                    assert abs(t-row['spent'])<1e-7 and (hit or len(fees)==len(arm[0]))
                    for m in records:
                        gate=0;skip=share=False
                        if m!='no_gate' and v['n']:
                            s,ns=v['cost'][m];a=pred[m][b]
                            gate=s+(ns+a['ns'])/NS;skip=a['skip']
                            share=k=='light' and m not in ('gen','prior')
                        records[m][b]=replay(arm,ev[b],fees,c,gate,skip,share)
                save(g+'_'+k+'_'+str(c),records)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print(RUN,'OK',start,stamp(),'2 sources 4 projects 8 predictors 2 flows 2 budgets')
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise ValueError('choose sanity or run')
