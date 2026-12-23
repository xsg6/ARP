"""E28 runner. Never mutate previous experiments. No post-run labels here."""
from pathlib import Path
from time import perf_counter_ns as tick
import os, sys, json, traceback, shutil, subprocess
from cohort import ROOT,OLD,sha,read,verify,census,counts
D=ROOT/'e28'
J=D/'jobs'; TMP=D/'scratch'; I=D/'incidents'
RUN='run_20261223_f982e32f'
stamp=lambda:__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
def safe_err(exc):
    return dict(error=type(exc).__name__,frames=[[Path(f.filename).name,f.lineno,f.name] for f in traceback.extract_tb(exc.__traceback__)])
def write(path,data,replace=False):
    assert path.parent.resolve()==path.parent and not path.is_symlink()
    if not replace:assert not path.exists()
    p=path.with_suffix('.pending')
    with p.open('xb') as f:
        f.write((json.dumps(data,separators=(',',':'),allow_nan=False)+'\n').encode())
        f.flush();os.fsync(f.fileno())
    if not replace:assert not path.exists()
    os.replace(p,path)
def check_sequence(plan):
    for j,b in enumerate(plan):
        assert j==b['index'] and sorted(b['arms'])==['B0','B3']
        for i,m in enumerate(b['arms']):
            key=f'{j:03d}_{m}'
            ident=dict(run=RUN,index=j,source=b['source'],bug=b['bug'],gen=b['gen'],k=b['k'],arm=m,order=i)
            yield key,ident,b
def validate_saved(lock):
    missing=False;seen=set()
    for key,ident,b in check_sequence(lock['plan']):
        p=J/(key+'.json')
        if not p.is_file():missing=True;continue
        assert not missing and not p.is_symlink()
        o=read(p)
        assert all(o[k]==v for k,v in ident.items())
        assert [r['i'] for r in o['rows']]==b['orders']['light'] and o['fee']==b['fee']['light']
        assert o['session'] and o['wall_ns']>0
        seen.add(p.name)
    assert seen=={p.name for p in J.glob('*.json')}
    return seen
def check_interrupt():
    p=D/'progress.json'
    if p.exists():
        x=read(p);assert x['phase']=='running'
        key=x['key'];assert key in {k for k,_,b in check_sequence(read(D/'sealed.json')['plan'])}
        if not any(read(q)['session']==x['session'] for q in I.glob(key+'_*.json')):
            err='AfterCommit' if (J/(key+'.json')).is_file() else 'UncommittedArm'
            write(I/(key+'_'+str(tick())+'.json'),dict(**x,detected=stamp(),error=err))
    for q in I.glob('*.json'):
        review=q.with_suffix('.reviewed')
        if not review.is_file() or review.read_text().strip()!=sha(q):
            raise SystemExit('review incident before resuming')
    assert not any(TMP.iterdir()) and not list(D.glob('*.pending')) and not list(J.glob('*.pending'))
