"""E18. One deadline and one slot cap for two frozen candidate sources."""
import hashlib,json,math,os,platform,sys
from time import perf_counter_ns as tick
from datetime import datetime,timezone
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_ba424f0a'
PIN={
  "e18/PLAN.md": "a986a9b26c37c9e61facaaddbfc1c86c99897bb3e4ccba7897157fc1e08cac26",
  "e17/lock.json": "ba2817696c0ab81578e5d818996d72da700a7f2249c50188face383151968be3"
}
G=('qwen','deepseek')
BLOCKS={'Codec':18,'Csv':15,'Gson':15,'JacksonCore':22}
BASE=('q_only','d_only','alt_q','alt_d','generation','gen_head','light')
SEM=('single','mean','multi')
M=BASE+SEM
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





def passed(kind):return kind=='passed'
def timing():
    marks=['passed','tests_failed']*50000
    t=tick()
    for s in marks:passed(s)
    dt=tick()-t
    return dict(raw_ns=dt,n=len(marks),check_ns=max(1,round(dt/len(marks))))
def order(m,db):
    # A source is 0 (Qwen) or 1 (DeepSeek). The input includes no events.
    if m=='generation':
        keys=[(s,i) for s in (0,1) for i in db[s]['ids']]
        return sorted(keys,key=lambda k:(-db[k[0]]['generation'][k[1]],k[0],k[1]))[:20]
    idx=[0,0];out=[]
    use=(0,) if m=='q_only' else (1,) if m=='d_only' else (0,1)
    while len(out)<20:
        active=[s for s in use if idx[s]<len(db[s]['ids'])]
        if not active:break
        if len(active)==1:s=active[0]
        elif m in ('alt_q','alt_d'):s=(len(out)+int(m=='alt_d'))%2
        else:
            key='generation' if m=='gen_head' else m
            s=max(active,key=lambda j:db[j][key][db[j]['ids'][idx[j]]])
        out.append((s,db[s]['ids'][idx[s]]));idx[s]+=1
    return out
def prepare():
    prev=take('e17/lock.json',PIN)
    bef={p:h for p,h in prev['before'].items() if p.startswith(('e1/','d10/'))}
    aft={p:h for p,h in prev['after'].items() if p.startswith('e1/')}
    e=take('e1/lock.json',bef);d=take('d10/lock.json',bef)
    assert e['input_hash']==d['input_hash'] and len(e['blocks'])==24
    db={};total=[]
    for g in G:
        fn='e1/'+g+'_frozen.json';gn='d10/'+g+'_scores.json'
        assert bef[fn]==e['frozen'][g] and bef[gn]==d['scores'][g]
        a=take(fn,bef);b=take(gn,bef)
        assert set(a)==set(b) and len(a)==70
        total.append(sum(len(x['light']['order']) for x in a.values()))
        for bug,x in a.items():
            ids=x['light']['order'];n=len(ids)
            u=dict(ids=ids,generation=b[bug]['generation'],pay={})
            assert sorted(ids)==list(range(n)) and x['light']['score']==b[bug]['light']
            assert len(u['generation'])==n and all(map(math.isfinite,u['generation']))
            for m in ('light',)+SEM:
                v=x[m]['score'];assert len(v)==n and all(map(math.isfinite,v))
                assert x[m]['order']==sorted(ids,key=lambda i:(-v[i],i))
                u[m]=v;u['pay'][m]=round(x[m]['prep']*NS) if n else 0
                assert 0<=u['pay'][m]<180*NS
            db.setdefault(bug,[]).append(u)
    assert total==[1509,1264] and all(len(v)==2 for v in db.values())
    assert {k:sum(project(b)==k for b in db) for k in BLOCKS}==BLOCKS
    return db,bef,aft
def build(data):
    out={}
    for b,db in sorted(data.items()):
        rank=[{i:j for j,i in enumerate(x['ids'],1)} for x in db]
        row=out[b]=dict(n=list(map(len,rank)),arms={})
        for m in M:
            start=tick();q=order(m,db);cost=tick()-start
            assert len(q)==len(set(q))<=20 and cost>0
            paid=[0,0]
            for s in (0,1):
                if m not in ('generation',('d_only','q_only')[s]):
                    paid[s]=db[s]['pay'][m if m in SEM else 'light']
            row['arms'][m]=dict(order=[[s,i,rank[s][i]] for s,i in q],pay=paid,plan=cost)
    return out
