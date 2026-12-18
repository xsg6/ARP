"""E20 development pilot. Selection, project-held-out models and fixed decision rules."""
import hashlib,json,math,os,platform,sys,time
from datetime import datetime,timezone
from pathlib import Path
from statistics import median
D=Path(__file__).resolve().parent
ROOT=D.parent
sys.path.insert(0,str(ROOT/'e2'))
import risk
RUN='run_20261218_c7c5a67e'
PIN={
  "e20/PLAN.md": "d7183847212bae1c1221d7f080484a16fefbe1047638844d2011c14408846185",
  "e7/syntax.py": "f696c41c65dc95c3c6b8eee9a7d6803d368c2fbf0a59f3e2720a8dd8bba0c261",
  "e7/ParseOnly.java": "256d87d5a315d682e74926368c33fb136f319ef7ae592a66f2c1bca51ce4a2d8",
  "e7/lock.json": "bb908fa2de26c9fece0da2ae5941f54b081d55502289abf0841eee2aac347343",
  "e6/prepare.py": "0668f26d2e66a80bec6d2d29fc8cf8931233c139118926082aef9b0ff8ddd874",
  "e5/repeat.py": "c5ceae2277098c7fa406e01bf7f2f2d0998b60d8ce390e77e903819b0cd5188d",
  "e2/risk.py": "7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433",
  "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
  "d10/lock.json": "1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1"
}
G=('qwen','deepseek')
P=('Codec','Csv','Gson','JacksonCore')
M=('B0','B1','B2','B3','B4','Ours','L0','M0')
NS=10**9
tick=time.perf_counter_ns
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def project(b):return b.split('-')[0]
def check(d,hashes):
    for k,h in hashes.items():assert sha(d/k)==h,k
def save(name,obj,replace=False):
    f=D/name
    if not replace:assert not f.exists(),name
    w=f.with_suffix('.pending')
    w.write_text(json.dumps(obj,separators=(',',':'),allow_nan=False)+'\n',encoding='utf8')
    w.replace(f)
def inputs():
    check(ROOT,PIN)
    old=read(ROOT/'e7/lock.json')
    before=dict(PIN);after={}
    for k,h in old['inputs'].items():
        if k.endswith('_events.json'):after[k]=h
        elif k.startswith(('e1/','e2/','d10/')):before[k]=h
    check(ROOT,before)
    raw={g:risk.load_scores(g) for g in G}
    assert len(read(ROOT/'e1/lock.json')['blocks'])==24
    assert set(raw[G[0]])==set(raw[G[1]])
    assert [sum(len(v['generation']) for v in raw[g].values()) for g in G]==[1509,1264]
    return raw,before,after
def pick(raw):
    blocks=[]
    for p in P:
        eligible=[b for b in raw[G[0]] if project(b)==p and all(len(raw[g][b]['generation'])>=8 for g in G)]
        assert len(eligible)>=2
        for b in sorted(eligible,key=lambda b:hashlib.sha256(('E20|'+b).encode()).digest())[:2]:
            for g in G:
                q=raw[g][b];i=len(blocks)
                blocks.append(dict(bug=b,gen=g,ids=q['light']['order'][:8],
                   methods=[M[(z+i)%8] for z in (0,1,7,2,6,3,5,4)],
                   prep={k:q[k]['prep'] for k in ['light','multi']}))
    return blocks
def train(rows):
    if len({y for x,y in rows})!=2:return dict(constant=(sum(y for x,y in rows)+1)/(2+len(rows)),rows=len(rows))
    return risk.fit(rows)
def model(raw,ev,held):
    ids=sorted(b for b in raw if project(b)!=held)
    assert len(set(map(project,ids)))==3 and all(len(ev[b])==len(raw[b]['generation']) for b in ids)
    bad=[dt for b in ids for dt,state,y in ev[b] if state=='compile_failed']
    ok=[dt for b in ids for dt,state,y in ev[b] if state in ('passed','tests_failed')]
    c=median(bad)
    fit=dict(train=ids,C=c,T=max(.1,median(ok)-c),n_bad=len(bad),n_ok=len(ok))
    for name in ['cheap','multi']:
        t=tick();comp=[];test=[]
        for b in ids:
            for x,(_,k,_) in zip(risk.features(raw[b],name),ev[b],strict=True):
                if k not in ('compile_failed','passed','tests_failed'):continue
                comp.append((x,int(k=='compile_failed')))
                if k!='compile_failed':test.append((x,int(k=='tests_failed')))
        fit[name]=dict(compile=train(comp),fail=train(test),ns=tick()-t)
    return fit
def predict(f,x):
    if 'constant' in f:return f['constant']
    return risk.predict(f,x)
def route(m,r,ids,f):
    if m in M[:4]:return dict(parse=m in ('B1','B3'),compile=[],fail=[])
    head='multi' if m in ('Ours','M0') else 'cheap'
    xs=risk.features(r,head)
    pc=[predict(f[head]['compile'],xs[i]) for i in ids]
    pf=[predict(f[head]['fail'],xs[i]) for i in ids]
    assert all(math.isfinite(v) and 0<=v<=1 for v in pc+pf)
    return dict(parse=.5*f['C']*sum(pc)>2,compile=pc,fail=pf)
def trigger(m,path,j,T,history):
    if m in M[:4]:return dict(use=m in ('B2','B3'))
    r=.5*path['fail'][j]
    n,h,ts,f,fs=history if m in ('B4','Ours') else [0]*5
    prob=(2*r+h)/(2+n)
    full=(2*T+fs)/(2+f);one=(.8*T+ts)/(2+n)
    return dict(use=prob*full>one,prob=prob,full=full,one=one)
def update(hist,x):
    v=x['stages']
    if x.get('trigger_state') in ('pass','fail'):
        hist[0]+=1;hist[1]+=int(x['trigger_state']=='fail');hist[2]+=v['trigger']['ns']/NS
    if 'full' in v and x['status'] in ('passed','tests_failed'):
        hist[3]+=1;hist[4]+=v['full']['ns']/NS
def preflight():
    assert __debug__ and os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15
    assert len(os.sched_getaffinity(0))==1
    raw,before,after=inputs()
    files={n:sha(D/n) for n in ['PLAN.md','protocol.py','stages.py','report.py','launch.sh']}
    if not (D/'sealed.json').exists():
        save('sealed.json',dict(run=RUN,phase='development',start=stamp(),before=before,after=after,
            files=files,blocks=pick(raw),gpu=False,python=platform.python_version(),nice=os.nice(0)))
    lock=read(D/'sealed.json')
    assert lock['run']==RUN and lock['blocks']==pick(raw) and lock['files']==files
    assert before==lock['before'] and after==lock['after']
    check(ROOT,after)
    if not (D/'models.json').exists():
        models={}
        for g in G:
            ev=risk.outcomes(g)
            models[g]={p:model(raw[g],ev,p) for p in P}
        save('models.json',models)
    if not (D/'ready.json').exists():
        save('ready.json',dict(run=RUN,at=stamp(),hashes={p:sha(D/p) for p in ('models.json','sealed.json')}))
    check(D,read(D/'ready.json')['hashes'])
    return raw,lock,read(D/'models.json')
