"""E15. A paid transition from light ranking to the frozen screened subsequence."""
import hashlib,itertools,json,math,os,platform,sys
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_f221bace'
PIN={
  "e15/PLAN.md": "be4145d54fa916ff9fa56a118236e45b59202c92371f3b0c56ad7b02d7705bac",
  "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
  "e10/run.json": "4f1abb1b710de87ab251c98da95be5421f8fe2d2d46b2c0d2960c56f75257137",
  "e10/sealed.json": "bf4b50dd1aed8b2ed41eaec0908adc1b3e894f1ee9ae8df837ed02a932899109",
  "e10/lock.json": "96ae667e3fee9a325672251dc46f83f447ebdb33906cd28cdb3b0eea988fb2ad",
  "e13/run.json": "bd23590d05d210cfc9dc145a912ef94e27fd0298c972ea6c23c746f64f19b7d5",
  "e13/sealed.json": "b0c99f3ddc39fc1e9822028c3ff8199011fa08bf0cb312e1ef39a9ce0ae52fb5",
  "e13/lock.json": "3599bb0f51b3837515116757be56be7287d529c0633fd71ce2cb13a728c7e1d3",
  "e14/run.json": "af9b4a210ec18829f63111ed6e0b5f33137127281f69506d825a1bcca62200e7",
  "e14/sealed.json": "2fa5400c043f62925d72fd0e151cfe2bdf926cad21e2a6be9d51cb922ac3a939",
  "e14/lock.json": "9261b7ef2a77ad355efb99eeb1eb310059f1194c0bc7305d1c311667a7a5c666"
}
G=('qwen','deepseek')
CAPS=('180','600')
M=('late_win','late_lex','now_win','cheap')
REF=('light','generation','fixed20')
LATE={'late_win':'s_win','late_lex':'s_lex'}
P=('Codec','Csv','Gson','JacksonCore')
STATES=('compile_failed','tests_failed','passed','test_timeout')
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


def prepare(x):
    ids=x['order']
    start=tick()
    front=ids[:20]
    ns=tick()-start
    return dict(full=ids,order=front,base=x['prep'],prefix_ns=ns,sort_ns=0,
                prep=x['prep']+ns/1e9,calls=0)

def freeze():
    assert sha(D/'PLAN.md')==PIN['e15/PLAN.md']
    before={k:v for k,v in PIN.items() if not k.startswith('e15/')}
    assert len(take('e1/lock.json',before)['blocks'])==24
    sources={};after={};plans={}
    for key in ['e10','e13','e14']:
        path=key+'/'
        run=take(path+'run.json',before);lock=take(path+'lock.json',before)
        seal=take(path+'sealed.json',before)
        assert run['run_id']==lock['run_id'] and run['phase']=='development'
        assert run['artifacts']['sealed.json']==before[path+'sealed.json']
        assert seal['files']['lock.json']==before[path+'lock.json']
        assert lock['before']['e1/lock.json']==before['e1/lock.json']
        sources[key]={}
        for g in G:
            k=g+'_plans.json';before[path+k]=seal['files'][k]
            assert before[path+k]==run['artifacts'][k]
            sources[key][g]=take(path+k,before)
            event='e1/'+g+'_events.json'
            assert after.setdefault(event,lock['after'][event])==lock['after'][event]
            for c in CAPS:
                k=g+'_'+c+'.json'
                if key!='e10':after[path+k]=run['artifacts'][k]
                if key=='e14':assert after['e13/'+k]==lock['after']['e13/'+k]
    for g in G:
        db,lex,base=[sources[k][g] for k in ('e10','e13','e14')]
        assert db.keys()==lex.keys()==base.keys() and len(db)==70 and set(map(project,db))==set(P)
        assert sum(x['n'] for x in db.values())==dict(qwen=1509,deepseek=1264)[g]
        plans[g]={}
        for j,(b,v) in enumerate(db.items()):
            n=v['n'];a=v['arms'];r=base[b]['arms'];light=a['light']['order']
            assert n==lex[b]['n']==base[b]['n'] and sorted(light)==list(range(n))
            assert all(a[m]==lex[b]['arms'][m] for m in ('s_win','s_lex','light'))
            for m in ('light','s_win','s_lex','cheap'):
                assert a[m]['order']==[i for i in light if i in a[m]['order']]
                assert 0<=a[m]['prep']<180
            assert r['light']['full']==light and r['light']['base']==a['light']['prep']
            assert r['fixed20']['full']==a['s_lex']['order'] and r['fixed20']['base']==a['s_lex']['prep']
            assert r['fixed20']['order']==lex[b]['arms']['fixed20']['order']
            assert sorted(r['generation']['full'])==list(range(n))
            arms={m:r[m] for m in REF}
            for z in arms.values():
                assert z['order']==z['full'][:20] and z['prep']==z['base']+(z['sort_ns']+z['prefix_ns'])/1e9
            offset=(G.index(g)+j)%len(M)
            for m in M[offset:]+M[:offset]:
                arms[m]=prepare(a['light' if m in LATE else 's_win' if m=='now_win' else 'cheap'])
            plans[g][b]=dict(n=n,arms=arms,screen={k:a[k] for k in LATE.values()})
    assert plans['qwen'].keys()==plans['deepseek'].keys()
    return plans,before,after

def observe(events):
    def obs(i,paid,cap):
        dt=events[i][0]
        if paid+dt>cap:return None
        return dt,events[i][1]
    return obs

