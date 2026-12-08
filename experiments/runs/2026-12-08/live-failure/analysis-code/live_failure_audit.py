"""Reproduce every live choice and parse selected diagnostic feedback independently."""
from pathlib import Path
import argparse,hashlib,json,sys
import numpy as np
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def audit(root):
    assert read(root/'analysis/report.json')['complete']
    sys.path.insert(0,str(root/'code'))
    from failure_scheduler import FailureScheduler,parse_compile,parse_tests
    from live_feedback import semantic_kernel
    protocol=read(root/'protocol.json');frozen=read(root/'execution-settings.json');baselines=read(root/'buggy-baselines.json')
    unchanged=sha(root/'protocol.json')==frozen['protocol_sha256'] and all(sha(root/'code'/n)==v for n,v in frozen['code'].items()) and all(sha(Path(n))==v for n,v in frozen['dependencies'].items())
    inputs=sha(root/'online-input.jsonl')==protocol['online_input_sha256'] and sha(root/'buggy-baselines.json')==protocol['buggy_baselines_sha256']
    online={r['id']:r for r in map(json.loads,(root/'online-input.jsonl').read_text().splitlines())}
    checks=[];violations=[];choices=0;diagnostics=0;test_progress=0;local_transfer=0;total_observation_seconds=0
    jobs=[read(p) for p in sorted((root/'jobs').glob('*.json'))]
    assert len(jobs)==protocol['expected_jobs']
    for job in jobs:
        key=job['key'];events=[json.loads(s) for s in (root/'events'/(key+'.jsonl')).read_text().splitlines()]
        if not any(e.get('event')=='feedback_prepared' for e in events):
            assert job['status']=='budget_timeout';checks.append(dict(key=key,selections=0,preparation_censored=True));continue
        f=read(root/'features'/(key+'.json'));assert f['ok'];ids=f['ids'];policy=job['arm'].removeprefix('fusion5_');kernel=None
        with np.load(root/'kernels'/(key+'.npz'),allow_pickle=False) as data:
            assert data['ids'].tolist()==ids
            if policy not in ('mean','format'):kernel=data['kernel']
        if kernel is not None:
            with np.load(root/'features'/(key+'.npz'),allow_pickle=False) as data:
                assert np.allclose(kernel,semantic_kernel(data['diff'],data['prefix']),rtol=1e-6,atol=1e-7)
        scheduler=FailureScheduler(ids,f['p'],[online[i]['patch'] for i in ids],kernel,baselines[job['defect']],policy)
        count=0;last_completed=None;observations=0
        for e in events:
            if e.get('event')=='selection':
                expected,d=scheduler.select();choices+=1;count+=1
                if expected!=e['id'] or abs(d['priority']-e['priority'])>1e-10:violations.append(dict(key=key,expected=expected,actual=e['id']))
                for field in ['format_flag','compile_penalty','low_test_penalty','high_test_bonus','observations']:
                    assert d[field]==e[field],(key,field)
                last_completed=None
            elif e.get('event')=='candidate_end':last_completed=e
            elif e.get('event')=='feedback_observed':
                assert last_completed and last_completed['id']==e['id'] and last_completed['status']==e['status']
                detail={}
                if policy=='format_typed' and e['status'] in ('compile_failed','tests_failed'):
                    folder=next((root/'logs'/key).glob('*-'+e['id']))
                    detail=parse_compile((folder/'compile.log').read_text(errors='replace'),online[e['id']]['patch']) if e['status']=='compile_failed' else parse_tests((folder/'test.log').read_text(errors='replace'))
                    diagnostics+=1
                assert detail==e['detail']
                update=scheduler.observe(e['id'],e['status'],detail);assert update==e['update']
                test_progress+=update['quality']=='progress';local_transfer+=bool(update['local_error_lines'] and update['affected_candidates'])
                observations+=1;total_observation_seconds+=e['seconds'];last_completed=None
        checks.append(dict(key=key,selections=count,completed_feedback_updates=observations))
    groups={read(p)['worker_pid'] for p in (root/'attempts').glob('*.json')};orphans=[]
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            body=path.read_text().split(') ',1)[1].split()
            if body[0]!='Z' and int(body[2]) in groups:orphans.append(dict(pid=int(path.parent.name),group=int(body[2])))
        except (OSError,ValueError,IndexError):continue
    result=dict(source_and_protocol_unchanged=unchanged,input_hashes_unchanged=inputs,violations=violations,choices_verified=choices,
        diagnostic_records_reparsed=diagnostics,observed_partial_test_progress_events=test_progress,observed_local_compile_transfer_events=local_transfer,
        total_feedback_observation_seconds=total_observation_seconds,jobs_checked=len(checks),checks=checks,live_job_processes=orphans,
        work_directory_empty=not list((root/'work').iterdir()),scope='Development study; all updates verified against only completed selected validations. No correctness label is a scheduler input.')
    (root/'analysis/feedback-trace-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    assert unchanged and inputs and not violations and not orphans and result['work_directory_empty']
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);audit(p.parse_args().root)
