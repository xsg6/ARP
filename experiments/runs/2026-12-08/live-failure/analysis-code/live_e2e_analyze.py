"""Analyze actual event traces; do not replace interrupted stages with historical times."""
import argparse,collections,datetime,fcntl,hashlib,json,statistics
from pathlib import Path
import numpy as np

def load(p):return json.loads(p.read_text())
def save(p,v):
    temporary=p.with_suffix('.partial');temporary.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n');temporary.replace(p)
def dist(values):
    if not values:return None
    a=np.asarray(values,dtype=float)
    return dict(n=len(a),mean=float(a.mean()),median=float(np.median(a)),p95=float(np.quantile(a,.95)),maximum=float(a.max()),sum=float(a.sum()))
def read_trace(path):return [json.loads(s) for s in path.read_text().splitlines()]
def paired(a,b):
    differences=np.asarray(a,dtype=float)-np.asarray(b,dtype=float)
    samples=np.random.default_rng(571207).choice(differences,(10000,len(differences))).sum(1)
    return dict(n=len(differences),count_difference=float(differences.sum()),wins=int((differences>0).sum()),losses=int((differences<0).sum()),
        paired_bootstrap_95_count_interval=np.quantile(samples,[.025,.975]).tolist(),
        limitation='Development-cohort descriptive bootstrap; not a new confirmatory test after model selection')

