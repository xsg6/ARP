"""Fixed development diagnostics of fallback, representation agreement and budget coupling."""
from pathlib import Path
from collections import defaultdict
import argparse, datetime, gzip, hashlib, json, time, math
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from guarded_scheduler import POLICIES,Scheduler,kernels,cost_features,predict_cost

def read(p):return json.loads(p.read_text())
def lines(p):return [json.loads(s) for s in p.read_text().splitlines()]
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def export_cost(base,root):
    rows=[r for r in lines(base/'redesign-20261207/pool-v2/manifest.jsonl') if r['split']!='test']
    x=cost_features(rows);projects=np.asarray([r['project'] for r in rows]);status=np.asarray([r['status'] for r in rows])
    observed=np.asarray([[float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds')] for r in rows])
    compiled=np.isin(status,['tests_failed','passed','test_timeout','test_harness_error'])
    uncensored=np.asarray([not s.endswith('timeout') for s in status]);models={}
    for held in sorted(set(projects)):
        train=projects!=held
        masks=[train&(observed[:,0]>0)&uncensored,train&(status=='compile_failed')&(observed[:,1]>0),
            train&compiled&(observed[:,1]>0),train&np.isin(status,['tests_failed','passed'])&(observed[:,2]>0)]
        records=[];values=[]
        for mask,col in zip(masks,[0,1,1,2]):
            net=make_pipeline(StandardScaler(),Ridge(alpha=10.));net.fit(x[mask],np.log(observed[mask,col]))
            scaler=net[0];reg=net[1];values.append(np.exp(np.clip(net.predict(x),-6,12)))
            records.append(dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),coef=reg.coef_.tolist(),
                intercept=float(reg.intercept_),training_rows=int(mask.sum())))
        full=values[0]+values[2]+values[3];mask=train&compiled&uncensored&(observed.sum(1)>0)&(observed[:,2]>0)
        sigma=max(.35,float(np.std(np.log(observed.sum(1)[mask]/full[mask]))))
        models[held]=dict(stages=records,sigma=sigma,training_projects=sorted(set(projects[train])))
    artifact=dict(by_held_project=models,scope='Exact export of previous frozen LOPO log-linear stage models. No parameter retuning.',
        feature_names=['log patch characters','log original characters','log buggy context characters','log relevant test-class count','log patch lines','generation rank score'],
        n_tests_source='Pre-existing Defects4J relevant-tests metadata from original buggy checkout; not candidate executed-test count')
    old=np.load(base/'stage-cost-20261207/results/stage-predictions.npz',allow_pickle=False);assert old['ids'].tolist()==[r['id'] for r in rows]
    max_error=0.
    for project in models:
        ix=np.flatnonzero(projects==project);pred,sigma=predict_cost([rows[i] for i in ix],artifact)
        max_error=max(max_error,float(abs(pred-old['values'][ix,1:5]).max()))
        assert np.allclose(pred,old['values'][ix,1:5],rtol=1e-10,atol=1e-10)
        assert np.allclose(sigma,old['values'][ix,5],rtol=1e-10,atol=1e-10)
    save(root/'cost-model.json',artifact);save(root/'cost-export-check.json',dict(passed=True,max_absolute_error=max_error))

def checks(root):
    rng=np.random.default_rng(571208);cases=0
    for n in range(2,50):
        p=np.arange(n,0,-1,dtype=float);cost=np.ones((n,4));sigma=np.ones(n)
        for _ in range(8):
            s=Scheduler(p,p*0,cost,sigma,np.eye(n),'guard_feedback');sequence=[]
            while s.available.any():
                # An adversarial proposed order checks the guard independently of feedback scoring.
                random_scores=rng.normal(size=n)
                s.priorities=lambda remaining,budget,z=random_scores:z
                i,d=s.select(100,100);sequence.append(i)
                s.observe(i,'compile_failed',[1,1,0])
            positions=np.argsort(sequence)+1
            assert np.all(positions<=2*np.arange(1,n+1));cases+=1
    s=Scheduler([.5,.4],[0,0],np.ones((2,4)),np.ones(2),np.eye(2),'deadline_online')
    i,_=s.select(20,20);s.observe(i,'tests_failed',[1,1,1]);assert np.allclose(s.scales,1)
    save(root/'implementation-check.json',dict(passed=True,adversarial_rank_bound_checks=cases,zero_residual_update_check=True,
        guard_claim='Without early stopping, baseline rank r is selected by attempt 2r. No guarantee for elapsed time, correctness, or finite-budget recall.'))

def replay(g,policy,budget,charge_cpu=True):
    spec=POLICIES[policy];v=g['visible'];start=time.perf_counter()
    kernel=g['consensus'] if spec.get('consensus') else v['semantic']
    s=Scheduler(v['p'],v['u'],g['stage'],v['sigma'],kernel,policy)
    initial=time.perf_counter()-start;overhead=v['feature']
    if spec.get('feedback'):overhead+=g['consensus_seconds'] if spec.get('consensus') else v['semantic_seconds']
    if spec.get('deadline'):overhead+=g['cost_seconds']
    elapsed=min(budget,overhead+(initial if charge_cpu else 0));steps=[];returned=None;interrupted='';cpu=initial
    while s.available.any() and elapsed<budget:
        t=time.perf_counter();i,d=s.select(budget-elapsed,budget);delta=time.perf_counter()-t;cpu+=delta
        if charge_cpu:elapsed+=delta
        ids=np.flatnonzero(s.available);correct=ids[g['labels'][ids]==1]
        # Evaluation-only rank diagnostics below; never passed into Scheduler.
        d['id']=str(v['ids'][i]);d['known_correct_selected']=int(g['labels'][i]==1)
        d['remaining_known_correct']=len(correct);d['status']='interrupted';d['actual_seconds_charged']=0.
        cost=g['seconds'][i];remaining=max(0,budget-elapsed)
        if cost>remaining or g['statuses'][i].endswith('timeout'):
            d['actual_seconds_charged']=min(remaining,cost);elapsed+=d['actual_seconds_charged'];interrupted=d['id'];steps.append(d);break
        elapsed+=cost;d['actual_seconds_charged']=float(cost);d['status']=g['statuses'][i]
        update_remaining=max(0,budget-elapsed)
        before=s.priorities(update_remaining,budget)
        t=time.perf_counter();s.observe(i,g['statuses'][i],g['observed_stage'][i]);delta=time.perf_counter()-t;cpu+=delta
        if charge_cpu:elapsed+=delta
        after=s.priorities(update_remaining,budget)
        if len(correct):
            def rank(score):
                order=ids[np.argsort(-score[ids],kind='stable')];return min(int(np.where(order==j)[0][0])+1 for j in correct)
            d['best_correct_rank_before_update']=rank(before);d['best_correct_rank_after_update']=rank(after)
        steps.append(d)
        if g['statuses'][i]=='passed':
            if elapsed<=budget:returned=i
            break
    label=None if returned is None else g['labels'][returned]
    return dict(policy=policy,budget=budget,defect=g['bug'],returned_id='' if returned is None else str(v['ids'][returned]),
        known_correct=int(returned is not None and label==1),known_incorrect=int(returned is not None and label==0),
        unknown=int(returned is not None and label==-1),elapsed=float(min(elapsed,budget)),started=len(steps),
        forced_fallbacks=sum(d['forced_baseline'] for d in steps),deviations=sum(d['deviated'] for d in steps),
        correct_rank_worsened=sum(d.get('best_correct_rank_after_update',0)>d.get('best_correct_rank_before_update',0) for d in steps),
        correct_rank_improved=sum(d.get('best_correct_rank_after_update',0)<d.get('best_correct_rank_before_update',0) for d in steps),
        selector_cpu_seconds=cpu,interrupted_id=interrupted,steps=steps)

def run(base,root):
    protocol=read(root/'protocol.json')
    for name,value in protocol['code_sha256'].items():assert sha(root/'code'/name)==value
    assert sha(root/'cost-model.json')==protocol['cost_model_sha256']
    out=root/'results';out.mkdir(exist_ok=True);rows=[r for r in lines(base/'redesign-20261207/pool-v2/manifest.jsonl') if r['split']!='test']
    byid={r['id']:r for r in rows};cost_artifact=read(root/'cost-model.json');oldroot=base/'innovation2-mechanism-20261208/results'
    groups={};cache=np.load(base/'redesign-20261207/features-batched.npz',allow_pickle=False);lookup={i:j for j,i in enumerate(cache['ids'])}
    # Materialize arrays once: the full cache contains old test rows, but only registered development IDs are sliced/used.
    x=cache['diff'];h=cache['prefix']
    inventory={};baseline_checks=0
    for path in sorted(oldroot.glob('*-visible.npz')):
        bug=path.name.removesuffix('-visible.npz');v=dict(np.load(path,allow_pickle=False));rs=[byid[i] for i in v['ids']]
        ix=[lookup[i] for i in v['ids']];t=time.perf_counter();sem,consensus=kernels(x[ix],h[ix]);kernel_time=time.perf_counter()-t
        assert np.allclose(sem,v['semantic'],atol=1e-7,rtol=1e-6)
        t=time.perf_counter();stage,sigma=predict_cost(rs,cost_artifact);cost_time=time.perf_counter()-t
        assert np.allclose(sigma,v['sigma']);assert np.allclose(stage[:,[0,2,3]].sum(1),v['full_cost'])
        groups[bug]=dict(bug=bug,visible=v,consensus=consensus,consensus_seconds=kernel_time,stage=stage,cost_seconds=cost_time,
            seconds=np.asarray([r['seconds'] for r in rs]),statuses=[r['status'] for r in rs],
            observed_stage=np.asarray([[float(r.get(k) or 0) for k in ('checkout_seconds','compile_seconds','test_seconds')] for r in rs]),
            labels=np.asarray([-1 if r['correct'] is None else r['correct'] for r in rs]))
        target=out/(bug+'-visible.npz');np.savez_compressed(target,ids=v['ids'],consensus=consensus,stage_predictions=stage)
        inventory[str(path)]=sha(path)
    del cache,x,h
    assert len(groups)==198 and sum(len(g['visible']['ids']) for g in groups.values())==4828
    assert {str(i) for g in groups.values() for i in g['visible']['ids']}==set(byid)
    reference={}
    with gzip.open(oldroot/'all-outcomes.jsonl.gz','rt') as f:
        for line in f:
            row=json.loads(line)
            if row['policy'] in ('mean','bonus','feedback_semantic'):reference[row['defect'],row['policy'],row['budget']]=row
    for g in groups.values():
        for budget in protocol['budgets']:
            for policy,oldname in [('mean','mean'),('bonus','bonus'),('feedback','feedback_semantic')]:
                a=replay(g,policy,budget,False);b=reference[g['bug'],oldname,budget]
                assert a['returned_id']==b['returned_id'] and a['known_correct']==b['known_correct']
                assert [s['id'] for s in a['steps'] if s['status']!='interrupted']==b['order']
                baseline_checks+=1
    summaries=[];details=[]
    with gzip.open(out/'all-traces.jsonl.gz','wt') as trace:
        for policy in protocol['policies']:
            for budget in protocol['budgets']:
                results=[]
                for g in groups.values():
                    row=replay(g,policy,budget);trace.write(json.dumps(row)+'\n');row.pop('steps');results.append(row);details.append(row)
                keys=['known_correct','known_incorrect','unknown','elapsed','started','forced_fallbacks','deviations','correct_rank_worsened','correct_rank_improved','selector_cpu_seconds']
                summaries.append(dict(policy=policy,budget=budget,**{k:sum(r[k] for r in results) for k in keys}))
            print(json.dumps(dict(policy=policy,correct=[r['known_correct'] for r in summaries if r['policy']==policy])),flush=True)
    paired=[];lookup={(r['policy'],r['budget'],r['defect']):r for r in details};bugs=sorted(groups);rng=np.random.default_rng(571208)
    for policy in protocol['policies']:
        if policy=='mean':continue
        for budget in protocol['budgets']:
            aa=[lookup[policy,budget,b] for b in bugs];bb=[lookup['mean',budget,b] for b in bugs]
            delta=np.array([a['known_correct']-b['known_correct'] for a,b in zip(aa,bb)]);lo=hi=0
            for a,b in zip(aa,bb):
                if a['returned_id']!=b['returned_id']:
                    lo+=a['known_correct']-b['known_correct']-b['unknown'];hi+=a['known_correct']+a['unknown']-b['known_correct']
            boot=rng.choice(delta,(10000,len(delta))).sum(1)
            paired.append(dict(policy=policy,baseline='mean',budget=budget,delta=int(delta.sum()),wins=int((delta>0).sum()),losses=int((delta<0).sum()),
                unknown_delta_bounds=[lo,hi],descriptive_bootstrap_interval=np.quantile(boot,[.025,.975]).tolist(),
                changed_defects={b:int(d) for b,d in zip(bugs,delta) if d}))
    save(out/'summary.json',summaries);save(out/'paired.json',paired);save(out/'outcomes.json',details)
    save(out/'baseline-invariance.json',dict(passed=True,comparisons=baseline_checks))
    for p in [base/'redesign-20261207/pool-v2/manifest.jsonl',base/'redesign-20261207/features-batched.npz',root/'cost-model.json']:
        inventory[str(p)]=sha(p)
    save(root/'input-hashes.json',inventory)
    save(root/'complete.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),replay_jobs=len(details),defects=len(groups),
        policies=len(protocol['policies']),scope='Development only, historical validation durations with measured selector CPU charged; not fresh real end-to-end timing or independent significance.'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);p.add_argument('--prepare',action='store_true');a=p.parse_args()
    if a.prepare:export_cost(a.base,a.root);checks(a.root)
    else:run(a.base,a.root)
