"""Predeclared development diagnostics: calibration and observable failure feedback.

Selectors never receive correctness, future runtime, or future validation outcomes.
Historical-duration replay is not a fresh wall-clock validation experiment.
"""
import argparse,csv,datetime,gzip,hashlib,json,math,time,zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit,logit,log_ndtr
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import average_precision_score,roc_auc_score
from optimization_score_hardneg import calibrate
from optimization_evaluate import prepare,simulate
from optimization_diagnostics import paired

def load(p):return json.loads(p.read_text())
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def save(p,v):
    q=p.with_suffix('.partial');q.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');q.replace(p)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def normal(x):return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)

def fit_meta(p,u,y,extra):
    x=np.column_stack([logit(np.clip(p,1e-6,1-1e-6)),np.log(np.maximum(u,1e-6))])[:,:2 if extra else 1]
    center=x.mean(0);scale=np.maximum(x.std(0),1e-6);x=(x-center)/scale
    def objective(theta):
        z=x@theta[:-1]+theta[-1];q=expit(z);penalty=.01*np.dot(theta[:-1],theta[:-1])
        value=np.mean(np.logaddexp(0,z)-y*z)+penalty
        gradient=np.r_[x.T@(q-y)/len(y)+.02*theta[:-1],np.mean(q-y)]
        return value,gradient
    initial=np.r_[np.ones(x.shape[1]),logit((y.sum()+.5)/(len(y)+1))]
    result=minimize(objective,initial,jac=True,method='L-BFGS-B',bounds=[(0,None)]+[(None,None)]*x.shape[1])
    assert result.success,result.message
    def apply(pp,uu):
        xx=np.column_stack([logit(np.clip(pp,1e-6,1-1e-6)),np.log(np.maximum(uu,1e-6))])[:,:x.shape[1]]
        return expit(((xx-center)/scale)@result.x[:-1]+result.x[-1])
    return apply,dict(center=center.tolist(),scale=scale.tolist(),weights=result.x[:-1].tolist(),intercept=float(result.x[-1]),
                      cal_candidates=len(y),cal_positives=int(y.sum()),objective=float(result.fun))

def meta_predictions(rows,folder,output):
    idx={r['id']:i for i,r in enumerate(rows)};bugs=np.asarray([r['defect'] for r in rows]);labels=np.array([-1 if r['correct'] is None else r['correct'] for r in rows])
    values=np.full((2,len(rows)),np.nan);history=[];fold_values=[]
    for fold in range(3):
        role=load(folder/f'fold-{fold}-roles.json');cal=np.array([idx[i] for i in role['calibration_ids']]);held=np.isin(bugs,role['out_of_fold_groups'])
        assert not set(bugs[cal])&set(bugs[held]);assert labels[cal].min()>=0
        raw=np.stack([np.load(folder/f'head-{fold}-{seed}.npz',allow_pickle=False)['raw'] for seed in (11,23,37,53,71)])
        members=calibrate(raw,load(folder/f'calibration-{fold}.json'));p=members.mean(0);u=members.std(0,ddof=1);vv=[]
        for model,extra in enumerate((False,True)):
            predict,params=fit_meta(p[cal],u[cal],labels[cal],extra);pred=predict(p,u);values[model,held]=pred[held];vv.append(pred)
            history.append(dict(fold=fold,model='mean_u' if extra else 'mean',parameters=params,calibration_ids=role['calibration_ids'],
                                held_out_defects=role['out_of_fold_groups'],training_scope='Same frozen outer-fold base head; meta-calibration only on that fold calibration defects'))
        fold_values.append(vv)
    assert np.isfinite(values[:,labels>=0]).all()
    missing=~np.isfinite(values[0]);values[:,missing]=np.asarray(fold_values).mean(0)[:,missing]
    save(output/'meta-calibration.json',history)
    return values

