"""Audit all observed feedback and report paired generation-quality results."""
from pathlib import Path
from collections import Counter,defaultdict
import json, statistics, sys, textwrap
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
from pilot_common import *

def ratio(a,b):return a/b if b else None
def stats(values):
    return dict(n=len(values),sum=sum(values),mean=statistics.mean(values),median=statistics.median(values),maximum=max(values)) if values else None
def normalized(s):return textwrap.dedent(s.replace('\r\n','\n')).strip('\n')
def compile_verdict(row,by_key):
    if row['candidate_id'] is None:return False,False
    if row['duplicate']:return compile_verdict(by_key[row['validation_cache_source']],by_key)
    if row['validation_status'] in ('passed','tests_failed'):return True,False
    if row['validation_status']=='compile_failed':return False,False
    if not row.get('validation_log_source'):return False,True
    event_path=Path(row['validation_log_source'])/'events.jsonl'
    if event_path.exists():
        events=[json.loads(s) for s in event_path.read_text().splitlines()]
        for event in events:
            if event.get('event')=='stage_end' and event.get('stage')=='compile':
                if event['returncode']==0:return True,False
                if event['returncode']!=124:return False,False
    return False,True

protocol=read(ROOT/'protocol.json');assert read(ROOT/'complete.json')['draws']==protocol['maximum_draws']
frozen=read(ROOT/'frozen-files.json');assert all(sha(ROOT/p)==h for p,h in frozen['files'].items())
assert read(ROOT/'controls-summary.json')['passed']
items={r['id']:r for r in read(ROOT/'inputs.json')}
raw=[read(p) for p in sorted((ROOT/'draws').glob('*.json'))];assert len(raw)==protocol['maximum_draws']
by_key={r['key']:r for r in raw};by_chain=defaultdict(list)
for r in raw:by_chain[r['defect'],r['arm'],r['replicate_seed']].append(r)
assert len(by_chain)==protocol['expected_chains']
audited_feedback=0;cache_hits=0;initial_pairs=[]
for (bug,arm,seed),rows in by_chain.items():
    rows.sort(key=lambda r:r['draw']);assert [r['draw'] for r in rows]==[0,1,2,3]
    previous=None;seen={}
    for r in rows:
        prompt,provenance=build_prompt(items[bug],arm,previous)
        assert provenance==r['feedback'] and digest(prompt)==r['prompt_sha256']
        assert (ROOT/'prompts'/(r['key']+'.txt')).read_bytes()==prompt.encode('utf-8')
        generation=read(ROOT/'generations'/(r['key']+'.json'))
        assert generation['ok'] and generation['request']['seed']==draw_seed(bug,seed,r['draw'])
        assert generation['request']['prompt_sha256']==r['prompt_sha256'] and generation['raw']==r['raw']
        replacements,parse_status=full_suite.parse_output(r['raw'],items[bug])
        assert replacements==r['replacements'] and parse_status==r['parse_status']
        if replacements is not None:assert candidate_id(items[bug],replacements)==r['candidate_id']
        if r['duplicate']:
            cache_hits+=1;assert r['candidate_id'] in seen
            source=seen[r['candidate_id']];assert r['validation_cache_source']==source['key']
            assert r['validation_status']==source['validation_status'] and r['diagnostic']==source['diagnostic']
            assert r['validation_seconds']==r['cleanup_seconds']==0
        elif r.get('validation_log_source'):
            assert extract_diagnostic(r['validation_status'],r['validation_log_source'])==r['diagnostic']
            assert r['validation_status']==r['validation']['status']
        if r['candidate_id'] and r['validation_status'] in ('compile_failed','tests_failed','passed'):seen.setdefault(r['candidate_id'],r)
        audited_feedback+=r['feedback']['feedback_used'];previous=r
    assert sum(r['generated_tokens'] for r in rows)<=2048
    assert sum(r['input_tokens'] for r in rows)<=65536
for bug in protocol['defects']:
    for seed in SEEDS:
        a,b=[by_chain[bug,arm,seed][0] for arm in ('marked_schema_resample','marked_schema_feedback')]
        assert a['prompt_sha256']==b['prompt_sha256'] and a['draw_seed']==b['draw_seed']
        initial_pairs.append(dict(defect=bug,seed=seed,identical_raw=a['raw']==b['raw']))

