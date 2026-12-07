"""Compare single-GPU BF16 inference to archived paired batches."""
import hashlib,json,pathlib,time
from types import SimpleNamespace
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from full_suite import generate_batch,read_rows,repair_prompt,json_file
from injection import attach
e=pathlib.Path('/home/keyan/TYY/thesis-experiments')
root=e/'rq5-full-injection'
out=e/'revised-experiments-20261207'
out.mkdir(exist_ok=True)
model_path=pathlib.Path('/home/keyan/TYY/models/Qwen2.5-Coder-7B-Instruct')
model=AutoModelForCausalLM.from_pretrained(model_path,local_files_only=True,dtype='auto',device_map={'':0}).eval()
tok=AutoTokenizer.from_pretrained(model_path,local_files_only=True)
roster={r['id']:r for r in read_rows(root/'baseline/roster.jsonl')}
comparisons=[]
for mode,defect in [('baseline','Math-79'),('baseline','Math-70'),('injected','Lang-11')]:
    if mode=='injected':
        attach(model,SimpleNamespace(adapter=root/'adapter.pt',model=model_path,revision='local'))
    arm=root/'baseline' if mode=='baseline' else root/'recovery/injected-cuda-5'
    batch=read_rows(arm/'draws'/defect/'000.jsonl')
    prompt=repair_prompt(roster[defect])
    assert hashlib.sha256(prompt.encode()).hexdigest()==batch[0]['prompt_sha256']
    inputs=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,return_tensors='pt',return_dict=True).to('cuda:0')
    torch.cuda.reset_peak_memory_stats()
    new=generate_batch(model,tok,inputs,len(batch),batch[0]['batch_seed'],512)
    record=dict(mode=mode,defect=defect,draws=len(batch),identical_outputs=sum(a['raw']==b['raw'] and a['generated_tokens']==b['generated_tokens'] for a,b in zip(batch,new)),
                max_logprob_difference=max(abs(a['gen_score']-b['gen_score']) for a,b in zip(batch,new)),
                old_seconds=batch[0]['generation_batch_seconds'],new_seconds=new[0]['generation_batch_seconds'],
                peak_allocated_bytes=torch.cuda.max_memory_allocated(),peak_reserved_bytes=torch.cuda.max_memory_reserved())
    comparisons.append(record)
    print(json.dumps(record),flush=True)
json_file(out/'gpu0-placement-check.json',dict(gpu=0,dtype='bfloat16',model=str(model_path),comparisons=comparisons,
    exact_canary_match=all(c['identical_outputs']==c['draws'] and c['max_logprob_difference']==0 for c in comparisons)))