class Selector:
    def __init__(self,visible,policy):
        self.v=visible;self.policy=policy;self.failed_compile=[];self.failed_test=[]
    def select(self,available,remaining,budget):
        v=self.v;name=self.policy;ids=np.flatnonzero(available);p=v['p'][ids].copy()
        if name=='generation':return int(ids[np.argmax(v['generation'][ids])])
        if name in ('bonus','penalty','shuffled_bonus'):
            u=v['shuffled' if name=='shuffled_bonus' else 'u'][ids]
            p+=(-.5 if name=='penalty' else .5)*remaining/budget*u
        if name in ('meta_mean','meta_mean_u'):p=v[name][ids].copy()
        if name.startswith('feedback'):
            penalty=np.zeros(len(ids))
            for failures,stage in [(self.failed_compile,'compile'),(self.failed_test,'test')]:
                if not failures:continue
                kernel='lexical' if name=='feedback_lexical' or (name in ('feedback_stage','feedback_stage_deadline') and stage=='compile') else 'semantic'
                penalty+=v[kernel][np.ix_(ids,failures)].max(1)
            # Bounded demotion; no candidate is permanently removed on another candidate's failure.
            p*=np.exp(-math.log(2)*penalty)
        if name in ('deadline','feedback_stage_deadline'):
            p*=np.exp(log_ndtr((math.log(max(remaining,1e-9))-np.log(v['full_cost'][ids]))/v['sigma'][ids]))
        return int(ids[np.argmax(p)])
    def observe(self,index,status):
        if status=='compile_failed':self.failed_compile.append(index)
        elif status=='tests_failed':self.failed_test.append(index)

def replay(group,policy,budget,trace=False,metadata_charge=True):
    v=group['visible'];selector=Selector(v,policy);available=np.ones(len(v['p']),dtype=bool)
    feature=0. if policy=='generation' else v['feature']
    if metadata_charge:
        if policy=='feedback_lexical':feature+=v['lexical_seconds']
        if policy=='feedback_semantic':feature+=v['semantic_seconds']
        if policy in ('feedback_stage','feedback_stage_deadline'):feature+=v['lexical_seconds']+v['semantic_seconds']
        if policy in ('meta_mean','meta_mean_u'):feature+=v['meta_application_seconds']
    elapsed=min(feature,budget);returned=None;attempts=[];interrupted=None;decision_cpu=0.
    while available.any() and elapsed<budget:
        begin=time.perf_counter();i=selector.select(available,budget-elapsed,budget);decision_cpu+=time.perf_counter()-begin
        available[i]=False;remaining=budget-elapsed
        # The environment reveals only the chosen action's time and status after it completes.
        cost=group['observed_seconds'][i];status=group['observed_status'][i]
        if cost>remaining or status.endswith('timeout'):
            elapsed+=min(remaining,cost);interrupted=str(v['ids'][i]);break
        elapsed+=cost;attempts.append(str(v['ids'][i]));selector.observe(i,status)
        if status=='passed':returned=i;break
    label=None if returned is None else group['labels'][returned]
    result=dict(returned=int(returned is not None),known_correct=int(returned is not None and label==1),
        known_incorrect=int(returned is not None and label==0),unknown=int(returned is not None and label==-1),
        correct_upper=int(returned is not None and label!=0),elapsed=float(elapsed),started=len(attempts)+int(interrupted is not None),
        returned_id='' if returned is None else str(v['ids'][returned]),python_selector_seconds=decision_cpu)
    if trace:result.update(order=attempts,interrupted_id=interrupted or '')
    return result

