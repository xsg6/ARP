"""Hierarchical log-timing decomposition, with each eligible defect equally weighted."""
from pathlib import Path
from collections import defaultdict
import datetime,hashlib,json
import numpy as np
BASE=Path('/home/keyan/TYY/thesis-experiments');ROOT=BASE/'live-guarded-20261208'
manifest=BASE/'redesign-20261207/pool-v2/manifest.jsonl';groups=defaultdict(list)
for r in map(json.loads,manifest.read_text().splitlines()):
    if r['split']=='test' or r['status'] not in ('passed','tests_failed') or float(r.get('test_seconds') or 0)<=0:continue
    elapsed=sum(float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds'))
    groups[r['project'],r['defect']].append(np.log(elapsed))
means={key:float(np.mean(v)) for key,v in groups.items()};grand=float(np.mean(list(means.values())))
projects=sorted({k[0] for k in groups});pm={p:float(np.mean([v for (project,bug),v in means.items() if project==p])) for p in projects}
components=dict(between_projects=float(np.mean([(pm[p]-grand)**2 for p,b in means])),
    between_defects_within_project=float(np.mean([(v-pm[p])**2 for (p,b),v in means.items()])),
    within_defects=float(np.mean([np.var(v) for v in groups.values()])))
total=sum(components.values());old=json.loads((BASE/'guarded-feedback-20261208/cost-variation-audit.json').read_text())['historical_structure']
assert np.isclose(total,old['between_defect_log_variance']+old['within_defect_log_variance'])
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-run explanatory historical diagnostic; no new policy or active model changes.',
    eligible_defects=len(groups),eligible_candidates=sum(map(len,groups.values())),components=components,
    variance_fractions={k:v/total for k,v in components.items()},
    project_log_mean_cost={p:dict(geometric_mean_seconds=float(np.exp(pm[p])),defects=sum(k[0]==p for k in groups)) for p in projects},
    limitations=['Equal defect weighting and equal candidate weighting within a defect. Completed compile-and-test paths only; compile failures and censored validations excluded.',
        'Between-project differences do not justify using future evaluation-project outcomes to fit or calibrate a held-project predictor.',
        'This decomposition does not establish causal hardware effects or a useful candidate-ranking feature.'],
    manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
(ROOT/'analysis').mkdir(exist_ok=True)
(ROOT/'analysis/cost-scale-decomposition.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
