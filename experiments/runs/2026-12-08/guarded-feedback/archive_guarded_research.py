"""Finalize the frozen diagnostic replay, including unfavorable findings."""
from pathlib import Path
import datetime, hashlib, json, zipfile

ROOT=Path('/home/keyan/TYY/thesis-experiments/guarded-feedback-20261208')
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(name,value):(ROOT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

protocol=read(ROOT/'protocol.json')
assert read(ROOT/'complete.json')['replay_jobs']==9504
assert read(ROOT/'exit.json')['returncode']==0
assert read(ROOT/'results/baseline-invariance.json')['passed']
checks={str(ROOT/'code'/n):sha(ROOT/'code'/n)==v for n,v in protocol['code_sha256'].items()}
checks[str(ROOT/'cost-model.json')]=sha(ROOT/'cost-model.json')==protocol['cost_model_sha256']
checks.update({n:sha(Path(n))==v for n,v in read(ROOT/'input-hashes.json').items()})
assert all(checks.values())
write('final-integrity-audit.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,checks=checks))
summary=read(ROOT/'results/summary.json');paired=read(ROOT/'results/paired.json')
curves={p:[next(r['known_correct'] for r in summary if r['policy']==p and r['budget']==b) for b in protocol['budgets']] for p in protocol['policies']}
variation=read(ROOT/'cost-variation-audit.json');coverage=read(ROOT/'cost-coverage-audit.json')
write('round-conclusion.json',dict(
    scope='Development mechanism study. Same 198 inspected defects, not an independent confirmation experiment.',
    replay_jobs=9504,budgets=protocol['budgets'],known_correct_curves=curves,
    primary='guard_feedback_deadline_online versus mean at 240 seconds',
    primary_and_secondary_budgets=[r for r in paired if r['policy']=='guard_feedback_deadline_online'],
    interpretation=[
        'The primary 240-second comparison ties on known-correct repairs. Unknown-label difference bounds are [-1,0], so noninferiority on all true repairs is not established.',
        'The guarded combination gains one known repair at 60 and 480 seconds, but no gain at 120 or 240. These are descriptive, dependent comparisons.',
        'The guard removes the simple-feedback gain at 240 seconds. Limiting consecutive deviations can also prevent a useful scheduling change.',
        'Encoder agreement does not improve the simple-feedback known-correct curve, and loses the combined-policy 480-second gain.',
        'An unguarded feedback-plus-online-cost variant gains one at 480 seconds, but was not substituted for the preregistered live arm after seeing results.',
        'The guard has a conditional attempt-order bound only. It does not guarantee wall-clock performance, finite-budget recall, or correct early returns.'
    ],
    cost_diagnostics=dict(population=coverage['population'],candidate_weighted_coverage90=coverage['reports'][0]['coverage'][2]['observed'],
        structure=variation['historical_structure'],history_regime_comparison=variation['history_regime_comparison'][0]),
    cost_interpretation=[
        'The frozen cross-project cost distribution is poorly calibrated; its nominal 90% interval covers only 54.5% of the 929 completed compile-and-test paths.',
        'With equal defect weights, 99.1% of log-cost variation is between defects. Median within-defect runtime CV is 6.0%; median within-defect predicted-versus-actual Spearman correlation is approximately zero.',
        'A same-project, leave-one-whole-defect-out history baseline has lower macro MAE, but it uses additional same-project history unavailable to the leave-project-out model. This is a different information regime, not an equal-information model win.',
        'The history baseline assigns the same cost to every candidate in a defect, so improved absolute cost prediction alone cannot rerank its candidates.',
        'Completed-path findings exclude compile failures and censored validations. Cross-round repeated timings reflect changing load and caches and are not controlled repeatability measurements.'
    ],
    limitations=protocol['limitations'],live_followup='The original fixed 108 fresh live jobs use mean, simple feedback, and guarded feedback with online costs, irrespective of these diagnostic outcomes.'
))
write('research-directions.json',dict(
    status='Research hypotheses, not established novelty or a replacement of the frozen live policy.',
    diagnosis='The present within-defect candidate scheduler lacks reliable candidate-specific cost signal. The main observed cost variation is at the defect level.',
    directions=[
        dict(priority=1,name='Failure-specific evidence before semantic propagation',
             work='Capture per-test outcomes and compiler error categories for selected actions, then test whether those observations predict outcomes of remaining candidates on development-only folds.',
             comparison='Faithful SeAPR where required test-level data exist; simple mean and bounded semantic feedback; no hard pruning without auditing missed correct patches.',
             boundary='Feedback plus similarity alone is established prior work. A distinct mechanism and independent evaluation are required.'),
        dict(priority=2,name='Separate new-project and existing-project timing regimes',
             work='Report held-project generalization separately from held-defect prediction using historical bugs from the same project. Require useful within-defect ranking before using cost to change candidate order.',
             comparison='Project-median and current-candidate stage measurements, calibrated only on training/calibration defects.',
             boundary='A common cost multiplier across all remaining candidates cannot by itself improve their ranking.'),
        dict(priority=3,name='Study allocation across defects under a shared budget',
             work='Treat cross-defect allocation as an explicitly new problem; freeze arrivals, available information, fairness limits and total CPU/GPU/elapsed budget before evaluation.',
             comparison='Equal per-defect budgets, round robin, shortest predicted full validation, and a fixed success-score policy.',
             boundary='Hold the entire evaluation batch out of all training and calibration. Per-defect leave-one-out predictions trained on other bugs in the same evaluation batch would leak future batch outcomes. No novelty claim is currently made.')
    ],
    evaluation_requirements=[
        'Keep every current development round in the record, including null and negative results; do not relabel reused defects as independent test data.',
        'Freeze one mechanism, parameters, primary metric, budgets, and stopping rule before touching an untouched confirmation cohort.',
        'Use defect-level paired inference and uncertainty intervals. Repeated budgets, policies, candidates, and timings are not independent defect samples.',
        'Record unknown correctness separately; test-passing is not synonymous with semantically correct.',
        'For timing replication, use balanced repetitions and record queue, encoding, prediction, validation, cleanup, cold-start and generation boundaries explicitly.'
    ],sources=read(ROOT/'sources.json')
))
pub=ROOT/'publication';pub.mkdir(exist_ok=True)
include=[p for p in sorted(ROOT.rglob('*')) if p.is_file() and 'publication' not in p.relative_to(ROOT).parts and '__pycache__' not in p.parts]
manifest=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in include]
target=pub/'guarded-feedback-data.zip'
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in include:z.write(p,str(p.relative_to(ROOT)))
    z.writestr('archive-file-manifest.json',json.dumps(manifest,indent=2)+'\n')
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    assert all(hashlib.sha256(z.read(r['path'])).hexdigest()==r['sha256'] for r in manifest)
meta=dict(path=target.name,bytes=target.stat().st_size,sha256=sha(target),files=len(manifest)+1,verified=True)
(pub/'data-archive.json').write_text(json.dumps(meta,indent=2)+'\n')
names=['protocol.json','sources.json','round-conclusion.json','research-directions.json','complete.json','exit.json',
       'implementation-check.json','cost-export-check.json','cost-model.json','final-integrity-audit.json',
       'cost-coverage-audit.json','cost-variation-audit.json','results/summary.json','results/paired.json','results/baseline-invariance.json',
       'cost_coverage_audit.py','cost_variation_audit.py','archive_guarded_research.py']
names.extend(str(p.relative_to(ROOT)) for p in (ROOT/'code').glob('*.py'))
(pub/'review-files.json').write_text(json.dumps([dict(path=n,content=(ROOT/n).read_text()) for n in names],ensure_ascii=False))
print(json.dumps(meta))
