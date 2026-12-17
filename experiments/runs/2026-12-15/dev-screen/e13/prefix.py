"""E13. Frozen development inputs only. One serial CPU worker."""
import hashlib,itertools,json,math,os,platform,sys
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_e52fbbbf'
PIN={
  "e13/PLAN.md": "31cbd51d4fd1773e524ee74488765a3e35cd48e4aac1435ff5054abb512bb868",
  "e12/run.json": "c71172efbb5eeda6caedbf2bc7c301babdeff524ca60c2866189cabb4b0ac29b",
  "e12/lock.json": "8b08ebaacb92349acc0a64c6793e4bcde5e9701c29bf8875e25b7b17bc036ced",
  "e12/sealed.json": "afc742fb46e799e1ef11c41bc372e50772923176191caa3b9df5c349b82ecf0b",
  "e12/calibrated.json": "964eea47726c66056fccfbf8e17e3b85159293659b0258a59bb16e6f43cacfa5",
  "e12/rules.json": "dc67ed9c7deaa6a42717680c0c573189444f59b34c6de6c3b65c9e60ded229e6"
}
G=('qwen','deepseek')
CAPS=('180','600','full')
M=('matched','fixed20')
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
def prefix(order,m,fold,rules):
    start=tick()
    cap=rules[fold]['max_total']+1 if m=='matched' else 20
    selected=order[:cap]
    ns=tick()-start
    return dict(order=selected,limit=cap,prefix_ns=ns)
def freeze(measure):
    assert sha(D/'PLAN.md')==PIN['e13/PLAN.md']
    run=take('e12/run.json',PIN);lock=take('e12/lock.json',PIN)
    seal=take('e12/sealed.json',PIN);cal=take('e12/calibrated.json',PIN)
    rules=take('e12/rules.json',PIN)
    assert run['phase']=='development' and run['run_id']==lock['run_id']
    assert seal['sealed']<=cal['fitting']<=cal['locked']<=run['evaluated']
    assert cal['inputs']==PIN['e12/sealed.json']
    assert cal['rules']==run['artifacts']['rules.json']==PIN['e12/rules.json']
    assert all(run['artifacts'][k]==v for k,v in seal['files'].items())
    assert set(rules)==set(P)
    before={k:v for k,v in PIN.items() if k.startswith('e12/')}
    before['e1/lock.json']=lock['before']['e1/lock.json']
    assert len(take('e1/lock.json',before)['blocks'])==24
    after={k:v for k,v in lock['after'].items() if k.startswith(('e1/','e10/'))}
    plans={}
    for g in G:
        k='e12/'+g+'_plans.json';raw='e10/'+g+'_plans.json'
        before[k]=seal['files'][g+'_plans.json'];before[raw]=lock['before'][raw]
        origin=take(k,before);base=take(raw,before)
        assert len(base)==70 and base.keys()==origin['bugs'].keys() and set(map(project,base))==set(P)
        assert sum(z['n'] for z in base.values())==dict(qwen=1509,deepseek=1264)[g]
        for z in P:
            assert sorted(origin['folds'][z]['train'])==sorted(b for b in base if project(b)!=z)
            assert sorted(origin['folds'][z]['test'])==sorted(b for b in base if project(b)==z)
            assert set(rules[z]['sources'])==set(G)
            for src in G:assert set(rules[z]['sources'][src])<=set(origin['folds'][z]['train'])
            assert rules[z]['max_total']==(14 if z=='Gson' else 19)
        plans[g]={}
        for j,(b,p) in enumerate(origin['bugs'].items()):
            assert p['arms']=={m:base[b]['arms'][m] for m in BASE}
            assert p['n']==base[b]['n'] and p['layer']==base[b]['layer'] and p['layer'] in L
            lex=p['arms']['s_lex'];order=lex['order']
            assert len(set(order))==len(order) and all(0<=i<p['n'] for i in order)
            if measure:
                off=(j+G.index(g))%2
                for m in M[off:]+M[:off]:
                    a=prefix(order,m,project(b),rules)
                    a['prep']=lex['prep']+a['prefix_ns']/1e9
                    p['arms'][m]=a
            plans[g][b]=p
        for c in CAPS:
            fname=g+'_'+c+'.json'
            after['e12/'+fname]=run['artifacts'][fname]
    assert len(after)==14 and plans['qwen'].keys()==plans['deepseek'].keys()
    return plans,before,after
