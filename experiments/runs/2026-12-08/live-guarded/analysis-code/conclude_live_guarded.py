"""Write the reviewed live findings without selecting a new policy after outcomes."""
from pathlib import Path
import datetime,json
ROOT=Path('/home/keyan/TYY/thesis-experiments/live-guarded-20261208')
def read(name):return json.loads((ROOT/name).read_text())
assert read('main-exit.json')['returncode']==read('final-audit-exit.json')['returncode']==0
report=read('analysis/report.json');audit=read('analysis/feedback-trace-audit.json');cases=read('analysis/paired-case-explanations.json')
assert report['complete'] and report['completed_jobs']==108
assert read('process-audit.json')['feature_service_stopped']
result=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),completed_jobs=108,defects=18,
    scope='Development-only fresh validation round. All same 18 known-repairable development defects; one repetition, not independent confirmation or overall benchmark repair rate.',
    physical_gpus=[5,4,3],gpu_model='NVIDIA GeForce RTX 4090',batch_size=1,all_model_weights_on_gpu=True,
    boundary=read('protocol.json')['boundary'],
    results=[{k:r[k] for k in ('budget','arm','jobs','known_correct','known_incorrect','unknown','known_correct_within_submission_budget','status_counts','completed_candidates')} for r in report['by_budget_arm']],
    paired_correctness=report['paired_correctness'],paired_order_and_unknown_sensitivity=cases['comparisons'],
    findings=[
        'At the primary 240-second budget, guarded feedback with online costs ties mean (13 known repairs each) and loses one to simple feedback (14). The tested combination does not establish a stable improvement.',
        'At 120 seconds the guarded combination returns 13 known-correct patches, versus 12 for mean and simple feedback. The one-defect descriptive bootstrap interval is [0,3], not independent significance.',
        'Closure-97 at 120 seconds: the combined proposal promotes the correct patch from the third observed position to the second and returns it at 97.5997 seconds. Mean and simple feedback begin it third and time out. No forced fallback occurred before this success, so it is not evidence for the fallback component itself.',
        'Closure-31 at 240 seconds: after three attempts, the combined proposal recommends the correct patch, but the mandatory fallback chooses the mean-baseline patch instead. That actual validation takes 84.2464 seconds and fails tests. The correct patch is eventually started seventh and censored at the deadline. Simple feedback starts it fourth and returns at 205.4938 seconds; mean starts it sixth and times out.',
        'The fallback therefore has a concrete harmful scheduling case. Its conditional rank bound is not a guarantee of finite-budget repair quality or elapsed-time safety.',
        'The 240-second guarded and mean arms return identical candidates for all 18 defects. All three arms return the same unknown-correctness patch for Closure-115 and a known-incorrect test-passing patch for Mockito-38.',
        'At 120 seconds mean and guarded both return a known-incorrect patch for Mockito-38. Simple feedback times out there instead. This is not an extra correct repair.',
        'Simple feedback retains its single Closure-31 gain at 240 seconds in another live development round. Reuse of the same defects does not make this an independent confirmation.',
        'The historical full-path cost audit shows poor calibration and weak candidate-specific ranking signal; local combined-policy gains do not establish general cost-predictor accuracy.',
        '114 completed compilation-failure events contain compiler diagnostics; all 64 completed test-failure events list the failing test names. These are available inputs for future failure-specific research, not a newly evaluated method.',
        '11 of 4828 historical development candidates contain JSON wrappers or Markdown fences and failed compilation. They remain in the frozen candidate pool; no post-outcome filtering was performed.'
    ],
    actual_mean_seconds=[dict(budget=r['budget'],arm=r['arm'],decision=r['timings']['decision_seconds']['mean'],feature=r['timings']['feature_seconds']['mean'],
        feedback_and_cost_preparation=r['timings']['feedback_preparation_seconds']['mean']) for r in report['by_budget_arm']],
    timing_limitations=['Decision means include both deadline timeouts and early returns, including incorrect/unknown returns; they are not time-to-correct means.',
        'This is a shared machine with one repetition per cell. Do not infer causal throughput or hardware speedup from cross-round latency differences.',
        'Models are warm and candidates pre-generated. Queue and cleanup are recorded separately; strict submission-budget correct counts agree in this round.'],
    quality_checks=dict(choices_verified=audit['choices_verified'],forced_fallbacks=audit['forced_fallbacks'],deviations=audit['deviations'],
        completed_execution_attempts=report['execution_attempts'],feature_failures=report['feature_failures'],feature_recoveries=report['feature_recoveries'],
        infrastructure_attempts=report['infrastructure_attempts'],anomalies=report['anomalies'],input_integrity=read('input-integrity-audit.json')['passed'],
        fresh_repeated_score_max_absolute_difference=max(r['max_absolute_score_difference'] for r in read('analysis/final-integrity-audit.json')['fresh_score_repeat_checks']),
        orphan_job_processes=audit['live_job_processes'],work_directory_empty=audit['work_directory_empty'],owned_feature_service_stopped=True),
    analysis_incident=read('analysis-script-incident.json'),
    research_decision='Do not present the guarded combination as an established second innovation. Prioritize failure-specific observable evidence and appropriate project-history cost baselines, with simple format/syntax controls and an untouched confirmation cohort after freezing the method. Across-defect budget allocation is a separate proposed problem, not a completed replacement contribution.',
    sources=read('analysis/feedback-observability.json')['related_work'])
(ROOT/'round-conclusion.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(results=result['results'],quality_checks=result['quality_checks'])))
