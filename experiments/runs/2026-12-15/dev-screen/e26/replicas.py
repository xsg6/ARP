"""E26. Unmodified precheck input, separate disk template, private execution copies."""
import hashlib,json,os,stat,sys,tempfile,traceback,types
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise SystemExit('optimized Python disabled')
D=Path(__file__).resolve().parent
R=D.parent
E=R/'e25'
RUN='run_20261219_c9049f49'
PINS={
 'PLAN.md':'1d019c9d15e0fe75d640bac2ae67cb93218f2f8aaede17673fa7c3351d36f1bd',
 '../e25/full.py':'26f16302264f7906a97b6f6c71a0a0712a23eb86a05a306e3e8af13dcaafc8bc',
 '../e25/sealed.json':'a45f30ede22f116275f69b06b20751692d2826b724f2c623ac6eb5eb877a32ab',
 '../e25/diagnosis.json':'a608330e3054445c0ebb2d05a77156a81b8fbf0074234f70a47c72c16322fc93',
 '../e21/finished.json':'9fc12828929cf3d5cc0f1e0128d5af90120bc929586545444730ca83a495e8a9',
 '../e21/summary.json':'a8da4af59abb1916a9e0d885e283542fc081e375b5f849d3f4ae97900c47654a'}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
assert all(sha(D/k)==h for k,h in PINS.items() if not k.startswith('../e21/'))
sys.path.insert(0,str(E))
import full as V
assert V.D==E
W=V.W
stamp=W.stamp;save=W.save
TMP=D/'scratch';J=D/'jobs'
ARMS=('fresh','replica')
CAP=256*1024*1024;NODES=50000

class UnsupportedNode(Exception):pass
def source_scan(root):
    result={};bytes_read=0;nodes=0
    def meta(a):
        return a.st_mode,a.st_size,a.st_mtime_ns,a.st_ctime_ns,a.st_dev,a.st_ino,a.st_nlink
    def visit(p):
        nonlocal bytes_read,nodes
        nodes+=1
        if nodes>NODES:raise UnsupportedNode('limit')
        a=p.lstat()
        if a.st_mode&0o7000:raise UnsupportedNode('special_mode')
        if stat.S_ISDIR(a.st_mode):
            for child in p.iterdir():visit(child)
            digest=None
        elif stat.S_ISREG(a.st_mode):
            if a.st_nlink!=1 and p.relative_to(root).parts[:2]!=('.git','objects'):
                raise UnsupportedNode('worktree_link')
            bytes_read+=a.st_size
            if bytes_read>CAP:raise UnsupportedNode('limit')
            h=hashlib.sha256()
            with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as stream:
                if meta(os.fstat(stream.fileno()))!=meta(a):raise ValueError('unstable')
                while data:=stream.read(262144):h.update(data)
            digest=h.digest()
        else:raise UnsupportedNode('special_node')
        if meta(p.lstat())!=meta(a):raise ValueError('unstable')
        result[p.relative_to(root).as_posix()]=(meta(a),digest)
    try:
        visit(root)
        return result,'ok'
    except UnsupportedNode as err:return None,err.args[0]
    except (ValueError,OSError,RuntimeError):return None,'read_fault'
def discard(p):
    # Only the newly created per-candidate child may be retired.
    assert p.name=='slot' and p.parent.parent==TMP and p.resolve()==p and p.is_dir()
    assert p.parent.resolve()==p.parent and p.parent.name.startswith('pair-')
    with tempfile.TemporaryDirectory(dir=p.parent) as tomb:
        p.rename(Path(tomb)/'used')
    assert not p.exists()

def expired(deadline):
    return deadline is not None and tick()>=deadline
