from common import *
import time,gc
from collections import defaultdict
verify_frozen();devices=sorted(inventory(),key=lambda r:r['index']);os.environ['CUDA_VISIBLE_DEVICES']=','.join(r['uuid'] for r in devices)
import numpy as np,torch
from transformers import AutoTokenizer,AutoModelForCausalLM
import torch.nn.functional as F
torch.set_num_threads(2);torch.set_num_interop_threads(2)
data=rows();groups=defaultdict(list)
for i,r in enumerate(data):groups[r['defect']].append(i)
inputs=[]
for r in data:
 p=BASE/'full-suite-combined/candidate-spool'/(r['id']+'.json');s=read(p)
 assert s['id']==r['id'] and s['defect']==r['defect']
 identity=hashlib.sha256(json.dumps([s['defect'],s['replacements']],ensure_ascii=True).encode()).hexdigest();assert identity==r['id']
 inputs.append(dict(id=r['id'],defect=r['defect'],context=r['buggy_context'],before='\n'.join(z['original'] for z in s['regions']),after='\n'.join(s['replacements'])))
save(ROOT/'feature-input-audit.json',dict(candidates=len(inputs),candidate_identity_verified=True,region_headers_removed_from_replacement_tokens=True,inputs_sha256=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),labels_used=False))
def atomic_npz(path,**kw):
 temp=path.with_suffix('.partial')
 with temp.open('wb') as f:np.savez_compressed(f,**kw)
 temp.replace(path)
