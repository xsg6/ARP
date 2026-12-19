"""E24. Matched development phase only. No writes to old rounds."""
import hashlib,json,os,stat,sys,tempfile,traceback,types
from pathlib import Path
from time import perf_counter_ns as tick
from datetime import datetime,timezone
if not __debug__:raise SystemExit('optimized Python disabled')
D=Path(__file__).resolve().parent
R=D.parent
E=R/'e21'
RUN='run_20261219_10a51695'
PINS={
 'PLAN.md':'9ff443b1aa0a183eac74b21e5fdd17c6b27d3cfbea2a6a43a0f0eb43e4771de0',
 '../e21/protocol.py':'e17784508c00fb0be93e1526925fd3f13eb39221afb05c5f0b86159a507570ee',
 '../e21/stages.py':'44a8abf74338846cca00872660a699f72ec9713775ba71709fb04643e0da68c2',
 '../e21/sealed.json':'cad91d19d1f63b09c2c7b04cc69a1cad319f71c376322cda5f54229887f57f16',
 '../e21/finished.json':'9fc12828929cf3d5cc0f1e0128d5af90120bc929586545444730ca83a495e8a9',
 '../e21/models.json':'7c66f313236d7337d156407b23e3543982602f21a0a39316ea88f836c68a3224'}
NS=10**9
J=D/'jobs';TMP=D/'scratch'
ARMS=('fresh','handoff')
stamp=lambda:datetime.now(timezone.utc).isoformat()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
def save(p,v,update=False):
    if not update:assert not p.exists()
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False,prefix='.pending-',mode='wb') as f:
        f.write((json.dumps(v,separators=(',',':'),allow_nan=False)+'\n').encode())
        f.flush();os.fsync(f.fileno())
    os.replace(f.name,p)
def snapshot(root):
    # Never follow links. Keep names and content digests only in memory.
    out={}
    def visit(p):
        a=p.lstat()
        key=p.relative_to(root).as_posix()
        info=(a.st_mode,a.st_size,a.st_mtime_ns,a.st_ctime_ns,a.st_dev,a.st_ino)
        if stat.S_ISDIR(a.st_mode):
            for x in p.iterdir():visit(x)
            digest=None
        elif stat.S_ISREG(a.st_mode):
            h=hashlib.sha256()
            with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
                while data:=f.read(262144):h.update(data)
            digest=h.digest()
        else:raise ValueError('special node')
        b=p.lstat()
        if info!=(b.st_mode,b.st_size,b.st_mtime_ns,b.st_ctime_ns,b.st_dev,b.st_ino):
            raise ValueError('unstable')
        out[key]=(info,digest)
    try:
        visit(root)
        return out
    except (ValueError,OSError,RecursionError):return None
def guard(pre,post):
    if (pre is None)!=(post is None):return 'unstable'
    if pre is None:return 'unavailable'
    return 'clean' if pre and pre==post else 'changed'
def eligible(states):
    return next((j for j,v in enumerate(states) if v!='reject'),None)
def fault(d):
    return d['config'] not in ('ok','configuration','source') or any(
        s not in ('configuration','source','reject','retain') for s in d['states'])
def allow(d):
    return d['guard']=='clean' and not fault(d) and eligible(d['states']) is not None
def sanity():
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        p=Path(tmp);f=p/'check';f.write_bytes(b'abc')
        pre=snapshot(p)
        assert guard(pre,snapshot(p))=='clean'
        f.write_bytes(b'def')
        assert guard(pre,snapshot(p))=='changed'
        (p/'link').symlink_to('check')
        assert snapshot(p) is None and guard(pre,None)=='unstable'
    def fail(*args):raise PermissionError
    def mimic(b,p,x,y):
        try:config(p)
        except OSError:return {},'configuration'
    fake=types.SimpleNamespace(config=fail,six=types.SimpleNamespace(readbase=fail,render=None),diagnose=mimic)
    assert diagnose(fake,'',None,[])[1]=='read_fault'
    d=dict(states=['reject','retain'],config='ok',guard='clean')
    assert eligible(d['states'])==1 and allow(d) and eligible(['reject']) is None
    for v in ('unavailable','changed','off'):assert not allow(dict(d,guard=v))
    assert not allow(dict(d,states=['retain','timeout']))
    assert allow(dict(d,states=['configuration'],config='configuration'))
    print('OK mutation, symlink, eligibility and fallbacks',flush=True)
