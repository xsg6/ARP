"""Freeze the new mechanism study before any scheduler outcomes are computed."""
from pathlib import Path
import datetime,hashlib,json,shutil,subprocess,sys
BASE=Path('/home/keyan/TYY/thesis-experiments');R=BASE/'failure-feedback-20261208';L=BASE/'live-failure-20261208';OLD=BASE/'live-guarded-20261208'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
assert (R/'feedback-availability.json').exists()
assert not (R/'complete.json').exists() and not (L/'main-launch.json').exists()
sys.path.insert(0,str(R/'code'));from failure_scheduler import POLICIES,implementation_checks
save(R/'implementation-check.json',implementation_checks())
baseline=read(R/'buggy-baselines.json')
save(L/'buggy-baselines.json',{bug:{k:r[k] for k in ['failure_count','failed_test_ids','complete','method_level']} for bug,r in baseline.items()})
save(L/'baseline-input-provenance.json',dict(source=str(R/'buggy-baselines.json'),source_sha256=sha(R/'buggy-baselines.json'),
    scope='Original buggy-program test failure sets, known before candidate repair validation. No candidate outcomes or timings are exposed to the policy.',
    timing='Explicitly given-baseline boundary. Historical collection is not counted as new live time or silently replaced by a new measurement.',
    baselines=baseline))
for name in ['online-input.jsonl','folds.json']:shutil.copy2(OLD/name,L/name)
for folder in ['kernels','features','analysis','code','analysis-code']:(L/folder).mkdir(exist_ok=True)
live=read(OLD/'protocol.json')
for key in ['cost_model_sha256','cost_model','scheduling_guard','online_cost']:live.pop(key,None)
live.update(scope='Development-only live mechanism test of diagnostic-local compilation feedback and partial test progress, with format-only and coarse-feedback controls.',
    created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),arms=[dict(name='fusion5_'+p,mode='hard-fusion5',beta=0) for p in ['mean','format','format_feedback','format_typed']],
    expected_jobs=144,ranking='Frozen mean score; soft format demotion; bounded coarse semantic failure feedback; format plus compiler-local and signed partial-test-progress feedback.',
    main_comparison='fusion5_format_typed versus fusion5_format_feedback at 240 seconds. Report all 4 arms at both 120 and 240 seconds.',
    selection_disclosure='Live arms and budgets fixed before the new seven-policy replay outcomes. No winner substitution or parameter adjustment after outcomes.',
    shared_feature_service_root=str(L),parent_round=str(OLD),buggy_baselines_sha256=sha(L/'buggy-baselines.json'),
    online_input_sha256=sha(L/'online-input.jsonl'),
    boundary='Warm resident models, already-generated fixed candidates, and original buggy-program failure sets supplied as inputs. Candidate-pool-plus-known-baseline to validation decision; no generation or cold-start claim.',
    timing='Fresh GPU features, kernel/static-flag preparation, parsing of selected diagnostics, and online updates are charged. Admission queue and cleanup reported separately. Original buggy baseline collection is an explicit input precondition.',
    feedback='ln(2) bounded per channel. Compile-local: only normalized erroneous source lines observed in the selected patch and retained in another patch are penalized. Test-progress: promote similarity to selected patches that make any original failing method-level test pass; otherwise demote. Missing/class-level/incomplete test identities revert to coarse negative feedback.',
    format_control='JSON file/replacement wrapper or Markdown fence flag gives one fixed ln(2) demotion. No candidate is deleted, rewritten, or assumed semantically incorrect from this flag.',
    motivation='Distinguish useful observed failure evidence from blanket semantic demotion, and distinguish format cleanup from feedback gains.',
    seed='Recorded source uses execution-v1 and live-order-v1 SHA256 ordering; one job per defect at a time.',
    physical_gpus_selected_at_launch=[5],physical_gpus_used_by_service=[5,4,3])
save(L/'protocol.json',live)
inputs=[R/'historical-feedback.json',R/'buggy-baselines.json',BASE/'redesign-20261207/pool-v2/manifest.jsonl']
inputs.extend(sorted((BASE/'innovation2-mechanism-20261208/results').glob('*-visible.npz')))
protocol=dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Original 198 inspected development defects, 4828 fixed candidates. No independent confirmation cohort.',
    policies=list(POLICIES),settings=POLICIES,budgets=[60,120,240,480],expected_replay_jobs=5544,
    primary_comparison='format_typed versus format_feedback at 240 seconds',
    definitions={k:live[k] for k in ['feedback','format_control','boundary']},
    timing='Historical validation and cached feature timings; measured scheduler preparation/select/update CPU. Diagnostic parsing is pre-extracted in this replay, not charged as fresh end-to-end inference. Live round charges actual parsing.',
    code_sha256={p.name:sha(p) for p in (R/'code').glob('*.py')},input_sha256={str(p):sha(p) for p in inputs},
    live_followup=dict(arms=[a['name'] for a in live['arms']],budgets=[120,240],defects=live['defects'],expected_jobs=144,repetitions=1,selection=live['selection_disclosure']),
    limitations=['Bounded demotions and promotions are heuristics, not calibrated correctness probabilities or a safety guarantee.',
        'Test progress is an observable intermediate outcome, not semantic correctness. A candidate can improve old tests and introduce other failures.',
        'Exact diagnostic-line matching is an intentionally simple lexical control, not verified semantic equivalence.',
        'Class initialization failures and incomplete test-name lists do not establish that absent original tests passed.',
        'Repeated policies and budgets reuse defects; no independent significance or novelty claim.',
        'An initial discovery command previewed one existing held-out Math-52 metadata row. No held-out outcomes are used in this experiment; that preview is disclosed in the availability record.'])
save(R/'protocol.json',protocol)
save(R/'sources.json',[
    dict(name='SeAPR, ICSE 2022',url='https://lingming.cs.illinois.edu/publications/icse2022b.pdf',relevance='Partial original-test progress and similarity-based dynamic prioritization are established. This semantic variant is not a faithful full SeAPR replication or a novelty claim.'),
    dict(name='AccPR',url='https://xgdsmileboy.github.io/files/paper/fse21-src.pdf',relevance='Neural code representations and adaptive failure-neighbor filtering are established prior work.'),
    dict(name='RePair, ACL Findings 2024',url='https://aclanthology.org/2024.findings-acl.973/',relevance='Process feedback for iterative repair is prior work in a different generation setting.')])
inventory=read(R/'feedback-availability.json')
save(R/'preregistration-files.json',[dict(path=n,content=(R/n).read_text()) for n in ['protocol.json','sources.json','implementation-check.json','feedback-availability.json']]+[dict(path='code/'+p.name,content=p.read_text()) for p in (R/'code').glob('*.py')])
print(json.dumps(dict(replay_jobs=5544,live_jobs=144,implementation_checks=True,availability={k:v for k,v in inventory.items() if k not in ['partial_progress_cases','limitations']})))
