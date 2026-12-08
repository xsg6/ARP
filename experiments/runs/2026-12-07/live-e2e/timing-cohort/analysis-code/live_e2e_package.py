"""Archive actual live logs/results and frozen inputs; keep large fresh tensors on server."""
import argparse,datetime,hashlib,json,zipfile
from pathlib import Path

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

def run(base):
    roots=[base/'live-e2e-20261207',base/'live-e2e-repairable-20261207']
    destination=roots[0]/'publication';destination.mkdir(exist_ok=True)
    for root in roots:
        assert (root/'complete.json').exists() and load(root/'analysis/report.json')['complete']
        expected=load(root/'protocol.json')['expected_jobs']
        assert len(list((root/'jobs').glob('*.json')))==expected
        settings=load(root/'execution-settings.json')
        for name,digest in settings['code'].items():assert sha(root/'code'/name)==digest,(root,name)
        for path,digest in settings['dependencies'].items():assert sha(Path(path))==digest,path
    inventory=[];records=[];feature_records=[]
    for label,root in zip(('timing-cohort','repairable-diagnostic'),roots):
        directories=['code','analysis-code','analysis','jobs','attempts','events','cleanup','requests','logs','canary']
        for directory in directories:
            for p in sorted((root/directory).rglob('*')):
                if p.is_file() and p.suffix not in ('.pyc','.class','.partial'):
                    records.append((label+'/'+str(p.relative_to(root)),p))
        for p in sorted(root.iterdir()):
            if p.is_file() and p.suffix in ('.json','.jsonl','.py','.sh','.log') and p.name not in ('online-input.jsonl','registration-files.json'):
                records.append((label+'/'+p.name,p))
        service=Path(load(root/'protocol.json').get('shared_feature_service_root',root))
        for p in sorted((root/'attempts').glob('*.json')):
            if p.stem.startswith('canary-'):continue
            response=service/'features'/(p.stem+'.json')
            if response.exists():records.append((label+'/fresh-features/'+response.name,response))
            tensor=service/'features'/(p.stem+'.npz')
            if tensor.exists():feature_records.append(dict(path=str(tensor),bytes=tensor.stat().st_size,sha256=sha(tensor)))
    for p in sorted((base/'stage-cost-20261207').rglob('*')):
        if p.is_file() and p.suffix not in ('.pyc','.partial'):
            records.append(('stage-cost-development/'+str(p.relative_to(base/'stage-cost-20261207')),p))
    unique={}
    for name,p in records:unique[name]=p
    selected={b for root in roots for b in load(root/'protocol.json')['defects']}
    previous=base/'redesign-20261207/pool-v2/manifest.jsonl'
    source=[r for r in map(json.loads,previous.read_text().splitlines()) if r['defect'] in selected]
    input_fields=('id','defect','project','bug','original','patch','buggy_context','patched_context','gen_score','correct','label_basis','status','seconds','checkout_seconds','compile_seconds','test_seconds')
    small=[{k:r.get(k) for k in input_fields} for r in source]
    metadata=dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),server_roots=list(map(str,roots)),
        inventory=inventory,fresh_tensor_artifacts_on_server=feature_records,
        historical_manifest=dict(path=str(previous),sha256=sha(previous)),selected_unique_defects=len(selected),selected_unique_candidates=len(source),
        archive_scope='Full new runtime event traces, stage logs, frozen configs, candidate inputs/labels, p/u outputs and analysis. Fresh high-dimensional tensors and original model weights remain on server with SHA256.',
        validation='Both live rounds complete and executing Python source/dependency SHA256 values unchanged from pre-main freeze')
    archive=destination/'live-experiment-data.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,p in sorted(unique.items()):
            content=p.read_bytes()
            inventory.append(dict(path=name,bytes=len(content),sha256=hashlib.sha256(content).hexdigest()))
            z.writestr(name,content)
        z.writestr('frozen-selected-candidate-inputs-and-labels.jsonl',''.join(json.dumps(r)+'\n' for r in small))
        save(destination/'artifact-inventory.json',metadata)
        z.write(destination/'artifact-inventory.json','artifact-inventory.json')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for row in inventory:assert hashlib.sha256(z.read(row['path'])).hexdigest()==row['sha256']
    manifest=dict(path=archive.name,bytes=archive.stat().st_size,sha256=sha(archive),files=len(unique),
        fresh_tensor_files_on_server=len(feature_records),frozen_source_hashes_passed=True,zip_crc_passed=True)
    save(destination/'data-archive.json',manifest)
    summary=dict(timing_cohort=load(roots[0]/'analysis/report.json'),repairable_diagnostic=load(roots[1]/'analysis/report.json'),
        stage_cost=load(base/'stage-cost-20261207/results/selection.json'),stage_cost_error=load(base/'stage-cost-20261207/results/cost-comparison.json'),
        main_warning='Timing cohort and known-repairable diagnostic must be reported separately; do not pool their repair rates.',
        dataset_boundary='Development replication, not an untouched confirmation set; starts with fixed already-generated candidate pools.',
        data_archive=manifest)
    save(destination/'combined-report.json',summary)
    review=[dict(path=name,content=p.read_text()) for name,p in unique.items()
        if p.suffix in ('.py','.sh') or name.endswith(('protocol.json','execution-settings.json','analysis/report.json','analysis/paired-outcomes.json','canary/result.json','parity.json','selection.json','cost-comparison.json','baseline-invariance.json','provenance.json'))]
    for p in destination.glob('*.json'):
        if p.name!='review-files.json':review.append(dict(path='publication/'+p.name,content=p.read_text()))
    (destination/'review-files.json').write_text(json.dumps(review,ensure_ascii=False))
    print(json.dumps(manifest),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);run(p.parse_args().base)
