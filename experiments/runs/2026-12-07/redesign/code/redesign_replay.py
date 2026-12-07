"""Select scheduling parameters on development defects and replay the complete pool."""
import argparse,csv,json,math,statistics
import numpy as np
from collections import defaultdict
from pathlib import Path
from dataclasses import replace
from redo_schedule_design import Candidate,select_cost_model,fit_cost_model,digest,bootstrap
from redo_pruning_design import choose_policy

ARMS=('generation','probability','ratio','joint')
BUDGETS=(30,60,120,240,480)
BETAS=(0.,.05,.1,.25,.5)

def read(path):
    return [json.loads(s) for s in path.read_text().splitlines()]

def write_csv(path,rows):
    rows=list(rows)
    with path.open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def priority(row,arm,beta,remaining,budget):
    if arm=='generation': return row.generation
    if arm=='probability': return row.probability
    reward=beta*remaining/budget*row.uncertainty if arm=='joint' else 0.
    return (row.probability+reward)/row.archived_cost

def execute(items,arm,beta,budget,charged,rule='first'):
    # The secondary best-return rule requires calibrated scores even for generation-order scheduling.
    overhead=sum(r.overhead for r in items) if charged and (arm!='generation' or rule=='best') else 0.
    elapsed=min(budget,overhead);available=sorted(items,key=lambda r:r.identifier)
    order=[];returned=None;interrupted=None;execution=max(budget-overhead,1e-12)
    while available and elapsed<budget:
        remaining=budget-elapsed
        row=max(available,key=lambda r:priority(r,arm,beta,remaining,execution));available.remove(row)
        if row.seconds>remaining:
            interrupted=row.identifier;elapsed=budget;break
        elapsed+=row.seconds;order.append(row.identifier)
        if row.passed:
            if returned is None or (rule=='best' and row.probability>returned.probability):returned=row
            if rule=='first':break
    return dict(attempted=len(order)+int(interrupted is not None),returned_id=returned.identifier if returned else '',
        correct_lower=int(returned is not None and returned.correct==1),
        correct_upper=int(returned is not None and returned.correct!=0),
        unknown_returned=int(returned is not None and returned.correct is None),elapsed=elapsed,
        preparation_seconds=overhead,order=json.dumps(order),interrupted_id=interrupted or '')

def pruning_policy(groups,dev_defects,test_defects,arm):
    items=[r for rows in groups.values() for r in rows]
    index={r.identifier:i for i,r in enumerate(items)}
    scores=np.asarray([priority(r,arm,0,1,1) for r in items])
    dev=[]
    def ordered(defect):return sorted(groups[defect],key=lambda r:(-scores[index[r.identifier]],r.identifier))
    for defect in dev_defects:
        selected=ordered(defect)
        if not selected:continue
        hit=next((i+1 for i,r in enumerate(selected) if r.correct==1),None)
        dev.append((defect,np.asarray([index[r.identifier] for r in selected]),
                    np.r_[0.,np.cumsum([r.seconds for r in selected])],hit))
    policy=choose_policy(dev,scores,.95)
    results=[]
    for project,bug in test_defects:
        ranked=ordered((project,bug))
        selected=[r for r in ranked if scores[index[r.identifier]]>=policy['threshold']][:policy['k']]
        results.append(dict(project=project,bug=bug,known_repairable=int(any(r.correct==1 for r in ranked)),
            known_retained=int(any(r.correct==1 for r in selected)),validated=len(selected),
            seconds=sum(r.seconds for r in selected)+(sum(r.overhead for r in ranked) if arm!='generation' else 0)))
    return policy,results

