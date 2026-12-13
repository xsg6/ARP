from launch import *
import traceback
def wait_done(names):
    for job in names:
        while not (HERE/'logs'/(job+'.done.json')).exists():
            p=HERE/'logs'/(job+'.status.json')
            if p.exists() and read(p).get('rc',0)!=0:
                time.sleep(15)
                if read(p).get('rc',0)!=0:raise RuntimeError('inspect '+job)
            time.sleep(10)
def report(tag):
    task('report-'+tag,['report.py',tag],10**8)
    task('export-'+tag,['publish.py',tag],10**8)
def results():
    wait_done(['retrieve','validation','entropy-historical','compass'])
    report('historical')
def transfer():
    pending=list(GEN)
    while pending:
        for name in list(pending):
            if not (PREV/'logs'/('replay-'+str(GEN.index(name))+'-complete.json')).exists():continue
            raw=NEW/name/'pool.jsonl'
            orders=PREV/'replay'/name/'orders.jsonl'
            path=HERE/name;path.mkdir(exist_ok=True)
            save(path/'input-sha256.json',dict(pool=sha(raw),orders=sha(orders)))
            task('entropy-'+name,['entropy.py',name],6500)
            wait_done(['compass'])
            task('compass-'+name,['matched.py',name],7800)
            report(name)
            pending.remove(name)
        status=read(PREV/'status.json')
        if pending and status.get('phase') in ('complete','partial'):
            raise RuntimeError('source replay missing: '+str(pending))
        if pending:
            save(HERE/'transfer-pending.json',dict(utc=now(),pending=pending,source_stage=status.get('stage')))
            time.sleep(180)
    save(HERE/'transfer-pending.json',dict(utc=now(),pending=[]))
def main():
    kind=sys.argv[1];assert kind in ('historical','transfer')
    state=HERE/(kind+'-state.json')
    lock=(HERE/(kind+'.lock')).open('a')
    fcntl.flock(lock,fcntl.LOCK_NB|fcntl.LOCK_EX)
    save(state,dict(phase='running',pid=os.getpid(),utc=now()))
    try:
        if kind=='historical':results()
        else:transfer()
    except Exception:
        save(state,dict(phase='failed',utc=now(),error=traceback.format_exc()));raise
    save(state,dict(phase='complete',utc=now()))
if __name__=='__main__':main()
