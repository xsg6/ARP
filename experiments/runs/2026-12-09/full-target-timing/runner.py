from common import *
import signal,shutil,fcntl,traceback

def combined_result(attempts):
    result=dict(attempts[-1])
    result['supervised_attempts']=[dict(number=a['job']['attempt'],status=a['status'],returncode=a['returncode'],seconds=a['parent_elapsed_seconds'],logs=a['job']['logs']) for a in attempts]
    result['total_elapsed_seconds']=sum(a['parent_elapsed_seconds'] for a in attempts)
    result['retry_count']=len(attempts)-1
    return result

def safe_remove(path):
    path=Path(path).resolve();allowed=(ROOT/'live/work').resolve()
    assert path.is_relative_to(allowed) and path!=allowed
    if path.exists():shutil.rmtree(path)

def main():
    root=ROOT/'live'
    for n in ['jobs','logs','requests','work']:(root/n).mkdir(exist_ok=True,parents=True)
    lock=(root/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert read(ROOT/'github-preregistration.json')['commit']
    verify();assert read(ROOT/'implementation-check.json')['passed']
    for name,h in read(ROOT/'candidate-fingerprints.json').items():assert sha(name)==h,name
    spec=read(ROOT/'protocol.json')['live'];plan=read(root/'job-plan.json')['jobs']
    if not (ROOT/'live-canary/summary.json').exists():
        with (ROOT/'canary.log').open('a') as f:
            subprocess.run([PY,'canary.py'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=900)
    assert read(ROOT/'live-canary/summary.json')['passed']
    session_start=time.monotonic()
    for index,base in enumerate(plan):
        destination=root/'jobs'/(base['key']+'.json')
        if destination.exists():continue
        existing_cost=sum(read(f)['total_elapsed_seconds'] for f in (root/'jobs').glob('*.json'))
        if existing_cost>=spec['total_timeout_hours']*3600 or time.monotonic()-session_start>=spec['total_timeout_hours']*3600:
            save(ROOT/'status.json',dict(phase='incomplete_budget',utc=utc(),completed=index,planned=len(plan)));break
        attempts=[]
        for number in [1,2,3]:
            unique=base['key']+'-attempt'+str(number);logs=root/'logs'/unique;logs.mkdir(exist_ok=True)
            supervised=logs/'supervised.json'
            if supervised.exists():
                result=read(supervised);attempts.append(result)
                if not result.get('retryable') or number==3:break
                continue
            work=root/'work'/unique
            job=dict(base,attempt=number,work=str(work),logs=str(logs),result=str(logs/'result.json'))
            # Recover only our own recorded worker if a supervisor was interrupted.
            launched=logs/'launch.json'
            if launched.exists():
                prev=read(launched);pid=prev['pid'];proc=Path('/proc')/str(pid)
                if proc.exists():
                    cmd=(proc/'cmdline').read_bytes().decode(errors='replace')
                    assert str((root/'requests'/unique).with_suffix('.json')) in cmd and 'live_worker.py' in cmd,'PID ownership mismatch'
                    assert (proc/'cwd').resolve()==ROOT
                    os.killpg(pid,signal.SIGKILL)
                safe_remove(work)
                result=dict(job=job,status='interrupted_attempt',returncode=-9,parent_elapsed_seconds=max(0,time.time()-prev['epoch']),retryable=True,attempts=[],cost_note='Wall time since recorded launch; downtime is included conservatively.')
                save(supervised,result);attempts.append(result)
                if number==3:break
                continue
            available=inventory();reserve=3 if number==1 else 6
            usable=sorted([g for g in available if g['free']>(reserve+1)*1024],key=lambda g:-g['free']) if number<3 else []
            env=dict(os.environ,CUDA_VISIBLE_DEVICES=','.join(g['uuid'] for g in usable),RR_RESERVE_GB=str(reserve),RR_JAVA_HEAP='2g' if number==1 else '4g')
            save(logs/'resource.json',dict(utc=utc(),inventory=available,visible=usable,reserve_gb=reserve,cpu_only=not usable))
            request=root/'requests'/(unique+'.json');save(request,job)
            save(ROOT/'status.json',dict(phase='running',pid=os.getpid(),utc=utc(),completed=len(list((root/'jobs').glob('*.json'))),planned=len(plan),current=base['key'],attempt=number,resource=str(logs/'resource.json')))
            begin=time.monotonic();epoch=time.time()
            with (logs/'worker.log').open('w') as f:
                p=subprocess.Popen([PY,'live_worker.py',str(request)],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,env=env,start_new_session=True)
                save(launched,dict(pid=p.pid,epoch=epoch,utc=utc()))
                try:p.wait(timeout=spec['job_timeout_seconds']);rc=p.returncode
                except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait();rc=124
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            safe_remove(work)
            result=read(logs/'result.json') if (logs/'result.json').exists() else dict(job=job,status='censored_timeout' if rc==124 else 'infrastructure_error',attempts=[read(f) for f in sorted(logs.glob('attempt-*.json'))])
            tail=(logs/'worker.log').read_text(errors='replace')[-10000:]
            resource=any(x in tail.lower() for x in ['out of memory','cuda error','cannot allocate memory','connection reset','temporarily unavailable'])
            candidate_infra=any(a['status'] in ['checkout_failed','test_harness_error','infrastructure_resource_error'] for a in result['attempts'])
            if candidate_infra:result['status']='infrastructure_error'
            result.update(parent_elapsed_seconds=time.monotonic()-begin,returncode=rc,retryable=(rc!=124 and (resource or candidate_infra)))
            save(supervised,result);attempts.append(result)
            if not result['retryable'] or number==3:break
        final=combined_result(attempts);save(destination,final)
        print(json.dumps(dict(job=base['key'],status=final['status'],seconds=final['total_elapsed_seconds'],attempts=len(attempts))),flush=True)
        subprocess.run([PY,'summarize.py'],cwd=ROOT,check=True)
        if final['returncode'] not in [0,124,-9] and not final['retryable']:
            raise RuntimeError('Non-resource worker failure; inspect '+str(destination))
    else:
        save(ROOT/'status.json',dict(phase='completed',utc=utc(),jobs=len(plan),pid=os.getpid(),github_result_sync='pending_next_chat_check'))
    subprocess.run([PY,'summarize.py'],cwd=ROOT,check=True)

if __name__=='__main__':
    try:main()
    except Exception:
        save(ROOT/'failure.json',dict(utc=utc(),traceback=traceback.format_exc()))
        raise
