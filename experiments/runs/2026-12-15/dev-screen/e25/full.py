"""E25. Isolated development runs. No source, paths or raw diagnostics exported."""
import hashlib,json,os,stat,sys,tempfile,traceback,types
from pathlib import Path
from time import perf_counter_ns as tick
if not __debug__:raise SystemExit('optimized Python disabled')
D=Path(__file__).resolve().parent
R=D.parent
E=R/'e24'
RUN='run_20261219_fac84dc1'
PINS={
 'PLAN.md':'eb46c5d1c801cc5d01a169b24bd67e408c06aa4eeaf0716306e64ac6128b2aaa',
 '../e24/worker.py':'160adf9fd6e56d615394da5b6fae761962cc8445d3d71e2fcf0a359c4c233e86',
 '../e24/sealed.json':'aea6686b2a285e3463fee5beed573b06ea61a290c59040c52bfc1e31314e2db6',
 '../e21/finished.json':'9fc12828929cf3d5cc0f1e0128d5af90120bc929586545444730ca83a495e8a9',
 '../e21/summary.json':'a8da4af59abb1916a9e0d885e283542fc081e375b5f849d3f4ae97900c47654a'}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
assert all(sha(D/k)==h for k,h in PINS.items() if not k.startswith('../e21/'))
sys.path.insert(0,str(E))
import worker as W
assert W.D==E
stamp=W.stamp
save=W.save
TMP=D/'scratch';J=D/'jobs'
ARMS=('once','restore')
CAP=256*1024*1024
NODES=50000

class UnsupportedNode(Exception):pass
def scan(root):
    result={}
    def meta(a):
        return a.st_mode,a.st_size,a.st_mtime_ns,a.st_ctime_ns,a.st_dev,a.st_ino,a.st_nlink
    def visit(p):
        a=p.lstat()
        if a.st_mode&0o7000:raise UnsupportedNode('special_mode')
        if stat.S_ISDIR(a.st_mode):
            for child in p.iterdir():visit(child)
            digest=None
        elif stat.S_ISREG(a.st_mode):
            if a.st_nlink!=1:raise UnsupportedNode('hardlink')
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
def compact(snap):
    if not snap:return None
    return {k:(z[0],z[2],None if data is None else z[1],data) for k,(z,data) in snap.items()}
def capture(repo,snap,cap=CAP):
    # The snapshot is from the guarded precheck, before applying any patch.
    if not snap:return None,'no_snapshot'
    if len(snap)>NODES or sum(z[1] for z,v in snap.values() if v is not None)>cap:
        return None,'limit'
    target=compact(snap);content={};used=0
    try:
        for key,(mode,mt,n,h) in target.items():
            p=repo/key
            if p.resolve()!=p or not p.is_relative_to(repo) or '..' in Path(key).parts or Path(key).is_absolute():
                return None,'unsafe'
            if mode&0o7000 or (h is None and not stat.S_ISDIR(mode)) or (h is not None and not stat.S_ISREG(mode)):
                return None,'unsafe'
            if h is None:continue
            with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
                a=os.fstat(f.fileno())
                if a.st_size!=n or a.st_mode!=mode or a.st_mtime_ns!=mt:return None,'capture_fault'
                value=f.read(n+1)
            if len(value)!=n or hashlib.sha256(value).digest()!=h:return None,'capture_fault'
            used+=n;content[key]=value
        if scan(repo)[0]!=snap:return None,'capture_fault'
        return (target,content,used),'ready'
    except (OSError,ValueError,RuntimeError):return None,'capture_fault'
def materialize(repo,image):
    target,content,_=image
    assert repo.parent.resolve()==repo.parent and not repo.exists() and not repo.is_symlink()
    # The full original paths have already been restricted to this private tree.
    dirs=[];t=tick()
    try:
        for key in sorted(target,key=lambda k:(len(Path(k).parts),k)):
            p=repo/key;mode,mt,n,h=target[key]
            if Path(key).is_absolute() or '..' in Path(key).parts or not p.is_relative_to(repo):
                raise ValueError('unsafe entry')
            if h is None:
                p.mkdir(mode=0o700);dirs.append((p,mode,mt))
            else:
                with p.open('xb') as f:f.write(content[key])
                os.chmod(p,stat.S_IMODE(mode))
                os.utime(p,ns=(mt,mt))
        for p,mode,mt in reversed(dirs):
            os.chmod(p,stat.S_IMODE(mode))
            os.utime(p,ns=(mt,mt))
    except (ValueError,OSError):
        return dict(write_ns=tick()-t,check_ns=0,verified=False)
    end=tick();ok=compact(scan(repo)[0])==target
    return dict(write_ns=end-t,check_ns=tick()-end,verified=ok)
def discard(p):
    # Only the newly created per-candidate child may be retired.
    assert p.name=='slot' and p.parent.parent==TMP and p.resolve()==p and p.is_dir()
    assert p.parent.resolve()==p.parent and p.parent.name.startswith('pair-')
    with tempfile.TemporaryDirectory(dir=p.parent) as tomb:
        p.rename(Path(tomb)/'used')
    assert not p.exists()
