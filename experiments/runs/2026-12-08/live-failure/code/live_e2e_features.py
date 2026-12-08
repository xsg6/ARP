"""Resident GPU service; every request freshly encodes the entire original defect pool."""
import argparse,gc,hashlib,json,os,socket,time,traceback
from collections import defaultdict
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModel,AutoTokenizer
from optimization_encode import extract_group
from optimization_score_hardneg import Network,calibrate

def save(p,v):
    tmp=p.with_suffix('.partial');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)

def run(a):
    started=time.monotonic();torch.set_num_threads(2)
    groups=defaultdict(list)
    for line in (a.root/'online-input.jsonl').read_text().splitlines():
        r=json.loads(line);groups[r['defect']].append(r)
    for rs in groups.values():rs.sort(key=lambda r:r['id'])
    fold_map=json.loads((a.root/'folds.json').read_text())
    names=['unixcoder-base','Qwen2.5-Coder-1.5B','Qwen2.5-Coder-7B']
    tokens={name:AutoTokenizer.from_pretrained(a.models/name,local_files_only=True) for name in names}
    nets={};events=[]
    for name in names:
        t=time.monotonic()
        caps={i:max(1024**3,int(torch.cuda.mem_get_info(i)[0])-int(2.5*1024**3)) for i in range(torch.cuda.device_count())}
        nets[name]=AutoModel.from_pretrained(a.models/name,local_files_only=True,dtype='auto',
            device_map='sequential',max_memory={**caps,'cpu':'96GiB'},offload_buffers=True).eval()
        events.append(dict(model=name,load_seconds=time.monotonic()-t,gpu_caps=caps,placement=nets[name].hf_device_map))
    heads={};cal={}
    for mode in ('hard-last','hard-fusion5'):
        for fold in range(3):
            folder=a.optimization/'hard-negative-scores'/mode
            cal[mode,fold]=json.loads((folder/f'calibration-{fold}.json').read_text())
            for seed in (11,23,37,53,71):
                ckpt=torch.load(folder/f'head-{fold}-{seed}.pt',map_location='cpu',weights_only=True)
                net=Network('last' if mode=='hard-last' else 'fusion',ckpt['edit_dim'],ckpt['widths'])
                net.load_state_dict(ckpt['state']);heads[mode,fold,seed]=net.cuda().eval()
    startup=time.monotonic()-started;batch=1;offloaded=False
    a.root.joinpath('features').mkdir(exist_ok=True)
    address=a.root/f'gpu-{a.gpu}.sock'
    if address.exists():address.unlink()
    server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);server.bind(str(address));server.listen(8)
    ready=dict(pid=os.getpid(),physical_gpu=a.gpu,startup_seconds=startup,model_loads=events,
        visible_physical_gpus=os.environ.get('CUDA_VISIBLE_DEVICES'),cuda_name=torch.cuda.get_device_name(),allocated_bytes=torch.cuda.memory_allocated(),batch=batch)
    save(a.root/f'gpu-{a.gpu}-ready.json',ready);print(json.dumps(ready),flush=True)
    while True:
        client,_=server.accept();f=client.makefile('rb');request=None;begin=time.monotonic();recoveries=[]
        try:
            request=json.loads(f.readline());deadline=float(request['deadline']);mode=request['mode'];rows=groups[request['defect']]
            features=[];timings=[];widths=[]
            for number,name in enumerate(names):
                collected=[];stage=time.monotonic()
                offset=0
                while offset<len(rows):
                    if time.monotonic()>=deadline:raise TimeoutError('Feature deadline reached')
                    try:
                        chunk=list(range(offset,min(offset+batch,len(rows))))
                        array,seconds,_=extract_group(rows,chunk,tokens[name],nets[name],'edit' if number==0 else 'prefix',2048,batch)
                        collected.append(array);offset+=len(chunk)
                    except torch.cuda.OutOfMemoryError:
                        torch.cuda.empty_cache()
                        if batch>1:
                            batch=1;recoveries.append(dict(action='batch_to_1',model=name,elapsed=time.monotonic()-begin));continue
                        if offloaded:raise
                        old=nets.pop(names[-1]);del old;gc.collect();torch.cuda.empty_cache()
                        free=int(torch.cuda.mem_get_info()[0]);cap={i:max(1024**3,int(torch.cuda.mem_get_info(i)[0])-5*1024**3) for i in range(torch.cuda.device_count())}
                        nets[names[-1]]=AutoModel.from_pretrained(a.models/names[-1],local_files_only=True,dtype='auto',
                            device_map='auto',max_memory={**cap,'cpu':'96GiB'},offload_buffers=True).eval()
                        offloaded=True;recoveries.append(dict(action='7B_CPU_weight_offload',gpu_cap=cap,placement=nets[names[-1]].hf_device_map))
                features.append(np.concatenate(collected));timings.append(time.monotonic()-stage)
                if number:widths.append(features[-1].shape[-1])
            x=features[0];h=np.concatenate(features[1:],axis=-1);score_start=time.monotonic();members=[]
            density=[9] if mode=='hard-last' else [1,3,5,7,9]
            with torch.inference_mode():
                for fold in fold_map[mode][request['defect']]:
                    raws=[]
                    for seed in (11,23,37,53,71):
                        logits=[]
                        for i in range(0,len(rows),64):
                            logits.extend(heads[mode,fold,seed](torch.as_tensor(x[i:i+64],device='cuda'),
                                torch.as_tensor(h[i:i+64,density],device='cuda')).cpu().numpy())
                        raws.append(logits)
                    members.append(calibrate(np.asarray(raws),cal[mode,fold]))
            member=np.mean(members,axis=0);p=member.mean(0);u=member.std(0,ddof=1)
            torch.cuda.synchronize();score_seconds=time.monotonic()-score_start
            artifact=a.root/'features'/(request['key']+'.npz');persist=time.monotonic()
            with artifact.with_suffix('.partial').open('wb') as out:
                np.savez(out,ids=np.asarray([r['id'] for r in rows]),diff=x,prefix=h,members=member)
            artifact.with_suffix('.partial').replace(artifact)
            response=dict(ok=True,ids=[r['id'] for r in rows],p=p.tolist(),u=u.tolist(),
                model=mode,folds=fold_map[mode][request['defect']],gpu=a.gpu,encoding_stage_seconds=dict(zip(names,timings)),
                scoring_seconds=score_seconds,feature_persistence_seconds=time.monotonic()-persist,
                service_seconds=time.monotonic()-begin,batch=batch,recoveries=recoveries,artifact=str(artifact),
                allocated_bytes=torch.cuda.memory_allocated(),peak_allocated_bytes=torch.cuda.max_memory_allocated())
        except Exception as error:
            response=dict(ok=False,error=type(error).__name__,message=str(error),recoveries=recoveries,
                service_seconds=time.monotonic()-begin,traceback=traceback.format_exc()[-8000:])
        if request:
            save(a.root/'features'/(request['key']+'.json'),response)
        try:client.sendall((json.dumps(response)+'\n').encode())
        except (BrokenPipeError,ConnectionResetError):pass
        f.close();client.close()
        print(json.dumps(dict(key=request.get('key') if request else None,ok=response['ok'],
            seconds=response['service_seconds'],error=response.get('error'),recoveries=recoveries)),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('root','optimization','models'):p.add_argument(k,type=Path)
    p.add_argument('--gpu',type=int,required=True);run(p.parse_args())
