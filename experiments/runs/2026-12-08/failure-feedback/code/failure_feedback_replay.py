"""Preregistered development replay of format and failure-specific feedback controls."""
from pathlib import Path
import argparse,datetime,gzip,hashlib,json,time
import numpy as np
from failure_scheduler import FailureScheduler,POLICIES,implementation_checks

def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def replay(g,policy,budget,charge=True):
    v=g['visible'];spec=POLICIES[policy];t=time.perf_counter()
    s=FailureScheduler(v['ids'],v['p'],g['patches'],v['semantic'],g['baseline'],policy)
    setup=time.perf_counter()-t;elapsed=float(v['feature'])+(float(v['semantic_seconds']) if spec.get('feedback') else 0)+(setup if charge else 0)
    steps=[];returned=None;cpu=setup
    while s.available.any() and elapsed<budget:
        t=time.perf_counter();candidate,d=s.select();selection=time.perf_counter()-t;cpu+=selection
        if charge:elapsed+=selection
        i=s.index[candidate];remaining=max(0,budget-elapsed);cost=g['seconds'][i]
        d.update(id=candidate,status='interrupted',charged_seconds=min(cost,remaining));steps.append(d)
        if cost>remaining or g['statuses'][i].endswith('timeout'):
            elapsed+=min(cost,remaining);break
        elapsed+=cost;d['status']=g['statuses'][i]
        t=time.perf_counter();observed=s.observe(candidate,g['statuses'][i],g['details'][candidate]);update=time.perf_counter()-t;cpu+=update
        if charge:elapsed+=update
        d['feedback_update']=observed
        if g['statuses'][i]=='passed':
            if elapsed<=budget:returned=i
            break
    label=None if returned is None else g['labels'][returned]
    return dict(policy=policy,budget=budget,defect=g['bug'],returned_id='' if returned is None else str(v['ids'][returned]),
        known_correct=int(returned is not None and label==1),known_incorrect=int(returned is not None and label==0),
        unknown=int(returned is not None and label==-1),elapsed=min(budget,elapsed),started=len(steps),selector_cpu_seconds=cpu,steps=steps)
def run(base,root):
    protocol=read(root/'protocol.json')
    for n,v in protocol['code_sha256'].items():assert sha(root/'code'/n)==v
    for n,v in protocol['input_sha256'].items():assert sha(Path(n))==v
    save(root/'implementation-check.json',implementation_checks())
    byid={r['id']:r for r in map(json.loads,(base/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines()) if r['split']!='test'}
    details={r['id']:r for r in read(root/'historical-feedback.json')};baselines=read(root/'buggy-baselines.json');groups={}
    previous=base/'innovation2-mechanism-20261208/results'
    for path in sorted(previous.glob('*-visible.npz')):
        bug=path.name.removesuffix('-visible.npz');v=dict(np.load(path,allow_pickle=False));rows=[byid[str(i)] for i in v['ids']]
        groups[bug]=dict(bug=bug,visible=v,patches=[r['patch'] for r in rows],baseline=baselines[bug],details=details,
            seconds=np.asarray([r['seconds'] for r in rows]),statuses=[r['status'] for r in rows],labels=[-1 if r['correct'] is None else r['correct'] for r in rows])
    assert len(groups)==198 and sum(len(g['patches']) for g in groups.values())==4828
    reference={}
    with gzip.open(previous/'all-outcomes.jsonl.gz','rt') as f:
        for line in f:
            r=json.loads(line)
            if r['policy'] in ('mean','feedback_semantic'):reference[r['defect'],r['policy'],r['budget']]=r
    checks=0
    for g in groups.values():
        for b in protocol['budgets']:
            for policy,old in [('mean','mean'),('feedback','feedback_semantic')]:
                a=replay(g,policy,b,False);z=reference[g['bug'],old,b]
                assert a['returned_id']==z['returned_id']
                assert [s['id'] for s in a['steps'] if s['status']!='interrupted']==z['order']
                checks+=1
    out=root/'results';out.mkdir(exist_ok=True);summary=[];outcomes=[]
    with gzip.open(out/'all-traces.jsonl.gz','wt') as f:
        for policy in protocol['policies']:
            for budget in protocol['budgets']:
                rows=[]
                for g in groups.values():
                    r=replay(g,policy,budget);f.write(json.dumps(r)+'\n');r.pop('steps');rows.append(r);outcomes.append(r)
                summary.append(dict(policy=policy,budget=budget,**{k:sum(r[k] for r in rows) for k in ['known_correct','known_incorrect','unknown','elapsed','started','selector_cpu_seconds']}))
            print(json.dumps(dict(policy=policy,known_correct=[r['known_correct'] for r in summary if r['policy']==policy])),flush=True)
    lookup={(r['policy'],r['budget'],r['defect']):r for r in outcomes};paired=[];rng=np.random.default_rng(20261208);bugs=sorted(groups)
    for baseline in ['mean','format_feedback']:
        for policy in protocol['policies']:
            if policy==baseline:continue
            for budget in protocol['budgets']:
                aa=[lookup[policy,budget,b] for b in bugs];bb=[lookup[baseline,budget,b] for b in bugs]
                delta=np.array([a['known_correct']-b['known_correct'] for a,b in zip(aa,bb)]);lo=hi=0
                for a,b in zip(aa,bb):
                    if a['returned_id']!=b['returned_id']:
                        lo+=a['known_correct']-b['known_correct']-b['unknown'];hi+=a['known_correct']+a['unknown']-b['known_correct']
                boot=rng.choice(delta,(10000,len(bugs))).sum(1)
                paired.append(dict(policy=policy,baseline=baseline,budget=budget,delta=int(delta.sum()),wins=int((delta>0).sum()),losses=int((delta<0).sum()),
                    unknown_delta_bounds=[lo,hi],descriptive_bootstrap_interval=np.quantile(boot,[.025,.975]).tolist(),changed_defects={b:int(d) for b,d in zip(bugs,delta) if d}))
    save(out/'summary.json',summary);save(out/'outcomes.json',outcomes);save(out/'paired.json',paired)
    save(out/'baseline-invariance.json',dict(passed=True,comparisons=checks))
    save(root/'complete.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),replay_jobs=len(outcomes),scope='Historical development replay; cached fine-feedback extraction, measured selector CPU, not fresh end-to-end timing.'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);a=p.parse_args();run(a.base,a.root)
