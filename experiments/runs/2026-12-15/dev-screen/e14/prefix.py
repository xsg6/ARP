"""E14. Offline development-only replay. Freeze inputs before any event access."""
import hashlib,itertools,json,math,os,platform,sys
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_670b2307'
PIN={
  "e14/PLAN.md": "ee9c0508481ffaeaa5f834e5445f5513e6bb180fca67956d974f96abeb6063e8",
  "e13/run.json": "bd23590d05d210cfc9dc145a912ef94e27fd0298c972ea6c23c746f64f19b7d5",
  "e13/lock.json": "3599bb0f51b3837515116757be56be7287d529c0633fd71ce2cb13a728c7e1d3",
  "e13/sealed.json": "b0c99f3ddc39fc1e9822028c3ff8199011fa08bf0cb312e1ef39a9ce0ae52fb5",
  "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
  "d10/lock.json": "1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1"
}
G=('qwen','deepseek')
CAPS=('180','600')
M=('multi','light','generation','single','mean')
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

def prepare(m,f,s):
    ns=0
    if m=='generation':
        v=s['generation']
        t=tick()
        ids=sorted(range(len(v)),key=lambda i:(-v[i],i))
        ns=tick()-t
        resident=0.;calls=0
    else:
        ids=f[m]['order'];resident=f[m]['prep'];calls=f[m]['calls']
    t=tick()
    front=ids[:20]
    cut=tick()-t
    return dict(full=ids,order=front,base=resident,calls=calls,sort_ns=ns,
                prefix_ns=cut,prep=resident+(ns+cut)/1e9)

def freeze():
    assert sha(D/'PLAN.md')==PIN['e14/PLAN.md']
    pre={k:v for k,v in PIN.items() if not k.startswith('e14/')}
    old=take('e13/run.json',pre);lock=take('e13/lock.json',pre)
    seal=take('e13/sealed.json',pre)
    assert lock['run_id']==old['run_id'] and old['phase']=='development'
    assert old['artifacts']['sealed.json']==pre['e13/sealed.json']
    assert seal['files']['lock.json']==pre['e13/lock.json']
    e=take('e1/lock.json',pre);d=take('d10/lock.json',pre)
    assert len(e['blocks'])==24 and e['input_hash']==d['input_hash']
    assert pre['e1/lock.json']==lock['before']['e1/lock.json']
    plans={};after={}
    for g in G:
        k='e1/'+g+'_frozen.json';pre[k]=e['frozen'][g];f=take(k,pre)
        k='d10/'+g+'_scores.json';pre[k]=d['scores'][g];scores=take(k,pre)
        k=g+'_plans.json';pre['e13/'+k]=seal['files'][k];p=take('e13/'+k,pre)
        assert pre['e13/'+k]==old['artifacts'][k]
        assert len(f)==70 and f.keys()==scores.keys()==p.keys() and set(map(project,f))==set(P)
        assert sum(x['n'] for x in p.values())==dict(qwen=1509,deepseek=1264)[g]
        k='e1/'+g+'_events.json';after[k]=lock['after'][k]
        for c in CAPS:
            k=g+'_'+c+'.json';after['e13/'+k]=old['artifacts'][k]
        plans[g]={}
        for j,(b,v) in enumerate(f.items()):
            n=p[b]['n'];ref=p[b]['arms'];s=scores[b]
            assert v['light']['score']==s['light'] and len(s['generation'])==n
            assert all(math.isfinite(y) for y in s['generation'])
            for m in M:
                if m=='generation':continue
                a=v[m];values=a['score']
                assert len(values)==n and all(math.isfinite(y) for y in values)
                assert a['order']==sorted(range(n),key=lambda i:(-values[i],i))
                assert math.isfinite(a['prep']) and 0<=a['prep']<180
                assert a['calls']==(0 if m=='light' else n)
            l=v['light']['order'];lex=ref['s_lex'];fix=ref['fixed20']
            assert l==ref['light']['order'] and v['light']['prep']==ref['light']['prep']
            assert [i for i in l if i in lex['order']]==lex['order']
            assert fix['order']==lex['order'][:20] and fix['limit']==20
            assert fix['prep']==lex['prep']+fix['prefix_ns']/1e9
            offset=(G.index(g)+j)%len(M)
            arms={m:prepare(m,v,s) for m in M[offset:]+M[:offset]}
            arms['fixed20']=dict(full=lex['order'],order=fix['order'],calls=0,
                base=lex['prep'],prefix_ns=fix['prefix_ns'],sort_ns=0,prep=fix['prep'])
            assert all(a['prep']<180 for a in arms.values())
            plans[g][b]=dict(n=n,arms=arms)
    assert plans['qwen'].keys()==plans['deepseek'].keys()
    return plans,pre,after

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
    # Only synthetic cases. No opening of events or real prefix timing.
    assert sha(D/'PLAN.md')==PIN['e14/PLAN.md']
    s={'generation':[1,2,1,3]}
    assert prepare('generation',{},s)['order']==[3,1,0,2]
    a0=dict(order=list(range(23)),calls=0,prep=0)
    assert prepare('light',{'light':a0},{})['order']==list(range(20))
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
    print('M0 OK ties, cap, empty, deadline, timeout, 256 shared-truth cases',stamp())
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp()
    plans,pre,post=freeze()
    save('lock',dict(run_id=RUN,phase='development',start=start,before=pre,after=post,
        files={k:sha(D/k) for k in ['PLAN.md','prefix.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 locked 700 full-pool prefixes',stamp(),flush=True)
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
                for m in M[k:]+M[:k]:r[m][b]=trial(x['arms'][m],limit,obs)
            save(g+'_'+c,r)
            print('M2',g,c,len(M)*len(bugs),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