class Runtime:
 def __init__(self,path):
  self.path=path;self.tok=AutoTokenizer.from_pretrained(path,local_files_only=True);self.net=None
  self.load_resilient(0)
 def load_resilient(self,offset):
  for attempt in range(3):
   failed=False
   try:self.load(offset+attempt)
   except torch.cuda.OutOfMemoryError:failed=True
   if not failed:break
   self.release()
  else:raise RuntimeError('Model loading OOM after bounded placement retries')
 def release(self):
  self.net=None;gc.collect();torch.cuda.empty_cache()
 def load(self,attempt):
  inv=inventory();best=max(inv,key=lambda r:r['free']);logical=next(i for i,r in enumerate(devices) if r['uuid']==best['uuid'])
  expected=4000 if '1.5B' in self.path.name else 15500
  options=dict(local_files_only=True,torch_dtype='auto',low_cpu_mem_usage=True,attn_implementation='sdpa')
  if best['free']>=expected+3500+attempt*1500:options['device_map']={'':logical}
  else:
   maximum={i:max(0,next(r['free'] for r in inv if r['uuid']==d['uuid'])-4500)*1024**2 for i,d in enumerate(devices)}
   maximum['cpu']=64*1024**3;options.update(device_map='auto',max_memory=maximum,offload_folder=str(ROOT/'offload'/self.path.name))
  start=time.monotonic();self.net=AutoModelForCausalLM.from_pretrained(self.path,**options).eval()
  save(ROOT/'logs'/(self.path.name+'-placement.json'),dict(pid=os.getpid(),inventory=inv,placement={k:str(v) for k,v in self.net.hf_device_map.items()},seconds=time.monotonic()-start,recovery=attempt,utc=utc()))
 def sync(self):
  for i in range(torch.cuda.device_count()):
   if torch.cuda.memory_allocated(i):torch.cuda.synchronize(i)
 def sequence(self,prefix,target):
  device=self.net.get_input_embeddings().weight.device
  ids=torch.tensor([prefix+target],device=device)
  with torch.inference_mode():h=self.net.base_model(input_ids=ids,use_cache=False).last_hidden_state
  return h
 def nll(self,h,start,tokens):
  total=0.;head_device=self.net.lm_head.weight.device
  with torch.inference_mode():
   for offset in range(0,len(tokens),64):
    target=tokens[offset:offset+64];v=h[0,start+offset-1:start+offset-1+len(target)].to(head_device)
    logits=self.net.lm_head(v).float();total+=float(F.cross_entropy(logits,torch.tensor(target,device=head_device),reduction='sum'))
  return total/len(tokens)
 def one(self,item,entropy):
  start=time.monotonic();before=self.tok.encode(item['before'],add_special_tokens=False);after=self.tok.encode(item['after'],add_special_tokens=False)
  if max(len(before),len(after))>=2000:return dict(valid=False,reason='target_exceeds_2048_context',feature=np.zeros((10,self.net.config.hidden_size),np.float32),seconds=time.monotonic()-start)
  bos=self.tok.eos_token_id if self.tok.eos_token_id is not None else self.tok.bos_token_id
  original=before or [bos];patched=after or [bos]
  prefix=self.tok.encode('Buggy code:\n'+item['context']+'\nReplacement:\n',add_special_tokens=False)
  prefix=prefix[-(2048-max(len(original),len(patched))):];assert prefix
  h=self.sequence(prefix,patched)
  positions=len(prefix)+np.maximum(1,np.arange(1,11)*len(after)//10)-1 if after else []
  feature=h[0,torch.as_tensor(positions,device=h.device)].float().cpu().numpy() if after else np.zeros((10,self.net.config.hidden_size),np.float32)
  self.sync();feature_seconds=time.monotonic()-start
  delta=None;old_nll=None;new_nll=None
  if entropy:
   new_nll=self.nll(h,len(prefix),patched);del h
   h=self.sequence(prefix,original);old_nll=self.nll(h,len(prefix),original);delta=old_nll-new_nll
  del h;self.sync()
  elapsed=time.monotonic()-start
  return dict(valid=True,feature=feature,seconds=elapsed,feature_seconds=feature_seconds,additional_entropy_seconds=elapsed-feature_seconds,entropy_delta=delta,original_nll=old_nll,patched_nll=new_nll,patch_tokens=len(after),original_tokens=len(before),prefix_tokens=len(prefix),distinct_positions=len(set(map(int,positions))),empty_patch=not bool(after))
merged={};valids={};entropy_rows=[]
for name,key in [('Qwen2.5-Coder-1.5B-Instruct','small'),('Qwen2.5-Coder-7B-Instruct','large'),('deepseek-coder-6.7b-instruct','deepseek')]:
 path=Path('/home/keyan/TYY/models')/name;folder=ROOT/'checkpoints'/name;folder.mkdir(exist_ok=True)
 pending=[(bug,ix) for bug,ix in groups.items() if not ((folder/(bug+'.npz')).exists() and (folder/(bug+'.json')).exists())]
 runtime=Runtime(path) if pending else None
 try:
  for bug,ix in pending:
   feats=[];timings=[];valid=[];meta=[]
   for i in ix:
    incidents=[]
    for attempt in range(3):
     failed=False
     try:r=runtime.one(inputs[i],key=='large')
     except torch.cuda.OutOfMemoryError:
      incidents.append(dict(utc=utc(),error='cuda_oom',attempt=attempt));failed=True
     if not failed:break
     runtime.release();runtime.load_resilient(attempt+1)
    else:raise RuntimeError('OOM persists for '+inputs[i]['id'])
    feats.append(r.pop('feature'));timings.append(r['seconds']);valid.append(r['valid']);meta.append(dict(id=inputs[i]['id'],**r,incidents=incidents))
   atomic_npz(folder/(bug+'.npz'),indices=np.asarray(ix),features=np.stack(feats),seconds=np.asarray(timings),valid=np.asarray(valid))
   save(folder/(bug+'.json'),meta);print(json.dumps(dict(model=name,defect=bug,candidates=len(ix),finished=True)),flush=True)
 finally:
  if runtime:runtime.release()
 first=np.load(next(folder.glob('*.npz')),allow_pickle=False);width=first['features'].shape[-1];first.close()
 values=np.empty((len(data),10,width),np.float32);valid=np.zeros(len(data),bool);seconds=np.zeros(len(data))
 for bug in groups:
  with np.load(folder/(bug+'.npz'),allow_pickle=False) as z:
   values[z['indices']]=z['features'];valid[z['indices']]=z['valid'];seconds[z['indices']]=z['seconds']
  if key=='large':entropy_rows.extend(read(folder/(bug+'.json')))
 merged[key]=values;valids[key]=valid
 save(ROOT/'features'/(key+'-timing.json'),dict(model=name,candidates=len(data),seconds=float(seconds.sum()),unsupported=int((~valid).sum()),scope='Fresh warm model extraction; model loading recorded separately; large-model time includes the separately identified entropy calculation.'))
 if key=='large':
  atomic_npz(ROOT/'features/instruct.npz',ids=np.asarray([r['id'] for r in data]),prefix=np.concatenate([merged['small'],values],axis=-1),widths=[merged['small'].shape[-1],width],valid=valids['small']&valid)
  save(ROOT/'features/entropy-qwen7-adapted.json',entropy_rows)
  del merged['small'];del merged['large']
 if key=='deepseek':atomic_npz(ROOT/'features/deepseek.npz',ids=np.asarray([r['id'] for r in data]),prefix=values,widths=[width],valid=valid)
np.save(ROOT/'features/common-training-support.npy',valids['small']&valids['large']&valids['deepseek'])
save(ROOT/'features/complete.json',dict(passed=True,utc=utc(),candidates=len(data),labels_used=False))
