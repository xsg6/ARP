"""Restart with the frozen queue and an explicit empty-candidate scorer adapter."""
from shared import *
import supervisor
from jobs import task as original_task
def dispatch(key,args,**kw):
    if args[0]=='score.py':
        assert key.startswith('predict-')
        args=['score_empty.py',*args[1:]]
    return original_task(key,args,**kw)
if __name__=='__main__':
    guard=lock('supervisor')
    record=read(X/'empty-recovery.json')
    assert record['frozen_commit']==read(X/'registration.json')['commit']
    for f,s in record['patch'].items():assert sha(X/f)==s
    assert read(X/'empty-regression.json')['passed']
    assert (X/'logs/predict-1-2.done.json').exists() or any('predict-1-2' in read(f)['traceback'] for f in X.glob('failure-*.json'))
    supervisor.task=dispatch
    supervisor.status('resuming',repair='empty_pool_mapping')
    (X/'supervisor.pid').write_text(str(os.getpid())+'\n')
    log('resume_empty',pid=os.getpid(),record=record)
    for retry in range(3):
        try:
            supervisor.stages()
            break
        except Exception:
            msg=traceback.format_exc()
            save(X/f'failure-{time.time_ns()}.json',dict(utc=now(),traceback=msg))
            supervisor.status('failed' if retry==2 else 'recovering',traceback=msg,attempt=retry)
            if retry==2:raise
            time.sleep(30*(retry+1))
