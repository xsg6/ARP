"""Freeze a label-blind project-stratified live engineering cohort before execution."""
import argparse,hashlib,json
from collections import defaultdict
from pathlib import Path

def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(root,previous,optimization):
    root.mkdir(parents=True,exist_ok=True)
    assert not (root/'protocol.json').exists(),'Do not overwrite a frozen experiment'
    rows=[json.loads(s) for s in (previous/'pool-v2/manifest.jsonl').read_text().splitlines()]
    development=[r for r in rows if r['split']!='test'];groups=defaultdict(list)
    for r in development:groups[r['defect']].append(r)
    seed='live-e2e-20261207-v1';selected=[]
    for project in ('Closure','Mockito','Time'):
        bugs=[bug for bug,rs in groups.items() if rs[0]['project']==project]
        selected.extend(sorted(bugs,key=lambda b:hashlib.sha256((seed+':'+b).encode()).hexdigest())[:8])
    arms=[dict(name='generation',mode=None,beta=0),dict(name='last_mean',mode='hard-last',beta=0),
        dict(name='last_uncertainty',mode='hard-last',beta=.5),dict(name='fusion5_mean',mode='hard-fusion5',beta=0),
        dict(name='fusion5_uncertainty',mode='hard-fusion5',beta=.5)]
    # Runtime receives no historical validation outcomes, correctness labels or validation durations.
    keys=('id','defect','project','bug','original','patch','buggy_context','patched_context','gen_score')
    online=[{k:r[k] for k in keys} for r in development]
    (root/'online-input.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in online))
    folds={}
    weights={}
    for mode in ('hard-last','hard-fusion5'):
        assignments=defaultdict(list)
        for fold in range(3):
            role=json.loads((optimization/'hard-negative-scores'/mode/f'fold-{fold}-roles.json').read_text())
            for bug in role['out_of_fold_groups']:assignments[bug].append(fold)
            for seed_number in (11,23,37,53,71):
                p=optimization/'hard-negative-scores'/mode/f'head-{fold}-{seed_number}.pt'
                weights[str(p)]=sha(p)
        folds[mode]={bug:assignments.get(bug,[0,1,2]) for bug in groups}
    save(root/'folds.json',folds)
    protocol=dict(scope='Prospective engineering/live replication on development data, not unseen confirmation',
        cohort_selection='8 defects per development project, smallest fixed SHA256(seed:defect), independent of labels/results',
        seed=seed,defects=selected,candidates=sum(len(groups[b]) for b in selected),arms=arms,budgets=[120,240],
        main_budget=240,repetitions=1,workers=8,expected_jobs=len(selected)*len(arms)*2,
        ranking='p + beta*(remaining/budget)*u; gamma=0, no completion-probability extension',
        return_rule='first test-passing candidate; late results rejected; unknown correctness retained as unknown',
        timing='Warm resident-model deployment: fresh tokenization/encoding/calibrated scoring and fresh checkout/apply/compile/test under each arm deadline. No feature/score cache reuse. Admission queue and model startup reported separately, including system total. Independent parent controls acceptance; cleanup asynchronous and measured separately.',
        boundary='Starts with already-generated fixed candidates, not LLM candidate generation. End-to-end here means candidate-pool-to-validation-decision.',
        scheduling='Defects ordered by seeded hash, arms and budgets independently rotated by seeded hash; one job per defect active at a time',
        oom='Immediately halve encoding batch 2->1; if still OOM reload 7B with CPU weight offload and record transition',
        retries='Budget timeouts are outcomes, not rerun. Infrastructure errors at most one automatic rerun; retain failed attempt and extra resource time.',
        subset_policy='Do not remove defects or replace them after outcomes are observed; results are cohort-specific, not overall benchmark repair rates',
        frozen_manifest_sha256=sha(previous/'pool-v2/manifest.jsonl'),online_input_sha256=sha(root/'online-input.jsonl'),
        checkpoints=weights,physical_gpus_selected_at_launch=[1],code_state='Code hashes are frozen after real canary, before main run',
        canary='Three explicit official-fix controls, one per project, separate from benchmark outcomes; timeout cancellation probe is also separate')
    save(root/'protocol.json',protocol)
    print(json.dumps({k:v for k,v in protocol.items() if k not in ('checkpoints',)},ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('root','previous','optimization'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.root,a.previous,a.optimization)
