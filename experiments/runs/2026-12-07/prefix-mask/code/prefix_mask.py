"""Mask only inserted region headers and duplicate sampled positions; preserve cached states."""
import json,time
from pathlib import Path
import numpy as np
import torch
from transformers import AutoTokenizer

def valid_mask(eligible,positions):
    k=positions.shape[1]
    earlier=torch.tril(torch.ones((k,k),device=positions.device,dtype=torch.bool),diagonal=-1)
    duplicate=((positions[:,:,None]==positions[:,None,:])&earlier).any(-1)
    valid=eligible.bool()&~duplicate
    valid[~valid.any(1),-1]=True
    return valid

def tests():
    position=torch.tensor([[0,0,0,1,2],[0,0,1,2,3],[0,1,2,3,4]])
    eligible=torch.tensor([[1,1,1,1,1],[0,0,1,1,1],[0,0,0,0,0]],dtype=torch.bool)
    expected=torch.tensor([[1,0,0,1,1],[0,0,1,1,1],[0,0,0,0,1]],dtype=torch.bool)
    assert torch.equal(valid_mask(eligible,position),expected)

def extras(rows,spool,models,output):
    tests()
    startup=time.perf_counter()
    tokens=[AutoTokenizer.from_pretrained(models/name,local_files_only=True) for name in ('Qwen2.5-Coder-1.5B','Qwen2.5-Coder-7B')]
    startup=time.perf_counter()-startup
    arrays=[];records=[];seconds=[]
    for row in rows:
        begin=time.perf_counter()
        patch=row['patch'];headers=[]
        if not row.get('role')=='auxiliary_reference_only':
            item=json.loads((spool/(row['id']+'.json')).read_text());pieces=[];offset=0
            for i,(region,replacement) in enumerate(zip(item['regions'],item['replacements'],strict=True),1):
                prefix=f"// region {i}: {region['file']}\n" if len(item['regions'])!=1 else ''
                if prefix:headers.append((offset,offset+len(prefix)))
                pieces.append(prefix+replacement);offset+=len(prefix)+len(replacement)+1
            assert ('\n'.join(pieces) or '/* deleted region */')==patch,row['id']
        encoded=[t(patch,add_special_tokens=False,return_offsets_mapping=True) for t in tokens]
        assert encoded[0]['offset_mapping']==encoded[1]['offset_mapping'],'Tokenizers need separate masks'
        offsets=encoded[0]['offset_mapping'];positions=np.maximum(1,np.arange(1,11)*len(offsets)//10)-1
        eligible=[]
        for i in positions:
            start,end=offsets[i]
            eligible.append(any(not patch[j].isspace() and not any(a<=j<b for a,b in headers) for j in range(start,end)))
        arrays.append(np.column_stack([eligible,positions]))
        records.append(dict(id=row['id'],role=row.get('role','generated'),header_spans=len(headers),
            eligible=eligible,positions=positions.tolist()))
        seconds.append(time.perf_counter()-begin)
    result=np.asarray(arrays,dtype=np.float32);counts={}
    for name,density in [('fusion5',[1,3,5,7,9]),('fusion10',list(range(10)))]:
        selected=result[:,density,:];m=valid_mask(torch.tensor(selected[:,:,0]),torch.tensor(selected[:,:,1])).numpy()
        counts[name]=dict(valid_count_histogram={str(k):int((m.sum(1)==k).sum()) for k in range(1,len(density)+1)},
            no_code_fallback_rows=int((selected[:,:,0].sum(1)==0).sum()))
    (output/'mask-preprocessing.json').write_text(json.dumps(dict(scope='Existing cached prefix states only, not re-encoding or resampling',
        metadata_headers_only=True,generated_rows=sum(r['role']=='generated' for r in records),auxiliary_rows=sum(r['role']!='generated' for r in records),
        tests_passed=True,counts=counts,tokenizer_load_seconds=startup,total_preprocessing_seconds=sum(seconds),
        timing='Per-candidate metadata load, tokenization and eligibility calculation charged to feature_seconds; shared tokenizer startup recorded separately'),indent=2)+'\n')
    (output/'mask-positions.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in records))
    np.savez_compressed(output/'mask-preprocessing-timing.npz',ids=np.asarray([r['id'] for r in rows]),seconds=np.asarray(seconds))
    return result,np.asarray(seconds)
