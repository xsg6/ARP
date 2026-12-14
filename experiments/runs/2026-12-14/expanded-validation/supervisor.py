from jobs import *
from concurrent.futures import ThreadPoolExecutor
def status(phase,**other):
    save(X/'status.json',dict(utc=now(),pid=os.getpid(),phase=phase,**other))
def stages():
    verify()
    for k,v in read(X/'freeze.json')['weights'].items():assert sha(HOME/k)==v,k
    assert read(X/'smoke-result.json')['ok']
    blocks=read(X/'blocks.json')
    def judge(i,k):
        task(f'validate-{k}-{i}',['validate_pool.py',GEN[k],str(i),'primary'],host=True)
        task(f'evidence-{k}-{i}',['validate_pool.py',GEN[k],str(i),'supplement'],host=True)
    validation=[]
    # One CPU validation queue and one inference queue. No duplicated GPU models.
    with ThreadPoolExecutor(max_workers=1) as pool:
        for i,bugs in enumerate(blocks):
            while any(not (X/'admission'/(b+'.json')).exists() for b in bugs):
                status('awaiting_environment_controls',block=i)
                if not (Path('/proc')/str(int((X/'controls.pid').read_text()))).exists():
                    task('controls-recovery',['roster.py','controls'],host=True)
                time.sleep(15)
            for k in ([1,0] if i%2==0 else [0,1]):
                status('generating',block=i,model=GEN[k],blocks=len(blocks))
                task(f'generate-{k}-{i}',['generate.py',GEN[k],str(i)],large=True)
                validation.append(pool.submit(judge,i,k))
                status('scoring',block=i,model=GEN[k],blocks=len(blocks))
                task(f'predict-{k}-{i}',['score.py',GEN[k],str(i)])
                for f in validation:
                    if f.done():f.result()
        status('validating',blocks=len(blocks))
        for f in validation:f.result()
    status('aggregating')
    for phase in ['development','independent','seen_project']:
        for i,name in enumerate(GEN):
            for kind in ['validated','supplement']:
                task('report-'+str(i)+'-'+phase+'-'+kind,['analysis14.py',name,phase,kind],host=True)
    save(X/'replay-complete.json',dict(utc=now(),models=GEN,blocks=len(blocks)))
    while True:
        previous=read(D/'status.json')
        old=read(BASE/'full-target-timing-20261209/status.json')
        if previous['phase'] in ('complete','partial') and old['phase']!='running':break
        if not (Path('/proc')/str(previous.get('supervisor',-1))).exists() and old['phase']!='running':break
        status('waiting_for_other_serial_timing',previous=previous['phase'],prior=old['phase'])
        time.sleep(180)
    for i,name in enumerate(GEN):
        status('live',model=name)
        task('wall-'+str(i),['wall.py',name])
    status('complete')
if __name__=='__main__':
    guard=lock('supervisor')
    for retry in range(3):
        try:stages();break
        except Exception:
            msg=traceback.format_exc()
            save(X/f'failure-{time.time_ns()}.json',dict(utc=now(),traceback=msg))
            status('failed' if retry==2 else 'recovering',traceback=msg,attempt=retry)
            if retry==2:raise
            time.sleep(30*(retry+1))
