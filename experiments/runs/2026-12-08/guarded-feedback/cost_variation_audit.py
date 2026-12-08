"""Exploratory timing structure and same-repository history diagnostic.

No active live policy, cost predictor, or parameter is changed by this analysis.
"""
from pathlib import Path
from collections import defaultdict
import argparse,datetime,json,hashlib
import numpy as np
from scipy.stats import spearmanr,norm

def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def quantile(values,weights,q):
    order=np.argsort(values);v=np.asarray(values)[order];w=np.asarray(weights)[order]
    return float(np.interp(q,np.cumsum(w)/w.sum(),v))
def spread(values):
    x=np.asarray(values,dtype=float)
    return dict(n=len(x),median=float(np.median(x)),q10=float(np.quantile(x,.1)),q90=float(np.quantile(x,.9))) if len(x) else None

def run(base,root):
    rows=[json.loads(s) for s in (base/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines() if json.loads(s)['split']!='test']
    old=np.load(base/'stage-cost-20261207/results/stage-predictions.npz',allow_pickle=False)
    assert old['ids'].tolist()==[r['id'] for r in rows]
    records=[];bybug=defaultdict(list)
    for i,r in enumerate(rows):
        if r['status'] not in ('passed','tests_failed') or float(r.get('test_seconds') or 0)<=0:continue
        y=sum(float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds'))
        row=dict(id=r['id'],defect=r['defect'],project=r['project'],actual=y,
            old_median=float(old['values'][i,[1,3,4]].sum()),old_sigma=float(old['values'][i,5]))
        records.append(row);bybug[r['defect']].append(row)
    means=[];within=[];cv=[];rhos=[]
    for bug,rs in bybug.items():
        y=np.array([r['actual'] for r in rs]);pred=np.array([r['old_median'] for r in rs]);z=np.log(y)
        means.append(float(z.mean()));within.append(float(z.var()))
        if len(rs)>=3:cv.append(float(y.std()/y.mean()))
        if len(rs)>=4 and y.std()>1e-8 and pred.std()>1e-8:rhos.append(float(spearmanr(y,pred).statistic))
    between=float(np.var(means));inside=float(np.mean(within))
    # Leave one ENTIRE defect out, rather than mixing candidates from the held defect.
    evaluations=[]
    for held,rs in sorted(bybug.items()):
        project=rs[0]['project'];training={b:rr for b,rr in bybug.items() if b!=held and rr[0]['project']==project}
        assert training and all(b!=held for b in training)
        train=np.array([r['actual'] for rr in training.values() for r in rr]);weights=np.array([1/len(rr) for rr in training.values() for r in rr])
        q05,q50,q95=[quantile(train,weights,q) for q in (.05,.5,.95)]
        actual=np.array([r['actual'] for r in rs]);oldpred=np.array([r['old_median'] for r in rs]);sigma=np.array([r['old_sigma'] for r in rs])
        evaluations.append(dict(defect=held,project=project,n=len(rs),other_training_defects=len(training),
            history_median=q50,history_interval90=[q05,q95],history_mae=float(np.mean(abs(actual-q50))),
            frozen_lopo_mae=float(np.mean(abs(actual-oldpred))),history_coverage90=float(np.mean((actual>=q05)&(actual<=q95))),
            frozen_lopo_coverage90=float(np.mean(abs(np.log(actual/oldpred)/sigma)<=norm.ppf(.95)))))
    regime=[]
    for project in ['all']+sorted({r['project'] for r in evaluations}):
        e=[r for r in evaluations if project=='all' or r['project']==project]
        regime.append(dict(project=project,defects=len(e),candidate_rows=sum(r['n'] for r in e),
            **{k:float(np.mean([r[k] for r in e])) for k in ['history_mae','frozen_lopo_mae','history_coverage90','frozen_lopo_coverage90']}))
    repeated=defaultdict(list);sources=[]
    for name in ['live-e2e-20261207','live-e2e-repairable-20261207','live-feedback-20261208']:
        path=base/name/'analysis/candidate-outcomes.json'
        if not path.exists():continue
        sources.append(dict(path=str(path),sha256=sha(path)))
        for r in read(path):
            if r['status'] not in ('passed','tests_failed'):continue
            value=sum(r['stages'].get(s,{}).get('seconds',0.) for s in ('checkout','compile','test'))
            if value>0:repeated[r['defect'],r['id']].append(value)
    stable={key:v for key,v in repeated.items() if len(v)>=3};same_cv=[float(np.std(v)/np.mean(v)) for v in stable.values()]
    paired=defaultdict(list)
    for (bug,candidate),v in stable.items():paired[bug].append(np.log(v))
    decomposed=[]
    for bug,groups in paired.items():
        if len(groups)<2:continue
        inside=float(np.mean([np.var(v) for v in groups]));between=float(np.var([np.mean(v) for v in groups]))
        decomposed.append(dict(defect=bug,repeated_candidates=len(groups),within_candidate_log_variance=inside,
            between_candidate_log_variance=between,within_candidate_variance_fraction=inside/(inside+between) if inside+between else None))
    result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-replay exploratory diagnostic, fixed simple history baseline, no repair-policy selection or modifications.',
        historical_structure=dict(compiled_candidates=len(records),defects=len(bybug),between_defect_log_variance=float(np.var(means)),
            within_defect_log_variance=float(np.mean(within)),between_defect_variance_fraction=float(np.var(means)/(np.var(means)+np.mean(within))),
            within_defect_runtime_cv=spread(cv),within_defect_frozen_prediction_spearman=spread(rhos)),
        history_regime_comparison=regime,history_per_defect=evaluations,
        repeated_live_candidates=dict(n=len(stable),runtime_cv=spread(same_cv),eligible_multi_candidate_defects=decomposed,sources=sources),
        limitations=['The history baseline has access to OTHER defects in the same repository; frozen LOPO deliberately has none. This is an information-availability comparison, not an equal-information model improvement.',
            'The history median and interval are constant across candidates of one defect, so multiplying every candidate score by their common completion probability cannot improve within-defect ordering.',
            'Only completed compilation-plus-test paths are evaluated; compile failures and censored paths are excluded.',
            'Empirical 5%-95% history envelopes have no formal conformal guarantee.',
            'Repeated live timings combine earlier rounds with different load/cache conditions and selected executed candidates. They are not a controlled repeatability experiment or a representative sample of the full pool.',
            'No outcomes from the currently running guarded live round enter this diagnostic.'])
    (root/'cost-variation-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(structure=result['historical_structure'],regime_comparison=regime,repeated_candidates=len(stable),same_candidate_cv=spread(same_cv))))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);a=p.parse_args();run(a.base,a.root)
