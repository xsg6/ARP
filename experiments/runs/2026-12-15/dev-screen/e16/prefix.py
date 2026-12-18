"""E16. One CPU server, project batches and fixed dispatch costs. Only development archives."""
import base64,hashlib,json,lzma,os,platform,sys
from collections import deque
from pathlib import Path
from time import perf_counter_ns as tick
from datetime import datetime,timezone
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_c9ae1a2b'
PIN={
  "e16/PLAN.md": "cc2f189e69616ab83bceb65ff0107741a57ceef17cb13592e1aee03e5dfab193",
  "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
  "e15/run.json": "2f144864c59414926848800bad155262015b265f6429ce60fed523dc5a6de7d9",
  "e15/lock.json": "54b349ea000a997ff55d65f3ab139e77e238c87f7326acedb706272ace47d3ff",
  "e15/sealed.json": "eb2ddd0398a9f3bda9abf8cd2f6897c8d5172d338e9aca6809bcdae6c69820af"
}
G=('qwen','deepseek')
BLOCKS={'Codec':18,'Csv':15,'Gson':15,'JacksonCore':22}
SOURCE={'win':'now_win','lex':'fixed20','light':'light','gen':'generation','cheap':'cheap'}
METHODS=tuple(m+'.'+k for m in 'RFS' for k in SOURCE)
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



def raw(v):return json.dumps(v,separators=(',',':'),allow_nan=False).encode()
def pack(v):
    b=raw(v)
    return dict(format='json-xz-base64',digest=hashlib.sha256(b).hexdigest(),
                data=base64.b64encode(lzma.compress(b,preset=2)).decode())
def unpack(v):
    b=lzma.decompress(base64.b64decode(v['data']))
    assert hashlib.sha256(b).hexdigest()==v['digest']
    return json.loads(b)
def rotate(batch):return [batch[i:]+batch[:i] for i in range(len(batch))]
def initialize(mode,start,sizes):
    return deque(sorted(start,key=sizes.__getitem__) if mode=='S' else start)
def dequeue(q):return q.popleft()
def enqueue(q,b,mode):
    if mode=='R':q.append(b)
    else:q.appendleft(b)
def transition(prev,b):
    return b,int(prev is not None and prev!=b)
def calibrate():
    # Synthetic data only. The measured loop includes Python call and loop overhead.
    out={}
    for n in range(min(BLOCKS.values())-1,max(BLOCKS.values())+1):
        names=['task'+str(i) for i in range(n)]
        sizes={b:(7*i+3)%n for i,b in enumerate(names)}
        unit={};reps=4096
        for mode in 'RFS':
            t=tick()
            for _ in range(reps):initialize(mode,names,sizes)
            unit['init'+mode]=tick()-t
            q=deque(names)
            t=tick()
            for _ in range(reps):
                b=dequeue(q);enqueue(q,b,mode)
            unit['next'+mode]=tick()-t
        q=deque(names*reps)
        t=tick()
        for _ in range(reps):dequeue(q)
        unit['pop']=tick()-t
        for k,prev in [('switch',names[1]),('same',names[0])]:
            t=tick()
            for _ in range(reps):transition(prev,names[0])
            unit[k]=tick()-t
        costs={k:max(1,round(z/reps)) for k,z in unit.items()}
        for mode in 'RFS':costs['put'+mode]=max(1,round((unit['next'+mode]-unit['pop'])/reps))
        out[str(n)]=dict(reps=reps,elapsed=unit,ns=costs)
    return out
