"""Publish every frozen replay outcome and the explanatory diagnostics."""
from pathlib import Path
import datetime,hashlib,json,zipfile
ROOT=Path('/home/keyan/TYY/thesis-experiments/failure-feedback-20261208')
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(n,v):(ROOT/n).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
protocol=read(ROOT/'protocol.json');assert read(ROOT/'complete.json')['replay_jobs']==5544 and read(ROOT/'exit.json')['returncode']==0
checks={n:sha(ROOT/'code'/n)==s for n,s in protocol['code_sha256'].items()}
checks.update({n:sha(Path(n))==s for n,s in protocol['input_sha256'].items()});assert all(checks.values())
assert read(ROOT/'results/baseline-invariance.json')['passed']
save('final-integrity-audit.json',dict(passed=True,checks=checks))
summary=read(ROOT/'results/summary.json');paired=read(ROOT/'results/paired.json');audit=read(ROOT/'mechanism-audit.json');support=read(ROOT/'candidate-support-audit.json')
save('round-conclusion.json',dict(scope=protocol['scope'],replay_jobs=5544,budgets=protocol['budgets'],
    known_correct_curves={p:[r['known_correct'] for r in summary if r['policy']==p] for p in protocol['policies']},
    primary_comparison=[r for r in paired if r['policy']=='format_typed' and r['baseline']=='format_feedback'],
    findings=[
        'The primary 240-second typed-feedback comparison ties format plus coarse feedback on all returned candidate IDs, not just known-correct counts.',
        'The same is true at 120 and 480 seconds. At 60 seconds typed/local-compilation feedback loses Mockito-34, so it does not dominate the coarse control.',
        'Simple soft format demotion gains Closure-11 at 120 seconds in the historical replay. This gain also appears in the combined controls and must not be attributed to finer failure feedback.',
        'Typed feedback changes the observed candidate-order prefix for 158 of 198 defects at 240 seconds, with 28 observed partial-progress events and 738 local-compilation updates affecting remaining candidates. It is exercised but produces no additional returned repair in the primary comparison.',
        'Retrospective exact error-line transfer has 16230 compilation-failure targets among 16834 directed edges, but also 603 test-failing compiled targets and one test timeout. It is an imperfect predictor, not verified failure equivalence or a safe hard filter.',
        'The frozen development pool contains 43 known-correct candidates across only 18 defects. Pure reordering cannot exceed 18 known-correct repaired defects on these labels; unknown candidates prevent claiming the other defects are truly unrepairable.',
        'Mean ordering encounters an unknown test-passing candidate before known-correct candidates on Closure-115, and a known-incorrect test-passing candidate first on Mockito-38. The first-passing stopping rule can block later correct repairs.',
        'The fixed four live arms are retained despite the null replay result. No winner substitution or outcome-based parameter search is performed.'
    ],mechanism_activation=[r for r in audit['policy_activation'] if r['policy']=='format_typed'],
    support_summary={k:v for k,v in support.items() if k not in ['details','limitations']},limitations=protocol['limitations']+audit['limitations'],
    next_research_hypotheses=[
        'Investigate generation/validation feedback that creates additional compilable and correct candidates, with generation costs and verification recorded under an equal total budget. This changes the fixed-pool problem and requires its own frozen protocol and prior-art comparison.',
        'Investigate whether stronger correctness evidence after an initially test-passing patch avoids early overfitting returns. More tests or model judgment are not automatic correctness oracles and must be validated independently.',
        'Retain format-only and coarse-feedback controls; do not relabel improvements from basic output handling as a new learned scheduling contribution.',
        'Freeze any final mechanism before evaluation on genuinely uninspected defects. All results here remain development evidence.'
    ],sources=read(ROOT/'sources.json')))
pub=ROOT/'publication';pub.mkdir(exist_ok=True)
include=[p for p in sorted(ROOT.rglob('*')) if p.is_file() and 'publication' not in p.relative_to(ROOT).parts and '__pycache__' not in p.parts]
manifest=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in include]
archive=pub/'failure-feedback-data.zip'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in include:z.write(p,str(p.relative_to(ROOT)))
    z.writestr('archive-file-manifest.json',json.dumps(manifest,indent=2)+'\n')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert all(hashlib.sha256(z.read(r['path'])).hexdigest()==r['sha256'] for r in manifest)
meta=dict(path=archive.name,bytes=archive.stat().st_size,sha256=sha(archive),files=len(manifest)+1,verified=True)
(pub/'data-archive.json').write_text(json.dumps(meta,indent=2)+'\n')
names=['protocol.json','sources.json','feedback-availability.json','implementation-check.json','final-integrity-audit.json',
    'complete.json','exit.json','round-conclusion.json','results/summary.json','results/paired.json','results/baseline-invariance.json',
    'mechanism-audit.json','candidate-support-audit.json','buggy-baselines.json','prepare_failure_server.py']
names.extend(str(p.relative_to(ROOT)) for folder in ['code','analysis-code'] for p in (ROOT/folder).glob('*.py'))
files=[dict(path=n,content=(ROOT/n).read_text()) for n in names]
(pub/'review-files.json').write_text(json.dumps(files,ensure_ascii=False))
print(json.dumps(meta))
