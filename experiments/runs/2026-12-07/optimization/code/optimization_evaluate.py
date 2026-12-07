"""Select and diagnose revised ranking/scheduling exclusively on development defects."""
import argparse,csv,gzip,hashlib,json,math,time
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.special import log_ndtr
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from optimization_score import read,save

BUDGETS=(60,120,240,480)
BETAS=(0.,.25,.5,1.)
GAMMAS=(0.,.5,1.)

def features(rows):
    return np.asarray([[np.log1p(len(r['patch'])),np.log1p(len(r['original'])),np.log1p(len(r['buggy_context'])),
        np.log1p(r['n_tests']),np.log1p(r['patch'].count('\n')+1),float(r['gen_score'])] for r in rows])

def fit_cost(name,x,y):
    if name=='global_median':
        value=float(np.median(y));return lambda a:np.full(len(a),value)
    if name=='size_band_median':
        edges=np.unique(np.quantile(x[:,0],[1/3,2/3]));groups=np.searchsorted(edges,x[:,0],side='right')
        median={g:float(np.median(y[groups==g])) for g in np.unique(groups)};fallback=float(np.median(y))
        return lambda a:np.array([median.get(i,fallback) for i in np.searchsorted(edges,a[:,0],side='right')])
    if name=='log_linear':model=make_pipeline(StandardScaler(),Ridge(alpha=10.))
    else:model=HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=7,l2_regularization=5,min_samples_leaf=20,early_stopping=False,random_state=57)
    model.fit(x,np.log(y));return lambda a:np.exp(np.clip(model.predict(a),-6,12))

def cost_cv(rows):
    x=features(rows);y=np.asarray([r['seconds'] for r in rows]);project=np.asarray([r['project'] for r in rows])
    valid=np.asarray([not r['status'].endswith('timeout') and r['seconds']>0 for r in rows])
    names=('global_median','size_band_median','log_linear','histogram_tree')
    details=[];models={}
    for name in names:
        predicted=np.empty(len(rows));sigma=np.empty(len(rows));errors=defaultdict(list);sigmas={}
        for held in sorted(set(project)):
            train=(project!=held)&valid;test=project==held;model=fit_cost(name,x[train],y[train])
            predicted[test]=model(x[test]);s=max(.35,float(np.std(np.log(y[train])-np.log(model(x[train])))))
            sigma[test]=s;sigmas[held]=s
            for i in np.flatnonzero(test&valid):errors[rows[i]['defect']].append(abs(predicted[i]-y[i]))
        macro=float(np.mean([np.mean(v) for v in errors.values()]));details.append(dict(model=name,defect_macro_mae=macro,sigma_by_held_project=sigmas))
        models[name]=(predicted,sigma)
    winner=min(details,key=lambda r:(r['defect_macro_mae'],names.index(r['model'])))
    return winner,models[winner['model']],details

def prepare(rows,predictions,cost,sigma):
    byid={r['id']:r for r in predictions};bybug=defaultdict(list)
    for i,r in enumerate(rows):bybug[r['defect']].append(i)
    groups={}
    for bug,ids in sorted(bybug.items()):
        ids=sorted(ids,key=lambda i:rows[i]['id']);scores=[byid[rows[i]['id']] for i in ids]
        g=dict(ids=np.asarray([rows[i]['id'] for i in ids]),seconds=np.asarray([rows[i]['seconds'] for i in ids]),
            passed=np.asarray([bool(rows[i]['passed']) for i in ids]),correct=np.asarray([-1 if rows[i]['correct'] is None else rows[i]['correct'] for i in ids]),
            censored=np.asarray([rows[i]['status'].endswith('timeout') for i in ids]),cost=cost[ids],sigma=sigma[ids],
            generation=np.asarray([rows[i]['gen_score'] for i in ids]),
            p=np.asarray([float(r['p']) for r in scores]),u=np.asarray([float(r['u']) for r in scores]),
            entropy=np.asarray([float(r['entropy']) for r in scores]),feature=float(sum(float(r['feature_seconds']) for r in scores)))
        seed=int(hashlib.sha256(('57:'+bug).encode()).hexdigest()[:12],16)
        g['shuffled']=np.random.default_rng(seed).permutation(g['u']);groups[bug]=g
    return groups

