from policy import *
from evaluate import cohort,summarize
import signal,shutil,tempfile,gc
# Dataset admission and outcome aggregation run outside the online scheduler.
def validate(c,root,stop,fs):
    start=time.monotonic();cap=min(stop,start+180);log={};root.mkdir(parents=True,exist_ok=True)
    def run(stage,args,cwd):
        t=time.monotonic();left=cap-t
        if left<=0:return 124
        with (root/(stage+'.log')).open('wb') as out:
            p=subprocess.Popen(args,cwd=cwd,env=fs.ENV,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
            try:rc=p.wait(timeout=max(0,cap-time.monotonic()))
            except subprocess.TimeoutExpired:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait();rc=124
        log[stage]=dict(seconds=time.monotonic()-t,returncode=rc)
        return rc
    with tempfile.TemporaryDirectory(dir=ROOT/'live-work') as name:
        d=Path(name);repo=d/'repo'
        rc=run('checkout',fs.checkout_command(c['executable'],c,'b',repo),d)
        status='checkout_timeout' if rc==124 else 'checkout_failed' if rc else None
        if not status:
            try:fs.apply_edits(repo,c)
            except (ValueError,OSError) as e:status='apply_failed';log['apply_error_type']=type(e).__name__
        if not status:
            rc=run('compile',[c['executable'],'compile'],repo)
            if rc:status='compile_timeout' if rc==124 else 'compile_failed'
        if not status:
            rc=run('test',[c['executable'],'test'],repo)
            counts=fs.FAILURES.findall((root/'test.log').read_text(errors='replace')) if (root/'test.log').exists() else []
            status='test_timeout' if rc==124 else 'test_harness_error' if rc or not counts else 'passed' if int(counts[-1])==0 else 'tests_failed'
        complete=time.monotonic()
    return dict(id=c['id'],status=status,stages=log,finished_in_budget=complete<=stop,wall_seconds=time.monotonic()-start,ready_seconds=complete-start)
def run(tag,deployment):
    fs=fullsuite();(ROOT/'live-work').mkdir(exist_ok=True)
    data,bugs=cohort(tag);truth={r['id']:r for r in data};online=groups([public_input(r) for r in data])
    source=POOL/'candidate-spool' if tag=='historical' else NEW/tag/'spool'
    folder=ROOT/'live'/tag/deployment
    def store_result(row):
        save(folder/'jobs'/(row['defect']+'-'+row['arm']+'.json'),row)
    def snapshot():
        done=[read(p) for p in (folder/'jobs').glob('*.json')]
        save(folder/'summary.json',dict(tag=tag,deployment=deployment,utc=now(),budget=600,finished=len(done),expected=len(ARMS)*len(bugs),metrics=summarize(done,bugs,ARMS)))
    light=joblib.load(ROOT/'light.joblib')
    resident=None;models={}
    if deployment=='resident':
        t=time.monotonic();resident=load_decoder();models={m:load_heads(m) for m in ['single','mean','multi']}
        event('resident_start',tag=tag,seconds=time.monotonic()-t)
    for bug in sorted(bugs,key=lambda b:digest('time-v1:'+b)):
        for arm in sorted(ARMS,key=lambda a:digest('block-v1:'+bug+':'+a)):
            key=bug+'-'+arm;job=folder/'jobs'/(key+'.json')
            if job.exists():continue
            if deployment=='resident' and arm in ['light','generation','light_cost']:
                prev=read(ROOT/'live'/tag/'cold/jobs'/(key+'.json'));prev.update(shared_model_free_trace=True);store_result(prev);continue
            rows=online.get(bug,[]);logdir=folder/'traces'/key;logdir.mkdir(parents=True,exist_ok=True)
            save(ROOT/'live-status.json',dict(utc=now(),key=key,tag=tag,deployment=deployment,pid=os.getpid()))
            # Only time spent in interrupted executions is charged against a resumed job.
            prior=sorted(logdir.glob('attempt-*.json'));debit=sum(read(p)['seconds'] for p in prior)
            attemptlog=logdir/('attempt-'+str(len(prior)+1)+'.json')
            t=time.monotonic();stop=t+max(0,600-debit)
            attempts=[];audit={'calls':0};order=[];load_s=0.;stage='scoring';state='ok'
            try:
                def cb(rr,mode):
                    nonlocal load_s
                    t0=time.monotonic()
                    if resident is None:handle=load_decoder();heads=load_heads(mode)
                    else:handle=resident;heads=models[mode]
                    load_s=time.monotonic()-t0
                    result=semantic(heads,[vector(r['window'],handle) for r in rr])
                    return result
                if debit<600:order,audit=schedule(rows,arm,light,cb)
                else:state='exhausted_by_recovery'
                scoring=time.monotonic()-t
                stage='validation'
                for i,cid in enumerate(order):
                    if time.monotonic()>=stop:break
                    c=read(source/(cid+'.json'))
                    a=validate(c,logdir/('run'+str(len(prior)+1))/str(i),stop,fs)
                    a['cumulative_seconds']=time.monotonic()-t+debit
                    attempts.append(a);save(logdir/('run'+str(len(prior)+1))/(str(i)+'.json'),a)
            except Exception as e:
                save(attemptlog,dict(seconds=time.monotonic()-t,stage=stage,error=repr(e)[:500],prior_attempts=attempts));raise
            total=time.monotonic()-t+debit
            valid=[a for a in attempts if a['finished_in_budget'] and a['status']=='passed']
            hits=[a for a in valid if truth[a['id']]['correct']==1]
            if not rows:state='empty_pool'
            if any(a['status'] in ['checkout_failed','apply_failed','test_harness_error'] for a in attempts):state='incomplete_validation'
            record=dict(defect=bug,arm=arm,hit=bool(hits),unknown_pass=any(truth[a['id']]['correct'] is None for a in valid),calls=audit['calls'],attempted=len(attempts),first_known_seconds=hits[0]['cumulative_seconds']-hits[0]['wall_seconds']+hits[0]['ready_seconds'] if hits else None,attempts=attempts,seconds=total,deadline_excess_seconds=max(0,total-600),order=order,audit=audit,scoring_seconds=scoring,load_seconds=load_s,previous_charges=debit,state=state)
            store_result(record)
            if resident is None:
                gc.collect()
                if torch.cuda.is_available():torch.cuda.empty_cache()
        snapshot()
    snapshot()
if __name__=='__main__':run('historical' if sys.argv[1]=='historical' else GEN[int(sys.argv[1])],sys.argv[2])
