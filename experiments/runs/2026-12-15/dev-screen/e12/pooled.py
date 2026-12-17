"""E12. Frozen development inputs only. One serial CPU worker."""
import hashlib,itertools,json,math,os,platform,sys
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_e4d69bb5'
PIN={
  "e12/PLAN.md": "05c231c64ff6ee4176a3ef0e039f216c3d3334cab2049b114424d908a9d69a72",
  "e11/run.json": "e100da30e14d18fd19f24c61bedbc569a744beeaa79359e4a25aab52d7d8db7f",
  "e11/lock.json": "68516c500f5b7a90ec13b800fce6b6b943b7f4a34c2d1b378a3cab1e2fc57bda",
  "e11/sealed.json": "dd80d637e10f94ae4f5eaec3febdf6d7294e6a0145b80acbff933fe568413c9a",
  "e11/calibrated.json": "a989eb3c3e32a721df442ff7cf170d53fa3a4c02727303d4febdafefd9db5a8d",
  "e11/failure.py": "378115d998e7ba879853c2633e5b786d57a1d071adb397a8146b07a913c43b9c"
}
G=('qwen','deepseek')
CAPS=('180','600','full')
M=('pair','count')
BASE=('s_lex','s_win','light')
P=('Codec','Csv','Gson','JacksonCore')
L=('ok','configuration','none')
FAIL=('compile_failed','tests_failed')
STATES=FAIL+('passed','test_timeout')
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
def freeze():
    assert sha(D/'PLAN.md')==PIN['e12/PLAN.md']
    run=take('e11/run.json',PIN)
    lock=take('e11/lock.json',PIN)
    seal=take('e11/sealed.json',PIN)
    cal=take('e11/calibrated.json',PIN)
    assert run['run_id']==lock['run_id'] and run['phase']=='development'
    assert seal['sealed']<=cal['fitting']<=cal['locked']<=run['evaluated']
    assert cal['inputs']==PIN['e11/sealed.json'] and cal['rules']==run['artifacts']['rules.json']
    assert all(run['artifacts'][k]==v for k,v in seal['files'].items())
    assert run['artifacts']['calibrated.json']==PIN['e11/calibrated.json']
    assert lock['files']['failure.py']==PIN['e11/failure.py']==sha(ROOT/'e11/failure.py')
    before={k:v for k,v in PIN.items() if k.startswith('e11/')}
    before['e1/lock.json']=lock['before']['e1/lock.json']
    assert len(take('e1/lock.json',before)['blocks'])==24
    plans={};after=dict(lock['after'])
    for g in G:
        a='e1/'+g+'_frozen.json';b='e10/'+g+'_plans.json';e='e11/'+g+'_plans.json'
        before[a]=lock['before'][a];before[b]=lock['before'][b]
        before[e]=seal['files'][g+'_plans.json']
        raw=take(a,before);p=take(b,before);plans[g]=take(e,before)
        bugs=plans[g]['bugs'];folds=plans[g]['folds']
        assert raw.keys()==p.keys()==bugs.keys() and len(p)==70 and set(map(project,p))==set(P)
        assert set(folds)==set(P)
        for z in P:
            assert sorted(folds[z]['test'])==sorted(k for k in p if project(k)==z)
            assert sorted(folds[z]['train'])==sorted(k for k in p if project(k)!=z)
        for bug,x in p.items():
            full=raw[bug]['light']['order']
            assert full==x['arms']['light']['order'] and sorted(full)==list(range(x['n']))
            assert x['layer'] in L
            assert bugs[bug]==dict(n=x['n'],layer=x['layer'],arms={m:x['arms'][m] for m in BASE})
        assert sum(x['n'] for x in bugs.values())==dict(qwen=1509,deepseek=1264)[g]
        for c in CAPS:
            k=g+'_'+c+'.json'
            after['e11/'+k]=run['artifacts'][k]
    assert plans[G[0]]['bugs'].keys()==plans[G[1]]['bugs'].keys()
    assert len(after)==14
    return plans,before,after
def fit(hold,q,d):
    # Inputs consist solely of the two same-fold dictionaries of pre-pass counts.
    pts=set()
    for paths in (q,d):
        for b,v in paths.items():
            assert project(b) in P and project(b)!=hold
            assert len(v)==2 and all(type(x) is int and x>=0 for x in v)
            pts.add(tuple(v))
    return dict(points=[list(t) for t in sorted(pts)],max_total=max(map(sum,pts),default=None))
def calibrate(plans):
    parent=take('e11/rules.json',{'e11/rules.json':take('e11/calibrated.json',PIN)['rules']})
    rules={}
    for z in P:
        paths={g:parent[g][z]['paths'] for g in G}
        for g,t in paths.items():
            assert set(t)<=set(plans[g]['folds'][z]['train'])
            assert not set(t).intersection(plans[g]['folds'][z]['test'])
        t=tick();rule=fit(z,paths['qwen'],paths['deepseek']);rule['merge_ns']=tick()-t
        rule['sources']=paths
        rule['unique_bugs']=len(set(paths['qwen'])|set(paths['deepseek']))
        rules[z]=rule
    return rules
