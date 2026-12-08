"""Post-replay descriptive calibration audit; does not tune or change any scheduler."""
from pathlib import Path
import argparse,json,datetime
import numpy as np
from scipy.special import ndtr
from scipy.stats import norm

def run(base,root):
    rows=[json.loads(s) for s in (base/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines() if json.loads(s)['split']!='test']
    predictions=np.load(base/'stage-cost-20261207/results/stage-predictions.npz',allow_pickle=False)
    assert predictions['ids'].tolist()==[r['id'] for r in rows]
    stage=predictions['values'];median=stage[:,1]+stage[:,3]+stage[:,4];sigma=stage[:,5]
    observed=np.asarray([sum(float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds')) for r in rows])
    valid=np.asarray([r['status'] in ('passed','tests_failed') and float(r.get('test_seconds') or 0)>0 for r in rows])
    project=np.asarray([r['project'] for r in rows]);reports=[]
    for name in ['all']+sorted(set(project)):
        mask=valid if name=='all' else valid&(project==name)
        relative=observed[mask]/median[mask];z=np.log(relative)/sigma[mask]
        coverage=[]
        for nominal in (.5,.8,.9,.95):
            width=norm.ppf((1+nominal)/2);coverage.append(dict(nominal=nominal,observed=float((abs(z)<=width).mean())))
        by_budget=[]
        for budget in (60,120,240,480):
            pp=ndtr((np.log(budget)-np.log(median[mask]))/sigma[mask]);y=observed[mask]<=budget
            by_budget.append(dict(budget=budget,mean_predicted_completion=float(pp.mean()),observed_completion=float(y.mean()),brier=float(np.mean((pp-y)**2))))
        reports.append(dict(project=name,n=int(mask.sum()),median_actual_over_predicted=float(np.median(relative)),
            fraction_actual_above_predicted_median=float((relative>1).mean()),coverage=coverage,by_budget=by_budget))
    result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-replay exploratory audit of frozen held-project cost predictions; no policy/model modifications.',
        population='Only candidates with completed compilation and tests. This conditional audit does not estimate unconditional patch success probability.',
        censored_rows_excluded=sum(str(r['status']).endswith('timeout') for r in rows),reports=reports,
        limitations=['Right-censored rows excluded; intervals are uncalibrated log-residual approximations, not distribution-free guarantees.',
            'Statistics describe the historical timing collection, not current live-machine latency. All candidate rows share 198 inspected development defects.',
            'No additional policy search or recalibration is performed using this report.'])
    (root/'cost-coverage-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps([dict(project=r['project'],n=r['n'],median_ratio=r['median_actual_over_predicted'],coverage90=r['coverage'][2]['observed']) for r in reports]))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);a=p.parse_args();run(a.base,a.root)