old={r['id']:r for r in read(ROOT/'evaluation/old-labels.json')};refs=read(ROOT/'evaluation/developer-fixes.json')
anomalies=[];labeled=[]
for r in raw:
    comp,uncertain=compile_verdict(r,by_key)
    label=None;basis='not_test_passing_or_unresolved';status=r['validation_status']
    if status in ('compile_failed','tests_failed'):label=0;basis='actual_failure_with_fresh_matching_controls'
    elif status=='passed':
        reference=refs[r['defect']]['replacements']
        same_reference=all(normalized(a)==normalized(b) for a,b in zip(r['replacements'],reference,strict=True))
        prior=old.get(r['candidate_id'])
        if prior and prior['status']!='passed':anomalies.append(dict(key=r['key'],type='historical_nonpass_new_pass',historical=prior['status']))
        if same_reference:label=1;basis='reference_text_equal_after_common_indent_and_fresh_green_tests'
        elif prior and prior['status']=='passed' and prior['correct'] in (0,1):label=prior['correct'];basis='exact_prior_candidate_with_recorded_'+prior['label_basis']
        else:basis='test_passing_semantic_correctness_unknown'
    labeled.append(dict(r,compilable=comp,compilation_unresolved=uncertain,correct=label,label_basis=basis))
save(ROOT/'analysis/labeled-draws.json',labeled)

summaries=[];per_defect=[]
for arm in ARMS:
    rs=[r for r in labeled if r['arm']==arm]
    chain_records=[read(p) for p in (ROOT/'chains').glob('*.json') if read(p)['arm']==arm]
    unique={r['candidate_id'] for r in rs if r['candidate_id']}
    compiled={r['candidate_id'] for r in rs if r['candidate_id'] and r['compilable']}
    passing={r['candidate_id'] for r in rs if r['validation_status']=='passed'}
    correct={r['candidate_id'] for r in rs if r['validation_status']=='passed' and r['correct']==1}
    wrong={r['candidate_id'] for r in rs if r['validation_status']=='passed' and r['correct']==0}
    unknown={r['candidate_id'] for r in rs if r['validation_status']=='passed' and r['correct'] is None}
    summaries.append(dict(arm=arm,draws=len(rs),chains=24,defects=12,parsed_draws=sum(r['parse_status']=='parsed' for r in rs),
        parse_status_counts=dict(Counter(r['parse_status'] for r in rs)),validation_status_counts=dict(Counter(r['validation_status'] for r in rs)),
        truncated_draws=sum(not r['stopped_on_eos'] for r in rs),within_chain_duplicate_draws=sum(r['duplicate'] for r in rs),
        compilable_draws=sum(r['compilable'] for r in rs),compilable_per_raw_draw=ratio(sum(r['compilable'] for r in rs),len(rs)),
        compilation_unresolved_draws=sum(r['compilation_unresolved'] for r in rs),
        unique_parsed_candidates=len(unique),unique_compilable_candidates=len(compiled),unique_compilable_fraction=ratio(len(compiled),len(unique)),
        unique_test_passing_candidates=len(passing),unique_known_correct_candidates=len(correct),unique_known_incorrect_passing=len(wrong),unique_unknown_passing=len(unknown),
        defects_with_test_passing=len({r['defect'] for r in rs if r['validation_status']=='passed'}),
        defects_with_known_correct=len({r['defect'] for r in rs if r['validation_status']=='passed' and r['correct']==1}),
        chains_with_test_passing=len({(r['defect'],r['replicate_seed']) for r in rs if r['validation_status']=='passed'}),
        chains_with_known_correct=len({(r['defect'],r['replicate_seed']) for r in rs if r['validation_status']=='passed' and r['correct']==1}),
        generated_tokens=sum(r['generated_tokens'] for r in rs),input_tokens=sum(r['input_tokens'] for r in rs),
        timing={name:stats([r[name] for r in rs]) for name in ('generation_seconds','validation_seconds','gpu_queue_seconds','cleanup_seconds','parse_seconds')},
        observed_chain_wall_seconds=stats([r['current_run_wall_seconds'] for r in chain_records]),
        chain_admission_wait_seconds=stats([r['chain_admission_wait_seconds'] for r in chain_records]),
        chain_wall_excluding_gpu_queue_seconds=stats([r['current_run_wall_seconds']-r['gpu_queue_seconds'] for r in chain_records]),
        timing_note='Observed chain wall includes prompt construction, diagnostic extraction, persistence and all other bookkeeping. Subtracting GPU queue time is descriptive, not a causal exclusive-machine speedup.'))
    for bug in protocol['defects']:
        rr=[r for r in rs if r['defect']==bug]
        per_defect.append(dict(defect=bug,project=items[bug]['project'],regions=len(items[bug]['regions']),arm=arm,draws=len(rr),
            compilable_draws=sum(r['compilable'] for r in rr),compilable_rate=statistics.mean(r['compilable'] for r in rr),
            unique_compilable=len({r['candidate_id'] for r in rr if r['compilable']}),
            passing=any(r['validation_status']=='passed' for r in rr),known_correct=any(r['correct']==1 and r['validation_status']=='passed' for r in rr)))
