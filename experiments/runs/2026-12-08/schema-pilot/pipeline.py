"""Detached bounded pipeline; checkpoints and terminal status persist on server."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import datetime,fcntl,json,os,signal,subprocess,sys,threading,time,traceback
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'code'))
from pilot_common import save,read,sha,utc
PY='/home/keyan/TYY/.venv/bin/python'
stop=threading.Event()
def status(phase,**kw):save(ROOT/'pipeline-status.json',dict(phase=phase,pid=os.getpid(),utc=utc(),**kw))
def stage(name,command,timeout):
    start=time.monotonic()
    with (ROOT/(name+'.log')).open('wb') as f:
        p=subprocess.Popen(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        save(ROOT/(name+'-launch.json'),dict(pid=p.pid,utc=utc(),command=command))
        try:rc=p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL);p.wait();rc=124
    save(ROOT/(name+'-exit.json'),dict(returncode=rc,utc=utc(),seconds=time.monotonic()-start))
    if rc:raise RuntimeError(f'{name} failed ({rc}); details preserved in {name}.log')
def sample():
    while not stop.is_set():
        try:
            row=dict(utc=utc(),draws=len(list((ROOT/'draws').glob('*.json'))),chains=len(list((ROOT/'chains').glob('*.json'))),load_average=os.getloadavg(),
                gpu_csv=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True,timeout=10))
            with (ROOT/'resource-samples.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        except Exception:
            with (ROOT/'resource-sampler-errors.log').open('a') as f:f.write(traceback.format_exc())
        stop.wait(30)
def main():
    lock=(ROOT/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert read(ROOT/'github-preregistration.json')['commit']
    assert all(sha(ROOT/n)==h for n,h in read(ROOT/'frozen-files.json')['files'].items())
    sampler=threading.Thread(target=sample,daemon=True);sampler.start()
    try:
        status('preflight',planned_draws=384,planned_chains=96)
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks=[pool.submit(stage,'controls',['bash','run-controls.sh'],7200),pool.submit(stage,'probe',['bash','run-probe.sh'],1800)]
            for f in tasks:f.result()
        status('generation_and_validation',planned_draws=384,planned_chains=96)
        stage('main',['bash','run-main.sh'],21600)
        status('analysis')
        for name in ['analyze_pilot','finalize_pilot','output_diagnostics']:
            stage(name,[PY,str(ROOT/'analysis-code'/(name+'.py'))],1800)
        save(ROOT/'postprocess-exit.json',dict(returncode=0,utc=utc()))
        stop.set();sampler.join(timeout=15)
        status('completed',draws=384,chains=96,archive_pending=True)
        stage('archive',[PY,str(ROOT/'analysis-code/archive_pilot.py')],1800)
        status('completed',draws=384,chains=96,archive=str(ROOT/'publication/generation-pilot-data.zip'),github_result_sync='pending_next_chat_check')
    except Exception:
        error=traceback.format_exc();(ROOT/'pipeline-error.log').write_text(error)
        status('failed',error=error,draws=len(list((ROOT/'draws').glob('*.json'))),logs_retained=True)
        raise
    finally:stop.set();sampler.join(timeout=15)
if __name__=='__main__':main()
