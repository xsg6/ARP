"""Hindsight support limits of the frozen development pool, evaluation only."""
from pathlib import Path
from collections import defaultdict,Counter
import json,datetime
import numpy as np
BASE=Path('/home/keyan/TYY/thesis-experiments');ROOT=BASE/'failure-feedback-20261208'
rows=[r for r in map(json.loads,(BASE/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines()) if r['split']!='test'];groups=defaultdict(list)
for r in rows:groups[r['defect']].append(r)
details=[]
for bug,rs in sorted(groups.items()):
    v=np.load(BASE/'innovation2-mechanism-20261208/results'/(bug+'-visible.npz'),allow_pickle=False)
    byid={r['id']:r for r in rs};ordered=[byid[str(v['ids'][i])] for i in np.argsort(-v['p'],kind='stable')]
    correct=[r for r in rs if r['correct']==1];unknown=[r for r in rs if r['correct'] is None];passing=[r for r in ordered if r['status']=='passed']
    details.append(dict(defect=bug,candidates=len(rs),known_correct_candidates=len(correct),unknown_candidates=len(unknown),
        unknown_test_passing_candidates=sum(r['status']=='passed' for r in unknown),
        cheapest_known_correct_historical_seconds=min(r['seconds'] for r in correct) if correct else None,
        historical_feature_seconds=float(v['feature']),mean_first_known_correct_rank=next((i+1 for i,r in enumerate(ordered) if r['correct']==1),None),
        mean_first_test_passing_label=passing[0]['correct'] if passing else 'none',
        mean_first_test_passing_id=passing[0]['id'] if passing else '',
        known_correct_blocked_by_earlier_noncorrect_passing=bool(correct and passing and passing[0]['correct']!=1)))
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-replay evaluation-only pool-support and timing bounds. Correctness labels are not scheduler inputs.',
    defects=len(details),candidates=len(rows),known_correct_candidates=sum(r['known_correct_candidates'] for r in details),
    defects_with_known_correct_candidate=sum(r['known_correct_candidates']>0 for r in details),
    defects_without_known_correct_candidate=sum(r['known_correct_candidates']==0 for r in details),
    defects_with_unknown_candidate=sum(r['unknown_candidates']>0 for r in details),
    defects_with_unknown_test_passing_candidate=sum(r['unknown_test_passing_candidates']>0 for r in details),
    known_repairable_defects_blocked_by_first_noncorrect_passing=[r['defect'] for r in details if r['known_correct_blocked_by_earlier_noncorrect_passing']],
    hindsight_budget_eligible_known_repairs=[dict(budget=b,defects=sum(r['cheapest_known_correct_historical_seconds'] is not None and r['cheapest_known_correct_historical_seconds']+r['historical_feature_seconds']<=b for r in details)) for b in [60,120,240,480]],
    limitations=['The fixed pool has an upper bound on known-correct repair count; defects with only unknown candidates cannot be declared semantically unrepairable.',
        'Hindsight timing eligibility selects using true labels and historical timings. It is an explanatory bound, not a deployable baseline or guaranteed current-machine result.',
        'A known-wrong or unknown test-passing early return can block later known-correct candidates. This first-passing stopping rule is part of the frozen task.',
        'Increasing support requires new validated candidates or better correctness evidence; that changes the experimental problem and requires a new frozen protocol.'],details=details)
(ROOT/'candidate-support-audit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ['details','limitations']}))
