"""Retrospective inspection of the unchanged generator boundary on development cases."""
from pathlib import Path
import ast, datetime, hashlib, json

ROOT=Path('/home/keyan/TYY/thesis-experiments/live-failure-20261208')
BASE=ROOT.parent
source=BASE/'full-analysis-code/full_suite.py'
text=source.read_text()
expected=json.loads((ROOT/'execution-settings.json').read_text())['dependencies'][str(source)]
assert hashlib.sha256(source.read_bytes()).hexdigest()==expected
functions={node.name:ast.get_source_segment(text,node) for node in ast.parse(text).body if isinstance(node,ast.FunctionDef)}
rows=json.loads((BASE/'failure-feedback-20261208/historical-feedback.json').read_text())
seen=set();examples=[]
for r in sorted(rows,key=lambda r:r['id']):
    if r['status']!='compile_failed' or r['defect'] in seen:
        continue
    if not any('expected' in m for m in r.get('compiler_messages',[])):
        continue
    candidate_path=BASE/'full-suite-combined/candidate-spool'/(r['id']+'.json')
    candidate=json.loads(candidate_path.read_text());seen.add(r['defect'])
    examples.append(dict(id=r['id'],defect=r['defect'],candidate_path=str(candidate_path),
        candidate_sha256=hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
        compiler_messages=r['compiler_messages'][:5],
        regions=[{k:v for k,v in region.items() if k in ('id','file','start','stop','original')} for region in candidate['regions']],
        replacements=candidate['replacements'],source_draws=candidate.get('source_draws')))
    if len(examples)==4:
        break
result=dict(
    scope='Post-hoc source and illustrative development-case inspection; no new generation and no live-policy changes.',
    created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),generator_source=str(source),generator_source_sha256=expected,
    generator_functions={k:functions[k] for k in ('repair_prompt','parse_output','generate_batch','apply_edits')},
    example_selection='First four distinct development defects by sorted candidate ID among compile failures with an expected diagnostic; selected for inspection, not a representative sample.',
    examples=examples,
    findings=[
        'The generator asks for exact localized replacements; regions may be fragments of statements or empty insertion points.',
        'Parsing enforces fences/JSON keys and excludes unchanged outputs, but does not verify Java syntax in its surrounding source.',
        'The applier checks the exact original span and applies edits in descending source order; current-round official-fix controls passed on Closure, Mockito, and Time.',
        'Closure-132 example replaces the continuation of an if condition with a comment, leaving the surrounding expression invalid.',
        'Closure-118 example inserts a closing brace at an empty region; subsequent compilation reports class/interface/enum errors.',
        'For empty regions, the prompt prints start+1..stop, so the numeric interval is reversed. It says insertion point but does not mark the exact gap inside context.',
        'These examples motivate explicit insertion-gap markers, preserved surrounding tokens, and syntax-aware proposal checks. They do not establish a general application bug or a guaranteed repair gain.'],
    followup_controls=[
        'First compare existing prompts with explicitly marked replacement spans/insertion gaps at equal generated-token and validation budgets.',
        'Compare one-shot generation against iterative diagnostic-conditioned revision; include generic retry and format/syntax-only controls.',
        'Count generation, compiler checks, inference, and validation time; retain duplicate/invalid draws and failures in efficiency totals.',
        'Evaluate known-correct candidate coverage and semantic correctness separately from compilation and test passing.',
        'Any claimed innovation needs separation from established feedback-driven repair work and a new frozen evaluation design.'])
(ROOT/'analysis/generation-boundary-audit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(examples=[r['defect'] for r in examples],source_unchanged=True,new_generation=False)))