def analyze(root,previous):
    lock=(root/'analysis.lock').open('a');fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
    already_finished=(root/'complete.json').exists()
    protocol=load(root/'protocol.json')
    source={r['id']:r for r in read_trace(previous/'pool-v2/manifest.jsonl')}
    rows=[];outcomes=[];anomalies=[];groups=collections.defaultdict(list)
    jobs=sorted((root/'jobs').glob('*.json'))
    for path in jobs:
        r=load(path);events=read_trace(Path(r['events_path']))
        feature=r.get('feature_event');stages=collections.defaultdict(list)
        for e in events:
            if e.get('event')=='stage_end':stages[e['stage']].append(e['seconds'])
        active=None
        for e in events:
            if e.get('event')=='stage_start':active=dict(stage=e['stage'],id=e['id'])
            elif e.get('event')=='stage_end' and active and e['stage']==active['stage']:active=None
            if e.get('event')=='candidate_end':
                if 'candidate_load' in e['stages']:stages['candidate_load'].append(e['stages']['candidate_load']['seconds'])
                old=source[e['id']]
                if e['status']=='passed' and old['status']!='passed':
                    anomalies.append(dict(key=r['key'],id=e['id'],type='new_pass_historical_nonpass',old_status=old['status'],old_label=old['correct'],label_basis=old['label_basis']))
                if old['status']=='passed' and e['status'] not in ('passed','checkout_failed','source_span_mismatch','test_harness_error'):
                    anomalies.append(dict(key=r['key'],id=e['id'],type='historical_pass_new_nonpass',new_status=e['status'],old_label=old['correct']))
        returned=source.get(r['returned_id']);label=None if returned is None else returned['correct']
        disputed=bool(returned and label==0 and returned['status']!='passed' and returned['label_basis']=='local_test_failure_with_matching_controls')
        effective_label=None if disputed else label
        cleanup_path=root/'cleanup'/(r['key']+'.json');cleanup=load(cleanup_path) if cleanup_path.exists() else None
        selected=dict(defect=r['defect'],arm=r['arm'],budget=r['budget'],key=r['key'],status=r['status'],returned_id=r['returned_id'],
            known_correct=int(bool(returned) and effective_label==1),known_incorrect=int(bool(returned) and effective_label==0),
            unknown=int(bool(returned) and effective_label is None),historical_label_disputed=disputed,
            within_submission_budget=bool(returned) and r['submission_to_decision_seconds']<=r['budget'],
            decision_seconds=r['decision_seconds'],submission_to_decision_seconds=r['submission_to_decision_seconds'],
            admission_queue_seconds=r['admission_queue_seconds'],cancellation_reap_seconds=r['cancellation_reap_seconds'],
            event_persistence_seconds=r.get('event_persistence_seconds',0),decision_overshoot_seconds=r['decision_overshoot_seconds'],
            feedback_preparation_seconds=sum(e['seconds'] for e in events if e.get('event')=='feedback_prepared'),
            feedback_observation_seconds=sum(e['seconds'] for e in events if e.get('event')=='feedback_observed'),
            feature_seconds=feature['seconds'] if feature else 0.,score_seconds=feature.get('scoring_seconds') if feature else 0.,
            stage_seconds={k:sum(v) for k,v in stages.items()},completed_candidates=len(r['attempts']),
            started_candidates=sum(e.get('event')=='candidate_start' for e in events),interrupted_stage=active if r['status']=='budget_timeout' else None,
            cleanup=cleanup)
        rows.append(selected);groups[(r['budget'],r['arm'])].append(selected)
        for e in events:
            if e.get('event')=='candidate_end':outcomes.append(dict(job=r['key'],defect=r['defect'],arm=r['arm'],budget=r['budget'],**e))
    summaries=[]
    for (budget,arm),rs in sorted(groups.items()):
        summaries.append(dict(budget=budget,arm=arm,jobs=len(rs),returned=sum(bool(r['returned_id']) for r in rs),
            known_correct=sum(r['known_correct'] for r in rs),known_incorrect=sum(r['known_incorrect'] for r in rs),
            unknown=sum(r['unknown'] for r in rs),correct_upper=sum(r['known_correct']+r['unknown'] for r in rs),
            known_correct_within_submission_budget=sum(r['known_correct'] and r['within_submission_budget'] for r in rs),
            status_counts=dict(collections.Counter(r['status'] for r in rs)),
            interruption_stage_counts=dict(collections.Counter((r['interrupted_stage'] or {}).get('stage','outside_validation') for r in rs if r['status']=='budget_timeout')),
            completed_candidates=sum(r['completed_candidates'] for r in rs),started_candidates=sum(r['started_candidates'] for r in rs),
            timings={key:dist([r[key] for r in rs if r[key] is not None]) for key in ['decision_seconds','submission_to_decision_seconds','admission_queue_seconds','feature_seconds','feedback_preparation_seconds','feedback_observation_seconds','score_seconds','cancellation_reap_seconds','event_persistence_seconds','decision_overshoot_seconds']},
            completed_stage_time_totals={s:sum(r['stage_seconds'].get(s,0) for r in rs) for s in ('candidate_load','checkout','apply','compile','test')},
            cleanup_seconds=dist([r['cleanup']['seconds'] for r in rs if r['cleanup']])))
    pairs=[];lookup={(r['defect'],r['budget'],r['arm']):r for r in rows}
    for budget in protocol['budgets']:
        for left,right in [('fusion5_mean','last_mean'),('fusion5_uncertainty','last_uncertainty'),
            ('fusion5_uncertainty','fusion5_mean'),('last_uncertainty','last_mean'),('fusion5_uncertainty','generation'),('fusion5_feedback','fusion5_mean'),('fusion5_feedback','fusion5_uncertainty'),('fusion5_guarded','fusion5_mean'),('fusion5_guarded','fusion5_feedback'),('fusion5_format','fusion5_mean'),('fusion5_format_feedback','fusion5_format'),('fusion5_format_typed','fusion5_format_feedback'),('fusion5_format_typed','fusion5_format'),('fusion5_format_typed','fusion5_mean')]:
            bugs=[b for b in protocol['defects'] if (b,budget,left) in lookup and (b,budget,right) in lookup]
            if not bugs:continue
            aa=[lookup[b,budget,left] for b in bugs];bb=[lookup[b,budget,right] for b in bugs]
            pairs.append(dict(budget=budget,left=left,right=right,**paired([r['known_correct'] for r in aa],[r['known_correct'] for r in bb])))
    completed=len(rows)==protocol['expected_jobs']
    if already_finished:assert completed,'Complete marker contradicts jobs'
    feature_root=Path(protocol.get('shared_feature_service_root',root))
    features=[]
    for r in rows:
        p=feature_root/'features'/(r['key']+'.json')
        if p.exists():features.append(load(p))
    cleanups=[load(p) for p in (root/'cleanup').glob('*.json') if not p.stem.startswith('canary-')]
    attempts=[load(p) for p in (root/'attempts').glob('*.json') if not p.stem.startswith('canary-')]
    result=dict(generated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope=protocol['scope'],complete=completed,
        completed_jobs=len(rows),expected_jobs=protocol['expected_jobs'],cohort_defects=len(protocol['defects']),
        known_repairable_defects_in_cohort=len({r['defect'] for r in source.values() if r['defect'] in protocol['defects'] and r['correct']==1}),
        interpretation='Separate cohort-specific results. Frozen original candidates, warm resident encoders, no feature/score reuse. Admission queue and cleanup are not hidden; strict submission-budget success is reported separately.',
        cold_model_loading='Model initialization after Python imports is recorded in gpu-ready.json; it is not charged per admitted request and is not a separately measured cold end-to-end benchmark.',
        by_budget_arm=summaries,paired_correctness=pairs,anomalies=anomalies,
        feature_recoveries=[r for r in features if r.get('recoveries')],feature_failures=[r for r in features if not r['ok']],
        execution_attempts=len(attempts),infrastructure_attempts=[{k:r.get(k) for k in ('key','defect','arm','status','stop_reason','last_event','error')} for r in attempts if r['status']=='infrastructure_error'],
        attempt_decision_seconds_including_retries=sum(r['decision_seconds'] for r in attempts),
        cleanup_status_counts=dict(collections.Counter(r['status'] for r in cleanups)),
        cleanup_resource_seconds=dist([r['seconds'] for r in cleanups]),
        warnings=['Do not treat budget timeouts as infrastructure crashes. Interrupted stage durations are censored, never filled from historical data.',
            'Completed stage totals exclude the unfinished portion of the interrupted stage; decision_seconds contains that real elapsed time.',
            'Passed tests do not establish semantic correctness; unknown and disputed labels are retained as unknown.'])
    folder=root/'analysis';folder.mkdir(exist_ok=True)
    save(folder/'report.json',result);save(folder/'paired-outcomes.json',rows);save(folder/'candidate-outcomes.json',outcomes)
    print(json.dumps(dict(complete=completed,completed_jobs=len(rows),anomalies=len(anomalies),
        results=[{k:r[k] for k in ('budget','arm','jobs','known_correct','unknown','returned','status_counts')} for r in summaries]),ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('previous',type=Path)
    a=p.parse_args();analyze(a.root,a.previous)