def simulate(g,policy,budget,charged=True,rule='first',trace=False):
    generation=policy['name']=='generation';overhead=g['feature'] if charged and (not generation or rule=='best') else 0.
    elapsed=min(overhead,budget);available=np.ones(len(g['ids']),dtype=bool);returned=None;order=[];interrupted=None
    log_scale=0.;observations=0;log_ratio_sum=0.
    while available.any() and elapsed<budget:
        remaining=budget-elapsed;ids=np.flatnonzero(available)
        if generation:priority=g['generation'][ids]
        else:
            uncertainty=g[policy.get('signal','u')][ids]
            reward=np.maximum(g['p'][ids]+policy['beta']*remaining/budget*uncertainty,1e-15)
            predicted=np.maximum(g['cost'][ids],1e-6)
            priority=np.log(reward)-policy['gamma']*(np.log(predicted)+log_scale)
            if policy['completion']:
                priority+=log_ndtr((math.log(remaining)-np.log(predicted)-log_scale)/g['sigma'][ids])
        i=int(ids[np.argmax(priority)]);available[i]=False
        if g['seconds'][i]>remaining or g['censored'][i]:
            interrupted=str(g['ids'][i]);elapsed+=min(remaining,g['seconds'][i]);break
        elapsed+=g['seconds'][i];order.append(str(g['ids'][i]))
        if policy.get('completion',False):
            observations+=1;log_ratio_sum+=float(np.clip(math.log(max(g['seconds'][i],1e-6)/g['cost'][i]),-3,3))
            log_scale=log_ratio_sum/(4+observations)
        if g['passed'][i]:
            if returned is None or (rule=='best' and g['p'][i]>g['p'][returned]):returned=i
            if rule=='first':break
    result=dict(correct_lower=int(returned is not None and g['correct'][returned]==1),
        correct_upper=int(returned is not None and g['correct'][returned]!=0),
        unknown=int(returned is not None and g['correct'][returned]==-1),returned=int(returned is not None),
        attempted=len(order)+int(interrupted is not None),elapsed=float(elapsed))
    if trace:result.update(returned_id=str(g['ids'][returned]) if returned is not None else '',order=order,interrupted_id=interrupted or '')
    return result

def totals(groups,policy,budgets=BUDGETS):
    result={k:0. for k in ('correct_lower','correct_upper','unknown','returned','attempted','elapsed')}
    bybudget=[]
    for budget in budgets:
        counts=dict(result.fromkeys(result,0.))
        for g in groups.values():
            outcome=simulate(g,policy,budget)
            for k,v in outcome.items():counts[k]+=v;result[k]+=v
        bybudget.append(dict(budget=budget,**counts))
    return result,bybudget

