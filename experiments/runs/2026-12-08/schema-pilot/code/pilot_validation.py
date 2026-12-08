"""Fresh isolated Defects4J validation, whole-process-group deadlines and controls."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse, json, os, re, shutil, signal, subprocess, sys, time
from pilot_common import *

ENV=dict(os.environ,TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true -Xmx2g -XX:ParallelGCThreads=2 -XX:ConcGCThreads=1')
INFRA={'checkout_failed','test_harness_error','worker_crash','missing_result','source_span_mismatch'}

def kill_group(pid):
    try:os.killpg(pid,signal.SIGKILL)
    except ProcessLookupError:pass

def cleanup(work):
    start=time.monotonic();work=Path(work).resolve();base=(ROOT/'work').resolve()
    assert work!=base and work.is_relative_to(base)
    if work.exists():shutil.rmtree(work)
    return time.monotonic()-start

def worker(request_path,deadline):
    request=read(request_path);key=request['key'];item=request['item'];variant=request.get('variant')
    logs=ROOT/'logs'/key;logs.mkdir(parents=True,exist_ok=True)
    work=ROOT/'work'/key;work.mkdir(exist_ok=False);repo=work/'repo'
    begin=time.monotonic();stages={};events=logs/'events.jsonl'
    def event(kind,**data):append(events,dict(event=kind,monotonic=time.monotonic(),**data))
    def stage(name,command):
        start=time.monotonic();event('stage_start',stage=name,command=command)
        remaining=deadline-start
        if remaining<=0:return 124
        with (logs/(name+'.log')).open('wb') as f:
            process=subprocess.Popen(command,cwd=repo if repo.exists() else work,stdout=f,stderr=subprocess.STDOUT,env=ENV)
            try:code=process.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                # The independent supervisor also kills this worker's entire process group.
                process.kill();code=124
        stages[name]=dict(seconds=time.monotonic()-start,returncode=code)
        event('stage_end',stage=name,**stages[name]);return code
    status='worker_crash';failures=None
    try:
        code=stage('checkout',full_suite.checkout_command(item['executable'],item,variant or 'b',repo))
        if code:status='budget_timeout' if code==124 else 'checkout_failed'
        else:
            for region in item['regions']:
                _,_,lines=full_suite.source_file(repo,region['file'])
                if variant!='f':
                    assert '\n'.join(x.rstrip('\r\n') for x in lines[region['start']:region['stop']])==region['original'],'source_span_mismatch'
                    actual=''.join(lines[max(0,region['start']-16):region['stop']+16])
                    assert actual==region['context'],'context_snapshot_mismatch'
                if variant:
                    target=ROOT/'evaluation/source-snapshots'/item['id']/variant/region['file']
                    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((repo/region['file']).read_bytes())
            start=time.monotonic()
            if not variant:
                changes=full_suite.apply_edits(repo,dict(item,replacements=request['replacements']))
                for n,(path,before,after) in enumerate(changes):
                    (logs/f'before-{n}.java').write_bytes(before);(logs/f'after-{n}.java').write_bytes(after)
                save(logs/'changed-files.json',[dict(index=n,path=str(path.relative_to(repo)),before_sha256=hashlib.sha256(before).hexdigest(),after_sha256=hashlib.sha256(after).hexdigest()) for n,(path,before,after) in enumerate(changes)])
            stages['apply']=dict(seconds=time.monotonic()-start,returncode=0)
            code=stage('compile',[item['executable'],'compile'])
            if code:status='budget_timeout' if code==124 else 'compile_failed'
            else:
                code=stage('test',[item['executable'],'test'])
                failing=repo/'failing_tests'
                if failing.exists():shutil.copy2(failing,logs/'failing_tests.txt')
                found=full_suite.FAILURES.findall((logs/'test.log').read_text(errors='replace'))
                if code==124:status='budget_timeout'
                elif code or not found:status='test_harness_error'
                else:
                    failures=int(found[-1]);status='tests_failed' if failures else 'passed'
    except (ValueError,AssertionError,OSError) as exc:
        status='source_span_mismatch';(logs/'exception.txt').write_text(repr(exc))
    ended=time.monotonic()
    result=dict(key=key,defect=item['id'],variant=variant,status=status,failures=failures,stages=stages,
        worker_begin=begin,worker_end=ended,worker_seconds=ended-begin,logs=str(logs),work=str(work))
    save(logs/'result.json',result);event('result',status=status)

def supervise(item,key,seconds,replacements=None,variant=None):
    assert re.fullmatch(r'[A-Za-z0-9_-]+',key)
    request=dict(item=item,key=key,replacements=replacements,variant=variant)
    request_path=ROOT/'requests'/(key+'.json');save(request_path,request)
    logs=ROOT/'logs'/key;logs.mkdir(parents=True,exist_ok=True)
    start=time.monotonic();deadline=start+seconds
    with (logs/'worker.log').open('wb') as output:
        process=subprocess.Popen([sys.executable,str(ROOT/'code/pilot_validation.py'),'--worker',str(request_path),'--deadline',str(deadline)],
            stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        save(logs/'launch.json',dict(pid=process.pid,start_monotonic=start,deadline=deadline,utc=utc()))
        try:process.wait(timeout=max(0.,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:kill_group(process.pid);process.wait()
        ended=time.monotonic();kill_group(process.pid)
    path=logs/'result.json'
    result=read(path) if path.exists() else dict(key=key,defect=item['id'],variant=variant,status='missing_result',stages={},logs=str(logs),work=str(ROOT/'work'/key))
    late=ended>deadline
    if late or result.get('worker_end',ended)>deadline:result['status']='budget_timeout'
    elif process.returncode and result['status']=='missing_result':result['status']='worker_crash'
    result.update(supervisor_seconds=ended-start,deadline_seconds=seconds,deadline_overshoot_seconds=max(0.,ended-deadline),
        worker_pid=process.pid,returncode=process.returncode,finished_utc=utc(),cleanup_seconds=cleanup(ROOT/'work'/key))
    save(ROOT/'attempts'/(key+'.json'),result)
    return result

def validate(item,key,seconds,replacements=None,variant=None):
    attempts=[];remaining=seconds
    for number in (1,2):
        attempt_key=key+'-a'+str(number)
        checkpoint=ROOT/'attempts'/(attempt_key+'.json')
        if checkpoint.exists():result=read(checkpoint)
        else:result=supervise(item,attempt_key,remaining,replacements,variant)
        attempts.append(result);remaining-=result['supervisor_seconds']
        if result['status'] not in INFRA or remaining<=.1:break
    return dict(status=attempts[-1]['status'],logs=attempts[-1]['logs'],failures=attempts[-1].get('failures'),
        validation_seconds=sum(r['supervisor_seconds'] for r in attempts),cleanup_seconds=sum(r['cleanup_seconds'] for r in attempts),attempts=attempts)

def controls():
    protocol=read(ROOT/'protocol.json');items=read(ROOT/'inputs.json')
    checks=[]
    def one(item,variant):
        path=ROOT/'controls'/(item['id']+'-'+variant+'.json')
        if path.exists():return read(path)
        result=validate(item,'control-'+item['id']+'-'+variant,protocol['validation']['control_deadline_seconds'],variant=variant)
        result.update(defect=item['id'],variant=variant,expected='tests_failed' if variant=='b' else 'passed')
        save(path,result);return result
    with ThreadPoolExecutor(max_workers=protocol['validation']['workers']) as pool:
        futures=[pool.submit(one,item,variant) for item in items for variant in ('b','f')]
        for f in as_completed(futures):
            r=f.result();checks.append(r);print(json.dumps(dict(control=r['defect']+'-'+r['variant'],status=r['status'],expected=r['expected'],seconds=r['validation_seconds'])),flush=True)
    result=dict(passed=all(r['status']==r['expected'] for r in checks),controls=len(checks),results=checks)
    save(ROOT/'controls-summary.json',result)
    assert result['passed'],'Fresh controls failed; main generation is blocked without changing the cohort'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',type=Path);p.add_argument('--deadline',type=float);p.add_argument('--controls',action='store_true')
    args=p.parse_args()
    if args.worker:worker(args.worker,args.deadline)
    elif args.controls:controls()
