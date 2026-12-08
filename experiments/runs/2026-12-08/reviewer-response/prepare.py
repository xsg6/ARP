from common import *
import collections, shutil

def make_split(data, excluded):
    bugs = sorted({r['defect'] for r in data if r['project'] not in excluded})
    n = max(1, round(len(bugs)*.2))
    for trial in range(1000):
        order = sorted(bugs, key=lambda b:hashlib.sha256(f'reviewer-split-20261208:{trial}:{b}'.encode()).hexdigest())
        val = set(order[:n]); fit=set(order[n:])
        counts = [collections.Counter(r['correct'] for r in data if r['status']=='passed' and r['correct'] in (0,1) and r['defect'] in part) for part in (fit,val)]
        if all(c[0]>=2 and c[1]>=2 for c in counts):
            return dict(fit_defects=sorted(fit),validation_defects=sorted(val),
                        target_defects=sorted({r['defect'] for r in data if r['project'] in excluded}),
                        split_trial=trial, passing_known_counts=[dict(c) for c in counts])
    raise ValueError('No feasible grouped development partition for '+str(excluded))

if __name__=='__main__':
    assert not (ROOT/'frozen.json').exists(), 'Preparation is one-time'
    for folder in ['logs','results','heads','source','publication','live','cases','external','work']:
        (ROOT/folder).mkdir(exist_ok=True)
    shutil.copy2(PRIOR/'manifest.jsonl',ROOT/'manifest.jsonl')
    data=rows(); old=read(PRIOR/'split.json')
    splits={'primary':{k:old[k] for k in ['fit_defects','validation_defects','target_defects']}}
    for project in sorted({r['project'] for r in data}):
        splits['lopo-'+project]=make_split(data,{project})
    for split in splits.values():
        a,b,c=[set(split[k]) for k in ['fit_defects','validation_defects','target_defects']]
        assert not a&b and not a&c and not b&c
        split['label_counts']={part:dict(collections.Counter(f"{r['status']}:{r['correct']}" for r in data if r['defect'] in split[part+'_defects'])) for part in ['fit','validation','target']}
    save(ROOT/'splits.json',splits)
    variants=[]
    for split in splits:
        combinations=[(1,'mean'),(2,'mean'),(2,'attention'),(5,'mean'),(5,'attention'),(10,'mean'),(10,'attention')] if split=='primary' else [(1,'mean'),(10,'mean'),(10,'attention')]
        for domain in ['passing','full']:
            for source in ['edit_large','fusion']:
                for k,pooling in combinations:
                    variants.append(dict(split=split,domain=domain,source=source,k=k,pooling=pooling,ranking=True))
                if split=='primary':
                    variants.append(dict(split=split,domain=domain,source=source,k=10,pooling='attention',ranking=False))
    for v in variants:
        v['name']='-'.join([v['split'],v['domain'],v['source'],str(v['k']),v['pooling'],'rank' if v['ranking'] else 'no_rank'])
    save(ROOT/'variants.json',variants)
    target=[r for r in data if r['defect'] in splits['primary']['target_defects']]
    cohort=[]
    for project in sorted({r['project'] for r in target}):
        bugs=sorted({r['defect'] for r in target if r['project']==project},key=lambda b:hashlib.sha256(('reviewer-live-20261208:'+b).encode()).hexdigest())
        cohort.extend(bugs[:6])
    protocol=dict(created_utc=utc(),purpose='Address reviewer concerns 1-7 with frozen exploratory supplements; all historical target projects have already been inspected.',
        manifest_sha256=sha(ROOT/'manifest.jsonl'),candidates=len(data),defects=len({r['defect'] for r in data}),
        seeds=[11,23,37,53,71],variants=len(variants),neural_heads=len(variants)*5,
        primary_factors=dict(training_domain=['passing known labels','full pool known labels'],sources=['encoder+7B','encoder+1.5B+7B'],positions=[1,2,5,10],pooling=['mean','attention']),
        sampling='Exact subsets of the frozen ten-position Instruct cache. For k dividing ten, floor(j*length/k) equals the corresponding original position; no new target-label information.',
        training=dict(hidden_width=512,attention_width=64,dropout=.2,lr=.001,weight_decay=.0001,max_updates=400,evaluate_every=20,patience=5,batch_size=64,rank_weight=.5,rank_margin=.2),
        training_control='Same initialization seeds and maximum optimizer updates. Each batch has equal positive/negative counts; negatives are balanced across available compile-failed, test-failed and passed-known-incorrect strata, then sampled by defect. Validation full-pool known-correct MRR selects the checkpoint; no target selection.',
        uncertainty='Per-seed results and defect-paired bootstrap intervals. Six leave-one-project-out folds reuse already inspected data, so no independent confirmation claim.',
        retention=dict(goals=[.9,.95,.99],primary='Fraction of known-correct candidate patches retained; report known-repairable-defect coverage separately.',selection='Smallest absolute top-K meeting the goal on validation only; K may equal the full largest pool. Report target realized retention, selected candidate counts and unknowns.',few_clusters='Primary validation has only four defects with known correct candidates; nominal 90/95/99 goals are not guaranteed out of sample.'),
        live=dict(cohort=cohort,cohort_selection='Six defects per target project by fixed hash, without labels or historical outcomes.',repetitions=2,goals=[.9,.95,.99],methods=['generation','primary-passing-fusion-10-attention-rank','primary-full-fusion-10-attention-rank','apostle_adapted','compass_adapted'],
                  candidate_timeout_seconds=180,job_timeout_seconds=1800,total_timeout_hours=120,
                  boundary='Cold process and model load, fresh features and scoring of the full bug pool, all selected-candidate checkout/apply/compile/test, persistence and cleanup. Already generated pool is outside the boundary for every method. Validate all selected candidates, not oracle-stop at the first correct or test-passing patch.',
                  scope='18-defect paired timing pilot, two repetitions; no all-197-defect cold-time claim. Repeated equal K policies are executed once and shared across target-goal reports. Interrupted jobs are censored, never credited as success.'),
        external=dict(apostle='Same-pool UniXcoder variant: official test-similarity retrieval and patch penalties; reference library restricted to fitting defects. Adapter and historical-reference access disclosed.',
                      compass='Same-pool BERT-base contrastive-pretraining and joint fine-tuning adaptation; lexical-token-preserving comment/format augmentation restricted to fitting defects, five seeds. No target code in contrastive corpus.',
                      ods='Existing 9321-candidate Coming extraction continues independently; incorporate its scores once available.'),
        cases='Export every defect with known-correct and known-incorrect passing candidates, score/rank deltas, exact replacement diffs and label_basis. Select improvement and regression illustrations by a fixed rule; never invent manual annotation or agreement.',
        deferred=['Cross-generator fresh candidate generation and subsequent correctness assessment','Chronologically newer bugs whose fixes are after a verified generator training cutoff','Human annotation agreement and original unrecoverable study records','Native unchanged APOSTLE/ComPass reproduction; this run explicitly uses same-pool adaptations'])
    save(ROOT/'protocol.json',protocol)
    save(ROOT/'response-matrix.json',[
        dict(issue=1,action='Passing-only versus full-known training; full pool and compile/test/passing strata reports',stage='controlled_training'),
        dict(issue=2,action='1/2/5/10 exact positions x pooling x model sources; record active parameters and measured head/feature costs',stage='controlled_training'),
        dict(issue=3,action='Audited APOSTLE/ComPass adaptations and existing ODS; report coverage and information privileges',stage='external'),
        dict(issue=4,action='Same validation-only patch-retention goals; all-pool offline counts plus fresh cold timing pilot',stage='fair_retention_and_live'),
        dict(issue=5,action='Five seeds, six LOPO folds, paired defect intervals and AUC differences',stage='analysis'),
        dict(issue=6,action='Feature extractor substitution already measured; do not call it cross-generator. New generation/time-split cohort remains phase two.',stage='deferred_explicitly'),
        dict(issue=7,action='Traceable passing-patch positive/negative pairs and ranking regressions with label evidence',stage='cases'),
        dict(issue='reproducibility',action='Freeze code/config/splits/upstream hashes before training; save weights, raw scores, timings, exceptions and observed GPU IDs',stage='all')])
    dependencies=[PRIOR/'features/instruct.npz',BASE/'redesign-20261207/features-batched.npz',BASE/'full-analysis-code/full_suite.py',BASE/'full-analysis-code/public_pilot.py']
    save(ROOT/'dependency-hashes.json',{str(p):sha(p) for p in dependencies})
    for p in ROOT.glob('*.py'):
        compile(p.read_bytes(),str(p),'exec')
    names=[str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file() and (p.parent==ROOT or p.parent==ROOT/'source') and p.name!='manifest.jsonl']
    save(ROOT/'frozen.json',dict(utc=utc(),files={n:sha(ROOT/n) for n in names+['manifest.jsonl']}))
    save(ROOT/'publication/preregistration-files.json',[dict(path=n,content=(ROOT/n).read_text()) for n in names+['frozen.json'] if (ROOT/n).suffix in ['.json','.py','.sh']])
    print(json.dumps(dict(prepared=True,variants=len(variants),neural_heads=len(variants)*5,live_defects=len(cohort))))
