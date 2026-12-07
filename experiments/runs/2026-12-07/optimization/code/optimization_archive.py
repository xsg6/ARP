"""Publish exact numeric development data; retain large weights/traces on server with hashes."""
import argparse,csv,gzip,hashlib,io,json,zipfile
from pathlib import Path
import numpy as np

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(root,previous):
    dest=root/'publication';dest.mkdir(exist_ok=True)
    rows=[json.loads(s) for s in (previous/'pool-v2/manifest.jsonl').read_text().splitlines()]
    rows=[r for r in rows if r['split']!='test'];ids=[r['id'] for r in rows]
    models=[];arrays=[];prediction_sources=[]
    columns=['p','u','entropy','mi','score_seconds','feature_seconds']
    metadata=[]
    for folder in ('scores','hard-negative-scores','calibration-ablation'):
        for p in sorted((root/folder).glob('*/predictions.csv')):
            byid={r['id']:r for r in csv.DictReader(p.open())};assert set(byid)==set(ids)
            models.append(p.parent.name)
            arrays.append([[float(byid[i].get(c,0)) for c in columns] for i in ids])
            prediction_sources.append(dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=digest(p),columns_present=list(next(iter(byid.values())))))
        metadata.extend(p for p in (root/folder).rglob('*.json') if p.is_file())
    buffer=io.BytesIO();np.savez_compressed(buffer,ids=np.asarray(ids),models=np.asarray(models),columns=np.asarray(columns),values=np.asarray(arrays,dtype=np.float64))
    numeric=buffer.getvalue()
    bugs=sorted({r['defect'] for r in rows});policies=['generation','mean','ratio','best_development_cost','joint','matched_no_uncertainty','entropy_control','shuffled_control']
    indexes=[];outcomes=[];id_index={s:i for i,s in enumerate(ids)};id_index['']=-1
    numeric_columns=['correct_lower','correct_upper','unknown','returned','attempted','elapsed']
    for folder in ('development-evaluation','hard-negative-evaluation'):
        with gzip.open(root/folder/'selected-outcomes.jsonl.gz','rt') as stream:
            for line in stream:
                r=json.loads(line)
                if r['feature_charged'] and r['rule']=='first':
                    indexes.append([models.index(r['model']),policies.index(r['policy']),r['budget'],bugs.index(r['defect']),id_index[r['returned_id']],id_index[r['interrupted_id']]])
                    outcomes.append([r[k] for k in numeric_columns])
    compact=io.BytesIO()
    np.savez_compressed(compact,index=np.asarray(indexes,dtype=np.int32),values=np.asarray(outcomes,dtype=np.float64),
        index_columns=np.asarray(['model','policy','budget_seconds','defect','returned_id','interrupted_id']),
        value_columns=np.asarray(numeric_columns),models=np.asarray(models),policies=np.asarray(policies),defects=np.asarray(bugs),candidate_ids=np.asarray(ids))
    labels=[{k:r[k] for k in ('id','defect','project','split','correct','label_basis','passed','status','seconds','gen_score')} for r in rows]
    retained=[]
    for folder in ('scores','hard-negative-scores'):
        for p in sorted((root/folder).glob('*/*.pt')):
            retained.append(dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=digest(p),role='trained_checkpoint'))
    for name in ('reference-features-verified.npz','development-evaluation/selected-outcomes.jsonl.gz','hard-negative-evaluation/selected-outcomes.jsonl.gz'):
        p=root/name;retained.append(dict(path=name,bytes=p.stat().st_size,sha256=digest(p),role='large_raw_artifact'))
    inventory=dict(server_root=str(root),numeric_models=models,numeric_columns=columns,
        numeric_note='Float64 from exact CSV parsing. Absent optional fields filled with zero; original columns listed per source. Decision fields p/u/feature_seconds are present for all models.',
        prediction_sources=prediction_sources,server_artifacts=retained,
        candidate_manifest=dict(path=str(previous/'pool-v2/manifest.jsonl'),sha256=digest(previous/'pool-v2/manifest.jsonl')),
        scope='198 development defects / 4828 original generated candidates. No reference patches added to candidate pool. All 165 new trained checkpoints remain on server.',
        outcomes='All selected-policy, charged-feature, first-return outcomes published as lossless numeric arrays without attempt-order arrays. Index columns use named enum arrays; returned/interrupted ID -1 means empty. Budget column is seconds, not an enum index. Full first/best, charged/uncharged raw order traces retained on server; all aggregate curves published.')
    (dest/'artifact-inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    archive=dest/'development-data.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr('candidate-predictions.npz',numeric,compress_type=zipfile.ZIP_STORED)
        z.writestr('candidate-labels.jsonl',''.join(json.dumps(r)+'\n' for r in labels))
        z.writestr('selected-outcomes-first-charged.npz',compact.getvalue(),compress_type=zipfile.ZIP_STORED)
        z.write(dest/'artifact-inventory.json','artifact-inventory.json')
        for p in metadata:z.write(p,str(p.relative_to(root)))
        for folder in ('development-evaluation','hard-negative-evaluation'):
            for p in (root/folder).iterdir():
                if p.suffix in ('.json','.jsonl'):z.write(p,str(p.relative_to(root)))
        for name in ('ranking-by-defect.json','ranking-paired.json','scheduling-paired.json','member-ranking.json','prefix-candidate-audit.jsonl.gz'):
            z.write(root/name,name)
        for p in sorted(root.glob('*.log')):z.write(p,'logs/'+p.name)
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    manifest=dict(path=archive.name,bytes=archive.stat().st_size,sha256=digest(archive),trained_checkpoints=len([r for r in retained if r['role']=='trained_checkpoint']),models=len(models),candidates=len(ids),archive_validation='ZIP CRC checks passed')
    (dest/'data-archive.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('previous',type=Path)
    a=p.parse_args();run(a.root,a.previous)
