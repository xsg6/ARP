"""Matched 2x2 attribution and repeated shuffled-uncertainty diagnostic, development only."""
import argparse,csv,json,hashlib
from pathlib import Path
import numpy as np
from optimization_evaluate import read,save,cost_cv,prepare,simulate,totals
from optimization_diagnostics import paired

def run(n,previous):
    rows=[r for r in read(previous/'pool-v2/manifest.jsonl') if r['split']!='test']
    _,(cost,sigma),_=cost_cv(rows)
    policies={str(beta):dict(name='candidate',signal='u',beta=beta,gamma=0.,completion=False) for beta in (0.,.5)}
    outputs={};curves=[];groups={}
    for model in ('hard-last','hard-fusion5'):
        pred=list(csv.DictReader((n/'hard-negative-scores'/model/'predictions.csv').open()))
        groups[model]=prepare(rows,pred,cost,sigma)
        for beta,policy in policies.items():
            counts,curve=totals(groups[model],policy)
            curves.append(dict(model=model,beta=float(beta),gamma=0.,completion=False,by_budget=curve))
            for budget in (60,120,240,480):
                outputs[(model,beta,budget)]={b:simulate(g,policy,budget,True,'first',True) for b,g in groups[model].items()}
    comparisons=[];bugs=sorted(groups['hard-last'])
    for beta in policies:
        for budget in (60,120,240,480):
            a=outputs[('hard-fusion5',beta,budget)];b=outputs[('hard-last',beta,budget)]
            comparisons.append(dict(beta=float(beta),budget=budget,left='hard-fusion5',right='hard-last',
                **paired({k:v['correct_lower'] for k,v in a.items()},{k:v['correct_lower'] for k,v in b.items()},bugs)))
    save(n/'matched-factorial.json',dict(scope='Exploratory development diagnostic after model selection, all else matched',
        settings=dict(beta=[0.,.5],gamma=0.,completion=False,rule='first',features_charged=True),curves=curves,comparisons=comparisons))
    null=[];g=groups['hard-fusion5']
    policy=dict(policies['0.5'],signal='shuffled')
    for seed in range(100):
        for bug,group in g.items():
            local=int(hashlib.sha256(('repeat-'+str(seed)+':'+bug).encode()).hexdigest()[:12],16)
            group['shuffled']=np.random.default_rng(local).permutation(group['u'])
        _,curve=totals(g,policy)
        null.append(dict(seed=seed,lower_correct=[r['correct_lower'] for r in curve]))
    observed=next(r['by_budget'] for r in curves if r['model']=='hard-fusion5' and r['beta']==.5)
    values=np.asarray([r['lower_correct'] for r in null]);summary=[]
    for i,r in enumerate(observed):
        summary.append(dict(budget=r['budget'],observed_lower_correct=r['correct_lower'],
            shuffled_mean=float(values[:,i].mean()),shuffled_95_range=np.quantile(values[:,i],[.025,.975]).tolist(),
            fraction_shuffled_at_least_observed=float(np.mean(values[:,i]>=r['correct_lower']))))
    save(n/'repeated-shuffle-control.json',dict(scope='Post-selection development diagnostic; fractions are NOT confirmatory p-values',
        matched_policy=policy,repetitions=100,summary=summary,all_repetitions=null))
    print(json.dumps({'curves':curves,'shuffle_summary':summary}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('previous',type=Path)
    a=p.parse_args();run(a.root,a.previous)
