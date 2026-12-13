from common import *
import fcntl,traceback
def stage(name,args,large=False,cpu=False):
    folder=ROOT/'logs';folder.mkdir(exist_ok=True)
    done=folder/(name+'-complete.json')
    if done.exists():return True
    for attempt in [1,2,3]:
        choice=placement(large,attempt) if not cpu else dict(cuda='',reserve_gib=3)
        env=dict(os.environ,CUDA_VISIBLE_DEVICES=choice['cuda'],BUDGET_RESERVE=str(choice['reserve_gib']))
        path=folder/(name+'-'+str(time.time_ns())+'.log');begin=time.monotonic()
        with path.open('w') as log:
            p=subprocess.Popen([PY,'-u']+args,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
            row=dict(stage=name,args=args,attempt=attempt,utc=now(),pid=p.pid,resource=choice,log=path.name)
            save(ROOT/'status.json',dict(phase='running',supervisor=os.getpid(),**row));event('launch',details=row)
            rc=p.wait()
        row.update(returncode=rc,elapsed=time.monotonic()-begin,end=now())
        save(path.with_suffix('.json'),row)
        if rc==0:save(done,row);event('complete',name=name,elapsed=row['elapsed']);return True
        tail=path.read_text(errors='replace')[-3500:]
        save(folder/(name+'-last-failure.json'),dict(**row,tail=tail))
        event('failure',name=name,returncode=rc,attempt=attempt)
        if not (rc in [-9,137] or any(s in tail.lower() for s in ['out of memory','cuda error','temporarily unavailable','cannot allocate memory','timed out','connection reset','cublas_status'])):break
    return False
def run():
    lock=(ROOT/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    verify();assert read(ROOT/'preflight.json')['passed']
    assert read(ROOT/'registration.json')['sha']
    errors=[]
    def execute(name,args,**kw):
        success=stage(name,args,**kw)
        if not success:errors.append(name)
        return success
    trained=execute('training',['train.py'])
    execute('apostle',['external.py'])
    if trained:execute('historical-replay',['evaluate.py','historical'])
    ready=execute('transfer-controls',['transfer.py','controls'],cpu=True)
    pools=[]
    if ready:
        for n in ['0','1']:
            if execute('generation-'+n,['transfer.py','generate',n],large=True):
                if execute('validation-'+n,['transfer.py','validate',n],cpu=True):
                    pools.append(n)
                    if trained:execute('replay-'+n,['evaluate.py',n])
    if trained:
        while True:
            s=read(OLD/'status.json');pid=s.get('pid')
            if s['phase']!='running' or not pid:break
            try:
                if (Path('/proc')/str(pid)/'cwd').resolve()!=OLD:break
            except OSError:break
            save(ROOT/'status.json',dict(phase='queued_for_serial_timing',supervisor=os.getpid(),utc=now(),previous_completed=s['completed'],errors=errors))
            time.sleep(60)
        for n in pools+['historical']:
            for deployment in ['cold','resident']:
                execute('live-'+n+'-'+deployment,['live.py',n,deployment])
    save(ROOT/'status.json',dict(phase='complete' if not errors else 'partial',errors=errors,utc=now(),supervisor=os.getpid()))
if __name__=='__main__':
    try:run()
    except Exception:
        save(ROOT/'supervisor-error.json',dict(utc=now(),traceback=traceback.format_exc()));raise