def replay(v,ev,cap,fee):
    t=sum(v['pay'])+v['plan'];assert t<cap
    ts=[];cut=None;hit=None;fees=0;reason='limit' if len(v['order'])==20 else 'exhausted'
    switches=0;last=None;starts=[0,0]
    for j,(s,i,_) in enumerate(v['order'],1):
        if t>=cap:reason='deadline';break
        switches+=int(last is not None and last!=s);last=s;starts[s]+=1
        finish=t+round(ev[s][i][0]*NS)
        if finish>cap:
            t=cap;cut=[s,i];reason='cut';break
        ts.append(finish);due=min(fee,cap-finish);fees+=due;t=finish+due
        if passed(ev[s][i][1]):
            hit=[s,i,j,finish,ev[s][i][2]];reason='passed';break
    return dict(done_ns=ts,cut=cut,hit=hit,spent=t,check=fees,reason=reason,switch=switches,starts=starts)
def bounds(x,y):
    if x and y and x[:2]==y[:2]:
        assert x[-1]==y[-1];return [0,0]
    def val(h,a):return 0 if h is None else a if h[-1] is None else h[-1]
    return [val(x,0)-val(y,1),val(x,1)-val(y,0)]
def sanity():
    z={'ids':[]};u=dict(ids=[1,0],generation=[1,1],light=[0.5,0.6],multi=[0.8,0.4])
    assert order('alt_d',[z,z])==[] and order('q_only',[z,u])==[]
    assert order('alt_d',[u,z])==[(0,1),(0,0)]
    assert order('alt_d',[u,u])==[(1,1),(0,1),(1,0),(0,0)]
    assert order('light',[u,u])==[(0,1),(1,1),(0,0),(1,0)]
    assert order('multi',[u,u])==[(0,1),(0,0),(1,1),(1,0)]
    assert order('generation',[u,u])==[(0,0),(0,1),(1,0),(1,1)]
    assert len(order('alt_d',[dict(ids=list(range(28))),u]))==20
    a=dict(order=[[0,0,1],[1,0,1]],plan=1,pay=[2,3])
    e=[[[3,'test_timeout',0]],[[2,'passed',None]]]
    cap=5*NS+8;r=replay(a,e,cap,2);h=r['hit']
    assert h==[1,0,2,cap,None] and r['spent']==cap and r['check']==2 and r['switch']==1
    r=replay(a,e,cap-1,2);assert r['hit'] is None and r['cut']==[1,0] and r['spent']==cap-1
    assert bounds(h,h)==[0,0] and bounds(h,[0,0,2,4,None])==[-1,1]
    assert bounds(None,[0,1,1,5,1])==[-1,-1]
    print('OK synthetic: empty single tie alternate generated cap timeout equality cut shared/different identities')
def run():
    assert os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15 and sha(D/'PLAN.md')==PIN['e18/PLAN.md']
    start=stamp();data,bef,aft=prepare();fee=timing();plans=build(data);save('plans',plans)
    files={k:sha(D/k) for k in ['PLAN.md','merge.py','report.py','verify.py','sanity.log','plans.json']}
    save('sealed',dict(run_id=RUN,phase='development',start=start,sealed=stamp(),files=files,
         before={**PIN,**bef},after=aft,timing=fee,methods=M,sources=G))
    events=[take('e1/'+g+'_events.json',aft) for g in G]
    for s,a in enumerate(events):
        assert set(a)==set(plans)
        for b,v in a.items():
            assert len(v)==plans[b]['n'][s]
            assert all(dt>=0 and math.isfinite(dt) and kind in ('compile_failed','tests_failed','test_timeout','passed')
                and y in (0,1,None) and (y!=1 or passed(kind)) for dt,kind,y in v)
    for c in CAPS:
        for m in M:
            save(m+'_'+str(c),{b:replay(v['arms'][m],[a[b] for a in events],c*NS,fee['check_ns']) for b,v in plans.items()})
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
        finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print(RUN,'OK',start,stamp(),'70 defects 10 methods 2 deadlines')
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise ValueError('choose sanity or run')