def diagnose(syn,b,repo,items):
    # E7 folds OSError into unsupported configurations. Observe that error
    # at both I/O boundaries before the frozen handler can erase its type.
    errors=[]
    def observe(fn):
        def checked(*a,**kw):
            try:return fn(*a,**kw)
            except OSError:
                errors.append('read_fault')
                raise
        return checked
    six=types.SimpleNamespace(readbase=observe(syn.six.readbase),render=syn.six.render)
    fn=types.FunctionType(syn.diagnose.__code__,
        dict(syn.diagnose.__globals__,config=observe(syn.config),six=six))
    result=fn(b,repo,items,list(range(len(items))))
    return ({},'read_fault') if errors else result
def prepare(S,b,c,items,p,mode):
    d={};t=tick()
    a=S.checkout(c,p,d,t+120*NS)
    d['checkout_ns']=tick()-t
    valid=S.normal(a)
    check=mode=='handoff' and valid
    t=tick();pre=snapshot(p/'repo') if check else None
    d['before_ns']=tick()-t if check else 0
    t=tick();state={};reason='parse_checkout'
    if valid:
        try:state,reason=diagnose(S.syn,b,p/'repo',items)
        except (ValueError,OSError,S.subprocess.SubprocessError):reason='parse_unavailable'
    d.update(config=reason,states=[state.get('states',{}).get(i,reason) for i in range(len(items))],
             diagnose_ns=tick()-t,java_ns=state.get('jvm_ns',0))
    t=tick()
    d['guard']=guard(pre,snapshot(p/'repo')) if check else 'off'
    d['after_ns']=tick()-t if check else 0
    return d
def validate(S,c,item,name,p,j,proof,begin):
    # The E21 function is unmodified. Only its checkout dependency changes.
    # A single-use receipt identifies the successful checkout already performed.
    x=dict(stages={});proof_used=False;validator=S.validate
    if proof is not None:
        def consume(spec,root,log,deadline):
            nonlocal proof_used
            assert spec is c and root==p==proof[0] and not proof_used
            assert S.normal(proof[1]) and log is x['stages'] and not log
            proof_used=True
            return proof[1]
        validator=types.FunctionType(validator.__code__,dict(validator.__globals__,checkout=consume))
    status=validator(c,item,name,'B3',{},j,0,[0]*5,p,x,begin+180*NS)
    end=tick()
    assert proof_used==(proof is not None) and ('checkout' in x['stages'])!=proof_used
    x.update(status=status,elapsed_ns=end-begin,proof_used=proof_used)
    return x,end
def measure(S,block,data,mode):
    c,items,name=data
    now=stamp();start=tick();rec=None;ret=None;cleanup=0
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        p=Path(tmp)
        diag=prepare(S,block['bug'],c,items,p,mode)
        j=eligible(diag['states'])
        reused=allow(diag)
        if reused:
            assert mode=='handoff'
            rec,ret=validate(S,c,items[j],name,p,j,(p,diag['checkout']),tick())
        t=tick()
    cleanup+=tick()-t
    if j is not None and not reused:
        begin=tick()
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            rec,ret=validate(S,c,items[j],name,Path(tmp),j,None,begin)
            t=tick()
        cleanup+=tick()-t
    end=tick()
    return dict(start=now,finished=stamp(),parse=diag,reused=reused,selected=j,
        candidate=block['ids'][j] if j is not None else None,validation=rec,
        returned_ns=(end if ret is None else ret)-start,wall_ns=end-start,cleanup_ns=cleanup,
        fee=block['prep']['light'])
