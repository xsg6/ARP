"""Check revised residual injection on grouped development examples and frozen generation prompts."""
import argparse,json,hashlib,copy,time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from injection import make_adapter,install
from full_suite import generate_batch,parse_output,read_rows,repair_prompt,save_rows
from probe_injection_dev_generation import select_cases

def sha(path):
    return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()

def residual(adapter,h,z,strength):
    if strength==0:return h
    value=h.to(z.dtype)
    gate=adapter.gate(torch.cat((value,z.expand_as(value)),dim=-1)).sigmoid()
    return (value+strength*gate*z).to(h.dtype)

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    rows=read_rows(args.manifest)
    known=[r for r in rows if r['correct']==1 and r['split'] in ('train','cal')]
    train=[r for r in known if r['split']=='train'];cal=[r for r in known if r['split']=='cal']
    cache=np.load(args.cache,allow_pickle=False)
    byid={v:i for i,v in enumerate(cache['ids'])}
    train_groups={}
    for row in train:
        train_groups.setdefault((row['project'],row['bug']),[]).append(row)
    features=torch.tensor(np.stack([cache['diff'][[byid[r['id']] for r in group]].mean(0)
                                   for group in train_groups.values()]),device='cuda',dtype=torch.float32)
    old=torch.load(args.old_adapter,map_location='cuda',weights_only=True)
    tok=AutoTokenizer.from_pretrained(args.model,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(args.model,local_files_only=True,dtype='auto',device_map={'':0}).eval()
    model.requires_grad_(False)
    prepared={}
    for row in known:
        path=args.output/(row['id']+'.pt')
        if path.exists():prepared[row['id']]=torch.load(path,map_location='cpu',weights_only=True);continue
        prefix=tok.apply_chat_template([{'role':'user','content':row['prompt']}],tokenize=True,add_generation_prompt=True,return_dict=True)['input_ids']
        target=tok.encode(row['generation_target'],add_special_tokens=False)+[tok.eos_token_id]
        with torch.inference_mode():
            hidden=model.base_model(input_ids=torch.tensor([prefix+target],device='cuda'),use_cache=False).last_hidden_state[0,len(prefix)-1:-1].cpu()
        prepared[row['id']]=dict(hidden=hidden,targets=torch.tensor(target),split=row['split'],project=row['project'],bug=row['bug'])
        torch.save(prepared[row['id']],path)
    head=model.get_output_embeddings()
    def loss_row(adapter,z,row,strength):
        data=prepared[row['id']];hidden=data['hidden'].to('cuda');labels=data['targets'].to('cuda')
        value=residual(adapter,hidden,z,strength)
        logits=head(value).float()
        return torch.nn.functional.cross_entropy(logits,labels)
    def evaluate(adapter,strength):
        perdef={}
        with torch.no_grad():
            z=adapter.prototype(features)
            for row in cal:
                key=(row['project'],row['bug'])
                perdef.setdefault(key,[]).append(float(loss_row(adapter,z,row,strength)))
        return float(np.mean([np.mean(v) for v in perdef.values()]))
    counts={}
    for row in train:counts[row['project'],row['bug']]=counts.get((row['project'],row['bug']),0)+1
    trials=[];best=None;best_state=None
    for rate in (1e-5,1e-4,3e-4):
        torch.manual_seed(11)
        adapter=make_adapter(features.shape[1],model.config.hidden_size,128).to('cuda')
        torch.nn.init.zeros_(adapter.project.weight)
        assert torch.equal(residual(adapter,prepared[train[0]['id']]['hidden'].to('cuda'),adapter.prototype(features),0),
                           prepared[train[0]['id']]['hidden'].to('cuda'))
        optimizer=torch.optim.AdamW(adapter.parameters(),lr=rate,weight_decay=1e-4)
        rng=np.random.default_rng(57)
        for epoch in range(1,11):
            adapter.train()
            groups=list(train_groups.values())
            for i in rng.permutation(len(groups)):
                group=groups[i];optimizer.zero_grad()
                # Accumulate the same defect-mean gradient without retaining all candidate logits.
                for row in group:
                    z=adapter.prototype(features)
                    (loss_row(adapter,z,row,.05)/len(group)).backward()
                torch.nn.utils.clip_grad_norm_(adapter.parameters(),1);optimizer.step()
            if epoch not in (1,3,10):continue
            adapter.eval()
            for strength in (0.,.01,.05,.1):
                score=evaluate(adapter,strength)
                record=dict(lr=rate,epoch=epoch,strength=strength,calibration_defect_mean_nll=score)
                trials.append(record)
                key=(score,strength,epoch,rate)
                if best is None or key<best:
                    best=key
                    best_state=dict(state={k:v.detach().cpu().clone() for k,v in adapter.state_dict().items()},
                        z=adapter.prototype(features).detach().cpu(),dims=(features.shape[1],model.config.hidden_size,128),
                        model=str(args.model),revision='local',strength=strength,selection=record)
            print('Residual checkpoint',rate,epoch,'best',best,flush=True)
    torch.save(best_state,args.output/'selected-residual.pt')
    (args.output/'selection.json').write_text(json.dumps(dict(trials=trials,selected=best_state['selection'],
        train_candidates=len(train),train_defects=len(counts),calibration_candidates=len(cal),
        manifest_sha256=sha(args.manifest),cache_sha256=sha(args.cache),identity_zero_strength_exact=True),indent=2)+'\n')
    old_adapter=make_adapter(*old['dims']).to('cuda').eval();old_adapter.load_state_dict(old['state'])
    new_adapter=make_adapter(*best_state['dims']).to('cuda').eval();new_adapter.load_state_dict(best_state['state'])
    new_z=best_state['z'].to('cuda')
    cases=select_cases(args.roster,args.manifest,tok,2,1536)
    draws=[]
    for item,prompt,ids,format_name in cases:
        seed=int(hashlib.sha256(f"57:{item['id']}".encode()).hexdigest()[:12],16)
        inputs=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,
            return_dict=True,return_tensors='pt').to('cuda')
        for arm in ('base','normalization_only','original_injection','residual_injection'):
            hook=None
            if arm=='normalization_only':hook=install(model,old_adapter,torch.zeros_like(old['z']))
            if arm=='original_injection':hook=install(model,old_adapter,old['z'])
            if arm=='residual_injection':
                def intervention(module,values):
                    return (residual(new_adapter,values[0],new_z,best_state['strength']),*values[1:])
                hook=model.get_output_embeddings().register_forward_pre_hook(intervention)
            try:batch=generate_batch(model,tok,inputs,5,seed,512)
            finally:
                if hook is not None:hook.remove()
            for i,row in enumerate(batch):
                replacements,status=parse_output(row['raw'],item)
                row.update(defect=item['id'],split='cal',arm=arm,draw=i,seed=seed,format=format_name,
                    replacements=replacements,parse_status=status)
            save_rows(args.output/(item['id']+'-'+arm+'.jsonl'),batch);draws.extend(batch)
            print(item['id'],arm,[r['parse_status'] for r in batch],flush=True)
    (args.output/'complete.json').write_text(json.dumps(dict(draws=len(draws),max_tokens=512,draws_per_arm_defect=5,dtype='bfloat16',
        sampling=dict(temperature=.8,top_p=.95),scope='Development diagnostic only',model_manifest_sha256=sha(args.model/'download-manifest.json'),
        selected=best_state['selection']))+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('manifest','cache','roster','model','old_adapter','output'):p.add_argument(key,type=Path)
    run(p.parse_args())

