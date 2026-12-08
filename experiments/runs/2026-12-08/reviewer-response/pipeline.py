from common import *
import concurrent.futures,fcntl,signal,traceback,zipfile
verify()

def stage(name,command,hours=24,gpu=False):
    path=ROOT/'logs'/(name+'-exit.json')
    if path.exists() and read(path)['returncode']==0:return True
    for attempt in [1,2,3]:
        env=dict(os.environ)
        if gpu and attempt==3:env['RR_FORCE_CPU']='1'
        logfile=ROOT/'logs'/(name+f'-attempt{attempt}.log')
        start=time.monotonic()
        with logfile.open('ab') as log:
            p=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
            save(ROOT/'logs'/(name+'-launch.json'),dict(pid=p.pid,command=command,attempt=attempt,utc=utc(),log=str(logfile)))
            try:p.wait(timeout=hours*3600);rc=p.returncode
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait();rc=124
        result=dict(returncode=rc,seconds=time.monotonic()-start,attempt=attempt,utc=utc(),log=str(logfile))
        save(ROOT/'logs'/(name+f'-attempt{attempt}-exit.json'),result)
        if rc==0:save(path,result);return True
        text=logfile.read_text(errors='replace')[-8000:]
        save(ROOT/'logs'/(name+'-failure.json'),dict(**result,tail=text))
        # Only retry resource/transient failures. Programming failures remain explicit.
        if not any(s in text.lower() for s in ['out of memory','cuda_oom','connection','timed out','urlerror']):break
    save(path,result);return False

def state(phase,**kw):
    save(ROOT/'pipeline-status.json',dict(phase=phase,pid=os.getpid(),utc=utc(),**kw))

def archive():
    pub=ROOT/'publication'
    names=[p for p in ROOT.rglob('*') if p.is_file() and 'publication' not in p.parts and '__pycache__' not in p.parts and 'work' not in p.parts
           and p.suffix in ['.json','.jsonl','.py','.sh','.log','.diff'] and p.name not in ['manifest.jsonl','online-input.jsonl']]
    inventory_files=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in names]
    save(pub/'artifact-manifest.json',inventory_files)
    with zipfile.ZipFile(pub/'reviewer-results.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in names:z.write(p,str(p.relative_to(ROOT)))
        z.write(pub/'artifact-manifest.json','artifact-manifest.json')
    save(pub/'archive.json',dict(sha256=sha(pub/'reviewer-results.zip'),files=len(names)+1,
        scope='Text records and logs; model weights, prediction arrays and feature caches remain on server. Publication to GitHub at next chat check.'))

def main():
    lock=(ROOT/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert read(ROOT/'implementation-check.json')['passed']
    assert read(ROOT/'github-preregistration.json')['commit']
    completed={}
    try:
        state('controlled_training_and_external_inputs',planned_neural_heads=read(ROOT/'protocol.json')['neural_heads'])
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
            download=ex.submit(stage,'download',[PY,'download.py'],3)
            inputs=ex.submit(stage,'test-inputs',[PY,'external_inputs.py'],8)
            training=ex.submit(stage,'training',[PY,'train.py'],48,True)
            completed['training']=training.result()
            completed['test-inputs']=inputs.result();completed['download']=download.result()
        state('external_comparisons',completed=completed)
        completed['apostle']=stage('apostle',[PY,'apostle.py'],12,True) if completed['test-inputs'] else False
        completed['compass']=stage('compass',[PY,'compass.py'],72,True) if completed['download'] else False
        if completed['training']:
            state('retention_statistics_and_cases',completed=completed)
            completed['analysis']=stage('analysis',[PY,'analyze.py'],4)
            if completed['analysis']:
                state('cold_paired_timing_pilot',completed=completed)
                completed['canary']=stage('canary',[PY,'canary.py'],2)
                completed['live']=stage('live',[PY,'live.py'],122) if completed['canary'] else False
                # Refresh any ODS scores that finished while this pipeline was working.
                completed['final-analysis']=stage('final-analysis',[PY,'analyze.py'],4)
        complete=all(completed.values()) and (ROOT/'live/complete.json').exists()
        state('completed' if complete else 'partial_or_failed',stages=completed,
              remaining=read(ROOT/'protocol.json')['deferred'],github_result_sync='pending_next_chat_check')
        archive()
    except Exception:
        error=traceback.format_exc();save(ROOT/'pipeline-error.json',dict(error=error,utc=utc()));state('failed',error=error);raise

if __name__=='__main__':main()
