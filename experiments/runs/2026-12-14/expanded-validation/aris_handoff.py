"""Single-use transition from the original TYY run. Refuse any other PID or job."""
from aris_queue import *
import signal
OLD=1626708
WORKER=1662723
def check(pid,argv):
    p=Path('/proc')/str(pid)
    assert p.stat().st_uid==os.geteuid() and (p/'cwd').resolve()==X
    a=(p/'cmdline').read_bytes().rstrip(b'\0').decode().split('\0')
    assert a==argv,(pid,a)
def children():
    return [int(n) for p in Path(f'/proc/{OLD}/task').glob('*/children') for n in p.read_text().split()]
def audit():
    pre=read(Q/'preflight.json')
    assert pre['files']==files() and pre['ok'] and pre['freeze']==sha(X/'freeze.json')
    assert bootstrap()==20 and not (Q/'handoff.json').exists()
    assert int((X/'supervisor.pid').read_text())==OLD
    assert read(X/'logs/generate-0-2.json')['pid']==WORKER
    assert read(X/'status.json')['phase']=='generating' and read(X/'status.json')['block']==2
    assert children()==[WORKER]
    check(OLD,['python','-u','resume_empty.py'])
    check(WORKER,[sys.executable,'-u','generate.py',GEN[0],'2'])
def alive(pid):
    p=Path('/proc')/str(pid)/'stat'
    try:return p.read_text().split()[2] not in ('Z','X')
    except FileNotFoundError:return False
def start():
    guard=lock('aris-handoff')
    audit()
    cp={str(p.relative_to(X)):sha(p) for g in ['pools/*/draws/*/*.json','pools/*/generation/*.json','pools/*/validated/*.jsonl','pools/*/predictions/*.jsonl','pools/*/supplement/*.jsonl','logs/*.done.json'] for p in X.glob(g)}
    save(Q/'before.json',cp)
    audit()
    assert len(cp)>=400
    # pidfds prevent signalling a reused PID even if a process exits concurrently.
    parent=os.pidfd_open(OLD);child=os.pidfd_open(WORKER)
    audit()
    signal.pidfd_send_signal(parent,signal.SIGTERM)
    for _ in range(100):
        if not alive(OLD):break
        time.sleep(.1)
    assert not alive(OLD)
    if alive(WORKER):
        check(WORKER,[sys.executable,'-u','generate.py',GEN[0],'2'])
        signal.pidfd_send_signal(child,signal.SIGTERM)
    for _ in range(300):
        if not alive(WORKER):break
        time.sleep(.1)
    assert not alive(WORKER)
    assert all(sha(X/k)==v for k,v in cp.items())
    marker=dict(utc=now(),parent=OLD,worker=WORKER,unchanged=len(cp),draw_pairs=sum('/draws/' in k for k in cp),checklist_sha256=sha(Q/'before.json'),reason='18 offloaded modules in generate-0-2',task='generate-0-2')
    save(Q/'handoff.json',marker)
    with (Q/'watch.log').open('a') as output:
        p=subprocess.Popen([sys.executable,'-u','aris_watch.py'],cwd=X,start_new_session=True,stdout=output,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    log('aris_handoff',watch=p.pid,**{k:v for k,v in marker.items() if k!='utc'})
if __name__=='__main__':
    if sys.argv[1:]==['--switch']:start()
    else:audit();print('Ready')
