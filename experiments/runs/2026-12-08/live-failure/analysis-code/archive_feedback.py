"""Archive a completed live round; retain large fresh tensors with a hash inventory."""
from pathlib import Path
import argparse, datetime, hashlib, json, zipfile

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main(root):
    assert (root/'complete.json').exists()
    report=json.loads((root/'analysis/report.json').read_text())
    assert report['complete'] and report['completed_jobs']==json.loads((root/'protocol.json').read_text())['expected_jobs']
    audit=json.loads((root/'analysis/feedback-trace-audit.json').read_text())
    assert audit['source_and_protocol_unchanged'] and not audit['violations']
    pub=root/'publication';pub.mkdir(exist_ok=True)
    large=[]
    for p in sorted((root/'features').glob('*.npz')):
        large.append(dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=sha(p)))
    (root/'fresh-tensor-inventory.json').write_text(json.dumps(dict(files=large,
        storage='Fresh tensors remain on the server at this run root; exact hashes and all scalar scores/logs are archived.',
        bytes=sum(p['bytes'] for p in large)),indent=2)+'\n')
    include=[]
    for p in sorted(root.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(root)
        if rel.parts[0] in ('work','publication') or '__pycache__' in rel.parts:continue
        if rel.parts[0]=='features' and p.suffix=='.npz':continue
        if p.suffix in ('.lock','.sock','.partial','.class'):continue
        include.append(p)
    manifest=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=sha(p)) for p in include]
    target=pub/'live-failure-data.zip'
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in include:z.write(p,str(p.relative_to(root)))
        z.writestr('archive-file-manifest.json',json.dumps(manifest,indent=2)+'\n')
    meta=dict(path=target.name,bytes=target.stat().st_size,sha256=sha(target),files=len(manifest)+1,
        generated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),fresh_tensors=len(large))
    (pub/'data-archive.json').write_text(json.dumps(meta,indent=2)+'\n')
    names=['protocol.json','implementation-check.json','parity.json','gpu-1-ready.json','execution-settings.json',
        'main-launch.json','main-exit.json','github-preregistration.json','complete.json','fresh-tensor-inventory.json',
        'analysis/report.json','analysis/paired-outcomes.json','analysis/feedback-trace-audit.json','round-conclusion.json',
        'analysis/final-integrity-audit.json','analysis/feedback-observability.json','analysis/paired-case-explanations.json',
        'analysis/cost-scale-decomposition.json','final-audit-exit.json','analysis-script-incident.json','placement-adjustment.json',
        'gpu-inventory-at-launch.json','resource-sampler-launch.json','runtime-environment.json',
        'input-integrity-audit.json','process-audit.json','gpu-service-stop.json','buggy-baselines.json','baseline-input-provenance.json',
        'analysis/resource-timing-audit.json','analysis/compiler-diagnostic-summary.json','analysis/generation-boundary-audit.json']
    names.extend(p.name for p in sorted(root.glob('gpu-*-ready.json')) if p.name not in names)
    names.extend(str(p.relative_to(root)) for folder in ('code','analysis-code') for p in sorted((root/folder).glob('*.py')))
    files=[dict(path=n,content=(root/n).read_text()) for n in names if (root/n).exists()]
    (pub/'review-files.json').write_text(json.dumps(files,ensure_ascii=False))
    print(json.dumps(meta))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);main(p.parse_args().root)
