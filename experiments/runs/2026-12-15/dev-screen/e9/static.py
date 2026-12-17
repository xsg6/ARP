"""E9. Freeze representative selections before opening any outcome record."""
import os,sys,json,math,hashlib,platform
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise RuntimeError('E9 requires assertions enabled')
D=Path(__file__).resolve().parent
ROOT=D.parent
E=ROOT/'e8'
REG='b94327619b72022d904185143c5a6f0ebdfb319bfd3739ba33a0940b02eacaa3'
PARENT='64d8cd292ecbb7d1619f532374d64b0085cf42a3d60f062bcf63eee836d29d40'
CODE='66451f01e610435e7aa1573a3a18ab576e17c4f2df37894580469ce1919f7923'
RUN='run_20261218_cf47d223'
M=('lex','win','light32')
assert __debug__ and hashlib.sha256((E/'feedback.py').read_bytes()).hexdigest()==CODE
sys.path.insert(0,str(E))
import feedback as old
from feedback import sha,take,read,stamp,G,CAPS,project,P,L
assert old.D==E and sha(E/'run.json')==PARENT
def save(name,obj):
    with (D/(name+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(obj,separators=(',',':'),allow_nan=False)+'\n')
def unique(order,groups):
    first={};keep=[];omit=[]
    for i in order:
        k=groups[i]
        if k in first:omit.append([i,first[k]])
        else:
            first[k]=i
            keep.append(i)
    return keep,omit
def inputs():
    assert sha(D/'PLAN.md')==REG
    manifest=read(E/'run.json')['artifacts']
    assert sha(E/'lock.json')==manifest['lock.json']
    parent=read(E/'lock.json')
    assert parent['before']==old.BEFORE and parent['script']==CODE and parent['after']==old.AFTER
    base=old.stage()
    before={**old.BEFORE,'e8/feedback.py':CODE,'e8/run.json':PARENT,'e8/lock.json':manifest['lock.json'],'e8/PLAN.md':old.REG}
    after={k:v for k,v in old.AFTER.items() if k.startswith(('e7/','e1/'))}
    for g in G:
        k=g+'_plans.json'
        before['e8/'+k]=manifest[k]
        assert base[g]==take('e8/'+k,before)
        for c in CAPS:
            k=g+'_'+c+'.json'
            after['e8/'+k]=manifest[k]
    return base,before,after
def sanity():
    old.sanity()
    assert unique([],[])==([],[])
    assert unique([3,4,2,1],[0,0,0,0,4])==([3,4],[[2,3],[1,3]])
    assert unique([2,0,1],[0,1,0])==([2,1],[[0,2]])
    keep,_=unique([1,0],[0,0])
    r=old.trial(keep,None,0,180,[[1,'passed',1],[1,'passed',None]])
    assert r['plausible']==1 and r['known']==0 and r['capped']==180
    a,b,c=inputs()
    print('M0 E9 OK',len(b),len(c),[len(v) for v in a.values()])
def run():
    assert not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10
    assert not list(D.glob('*.json'))
    start=stamp()
    base,before,after=inputs()
    files={k:sha(D/k) for k in ['PLAN.md','static.py','report.py','verify.py']}
    save('lock',dict(run_id=RUN,start=start,phase='development',before=before,after=after,files=files))
    for g in G:
        plans={}
        for j,(b,p) in enumerate(base[g].items()):
            assert len(set(p['order']+p['syntax']+p['static']))==p['n']
            arms={}
            off=(j+G.index(g))%len(M)
            for m in M[off:]+M[:off]:
                a=p['arms'][m]
                t=tick()
                keep,omit=unique(p['order'],a['groups'])
                ns=tick()-t
                arms[m]=dict(keep=keep,omit=omit,extra_ns=ns,prep=a['prep']+ns/1e9)
            plans[b]=arms
        save(g+'_plans',plans)
    save('sealed',dict(sealed=stamp(),files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print('M1 E9 sealed',stamp(),flush=True)
    evaluated=stamp()
    obs={k:take(k,after) for k in after}
    for g in G:
        plans=read(D/(g+'_plans.json'))
        ev=obs['e1/'+g+'_events.json']
        assert plans.keys()==ev.keys()
        for b,p in base[g].items():
            assert p['n']==len(ev[b])
            assert all(math.isfinite(dt) and dt>=0 and state in ('passed','compile_failed','tests_failed','test_timeout')
                       and (label!=1 or state=='passed') for dt,state,label in ev[b])
            assert all(ev[b][i][1]=='compile_failed' for i in p['syntax']+p['static'])
        for c in CAPS:
            limit=math.inf if c=='full' else int(c)
            results={m:{} for m in M}
            for b,arms in plans.items():
                for m,a in arms.items():
                    results[m][b]=old.trial(a['keep'],None,a['prep'],limit,ev[b])
            save(g+'_'+c,results)
            print('M2 E9',g,c,len(M)*len(plans),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',nice=os.nice(0),gpu=False,python=platform.python_version(),
         evaluated=evaluated,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    if sys.argv[1:]==['sanity']:sanity()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