def exclusive_copy(src,dst,manifest,deadline=None):
    """Plain file I/O only. Never chmod or update times on src."""
    t=tick();dirs=[]
    def fail():
        return None,dict(write_ns=tick()-t,check_ns=0,verified=False)
    assert src!=dst and src.resolve()==src and dst.parent.resolve()==dst.parent
    assert src.is_relative_to(TMP) and dst.is_relative_to(TMP)
    assert not dst.exists() and not dst.is_symlink()
    try:
        for key in sorted(manifest,key=lambda k:(len(Path(k).parts),k)):
            if expired(deadline):return fail()
            f=src/key;p=dst/key
            if Path(key).is_absolute() or '..' in Path(key).parts or f.resolve()!=f:return fail()
            meta,digest=manifest[key];mode,n,mt=meta[:3]
            if stat.S_ISDIR(mode) and digest is None:
                p.mkdir(mode=0o700);dirs.append((p,mode,mt));continue
            if not stat.S_ISREG(mode):return fail()
            with os.fdopen(os.open(f,os.O_RDONLY|os.O_NOFOLLOW),'rb') as r:
                a=os.fstat(r.fileno())
                if (a.st_mode,a.st_size,a.st_mtime_ns,a.st_ctime_ns,a.st_dev,a.st_ino,a.st_nlink)!=meta:
                    return fail()
                with p.open('xb') as w:
                    left=n
                    while left:
                        if expired(deadline):return fail()
                        part=r.read(min(left,262144))
                        if not part:return fail()
                        w.write(part);left-=len(part)
                    if r.read(1):return fail()
            os.chmod(p,stat.S_IMODE(mode));os.utime(p,ns=(mt,mt))
        for p,mode,mt in reversed(dirs):
            if expired(deadline):return fail()
            os.chmod(p,stat.S_IMODE(mode));os.utime(p,ns=(mt,mt))
    except (ValueError,OSError,RuntimeError):return fail()
    if expired(deadline):return fail()
    end=tick()
    new,why=V.scan(dst)
    oldids={q[0][4:6] for q in manifest.values()}
    ok=(why=='ok' and V.compact(new)==V.compact(manifest)
        and oldids.isdisjoint(q[0][4:6] for q in new.values()))
    ok=ok and not expired(deadline)
    return (new if ok else None),dict(write_ns=end-t,check_ns=tick()-end,verified=ok)

def precheck(S,block,data,p,mode):
    c,items,_=data;lst=[];reasons=[]
    def observe(repo):
        v,cause=source_scan(repo);lst[:]=[v];reasons.append(cause)
        return v
    fn=types.FunctionType(W.prepare.__code__,dict(W.prepare.__globals__,snapshot=observe))
    d=fn(S,block['bug'],c,items,p,'handoff' if mode=='replica' else 'fresh')
    d['scans']=reasons
    if len(set(reasons))>1:d['guard']='unstable'
    root=p.parent;seed=root/'seed';snap=None
    info=dict(status='disabled' if mode=='fresh' else 'unavailable',bytes=0,nodes=0,
              object_links=0,write_ns=0,check_ns=0,verified=False)
    if mode=='replica' and d['guard']=='clean' and not W.fault(d) and reasons==['ok','ok']:
        src=lst[0];links=sum(k[6]>1 for k,z in src.values() if z is not None)
        info.update(status='no_candidate',bytes=sum(k[1] for k,z in src.values() if z is not None),
            nodes=len(src),object_links=links)
        if W.eligible(d['states']) is not None:
            snap,details=exclusive_copy(p/'repo',seed,src)
            info.update(details);info['status']='ready' if snap else 'copy_fault'
    t=tick();discard(p)
    return d,info,snap,tick()-t
def create_private(p,snap,deadline=None):
    assert p.name=='slot' and not p.exists()
    p.mkdir(mode=0o700)
    _,r=exclusive_copy(p.parent/'seed',p/'repo',snap,deadline)
    return r
def intact(p,snap):
    return V.scan(p.parent/'seed')==(snap,'ok')