def freeze():
    assert sha(D/'PLAN.md')==PIN['e16/PLAN.md']
    before={k:h for k,h in PIN.items() if not k.startswith('e16/')}
    run=take('e15/run.json',before);seal=take('e15/sealed.json',before);lock=take('e15/lock.json',before)
    assert run['run_id']==lock['run_id'] and run['phase']=='development'
    assert run['artifacts']['sealed.json']==before['e15/sealed.json']
    assert seal['files']['lock.json']==before['e15/lock.json']
    assert lock['before']['e1/lock.json']==before['e1/lock.json']
    assert len(take('e1/lock.json',before)['blocks'])==24
    after={};plans={}
    for g in G:
        k=g+'_plans.json';before['e15/'+k]=seal['files'][k]
        assert run['artifacts'][k]==seal['files'][k]
        db=take('e15/'+k,before)
        assert len(db)==70 and sum(v['n'] for v in db.values())==dict(qwen=1509,deepseek=1264)[g]
        for k in ('e1/'+g+'_events.json','e13/'+g+'_600.json','e14/'+g+'_600.json'):after[k]=lock['after'][k]
        k=g+'_600.json';after['e15/'+k]=run['artifacts'][k]
        plans[g]={}
        for b,v in db.items():
            a=v['arms'];n=v['n']
            d=plans[g][b]=dict(n=n)
            assert sorted(a['light']['full'])==sorted(a['generation']['full'])==list(range(n))
            for name,src in SOURCE.items():
                x=a[src]
                assert x['order']==x['full'][:20] and 0<=x['prep']<180
                if name!='gen':assert [i for i in a['light']['full'] if i in x['full']]==x['full']
                assert x['prep']==x['base']+(x['prefix_ns']+x['sort_ns'])/NS
                d[name]=dict(ids=x['order'],prep=round(x['prep']*NS))
    assert list(plans['qwen'])==list(plans['deepseek'])
    starts={}
    for p,size in BLOCKS.items():
        bugs=[b for b in plans['qwen'] if project(b)==p]
        assert len(bugs)==size
        starts[p]={drop:rotate([b for b in bugs if b!=drop]) for drop in ['all']+bugs}
    return dict(sources=plans,starts=starts,arms=METHODS),before,after

def history(g,plans,post):
    # Offline integrity checking. Scheduling receives no labels.
    ev=take('e1/'+g+'_events.json',post)
    old={k:take(k+'/'+g+'_600.json',post) for k in ['e13','e14','e15']}
    hist={}
    for name,src in SOURCE.items():
        key='e13' if name=='lex' else 'e14' if name in ('light','gen') else 'e15'
        recorded=old[key][src];hist[name]={}
        for b,v in plans.items():
            r=recorded[b];ids=v[name]['ids'];rows=ev[b];actions=[]
            assert len(rows)==v['n'] and r['interrupted'] is None and r['spent']<600
            t=v[name]['prep']/NS
            for j,(i,at,fee) in enumerate(r['completed']):
                assert ids[j]==i and fee>=0 and (not actions or not actions[-1][1])
                dt,kind,_=rows[i]
                assert dt>=0 and abs(t+dt-at)<1e-7
                t=at+fee/NS
                actions.append((round(dt*NS),kind=='passed',fee))
            assert abs(t-r['spent'])<1e-7 and (len(actions)==len(ids) or actions[-1][1])
            hist[name][b]=actions
    return ev,hist

def simulate(method,start,sizes,plan,events,ns,cap):
    mode,name=method.split('.')
    q=initialize(mode,start,sizes)
    spent=ctl=ns['init'+mode];sw=0;prev=None;partial=None
    # first dispatch, preparation, candidate service, stop fee, completed, hit time, hit id, switches before hit
    rows={b:[-1,0,0,0,0,-1,-1,0] for b in start}
    while q and spent<cap:
        b=dequeue(q)
        prev,moved=transition(prev,b)
        cost=min(cap-spent,ns['pop']+ns['switch' if moved else 'same'])
        spent+=cost;ctl+=cost
        if spent>=cap:
            partial=['dispatch',b];break
        sw+=moved
        x=rows[b]
        if x[0]<0:
            x[0]=spent
            charge=plan[b][name]['prep']
            x[1]=min(cap-spent,charge);spent+=x[1]
            if x[1]<charge:
                partial=['prepare',b];break
            if spent>=cap:break
        ids=plan[b][name]['ids']
        if not ids:continue
        i=ids[x[4]]
        event=events[b][x[4]]
        dt=event[0]
        if dt>cap-spent:
            x[2]+=cap-spent;partial=['validate',b,i,cap-spent];spent=cap;break
        x[2]+=dt;spent+=dt;x[4]+=1
        passed=event[1]
        if passed:x[5:]=[spent,i,sw]
        fee=min(cap-spent,event[2]);spent+=fee;x[3]+=fee
        if fee<event[2]:partial=['judge',b];break
        if not passed and x[4]<len(ids) and spent<cap:
            cost=min(cap-spent,ns['put'+mode]);spent+=cost;ctl+=cost
            if cost<ns['put'+mode]:partial=['enqueue',b];break
            enqueue(q,b,mode)
    return [spent,ctl,sw,partial,list(rows.values())]
