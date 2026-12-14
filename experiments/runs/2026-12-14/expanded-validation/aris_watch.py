"""Detached monitor, with bounded restart of interrupted drivers. No credential access."""
from aris_queue import *
from aris_summary import snapshot
def live(pid,prog):
    p=Path('/proc')/str(pid)
    try:
        a=(p/'cmdline').read_bytes().split(b'\0')
        return (p/'cwd').resolve()==X and prog.encode() in a
    except OSError:return False
def wait_orphans():
    # No concurrent adoption or duplicate writers on driver restart.
    if (Q/'queue_state.json').exists():
        for key,row in read(Q/'queue_state.json')['jobs'].items():
            path=X/'logs'/f'{key}.json'
            if row['status']=='running' and path.exists():
                old=read(path)
                if live(old['pid'],old['args'][0]):
                    log('aris_drain',job=key,pid=old['pid'])
                    while live(old['pid'],old['args'][0]):time.sleep(15)
def run():
    guard=lock('aris-watch')
    (Q/'watch.pid').write_text(str(os.getpid())+'\n')
    previous=-1;failures=0
    while failures<3:
        wait_orphans()
        probe=lock('supervisor');probe.close()
        with (Q/'driver.log').open('a') as out:
            driver=subprocess.Popen([sys.executable,'-u','aris_queue.py','--run'],cwd=X,stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
            log('aris_driver',pid=driver.pid,watch=os.getpid())
            while driver.poll() is None:
                try:driver.wait(timeout=120)
                except subprocess.TimeoutExpired:
                    try:snapshot()
                    except Exception:traceback.print_exc()
        count=len([1 for s in spec.values() if (X/s['expected_output']).is_file()])
        if not driver.returncode:
            status=snapshot()
            assert status['completed'] and (Q/'report.md').is_file()
            log('aris_complete',tasks=count);return
        failures=failures+1 if count<=previous else 1
        previous=count
        log('aris_driver_exit',rc=driver.returncode,failures=failures,completed=count)
        if failures<3:time.sleep(30*failures)
    supervisor.status('stuck',reason='three driver exits with no further completed jobs',log=str(Q/'driver.log'))
    raise SystemExit(1)
if __name__=='__main__':run()