lookup={(r['defect'],r['arm']):r for r in per_defect};paired=[]
stratum_results=[]
for spec in protocol['strata']:
    for arm in ARMS:
        rows=[r for r in labeled if r['defect'] in spec['chosen'] and r['arm']==arm]
        stratum_results.append(dict(project=spec['project'],kind=spec['kind'],defects=spec['chosen'],arm=arm,draws=len(rows),
            parsed_draws=sum(r['parse_status']=='parsed' for r in rows),compilable_draws=sum(r['compilable'] for r in rows),
            unique_compilable_candidates=len({r['candidate_id'] for r in rows if r['compilable']}),
            passing_defects=len({r['defect'] for r in rows if r['validation_status']=='passed'}),
            known_correct_defects=len({r['defect'] for r in rows if r['validation_status']=='passed' and r['correct']==1})))
for left,right in (('schema_resample','legacy_resample'),('marked_schema_resample','schema_resample'),('marked_schema_feedback','marked_schema_resample')):
    differences=np.asarray([lookup[b,left]['compilable_rate']-lookup[b,right]['compilable_rate'] for b in protocol['defects']])
    boot=np.random.default_rng(81208).choice(differences,(10000,len(differences))).mean(1)
    paired.append(dict(left=left,right=right,independent_units='12 reused development defects, averaging two seeds within each defect',
        mean_compilable_rate_difference=float(differences.mean()),defect_wins=int((differences>0).sum()),defect_losses=int((differences<0).sum()),
        descriptive_bootstrap_95_interval=np.quantile(boot,[.025,.975]).tolist(),
        unique_compilable_candidate_difference=sum(lookup[b,left]['unique_compilable']-lookup[b,right]['unique_compilable'] for b in protocol['defects']),
        known_correct_defect_difference=sum(int(lookup[b,left]['known_correct'])-int(lookup[b,right]['known_correct']) for b in protocol['defects'])))
attempts=[read(p) for p in (ROOT/'attempts').glob('*.json') if p.stem not in ('deadline-probe',) and not p.stem.startswith('control-')]
generation_results=[read(ROOT/'generations'/(r['key']+'.json')) for r in raw]
report=dict(complete=True,scope=protocol['scope'],draws=protocol['maximum_draws'],chains=protocol['expected_chains'],defects=12,by_arm=summaries,paired=paired,
    by_defect=per_defect,by_sampling_stratum=stratum_results,anomalies=anomalies,
    integrity=dict(frozen_files_unchanged=True,prompts_reconstructed=len(raw),raw_outputs_reparsed=len(raw),feedback_uses_verified=audited_feedback,
        within_chain_cache_hits_verified=cache_hits,common_initial_pairs=initial_pairs,
        exact_common_initial_outputs=sum(r['identical_raw'] for r in initial_pairs),all_controls_passed=True),
    runtime=dict(validation_attempts=len(attempts),infrastructure_attempts=[r['key'] for r in attempts if r['status'] in ('worker_crash','missing_result','checkout_failed','test_harness_error','source_span_mismatch')],
        generation_failed_attempts=[dict(key=g['key'],attempt=a) for g in generation_results for a in g['attempts'] if a['error']],
        total_validation_attempt_seconds=sum(r['supervisor_seconds'] for r in attempts)),
    limitations=['Exploratory development study, not independent significance evidence.','Equal proposal/token/validation caps; actual consumed tokens and time differ and are reported.',
        'Comparisons concern this new matched 12-defect pilot, not the previous 198-defect aggregate failure rate.',
        'Compile success and test passing do not establish semantic correctness. Unresolved passing proposals remain unknown.',
        'Reference fixes and historical correctness labels are used only by this post-run analysis.',
        'All arms retain inherited oracle edit locations and identical allowed edit spans. No whole-method repair intervention is included.'])
save(ROOT/'analysis/report.json',report)
save(ROOT/'analysis/passing-candidates.json',[{k:r[k] for k in ('key','defect','arm','candidate_id','replacements','correct','label_basis','validation_log_source')} for r in labeled if r['validation_status']=='passed'])
print(json.dumps(dict(results=[{k:r[k] for k in ('arm','draws','parsed_draws','compilable_draws','unique_compilable_candidates','unique_test_passing_candidates','defects_with_known_correct','truncated_draws','within_chain_duplicate_draws')} for r in summaries],paired=paired,integrity=report['integrity'],runtime=report['runtime'])))