def run(args):
    args.output.mkdir(parents=True,exist_ok=False)
    manifest=read(args.pool/'manifest.jsonl');roster=read(args.pool/'roster.jsonl')
    records={}
    for row in manifest:
        correct=None if row['correct'] is None else int(row['correct'])
        records[row['id']]=Candidate(row['id'],str(row['project']),str(row['bug']),row['split'],row['status'],
            float(row['seconds']),bool(row['passed']),correct,len(row['patch']),float(row['gen_score']))
    development=[r for r in records.values() if r.split!='test']
    selected,estimator,cost_folds,cost_errors=select_cost_model(development)
    dev_cost={project:fit_cost_model(selected,[r for r in development if r.project!=project and not r.status.endswith('timeout')])
              for project in {r.project for r in development}}
    dev_defects=[(str(r['project']),str(r['bug'])) for r in roster if r['split']!='test']
    test_defects=[(str(r['project']),str(r['bug'])) for r in roster if r['split']=='test']
    trials=[];decisions=[];selections={};rank_results=[];pruning=[];pruning_by_defect=[]
    for density in (1,3,5,10):
        groups=defaultdict(list)
        with (args.scored/f'prefix-{density}.csv').open() as stream:
            for row in csv.DictReader(stream):
                item=records[row['id']]
                groups[item.defect].append(replace(item,probability=float(row['p']),uncertainty=float(row['u']),
                    archived_cost=max(float((estimator if item.split=='test' else dev_cost[item.project])(item)),1e-6),overhead=float(row['feature_seconds'])))
        if sum(map(len,groups.values()))!=len(records):raise ValueError('A strategy lost candidate coverage')
        options=[]
        for beta in BETAS:
            outcomes=[execute(groups[key],'joint',beta,60,True) for key in dev_defects]
            row=dict(density=density,beta=beta,correct_lower=sum(r['correct_lower'] for r in outcomes),
                correct_upper=sum(r['correct_upper'] for r in outcomes),elapsed=sum(r['elapsed'] for r in outcomes))
            trials.append(row);options.append(row)
        winner=min(options,key=lambda r:(-r['correct_lower'],r['elapsed'],r['beta']))
        selections[str(density)]=winner
        for features in ('charged_measured_features','precomputed_features'):
            for arm in ARMS:
                beta=winner['beta'] if arm=='joint' else 0.
                for budget in BUDGETS:
                    for rule in ('first','best'):
                        for project,bug in test_defects:
                            result=execute(groups[project,bug],arm,beta,budget,features=='charged_measured_features',rule)
                            decisions.append(dict(density=density,features=features,arm=arm,beta=beta,budget=budget,rule=rule,
                                project=project,bug=bug,**result))
        for arm in ('generation','probability'):
            policy,outcomes=pruning_policy(groups,dev_defects,test_defects,arm)
            pruning.append(dict(density=density,arm=arm,**policy,
                test_known_repairable=sum(r['known_repairable'] for r in outcomes),
                test_known_retained=sum(r['known_retained'] for r in outcomes),
                test_seconds=sum(r['seconds'] for r in outcomes)))
            pruning_by_defect.extend(dict(density=density,arm=arm,**r) for r in outcomes)
            for k in (1,3,5,10,20):
                retained=0;repairable=0;elapsed=0.
                for defect in test_defects:
                    items=groups[defect];repairable+=any(r.correct==1 for r in items)
                    chosen=sorted(items,key=lambda r:(-priority(r,arm,0,1,1),r.identifier))[:k]
                    retained+=any(r.correct==1 for r in chosen)
                    elapsed+=sum(r.seconds for r in chosen)+ (sum(r.overhead for r in items) if arm!='generation' else 0)
                rank_results.append(dict(density=density,arm=arm,k=k,known_repairable_defects=repairable,
                    known_retained_defects=retained,seconds=elapsed))
        online=[]
        for group in groups.values():
            online.extend(dict(id=r.identifier,project=r.project,bug=r.bug,split=r.split,p=r.probability,u=r.uncertainty,
                cost=r.archived_cost,generation=r.generation,feature_seconds=r.overhead) for r in group)
        write_csv(args.output/f'online-input-{density}.csv',online)
    totals=defaultdict(lambda:defaultdict(float))
    for row in decisions:
        key=tuple(row[k] for k in ('density','features','arm','beta','budget','rule'))
        total=totals[key];total['defects']+=1
        for name in ('attempted','correct_lower','correct_upper','unknown_returned','elapsed'):total[name]+=row[name]
        total['returned']+=bool(row['returned_id'])
    summary=[dict(zip(('density','features','arm','beta','budget','rule'),key),**values) for key,values in totals.items()]
    paired=[]
    for density in (1,3,5,10):
        for features in ('charged_measured_features','precomputed_features'):
            for budget,rule in [(b,s) for b in BUDGETS for s in ('first','best')]:
                table={(r['project'],r['bug'],r['arm']):r for r in decisions if r['density']==density and r['features']==features and r['budget']==budget and r['rule']==rule}
                lower=[];upper=[]
                for project,bug in test_defects:
                    old,new=(table[project,bug,arm] for arm in ('ratio','joint'))
                    lower.append(0 if old['returned_id']==new['returned_id'] else new['correct_lower']-old['correct_upper'])
                    upper.append(0 if old['returned_id']==new['returned_id'] else new['correct_upper']-old['correct_lower'])
                estimate,lo,hi=bootstrap(lower) if lower==upper else (None,None,None)
                paired.append(dict(density=density,features=features,budget=budget,rule=rule,
                    difference_lower=sum(lower),difference_upper=sum(upper),difference_rate=estimate,ci_low=lo,ci_high=hi))
    for name,data in [('dev_beta_selection.csv',trials),('cost_selection.csv',cost_folds),('summary.csv',summary),
                      ('by_defect.csv',decisions),('paired.csv',paired),('retention_cost.csv',rank_results),
                      ('dev95_pruning.csv',pruning),('dev95_pruning_by_defect.csv',pruning_by_defect)]:
        write_csv(args.output/name,data)
    settings=dict(pool_manifest_sha256=digest(args.pool/'manifest.jsonl'),score_settings_sha256=digest(args.scored/'settings.json'),
        cost_model=selected,development_cost_errors=cost_errors,selected_beta=selections,candidates=len(records),
        test_candidates=sum(r.split=='test' for r in records.values()),test_defects=len(test_defects),
        main_budget=60,primary_return_rule='first',additional_return_rule='best',label_scope='Unknown labels retained, correctness bounded',
        cost_selection='Leave-project-out development model selection and OOF cost prediction; fit all development data only for test',
        timing_scope='Measured-duration replay with recorded feature charges; live deadline validation is a separate run',
        multiplicity='All densities and budgets reported; tests are exploratory on previously inspected projects')
    (args.output/'settings.json').write_text(json.dumps(settings,indent=2)+'\n')
    print(json.dumps(settings,indent=2),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('pool','scored','output'):ap.add_argument(key,type=Path)
    run(ap.parse_args())