def sanity():
    with tempfile.TemporaryDirectory(dir=TMP,prefix='pair-') as root:
        p=Path(root)/'slot';p.mkdir()
        repo=p/'repo';(repo/'nested').mkdir(parents=True)
        f=repo/'nested'/'data';f.write_bytes(b'original value')
        q=repo/'empty';q.write_bytes(b'')
        assert scan(repo/'missing')==(None,'read_fault')
        snap,code=scan(repo)
        assert code=='ok'
        assert capture(repo,snap,1)==(None,'limit')
        image,state=capture(repo,snap)
        assert state=='ready'
        f.write_bytes(b'modified')
        assert capture(repo,snap)[1]=='capture_fault'
        (repo/'generated').write_text('build')
        discard(p)
        for j in range(2):
            p.mkdir()
            assert materialize(repo,image)['verified'] and not (repo/'generated').exists()
            assert f.read_bytes()==b'original value'
            f.write_bytes(b'modified again')
            discard(p)
        p.mkdir()
        bad=dict(image[1]);bad['nested/data']=b'X'
        assert not materialize(repo,(image[0],bad,0))['verified']
        discard(p);p.mkdir();repo.mkdir()
        (repo/'link').symlink_to('missing')
        assert scan(repo)==(None,'special_node')
        discard(p);p.mkdir();repo.mkdir()
        q.write_bytes(b'test')
        os.link(q,repo/'second')
        assert scan(repo)==(None,'hardlink')
        discard(p);p.mkdir();repo.mkdir()
        q.write_bytes(b'test');os.chmod(q,0o1755)
        assert scan(repo)==(None,'special_mode')
    print('OK repeated restoration, contamination, corrupted image, size cap and link',flush=True)

def precheck(S,b,c,items,p,mode):
    # Use the same two E24 integrity scans in both arms.
    last=[];reasons=[]
    def observed(repo):
        v,reason=scan(repo)
        reasons.append(reason)
        last[:]=[v]
        return v
    fn=types.FunctionType(W.prepare.__code__,dict(W.prepare.__globals__,snapshot=observed))
    d=fn(S,b,c,items,p,'handoff')
    d['scans']=reasons
    if len(set(reasons))>1:d['guard']='unstable'
    use=W.allow(d) and reasons==['ok','ok']
    first=W.eligible(d['states'])
    n=sum(v!='reject' for v in d['states'])
    image=None;state='not_needed';t=tick()
    if mode=='restore' and n>1:
        if use:image,state=capture(p/'repo',last[0])
        else:state='no_snapshot'
    size=image[2] if image else 0
    nodes=len(image[0]) if image else 0
    info=dict(status=state,bytes=size,nodes=nodes,ns=tick()-t)
    if state in ('capture_fault','unsafe'):use=False
    return d,first,use,image,info
def measure(S,block,data,mode):
    c,items,name=data
    now=stamp();start=tick();rows=[]
    with tempfile.TemporaryDirectory(dir=TMP,prefix='pair-') as root:
        p=Path(root)/'slot';p.mkdir(mode=0o700)
        d,first,use,image,info=precheck(S,block['bug'],c,items,p,mode)
        t=tick()
        if not use:discard(p)
        preclean=tick()-t
        for j,i in enumerate(block['ids']):
            begin=tick();x=dict(i=i,start_ns=begin-start,recovery=None)
            if d['states'][j]=='reject':
                x.update(route='reject',status='syntax_failed',validation=None,finish_ns=tick()-start,cleanup_ns=0)
            else:
                proof=None
                if use and j==first:
                    route='handoff'
                    proof=(p,d['checkout'])
                else:
                    assert not p.exists()
                    p.mkdir(mode=0o700)
                    route='checkout'
                    if image is not None:
                        m=x['recovery']=materialize(p/'repo',image)
                        if m['verified']:
                            route='restored'
                            proof=(p,d['checkout'])
                        else:
                            discard(p);p.mkdir(mode=0o700)
                            image=None
                v,end=W.validate(S,c,items[j],name,p,j,proof,begin)
                x.update(route=route,status=v['status'],validation=v,finish_ns=end-start)
                t=tick();discard(p);x['cleanup_ns']=tick()-t
            x['end_ns']=tick()-start;rows.append(x)
        assert not p.exists() and not any(Path(root).iterdir())
        release=tick();image=None
    end=tick()
    return dict(start=now,finished=stamp(),parse=d,image=info,preclean_ns=preclean,
        release_ns=end-release,rows=rows,wall_ns=end-start,fee=block['prep']['light'])

def setup():
    S,blocks,inputs,old=W.setup()
    assert old==read(E/'sealed.json')
    S.SCRATCH=TMP
    plan=[]
    for z in old['plan']:
        assert z['arms'] in (['fresh','handoff'],['handoff','fresh'])
        plan.append(dict(z,arms=list(ARMS if z['arms'][0]=='fresh' else ARMS[::-1])))
    lock=dict(run=RUN,inputs=PINS,program={k:sha(D/k) for k in ('full.py','check.py','launch.sh')},
              plan=plan,empty=old['empty'],gpu=False,byte_cap=CAP,node_cap=NODES)
    return S,blocks,inputs,lock
def reconcile():
    f=D/'progress.json'
    if not f.exists():return
    z=read(f);key=z['key']
    assert z['phase']=='running' and key in {f'{j:03}_{m}' for j in range(117) for m in ARMS}
    if (J/(key+'.json')).exists():return
    events=D/'incidents';events.mkdir(mode=0o700,exist_ok=True)
    assert events.resolve()==events
    if not any(read(p)['session']==z['session'] for p in events.glob(key+'_*.json')):
        j=int(key[:3]);b=read(D/'sealed.json')['plan'][j];m=key[4:]
        save(events/(key+'_'+str(tick())+'.json'),
             dict(run=RUN,session=z['session'],index=j,arm=m,order=b['arms'].index(m),
                  bug=b['bug'],gen=b['gen'],utc=stamp(),error='UncommittedArm',frames=[]))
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
