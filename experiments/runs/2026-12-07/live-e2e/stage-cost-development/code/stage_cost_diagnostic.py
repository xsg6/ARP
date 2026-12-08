"""Exploratory development-only stage cost model, independent of ongoing live outcomes."""
import argparse,csv,json,math,time
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.special import log_ndtr
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from optimization_evaluate import read,save,features,fit_cost,prepare,simulate,cost_cv

def costs(rows):
    x=features(rows);project=np.array([r['project'] for r in rows])
    status=np.array([r['status'] for r in rows]);compiled=np.isin(status,['tests_failed','passed','test_timeout','test_harness_error'])
    stage=np.asarray([[float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds')] for r in rows])
    noncensored=np.asarray([not str(s).endswith('timeout') for s in status])
    result=np.empty((len(rows),6));audit=[]
    for held in sorted(set(project)):
        train=project!=held;test=~train
        valid_compile=train&np.isin(status,['compile_failed','tests_failed','passed','test_timeout'])
        classifier=make_pipeline(StandardScaler(),LogisticRegression(C=1.,max_iter=300,random_state=57))
        classifier.fit(x[valid_compile],compiled[valid_compile])
        pc=classifier.predict_proba(x)[:,1];predicted=[]
        masks=[train&(stage[:,0]>0)&noncensored,train&(status=='compile_failed')&(stage[:,1]>0),
            train&compiled&(stage[:,1]>0),train&np.isin(status,['tests_failed','passed'])&(stage[:,2]>0)]
        columns=[0,1,1,2]
        for mask,column in zip(masks,columns):
            assert mask.sum()>5
            model=fit_cost('log_linear',x[mask],stage[mask,column])
            predicted.append(np.maximum(model(x),1e-4))
        checkout,compile_fail,compile_ok,test_seconds=predicted
        complete=checkout+compile_ok+test_seconds
        observed=stage.sum(1)
        residual=train&compiled&noncensored&(observed>0)&(stage[:,2]>0)
        sigma=max(.35,float(np.std(np.log(observed[residual]/complete[residual]))))
        result[test]=np.column_stack([pc,checkout,compile_fail,compile_ok,test_seconds,np.full(len(rows),sigma)])[test]
        audit.append(dict(held_project=held,compile_training_rows=int(valid_compile.sum()),stage_training_rows=[int(m.sum()) for m in masks],full_validation_log_sigma=sigma))
    expected=result[:,1]+(1-result[:,0])*result[:,2]+result[:,0]*(result[:,3]+result[:,4])
    known=noncensored
    errors=defaultdict(list)
    for i,r in enumerate(rows):
        if known[i]:errors[r['defect']].append(abs(expected[i]-r['seconds']))
    return result,dict(leave_project_out=audit,defect_macro_mae=float(np.mean([np.mean(v) for v in errors.values()])))

def replay(g,policy,budget):
    elapsed=min(budget,g['feature']);available=np.ones(len(g['ids']),dtype=bool)
    scales=np.ones(4);sums=np.zeros(4);counts=np.zeros(4);returned=None;attempted=0
    while available.any() and elapsed<budget:
        remaining=budget-elapsed;ids=np.flatnonzero(available);c=g['stages'][ids]
        pc=c[:,0];check=c[:,1]*scales[0];fail=c[:,2]*scales[1];comp=c[:,3]*scales[2];test=c[:,4]*scales[3]
        expected=check+(1-pc)*fail+pc*(comp+test)
        complete=check+comp+test
        reward=np.maximum(g['p'][ids]+policy['beta']*remaining/budget*g['u'][ids],1e-15)
        priority=np.log(reward)-policy['gamma']*np.log(np.maximum(expected,1e-6))
        if policy['completion']:priority+=log_ndtr((math.log(remaining)-np.log(complete))/c[:,5])
        i=int(ids[np.argmax(priority)]);available[i]=False;attempted+=1
        if g['seconds'][i]>remaining or g['censored'][i]:
            elapsed+=min(remaining,g['seconds'][i]);break
        elapsed+=g['seconds'][i]
        if g['passed'][i]:returned=i;break
        if policy['online']:
            actual=g['observed_stages'][i];kind=2 if g['compiled'][i] else 1
            pairs=[(0,actual[0],g['stages'][i,1]),(kind,actual[1],g['stages'][i,kind+1])]
            if actual[2]>0 and g['compiled'][i]:pairs.append((3,actual[2],g['stages'][i,4]))
            for component,value,prediction in pairs:
                if value<=0:continue
                counts[component]+=1;sums[component]+=float(np.clip(np.log(value/prediction),-3,3))
                scales[component]=np.exp(sums[component]/(4+counts[component]))
    return dict(correct_lower=int(returned is not None and g['correct'][returned]==1),
        unknown=int(returned is not None and g['correct'][returned]==-1),returned=int(returned is not None),
        elapsed=float(elapsed),attempted=attempted,returned_id=str(g['ids'][returned]) if returned is not None else '')

def run(a):
    a.output.mkdir(parents=True,exist_ok=True)
    protocol=dict(scope='Exploratory development replay using historical stage timings only; ongoing live results are not inputs',
        budgets=[60,120,240,480],beta=[0,.5],gamma=[0,.5,1],completion=[False,True],online=[False,True],
        models=['hard-last','hard-fusion5'],selection='Sum lower-bound correct returns across all 4 budgets, then lower elapsed, simpler policy',
        cost_model='LOPO logistic compile success + separate log-linear checkout, failed compile, successful compile and tests',
        completion_definition='Chance of finishing FULL successful compile+test path, not merely finishing a cheap compilation failure',
        online_update='Observed completed stage durations only; four independent shrunk log scales; prior weight 4',
        additional_claim='Completion probability and stage-specific online estimation are extensions requiring separate ablation, not proof of the original cost denominator')
    save(a.output/'protocol.json',protocol)
    rows=[r for r in read(a.previous/'pool-v2/manifest.jsonl') if r['split']!='test']
    stage,cost_audit=costs(rows);winner,(old_cost,sigma),old_audit=cost_cv(rows)
    save(a.output/'cost-comparison.json',dict(stage_model=cost_audit,previous_selected=winner,previous_all=old_audit))
    ids=np.asarray([r['id'] for r in rows])
    np.savez_compressed(a.output/'stage-predictions.npz',ids=ids,values=stage,
        columns=np.asarray(['p_compile','checkout','compile_failure','compile_success','test','full_log_sigma']))
    trials=[];selected=[];detailed=[]
    lookup={r['id']:i for i,r in enumerate(rows)}
    for model in protocol['models']:
        pred=list(csv.DictReader((a.optimization/'hard-negative-scores'/model/'predictions.csv').open()))
        groups=prepare(rows,pred,old_cost,sigma)
        for g in groups.values():
            idx=[lookup[i] for i in g['ids']]
            g['stages']=stage[idx]
            g['observed_stages']=np.asarray([[float(rows[i].get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds')] for i in idx])
            g['compiled']=np.asarray([rows[i]['status'] in ('tests_failed','passed','test_timeout','test_harness_error') for i in idx])
        checks=0
        for g in groups.values():
            for budget in protocol['budgets']:
                old=simulate(g,dict(name='mean',signal='u',beta=0,gamma=0,completion=False),budget)
                new=replay(g,dict(beta=0,gamma=0,completion=False,online=False),budget)
                for k in ('correct_lower','unknown','returned','elapsed','attempted'):assert abs(old[k]-new[k])<1e-8,(k,old,new)
                checks+=1
        save(a.output/(model+'-baseline-invariance.json'),dict(passed=True,defect_budget_comparisons=checks))
        variants=[]
        for beta in protocol['beta']:
            for gamma in protocol['gamma']:
                for completion in protocol['completion']:
                    for online in protocol['online']:
                        policy=dict(beta=beta,gamma=gamma,completion=completion,online=online)
                        curve=[]
                        for budget in protocol['budgets']:
                            outcomes=[replay(g,policy,budget) for g in groups.values()]
                            curve.append(dict(budget=budget,**{k:sum(r[k] for r in outcomes) for k in ('correct_lower','unknown','returned','elapsed','attempted')}))
                        item=dict(model=model,policy=policy,by_budget=curve,lower_correct_sum=sum(r['correct_lower'] for r in curve),elapsed_sum=sum(r['elapsed'] for r in curve))
                        variants.append(item);trials.append(item)
        key=lambda r:(-r['lower_correct_sum'],r['elapsed_sum'],r['policy']['online'],r['policy']['completion'],r['policy']['gamma'],r['policy']['beta'])
        best=min(variants,key=key);selected.append(best)
        policies={'selected':best['policy'],'matched_no_uncertainty':dict(best['policy'],beta=0),
            'matched_static':dict(best['policy'],online=False),'matched_no_completion':dict(best['policy'],completion=False),
            'probability_only':dict(beta=0,gamma=0,completion=False,online=False)}
        for label,policy in policies.items():
            for budget in protocol['budgets']:
                for bug,g in groups.items():
                    detailed.append(dict(model=model,policy=label,budget=budget,defect=bug,**replay(g,policy,budget)))
        print(json.dumps(best),flush=True)
    save(a.output/'all-trials.json',trials);save(a.output/'selection.json',selected);save(a.output/'paired-outcomes.json',detailed)
    save(a.output/'complete.json',dict(completed=time.time(),models=2,trials=len(trials),scope=protocol['scope']))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('previous','optimization','output'):p.add_argument(k,type=Path)
    run(p.parse_args())
