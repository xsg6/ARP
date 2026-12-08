"""Describe paired outcome changes from actual choices and censored stage logs."""
from pathlib import Path
import json

ROOT=Path('/home/keyan/TYY/thesis-experiments/live-failure-20261208')
def read(p):return json.loads(p.read_text())
assert read(ROOT/'analysis/report.json')['complete']
protocol=read(ROOT/'protocol.json')
quality={(r['defect'],r['budget'],r['arm']):r for r in read(ROOT/'analysis/paired-outcomes.json')}
cases=[];comparisons=[]
for left,right in [('fusion5_format','fusion5_mean'),('fusion5_format_feedback','fusion5_format'),('fusion5_format_typed','fusion5_format_feedback'),('fusion5_format_typed','fusion5_format'),('fusion5_format_typed','fusion5_mean')]:
    for budget in protocol['budgets']:
        same_returned=changed_order=0;lower=upper=delta=0
        for bug in protocol['defects']:
            a,b=[quality[bug,budget,arm] for arm in (left,right)]
            traces=[];orders=[]
            for r in (a,b):
                events=[json.loads(s) for s in (ROOT/'events'/(r['key']+'.jsonl')).read_text().splitlines()]
                selected=[e['id'] for e in events if e.get('event')=='selection'];orders.append(selected)
                costs={e['id']:e for e in events if e.get('event')=='candidate_end'}
                traces.append(dict(arm=r['arm'],returned_id=r['returned_id'],known_correct=r['known_correct'],known_incorrect=r['known_incorrect'],unknown=r['unknown'],
                    decision_seconds=r['decision_seconds'],submission_to_decision_seconds=r['submission_to_decision_seconds'],feature_seconds=r['feature_seconds'],
                    feedback_preparation_seconds=r['feedback_preparation_seconds'],interrupted_stage=r['interrupted_stage'],
                    attempted_candidates=[dict(id=i,completed=i in costs,status=costs[i]['status'] if i in costs else 'censored',
                        completed_seconds=costs[i]['seconds'] if i in costs else None,
                        stages=costs[i]['stages'] if i in costs else None) for i in selected]))
            divergence=next((i for i in range(min(map(len,orders))) if orders[0][i]!=orders[1][i]),None)
            changed_order+=divergence is not None;same_returned+=a['returned_id']==b['returned_id'];delta+=a['known_correct']-b['known_correct']
            if a['returned_id']!=b['returned_id']:
                lower+=a['known_correct']-b['known_correct']-b['unknown'];upper+=a['known_correct']+a['unknown']-b['known_correct']
                cases.append(dict(defect=bug,budget=budget,left=left,right=right,known_correct_delta=a['known_correct']-b['known_correct'],
                    first_observed_order_divergence=divergence,
                    explanation_class='Observed candidate order changed; inspect full stage traces before attributing all timing differences to it.' if divergence is not None else 'No observed order divergence on the common prefix; timing/budget exposure can explain the difference, but load causality is not established.',
                    traces=traces))
        comparisons.append(dict(budget=budget,left=left,right=right,pairs=len(protocol['defects']),same_returned_candidate=same_returned,
            changed_observed_order_prefix=changed_order,known_correct_delta=delta,unknown_label_delta_bounds=[lower,upper]))
result=dict(scope='Post-run explanation, not counterfactual completion-time estimation or causal machine-load isolation.',comparisons=comparisons,changed_return_cases=cases)
(ROOT/'analysis/paired-case-explanations.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(comparisons=comparisons,changed_return_cases=[{k:r[k] for k in ('defect','budget','left','right','known_correct_delta','first_observed_order_divergence')} for r in cases])))
