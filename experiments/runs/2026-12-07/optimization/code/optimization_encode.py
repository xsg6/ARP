"""Resume exact candidate membership while batching feature extraction within each defect."""
import argparse,hashlib,json,os,time
from collections import defaultdict
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModel,AutoModelForCausalLM,AutoTokenizer

def sha(path):
    return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()

def save(path,**arrays):
    temp=path.with_suffix('.partial')
    with temp.open('wb') as stream:np.savez(stream,**arrays)
    temp.replace(path)

def batches(indices,size):
    for start in range(0,len(indices),size):yield indices[start:start+size]

def padded(sequences,pad):
    width=max(map(len,sequences))
    ids=torch.full((len(sequences),width),pad,dtype=torch.long,device='cuda')
    mask=torch.zeros_like(ids)
    for i,seq in enumerate(sequences):
        ids[i,:len(seq)]=torch.tensor(seq,device='cuda')
        mask[i,:len(seq)]=1
    return ids,mask

def extract_group(rows,indices,tok,net,kind,context,batch_size):
    values=[];seconds=[];sizes=[]
    for chosen in batches(indices,batch_size):
        torch.cuda.synchronize();start=time.perf_counter()
        if kind=='edit':
            sequences=[]
            for i in chosen:
                for code in (rows[i]['buggy_context'],rows[i]['patched_context']):
                    tokens=[tok.cls_token,'<encoder-only>',tok.sep_token]+tok.tokenize(code)[:508]+[tok.sep_token]
                    sequences.append(tok.convert_tokens_to_ids(tokens))
            ids,mask=padded(sequences,tok.pad_token_id)
            with torch.inference_mode():
                hidden=net(input_ids=ids,attention_mask=mask).last_hidden_state.float()
                vectors=(hidden*mask[:,:,None]).sum(1)/mask.sum(1)[:,None]
                a,b=vectors[::2],vectors[1::2]
                array=torch.cat((a,b,torch.abs(b-a)),dim=-1).cpu().numpy()
        else:
            sequences=[];positions=[]
            for i in chosen:
                patch=tok.encode(rows[i]['patch'],add_special_tokens=False)
                if not patch or len(patch)>=context:raise ValueError('Replacement exceeds frozen context '+rows[i]['id'])
                prefix=tok.encode('Buggy code:\n'+rows[i]['buggy_context']+'\nReplacement:\n',add_special_tokens=False)
                prefix=prefix[-(context-len(patch)):]
                sequences.append(prefix+patch)
                positions.append(len(prefix)+np.maximum(1,np.arange(1,11)*len(patch)//10)-1)
            ids,mask=padded(sequences,tok.pad_token_id or tok.eos_token_id)
            with torch.inference_mode():
                hidden=net.base_model(input_ids=ids,attention_mask=mask,use_cache=False).last_hidden_state
                array=torch.stack([hidden[j,torch.tensor(pos,device=hidden.device)] for j,pos in enumerate(positions)]).float().cpu().numpy()
        torch.cuda.synchronize();elapsed=time.perf_counter()-start
        values.extend(array);seconds.extend([elapsed/len(chosen)]*len(chosen));sizes.extend([len(chosen)]*len(chosen))
    return np.stack(values),np.asarray(seconds),np.asarray(sizes)

def run(args):
    args.output.parent.mkdir(exist_ok=True,parents=True)
    root=args.output.parent/(args.output.stem+'.checkpoints');root.mkdir(exist_ok=True)
    rows=[json.loads(s) for s in args.manifest.read_text().splitlines()]
    groups=defaultdict(list)
    for i,row in enumerate(rows):groups[f"{row['project']}-{row['bug']}"].append(i)
    names=['unixcoder-base','Qwen2.5-Coder-1.5B','Qwen2.5-Coder-7B']
    settings=dict(manifest_sha256=sha(args.manifest),code_sha256=sha(Path(__file__)),context=args.context,
        max_batch=args.batch_size,device='cuda with lossless CPU weight offload',physical_gpu=os.environ.get('CUDA_VISIBLE_DEVICES'),gpu_memory=args.gpu_memory,
        grouping='Batch within each defect; measured batch duration divided among its candidates, preserving total per-defect cost',
        models={name:sha(args.models/name/'download-manifest.json') for name in names})
    config=root/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise ValueError('Extraction resume settings differ')
    config.write_text(json.dumps(settings,indent=2)+'\n')
    merged=[];timings=[]
    for number,name in enumerate(names):
        folder=root/name;folder.mkdir(exist_ok=True)
        pending=[(key,ids) for key,ids in groups.items() if not (folder/(key+'.npz')).exists()]
        if pending:
            tok=AutoTokenizer.from_pretrained(args.models/name,local_files_only=True)
            net=AutoModel.from_pretrained(args.models/name,local_files_only=True,dtype='auto',
                device_map='auto',max_memory={0:args.gpu_memory,'cpu':'64GiB'},offload_buffers=True).eval()
            print('Placement',name,net.hf_device_map,flush=True)
            batch_size=args.batch_size
            for key,indices in pending:
                while True:
                    try:
                        features,seconds,sizes=extract_group(rows,indices,tok,net,'edit' if number==0 else 'prefix',args.context,batch_size)
                        break
                    except torch.cuda.OutOfMemoryError:
                        if batch_size==1:raise
                        batch_size=max(1,batch_size//2);torch.cuda.empty_cache()
                        print('OOM: immediately reduced batch',name,key,batch_size,flush=True)
                save(folder/(key+'.npz'),indices=indices,features=features,seconds=seconds,batch_sizes=sizes)
                print(name,key,len(indices),round(float(seconds.sum()),2),'seconds',flush=True)
            del net
            torch.cuda.empty_cache()
        pieces=[np.load(folder/(key+'.npz'),allow_pickle=False) for key in groups]
        shape=(len(rows),*pieces[0]['features'].shape[1:])
        features=np.empty(shape,dtype=np.float32);seconds=np.empty(len(rows))
        for piece in pieces:
            features[piece['indices']]=piece['features'];seconds[piece['indices']]=piece['seconds'];piece.close()
        merged.append(features);timings.append(seconds)
    save(args.output,ids=np.asarray([r['id'] for r in rows]),diff=merged[0],prefix=np.concatenate(merged[1:],axis=-1),
         widths=[v.shape[-1] for v in merged[1:]],seconds=sum(timings),edit_seconds=timings[0],
         decoder_seconds=np.stack(timings[1:]))
    args.output.with_suffix('.npz.json').write_text(json.dumps(dict(**settings,total_seconds=[float(v.sum()) for v in timings]),indent=2)+'\n')
    print('ALL FEATURES COMPLETE',len(rows),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('manifest','output','models'):p.add_argument(key,type=Path)
    p.add_argument('--batch-size',type=int,default=4);p.add_argument('--context',type=int,default=2048)
    p.add_argument('--gpu-memory',default='10GiB')
    run(p.parse_args())

