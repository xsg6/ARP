from common import *
import sys,signal,shutil

def main(job):
    import psutil
    work=Path(job['work']);work.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();records=[json.loads(s) for s in (ROOT/'live/online-input.jsonl').read_text().splitlines() if json.loads(s)['defect']==job['defect']]
    records=sorted(records,key=lambda r:r['id']);method=job['method']
    metadata={};feature_start=time.monotonic()
    save(Path(job['logs'])/'worker-start.json',dict(pid=os.getpid(),utc=utc(),cuda_visible=os.environ.get('CUDA_VISIBLE_DEVICES'),attempt=job['attempt']))
    if method=='generation':values=[r['gen_score'] for r in records]
    else:
        import numpy as np,torch
        torch.set_num_threads(2)
        if method.startswith('primary-'):
            from features import full_features
            from model import Network
            x,h,metadata=full_features(records);members=[]
            for seed in read(ROOT/'protocol.json')['seeds']:
                ck=torch.load(ROOT/'heads'/method/(str(seed)+'.pt'),map_location='cpu',weights_only=True)
                v=ck['variant'];net=Network(v['source'],v['pooling'],v['k'],widths=ck['widths']).eval();net.load_state_dict(ck['state'])
                with torch.inference_mode():members.append(net(torch.tensor(x),torch.tensor(h)).sigmoid().numpy())
            values=np.mean(members,axis=0).tolist()
        elif method=='apostle_adapted':
            from features import load_model
            from apostle import live_scores
            tok,net=load_model('unixcoder-base');values=live_scores(records,tok,net).tolist()
        elif method=='compass_adapted':
            from transformers import AutoTokenizer
            from compass_model import PairModel
            tok=AutoTokenizer.from_pretrained(MODELS/'bert-base-uncased',local_files_only=True)
            a=tok([r['buggy_context'] for r in records],padding='max_length',truncation=True,max_length=512,return_tensors='pt')['input_ids']
            b=tok([r['patched_context'] for r in records],padding='max_length',truncation=True,max_length=512,return_tensors='pt')['input_ids']
            device='cuda:'+str(max(range(torch.cuda.device_count()),key=lambda i:torch.cuda.mem_get_info(i)[0])) if torch.cuda.is_available() else 'cpu'
            members=[]
            for seed in read(ROOT/'protocol.json')['seeds']:
                ck=torch.load(ROOT/'external/compass'/('full-'+str(seed)+'.pt'),map_location='cpu',weights_only=True)
                net=PairModel(MODELS/'bert-base-uncased');net.load_state_dict(ck['state']);net.to(device).eval();part=[]
                with torch.inference_mode():
                    for i in range(0,len(records),2):part.extend(net(a[i:i+2].to(device),b[i:i+2].to(device)).sigmoid().cpu().numpy())
                members.append(part);del net,ck
                if torch.cuda.is_available():torch.cuda.empty_cache()
            values=np.mean(members,axis=0).tolist()
        else:raise ValueError(method)
    feature_seconds=time.monotonic()-feature_start
    # Cache is consulted only for parity auditing after fresh inference, not for ranking.
    parity=None
    if job.get('scores_file'):
        import numpy as np
        with np.load(job['scores_file']) as z:cached=dict(zip(z['ids'].tolist(),z['scores'].tolist()))
        assert all(bool(np.isfinite(v))==bool(np.isfinite(cached[r['id']])) for r,v in zip(records,values)), 'Fresh/cached score support changed'
        diffs=[abs(float(v)-cached[r['id']]) for r,v in zip(records,values) if np.isfinite(v) and np.isfinite(cached[r['id']])]
        parity=dict(max_absolute_score_error=max(diffs) if diffs else None,compared=len(diffs))
    import math
    order=sorted(range(len(records)),key=lambda i:(not math.isfinite(values[i]),-values[i] if math.isfinite(values[i]) else -records[i]['gen_score'],records[i]['id']))
    selected=[records[i] for i in order[:job['k']]]
    save(Path(job['logs'])/'fresh-ranking.json',dict(ids=[r['id'] for r in records],scores=[v if math.isfinite(v) else None for v in values],selected=[r['id'] for r in selected],parity=parity,feature_metadata=metadata,feature_seconds=feature_seconds))
    if parity and parity['max_absolute_score_error'] is not None:
        assert parity['max_absolute_score_error']<=.02,'Fresh/cached score parity failed; timing run stopped before validation'
    sys.path.insert(0,str(BASE/'full-analysis-code'))
    from full_suite import apply_edits,checkout_command,FAILURES,ENV
    env=dict(ENV,JAVA_TOOL_OPTIONS='-Djava.awt.headless=true -Xmx'+os.environ.get('RR_JAVA_HEAP','2g')+' -XX:ActiveProcessorCount=2')
    attempts=[]
    for index,row in enumerate(selected):
        begin=time.monotonic();deadline=begin+job['candidate_timeout'];item=read(BASE/'full-suite-combined/candidate-spool'/(row['id']+'.json'))
        repo=work/('candidate-'+str(index));logs=Path(job['logs'])/str(index);logs.mkdir()
        stages={}
        def command(stage,argv,cwd):
            remaining=deadline-time.monotonic()
            if remaining<=0:return 124
            t=time.monotonic()
            with (logs/(stage+'.log')).open('w') as f:
                p=subprocess.Popen(argv,cwd=cwd,stdout=f,stderr=subprocess.STDOUT,env=env)
                try:p.wait(timeout=remaining);rc=p.returncode
                except subprocess.TimeoutExpired:
                    try:children=psutil.Process(p.pid).children(recursive=True)
                    except psutil.NoSuchProcess:children=[]
                    for child in reversed(children):
                        try:child.kill()
                        except psutil.NoSuchProcess:pass
                    p.kill();p.wait();rc=124
            stages[stage]=dict(seconds=time.monotonic()-t,returncode=rc);return rc
        rc=command('checkout',checkout_command(item['executable'],item,'b',repo),work)
        status='checkout_timeout' if rc==124 else 'checkout_failed' if rc else None
        if status is None:
            t=time.monotonic()
            try:apply_edits(repo,item)
            except (OSError,ValueError) as e:status='source_span_mismatch';save(logs/'apply-error.json',dict(error=repr(e)))
            stages['apply']=dict(seconds=time.monotonic()-t)
        if status is None:
            rc=command('compile',[item['executable'],'compile'],repo)
            if rc:status='compile_timeout' if rc==124 else 'compile_failed'
        if status is None:
            rc=command('test',[item['executable'],'test'],repo);counts=FAILURES.findall((logs/'test.log').read_text(errors='replace')) if (logs/'test.log').exists() else []
            status='test_timeout' if rc==124 else 'test_harness_error' if rc or not counts else 'passed' if int(counts[-1])==0 else 'tests_failed'
        t=time.monotonic()
        if repo.exists():shutil.rmtree(repo)
        stages['cleanup']=dict(seconds=time.monotonic()-t)
        for stage in ['checkout','compile','test']:
            lp=logs/(stage+'.log')
            if lp.exists() and stages.get(stage,{}).get('returncode',0) and any(s in lp.read_text(errors='replace')[-8000:] for s in ['OutOfMemoryError','Cannot allocate memory','No space left on device']):
                status='infrastructure_resource_error'
        attempt=dict(id=row['id'],status=status,stages=stages,elapsed_seconds=time.monotonic()-begin)
        attempts.append(attempt);save(Path(job['logs'])/('attempt-'+str(index)+'.json'),attempt)
    shutil.rmtree(work)
    result=dict(job=job,status='completed',selected_ids=[r['id'] for r in selected],attempts=attempts,
                feature_seconds=feature_seconds,feature_metadata=metadata,score_parity=parity,worker_seconds=time.monotonic()-start,utc=utc())
    save(Path(job['result']),result)

if __name__=='__main__':
    main(read(sys.argv[1]))