def service(x,m):
    if m not in LATE:return None
    # No access to the target order until the requested operation has been paid.
    def pay(remaining):
        item=x['screen'][LATE[m]]
        cost=item['prep']
        if cost>=remaining:return remaining,None
        return cost,item['order']
    return pay

def trial(a,cap,obs,pay):
    order=a['order'];paid=min(cap,a['prep']);done=[];partial=None;reason='exhausted'
    trigger=None;screen_paid=0.;switch_ns=0;tail=None
    while len(done)<len(order):
        if paid>=cap:
            reason='budget';break
        i=order[len(done)]
        result=obs(i,paid,cap)
        if result is None:
            paid=cap;partial=i;reason='budget';break
        dt,state=result
        paid+=dt;at=paid
        j=len(done)+1
        if j==len(order) or paid>=cap:
            done.append([i,at,0])
            if j<len(order):reason='budget'
            break
        start=tick()
        stop=state=='passed'
        activate=pay is not None and trigger is None and state=='compile_failed'
        ns=tick()-start
        done.append([i,at,ns])
        paid=min(cap,paid+ns/1e9)
        if paid>=cap:
            reason='budget';break
        if stop:
            reason='pass';break
        if activate:
            trigger=[i,j,at,paid]
            screen_paid,target=pay(cap-paid)
            paid=min(cap,paid+screen_paid)
            if target is None or paid>=cap:
                paid=cap;reason='budget';break
            start=tick()
            prior=order[:j]
            seen=set(prior)
            tail=[z for z in target if z not in seen][:20-j]
            order=prior+tail
            switch_ns=tick()-start
            paid=min(cap,paid+switch_ns/1e9)
            if paid>=cap and tail:
                reason='budget';break
    return dict(completed=done,spent=paid,reason=reason,interrupted=partial,
        trigger=trigger,screen_paid=screen_paid,switch_ns=switch_ns,tail=tail)
def upper(ka,u,kb,v):
    if kb and not ka and not u:return -1
    return int(not kb and bool(ka or u-v))
def bounds(ka,u,kb,v):
    return [-upper(kb,v,ka,u),upper(ka,u,kb,v)]

def sanity():
    assert sha(D/'PLAN.md')==PIN['e15/PLAN.md']
    a=prepare(dict(order=list(range(24)),prep=0))
    assert a['order']==list(range(20))
    a['prep']=0
    def forbid(*a):raise AssertionError('unexpected call')
    ev=[[1,'tests_failed'],[1,'test_timeout'],[1,'compile_failed'],[1,'tests_failed'],[1,'passed']]
    assert trial(a,2,observe(ev),forbid)['spent']==2
    assert trial(a,180,observe([[1,'passed']]),forbid)['reason']=='pass'
    assert trial(dict(order=[],prep=1),180,forbid,forbid)['spent']==1
    assert trial(a,180,observe([[181]]),forbid)['interrupted']==0
    assert trial(a,180,observe([[180,'compile_failed']]),forbid)['completed']==[[0,180,0]]
    r=trial(a,180,observe(ev),lambda t:(3,[0,1,4,5]))
    assert r['trigger'][:2]==[2,3] and r['tail']==[4,5] and [v[0] for v in r['completed']]==[0,1,2,4]
    r=trial(a,4,observe(ev),lambda t:(t,None))
    assert r['spent']==4 and len(r['completed'])==3 and r['tail'] is None
    r=trial(a,180,observe(ev),lambda t:(2,[2]))
    assert r['tail']==[] and r['screen_paid']==2 and r['reason']=='exhausted'
    seq=[[1,'compile_failed']]*26
    r=trial(a,180,observe(seq),lambda t:(1,list(range(2,26))))
    assert len(r['completed'])==20 and r['completed'][-1][0]==20 and r['trigger'][1]==1
    assert trial(a,180,observe([[1,'tests_failed']]*19+seq),forbid)['trigger'] is None
    sets=[{i for i in range(3) if mask>>i&1} for mask in range(8)]
    for ka,kb,u,v in itertools.product([False,True],[False,True],sets,sets):
        z=[int(ka or bool(u&w))-int(kb or bool(v&w)) for w in sets]
        assert bounds(ka,u,kb,v)==[min(z),max(z)]
    print('M0 OK cap, hidden screen, paid empty suffix, exact deadline, timeouts, 256 truth cases',stamp())
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp()
    plans,pre,post=freeze()
    save('lock',dict(run_id=RUN,phase='development',start=start,before=pre,after=post,
        files={k:sha(D/k) for k in ['PLAN.md','prefix.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 locked 560 initial prefixes and 280 screened orders',stamp(),flush=True)
    evaluated=stamp()
    for g in G:
        bugs=read(D/(g+'_plans.json'))
        ev=take('e1/'+g+'_events.json',post)
        assert ev.keys()==bugs.keys()
        for b,x in bugs.items():
            assert x['n']==len(ev[b]) and all(math.isfinite(dt) and dt>=0 and s in STATES for dt,s,label in ev[b])
        for c in CAPS:
            limit=int(c)
            r={m:{} for m in M}
            for j,(b,x) in enumerate(bugs.items()):
                k=(j+G.index(g)+CAPS.index(c))%len(M)
                obs=observe(ev[b])
                for m in M[k:]+M[:k]:r[m][b]=trial(x['arms'][m],limit,obs,service(x,m))
            save(g+'_'+c,r)
            print('M2',g,c,len(M)*len(bugs),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