def order_key(row):
    p=row['policy'];return (-row['totals']['correct_lower'],row['totals']['elapsed'],p['beta'],p['completion'],p['gamma'])

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    rows=[r for r in read(args.previous/'pool-v2/manifest.jsonl') if r['split']!='test']
    winner,(cost,sigma),cost_details=cost_cv(rows);save(args.output/'cost-selection.json',dict(selected=winner,all_models=cost_details))
    variants=sorted([p for directory in args.predictions for p in directory.iterdir() if p.is_dir() and (p/'predictions.csv').exists()])
    selected=[];summaries=[];retention=[]
    with gzip.open(args.output/'selected-outcomes.jsonl.gz','wt') as traces,(args.output/'selection-trials.jsonl').open('w') as trials:
        for path in variants:
            predictions=list(csv.DictReader((path/'predictions.csv').open()))
            assert len(predictions)==len(rows) and {r['id'] for r in predictions}=={r['id'] for r in rows}
            groups=prepare(rows,predictions,cost,sigma);options=[];cached={}
            for signal in ('u','entropy','shuffled'):
                for beta in BETAS:
                    for gamma in GAMMAS:
                        for completion in (False,True):
                            policy=dict(name='candidate',signal=signal,beta=beta,gamma=gamma,completion=completion)
                            key=(signal if beta else 'zero',beta,gamma,completion)
                            if key not in cached:cached[key]=totals(groups,policy)
                            counts,bybudget=cached[key]
                            row=dict(model=path.name,policy=policy,totals=counts,by_budget=bybudget);options.append(row)
                            trials.write(json.dumps(row)+'\n')
            choose=lambda candidates:min(candidates,key=order_key)
            joint=choose([r for r in options if r['policy']['signal']=='u'])
            no_uncertainty=choose([r for r in options if r['policy']['beta']==0])
            entropy_control=choose([r for r in options if r['policy']['signal']=='entropy'])
            shuffle_control=choose([r for r in options if r['policy']['signal']=='shuffled'])
            baseline=dict(name='ratio',signal='u',beta=0.,gamma=1.,completion=False)
            policies={'generation':dict(baseline,name='generation'),'mean':dict(baseline,name='mean',gamma=0.),
                'ratio':baseline,'best_development_cost':no_uncertainty['policy'],'joint':joint['policy'],
                'matched_no_uncertainty':dict(joint['policy'],beta=0.),'entropy_control':entropy_control['policy'],
                'shuffled_control':shuffle_control['policy']}
            decision=dict(model=path.name,selected_joint=joint,selected_cost=no_uncertainty,
                entropy_control=entropy_control,shuffled_control=shuffle_control,
                scope='Development selection only, all original generated candidates retained; auxiliary references never evaluated')
            selected.append(decision)
            for label,policy in policies.items():
                for charged in (True,False):
                    for rule in ('first','best'):
                        for budget in BUDGETS:
                            count=defaultdict(float)
                            for bug,g in groups.items():
                                result=simulate(g,policy,budget,charged,rule,True)
                                traces.write(json.dumps(dict(model=path.name,policy=label,budget=budget,feature_charged=charged,rule=rule,defect=bug,**result))+'\n')
                                for k in ('correct_lower','correct_upper','unknown','returned','attempted','elapsed'):count[k]+=result[k]
                            summaries.append(dict(model=path.name,policy=label,budget=budget,feature_charged=charged,rule=rule,**count))
            # Cost/coverage is reported at the same fixed K for every scoring variant.
            for k in (1,3,5,10,20):
                retain=0;repairable=0;seconds=0.
                for g in groups.values():
                    ranked=np.argsort(-g['p'],kind='stable')[:k]
                    repairable+=bool((g['correct']==1).any());retain+=bool((g['correct'][ranked]==1).any())
                    seconds+=float(g['seconds'][ranked].sum())+g['feature']
                retention.append(dict(model=path.name,k=k,known_repairable=repairable,known_retained=retain,seconds=seconds))
            print('Selected',path.name,joint['policy'],joint['totals'],flush=True)
    save(args.output/'selection.json',selected);save(args.output/'summary.json',summaries);save(args.output/'retention.json',retention)
    save(args.output/'complete.json',dict(completed=time.time(),variants=len(variants),development_candidates=len(rows),
        main_budget=240,budgets=BUDGETS,scope='Development-only measured-duration replay; not a held-out or live timing result',
        timing='Uses historical validation and measured extraction/head inference; live setup/cleanup stalls and tiny Python/calibration overhead are not reconstructed',
        cost_feedback='Observed completed validation durations only; completion-aware extension uses a shrunk per-defect log-scale. Fixed-ratio common rescaling does not change priority order.',
        selection='Mean lower-bound correct returns across all four budgets, then elapsed cost, smaller beta and simpler policy. All grid results retained.'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('previous',type=Path);p.add_argument('output',type=Path)
    p.add_argument('predictions',nargs='+',type=Path);run(p.parse_args())
