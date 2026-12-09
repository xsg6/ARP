from common import *

SOURCE=BASE/'reviewer-response-20261208'
assert not (ROOT/'frozen.json').exists(), 'Never overwrite a frozen run'
data=[json.loads(s) for s in (SOURCE/'manifest.jsonl').read_text().splitlines()]
split=read(SOURCE/'splits.json')['primary']; target=set(split['target_defects'])
methods=['generation','primary-full-fusion-10-attention-rank','primary-passing-fusion-10-attention-rank','primary-full-fusion-1-mean-rank','compass_adapted']
analysis=read(SOURCE/'analysis.json'); policies={}
for method in methods:
    choice=next(r for r in analysis['primary'][method]['retention'] if r['goal']==.95)
    scores=None if method=='generation' else SOURCE/'external/compass/full-scores.npz' if method=='compass_adapted' else SOURCE/'results'/(method+'.npz')
    policies[method]=dict(k=choice['k'],goal=.95,scores_file=str(scores) if scores else None,prior_offline_retention=choice)
cohort=sorted(target,key=lambda b:hashlib.sha256(('full-target-cohort:'+b).encode()).hexdigest())
spec=dict(created_utc=utc(),source=str(SOURCE),exploratory=True,seeds=[11,23,37,53,71],
    purpose='Address the zero-known-correct pilot coverage by prospectively timing every primary target defect; no new model selection or training.',
    goal=.95,policy_selection='Reuse development-selected K and trained weights from Dec 8. Actual target retention is measured, not assumed equal.',
    methods=methods,single_position_note='Post-result diagnostic control motivated by prior inspected results; not an independently selected final model.',
    live=dict(cohort=cohort,repetitions=2,candidate_timeout_seconds=180,job_timeout_seconds=7200,total_timeout_hours=240,
              boundary='Cold Python/model loading, fresh full-bug features, scoring, all selected candidate checkout/edit/compile/test/persistence/cleanup. Generation already done outside boundary for all methods.',
              order='Label-blind hash defect order, paired contiguous method blocks; deterministic hashed order within defect and repetition.',
              retry='At most 3 attempts per job. Retry resource/transient infrastructure errors only; rescan free GPUs, reserve more memory, finally CPU. Keep all attempt costs; never retry poor patch outcomes.',
              reporting='Pair by defect, average repetitions first; report all-197 and all-23-known-repairable strata, actual selected known-correct IDs, fresh validation and censoring. Incomplete pairs remain explicit.',
              score_parity='Finite support must match cache and maximum absolute score deviation <=0.02; cache only for audit, never used to rank.',
              resource='One timing worker at a time; GPU inventory before each attempt. Use currently available GPUs or CPU, never wait for a fixed device.'),
    limitations=['Reused, previously inspected target pool; exploratory, not independent confirmation.',
                 'Generation-model transfer, newer temporal defects, manual semantic labels and annotation agreement are not supplied by this timing run.',
                 'APOSTLE excluded because target score coverage is zero; ODS remains an offline comparison, not a cold timing comparator in this run.',
                 'Single-position uses the same full model forward pass; retaining fewer vectors does not imply fewer inference tokens.'])
save(ROOT/'protocol.json',spec); save(ROOT/'policies.json',policies)
for name,source in [('manifest.jsonl',SOURCE/'manifest.jsonl'),('heads',SOURCE/'heads'),('external/compass',SOURCE/'external/compass')]:
    p=ROOT/name;p.parent.mkdir(exist_ok=True,parents=True);p.symlink_to(source,target_is_directory=source.is_dir())
online=[];spool_hashes={}
for r in data:
    if r['defect'] not in target:continue
    p=BASE/'full-suite-combined/candidate-spool'/(r['id']+'.json'); item=read(p);spool_hashes[str(p)]=sha(p)
    online.append({k:r[k] for k in ['id','defect','project','bug','buggy_context','patched_context','gen_score']} |
                  dict(_original='\n'.join(x['original'] for x in item['regions']),_replacement='\n'.join(item['replacements'])))
(ROOT/'live').mkdir(exist_ok=True)
(ROOT/'live/online-input.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in online))
save(ROOT/'candidate-fingerprints.json',spool_hashes)
jobs=[]
for repetition in range(2):
    for bug in cohort:
        order=sorted(methods,key=lambda m:hashlib.sha256(f'full-target-method:{repetition}:{bug}:{m}'.encode()).hexdigest())
        for method in order:
            policy=policies[method];k=policy['k']
            jobs.append(dict(key=f'{bug}-{method}-k{k}-r{repetition}',defect=bug,method=method,k=k,goals=[.95],repetition=repetition,
                             scores_file=policy['scores_file'],candidate_timeout=180))
save(ROOT/'live/job-plan.json',dict(count=len(jobs),jobs=jobs))
selected=[r for r in data if r['defect'] in target]
audit=dict(defects=len(target),candidates=len(selected),known_correct=sum(r['correct']==1 for r in selected),
           known_repairable=len({r['defect'] for r in selected if r['correct']==1}),unknown=sum(r['correct'] is None for r in selected),jobs=len(jobs),
           all_target_defects_included=set(r['defect'] for r in selected)==target,policy_k={m:p['k'] for m,p in policies.items()})
assert (audit['defects'],audit['candidates'],audit['known_correct'],audit['known_repairable'])==(197,4493,58,23)
assert len(jobs)==1970 and len({j['key'] for j in jobs})==len(jobs)
assert all('correct' not in r and 'status' not in r for r in online)
save(ROOT/'coverage-audit.json',audit)
paths=list(ROOT.glob('*.py'))+[ROOT/'run.sh',ROOT/'protocol.json',ROOT/'policies.json',ROOT/'manifest.jsonl',ROOT/'candidate-fingerprints.json',ROOT/'live/job-plan.json',ROOT/'live/online-input.jsonl']
paths += [SOURCE/'splits.json',SOURCE/'frozen.json',BASE/'full-analysis-code/full_suite.py']
for method in methods:
    if policies[method]['scores_file']:paths.append(Path(policies[method]['scores_file']))
    if method.startswith('primary-'):paths.extend(SOURCE/'heads'/method/(str(seed)+'.pt') for seed in spec['seeds'])
    if method=='compass_adapted':paths.extend(SOURCE/'external/compass'/('full-'+str(seed)+'.pt') for seed in spec['seeds'])
save(ROOT/'frozen.json',dict(created_utc=utc(),files={str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p):sha(p) for p in paths}))
print(json.dumps(audit),flush=True)