def predict(m,state,c,t,points,maximum):
    if state=='passed':return c,t,'pass'
    if state=='test_timeout':return c,t,'next'
    if state=='compile_failed':c+=1
    elif state=='tests_failed':t+=1
    else:raise ValueError(state)
    stop=False
    if maximum is not None:
        if m=='count':stop=c+t>maximum
        else:stop=not any(x>=c and y>=t for x,y in points)
    return c,t,'failure' if stop else 'next'
def observe(events):
    def obs(i,paid,cap):
        dt=events[i][0]
        if paid+dt>cap:return None
        return dt,events[i][1]
    return obs
def trial(m,a,rule,cap,obs):
    paid=min(a['prep'],cap);o=a['order'];c=t=0
    done=[];reason='exhausted';partial=None
    for j,i in enumerate(o):
        if paid>=cap:
            reason='budget';break
        event=obs(i,paid,cap)
        if event is None:
            paid=cap;partial=i;reason='budget';break
        dt,state=event
        paid+=dt
        at=paid;ns=0;action='end'
        if j+1<len(o) and paid<cap:
            start=tick()
            c,t,action=predict(m,state,c,t,rule['points'],rule['max_total'])
            ns=tick()-start
            paid=min(cap,paid+ns/1e9)
            if paid>=cap:reason='budget'
            elif action!='next':reason=action
        done.append([i,at,ns,state,action])
        if reason!='exhausted':break
    return dict(completed=done,reason=reason,spent=paid,interrupted=partial)
def upper(ka,u,kb,v):
    if kb and not ka and not u:return -1
    return int(not kb and bool(ka or u-v))
def bounds(ka,u,kb,v):
    return [-upper(kb,v,ka,u),upper(ka,u,kb,v)]
def sanity():
    p,pre,post=freeze()
    sample={'Csv-1':[2,0]};other={'Gson-2':[0,2],'Csv-1':[2,0]}
    rule=fit('Codec',sample,other)
    assert rule['points']==[[0,2],[2,0]] and rule['max_total']==2
    assert fit('Codec',{}, {})==dict(points=[],max_total=None)
    assert fit('Codec',{},other)==rule
    for k in [0,1]:
        args=[sample.copy(),other.copy()]
        args[k]['Codec-1']=[1,1]
        try:fit('Codec',*args)
        except AssertionError:pass
        else:raise AssertionError('held-out key accepted')
    seq=[[1,FAIL[0]],[1,'test_timeout'],[1,FAIL[1]],[1,'passed'],[1,FAIL[0]]]
    a={'order':list(range(5)),'prep':0}
    r=trial('pair',a,rule,180,observe(seq))
    assert len(r['completed'])==3 and r['reason']=='failure'
    assert trial('count',a,rule,180,observe(seq))['reason']=='pass'
    for m in M:
        assert predict(m,FAIL[0],1,0,rule['points'],2)==(2,0,'next')
        assert predict(m,FAIL[0],2,0,rule['points'],2)==(3,0,'failure')
        assert predict(m,FAIL[0],0,0,[],None)==(1,0,'next')
        edge=dict(order=[0,1],prep=179.8)
        assert trial(m,edge,rule,180,observe([[.2,'passed']]))['completed']==[[0,180,0,'passed','end']]
        assert trial(m,edge,rule,180,observe([[.2001]]))['interrupted']==0
        assert trial(m,dict(order=[],prep=0),rule,180,observe([]))['reason']=='exhausted'
    sets=[{i for i in range(3) if mask>>i&1} for mask in range(8)]
    for ka,kb,u,v in itertools.product([False,True],[False,True],sets,sets):
        z=[int(ka or bool(u&w))-int(kb or bool(v&w)) for w in sets]
        assert bounds(ka,u,kb,v)==[min(z),max(z)]
    print('M0 OK 256 shared-truth cases, split guard, deadlines',len(pre),len(post),[len(z['bugs']) for z in p.values()],stamp())
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp()
    plans,pre,post=freeze()
    save('lock',dict(run_id=RUN,phase='development',start=start,before=pre,after=post,
        files={k:sha(D/k) for k in ['PLAN.md','pooled.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 frozen orders and folds',stamp(),flush=True)
    fitting=stamp()
    rules=calibrate({g:read(D/(g+'_plans.json')) for g in G})
    save('rules',rules)
    save('calibrated',dict(fitting=fitting,locked=stamp(),rules=sha(D/'rules.json'),inputs=sha(D/'sealed.json')))
    print('M1b locked 4 pooled calibrations',stamp(),flush=True)
    evaluated=stamp()
    rules=read(D/'rules.json')
    for g in G:
        plan=read(D/(g+'_plans.json'))
        bugs=plan['bugs']
        ev=take('e1/'+g+'_events.json',post)
        assert ev.keys()==bugs.keys()
        for b,x in bugs.items():
            assert x['n']==len(ev[b]) and all(math.isfinite(dt) and dt>=0 and s in STATES for dt,s,label in ev[b])
        for c in CAPS:
            limit=math.inf if c=='full' else int(c)
            r={m:{} for m in M}
            for j,(b,x) in enumerate(bugs.items()):
                z=project(b)
                assert b in plan['folds'][z]['test'] and b not in plan['folds'][z]['train']
                k=(j+G.index(g)+CAPS.index(c))%2
                obs=observe(ev[b])
                for m in M[k:]+M[:k]:r[m][b]=trial(m,x['arms']['s_lex'],rules[z],limit,obs)
            save(g+'_'+c,r)
            print('M2',g,c,len(M)*len(bugs),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
