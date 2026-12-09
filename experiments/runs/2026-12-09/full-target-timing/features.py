from common import *
import gc
import numpy as np
import torch
from transformers import AutoModel,AutoModelForCausalLM,AutoTokenizer

def release(net):
    del net;gc.collect()
    if torch.cuda.is_available():torch.cuda.empty_cache()

def load_model(name,causal=False):
    path=MODELS/name;tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    # Logical devices correspond to CUDA_VISIBLE_DEVICES if the caller selected one.
    options=dict(local_files_only=True,torch_dtype='auto',low_cpu_mem_usage=True)
    if torch.cuda.is_available():
        memory={i:max(0,int(torch.cuda.mem_get_info(i)[0])-int(os.environ.get('RR_RESERVE_GB','3'))*1024**3) for i in range(torch.cuda.device_count())}
        options.update(device_map='auto',max_memory=dict(memory,cpu=64*1024**3),offload_folder=str(ROOT/'offload'/name))
    else:options['device_map']={'':'cpu'}
    net=(AutoModelForCausalLM if causal else AutoModel).from_pretrained(path,**options).eval()
    return tok,net

def encoder_vector(text,tok,net):
    token=[tok.cls_token,'<encoder-only>',tok.sep_token]+tok.tokenize(text)[:508]+[tok.sep_token]
    ids=torch.tensor([tok.convert_tokens_to_ids(token)],device=net.get_input_embeddings().weight.device)
    with torch.inference_mode():
        hidden=net(input_ids=ids,attention_mask=torch.ones_like(ids)).last_hidden_state
        return hidden.float().mean(1)[0].cpu().numpy()

def decoder_vector(row,replacement,tok,net):
    patch=tok.encode(replacement,add_special_tokens=False)
    if not patch:return np.zeros((10,net.config.hidden_size),np.float32)
    if len(patch)>=2000:raise ValueError('unsupported_long_patch')
    prefix=tok.encode('Buggy code:\n'+row['buggy_context']+'\nReplacement:\n',add_special_tokens=False)
    prefix=prefix[-(2048-len(patch)):]
    # Offline extraction reserves space for the longer original or patched sequence.
    original=tok.encode(row['_original'],add_special_tokens=False)
    prefix=tok.encode('Buggy code:\n'+row['buggy_context']+'\nReplacement:\n',add_special_tokens=False)[-(2048-max(len(original) or 1,len(patch))):]
    if len(original)>=2000:raise ValueError('unsupported_long_original')
    ids=torch.tensor([prefix+patch],device=net.get_input_embeddings().weight.device)
    with torch.inference_mode():
        hidden=net.base_model(input_ids=ids,use_cache=False).last_hidden_state
        pos=len(prefix)+np.maximum(1,np.arange(1,11)*len(patch)//10)-1
        return hidden[0,torch.as_tensor(pos,device=hidden.device)].float().cpu().numpy()

def full_features(records):
    started=time.monotonic();stages=[];vectors=[]
    names=['unixcoder-base','Qwen2.5-Coder-1.5B-Instruct','Qwen2.5-Coder-7B-Instruct']
    for n,name in enumerate(names):
        t=time.monotonic();tok,net=load_model(name,causal=n>0);loaded=time.monotonic();result=[]
        for r in records:
            if n==0:
                a=encoder_vector(r['buggy_context'],tok,net);b=encoder_vector(r['patched_context'],tok,net)
                result.append(np.concatenate([a,b,np.abs(b-a)]))
            else:result.append(decoder_vector(r,r['_replacement'],tok,net))
        if torch.cuda.is_available():torch.cuda.synchronize()
        stages.append(dict(model=name,load_seconds=loaded-t,extract_seconds=time.monotonic()-loaded,placement={k:str(v) for k,v in getattr(net,'hf_device_map',{}).items()}))
        vectors.append(np.stack(result));del net,tok;gc.collect()
        if torch.cuda.is_available():torch.cuda.empty_cache()
    return vectors[0],np.concatenate(vectors[1:],axis=-1),dict(seconds=time.monotonic()-started,models=stages)
