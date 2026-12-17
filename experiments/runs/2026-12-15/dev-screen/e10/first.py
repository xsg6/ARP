"""E10. No model, project checkout, compiler or access to validation outside the frozen dev pool."""
from pathlib import Path
from time import perf_counter_ns as tick
from datetime import datetime,timezone
import hashlib,math,json,os,sys,platform,itertools
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_acf43bf6'
PIN={
  "e10/PLAN.md": "2000e46df5635497ada6e9608390a8c1634c70117adc5be302a9dc8e96e6dcca",
  "e9/run.json": "a52c9476621ab5711319403cbaab1e7434883e0bd7a22ce6cec46875fddebe58",
  "e9/lock.json": "ba9cfb4f5fd6cd7e72a35dd2793b9e2d1d57da3e564b9f5237f25e969a413b51",
  "e9/sealed.json": "4bc5a6fcdc4156811abd4a5b6c4305e3589953b2e5ead0cba267c2e7cb6386ff"
}
G=('qwen','deepseek')
CAPS=('180','600','full')
M=('light','cheap','all','s_light32','s_lex','s_win')
DYN=('lex','win','light32','multi')
P=('Codec','Csv','Gson','JacksonCore')
L=('ok','configuration','none')
def stamp():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def take(k,hashes):
    raw=(ROOT/k).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==hashes[k],k
    return json.loads(raw)
