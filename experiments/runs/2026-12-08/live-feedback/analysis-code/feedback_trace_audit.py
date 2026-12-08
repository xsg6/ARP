"""Verify every observed online choice and compare paired execution traces."""
from pathlib import Path
import argparse, collections, hashlib, json, sys
import numpy as np

def read(p):return json.loads(p.read_text())
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(root):
    sys.path.insert(0,str(root/'code'))
    from live_feedback import Feedback
    protocol=read(root/'protocol.json');frozen=read(root/'execution-settings.json')
    unchanged=(digest(root/'protocol.json')==frozen['protocol_sha256'] and
        all(digest(root/'code'/name)==sha for name,sha in frozen['code'].items()) and
        all(digest(Path(name))==sha for name,sha in frozen['dependencies'].items()))
    checks=[];lookup={};violations=[];uncaught=[]
    for path in sorted((root/'jobs').glob('*.json')):
        job=read(path);key=job['key'];feature=read(root/'features'/(key+'.json'))
        events=[json.loads(s) for s in (root/'events'/(key+'.jsonl')).read_text().splitlines()]
        lookup[job['defect'],job['budget'],job['arm']]=(job,events)
        if not feature['ok']:
            uncaught.append(dict(key=key,error=feature));continue
        ids=feature['ids'];p=dict(zip(ids,feature['p']));u=dict(zip(ids,feature['u']))
        remaining_ids=ids.copy();feedback=None
        if job['arm']=='fusion5_feedback':
            prep=[e for e in events if e.get('event')=='feedback_prepared']
            if not prep:
                if job['status']=='budget_timeout':continue
                violations.append(dict(key=key,reason='missing_feedback_preparation'));continue
            with np.load(root/'kernels'/(key+'.npz'),allow_pickle=False) as k:
                assert k['ids'].tolist()==ids
                feedback=Feedback(ids,k['kernel'])
        selections=0;observations=0
        for event in events:
            if event.get('event')=='selection':
                budget_remaining=event['remaining_seconds']
                def priority(i):
                    return feedback.score(i,p[i]) if feedback else p[i]+job['beta']*budget_remaining/job['budget']*u[i]
                expected=max(remaining_ids,key=priority)
                if event['id']!=expected or abs(event['priority']-priority(expected))>1e-12:
                    violations.append(dict(key=key,observed=event['id'],expected=expected))
                remaining_ids.remove(event['id']);selections+=1
            elif event.get('event')=='candidate_end' and feedback:
                feedback.observe(event['id'],event['status']);observations+=1
        checks.append(dict(key=key,selections=selections,observations=observations))
    quality={(r['defect'],r['budget'],r['arm']):r for r in read(root/'analysis/paired-outcomes.json')}
    sensitivity=[]
    for budget in protocol['budgets']:
        for other in ('fusion5_mean','fusion5_uncertainty'):
            lower=upper=0;strict_delta=0
            for bug in protocol['defects']:
                a=quality[bug,budget,'fusion5_feedback'];b=quality[bug,budget,other]
                if a['returned_id']!=b['returned_id']:
                    lower+=a['known_correct']-b['known_correct']-b['unknown']
                    upper+=a['known_correct']+a['unknown']-b['known_correct']
                strict_delta+=int(a['known_correct'] and a['within_submission_budget'])-int(b['known_correct'] and b['within_submission_budget'])
            sensitivity.append(dict(budget=budget,left='fusion5_feedback',right=other,
                unknown_label_delta_bounds=[lower,upper],strict_submission_known_correct_difference=strict_delta))
    pairs=[]
    for bug in protocol['defects']:
        for budget in protocol['budgets']:
            left,le=lookup[bug,budget,'fusion5_feedback'];right,re=lookup[bug,budget,'fusion5_mean']
            li=[e['id'] for e in le if e.get('event')=='selection'];ri=[e['id'] for e in re if e.get('event')=='selection']
            common=min(len(li),len(ri));divergence=next((i for i in range(common) if li[i]!=ri[i]),None)
            lq=quality[bug,budget,'fusion5_feedback'];rq=quality[bug,budget,'fusion5_mean']
            pairs.append(dict(defect=bug,budget=budget,same_returned_candidate=left['returned_id']==right['returned_id'],
                same_observed_selection_prefix=divergence is None,first_order_divergence=divergence,
                feedback_attempts=li,mean_attempts=ri,
                feedback_known_correct=lq['known_correct'],mean_known_correct=rq['known_correct'],
                feedback_unknown=lq['unknown'],mean_unknown=rq['unknown'],
                feedback_decision_seconds=left['decision_seconds'],mean_decision_seconds=right['decision_seconds']))
    states={}
    for p in (root/'attempts').glob('*.json'):
        job=read(p);pid=job['worker_pid'];proc=Path('/proc')/str(pid)/'stat'
        if proc.exists():
            state=proc.read_text().split(') ',1)[1].split()[0]
            if state!='Z':states[str(pid)]=state
    result=dict(source_and_protocol_unchanged=unchanged,choices_verified=sum(r['selections'] for r in checks),
        feedback_completed_observations=sum(r['observations'] for r in checks),violations=violations,
        feature_errors=uncaught,live_worker_processes=states,jobs_checked=len(checks),
        changed_order_pairs=sum(not r['same_observed_selection_prefix'] for r in pairs),
        same_return_pairs=sum(r['same_returned_candidate'] for r in pairs),paired_cases=len(pairs),
        pairs=pairs,checks=checks,unknown_label_sensitivity=sensitivity,
        interpretation='Trace audit replays only observed completed failures against saved fresh kernels. Different deadline outcomes can reflect machine timing; order changes and return changes are reported separately.')
    (root/'analysis/feedback-trace-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    assert unchanged and not violations and not states
    print(json.dumps({k:v for k,v in result.items() if k not in ('pairs','checks')}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);run(p.parse_args().root)
