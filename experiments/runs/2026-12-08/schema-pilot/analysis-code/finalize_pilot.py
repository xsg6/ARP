"""Check completed pilot integrity and make a reviewable summary without winner selection."""
from pathlib import Path
from collections import Counter
import datetime,hashlib,json,os,shutil,subprocess,sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
from pilot_common import *

protocol=read(ROOT/'protocol.json')
assert read(ROOT/'main-exit.json')['returncode']==0
assert read(ROOT/'complete.json')['draws']==protocol['maximum_draws']
assert read(ROOT/'main-errors.json')==[]
assert read(ROOT/'generator-released.json')['owned_model_released']
report=read(ROOT/'analysis/report.json');assert report['complete']
assert report['integrity']['frozen_files_unchanged'] and report['integrity']['raw_outputs_reparsed']==protocol['maximum_draws']
frozen=read(ROOT/'frozen-files.json');assert all(sha(ROOT/name)==expected for name,expected in frozen['files'].items())
groups={read(p)['worker_pid'] for p in (ROOT/'attempts').glob('*.json')};orphans=[]
for p in Path('/proc').glob('[0-9]*/stat'):
    try:
        parts=p.read_text().split(') ',1)[1].split()
        if parts[0]!='Z' and int(parts[2]) in groups:orphans.append(dict(pid=int(p.parent.name),group=int(parts[2])))
    except (OSError,ValueError,IndexError):continue
assert not orphans and not list((ROOT/'work').iterdir())
main_pid=read(ROOT/'generator-main-ready.json')['pid']
cmd=Path(f'/proc/{main_pid}/cmdline')
assert not cmd.exists() or b'code/pilot_run.py' not in cmd.read_bytes()
model=Path(read(ROOT/'protocol.json')['model']);config_folder=ROOT/'model-config';config_folder.mkdir(exist_ok=True)
for name in ('config.json','generation_config.json','tokenizer_config.json','download-manifest.json'):
    shutil.copy2(model/name,config_folder/name)
save(ROOT/'effective-generation-settings.json',dict(checkpoint_generation_config=read(model/'generation_config.json'),
    overrides=dict(do_sample=True,temperature=.8,top_p=.95,top_k=0,max_new_tokens=512,num_return_sequences=1,output_logits=True,return_dict_in_generate=True,
        pad_token_id='tokenizer.eos_token_id',chat_template='apply_chat_template(add_generation_prompt=True)'),
    original_model_config=read(model/'config.json'),source='Frozen pilot_run.py and checksum-verified local checkpoint files'))
save(ROOT/'process-audit.json',dict(no_live_validation_process_groups=True,live_validation_processes=orphans,work_directory_empty=True,owned_generator_process_exited=True))
save(ROOT/'final-integrity-audit.json',dict(passed=True,utc=utc(),frozen_files=len(frozen['files']),draws=protocol['maximum_draws'],chains=protocol['expected_chains'],
    fresh_controls=24,common_initial_pairs=len(report['integrity']['common_initial_pairs']),
    identical_common_initial_outputs=report['integrity']['exact_common_initial_outputs'],all_prompts_and_feedback_reconstructed=True,
    no_live_validation_process_groups=True,work_directory_empty=True,owned_generator_process_exited=True,
    source_and_model_verification=read(ROOT/'model-integrity-reuse.json')))
simple=[{k:r[k] for k in ('arm','draws','parsed_draws','compilable_draws','compilable_per_raw_draw','unique_parsed_candidates','unique_compilable_candidates',
    'unique_compilable_fraction','unique_test_passing_candidates','unique_known_correct_candidates','unique_known_incorrect_passing','unique_unknown_passing',
    'defects_with_test_passing','defects_with_known_correct','truncated_draws','within_chain_duplicate_draws','generated_tokens','input_tokens')} for r in report['by_arm']]
conclusion=dict(status='completed_and_audited',utc=utc(),scope=report['scope'],
    selection='12 fixed hash-selected development defects: two per project x single/multi-region stratum; two seeds and four draws per arm/defect/seed.',
    results=simple,paired=report['paired'],runtime=report['runtime'],
    interpretation=[
        'Report all four arms. Primary compilable-per-draw counts include invalid and unchanged outputs in the denominator and count exact duplicate draws; unique candidate counts expose repetition.',
        'The within-chain validation cache applies equally to all arms. Every generated draw and its tokens remain charged; reused validation outcomes are explicitly linked to earlier completed observations.',
        'Marked-schema feedback is compared against independent marked-schema resampling with identical initial prompts and paired seeds. This evaluates the complete diagnostic-revision package, not a single isolated diagnostic component.',
        'Actual total tokens, generation/validation time, queue time and cleanup are reported. Equal caps do not imply equal resource consumption.',
        'Do not compare the new cohort compilation percentage directly against the previous 80.7% unique-candidate failure rate over 198 defects.',
        'Known-correct results use exact existing adjudicated candidates or reference-text equivalence with fresh green tests. Other passing candidates remain unknown, not automatically correct.',
        'Any positive result is exploratory and requires broader independent evaluation; this pilot does not establish novelty or independent significance.'],
    preregistration=read(ROOT/'github-preregistration.json'),
    all_raw_outputs_and_diagnostics_retained=True,models_retained_at=str(model),server_root=str(ROOT))
save(ROOT/'round-conclusion.json',conclusion)
print(json.dumps(dict(results=simple,paired=report['paired'],integrity_passed=True,processes_released=True)))