def validate_timed(S,c,item,name,p,j,proof,begin,deadline):
    log={};used=False
    class PreparationTimeout(Exception):pass
    def use(spec,root,stages,limit):
        nonlocal used
        assert limit==deadline and root==p and spec is c and stages is log and not log and not used
        if expired(deadline):raise PreparationTimeout()
        if proof is None:return S.checkout(spec,root,stages,limit)
        assert proof[0]==root and S.normal(proof[1])
        used=True
        return proof[1]
    def apply(repo,value):
        if expired(deadline):raise PreparationTimeout()
        return S.F.apply_edits(repo,value)
    x=dict(stages=log)
    validator=types.FunctionType(S.validate.__code__,dict(S.validate.__globals__,
        checkout=use,F=types.SimpleNamespace(apply_edits=apply)))
    try:
        if expired(deadline):raise PreparationTimeout()
        status=validator(c,item,name,'B3',{},j,0,[0]*5,p,x,deadline)
    except PreparationTimeout:
        assert 'apply' not in log
        status='prepare_timeout'
    end=tick()
    if status!='prepare_timeout':
        assert used==(proof is not None) and ('checkout' in log)!=used
    x.update(status=status,elapsed_ns=end-begin,proof_used=used)
    return x,end
def sanity():
    with tempfile.TemporaryDirectory(dir=TMP,prefix='pair-') as root:
        root=Path(root);p=root/'slot';repo=p/'repo'
        obj=repo/'.git'/'objects'/'file'
        obj.parent.mkdir(parents=True);origin=root/'outside'
        origin.write_bytes(b'bytes');os.link(origin,obj)
        (repo/'input').write_bytes(b'ok')
        assert V.scan(repo)[1]=='hardlink'
        os.link(origin,repo/'alias')
        assert source_scan(repo)[1]=='worktree_link'
        (repo/'alias').unlink()
        src,why=source_scan(repo);assert why=='ok'
        snap,r=exclusive_copy(repo,root/'seed',src)
        assert snap and r['verified']
        discard(p)
        assert not create_private(p,snap,tick()-1)['verified']
        discard(p)
        assert create_private(p,snap)['verified']
        obj.write_bytes(b'candidate');(repo/'artifact').touch()
        assert origin.read_bytes()==b'bytes' and intact(p,snap)
        discard(p)
        assert create_private(p,snap)['verified'] and not (repo/'artifact').exists()
        assert obj.read_bytes()==b'bytes'
        discard(p)
        (root/'seed'/'input').write_bytes(b'broken')
        assert not intact(p,snap) and not create_private(p,snap)['verified']
        discard(p)
        repo.mkdir(parents=True);(repo/'link').symlink_to('unknown')
        assert source_scan(repo)[1]=='special_node'
    print('OK immutable input, isolated template, dirty replica, corrupted seed, link rejection')
def preflight(S,blocks,inputs,checks):
    for n in ('Codec-17','Csv-1','Gson-8','JacksonCore-22'):
        j=next(i for i,v in enumerate(blocks) if v['bug']==n)
        v=blocks[j]
        a=dict(index=j,bug=n,gen=v['gen'],verified=[],intact=[],ok=False)
        checks.append(a)
        with tempfile.TemporaryDirectory(dir=TMP,prefix='pair-') as root:
            p=Path(root)/'slot';p.mkdir(mode=0o700)
            d,info,snap,_=precheck(S,v,inputs[j],p,'replica')
            a.update(scans=d['scans'],guard=d['guard'],status=info['status'],
                object_links=info['object_links'],has_eligible=W.eligible(d['states']) is not None)
            if not snap:continue
            marker=p/'repo'/'.e26-probe-marker'
            for i in range(2):
                r=create_private(p,snap)
                a['verified'].append(r['verified'] and not marker.exists())
                if i==0 and a['verified'][-1]:marker.touch(exist_ok=False)
                discard(p);a['intact'].append(intact(p,snap))
            a['ok']=a['has_eligible'] and all(a['verified']+a['intact'])
    return dict(run=RUN,utc=stamp(),checks=checks,ok=len(checks)==4 and all(x['ok'] for x in checks))
