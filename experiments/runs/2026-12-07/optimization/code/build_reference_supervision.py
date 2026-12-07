"""Build auxiliary development supervision without altering generated candidate pools."""
import argparse,json,hashlib
from pathlib import Path
from transformers import AutoTokenizer
from full_analysis import feature_inputs,training_input
from full_suite import read_rows,json_file

def sha(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    roster=read_rows(args.pool/'roster.jsonl')
    split={(r['project'],str(r['bug'])):r['split'] for r in roster}
    source=read_rows(args.combined/'roster.jsonl')
    tokens=[AutoTokenizer.from_pretrained(args.models/name,local_files_only=True) for name in ('Qwen2.5-Coder-1.5B','Qwen2.5-Coder-7B')]
    result=[];excluded=[]
    for item in source:
        key=(item['project'],str(item['bug']))
        if split[key]=='test':continue
        controls={v:read_rows(args.combined/'controls'/(item['id']+'-'+v+'.json'))[0]['status'] for v in ('b','f')}
        if controls!={'b':'tests_failed','f':'passed'}:
            excluded.append(dict(defect=item['id'],reason='controls',controls=controls));continue
        reference=args.combined/'references'/(item['id']+'.json')
        ref=read_rows(reference)[0]
        patch=Path(item['metadata'])/'patches'/(str(item['bug'])+'.src.patch')
        current_sha=sha(patch)
        canonical_sha=hashlib.sha256(patch.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
        if item['official_patch_sha256'] not in (current_sha,canonical_sha):
            excluded.append(dict(defect=item['id'],reason='official_source_hash_differs',recorded=item['official_patch_sha256'],current=current_sha))
            continue
        modified=dict(item,replacements=ref['replacements'])
        features=feature_inputs(modified)
        lengths=[len(t.encode(features['patch'],add_special_tokens=False)) for t in tokens]
        if max(lengths)>=2048 or min(lengths)==0:
            excluded.append(dict(defect=item['id'],reason='reference_exceeds_frozen_feature_context',lengths=lengths));continue
        identifier='reference-'+hashlib.sha256(json.dumps([item['id'],ref['replacements']],sort_keys=True).encode()).hexdigest()
        result.append(dict(id=identifier,project=item['project'],bug=str(item['bug']),defect=item['id'],split=split[key],
            correct=1,role='auxiliary_reference_only',label_basis='official_development_fix_with_verified_controls',
            reference_sha256=sha(reference),official_patch_sha256=item['official_patch_sha256'],source_raw_sha256=current_sha,
            source_verification='raw' if current_sha==item['official_patch_sha256'] else 'CRLF_to_LF_only',**features,**training_input(modified)))
    with (args.output/'manifest.jsonl').open('x') as stream:
        stream.writelines(json.dumps(r,ensure_ascii=False)+'\n' for r in result)
    generated=[r for r in read_rows(args.pool/'manifest.jsonl') if r['split']!='test']
    canaries=[dict(r,role='encoding_canary') for r in (min(generated,key=lambda r:len(r['patch'])),max(generated,key=lambda r:len(r['patch'])))]
    with (args.output/'encoding-manifest.jsonl').open('x') as stream:
        stream.writelines(json.dumps(r,ensure_ascii=False)+'\n' for r in result+canaries)
    json_file(args.output/'audit.json',dict(references=len(result),excluded=excluded,
        encoding_canaries=[r['id'] for r in canaries],
        development_only=all(r['project'] in ('Closure','Mockito','Time') for r in result),
        pool_manifest_sha256=sha(args.pool/'manifest.jsonl'),manifest_sha256=sha(args.output/'manifest.jsonl'),
        scope='Auxiliary training only. Not candidates, not evaluation positives; folds exclude references from calibration and OOF defects.'))
    print((args.output/'audit.json').read_text(),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('combined','pool','models','output'):p.add_argument(name,type=Path)
    run(p.parse_args())
