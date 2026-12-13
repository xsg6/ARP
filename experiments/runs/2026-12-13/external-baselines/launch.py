from expdata import *
import subprocess,fcntl

def task(key,args,need):
    folder=HERE/'logs';folder.mkdir(exist_ok=True)
    lock=(folder/(key+'.lock')).open('a')
    fcntl.flock(lock,fcntl.LOCK_NB|fcntl.LOCK_EX)
    done=folder/(key+'.done.json')
    if done.exists():return
    excluded=set()
    for retry in range(4):
        avail=[g for g in gpu() if g['free']>=need and g['index'] not in excluded]
        pick=avail[0] if avail and retry<3 else None
        env=dict(os.environ,CUDA_VISIBLE_DEVICES=pick['uuid'] if pick else '',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false',HF_HUB_OFFLINE='1',PYTHONHASHSEED='20261213')
        if pick:excluded.add(pick['index'])
        log=folder/f'{key}-{time.time_ns()}.log'
        start=time.monotonic()
        with log.open('w') as f:
            p=subprocess.Popen([sys.executable,'-u']+args,env=env,cwd=HERE,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
            item=dict(utc=now(),pid=p.pid,command=args,device=pick,log=log.name,retry=retry)
            save(folder/(key+'.status.json'),item);record('started',job=key,process=item)
            rc=p.wait()
        item.update(end=now(),seconds=time.monotonic()-start,rc=rc)
        save(log.with_suffix('.json'),item);save(folder/(key+'.status.json'),item)
        if rc==0:
            save(done,item);record('finished',job=key,seconds=item['seconds']);return
        tail=log.read_text(errors='replace')[-2400:]
        record('failed',job=key,rc=rc,log=log.name)
        if not pick or not (rc in (-9,137) or any(z in tail.lower() for z in ['cuda','out of memory','cublas','temporarily unavailable'])):break
    raise RuntimeError(key+' failed: '+str(log))
if __name__=='__main__':
    job=sys.argv[1]
    if job=='retrieve':task(job,['retrieve.py'],3500)
    elif job=='entropy':task(job+'-'+sys.argv[2],['entropy.py',sys.argv[2]],6500)
    elif job=='compass':task(job,['matched.py'],7800)
    else:raise ValueError(job)
