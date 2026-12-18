"""E19. Allocate adjudication slots on frozen first-pass identities, without imputing labels."""
import hashlib,json,math,os,platform,sys
from time import perf_counter_ns as tick
from datetime import datetime,timezone
from pathlib import Path
from itertools import combinations,product
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
ROOT=D.parent
RUN='run_20261218_12749f45'
PIN={
  "e19/PLAN.md": "9fd6161dff4477fa7fef358702433a34fae64a8fba48515b13f57f88ae5661df",
  "e18/sealed.json": "74e554fefc0c4fb4f4060d6a6ee0b815426a09cedd16447e02d2a1fc2e7939f2",
  "e18/run.json": "c74bd63418fb5eeb5b4a904f9eea07bf318440d4d4a3492f5b78399a214768b5"
}
G=('qwen','deepseek')
HEADS=('single','mean','multi')
METHODS=('q_only','d_only','alt_q','alt_d','generation','gen_head','light')+HEADS
ARMS=tuple(m+'_'+c for m in METHODS for c in ('180','600'))
TIES=dict(balance=None,b_light='light',b_single='single',b_mean='mean',b_multi='multi')
DIRECT=('impact','frequency','light','semantic')
RULES=tuple(TIES)+DIRECT
BUDGETS=(0,1,3,5,10)
SEED=20261218
REPS=4096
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






def ident(b,g,i):return '|'.join([b,g,str(i)])
def tie(x):return hashlib.sha256(x.encode('utf-8')).hexdigest()
def seal():
    start=stamp()
    prev=take('e18/sealed.json',PIN);run=take('e18/run.json',PIN)
    assert sha(D/'PLAN.md')==PIN['e19/PLAN.md']
    assert prev['run_id']==run['run_id'] and run['phase']=='development'
    assert run['artifacts']['sealed.json']==PIN['e18/sealed.json']
    src=dict(PIN)
    for g in G:
        k='e1/'+g+'_events.json';src[k]=prev['after'][k]
        k='e1/'+g+'_frozen.json';src[k]=prev['before'][k]
    for m in ARMS:src['e18/'+m+'.json']=run['artifacts'][m+'.json']
    files={k:sha(D/k) for k in ['PLAN.md','audit.py','report.py','verify.py','sanity.log']}
    save('sealed',dict(run_id=RUN,phase='development',start=start,locked=stamp(),sources=src,files=files,
        arms=ARMS,rules=RULES,budgets=BUDGETS,main=5,seed=SEED,reps=REPS))
    return src
def inputs(src):
    events={};unknown={};bugs=None
    for g,total in zip(G,[1509,1264]):
        ev=events[g]=take('e1/'+g+'_events.json',src);f=take('e1/'+g+'_frozen.json',src)
        bugs=bugs or sorted(ev)
        assert len(bugs)==70 and sorted(ev)==sorted(f)==bugs and sum(map(len,ev.values()))==total
        for b in bugs:
            a=f[b];assert all(len(a[m]['score'])==len(ev[b]) for m in HEADS+('light',))
            for i,(_,kind,y) in enumerate(ev[b]):
                if kind!='passed' or y is not None:continue
                x=ident(b,g,i);p=a['light']['score'][i]
                assert 0<p<=1
                z={m:a[m]['score'][i]/p-.5 for m in HEADS}
                assert all(0<=u<=1 for u in z.values())
                unknown[x]=dict(light=p,**z)
    assert len(unknown)==85
    vectors={};names={}
    for m in ARMS:
        records=take('e18/'+m+'.json',src);assert sorted(records)==bugs
        vec=[]
        for b in bugs:
            hit=records[b]['hit']
            if hit is None:vec.append(None);continue
            s,i,rank,at,y=hit;g=G[s]
            assert s in (0,1) and i>=0 and events[g][b][i][1:]==['passed',y] and y in (0,1,None)
            vec.append(ident(b,g,i))
        names.setdefault(tuple(vec),[]).append(m)
    for v,aliases in names.items():
        key=aliases[0]
        hits={b:x for b,x in zip(bugs,v) if x is not None}
        positive=[x for x in hits.values() if x not in unknown and events[x.split('|')[1]][x.split('|')[0]][int(x.split('|')[2])][2]==1]
        vectors[key]=dict(aliases=aliases,first=hits,known=positive,missing=[x for x in hits.values() if x in unknown])
    return dict(bugs=bugs,vectors=vectors,scores=unknown)
