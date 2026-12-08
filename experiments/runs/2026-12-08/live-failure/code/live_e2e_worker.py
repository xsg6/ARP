"""Real validation worker. All Java descendants remain in the supervised process group."""
import argparse,json,os,socket,subprocess,time,shutil
from pathlib import Path
from full_suite import ENV,FAILURES,apply_edits,checkout_command

def emit(event,**data):print(json.dumps(dict(event=event,monotonic=time.monotonic(),**data)),flush=True)

def cleanup(root,path):
    allowed=(root/'work').resolve();target=path.resolve()
    if target==allowed or not target.is_relative_to(allowed):raise ValueError('Unsafe cleanup path')
    started=time.monotonic()
    if target.exists():shutil.rmtree(target)
    print(json.dumps(dict(seconds=time.monotonic()-started,path=str(target),removed=not target.exists())))

def run(job):
    deadline=job['deadline'];root=Path(job['root']);work=Path(job['work']);logs=Path(job['logs'])
    work.mkdir(parents=True,exist_ok=False);logs.mkdir(parents=True,exist_ok=True)
    env=dict(ENV,JAVA_TOOL_OPTIONS=ENV['JAVA_TOOL_OPTIONS']+' -Xmx2g -XX:ParallelGCThreads=2 -XX:ConcGCThreads=1',
        OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    if job.get('java_probe'):
        p=subprocess.Popen(['java','-cp',job['java_probe'],'DeadlineProbe'],env=env)
        emit('child_started',stage='java_deadline_probe',pid=p.pid)
        p.wait();emit('result',status='unexpected_probe_completion',returned_id='',attempts=[]);return
    started=time.monotonic();rows=[]
    if job.get('canary_item'):
        source=json.loads(Path(job['canary_item']).read_text());rows=[dict(id=source['id'],gen_score=0)]
    else:
        with (root/'online-input.jsonl').open() as f:
            rows=[json.loads(s) for s in f if s.strip()]
        rows=sorted([r for r in rows if r['defect']==job['defect']],key=lambda r:r['id'])
    emit('input_loaded',seconds=time.monotonic()-started,candidates=len(rows))
    if job['mode']:
        start=time.monotonic();client=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        client.settimeout(max(.01,deadline-time.monotonic()))
        client.connect(str(root/f"gpu-{job['gpu']}.sock"))
        client.sendall((json.dumps(dict(key=job['key'],defect=job['defect'],mode=job['mode'],deadline=deadline))+'\n').encode())
        with client.makefile('rb') as f:response=json.loads(f.readline())
        client.close()
        emit('features_done',seconds=time.monotonic()-start,ok=response['ok'],gpu=job['gpu'],
            service_seconds=response['service_seconds'],scoring_seconds=response.get('scoring_seconds'),error=response.get('error'))
        if not response['ok']:
            emit('result',status='feature_timeout' if response['error']=='TimeoutError' else 'infrastructure_error',
                returned_id='',attempts=[],error=response);return
        prediction={i:(p,u) for i,p,u in zip(response['ids'],response['p'],response['u'])}
        assert set(prediction)=={r['id'] for r in rows}
        for r in rows:r['p'],r['u']=prediction[r['id']]
    scheduler=None
    if job['mode']:
        preparation=time.monotonic()
        import numpy as np
        from failure_scheduler import FailureScheduler,parse_compile,parse_tests
        from live_feedback import semantic_kernel
        policy=job['arm'].removeprefix('fusion5_')
        ids=response['ids'];assert ids==[r['id'] for r in rows]
        kernel=None
        if policy not in ('mean','format'):
            artifact=Path(response['artifact']).resolve()
            assert artifact.is_relative_to((root/'features').resolve())
            with np.load(artifact,allow_pickle=False) as data:
                assert data['ids'].tolist()==ids
                kernel=semantic_kernel(data['diff'],data['prefix'])
        baseline=json.loads((root/'buggy-baselines.json').read_text())[job['defect']]
        scheduler=FailureScheduler(ids,response['p'],[r['patch'] for r in rows],kernel,baseline,policy)
        target=root/'kernels'/(job['key']+'.npz')
        np.savez_compressed(target,ids=ids,kernel=np.empty((0,0)) if kernel is None else kernel)
        emit('feedback_prepared',seconds=time.monotonic()-preparation,candidates=len(ids),artifact=str(target),policy=policy)
    attempts=[];returned=''
    while rows and time.monotonic()<deadline:
        remaining=deadline-time.monotonic()
        if scheduler is not None:
            candidate,decision=scheduler.select()
            chosen=next(r for r in rows if r['id']==candidate)
            emit('selection',id=candidate,remaining_seconds=remaining,**decision)
        else:
            chosen=max(rows,key=lambda r:r['gen_score'])
            emit('selection',id=chosen['id'],priority=chosen['gen_score'],remaining_seconds=remaining)
        rows.remove(chosen);index=len(attempts);candidate=chosen['id'];folder=logs/f'{index:03}-{candidate}'
        folder.mkdir();repo=work/f'candidate-{index:03}';stages={};start=time.monotonic()
        item=source if job.get('canary_item') else json.loads((Path(job['combined'])/'candidate-spool'/(candidate+'.json')).read_text())
        stages['candidate_load']=dict(seconds=time.monotonic()-start)
        emit('candidate_start',id=candidate,index=index)
        def command(stage,argv,cwd):
            emit('stage_start',id=candidate,stage=stage)
            t=time.monotonic()
            with (folder/(stage+'.log')).open('wb') as log:
                # No child starts a new session: the independent parent can stop the complete tree.
                process=subprocess.Popen(argv,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,env=env)
                emit('child_started',id=candidate,stage=stage,pid=process.pid)
                rc=process.wait()
            stages[stage]=dict(seconds=time.monotonic()-t,exit_code=rc,pid=process.pid)
            emit('stage_end',id=candidate,stage=stage,**stages[stage]);return rc
        rc=command('checkout',checkout_command(item['executable'],item,'b',repo),work)
        status='checkout_failed' if rc else None
        if status is None:
            t=time.monotonic()
            try:apply_edits(repo,item)
            except (OSError,ValueError) as e:status='source_span_mismatch';(folder/'apply.log').write_text(str(e))
            stages['apply']=dict(seconds=time.monotonic()-t);emit('stage_end',id=candidate,stage='apply',**stages['apply'])
        if status is None and command('compile',[item['executable'],'compile'],repo):status='compile_failed'
        if status is None:
            rc=command('test',[item['executable'],'test'],repo)
            counts=FAILURES.findall((folder/'test.log').read_text(errors='replace'))
            status='test_harness_error' if rc or not counts else ('passed' if int(counts[-1])==0 else 'tests_failed')
        attempt=dict(id=candidate,status=status,stages=stages,seconds=time.monotonic()-start,completed_monotonic=time.monotonic())
        attempts.append(attempt);emit('candidate_end',**attempt)
        if scheduler is not None:
            observed_start=time.monotonic();detail={}
            if policy=='format_typed':
                if status=='compile_failed':detail=parse_compile((folder/'compile.log').read_text(errors='replace'),chosen['patch'])
                elif status=='tests_failed':detail=parse_tests((folder/'test.log').read_text(errors='replace'))
            update=scheduler.observe(candidate,status,detail)
            emit('feedback_observed',id=candidate,status=status,detail=detail,update=update,seconds=time.monotonic()-observed_start)
        if status=='passed':
            returned=candidate;break
        if status in ('checkout_failed','source_span_mismatch','test_harness_error'):
            emit('result',status='infrastructure_error',returned_id='',attempts=attempts);return
    emit('result',status='returned' if returned else 'pool_exhausted',returned_id=returned,attempts=attempts)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--job',type=Path);p.add_argument('--cleanup',type=Path);p.add_argument('--deadline',type=float)
    a=p.parse_args()
    if a.cleanup:cleanup(a.root,a.cleanup)
    else:
        job=json.loads(a.job.read_text());job['deadline']=a.deadline;run(job)