def save(k,v):
    with (D/(k+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(v,allow_nan=False,separators=(',',':'))+'\n')
def project(b):return b.split('-')[0]
def inputs():
    assert sha(D/'PLAN.md')==PIN['e10/PLAN.md']
    last=take('e9/run.json',PIN)
    pre=take('e9/lock.json',PIN)
    seal=take('e9/sealed.json',PIN)
    assert last['phase']=='development' and last['run_id']==pre['run_id']
    assert seal['sealed']<=last['evaluated'] and last['artifacts']['sealed.json']==PIN['e9/sealed.json']
    assert all(last['artifacts'][k]==h for k,h in seal['files'].items())
    before={k:v for k,v in PIN.items() if not k.startswith('e10/')}
    before.update({k:v for k,v in pre['before'].items() if k.endswith('.json')})
    before.update({'e9/'+g+'_plans.json':seal['files'][g+'_plans.json'] for g in G})
    x={k:take(k,before) for k in before}
    assert len(x['e1/lock.json']['blocks'])==24
    assert x['e1/lock.json']['input_hash']==x['d10/lock.json']['input_hash']
    after=pre['after'].copy()
    after.update({k:v for k,v in x['e8/lock.json']['after'].items() if k.startswith('e5/')})
    for g in G:
        for c in CAPS:
            k=g+'_'+c+'.json'
            after['e9/'+k]=last['artifacts'][k]
    assert len(after)==26
    return x,before,after
def freeze(g,x):
    original=x['e1/'+g+'_frozen.json']
    low=x['e2/'+g+'_plans.json']
    early=x['e5/'+g+'_plans.json']
    front=x['e7/plans.json']
    allp=x['e8/'+g+'_plans.json']
    static=x['e9/'+g+'_plans.json']
    assert original.keys()==early.keys()==front.keys()==allp.keys()==static.keys()
    assert len(front)==70 and set(map(project,front))==set(P)
    plans={}
    for b,p in allp.items():
        light=original[b]['light']
        q=low[project(b)]['choices'][b]['cheap']
        f=front[b]['data'][g]['arms']['all']
        e=early[b]
        assert light['score']==x['d10/'+g+'_scores.json'][b]['light']
        assert e['order']==light['order']==sorted(range(p['n']),key=lambda i:(-light['score'][i],i))
        assert q['keep']==f['check']==e['keep']==[i for i in e['order'] if i not in p['static']]
        assert p['order']==f['order']==[i for i in q['keep'] if i not in p['syntax']]
        assert p['layer']==f['condition'] and p['layer'] in L
        assert (p['layer']=='none')==(not e['keep'])
        arms={}
        for m in ('light','cheap'):
            a=e['arms'][m]
            fee=light['prep'] if m=='light' else q['prep']+q['extra_ns']/1e9
            assert fee==a['prep'] and a['ns']==0
            arms[m]=dict(order=e['order'] if m=='light' else e['keep'],prep=fee)
        restore=front[b]['checkout_ns']+front[b]['cleanup_ns'] if q['keep'] else 0
        assert p['all_prep']==arms['cheap']['prep']+(f['ns']+restore)/1e9
        arms['all']=dict(order=p['order'],prep=p['all_prep'])
        for m in M[3:]:
            key=m[2:]
            a=static[b][key];u=p['arms'][key];groups=u['groups']
            assert a['prep']==u['prep']+a['extra_ns']/1e9 and u['prep']==p['all_prep']+u['group_ns']/1e9
            first={}
            for i in p['order']:first.setdefault(groups[i],i)
            assert a['keep']==list(first.values())
            assert a['omit']==[[i,first[groups[i]]] for i in p['order'] if i not in a['keep']]
            arms[m]=dict(order=a['keep'],prep=a['prep'])
        assert all(a['prep']>=0 and len(a['order'])==len(set(a['order'])) for a in arms.values())
        plans[b]=dict(n=p['n'],layer=p['layer'],arms=arms)
    assert sum(t['n'] for t in plans.values())==dict(qwen=1509,deepseek=1264)[g]
    assert sum(len(t['arms']['all']['order']) for t in plans.values())==dict(qwen=840,deepseek=545)[g]
    return plans
def trial(a,limit,observe):
    order=a['order'];paid=min(a['prep'],limit);completed=[];partial=None;reason='exhausted'
    for j,i in enumerate(order):
        if paid>=limit:
            reason='budget'
            break
        event=observe(i,paid,limit)
        if event is None:
            reason='budget';paid=limit;partial=i
            break
        dt,status=event
        paid+=dt
        t=paid;ns=0
        if j+1<len(order) and paid<limit:
            start=tick()
            stop=status=='passed'
            ns=tick()-start
            paid=min(limit,paid+ns/1e9)
            if paid>=limit:reason='budget'
            elif stop:reason='pass'
        completed.append([i,t,ns])
        if reason!='exhausted':break
    return dict(completed=completed,spent=paid,reason=reason,interrupted=partial)
def observe(events):
    def deliver(i,paid,limit):
        dt=events[i][0]
        if paid+dt>limit:return None
        return dt,events[i][1]
    return deliver
def upper(ka,u,kb,v):
    if kb and not ka and not u:return -1
    return int(not kb and bool(ka or u-v))
def bounds(ka,u,kb,v):
    return [-upper(kb,v,ka,u),upper(ka,u,kb,v)]
def sanity():
    ev=[[1,'test_timeout'],[1,'tests_failed'],[1,'compile_failed'],[1,'passed'],[1,'passed']]
    a=dict(order=list(range(5)),prep=0)
    called=[]
    def obs(i,paid,limit):
        called.append(i)
        return ev[i]
    r=trial(a,180,obs)
    assert called==[0,1,2,3] and r['reason']=='pass'
    a['prep']=179.8
    t=trial(a,180,observe([[.2,'passed']]))
    assert t['completed']==[[0,180,0]] and t['reason']=='budget' and t['interrupted'] is None
    assert trial(a,180,observe([[.2001]]))['interrupted']==0
    assert trial(dict(order=[],prep=1),180,obs)['reason']=='exhausted'
    assert trial(dict(order=[0],prep=181),180,obs)['reason']=='budget'
    sets=[{i for i in range(3) if mask>>i&1} for mask in range(8)]
    for ka,kb,u,v in itertools.product([False,True],[False,True],sets,sets):
        diffs=[int(ka or bool(u&w))-int(kb or bool(v&w)) for w in sets]
        assert bounds(ka,u,kb,v)==[min(diffs),max(diffs)]
    x,pre,post=inputs()
    print('M0 OK, 256 shared-truth checks',len(pre),len(post),[len(freeze(g,x)) for g in G],stamp())
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp()
    x,pre,post=inputs()
    save('lock',dict(run_id=RUN,phase='development',start=start,before=pre,after=post,
        files={k:sha(D/k) for k in ['PLAN.md','first.py','report.py','verify.py']}))
    for g in G:save(g+'_plans',freeze(g,x))
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 sealed',stamp(),flush=True)
    evaluated=stamp()
    for g in G:
        plans=read(D/(g+'_plans.json'))
        ev=take('e1/'+g+'_events.json',post)
        assert plans.keys()==ev.keys()
        for b,p in plans.items():
            assert len(ev[b])==p['n']
            assert all(math.isfinite(t) and t>=0 and state in ['passed','compile_failed','tests_failed','test_timeout']
                       for t,state,label in ev[b])
        for c in CAPS:
            limit=math.inf if c=='full' else int(c)
            rows={m:{} for m in M}
            for j,(b,p) in enumerate(plans.items()):
                k=(j+G.index(g)+CAPS.index(c))%len(M)
                deliver=observe(ev[b])
                for m in M[k:]+M[:k]:
                    rows[m][b]=trial(p['arms'][m],limit,deliver)
            save(g+'_'+c,rows)
            print('M2',g,c,len(M)*len(plans),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