def digest(runs):return hashlib.sha256(raw(runs)).hexdigest()
def compressed_drop(starts,runs):
    # Per-defect pass identity and frequency across rotations, plus an exact trace fingerprint.
    hits={b:[] for b in starts[0]}
    for start,r in zip(starts,runs):
        for b,x in zip(start,r[4]):
            if x[6]>=0:hits[b].append((x[6],x[5]))
    out={}
    for b,seen in hits.items():
        if seen:
            assert len({i for i,_ in seen})==1
            out[b]=[seen[0][0],len(seen),sum(t for _,t in seen)]
    return [digest(runs),out]
def process(g,cap,db,groups,hist,meter):
    sizes={b:v['n'] for b,v in db.items()};out={}
    for p,family in groups.items():
        out[p]={}
        for drop,starts in family.items():
            ns=meter[str(len(starts))]['ns']
            records={}
            for method in METHODS:
                events=hist[method.split('.')[1]]
                runs=[simulate(method,s,sizes,db,events,ns,cap*NS) for s in starts]
                records[method]=runs if drop=='all' else compressed_drop(starts,runs)
            out[p][drop]=records
    return out
def sanity():
    assert sha(D/'PLAN.md')==PIN['e16/PLAN.md']
    sizes={'a':3,'b':1,'c':1}
    p={b:{'win':dict(ids=list(range(n)),prep=2)} for b,n in sizes.items()}
    fees={k:1 for k in ['initR','initS','initF','pop','putR','putS','putF','same','switch']}
    ev={'a':[(4,False,1),(4,True,1)],'b':[(4,True,0)],'c':[(4,False,0)]}
    def go(m,n):return simulate(m+'.win',list(sizes),sizes,p,ev,fees,n)
    assert go('F',30)[4][0][5]==17
    assert go('R',19)[4][1][5]==19 and go('R',18)[3]==['validate','b',0,3]
    assert go('S',9)[4][1][5]==9 and go('S',4)[3]==['prepare','b']
    assert go('R',200)[2]==3 and go('F',200)[2]==2
    assert rotate(['a','b'])==[['a','b'],['b','a']]
    p['a']['win']['ids']=[]
    assert go('F',200)[4][0][1:5]==[2,0,0,0]
    print('M0 OK rotation, no future state, stable sizes, switches, empty, exact cap and interruption',stamp())
def run():
    assert os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=10 and not list(D.glob('*.json'))
    start=stamp();plans,pre,post=freeze()
    save('plans',plans);save('meter',calibrate())
    save('lock',dict(start=start,run_id=RUN,phase='development',before=pre,after=post,
        scripts={p.name:sha(p) for p in sorted(D.glob('*.py'))}))
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 starts and costs sealed',stamp(),flush=True)
    evaluated=stamp();meter=read(D/'meter.json')
    for g in G:
        db=plans['sources'][g];_,hist=history(g,db,post)
        for cap in CAPS:
            save(g+'_'+str(cap),pack(process(g,cap,db,plans['starts'],hist,meter)))
            print('M2',g,cap,stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
