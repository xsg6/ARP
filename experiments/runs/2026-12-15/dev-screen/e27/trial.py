"""Paired full development lists. Only ordinal IDs leave the private directory."""
from pathlib import Path
from collections import Counter
from time import perf_counter_ns as tick
import hashlib,json,os,re,sys,tempfile,traceback,subprocess
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
R=D.parent
J=D/'jobs'
TMP=D/'scratch'
RUN='run_20261219_143ae849'
NS=10**9
ARMS=['B0','B1','B2','B3','P','A','R','M0','M3']
PINS={
 'PLAN.md':'23956587057facdcfaa2053c244729b5e1362bcaf7e83810832b86c65f8b8234',
 '../e24/worker.py':'160adf9fd6e56d615394da5b6fae761962cc8445d3d71e2fcf0a359c4c233e86',
 '../e21/stages.py':'44a8abf74338846cca00872660a699f72ec9713775ba71709fb04643e0da68c2',
 '../e21/protocol.py':'e17784508c00fb0be93e1526925fd3f13eb39221afb05c5f0b86159a507570ee',
 '../e21/sealed.json':'cad91d19d1f63b09c2c7b04cc69a1cad319f71c376322cda5f54229887f57f16',
 '../e6/lock.json':'ae334113ab24cb89ccd7ebf7a61f23dee9b6dbc8550021f0ad8962a1087936fc'}
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert all(sha(D/k)==h for k,h in PINS.items())
sys.path[:0]=[str(R/'e24'),str(R/'e21')]
import worker as W
import stages as S
assert W.D==R/'e24' and S.D==R/'e21' and S.ROOT==R
stamp=W.stamp;save=W.save
S.SCRATCH=TMP
def schedule(i):
    a=[0,1,8,2,7,3,6,4,5]
    if (i//9)%2:a.reverse()
    return [ARMS[(k+i)%9] for k in a]
def rank(m):return 'multi' if m in ('M0','M3') else 'light'
def setup():
    assert os.nice(0)>=15 and len(os.sched_getaffinity(0))==1 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sha(S.exe)=='651c16f5c1d3c9bea4f58ef1f6447c02cef3da876bcb2ad8e1fe46a4047d2eeb'
    assert sha(S.TOOLS/'bin/d4j/d4j-test')=='14831ed8e63844b8101d38382e033d72633c8c1bc088344e1837c9298f287333'
    S.check(R/'e7/bin',read(R/'e7/lock.json')['binaries'])
    assert sha(Path(S.F.__file__))==read(R/'e6/lock.json')['evaluator']
    prior=read(R/'e21/sealed.json')
    raw,before,after=S.inputs()
    assert before==prior['before'] and after==prior['after']
    plan=[];empty=[];data=[];offset=Counter();counts=Counter();meta={}
    for bug in sorted(raw['qwen'],key=lambda n:hashlib.sha256(('E27|'+n).encode()).digest()):
        project,num=bug.split('-')
        root=S.TOOLS/'projects'/project
        t=root/'trigger_tests'/num;rel=root/'relevant_tests'/num
        text=t.read_text(encoding='utf8')
        names=sorted(set(re.findall(r'^--- ([A-Za-z0-9_.$]+::[A-Za-z0-9_$]+)\s*$',text,re.M)))
        assert names and set(names)==set(re.findall(r'^--- (.+)$',text,re.M))
        assert rel.stat().st_size>0
        meta[bug]=dict(triggers=len(names),trigger_sha=sha(t),relevant_sha=sha(rel))
        for g in S.G:
            u=raw[g][bug];n=len(u['generation'])
            orders={k:u[k]['order'] for k in ('light','multi')}
            for k,o in orders.items():
                assert o==sorted(range(n),key=lambda j:(-u[k]['score'][j],j))
            fees={k:u[k]['prep'] for k in orders}
            if not n:
                empty.append([bug,g]);continue
            c,items,first=S.material(dict(bug=bug,gen=g,ids=list(range(n))),u)
            assert first==names[0] and len(items)==n
            data.append((c,items,names))
            arms=schedule(offset[g,project]);offset[g,project]+=1
            plan.append(dict(index=len(plan),bug=bug,gen=g,n=n,orders=orders,fee=fees,arms=arms))
            counts[g]+=n
    assert len(meta)==70 and sum(x['triggers']==1 for x in meta.values())==45
    assert len(plan)==133 and len(empty)==7 and counts=={'qwen':1509,'deepseek':1264}
    assert [sum(v['gen']==g for v in plan) for g in S.G]==[68,65]
    return data,dict(run=RUN,inputs=PINS,before=before,after=after,metadata=meta,plan=plan,empty=empty,
        program={f:sha(D/f) for f in ['trial.py','launch.sh','check.py']},gpu=False)
def preparse(b,c,items,single):
    start=tick();states=[];batches=[]
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        p=Path(tmp)
        checkout=S.checkout(c,p,{},start+120*NS)
        if not S.normal(checkout):
            states=['checkout_error']*len(items)
        else:
            for batch in ([[i] for i in items] if single else [items]):
                t=tick()
                try:info,reason=W.diagnose(S.syn,b,p/'repo',batch)
                except (OSError,ValueError,subprocess.SubprocessError):info,reason={},'parser_error'
                original=info.get('originals',[])
                fault=any(x in ('timeout','exception') for x in original)
                states.extend(info.get('states',{}).get(j,reason) for j in range(len(batch)))
                batches.append(dict(size=len(batch),reason=reason,jvm_ns=info.get('jvm_ns',0),ns=tick()-t,original_fault=fault))
        cleanup=tick()
    assert len(items)==len(states)
    end=tick()
    return dict(ns=end-start,cleanup_ns=end-cleanup,checkout=checkout,states=states,batches=batches)
def remove_marker(p):
    f=p/'failing_tests'
    if f.is_symlink():raise ValueError('unsafe marker')
    if f.exists():
        assert f.is_file() and f.parent==p
        f.unlink()
def probe(repo,name,end):
    remove_marker(repo)
    kind='relevant' if name is None else 'trigger'
    cmd=[S.exe,'test']+(['-r'] if name is None else ['-t',name])
    v=S.runstep({},'trigger',cmd,repo,end)
    state='fallback';reason='tool'
    if v['timeout']:state='timeout';reason='timeout'
    elif S.test_ok(v):
        if v['failures']==0:state='pass';reason='clean'
        else:
            f=repo/'failing_tests'
            reason='missing'
            if f.is_symlink():reason='link'
            elif f.is_file():
                try:
                    hits=[s[4:] for s in f.read_text(encoding='utf8').splitlines() if s.startswith('--- ') and s[4:].strip()]
                except (OSError,UnicodeError):reason='unreadable'
                else:
                    if len(set(hits))!=len(hits) or len(hits)!=v['failures']:reason='count'
                    elif name is not None and hits!=[name]:reason='identity'
                    else:state='fail';reason='confirmed'
    return dict(v,kind=kind,state=state,reason=reason)
def tests(m,names):
    if m=='R':return [None]
    if m=='A':return names
    if m in ('B2','B3','M3','P'):return names[:1]
    return []
def validate(c,item,names,m,p,x,end):
    repo=p/'repo';st=x['stages']
    z=S.checkout(c,p,st,end)
    if not S.normal(z) or tick()>=end:return 'checkout_timeout' if z['timeout'] or tick()>=end else 'checkout_error'
    assert repo.resolve()==repo
    assert all((repo/v['file']).resolve().is_relative_to(repo) for v in item['regions'])
    if tick()>=end:return 'checkout_timeout'
    t=tick();S.F.apply_edits(repo,item);st['apply']=dict(ns=tick()-t)
    z=S.runstep(st,'compile',[S.exe,'compile'],repo,end)
    if z['timeout']:return 'compile_timeout'
    if not S.normal(z):
        return 'compile_failed' if z['returncode']==1 and z['diagnostic'] else 'compile_unconfirmed'
    for name in tests(m,names):
        v=probe(repo,name,end);x['probes'].append(v)
        if v['state']=='timeout':return 'probe_timeout'
        if v['state']=='fail':return 'probe_failed'
        if v['state']=='fallback':break
    remove_marker(repo)
    z=S.runstep(st,'full',[S.exe,'test'],repo,end)
    if z['timeout']:return 'full_timeout'
    if not S.test_ok(z):return 'full_error'
    return 'tests_failed' if z['failures'] else 'passed'
def measure(b,inputs,m):
    c,all_items,names=inputs
    start=stamp();origin=tick()
    ids=b['orders'][rank(m)]
    items=[all_items[i] for i in ids]
    d=preparse(b['bug'],c,items,m=='P') if m in ('B1','B3','P','M3') else None
    rows=[]
    for pos,(i,item) in enumerate(zip(ids,items,strict=True)):
        begin=tick()
        x=dict(i=i,start_ns=begin-origin,stages={},probes=[])
        if d and d['states'][pos]=='reject':
            status='syntax_failed';returned=tick();cleanup=0
        else:
            with tempfile.TemporaryDirectory(dir=TMP) as tmp:
                status=validate(c,item,names,m,Path(tmp),x,begin+180*NS)
                returned=tick()
            cleanup=tick()-returned
        x.update(status=status,finish_ns=returned-origin,cleanup_ns=cleanup,end_ns=tick()-origin)
        rows.append(x)
    wall=tick()-origin
    return dict(start=start,finished=stamp(),parse=d,rows=rows,wall_ns=wall,fee=b['fee'][rank(m)])
def preflight(data,lock,checks):
    S.sanity()
    assert tests('A',['a','b'])==['a','b'] and tests('B2',['a','b'])==['a']
    assert tests('P',['a'])==['a'] and tests('R',[])==[None] and not tests('M0',['a'])
    assert all(len(set(schedule(n)[i] for n in range(9)))==9 for i in range(9))
    for bug in ('Codec-17','Csv-1','Gson-8','JacksonCore-22'):
        j=next(b['index'] for b in lock['plan'] if b['bug']==bug)
        c,items,names=data[j]
        a=dict(bug=bug,index=j,ok=False);checks.append(a)
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            p=Path(tmp);repo=p/'repo'
            assert S.normal(S.checkout(c,p,{},tick()+120*NS))
            assert S.normal(S.runstep({},'compile',[S.exe,'compile'],repo,tick()+180*NS))
            for k,name in [('single',names[0]),('related',None)]:
                z=probe(repo,name,tick()+180*NS)
                a[k]=dict(state=z['state'],failures=z['failures'],returncode=z['returncode'],timeout=z['timeout'])
            a['ok']=a['single']['state']==a['related']['state']=='fail'
        print('CHECK',bug,a['ok'],flush=True)
    return dict(run=RUN,utc=stamp(),checks=checks,ok=len(checks)==4 and all(a['ok'] for a in checks))
def reconcile():
    f=D/'progress.json'
    if not f.exists():return
    z=read(f);key=z['key']
    assert z['phase']=='running' and key in {f'{j:03}_{m}' for j in range(133) for m in ARMS}
    committed=(J/(key+'.json')).is_file()
    events=D/'incidents';events.mkdir(mode=0o700,exist_ok=True)
    assert events.resolve()==events
    if not any(read(p)['session']==z['session'] for p in events.glob(key+'_*.json')):
        j=int(key[:3]);b=read(D/'sealed.json')['plan'][j];m=key[4:]
        save(events/(key+'_'+str(tick())+'.json'),
             dict(run=RUN,session=z['session'],index=j,arm=m,order=b['arms'].index(m),
                  bug=b['bug'],gen=b['gen'],utc=stamp(),error='BetweenArms' if committed else 'UncommittedArm',frames=[]))
def final_metadata(lock):
    result={}
    for b,info in lock['metadata'].items():
        project,num=b.split('-')
        d=S.TOOLS/'projects'/project
        out={}
        for k,folder in [('trigger_sha','trigger_tests'),('relevant_sha','relevant_tests')]:
            try:out[k]=sha(d/folder/num)
            except OSError:out[k]=None
        result[b]=out
    return result
def main(mode):
    TMP.mkdir(mode=0o700,exist_ok=True)
    assert not (D/'finished.json').exists() and TMP.resolve()==TMP
    reconcile()
    assert not any(TMP.iterdir())
    for p in (D/'incidents').glob('*.json'):
        if not p.with_suffix('.reviewed').is_file() or p.with_suffix('.reviewed').read_text().strip()!=sha(p):
            raise SystemExit('manual incident review required')
    inputs,lock=setup()
    if mode=='prepare':
        assert not (D/'sealed.json').exists() and not (D/'preflight.json').exists()
        checks=[]
        try:
            trial=preflight(inputs,lock,checks)
        except BaseException as exc:
            save(D/'preflight.json',dict(run=RUN,utc=stamp(),checks=checks,ok=False,
                 error=type(exc).__name__,frames=[[Path(f.filename).name,f.lineno,f.name]
                 for f in traceback.extract_tb(exc.__traceback__)]))
            raise
        save(D/'preflight.json',trial)
        assert trial['ok'],'preflight'
        lock['preflight']=sha(D/'preflight.json')
        save(D/'sealed.json',lock)
        assert read(D/'sealed.json')==lock
        print('READY',RUN,stamp(),len(inputs),sum(b['n'] for b in lock['plan']),flush=True)
        return
    lock['preflight']=sha(D/'preflight.json')
    assert mode=='run' and read(D/'sealed.json')==lock and read(D/'preflight.json')['ok']
    J.mkdir(mode=0o700,exist_ok=True)
    assert J.resolve()==J
    session=stamp()
    print('SESSION',session,'nice',os.nice(0),'cpu',list(os.sched_getaffinity(0)),'gpu off',flush=True)
    for j,b in enumerate(lock['plan']):
        for i,m in enumerate(b['arms']):
            key=f'{j:03d}_{m}'
            path=J/(key+'.json')
            ident=dict(run=RUN,index=j,arm=m,order=i,bug=b['bug'],gen=b['gen'])
            if path.is_file():
                done=read(path)
                assert not path.is_symlink() and all(done[k]==v for k,v in ident.items())
                assert [v['i'] for v in done['rows']]==b['orders'][rank(m)]
                assert 0<done['rows'][-1]['finish_ns']<=done['wall_ns'] and done['finished']
                continue
            save(D/'progress.json',dict(session=session,phase='running',key=key,utc=stamp()),True)
            print('START',key,stamp(),flush=True)
            try:
                row=measure(b,inputs[j],m)
                save(path,dict(**ident,session=session,**row))
            except BaseException as exc:
                # Preserve the actual failing arm. Only an explicit review of
                # the incident digest can unlock a later manual continuation.
                events=D/'incidents';events.mkdir(mode=0o700,exist_ok=True)
                assert events.resolve()==events
                save(events/(key+'_'+str(tick())+'.json'),
                     dict(**ident,session=session,utc=stamp(),error=type(exc).__name__,
                          frames=[[Path(f.filename).name,f.lineno,f.name] for f in traceback.extract_tb(exc.__traceback__)]))
                raise
            print('DONE',key,stamp(),flush=True)
    files={p.name:sha(p) for p in sorted(J.glob('*.json'))}
    assert len(files)==1197 and not any(TMP.iterdir())
    save(D/'finished.json',dict(run=RUN,finished=stamp(),jobs=files,metadata=final_metadata(lock)))
    save(D/'progress.json',dict(session=session,phase='measured',utc=stamp()),True)
if __name__=='__main__':
    try:
        assert sys.argv[1:] in (['prepare'],['run'])
        main(sys.argv[1])
    except Exception as exc:
        print('ERROR',stamp(),type(exc).__name__,[(Path(f.filename).name,f.lineno,f.name) for f in traceback.extract_tb(exc.__traceback__)],flush=True)
        sys.exit(1)