def observe(events):
    def obs(i,paid,cap):
        dt=events[i][0]
        if paid+dt>cap:return None
        return dt,events[i][1]
    return obs
def trial(a,cap,obs):
    order=a['order'];paid=min(cap,a['prep']);done=[];partial=None;reason='exhausted'
    for j,i in enumerate(order):
        if paid>=cap:
            reason='budget';break
        result=obs(i,paid,cap)
        if result is None:
            paid=cap;partial=i;reason='budget';break
        dt,state=result
        paid+=dt
        at=paid;ns=0
        if j+1<len(order) and paid<cap:
            start=tick()
            stop=state=='passed'
            ns=tick()-start
            paid=min(cap,paid+ns/1e9)
            if paid>=cap:reason='budget'
            elif stop:reason='pass'
        done.append([i,at,ns])
        if reason!='exhausted':break
    return dict(completed=done,spent=paid,reason=reason,interrupted=partial)
def upper(ka,u,kb,v):
    if kb and not ka and not u:return -1
    return int(not kb and bool(ka or u-v))
def bounds(ka,u,kb,v):
    return [-upper(kb,v,ka,u),upper(ka,u,kb,v)]
def sanity():
    p,pre,post=freeze(False)
    rules={'Gson':{'max_total':14}}
    order=list(reversed(range(24)))
    assert prefix(order,'matched','Gson',rules)['order']==order[:15]
    assert prefix(order,'fixed20','Gson',rules)['order']==order[:20]
    assert prefix([],'matched','Gson',rules)['order']==[]
    a=dict(order=[2,0,1],prep=0)
    seq=[[1,'tests_failed'],[1,'passed'],[1,'test_timeout']]
    r=trial(a,180,observe(seq))
    assert [x[0] for x in r['completed']]==[2,0,1] and r['reason']=='exhausted'
    seq[0][1]='passed'
    assert trial(a,180,observe(seq))['reason']=='pass'
    assert trial(dict(order=[],prep=0),180,observe([]))['completed']==[]
    edge=dict(order=[0,1],prep=179.8)
    assert trial(edge,180,observe([[.2,'passed']]))['completed']==[[0,180,0]]
    assert trial(edge,180,observe([[.2001]]))['interrupted']==0
    assert trial(dict(order=[0],prep=181),180,observe([]))['reason']=='budget'
    sets=[{i for i in range(3) if mask>>i&1} for mask in range(8)]
    for ka,kb,u,v in itertools.product([False,True],[False,True],sets,sets):
        z=[int(ka or bool(u&w))-int(kb or bool(v&w)) for w in sets]
        assert bounds(ka,u,kb,v)==[min(z),max(z)]
    print('M0 OK 256 shared-truth cases, static prefixes, deadlines',len(pre),len(post),[len(z) for z in p.values()],stamp())
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp()
    plans,pre,post=freeze(True)
    save('lock',dict(run_id=RUN,phase='development',start=start,before=pre,after=post,
        files={k:sha(D/k) for k in ['PLAN.md','prefix.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 locked 280 static prefixes',stamp(),flush=True)
    evaluated=stamp()
    for g in G:
        bugs=read(D/(g+'_plans.json'))
        ev=take('e1/'+g+'_events.json',post)
        assert ev.keys()==bugs.keys()
        for b,x in bugs.items():
            assert x['n']==len(ev[b]) and all(math.isfinite(dt) and dt>=0 and s in STATES for dt,s,label in ev[b])
        for c in CAPS:
            limit=math.inf if c=='full' else int(c)
            r={m:{} for m in M}
            for j,(b,x) in enumerate(bugs.items()):
                k=(j+G.index(g)+CAPS.index(c))%2
                obs=observe(ev[b])
                for m in M[k:]+M[:k]:r[m][b]=trial(x['arms'][m],limit,obs)
            save(g+'_'+c,r)
            print('M2',g,c,len(M)*len(bugs),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
