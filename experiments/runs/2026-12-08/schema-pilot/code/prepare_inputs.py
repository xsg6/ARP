"""Outcome-independent stratification and prompt-length preflight before new generation."""
from pathlib import Path
from collections import defaultdict
import hashlib, json, shutil, sys

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT.parent
for folder in ('dependencies','evaluation','analysis','draws','chains','requests','logs','work','controls','prompts','attempts'):
    (ROOT/folder).mkdir(exist_ok=True)
for name in ('full_suite.py','public_pilot.py'):
    source=BASE/'full-analysis-code'/name;target=ROOT/'dependencies'/name
    if target.exists():assert target.read_bytes()==source.read_bytes()
    else:shutil.copy2(source,target)
sys.path.insert(0,str(ROOT/'code'))
from pilot_common import *
from transformers import AutoTokenizer

assert not (ROOT/'protocol.json').exists(),'Preparation is not an overwrite/resume operation'
dev_source=BASE/'failure-feedback-20261208/buggy-baselines.json';dev=set(read(dev_source))
roster_path=BASE/'full-suite-combined/roster.jsonl'
strata=defaultdict(list)
for line in roster_path.read_text().splitlines():
    row=json.loads(line)
    if row['id'] in dev:strata[(row['project'],'single' if len(row['regions'])==1 else 'multi')].append(row)
assert sum(map(len,strata.values()))==198
selected=[];sampling=[]
for (project,kind),rows in sorted(strata.items()):
    ordered=sorted(rows,key=lambda r:digest('generation-pilot-v1:'+r['id']))
    selected.extend(ordered[:2]);sampling.append(dict(project=project,kind=kind,eligible=len(rows),chosen=[r['id'] for r in ordered[:2]]))
assert len(selected)==12
keys=('id','project','bug','executable','harness','n_tests','regions','failure')
items=[{k:r[k] for k in keys} for r in selected]
model=Path('/home/keyan/TYY/models/Qwen2.5-Coder-7B-Instruct')
tokenizer=AutoTokenizer.from_pretrained(model,local_files_only=True)
prompt_checks=[]
for item in items:
    assert len(item['regions'])==1 or all(len(r['context'])<=4200 for r in item['regions']), 'Do not silently compare different context visibility'
    for arm in ARMS:
        text=base_prompt(item,arm)
        ids=tokenizer.apply_chat_template([{'role':'user','content':text}],tokenize=True,add_generation_prompt=True)
        assert len(ids)<=16384
        prompt_checks.append(dict(defect=item['id'],arm=arm,prompt_tokens=len(ids),sha256=digest(text),regions=len(item['regions'])))
        (ROOT/'prompts'/(item['id']+'-'+arm+'-base.txt')).write_text(text)
save(ROOT/'inputs.json',items)
save(ROOT/'sampling.json',dict(population=198,selection='Two per project x single/multi region stratum, sorted SHA256(generation-pilot-v1:ID); no outcome or known-correct filter.',strata=sampling,
    source_roster_sha256=sha(roster_path),development_membership_sha256=sha(dev_source)))
save(ROOT/'prompt-preflight.json',dict(passed=True,checks=prompt_checks,context_visibility='All chosen multi-region contexts fit legacy 4200-character per-region cap. Both variants see the same source and original failure diagnostic.'))
save(ROOT/'implementation-check.json',implementation_checks())
save(ROOT/'evaluation/developer-fixes.json',{r['id']:read(BASE/'full-suite-combined/references'/(r['id']+'.json')) for r in selected})
bugs={r['id'] for r in items}
old=[];manifest=BASE/'redesign-20261207/pool-v2/manifest.jsonl'
for line in manifest.read_text().splitlines():
    row=json.loads(line)
    if row['defect'] in bugs:old.append({k:row[k] for k in ('id','defect','status','correct','label_basis')})