def contrast(a,b):
    l=set(a['missing']);r=set(b['missing']);d=len(a['known'])-len(b['known'])
    return dict(left=sorted(l-r),right=sorted(r-l),known=d,lower=d-len(r-l),upper=d+len(l-r))
def pairs(rows):
    return {a+' vs '+b:contrast(rows[a],rows[b]) for a,b in combinations(rows,2)}
def diff(row):return set(row['left']+row['right'])
def setup(rows):
    names=sorted(set().union(*(set(v['missing']) for v in rows.values())),key=tie)
    links={k:diff(v) for k,v in pairs(rows).items()}
    return names,links
def optimize(rows,scores):
    names,links=setup(rows)
    assert set(scores)==set(names)
    info={x:dict(affected=[k for k,v in links.items() if x in v],
                  frequency=sum(x in v['missing'] for v in rows.values())) for x in names}
    result={}
    for rule in RULES:
        t=tick()
        if rule in TIES:
            widths={k:len(v) for k,v in links.items()};out=[];todo=names[:]
            while todo:
                def rank(x):
                    key=TIES[rule];weight=scores[x][key] if key else 0
                    return sum(2*widths[k]-1 for k in info[x]['affected']),weight
                x=max(todo,key=rank);todo.remove(x);out.append(x)
                for k in info[x]['affected']:widths[k]-=1
        else:
            def direct(x):
                if rule=='impact':return len(info[x]['affected'])
                if rule=='frequency':return info[x]['frequency']
                return scores[x]['multi' if rule=='semantic' else 'light']
            out=sorted(names,key=direct,reverse=True)
        dt=tick()-t
        assert set(out)==set(names) and len(out)==len(names)
        result[rule]=dict(order=out,ns=dt)
    return dict(available=names,policies=result,train=list(rows))
def sanity():
    def row(xs,n=0):return dict(known=list(range(n)),missing=list(xs))
    v={'A':row('ac',1),'B':row('bc'),'C':row('a')}
    pair=contrast(v['A'],v['B'])
    assert [pair['lower'],pair['upper']]==[0,2] and diff(pair)=={'a','b'}
    for w in [set(),{'a'},{'a','b'},{'c'},{'b','c'}]:
        for fixed in product([0,1],repeat=len(w)):
            vals=[]
            for a,b,c in product([0,1],repeat=3):
                z=dict(a=a,b=b,c=c)
                if [z[x] for x in sorted(w)]==list(fixed):vals.append(1+a+c-b-c)
            assert max(vals)-min(vals)==len(diff(pair)-w)
    assert pairs({})=={} and setup({})==([], {})
    z={k:dict(light=1,single=1,mean=1,multi=1) for k in 'abc'}
    test=optimize(v,z)
    assert all(e['order']==test['policies']['balance']['order'] for e in list(test['policies'].values())[:5])
    assert optimize({}, {})['policies']['balance']['order']==[]
    print('OK synthetic: shared truth, fixed partial labels, width, empty, ties')
def main():
    assert os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15
    src=seal();a=inputs(src);save('identities',a)
    rows=a['vectors'];allplans={}
    for j,h in enumerate([None]+list(rows)):
        train={k:v for k,v in rows.items() if k!=h}
        eligible={x for v in train.values() for x in v['missing']}
        sub={x:a['scores'][x] for x in eligible}
        t=tick();out=optimize(train,sub);elapsed=tick()-t
        allplans[h or 'all']=dict(seed=SEED+j,ns=elapsed,**out)
    save('selections',allplans)
    save('run',dict(run_id=RUN,phase='development',gpu=False,nice=os.nice(0),python=platform.python_version(),
         frozen=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print(RUN,'OK',stamp(),len(rows),'unique outcomes',len(allplans),'settings')
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:main()
    else:raise ValueError('choose sanity or run')
