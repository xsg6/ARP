"""Independent monotonic supervision, randomized paired arms, and separately timed cleanup."""
import argparse,fcntl,hashlib,json,os,queue,selectors,signal,subprocess,sys,time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path

def save(path,value):
    tmp=path.with_suffix('.partial');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def supervise(a,job,gpu_tokens=None):
    submitted=time.monotonic();slot=None
    if job['mode']:
        slot=gpu_tokens.get()
        job['gpu']=slot
    job['root']=str(a.root);job['combined']=str(a.combined)
    job['work']=str(a.root/'work'/job['key']);job['logs']=str(a.root/'logs'/job['key'])
    jobfile=a.root/'requests'/(job['key']+'.json');save(jobfile,job)
    admitted=time.monotonic();job['deadline']=admitted+job['budget']
    events=[];buffer=b'';result=None;stop_reason='';last_event=None
    process=subprocess.Popen([sys.executable,str(a.root/'code/live_e2e_worker.py'),str(a.root),'--job',str(jobfile),'--deadline',str(job['deadline'])],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    selector=selectors.DefaultSelector();selector.register(process.stdout,selectors.EVENT_READ)
    os.set_blocking(process.stdout.fileno(),False)
    def release():
        nonlocal slot
        if slot is not None:gpu_tokens.put(slot);slot=None
    try:
        while True:
            now=time.monotonic()
            if now>=job['deadline']:stop_reason='budget_timeout';break
            for key,_ in selector.select(min(.01,job['deadline']-now)):
                data=os.read(key.fd,65536)
                if not data:selector.unregister(key.fileobj);continue
                buffer+=data
                while b'\n' in buffer:
                    line,buffer=buffer.split(b'\n',1)
                    try:event=json.loads(line)
                    except (ValueError,UnicodeDecodeError):
                        event=dict(event='worker_output',text=line.decode(errors='replace'))
                    event['received_monotonic']=time.monotonic();events.append(event)
                    last_event=event
                    if event.get('event')=='features_done':release()
                    if event.get('event')=='result':
                        result=event;stop_reason='worker_result';break
                if result is not None:break
            if result is not None:break
            if process.poll() is not None:stop_reason='worker_exit_without_result';break
        decision=time.monotonic();within=decision<=job['deadline'];cancel_start=time.monotonic()
        if process.poll() is None and (not within or result is None):
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        try:process.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        # Kill only this job's remaining descendants, including a Java child whose parent exited.
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        release()
        completed=[e for e in events if e.get('event')=='candidate_end']
        returned=result.get('returned_id','') if result is not None and within else ''
        status=result['status'] if result is not None and within else ('budget_timeout' if not within else 'infrastructure_error')
        row=dict(key=job['key'],defect=job['defect'],arm=job['arm'],mode=job['mode'],beta=job['beta'],budget=job['budget'],
            repetition=job.get('repetition',0),attempt_number=job.get('attempt_number',1),status=status,stop_reason=stop_reason,
            returned_id=returned,decision_seconds=decision-admitted,decision_overshoot_seconds=max(0.,decision-job['deadline']),
            admission_queue_seconds=admitted-submitted,submission_to_decision_seconds=decision-submitted,
            cancellation_reap_seconds=time.monotonic()-cancel_start,worker_pid=process.pid,worker_returncode=process.poll(),
            attempts=completed,last_event=last_event,events_path=str(a.root/'events'/(job['key']+'.jsonl')),
            feature_event=next((e for e in events if e.get('event')=='features_done'),None),
            error=result.get('error') if result else None,work=job['work'])
        persist=time.monotonic()
        (a.root/'events'/(job['key']+'.jsonl')).write_text(''.join(json.dumps(e)+'\n' for e in events))
        row['event_persistence_seconds']=time.monotonic()-persist
        save(a.root/'attempts'/(job['key']+'.json'),row);return row
    finally:
        release();selector.close();process.stdout.close()

def clean(a,row):
    start=time.monotonic();command=[sys.executable,str(a.root/'code/live_e2e_worker.py'),str(a.root),'--cleanup',row['work']]
    process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        output,_=process.communicate(timeout=90);status='removed' if process.returncode==0 else 'cleanup_error'
    except subprocess.TimeoutExpired:
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        output=b'';status='cleanup_timeout'
    data=dict(key=row['key'],seconds=time.monotonic()-start,status=status,output=output.decode(errors='replace')[-2000:],
        scope='Post-decision resource time, not hidden inside reported decision latency')
    save(a.root/'cleanup'/(row['key']+'.json'),data);return data

def summarize(a):
    labels={r['id']:r['correct'] for r in map(json.loads,(a.previous/'pool-v2/manifest.jsonl').read_text().splitlines())}
    stats=defaultdict(lambda:defaultdict(float));rows=[]
    for p in sorted((a.root/'jobs').glob('*.json')):
        r=json.loads(p.read_text());rows.append(r);s=stats[f"{r['budget']}:{r['arm']}"]
        s['jobs']+=1;s['returned']+=bool(r['returned_id']);s['known_correct']+=bool(r['returned_id']) and labels[r['returned_id']]==1
        s['unknown_returned']+=bool(r['returned_id']) and labels[r['returned_id']] is None
        s['known_incorrect_returned']+=bool(r['returned_id']) and labels[r['returned_id']]==0
        s['budget_timeouts']+=r['status']=='budget_timeout';s['infrastructure_errors']+=r['status']=='infrastructure_error'
        for key in ('decision_seconds','decision_overshoot_seconds','admission_queue_seconds','cancellation_reap_seconds'):s[key]+=r[key]
        s['completed_candidates']+=len(r['attempts'])
    result=dict(completed_jobs=len(rows),expected_jobs=json.loads((a.root/'protocol.json').read_text())['expected_jobs'],by_budget_arm=dict(stats),
        scope='Prospective development-cohort live experiment, warm resident models, frozen already-generated candidates; not cold model startup or new candidate generation')
    save(a.root/'summary.json',result);return result

def main(a):
    lease=(a.root/'supervisor.lock').open('a')
    fcntl.flock(lease.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    for folder in ('requests','events','logs','work','attempts','jobs','cleanup','canary'):(a.root/folder).mkdir(exist_ok=True)
    protocol=json.loads((a.root/'protocol.json').read_text());tokens=queue.Queue()
    assert sha(a.root/'buggy-baselines.json')==protocol['buggy_baselines_sha256']
    assert sha(a.root/'online-input.jsonl')==protocol['online_input_sha256']
    for gpu in protocol['physical_gpus_selected_at_launch']:
        if not a.canary:
            ready=json.loads((a.root/f'gpu-{gpu}-ready.json').read_text());os.kill(ready['pid'],0)
        tokens.put(gpu)
    if a.canary:
        roster={r['id']:r for r in map(json.loads,(a.combined/'roster.jsonl').read_text().splitlines())}
        jobs=[]
        for project in ('Closure','Mockito','Time'):
            item=next(r for _,r in sorted(roster.items(),key=lambda x:int(x[1]['bug'])) if r['project']==project
                and json.loads((a.combined/'controls'/(r['id']+'-f.json')).read_text())['status']=='passed')
            ref=json.loads((a.combined/'references'/(item['id']+'.json')).read_text())
            path=a.root/'canary'/(item['id']+'.json');save(path,dict(item,replacements=ref['replacements']))
            jobs.append(dict(key='canary-'+item['id'],defect=item['id'],arm='official_fix_canary',mode=None,beta=0,budget=240,
                canary_item=str(path)))
        results=[]
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures=[pool.submit(supervise,a,j,tokens) for j in jobs]
            for f in as_completed(futures):r=f.result();results.append(r);clean(a,r)
        probe=a.root/'canary/DeadlineProbe.java'
        probe.write_text('public class DeadlineProbe { public static void main(String[] args) throws Exception { Thread.sleep(10000); } }\n')
        subprocess.run(['javac',str(probe)],check=True)
        forced=dict(jobs[-1],key='canary-forced-deadline',budget=1.,java_probe=str(probe.parent))
        r=supervise(a,forced,tokens);results.append(r);clean(a,r)
        probe_events=[json.loads(s) for s in Path(r['events_path']).read_text().splitlines()]
        children=[e['pid'] for e in probe_events if e.get('event')=='child_started']
        child_states={}
        for pid in children:
            p=Path(f'/proc/{pid}/stat');child_states[str(pid)]=p.read_text().split(') ',1)[1].split()[0] if p.exists() else 'gone'
        passed=all(r['status']=='returned' for r in results[:3]) and r['status']=='budget_timeout' and r['decision_seconds']<1.3 and bool(children) and all(s in ('gone','Z') for s in child_states.values())
        save(a.root/'canary/result.json',dict(passed=passed,results=results,java_child_states=child_states))
        print(json.dumps(dict(canary_passed=passed,results=[(r['defect'],r['status'],r['decision_seconds']) for r in results])),flush=True)
        if not passed:raise RuntimeError('Real canary failed; main experiment blocked')
        return
    assert json.loads((a.root/'canary/result.json').read_text())['passed']
    assert json.loads((a.root/'parity.json').read_text())['passed']
    configuration=dict(protocol_sha256=sha(a.root/'protocol.json'),code={p.name:sha(p) for p in (a.root/'code').glob('*.py')},
        dependencies={str(p):sha(p) for p in [
            a.root.parent/'full-analysis-code/full_suite.py',a.root.parent/'full-analysis-code/public_pilot.py',
            a.root.parent/'optimization-20261207/code/optimization_encode.py',a.root.parent/'optimization-20261207/code/optimization_score_hardneg.py']},
        java_options='-Djava.awt.headless=true -Xmx2g -XX:ParallelGCThreads=2 -XX:ConcGCThreads=1')
    frozen=a.root/'execution-settings.json'
    if frozen.exists():assert json.loads(frozen.read_text())==configuration,'Changed resume settings'
    else:save(frozen,configuration)
    cleanup_pool=ThreadPoolExecutor(max_workers=2);cleanup_futures=[]
    def one_defect(bug):
        tasks=[(budget,arm) for budget in protocol['budgets'] for arm in protocol['arms']]
        tasks.sort(key=lambda x:hashlib.sha256(f"live-order-v1:{bug}:{x[0]}:{x[1]['name']}".encode()).hexdigest())
        for budget,arm in tasks:
            key=f"{bug}-{budget}-{arm['name']}";target=a.root/'jobs'/(key+'.json')
            if target.exists():continue
            for attempt in (1,2):
                job=dict(key=key+f'-attempt-{attempt}',defect=bug,arm=arm['name'],mode=arm['mode'],beta=arm['beta'],
                    budget=budget,attempt_number=attempt)
                r=supervise(a,job,tokens);cleanup_futures.append(cleanup_pool.submit(clean,a,r))
                print(json.dumps(dict(key=job['key'],status=r['status'],returned=bool(r['returned_id']),
                    seconds=r['decision_seconds'],attempted=len(r['attempts']))),flush=True)
                if r['status']!='infrastructure_error' or attempt==2:save(target,r);break
    ordered=sorted(protocol['defects'],key=lambda bug:hashlib.sha256(('execution-v1:'+bug).encode()).hexdigest())
    with ThreadPoolExecutor(max_workers=protocol['workers']) as pool:
        futures=[pool.submit(one_defect,b) for b in ordered]
        for f in as_completed(futures):f.result();summarize(a)
    for f in cleanup_futures:f.result()
    cleanup_pool.shutdown();result=summarize(a)
    save(a.root/'complete.json',dict(completed=time.time(),**result))
    print('LIVE EXPERIMENT COMPLETE',result['completed_jobs'],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('root','previous','combined'):p.add_argument(k,type=Path)
    p.add_argument('--canary',action='store_true');main(p.parse_args())
