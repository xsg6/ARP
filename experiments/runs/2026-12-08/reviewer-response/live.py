from common import *
import signal,shutil,fcntl
verify();spec=read(ROOT/'protocol.json');policies=read(ROOT/'live/policies.json')
assert read(ROOT/'live-canary/summary.json')['passed']
root=ROOT/'live'
for name in ['jobs','logs','requests','work']:(root/name).mkdir(exist_ok=True)
lock=(root/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
jobs=[]
for bug in spec['live']['cohort']:
    for repetition in range(spec['live']['repetitions']):
        for method,policy in policies.items():
            by_k={}
            for entry in policy['retention']:
                if entry['k'] is not None:by_k.setdefault(entry['k'],[]).append(entry['goal'])
            for k,goals in by_k.items():
                key=f'{bug}-{method}-k{k}-r{repetition}'
                jobs.append(dict(key=key,defect=bug,method=method,k=k,goals=goals,repetition=repetition,scores_file=policy.get('scores_file'),
                                 candidate_timeout=spec['live']['candidate_timeout_seconds']))
jobs.sort(key=lambda x:hashlib.sha256(('reviewer-live-order:'+x['key']).encode()).hexdigest())
save(root/'job-plan.json',dict(jobs=jobs,count=len(jobs),scope=spec['live']['boundary']))
started=time.monotonic()
for index,basejob in enumerate(jobs):
    target=root/'jobs'/(basejob['key']+'.json')
    if target.exists():continue
    if time.monotonic()-started>spec['live']['total_timeout_hours']*3600:
        save(root/'incomplete.json',dict(reason='preregistered total duration cap',remaining=len(jobs)-index));break
    for attempt in [1,2]:
        job=dict(basejob,attempt=attempt)
        unique=basejob['key']+'-attempt'+str(attempt)
        logs=root/'logs'/unique;logs.mkdir(exist_ok=True)
        work=root/'work'/unique;job.update(work=str(work),logs=str(logs),result=str(logs/'result.json'))
        request=root/'requests'/(unique+'.json');save(request,job)
        env=dict(os.environ);env['CUDA_VISIBLE_DEVICES']=','.join(x['uuid'] for x in sorted(inventory(),key=lambda x:x['index']))
        begin=time.monotonic()
        with (logs/'worker.log').open('w') as log:
            p=subprocess.Popen([PY,'live_worker.py',str(request)],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
            try:p.wait(timeout=spec['live']['job_timeout_seconds']);rc=p.returncode
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait();rc=124
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        cleanup=time.monotonic()
        resolved=work.resolve();allowed=(root/'work').resolve()
        assert resolved.is_relative_to(allowed) and resolved!=allowed
        if resolved.exists():shutil.rmtree(resolved)
        result=read(logs/'result.json') if (logs/'result.json').exists() else dict(job=job,status='censored_timeout' if rc==124 else 'infrastructure_error',attempts=[read(f) for f in sorted(logs.glob('attempt-*.json'))])
        result.update(parent_elapsed_seconds=time.monotonic()-begin,parent_cleanup_seconds=time.monotonic()-cleanup,returncode=rc,cold_start_included=True)
        save(logs/'supervised.json',result)
        # Failed cold attempts retain their cost; retry at most once for infrastructure/OOM, never for poor repair outcomes.
        if rc==0 or rc==124 or attempt==2:
            save(target,result);break
        save(logs/'retry.json',dict(reason='worker infrastructure failure',cost_retained=True))
    print(json.dumps(dict(job=basejob['key'],status=result['status'],seconds=result['parent_elapsed_seconds'])),flush=True)
data=rows();byid={r['id']:r for r in data};summary={}
for p in (root/'jobs').glob('*.json'):
    r=read(p);key=r['job']['method'];s=summary.setdefault(key,dict(jobs=0,completed=0,seconds=0.,known_correct_test_passes=0,unknown_test_passes=0,censored=0))
    s['jobs']+=1;s['completed']+=r['status']=='completed';s['seconds']+=r['parent_elapsed_seconds'];s['censored']+=r['status']!='completed'
    for a in r['attempts']:
        if a['status']=='passed':
            s['known_correct_test_passes']+=byid[a['id']]['correct']==1;s['unknown_test_passes']+=byid[a['id']]['correct'] is None
save(root/'summary.json',dict(expected_jobs=len(jobs),by_method=summary,pilot_defects=18,all_candidates_validated=True,utc=utc()))
if len(list((root/'jobs').glob('*.json')))==len(jobs):save(root/'complete.json',dict(utc=utc(),jobs=len(jobs)))
