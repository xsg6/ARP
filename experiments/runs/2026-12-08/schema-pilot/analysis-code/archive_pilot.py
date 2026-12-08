"""Archive the completed pilot, verify all member hashes and prepare review files."""
from pathlib import Path
import hashlib,json,sys,zipfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
from pilot_common import read,save,sha,utc

assert read(ROOT/'final-integrity-audit.json')['passed']
pub=ROOT/'publication';pub.mkdir(exist_ok=True)
include=[]
for p in sorted(ROOT.rglob('*')):
    if not p.is_file():continue
    rel=p.relative_to(ROOT)
    if rel.parts[0] in ('work','publication','offload') or '__pycache__' in rel.parts:continue
    if p.suffix in ('.partial','.lock','.class','.sock'):continue
    include.append(p)
manifest=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in include]
target=pub/'generation-pilot-data.zip'
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in include:z.write(p,str(p.relative_to(ROOT)))
    z.writestr('archive-file-manifest.json',json.dumps(manifest,indent=2)+'\n')
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    assert len(z.namelist())==len(set(z.namelist()))==len(manifest)+1
    for row in manifest:
        data=z.read(row['path']);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
meta=dict(path=target.name,bytes=target.stat().st_size,sha256=sha(target),files=len(manifest)+1,generated_utc=utc(),
    content='All raw outputs, generation prompts/token IDs, validation logs, before/after sources, controls, frozen inputs, code, diagnostics, and measured resource records; original model weights remain at their verified server model path.')
save(pub/'data-archive.json',meta)
save(pub/'archive-verification.json',dict(passed=True,archive_sha256=meta['sha256'],crc_passed=True,manifest_files_verified=len(manifest),utc=utc()))
names=['protocol.json','sampling.json','inputs.json','prompt-preflight.json','implementation-check.json','deadline-probe.json','model-probe.json',
    'model-integrity.json','model-integrity-reuse.json','generator-main-ready.json','generator-probe-ready.json','controls-summary.json',
    'frozen-files.json','runtime-environment.json','github-preregistration.json','main-launch.json','main-exit.json','complete.json','chain-order.json',
    'main-errors.json','generator-released.json','analysis/report.json','analysis/passing-candidates.json','analysis/output-format-diagnostics.json','analysis-addenda.json','round-conclusion.json','effective-generation-settings.json',
    'final-integrity-audit.json','process-audit.json','postprocess-exit.json','analysis-script-incident.json',
    'postprocess-exit-attempt-1.json','analysis/interpretation.json','interface-checks.json','next-experiment-plan.json','pipeline-status.json','model-format-probe.json']
names += [str(p.relative_to(ROOT)) for folder in ('code','dependencies','analysis-code','model-config') for p in sorted((ROOT/folder).glob('*')) if p.is_file() and p.suffix in ('.json','.py')]
files=[dict(path=n,content=(ROOT/n).read_bytes().decode('utf-8')) for n in names if (ROOT/n).exists()]
for n in ('data-archive.json','archive-verification.json'):files.append(dict(path=n,content=(pub/n).read_bytes().decode('utf-8')))
save(pub/'review-files.json',files)
print(json.dumps(meta))
