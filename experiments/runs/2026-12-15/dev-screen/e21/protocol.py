"""E21 remaining development defects. Frozen E20 risk models, four methods."""
import hashlib,json,math,os,platform,sys,time
from datetime import datetime,timezone
from pathlib import Path
from statistics import median
D=Path(__file__).resolve().parent
ROOT=D.parent
sys.path.insert(0,str(ROOT/'e2'))
import risk
RUN='run_20261218_57bcb463'
PIN={
  "e21/PLAN.md": "eda20f0b9cbb3a6dc5d066c683162e090f4ef0365a516ed18b46e1e64d019b65",
  "e20/sealed.json": "e86c0498abc8982aba8510aa9c4fee01c6d648326f68bfc13bf221d7b1ea60af",
  "e20/models.json": "7c66f313236d7337d156407b23e3543982602f21a0a39316ea88f836c68a3224",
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
ARMS=('B0','B3','B4','Ours')
def expense(w,m):
    p=w['prep']
    if m=='Ours':return p['light_cost']+p['multi']
    if m=='B4':return p['light_cost']
    return p['light']
def pick(raw):
    excluded={w['bug'] for w in read(ROOT/'e20/sealed.json')['blocks']}
    bugs=sorted(set(raw[G[0]])-excluded,key=lambda b:hashlib.sha256(('E21|'+b).encode()).digest())
    assert len(excluded)==8 and len(bugs)==62
    blocks=[];empty=[];counts={g:0 for g in G};sizes=counts.copy()
    for b in bugs:
        for g in G:
            q=raw[g][b];ids=q['light']['order'][:8]
            if not ids:
                empty.append([b,g])
                continue
            index=counts[g];counts[g]+=1;sizes[g]+=len(ids)
            blocks.append(dict(bug=b,gen=g,ids=ids,
                methods=[ARMS[(z+index)%4] for z in (0,1,3,2)],
                prep={k:q[k]['prep'] for k in ['light','light_cost','multi']}))
    assert list(counts.values())==[60,57] and list(sizes.values())==[460,418]
    assert len(empty)==7 and len(blocks)==117
    return blocks,empty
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
    blocks,empty=pick(raw)
    files={n:sha(D/n) for n in ['PLAN.md','protocol.py','stages.py','report.py','launch.sh']}
    if not (D/'sealed.json').exists():
        save('sealed.json',dict(run=RUN,phase='development',start=stamp(),before=before,after=after,
            files=files,blocks=blocks,empty=empty,gpu=False,python=platform.python_version(),nice=os.nice(0)))
    lock=read(D/'sealed.json')
    assert lock['run']==RUN and (lock['blocks'],lock['empty'])==(blocks,empty) and lock['files']==files
    assert before==lock['before'] and after==lock['after']
    check(ROOT,after)
    if not (D/'models.json').exists():
        save('models.json',read(ROOT/'e20/models.json'))
    assert sha(D/'models.json')==PIN['e20/models.json']
    if not (D/'ready.json').exists():
        save('ready.json',dict(run=RUN,at=stamp(),hashes={p:sha(D/p) for p in ('models.json','sealed.json')}))
    check(D,read(D/'ready.json')['hashes'])
    return raw,lock,read(D/'models.json')