save(ROOT/'evaluation/old-labels.json',old)
protocol=dict(
    created_utc=utc(),scope='Exploratory development pilot of explicit JSON schema, edit boundaries and observable diagnostic revision; not confirmatory or a novelty claim.',
    model=str(model),physical_gpu_preference='Select currently free GPU from inventory, highest currently available free memory; log any OOM recovery and placement changes.',
    defects=[r['id'] for r in items],strata=sampling,arms=list(ARMS),seeds=list(SEEDS),draws_per_chain=4,expected_chains=96,maximum_draws=384,
    generation=dict(temperature=.8,top_p=.95,top_k=0,max_new_tokens=512,max_prompt_tokens=16384,batch_size=1,
        max_generated_tokens_per_chain=2048,max_prompt_tokens_per_chain=65536,chat_template='Local instruct tokenizer apply_chat_template with one user message and assistant generation prefix',
        seeds='SHA256(generation-draw-v1:defect:replicate_seed:draw) modulo 2147483647; shared across arms for paired stochastic inputs'),
    validation=dict(workers=6,per_candidate_deadline_seconds=300,total_validation_budget_per_chain_seconds=900,control_deadline_seconds=360,
        within_chain_deduplication=True,cross_chain_validation_reuse=False,stop_after_pass=False,
        duplicates='Count every generated draw and token. Exact duplicates reuse only completed outcomes from the same chain; cache hits and saved validation work are explicit.',
        timeout='A budget timeout remains an outcome; no favorable rerun. Infrastructure failure permits one retry charged to the same validation budget.'),
    primary_comparisons=['schema_resample vs legacy_resample','marked_schema_resample vs schema_resample','marked_schema_feedback vs marked_schema_resample'],
    primary_metrics=['Compilable changed candidates per actual raw generation draw, counting parse failures/no-change as unsuccessful draws',
        'Unique compilable candidates per chain and defect', 'Defects with at least one test-passing and separately known-correct candidate'],
    secondary_metrics=['Per-defect macro averages','Compilation conditional on successfully parsed unique proposals','Invalid/unchanged/truncated/duplicate outputs',
        'Observed generation, validation, queue and cleanup costs','Unknown correctness retained explicitly'],
    source_constraints='All arms share inherited oracle edit locations, exact original editable spans, unchanged parser, source context and initial test diagnostic. No developer fix or historical candidate outcome enters generation.',
    feedback='Use only the immediately preceding selected draw and its actual completed parse/compiler/test result. On a pass or an infrastructure/timeout outcome, reset to the marked base prompt. Fixed 6000-character raw and 4000-character diagnostic limits.',
    no_early_stop='Generate up to four draws even after a pass to measure candidate coverage; these are equal caps, not a claim of identical tokens consumed.',
    controls='Fresh buggy and official-fixed control for all 12 selected defects, exact source-span and context checks; controls must pass their expected behavior before any generation.',
    timing_boundary='Warm generator and supplied localized buggy source/initial failure diagnostic. New generation and actual validation are measured. Model initialization, fresh controls, GPU admission wait and cleanup are separately retained.',
    order='Seeded hash chain order, at most six active validation chains; all generation requests serialized on one resident generator.',
    oom='Batch 1 initially. On CUDA OOM, release owned model, re-inventory GPUs and reload with larger reserve or CPU offload; retry the identical prompt/seed at most twice and retain all failed-attempt times.',
    limitations=['Twelve reused development defects; two seeds do not create 24 independent defects.','Known-region localization is inherited from the previous reconstruction and is not realistic fault-localization evaluation.',
        'No parameter or cohort changes after new generated outcomes.','The whole-method and temperature interventions are separate future experiments; this pilot isolates prompt-boundary and diagnostic-revision packages.'],
    inputs_sha256=sha(ROOT/'inputs.json'),source_manifest_sha256=sha(manifest),model_download_manifest_sha256=sha(model/'download-manifest.json'),
    model_config_sha256=sha(model/'config.json'),model_tokenizer_config_sha256=sha(model/'tokenizer_config.json'))
save(ROOT/'protocol.json',protocol)
print(json.dumps(dict(selected=protocol['defects'],chains=96,maximum_draws=384,max_base_prompt_tokens=max(r['prompt_tokens'] for r in prompt_checks))))
