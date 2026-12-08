"""Assemble the complete fixed-round evidence without selecting a winning budget."""
from pathlib import Path
from collections import Counter
import datetime, json

ROOT=Path('/home/keyan/TYY/thesis-experiments/live-failure-20261208')
def read(name):return json.loads((ROOT/name).read_text())

report=read('analysis/report.json');trace=read('analysis/feedback-trace-audit.json')
integrity=read('analysis/final-integrity-audit.json');cases=read('analysis/paired-case-explanations.json')
assert report['complete'] and report['completed_jobs']==144
assert read('main-exit.json')['returncode']==0 and read('final-audit-exit.json')['returncode']==0
assert trace['source_and_protocol_unchanged'] and trace['input_hashes_unchanged'] and not trace['violations']
assert read('input-integrity-audit.json')['passed'] and read('gpu-service-stop.json')['stopped']
assert integrity['unique_jobs'] and integrity['no_late_return_accepted']
protocol=read('protocol.json');diagnostics=read('analysis/compiler-diagnostic-summary.json')
resources=read('analysis/resource-timing-audit.json')
primary=next(r for r in report['paired_correctness'] if r['budget']==240 and
             r['left']=='fusion5_format_typed' and r['right']=='fusion5_format_feedback')
primary_cases=[r for r in cases['changed_return_cases'] if r['budget']==240 and
               r['left']=='fusion5_format_typed' and r['right']=='fusion5_format_feedback']
comparison=next(r for r in cases['comparisons'] if r['budget']==240 and
                r['left']=='fusion5_format_typed' and r['right']=='fusion5_format_feedback')
mechanistic_cases=[]
for case in cases['changed_return_cases']:
    if case['left']!='fusion5_format_typed' or case['right']!='fusion5_format_feedback':continue
    typed,coarse=case['traces'];candidate=coarse['returned_id']
    if not candidate:continue
    positions=[]
    for t in (typed,coarse):
        position=next((i+1 for i,a in enumerate(t['attempted_candidates']) if a['id']==candidate),None)
        positions.append(dict(arm=t['arm'],correct_candidate_selection_position=position,
            decision_seconds=t['decision_seconds'],feature_seconds=t['feature_seconds'],
            interrupted_stage=t['interrupted_stage']))
    mechanistic_cases.append(dict(defect=case['defect'],budget=case['budget'],traces=positions,
        interpretation='Typed feedback reaches the same known-correct candidate later in its observed selection order. Shared preceding validation durations also differ. The observed loss cannot be attributed wholly to order or overhead, and censored work is not imputed.'))
status_counts=Counter()
for r in report['by_budget_arm']:status_counts.update(r['status_counts'])
delta=primary['count_difference']
assessment=('No net increase in known-correct repairs in the preregistered primary live comparison.' if delta==0 else
            'More known-correct repairs observed in the primary development comparison; causality and independent generalization are not established.' if delta>0 else
            'Fewer known-correct repairs observed in the preregistered primary development comparison.')
result=dict(
    created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='completed_and_audited',
    date_beijing='2026-12-08',scope=protocol['scope'],boundary=protocol['boundary'],
    actual_live_jobs=144,cohort_defects=18,frozen_candidate_count=263,physical_gpu=1,
    main_comparison=protocol['main_comparison'],primary_assessment=assessment,
    primary_result=primary,primary_candidate_and_unknown_label_comparison=comparison,
    primary_changed_return_cases=[{k:r[k] for k in ('defect','budget','known_correct_delta','first_observed_order_divergence','explanation_class')} for r in primary_cases],
    paired_loss_mechanism_review=mechanistic_cases,
    all_registered_results=[{k:r[k] for k in ('budget','arm','jobs','returned','known_correct','known_incorrect','unknown','correct_upper','known_correct_within_submission_budget','status_counts')} for r in report['by_budget_arm']],
    execution=dict(status_counts=dict(status_counts),attempts=report['execution_attempts'],
        infrastructure_error_attempts=len(report['infrastructure_attempts']),feature_errors=len(report['feature_failures']),
        feature_recovery_requests=len(report['feature_recoveries']),validation_status_anomalies=len(report['anomalies']),
        choices_verified=trace['choices_verified'],diagnostics_reparsed=trace['diagnostic_records_reparsed'],
        partial_test_progress_events=trace['observed_partial_test_progress_events'],
        local_compile_transfer_events=trace['observed_local_compile_transfer_events'],
        feature_service_stopped=True,all_job_work_directories_removed=trace['work_directory_empty']),
    frozen_replay_reference=dict(root=str(ROOT.parent/'failure-feedback-20261208'),jobs=5544,
        github_commit='7e0349959ed646922a4fbc0c6df48509acca8e9f',
        primary_240_seconds='Both format plus coarse feedback and format plus typed feedback return 14 known-correct repairs over the 198 development defects; all returned IDs match.'),
    exploratory_candidate_pool_findings=dict(candidates=diagnostics['candidates'],
        compile_failed=diagnostics['compile_failed'],compile_failed_fraction=diagnostics['compile_failed_fraction'],
        diagnostic_families=diagnostics['categories'],
        known_correct_candidate_coverage='43 known-correct candidates across 18 of 198 development defects; absence of a known-correct label is not proof that every remaining candidate is incorrect.'),
    next_research_direction=[
        'Improve candidate generation and revise observed failing proposals using explicit region/insertion boundaries and available compiler/test diagnostics.',
        'First establish marked-span and syntax/format-only controls, generic resampling, and equal generation-token plus validation budgets.',
        'Measure new known-correct candidate coverage, not just compilability or test passing; improve post-pass correctness evidence.',
        'Freeze a separate protocol and evaluate on genuinely independent data before a confirmatory superiority or novelty claim.'],
    limitations=[
        'Reused development cases and one live repetition per arm/budget; descriptive intervals are not an independent significance proof.',
        'The live cohort is selected for known-correct candidate availability. Its repair rate is not the overall 198-defect benchmark repair rate.',
        'All methods use warm resident encoders, pre-generated candidates and supplied original failing-test sets. Original baseline collection, generation and cold startup are outside the timing boundary.',
        'Eight CPU validation workers run on a shared host; randomized fixed order does not isolate all load variation. Common-prefix timings are described separately.',
        'Partial test progress is not semantic correctness, and compiler-line matches are not a safe hard-pruning certificate.',
        'The typed compilation control changes both localization and affinity scale; its comparison does not isolate localization alone.',
        'Compiler taxonomy and generation-boundary inspection are exploratory follow-up analyses, not new generation experiments.',
        'Fresh large tensors remain on the server with SHA256 inventory; scalar results, logs, code and configuration are archived.'])
(ROOT/'round-conclusion.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(dict(primary_assessment=assessment,primary_difference=delta,results=result['all_registered_results'],execution=result['execution'])))