def setup():
    assert os.nice(0)>=15 and len(os.sched_getaffinity(0))==1 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert all(sha(D/k)==h for k,h in PINS.items())
    prior=read(E/'sealed.json')
    assert all(sha(R/k)==h for k,h in prior['before'].items())
    sys.path.insert(0,str(E))
    import stages as S
    S.SCRATCH=TMP
    assert Path(S.__file__).resolve()==E/'stages.py' and S.D==E and S.ROOT==R
    S.check(R/'e7/bin',read(R/'e7/lock.json')['binaries'])
    assert sha(Path(S.F.__file__))==read(R/'e6/lock.json')['evaluator']
    raw,before,_=S.inputs()
    blocks,empty=S.pick(raw)
    assert (blocks,empty,before)==(prior['blocks'],prior['empty'],prior['before'])
    counts={g:0 for g in S.G};plan=[];inputs=[]
    for j,b in enumerate(blocks):
        g=b['gen'];n=counts[g];counts[g]+=1
        inputs.append(S.material(b,raw[g][b['bug']]))
        plan.append(dict(index=j,bug=b['bug'],gen=g,ids=b['ids'],fee=b['prep']['light'],
                         arms=list(ARMS if n%2==0 else ARMS[::-1])))
    assert list(counts.values())==[60,57] and len(empty)==7
    lock=dict(run=RUN,inputs=PINS,program={k:sha(D/k) for k in ('worker.py','launch.sh','check.py')},
              empty=empty,plan=plan,gpu=False)
    return S,blocks,inputs,lock
def main(mode):
    TMP.mkdir(mode=0o700,exist_ok=True)
    assert TMP.resolve()==TMP and not any(TMP.iterdir())
    assert not (D/'finished.json').exists()
    for p in (D/'incidents').glob('*.json'):
        if not p.with_suffix('.reviewed').is_file() or p.with_suffix('.reviewed').read_text().strip()!=sha(p):
            raise SystemExit('manual incident review required')
    S,blocks,inputs,lock=setup()
    if mode=='prepare':
        sanity();S.sanity()
        if not (D/'sealed.json').exists():save(D/'sealed.json',lock)
        assert read(D/'sealed.json')==lock
        print('READY',RUN,stamp(),len(inputs),sum(len(b['ids']) for b in blocks),flush=True)
        return
    assert mode=='run' and read(D/'sealed.json')==lock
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
                assert 0<done['returned_ns']<=done['wall_ns'] and done['finished']
                continue
            save(D/'progress.json',dict(session=session,phase='running',key=key,utc=stamp()),True)
            print('START',key,stamp(),flush=True)
            try:
                row=measure(S,blocks[j],inputs[j],m)
            except BaseException as exc:
                # Preserve the actual failing arm. Only an explicit review of
                # the incident digest can unlock a later manual continuation.
                events=D/'incidents';events.mkdir(mode=0o700,exist_ok=True)
                assert events.resolve()==events
                save(events/(key+'_'+str(tick())+'.json'),
                     dict(**ident,session=session,utc=stamp(),error=type(exc).__name__,
                          frames=[[Path(f.filename).name,f.lineno,f.name] for f in traceback.extract_tb(exc.__traceback__)]))
                raise
            save(path,dict(**ident,session=session,**row))
            print('DONE',key,stamp(),flush=True)
    files={p.name:sha(p) for p in sorted(J.glob('*.json'))}
    assert len(files)==234 and not any(TMP.iterdir())
    save(D/'finished.json',dict(run=RUN,finished=stamp(),jobs=files))
    save(D/'progress.json',dict(session=session,phase='measured',utc=stamp()),True)
if __name__=='__main__':
    try:
        assert sys.argv[1:] in (['prepare'],['run'])
        main(sys.argv[1])
    except Exception as exc:
        print('ERROR',stamp(),type(exc).__name__,[(Path(f.filename).name,f.lineno,f.name) for f in traceback.extract_tb(exc.__traceback__)],flush=True)
        sys.exit(1)