def measure(S,block,data,mode):
    c,items,name=data;now=stamp();start=tick();rows=[]
    with tempfile.TemporaryDirectory(dir=TMP,prefix='pair-') as root:
        p=Path(root)/'slot';p.mkdir(mode=0o700)
        d,info,snap,preclean=precheck(S,block,data,p,mode)
        for j,i in enumerate(block['ids']):
            begin=tick();x=dict(i=i,start_ns=begin-start,copy=None)
            if d['states'][j]=='reject':
                x.update(route='reject',status='syntax_failed',validation=None,finish_ns=tick()-start,cleanup_ns=0)
            else:
                assert not p.exists();proof=None;route='checkout'
                deadline=begin+180*10**9
                if snap is not None:
                    rec=x['copy']=create_private(p,snap,deadline)
                    if rec['verified']:
                        route='private';proof=(p,d['checkout'])
                    else:
                        discard(p);snap=None
                if proof is None:p.mkdir(mode=0o700)
                v,end=validate_timed(S,c,items[j],name,p,j,proof,begin,deadline)
                x.update(route=route,status=v['status'],validation=v,finish_ns=end-start)
                t=tick();discard(p);x['cleanup_ns']=tick()-t
                if proof is not None:
                    t=tick();rec['unchanged']=intact(p,snap);rec['post_ns']=tick()-t
                    if not rec['unchanged']:snap=None
            x['end_ns']=tick()-start;rows.append(x)
        assert not p.exists()
        release=tick();snap=None
    end=tick()
    return dict(start=now,finished=stamp(),parse=d,template=info,preclean_ns=preclean,
                release_ns=end-release,rows=rows,wall_ns=end-start,fee=block['prep']['light'])
def setup():
    S,blocks,inputs,old=V.setup()
    assert old==read(E/'sealed.json')
    S.SCRATCH=TMP
    plan=[]
    for z in old['plan']:
        assert z['arms'] in (['once','restore'],['restore','once'])
        plan.append(dict(z,arms=list(ARMS if z['arms'][0]=='once' else ARMS[::-1])))
    lock=dict(run=RUN,inputs=PINS,program={k:sha(D/k) for k in ('replicas.py','check.py','launch.sh')},
              plan=plan,empty=old['empty'],gpu=False,byte_cap=CAP,node_cap=NODES)
    return S,blocks,inputs,lock
def reconcile():
    f=D/'progress.json'
    if not f.exists():return
    z=read(f);key=z['key']
    assert z['phase']=='running' and key in {f'{j:03}_{m}' for j in range(117) for m in ARMS}
    committed=(J/(key+'.json')).is_file()
    events=D/'incidents';events.mkdir(mode=0o700,exist_ok=True)
    assert events.resolve()==events
    if not any(read(p)['session']==z['session'] for p in events.glob(key+'_*.json')):
        j=int(key[:3]);b=read(D/'sealed.json')['plan'][j];m=key[4:]
        save(events/(key+'_'+str(tick())+'.json'),
             dict(run=RUN,session=z['session'],index=j,arm=m,order=b['arms'].index(m),
                  bug=b['bug'],gen=b['gen'],utc=stamp(),error='BetweenArms' if committed else 'UncommittedArm',frames=[]))
def main(mode):
    TMP.mkdir(mode=0o700,exist_ok=True)
    assert not (D/'finished.json').exists() and TMP.resolve()==TMP
    reconcile()
    assert not any(TMP.iterdir())
    for p in (D/'incidents').glob('*.json'):
        if not p.with_suffix('.reviewed').is_file() or p.with_suffix('.reviewed').read_text().strip()!=sha(p):
            raise SystemExit('manual incident review required')
    S,blocks,inputs,lock=setup()
    if mode=='prepare':
        assert not (D/'sealed.json').exists() and not (D/'preflight.json').exists()
        checks=[]
        try:
            sanity();S.sanity()
            trial=preflight(S,blocks,inputs,checks)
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
        print('READY',RUN,stamp(),len(inputs),sum(len(b['ids']) for b in blocks),flush=True)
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
                assert [v['i'] for v in done['rows']]==b['ids']
                assert 0<done['rows'][-1]['finish_ns']<=done['wall_ns'] and done['finished']
                continue
            save(D/'progress.json',dict(session=session,phase='running',key=key,utc=stamp()),True)
            print('START',key,stamp(),flush=True)
            try:
                row=measure(S,blocks[j],inputs[j],m)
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