def run(base,root):
    root.mkdir(exist_ok=True);out=root/'results';out.mkdir(exist_ok=True);protocol=load(root/'protocol.json')
    assert sha(Path(__file__))==protocol['code_sha256']
    previous=base/'redesign-20261207';scoring=base/'optimization-20261207/hard-negative-scores/hard-fusion5'
    allrows=read(previous/'pool-v2/manifest.jsonl');keep=[i for i,r in enumerate(allrows) if r['split']!='test'];rows=[allrows[i] for i in keep]
    assert len(rows)==4828 and len({r['defect'] for r in rows})==198
    predictions=list(csv.DictReader((scoring/'predictions.csv').open()));byid={r['id']:r for r in predictions};meta=meta_predictions(rows,scoring,out)
    stage=np.load(base/'stage-cost-20261207/results/stage-predictions.npz',allow_pickle=False)
    assert stage['ids'].tolist()==[r['id'] for r in rows]
    known=np.array([r['correct'] is not None for r in rows]);labels=np.array([-1 if r['correct'] is None else r['correct'] for r in rows]);p=np.array([float(byid[r['id']]['p']) for r in rows]);u=np.array([float(byid[r['id']]['u']) for r in rows])
    metrics=[]
    for name,pp in [('frozen_mean',p),('meta_mean',meta[0]),('meta_mean_u',meta[1])]:
        y=labels[known];q=pp[known];metrics.append(dict(model=name,brier=float(np.mean((q-y)**2)),average_precision=float(average_precision_score(y,q)),auc=float(roc_auc_score(y,q))))
    calibration_paired=paired({bug:float(np.mean((meta[0,inds]-labels[inds])**2)) for bug,inds in
          ((b,[i for i,r in enumerate(rows) if r['defect']==b and known[i]]) for b in sorted({r['defect'] for r in rows if r['correct'] is not None}))},
          {bug:float(np.mean((meta[1,inds]-labels[inds])**2)) for bug,inds in
          ((b,[i for i,r in enumerate(rows) if r['defect']==b and known[i]]) for b in sorted({r['defect'] for r in rows if r['correct'] is not None}))},
          sorted({r['defect'] for r in rows if r['correct'] is not None}))
    cache=np.load(previous/'features-batched.npz',allow_pickle=False);assert cache['ids'].tolist()==[r['id'] for r in allrows]
    x=cache['diff'][keep];h=cache['prefix'][keep];widths=cache['widths'].astype(int);groups={};representation_audit=[]
    ids_by_bug=defaultdict(list)
    for i,r in enumerate(rows):ids_by_bug[r['defect']].append(i)
    for bug,indices in sorted(ids_by_bug.items()):
        indices=sorted(indices,key=lambda i:rows[i]['id']);rs=[rows[i] for i in indices]
        start=time.perf_counter();blocks=[x[indices,-768:]];offset=0
        for width in widths:
            blocks.append(h[indices][:,[1,3,5,7,9],offset:offset+width].mean(1));offset+=width
        embedding=np.concatenate([normal(z-z.mean(0)) for z in blocks],axis=1);embedding=normal(embedding)
        semantic=np.maximum(0,np.clip(embedding@embedding.T,-1,1))**2;semantic_seconds=time.perf_counter()-start
        start=time.perf_counter();texts=[r['patch'] for r in rs]
        vector=TfidfVectorizer(token_pattern=r'(?u)\b\w+\b|[^\w\s]',lowercase=False).fit_transform(texts)
        lexical=np.clip((vector@vector.T).toarray(),0,1);lexical_seconds=time.perf_counter()-start
        modelrows=[byid[r['id']] for r in rs];costs=stage['values'][indices]
        generator=np.asarray([r['gen_score'] for r in rs]);unc=u[indices]
        rng=np.random.default_rng(int(hashlib.sha256(('uncertainty-shuffle-v1:'+bug).encode()).hexdigest()[:12],16))
        visible=dict(ids=np.asarray([r['id'] for r in rs]),p=p[indices],u=unc,shuffled=rng.permutation(unc),generation=generator,
            meta_mean=meta[0,indices],meta_mean_u=meta[1,indices],semantic=semantic,lexical=lexical,
            full_cost=np.maximum(costs[:,1]+costs[:,3]+costs[:,4],1e-6),sigma=costs[:,5],
            feature=sum(float(r['feature_seconds']) for r in modelrows),lexical_seconds=lexical_seconds,semantic_seconds=semantic_seconds,
            meta_application_seconds=0.)
        # Meta application is not re-timed per defect in this diagnostic; excluded cost is stated explicitly in the final record.
        groups[bug]=dict(visible=visible,observed_seconds=np.asarray([r['seconds'] for r in rs]),
                         observed_status=[r['status'] for r in rs],labels=labels[indices])
        np.savez_compressed(out/(bug+'-visible.npz'),**{k:v for k,v in visible.items() if not isinstance(v,dict)})
        representation_audit.append(dict(defect=bug,candidates=len(rs),semantic_seconds=semantic_seconds,lexical_seconds=lexical_seconds,
            probability_uncertainty_spearman=float(spearmanr(p[indices],unc).statistic) if len(rs)>1 and np.std(unc)>0 and np.std(p[indices])>0 else None,
            semantic_zero_pairs=int((semantic==0).sum()),known_correct=int((labels[indices]==1).sum())))
    del x,h,cache
    policies=protocol['policies'];budgets=protocol['budgets'];summaries=[];details={};checks=0
    # Identical mean and bonus arithmetic must reproduce the established simulator.
    oldgroups=prepare(rows,predictions,np.ones(len(rows)),np.ones(len(rows)))
    for bug,g in groups.items():
        for budget in budgets:
            for name,beta in [('mean',0),('bonus',.5)]:
                a=replay(g,name,budget,True);b=simulate(oldgroups[bug],dict(name='candidate',beta=beta,gamma=0,completion=False,signal='u'),budget,trace=True)
                assert (a['returned_id'],a['known_correct'],a['started'])==(b['returned_id'],b['correct_lower'],b['attempted']),(bug,budget,name,a,b)
                assert abs(a['elapsed']-b['elapsed'])<1e-6;checks+=1
    with gzip.open(out/'all-outcomes.jsonl.gz','wt') as stream:
        for name in policies:
            for budget in budgets:
                rs=[]
                for bug,g in groups.items():
                    value=replay(g,name,budget,True);row=dict(policy=name,budget=budget,defect=bug,**value);rs.append(row);details[name,budget,bug]=row;stream.write(json.dumps(row)+'\n')
                summary=dict(policy=name,budget=budget,**{k:sum(r[k] for r in rs) for k in ('known_correct','known_incorrect','unknown','correct_upper','returned','elapsed','started','python_selector_seconds')})
                summaries.append(summary)
            print('FINISHED',name,[r['known_correct'] for r in summaries if r['policy']==name],flush=True)
    comparisons=[]
    pairs=[('bonus','mean'),('penalty','mean'),('bonus','shuffled_bonus'),('meta_mean_u','meta_mean'),('feedback_lexical','mean'),
           ('feedback_semantic','mean'),('feedback_stage','mean'),('feedback_stage','feedback_lexical'),('feedback_stage_deadline','deadline'),('deadline','mean')]
    for left,right in pairs:
        for budget in budgets:
            aa={b:details[left,budget,b] for b in groups};bb={b:details[right,budget,b] for b in groups};lo=hi=0
            for bug in groups:
                if aa[bug]['returned_id']!=bb[bug]['returned_id']:
                    lo+=aa[bug]['known_correct']-bb[bug]['correct_upper'];hi+=aa[bug]['correct_upper']-bb[bug]['known_correct']
            comparisons.append(dict(left=left,right=right,budget=budget,unknown_label_delta_bounds=[lo,hi],
                **paired({b:v['known_correct'] for b,v in aa.items()},{b:v['known_correct'] for b,v in bb.items()},sorted(groups))))
    save(out/'baseline-invariance.json',dict(passed=True,comparisons=checks))
    save(out/'summary.json',summaries);save(out/'paired.json',comparisons);save(out/'representation-audit.json',representation_audit)
    save(out/'uncertainty-diagnostic.json',dict(candidate_metrics=metrics,paired_brier_improvement=calibration_paired,
        global_p_u_spearman=float(spearmanr(p,u).statistic),correct_candidates=int((labels==1).sum()),known_candidates=int(known.sum()),
        scope='OOF development diagnostic. Meta classifiers share identical calibration groups; p coefficient nonnegative, u coefficient unrestricted. No unseen test projects are scored.'))
    sourcefiles=[previous/'pool-v2/manifest.jsonl',previous/'features-batched.npz',scoring/'predictions.csv',base/'stage-cost-20261207/results/stage-predictions.npz',Path(__file__)]
    save(root/'provenance.json',dict(files={str(p):sha(p) for p in sourcefiles},test_rows_used=False,code_sha256=sha(Path(__file__))))
    save(root/'complete.json',dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),policies=len(policies),
        budgets=budgets,development_defects=len(groups),development_candidates=len(rows),replay_jobs=len(policies)*len(budgets)*len(groups),
        scope='Historical-duration DEVELOPMENT replay and mechanism diagnostic; not a new real runtime or untouched confirmation experiment',
        limitations=['Dynamic Python selector CPU time recorded separately, not added to historical replay deadline. Meta application and cost-estimator inference overhead are not charged; real timing is required before latency claims.',
                     'Semantic similarity is a heuristic, not behavioral equivalence. Failed neighbors never permanently exclude a candidate.',
                     'SeAPR is prior related work, not reproduced here: no full per-test validation matrix is claimed.']))
    records=[p for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and 'publication' not in p.parts]
    pub=root/'publication';pub.mkdir(exist_ok=True);archive=pub/'innovation2-diagnostic-data.zip';inventory=[]
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in records:
            data=p.read_bytes();name=str(p.relative_to(root));z.writestr(name,data);inventory.append(dict(path=name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))
        z.writestr('artifact-inventory.json',json.dumps(inventory,indent=2)+'\n')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for item in inventory:assert hashlib.sha256(z.read(item['path'])).hexdigest()==item['sha256']
    save(pub/'data-archive.json',dict(path=archive.name,bytes=archive.stat().st_size,sha256=sha(archive),files=len(inventory)))
    review=[dict(path=str(p.relative_to(root)),content=p.read_text()) for p in records if p.suffix=='.py' or p.name in ('protocol.json','sources.json','summary.json','paired.json','uncertainty-diagnostic.json','baseline-invariance.json','complete.json','provenance.json')]
    review.append(dict(path='publication/data-archive.json',content=(pub/'data-archive.json').read_text()));save(pub/'review-files.json',review)
    print('ALL DIAGNOSTICS COMPLETE',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);a=p.parse_args();run(a.base,a.root)
