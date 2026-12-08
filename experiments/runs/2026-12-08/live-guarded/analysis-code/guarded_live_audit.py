"""Reproduce decisions using only recorded fresh scores and completed observations."""
from pathlib import Path
import argparse,hashlib,json,sys
import numpy as np

def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def audit(root):
    sys.path.insert(0,str(root/'code'))
    from guarded_scheduler import Scheduler,predict_cost
    from live_feedback import Feedback,semantic_kernel
    protocol=read(root/'protocol.json');frozen=read(root/'execution-settings.json')
    unchanged=sha(root/'protocol.json')==frozen['protocol_sha256'] and all(sha(root/'code'/n)==v for n,v in frozen['code'].items()) and all(sha(Path(n))==v for n,v in frozen['dependencies'].items())
    inputs=sha(root/'online-input.jsonl')==protocol['online_input_sha256'] and sha(root/'cost-model.json')==protocol['cost_model_sha256']
    online={r['id']:r for r in map(json.loads,(root/'online-input.jsonl').read_text().splitlines())}
    model=read(root/'cost-model.json');checks=[];violations=[];traces={};jobs={}
    for path in sorted((root/'jobs').glob('*.json')):
        job=read(path);key=job['key'];events=[json.loads(s) for s in (root/'events'/(key+'.jsonl')).read_text().splitlines()]
        jobs[job['defect'],job['budget'],job['arm']]=job;traces[job['defect'],job['budget'],job['arm']]=events
        f=read(root/'features'/(key+'.json'));assert f['ok'],f
        ids=f['ids'];available=ids.copy();p=dict(zip(ids,f['p']));guard=None;feedback=None
        if job['arm']!='fusion5_mean':
            prepared=any(e.get('event')=='feedback_prepared' for e in events)
            if not prepared:
                assert job['status']=='budget_timeout';continue
            with np.load(root/'kernels'/(key+'.npz'),allow_pickle=False) as data:
                assert data['ids'].tolist()==ids;kernel=data['kernel']
                if job['arm']=='fusion5_guarded':
                    costs,sigma=predict_cost([online[i] for i in ids],model)
                    assert np.allclose(costs,data['stage_predictions'],rtol=1e-12,atol=1e-12)
                    assert np.array_equal(sigma,data['sigma'])
                    guard=Scheduler(f['p'],f['u'],costs,sigma,kernel,'guard_feedback_deadline_online')
                else:feedback=Feedback(ids,kernel)
            with np.load(root/'features'/(key+'.npz'),allow_pickle=False) as data:
                assert np.allclose(kernel,semantic_kernel(data['diff'],data['prefix']),rtol=1e-6,atol=1e-7)
        count=forced=deviations=observations=0;was_deviated=False
        for e in events:
            if e.get('event')=='selection':
                if guard is not None:
                    i,d=guard.select(e['remaining_seconds'],job['budget']);expected=ids[i];value=d['priority']
                    assert e['baseline_id']==ids[d['baseline_index']] and e['proposed_id']==ids[d['proposed_index']]
                    assert e['forced_baseline']==d['forced_baseline'] and e['deviated']==d['deviated']
                    assert np.allclose(e['stage_scales'],d['stage_scales'],rtol=1e-12,atol=1e-12)
                    assert not(was_deviated and e['deviated']);was_deviated=e['deviated']
                    forced+=int(e['forced_baseline']);deviations+=int(e['deviated'])
                else:
                    def priority(i):return feedback.score(i,p[i]) if feedback else p[i]
                    expected=max(available,key=priority);value=priority(expected)
                if e['id']!=expected or abs(value-e['priority'])>1e-10:violations.append(dict(key=key,expected=expected,actual=e['id']))
                available.remove(e['id']);count+=1
            elif e.get('event')=='candidate_end':
                if guard is not None:
                    guard.observe(ids.index(e['id']),e['status'],[e['stages'].get(s,{}).get('seconds',0.) for s in ('checkout','compile','test')]);observations+=1
                elif feedback:feedback.observe(e['id'],e['status']);observations+=1
        checks.append(dict(key=key,selections=count,forced_fallbacks=forced,deviations=deviations,completed_observations=observations))
    quality={(r['defect'],r['budget'],r['arm']):r for r in read(root/'analysis/paired-outcomes.json')};pairs=[];sensitivity=[]
    for other in ('fusion5_mean','fusion5_feedback'):
        for budget in protocol['budgets']:
            lower=upper=strict=0
            for bug in protocol['defects']:
                a=quality[bug,budget,'fusion5_guarded'];b=quality[bug,budget,other]
                if a['returned_id']!=b['returned_id']:
                    lower+=a['known_correct']-b['known_correct']-b['unknown'];upper+=a['known_correct']+a['unknown']-b['known_correct']
                strict+=int(a['known_correct'] and a['within_submission_budget'])-int(b['known_correct'] and b['within_submission_budget'])
                le=traces[bug,budget,'fusion5_guarded'];re=traces[bug,budget,other]
                ll=[e['id'] for e in le if e.get('event')=='selection'];rr=[e['id'] for e in re if e.get('event')=='selection']
                divergence=next((i for i in range(min(len(ll),len(rr))) if ll[i]!=rr[i]),None)
                pairs.append(dict(defect=bug,budget=budget,left='fusion5_guarded',right=other,
                    left_known_correct=a['known_correct'],right_known_correct=b['known_correct'],left_unknown=a['unknown'],right_unknown=b['unknown'],
                    same_returned_candidate=a['returned_id']==b['returned_id'],first_order_divergence=divergence,
                    left_order=ll,right_order=rr,left_seconds=a['decision_seconds'],right_seconds=b['decision_seconds']))
            sensitivity.append(dict(budget=budget,left='fusion5_guarded',right=other,unknown_label_delta_bounds=[lower,upper],strict_submission_known_correct_difference=strict))
    groups={read(p)['worker_pid'] for p in (root/'attempts').glob('*.json')};live=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            stat=(p/'stat').read_text().split(') ',1)[1].split()
            if int(stat[2]) in groups and stat[0]!='Z':live.append(dict(pid=p.name,group=stat[2]))
        except (FileNotFoundError,PermissionError,ProcessLookupError):pass
    result=dict(source_and_protocol_unchanged=unchanged,input_hashes_unchanged=inputs,violations=violations,choices_verified=sum(r['selections'] for r in checks),
        forced_fallbacks=sum(r['forced_fallbacks'] for r in checks),deviations=sum(r['deviations'] for r in checks),
        live_job_processes=live,work_directory_empty=not list((root/'work').iterdir()),jobs_checked=len(checks),
        unknown_label_sensitivity=sensitivity,pairs=pairs,checks=checks,
        limitation='The fallback constrains attempt order, not wall-clock regret, returned correctness, or safe exploration. All comparisons use the same inspected development cohort.')
    (root/'analysis/feedback-trace-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    assert unchanged and inputs and not violations and not live and result['work_directory_empty']
    print(json.dumps({k:v for k,v in result.items() if k not in ('checks','pairs')}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);audit(p.parse_args().root)
