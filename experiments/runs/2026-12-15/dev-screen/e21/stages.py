"""Server only. Read just the locked development requests. Never save code or diagnostics."""
from protocol import *
import fcntl,re,signal,subprocess,tempfile,traceback,shutil
sys.path.insert(0,str(ROOT/'e7'))
import syntax as syn
F=syn.F
C=syn.common
X=ROOT.parent/'expanded-validation-20261214'
TOOLS=C.HOME/'tools/defects4j/framework'
exe=TOOLS/'bin/defects4j'
F.ENV.update(JAVA_TOOL_OPTIONS='-Djava.awt.headless=true -Xmx2g -XX:ActiveProcessorCount=1 -XX:+UseSerialGC',
             CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
JOBS=D/'jobs'
SCRATCH=D/'scratch'
def material(block,r):
    b=block['bug'];g=block['gen'];gen=G.index(g)
    assert project(b) in P and re.fullmatch('[A-Za-z]+-[0-9]+',b)
    c=read(C.NEW/'roster'/(b+'.json'))
    assert c['project']+'-'+c['bug']==b and c['harness']=='2.0.1/java8'
    resolved=shutil.which(c['executable'],path=F.ENV['PATH'])
    assert resolved and Path(resolved).resolve()==exe.resolve() and exe.resolve().is_relative_to(C.HOME.resolve())
    prior=read(ROOT/'e1/lock.json');idx=prior['blocks'];parts=read(X/'blocks.json')
    j,=[j for j in idx if b in parts[j]]
    jobs=read(X/'experiment_queue'/'20261214T103102Z'/'queue_state.json')['jobs']
    h=''.join(jobs[f'{op}-{gen}-{i}']['sha256'] for i in idx for op in ('predict','validate'))
    assert hashlib.sha256(h.encode()).hexdigest()==prior['input_hash'][g]
    root=X/'pools'/C.GEN[gen];pred=root/'predictions'/f'{j}.jsonl'
    assert sha(pred)==jobs[f'predict-{gen}-{j}']['sha256']
    scores={v['arm']:v['audit']['scores'] for v in map(json.loads,pred.read_bytes().splitlines()) if v['defect']==b}
    ids=sorted(scores['light'])
    assert ids==sorted(read(root/'generation'/(b+'.json'))['ids'])
    for m in ('light','light_cost','multi','generation'):
        assert [scores[m][i] for i in ids]==(r[m] if m=='generation' else r[m]['score'])
    items=[]
    for k in block['ids']:
        i=ids[k];f=root/'spool'/(i+'.json')
        assert f.resolve().is_relative_to((root/'spool').resolve())
        v=read(f)
        assert v['defect']==b and v['id']==i and v['regions']==c['regions']
        assert F.digest(json.dumps([b,v['replacements']],ensure_ascii=True))==i
        assert v['gen_score']==scores['generation'][i]
        assert all(not Path(x['file']).is_absolute() and '..' not in Path(x['file']).parts for x in v['regions'])
        items.append(dict(regions=v['regions'],replacements=v['replacements']))
    file=TOOLS/'projects'/project(b)/'trigger_tests'/c['bug']
    try:
        contents=file.read_text(encoding='utf8')
    except (OSError,UnicodeError):
        contents=''
    names=sorted(set(re.findall(r'^--- ([A-Za-z0-9_.$]+::[A-Za-z0-9_$]+)\s*$',contents,re.M)))
    return c,items,names[0] if names else None
def compiler_evidence(data):
    fail=re.search(rb'[.]java:[0-9]+:(?:[0-9]+:)?\s*(?:error:|compiler[.]err[.])',data)
    infra=re.search(rb'outofmemoryerror|no space left|unable to create native thread|cannot allocate memory|permission denied|could not resolve dependencies|java[.]lang[.]stackoverflowerror',data,re.I)
    return bool(fail and not infra)
def runstep(log,key,cmd,cwd,end):
    t=tick();left=(end-t)/NS;rc=None;counts=[];timeout=left<=0;evidence=False
    if not timeout:
        with tempfile.TemporaryFile(dir=SCRATCH) as buf:
            proc=subprocess.Popen(cmd,cwd=cwd,env=F.ENV,stdout=buf,stderr=subprocess.STDOUT,start_new_session=True)
            try:rc=proc.wait(timeout=max(0,(end-tick())/NS))
            except subprocess.TimeoutExpired:
                timeout=True
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                rc=proc.wait()
            if key=='compile' and rc:
                buf.seek(0);evidence=compiler_evidence(buf.read())
            if key in ('trigger','full'):
                buf.seek(0);counts=F.FAILURES.findall(buf.read().decode(errors='replace'))
    v=dict(ns=tick()-t,returncode=rc,timeout=timeout or tick()>end,
           failures=int(counts[-1]) if counts else None)
    if key=='compile':v['diagnostic']=evidence
    log[key]=v
    return v
def checkout(c,p,stages,end):
    return runstep(stages,'checkout',F.checkout_command(str(exe),c,'b',p/'repo'),p,end)
def preparse(b,c,items):
    start=tick();stages={}
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        p=Path(tmp);z=checkout(c,p,stages,start+120*NS)
        if z['timeout'] or z['returncode']!=0:
            state,why={},'parse_checkout'
        else:
            try:state,why=syn.diagnose(b,p/'repo',items,list(range(len(items))))
            except (ValueError,OSError,subprocess.SubprocessError):state,why={},'parse_unavailable'
        vals=[state.get('states',{}).get(i,why) for i in range(len(items))]
        assert len(vals)==len(items)
        t=tick()
    return dict(states=vals,ns=tick()-start,cleanup_ns=tick()-t,checkout=stages['checkout'],
                java_ns=state.get('jvm_ns',0),config=why)
def normal(z):return z['returncode']==0 and not z['timeout']
def test_ok(z):return normal(z) and z['failures'] is not None
def validate(c,item,name,m,path,j,T,hist,p,x,end):
    repo=p/'repo';log=x['stages'];z=checkout(c,p,log,end)
    if z['timeout']:return 'checkout_timeout'
    assert normal(z),'checkout'
    assert all((repo/v['file']).resolve().is_relative_to(repo.resolve()) for v in item['regions'])
    t=tick();F.apply_edits(repo,item);log['apply']=dict(ns=tick()-t)
    z=runstep(log,'compile',[exe,'compile'],repo,end)
    if z['timeout']:return 'compile_timeout'
    if not normal(z):
        return 'compile_failed' if z['diagnostic'] and z['returncode']==1 else 'compile_unconfirmed'
    t=tick();a=x['decision']=trigger(m,path,j,T,hist);x['decision_ns']=tick()-t
    if a['use'] and not name:x['trigger_state']='unavailable'
    if a['use'] and name:
        z=runstep(log,'trigger',[exe,'test','-t',name],repo,end)
        if z['timeout']:return 'trigger_timeout'
        x['trigger_state']='fallback'
        if test_ok(z):
            if z['failures']==0:x['trigger_state']='pass'
            else:
                path_fail=repo/'failing_tests'
                try:
                    hit=z['failures']==1 and path_fail.is_file() and ('--- '+name) in path_fail.read_text(encoding='utf8').splitlines()
                except (OSError,UnicodeError):
                    hit=False
                if hit:
                    x['trigger_state']='fail';return 'trigger_failed'
    z=runstep(log,'full',[exe,'test'],repo,end)
    if z['timeout']:return 'full_timeout'
    assert test_ok(z),'full_harness'
    return 'tests_failed' if z['failures'] else 'passed'
def measure(block,m,inputs,r,model):
    c,items,name=inputs;started=stamp();b=block['bug']
    score=expense(block,m)
    start=tick();path=route(m,r,block['ids'],model);inference=tick()-start
    diag=preparse(b,c,items) if path['parse'] else None
    hist=[0]*5;rows=[]
    for j,i in enumerate(block['ids']):
        t=tick();x=dict(i=i,stages={},start_ns=t-start)
        if diag and diag['states'][j]=='reject':
            status='syntax_failed';finished=tick()
        else:
            with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
                status=validate(c,items[j],name,m,path,j,model['T'],hist,Path(tmp),x,t+180*NS)
                finished=tick()
            x['cleanup_ns']=tick()-finished
        x['status']=status;x['finish_ns']=finished-start
        update(hist,x);x['end_ns']=tick()-start;rows.append(x)
    dt=tick()-start
    return dict(run=RUN,bug=b,gen=block['gen'],arm=m,start=started,finished=stamp(),
        trigger_available=bool(name),score=score,route=path,risk_ns=inference,parse=diag,rows=rows,wall_ns=dt,total=dt/NS+score)
def sanity():
    assert __debug__ and os.getenv('CUDA_VISIBLE_DEVICES')=='' and len(os.sched_getaffinity(0))==1
    check(ROOT,PIN);check(ROOT/'e7/bin',read(ROOT/'e7/lock.json')['binaries'])
    assert compiler_evidence(b'[javac] Test.java:12: error: unexpected')
    assert not compiler_evidence(b'BUILD FAILED') and not compiler_evidence(b'Test.java:1: error: No space left')
    assert syn.run_java('1.7',['class Foo {}','class Foo { int x = ; }'])[0]=='ok'
    assert syn.run_java('1.7',['class Foo { int x = ; }'])[0].startswith('error:')
    f={'fail':[.9]};h=[0,0,0,0,0]
    assert trigger('B4',f,0,10,h)['use']
    update(h,dict(stages={'trigger':{'ns':5*NS},'full':{'ns':9*NS}},trigger_state='pass',status='passed'))
    assert not trigger('B4',f,0,10,h)['use'] and trigger('L0',f,0,10,h)['use']
    assert trigger('B2',{},0,1,h)['use'] and not trigger('B0',{},0,1,h)['use']
    assert expense({'prep':{'light_cost':2,'light':1,'multi':4}},'Ours')==6
    assert expense({'prep':{'light_cost':2,'light':1,'multi':4}},'B4')==2
    assert [trigger(m,{},0,1,h)['use'] for m in ('B0','B3')]==[False,True]
    print('OK synthetic syntax positive, negative, fixed routes and feedback')
def run(start_only):
    raw,lock,models=preflight()
    check(ROOT/'e7/bin',read(ROOT/'e7/lock.json')['binaries'])
    assert sha(Path(F.__file__))==read(ROOT/'e6/lock.json')['evaluator']
    assert not (D/'finished.json').exists()
    all_data=[]
    for v in lock['blocks']:
        all_data.append(material(v,raw[v['gen']][v['bug']]))
    print('READY',RUN,stamp(),'117 pools x 4 methods, 878 requests, no trigger:',sum(not a[2] for a in all_data),flush=True)
    if start_only:return
    JOBS.mkdir(exist_ok=True);SCRATCH.mkdir(exist_ok=True,mode=0o700)
    for t,v in enumerate(lock['blocks']):
        b=v['bug'];g=v['gen']
        for m in v['methods']:
            key=f'{t:02d}_{m}';k='jobs/'+key+'.json'
            if (D/k).is_file():
                r=read(D/k)
                assert (r['run'],r['arm'],r['bug'],r['gen'])==(RUN,m,b,g) and [a['i'] for a in r['rows']]==v['ids']
                continue
            save('progress.json',dict(phase='running',job=key,start=stamp(),pid=os.getpid()),True)
            print('START',key,b,g,stamp(),flush=True)
            row=measure(v,m,all_data[t],raw[g][b],models[g][project(b)])
            save(k,row)
            print('DONE',key,stamp(),flush=True)
    files={p.name:sha(p) for p in sorted(JOBS.glob('*.json'))}
    assert len(files)==468
    save('finished.json',dict(run=RUN,finished=stamp(),jobs=files))
    save('progress.json',dict(phase='measured',finished=stamp()),True)
if __name__=='__main__':
    with (D/'process.local').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            if sys.argv[1:]==['sanity']:sanity()
            elif sys.argv[1:] in (['prepare'],['run']):run(sys.argv[1]=='prepare')
            else:raise ValueError('bad subcommand')
        except Exception as e:
            print('ERROR',stamp(),type(e).__name__,[(Path(x.filename).name,x.lineno,x.name) for x in traceback.extract_tb(e.__traceback__)],flush=True)
            sys.exit(1)