def main(mode):
    assert mode in ('prepare','run') and not (D/'finished.json').exists()
    verify()
    assert Path(__file__).resolve()==D/'run.py' and os.sched_getaffinity(0)=={34}
    for p in (J,TMP,I):
        p.mkdir(mode=0o700,exist_ok=True)
        assert p.resolve()==p
    if mode=='prepare':
        assert not (D/'sealed.json').exists() and not (D/'progress.json').exists() and not list(J.iterdir())
    else:check_interrupt()
    sys.path.insert(0,str(OLD))
    import trial as T
    assert T.D==OLD and T.S.ROOT==ROOT
    T.TMP=T.S.SCRATCH=TMP
    assert T.S.F.ENV['CUDA_VISIBLE_DEVICES']==''
    assert sha(T.S.exe)=='651c16f5c1d3c9bea4f58ef1f6447c02cef3da876bcb2ad8e1fe46a4047d2eeb'
    assert sha(T.S.TOOLS/'bin/d4j/d4j-test')=='14831ed8e63844b8101d38382e033d72633c8c1bc088344e1837c9298f287333'
    T.S.check(ROOT/'e7/bin',read(ROOT/'e7/lock.json')['binaries'])
    fees=[]
    # Importing the original parser also imports common.fullsuite(), whose
    # default JVM options differ from the E27 one-core configuration.
    saved_env=T.S.F.ENV.copy()
    lock,inputs=census(fees)
    T.S.F.ENV.clear()
    T.S.F.ENV.update(saved_env)
    assert 'ActiveProcessorCount=1' in T.S.F.ENV['JAVA_TOOL_OPTIONS'] and '+UseSerialGC' in T.S.F.ENV['JAVA_TOOL_OPTIONS']
    assert lock['raw_digest']=='f982e32f1f0710828ace3d563fbfc888137613416479e020e0709ca0ebc8edac'
    assert len(lock['plan'])==246 and sum(len(v['orders']['light']) for v in lock['plan'])==2040
    for c,items,names in inputs.values():
        assert Path(shutil.which(c['executable'],path=T.S.F.ENV['PATH'])).resolve()==T.S.exe.resolve()
    files=['PLAN.md','cohort.py','run.py','smoke.py','launch.sh','report.py']
    lock.update(program={k:sha(D/k) for k in files},run=RUN,counts=counts(lock),gpu=False)
    assert T.final_metadata(lock)=={b:{k:v[k] for k in ('trigger_sha','relevant_sha')} for b,v in lock['metadata'].items()}
    if mode=='prepare':
        checks=[]
        try:
            # Four original buggy checkouts, without candidate edits. No old trial driver is invoked.
            probes=[next(i for i in inputs if lock['cases'][i]['bug']==bug)
                    for bug in ('Codec-17','Csv-1','Gson-8','JacksonCore-22')]
            smoke=dict(plan=[dict(index=i,bug=lock['cases'][i]['bug']) for i in probes])
            result=T.preflight(inputs,smoke,checks)
            assert result['ok'] and not any(TMP.iterdir())
        except BaseException as exc:
            write(D/('failed-preflight-'+str(tick())+'.json'),dict(run=RUN,utc=stamp(),checks=checks,ok=False,**safe_err(exc)))
            raise
        result.update(run=RUN)
        write(D/'preflight.json',result)
        write(D/'score_ns.json',fees)
    assert read(D/'preflight.json')['ok'] and read(D/'preflight.json')['run']==RUN
    lock['preflight']=sha(D/'preflight.json')
    lock['score_ns']=sha(D/'score_ns.json')
    recorded=read(D/'score_ns.json')
    for b in lock['plan']:
        cost=recorded[b['source']][str(b['k'])]
        assert cost>0
        b['fee']=dict(light=cost/1e9)
    if mode=='prepare':
        assert lock==json.loads(json.dumps(lock,allow_nan=False))
        write(D/'sealed.json',lock)
        assert lock==read(D/'sealed.json')
        print('FROZEN',RUN,stamp(),len(lock['plan']),sha(D/'sealed.json'))
        return
    assert lock==read(D/'sealed.json')
    prior=validate_saved(lock)
    session=stamp()
    print('SESSION',session,'saved',len(prior),'serial',os.nice(0),'gpu off')
    for key,ident,b in check_sequence(lock['plan']):
        p=J/(key+'.json')
        if p.name in prior:continue
        state=dict(**ident,key=key,session=session,phase='running',utc=stamp(),pid=os.getpid())
        write(D/'progress.json',state,True)
        try:
            result=T.measure(b,inputs[b['source']],ident['arm'])
            assert [r['i'] for r in result['rows']]==b['orders']['light']
            write(p,dict(**ident,session=session,**result))
        except BaseException as exc:
            write(I/(key+'_'+str(tick())+'.json'),dict(**state,detected=stamp(),**safe_err(exc)))
            raise
        print('DONE',key,stamp(),flush=True)
    files=validate_saved(lock)
    assert len(files)==2*len(lock['plan']) and not any(TMP.iterdir())
    write(D/'finished.json',dict(run=RUN,finished=stamp(),seal=sha(D/'sealed.json'),metadata=T.final_metadata(lock),
                                 jobs={f:sha(J/f) for f in sorted(files)}))
    write(D/'progress.json',dict(phase='measured',run=RUN,utc=stamp(),session=session),True)
if __name__=='__main__':
    try:main(sys.argv[1])
    except Exception as exc:
        print('ERROR',stamp(),safe_err(exc),flush=True)
        sys.exit(1)
