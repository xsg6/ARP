"""E11. Frozen development inputs only. One serial CPU worker."""
import hashlib,itertools,json,math,os,platform,sys
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_8be1914f'
PIN={
  "e11/PLAN.md": "383905f50e49a280eb1ca6922a784118163d1ba42cd65e7878dec2539574be3f",
  "e10/run.json": "4f1abb1b710de87ab251c98da95be5421f8fe2d2d46b2c0d2960c56f75257137",
  "e10/lock.json": "96ae667e3fee9a325672251dc46f83f447ebdb33906cd28cdb3b0eea988fb2ad",
  "e10/sealed.json": "bf4b50dd1aed8b2ed41eaec0908adc1b3e894f1ee9ae8df837ed02a932899109"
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
    assert sha(D/'PLAN.md')==PIN['e11/PLAN.md']
    run=take('e10/run.json',PIN)
    lock=take('e10/lock.json',PIN)
    seal=take('e10/sealed.json',PIN)
    assert run['run_id']==lock['run_id'] and run['phase']=='development'
    assert seal['sealed']<=run['evaluated'] and run['artifacts']['sealed.json']==PIN['e10/sealed.json']
    assert all(run['artifacts'][k]==v for k,v in seal['files'].items())
    before={k:v for k,v in PIN.items() if k.startswith('e10/')}
    before['e1/lock.json']=lock['before']['e1/lock.json']
    assert len(take('e1/lock.json',before)['blocks'])==24
    plans={};after={}
    for g in G:
        a='e1/'+g+'_frozen.json';b='e10/'+g+'_plans.json'
        before[a]=lock['before'][a];before[b]=seal['files'][g+'_plans.json']
        raw=take(a,before);p=take(b,before)
        assert raw.keys()==p.keys() and len(p)==70 and set(map(project,p))==set(P)
        bugs={}
        for bug,x in p.items():
            full=raw[bug]['light']['order']
            assert full==x['arms']['light']['order'] and sorted(full)==list(range(x['n']))
            assert x['layer'] in L
            arms={m:x['arms'][m] for m in BASE}
            for arm in arms.values():
                assert [i for i in full if i in arm['order']]==arm['order'] and arm['prep']>=0
            bugs[bug]=dict(n=x['n'],layer=x['layer'],arms=arms)
        assert sum(x['n'] for x in bugs.values())==dict(qwen=1509,deepseek=1264)[g]
        folds={z:dict(train=[k for k in bugs if project(k)!=z],test=[k for k in bugs if project(k)==z]) for z in P}
        plans[g]=dict(bugs=bugs,folds=folds)
        k='e1/'+g+'_events.json';after[k]=lock['after'][k]
        for c in CAPS:
            k=g+'_'+c+'.json';after['e10/'+k]=run['artifacts'][k]
    return plans,before,after
def calibration_input(g,h,plan,hold):
    # The source has a single JSON container. Materialize only the allowed states for this fit.
    events=take('e1/'+g+'_events.json',h)
    fold=plan['folds'][hold]
    assert set(fold['train'])=={b for b in plan['bugs'] if project(b)!=hold}
    return {b:[events[b][i][1] for i in plan['bugs'][b]['arms']['light']['order']] for b in fold['train']}
def fit(hold,seqs):
    assert set(map(project,seqs))==set(P)-{hold}
    paths={}
    for b,seq in seqs.items():
        assert all(s in STATES for s in seq)
        if 'passed' not in seq:continue
        prefix=seq[:seq.index('passed')]
        paths[b]=[prefix.count(s) for s in FAIL]
    points=[list(z) for z in sorted({tuple(z) for z in paths.values()})]
    return dict(paths=paths,points=points,max_total=max(map(sum,points),default=None))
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
    sample={'Csv-1':['test_timeout',FAIL[0],FAIL[0],'passed'],'Gson-2':[FAIL[1],FAIL[1],'passed'],'JacksonCore-3':[FAIL[0]]}
    rule=fit('Codec',sample)
    assert rule['points']==[[0,2],[2,0]] and rule['max_total']==2
    try:fit('Codec',dict(sample,**{'Codec-1':['passed']}))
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
        files={k:sha(D/k) for k in ['PLAN.md','failure.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 frozen orders and folds',stamp(),flush=True)
    fitting=stamp();rules={}
    for g in G:
        rules[g]={}
        plan=read(D/(g+'_plans.json'))
        for z in P:
            states=calibration_input(g,post,plan,z)
            t=tick();rule=fit(z,states);rule['fit_ns']=tick()-t
            rule['state_hash']=hashlib.sha256(json.dumps(states,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            rules[g][z]=rule
    save('rules',rules)
    save('calibrated',dict(fitting=fitting,locked=stamp(),rules=sha(D/'rules.json'),inputs=sha(D/'sealed.json')))
    print('M1b locked 8 calibrations',stamp(),flush=True)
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
                for m in M[k:]+M[:k]:r[m][b]=trial(m,x['arms']['s_lex'],rules[g][z],limit,obs)
            save(g+'_'+c,r)
            print('M2',g,c,len(M)*len(bugs),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
