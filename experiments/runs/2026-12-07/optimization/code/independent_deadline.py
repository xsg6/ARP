"""Supervise a worker group independently of blocking validation/cleanup code.

The deadline controls whether a result can be accepted. Cancellation/reaping,
artifact persistence and later workspace cleanup are separately measured and
must still be included in system-resource reporting. Workers must keep their
children in this process group (do not use start_new_session in worker stages).
"""
import argparse,json,os,selectors,signal,subprocess,time
from pathlib import Path

def execute(command,seconds,cwd):
    start=time.monotonic();deadline=start+seconds
    process=subprocess.Popen(command,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    selector=selectors.DefaultSelector();selector.register(process.stdout,selectors.EVENT_READ)
    os.set_blocking(process.stdout.fileno(),False);output=bytearray();timed_out=False;truncated=False
    while True:
        current=time.monotonic();status=process.poll()
        if status is not None:
            timed_out=current>deadline;break
        if current>=deadline:
            timed_out=True;break
        for key,_ in selector.select(min(.02,deadline-current)):
            chunk=os.read(key.fd,65536)
            if not chunk:selector.unregister(key.fileobj);continue
            if len(output)+len(chunk)>4*1024*1024:truncated=True
            output.extend(chunk);output=output[-4*1024*1024:]
    decision_elapsed=time.monotonic()-start
    cancellation_start=time.monotonic()
    if timed_out:
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    try:process.wait(timeout=.5)
    except subprocess.TimeoutExpired:pass
    for key,_ in selector.select(0):
        while True:
            try:chunk=os.read(key.fd,65536)
            except BlockingIOError:break
            if not chunk:break
            output.extend(chunk);output=output[-4*1024*1024:]
    selector.close();process.stdout.close()
    return dict(command=command,budget_seconds=seconds,decision_elapsed=decision_elapsed,
        timed_out=timed_out,accepted=not timed_out and process.returncode==0,returncode=process.returncode,
        cancellation_reap_seconds=time.monotonic()-cancellation_start,process_still_running=process.poll() is None,
        stdout_tail=output.decode(errors='replace'),stdout_truncated=truncated,
        timing_contract='Decision deadline is independent; cancellation/cleanup resource time is not hidden or claimed to be capped')

def regression(folder):
    folder.mkdir(parents=True,exist_ok=True)
    python='/home/keyan/TYY/.venv/bin/python'
    fast=execute([python,'-c','print("completed")'],1.,folder)
    slow=execute([python,'-c','import time; print("cleanup started",flush=True); time.sleep(3)'],.3,folder)
    child=execute([python,'-c','import subprocess,time; p=subprocess.Popen(["sleep","10"]); print(p.pid,flush=True); time.sleep(10)'],.3,folder)
    assert fast['accepted'] and not fast['timed_out']
    assert slow['timed_out'] and not slow['accepted'] and slow['decision_elapsed']<.6
    assert child['timed_out'] and not child['accepted'] and child['decision_elapsed']<.6
    child_pid=int(child['stdout_tail'].strip());status=Path(f'/proc/{child_pid}/stat')
    child_state=status.read_text().split(') ',1)[1].split()[0] if status.exists() else 'gone'
    assert child_state in ('Z','gone'),child_state
    result=dict(fast=fast,slow_cleanup=slow,nested_child=child,nested_child_final_state=child_state,
        passed=True,scope='Synthetic supervisor regression only; this is not a new repair benchmark')
    (folder/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();regression(a.output)
