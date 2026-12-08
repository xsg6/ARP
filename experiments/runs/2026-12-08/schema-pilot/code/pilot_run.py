"""Serialized fresh GPU generation paired with bounded, isolated real validation."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, gc, importlib.metadata, json, os, queue, subprocess, sys, threading, time, traceback
from pilot_common import *
from pilot_validation import validate,INFRA

def gpu_inventory():
    text=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,memory.free,memory.total','--format=csv,noheader,nounits'],text=True)
    result=[]
    for line in text.splitlines():
        index,uuid,name,free,total=[s.strip() for s in line.split(',')]
        result.append(dict(index=int(index),uuid=uuid,name=name,free_mib=int(free),total_mib=int(total)))
    return result

def verify_model(model):
    manifest=read(model/'download-manifest.json');checks=[]
    verified=ROOT/'model-integrity.json'
    if verified.exists():
        import datetime
        prior=read(verified);verified_time=datetime.datetime.fromisoformat(prior['utc']).timestamp()
        expected={(n,s,h) for n,s,h in manifest['files']}
        actual={(r['name'],r['bytes'],r['sha256']) for r in prior['files']}
        unchanged=all((model/n).stat().st_size==size and (model/n).stat().st_mtime<=verified_time for n,size,h in manifest['files'])
        if prior.get('passed') and expected==actual and unchanged:
            save(ROOT/'model-integrity-reuse.json',dict(passed=True,full_verification_utc=prior['utc'],checked_utc=utc(),
                same_manifest_hashes=True,file_sizes_unchanged=True,no_file_mtime_after_full_verification=True))
            return
    for name,size,expected in manifest['files']:
        p=model/name
        checks.append(dict(name=name,bytes=p.stat().st_size,sha256=sha(p),expected_sha256=expected))
        assert checks[-1]['sha256']==expected and p.stat().st_size==size,name
    save(ROOT/'model-integrity.json',dict(passed=True,model=str(model),files=checks,utc=utc()))

class Generator:
    def __init__(self,protocol,phase='main'):
        self.protocol=protocol;self.phase=phase;self.path=Path(protocol['model']);self.model=None
        inventory=gpu_inventory();self.visible=[r['uuid'] for r in sorted(inventory,key=lambda r:r['index'])]
        os.environ['CUDA_VISIBLE_DEVICES']=','.join(self.visible)
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        self.torch=torch;self.loader=AutoModelForCausalLM
        torch.set_num_threads(2)
        try:torch.set_num_interop_threads(2)
        except RuntimeError:pass
        verify_model(self.path)
        self.tokenizer=AutoTokenizer.from_pretrained(self.path,local_files_only=True)
        self.load(0)

    def release(self):
        owned_devices=list(getattr(self,'devices',[]))
        self.model=None;gc.collect()
        for device in owned_devices:
            with self.torch.cuda.device(device):self.torch.cuda.empty_cache()

    def load(self,recovery):
        inventory=gpu_inventory();reserve=3072 if recovery==0 else 5120
        suitable=[r for r in inventory if r['free_mib']>=18000+max(0,reserve-3072)]
        start=time.monotonic()
        if suitable and recovery<2:
            chosen=max(suitable,key=lambda r:r['free_mib']);logical=self.visible.index(chosen['uuid'])
            placement={'':logical};maximum=None;physical=[chosen['index']]
        else:
            maximum={self.visible.index(r['uuid']):max(0,r['free_mib']-reserve)*1024**2 for r in inventory if r['free_mib']>reserve+1024}
            maximum['cpu']=64*1024**3
            placement='auto';physical=[r['index'] for r in inventory if self.visible.index(r['uuid']) in maximum]
        options=dict(local_files_only=True,torch_dtype='auto',device_map=placement,low_cpu_mem_usage=True,attn_implementation='sdpa')
        if maximum is not None:options.update(max_memory=maximum,offload_folder=str(ROOT/'offload'))
        self.model=self.loader.from_pretrained(self.path,**options).eval()
        self.model.generation_config.pad_token_id=self.tokenizer.eos_token_id
        self.devices=sorted({str(p.device) for p in self.model.parameters() if p.device.type=='cuda'})
        self.sync()
        ready=dict(phase=self.phase,utc=utc(),pid=os.getpid(),recovery=recovery,load_seconds=time.monotonic()-start,
            inventory=inventory,visible_gpu_uuids=self.visible,physical_gpus_candidate_placement=physical,
            hf_device_map={k:str(v) for k,v in self.model.hf_device_map.items()},model_dtype=str(self.model.dtype),
            allocated_bytes={d:self.torch.cuda.memory_allocated(d) for d in self.devices},reserve_mib=reserve)
        append(ROOT/'model-load-events.jsonl',ready);save(ROOT/('generator-'+self.phase+'-ready.json'),ready)

    def sync(self):
        for device in getattr(self,'devices',[]):self.torch.cuda.synchronize(device)

    def once(self,prompt,seed,limit):
        torch=self.torch;start=time.monotonic()
        inputs=self.tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,
            return_tensors='pt',return_dict=True)
        count=inputs.input_ids.shape[1]
        if count>self.protocol['generation']['max_prompt_tokens']:
            return dict(ok=False,error='prompt_overflow',raw='',input_tokens=count,generated_tokens=0,generated_token_ids=[],seconds=time.monotonic()-start)
        device=self.model.get_input_embeddings().weight.device
        inputs=inputs.to(device);torch.manual_seed(seed)
        for d in self.devices:torch.cuda.reset_peak_memory_stats(d)
        with torch.inference_mode():
            output=self.model.generate(**inputs,do_sample=True,temperature=.8,top_p=.95,top_k=0,max_new_tokens=limit,
                pad_token_id=self.tokenizer.eos_token_id,num_return_sequences=1,output_logits=True,return_dict_in_generate=True)
            tokens=output.sequences[:,count:];token_ids=tokens[0].tolist()
            eos=self.model.generation_config.eos_token_id;eos_ids={eos} if isinstance(eos,int) else set(eos or [self.tokenizer.eos_token_id])
            length=next((i+1 for i,t in enumerate(token_ids) if t in eos_ids),len(token_ids))
            likelihoods=[float(logits[0].float().log_softmax(-1)[token_ids[i]].item()) for i,logits in enumerate(output.logits[:length])]
        self.sync()
        result=dict(ok=True,raw=self.tokenizer.decode(token_ids[:length],skip_special_tokens=True),input_tokens=count,
            generated_tokens=length,generated_token_ids=token_ids[:length],stopped_on_eos=token_ids[length-1] in eos_ids,
            gen_score=sum(likelihoods)/length,seconds=time.monotonic()-start,
            peak_allocated_bytes={d:torch.cuda.max_memory_allocated(d) for d in self.devices},
            peak_reserved_bytes={d:torch.cuda.max_memory_reserved(d) for d in self.devices})
        del output,tokens,inputs
        return result

    def generate(self,key,prompt,seed,limit=512):
        folder=ROOT/'generations';folder.mkdir(exist_ok=True);path=folder/(key+'.json')
        request_identity=dict(prompt_sha256=digest(prompt),seed=seed,limit=limit)
        if path.exists():
            prior=read(path);assert prior['request']==request_identity
            return prior
        (ROOT/'prompts'/(key+'.txt')).write_text(prompt)
        started=time.monotonic();attempts=[]
        for attempt in range(3):
            begin=time.monotonic()
            append(ROOT/'generation-events.jsonl',dict(event='start',key=key,attempt=attempt,utc=utc(),request=request_identity))
            error=None
            try:result=self.once(prompt,seed,limit)
            except self.torch.OutOfMemoryError:
                error='cuda_out_of_memory'
            except Exception:
                error=traceback.format_exc()
            elapsed=time.monotonic()-begin
            attempts.append(dict(attempt=attempt,seconds=elapsed,error=error))
            if error is None:break
            append(ROOT/'generation-events.jsonl',dict(event='error',key=key,attempt=attempt,error=error,seconds=elapsed,utc=utc()))
            if error!='cuda_out_of_memory' or attempt==2:
                result=dict(ok=False,error=error,raw='',generated_tokens=0,input_tokens=0);break
            # Leave the exception scope before releasing tensors and re-inventorying shared devices.
            self.release();self.load(attempt+1)
        result.update(key=key,request=request_identity,attempts=attempts,total_seconds=time.monotonic()-started,utc=utc(),
            model_placement={k:str(v) for k,v in self.model.hf_device_map.items()})
        save(path,result)
        append(ROOT/'generation-events.jsonl',dict(event='end',key=key,ok=result['ok'],seconds=result['total_seconds'],utc=utc()))
        return result

class Broker:
    def __init__(self):self.queue=queue.Queue()
    def request(self,key,prompt,seed):
        task=dict(key=key,prompt=prompt,seed=seed,queued=time.monotonic(),ready=threading.Event())
        self.queue.put(task);task['ready'].wait()
        if 'exception' in task:raise RuntimeError(task['exception'])
        return task['result'],task['queue_seconds']

def run_chain(item,arm,seed,broker,submitted):
    name=f'{item["id"]}-{arm}-s{seed}';chain_path=ROOT/'chains'/(name+'.json')
    if chain_path.exists():return read(chain_path)
    protocol=read(ROOT/'protocol.json');start=time.monotonic();previous=None;cache={};rows=[]
    used_validation=0.;used_output=0;used_input=0
    for draw in range(protocol['draws_per_chain']):
        key=name+f'-d{draw}';path=ROOT/'draws'/(key+'.json')
        if path.exists():
            row=read(path)
        else:
            prompt,provenance=build_prompt(item,arm,previous)
            response,wait=broker.request(key,prompt,draw_seed(item['id'],seed,draw))
            if not response['ok']:raise RuntimeError('Generation failure preserved at '+str(ROOT/'generations'/(key+'.json')))
            parse_start=time.monotonic();replacements,parse_status=full_suite.parse_output(response['raw'],item)
            row=dict(key=key,defect=item['id'],arm=arm,replicate_seed=seed,draw=draw,draw_seed=draw_seed(item['id'],seed,draw),
                raw=response['raw'],input_tokens=response['input_tokens'],generated_tokens=response['generated_tokens'],
                stopped_on_eos=response['stopped_on_eos'],gen_score=response['gen_score'],
                generation_seconds=response['total_seconds'],gpu_queue_seconds=wait,prompt_sha256=digest(prompt),feedback=provenance,
                parse_status=parse_status,parse_seconds=time.monotonic()-parse_start,replacements=replacements,
                candidate_id=None,validation_status=None,validation_seconds=0.,cleanup_seconds=0.,duplicate=False,diagnostic=parse_status)
            if replacements is not None:
                identity=candidate_id(item,replacements);row['candidate_id']=identity
                if identity in cache:
                    old=cache[identity];row.update(duplicate=True,validation_status=old['validation_status'],diagnostic=old['diagnostic'],
                        validation_cache_source=old['key'],validation_log_source=old['validation_log_source'])
                else:
                    remaining=protocol['validation']['total_validation_budget_per_chain_seconds']-used_validation
                    if remaining<=.1:row['validation_status']='validation_budget_exhausted';row['diagnostic']=''
                    else:
                        result=validate(item,key,min(protocol['validation']['per_candidate_deadline_seconds'],remaining),replacements=replacements)
                        row.update(validation=result,validation_status=result['status'],validation_seconds=result['validation_seconds'],
                            cleanup_seconds=result['cleanup_seconds'],validation_log_source=result['logs'],diagnostic=extract_diagnostic(result['status'],result['logs']))
                        if result['status'] in INFRA:raise RuntimeError('Validation infrastructure failure retained at '+result['logs'])
            if replacements is None:
                row['diagnostic']=interface_fix.parse_diagnostic(row['raw'],item,row['parse_status'])
            save(path,row)
            print(json.dumps(dict(draw=key,parse=row['parse_status'],status=row['validation_status'],duplicate=row['duplicate'],tokens=row['generated_tokens'])),flush=True)
        used_validation+=row['validation_seconds'];used_output+=row['generated_tokens'];used_input+=row['input_tokens']
        if row['candidate_id'] and row['validation_status'] in ('compile_failed','tests_failed','passed'):cache.setdefault(row['candidate_id'],row)
        assert used_output<=protocol['generation']['max_generated_tokens_per_chain']
        assert used_input<=protocol['generation']['max_prompt_tokens_per_chain']
        previous=row;rows.append(row)
    result=dict(key=name,defect=item['id'],arm=arm,replicate_seed=seed,draws=len(rows),started_monotonic=start,finished_monotonic=time.monotonic(),
        chain_admission_wait_seconds=start-submitted,current_run_wall_seconds=time.monotonic()-start,generation_seconds=sum(r['generation_seconds'] for r in rows),
        gpu_queue_seconds=sum(r['gpu_queue_seconds'] for r in rows),validation_seconds=used_validation,cleanup_seconds=sum(r['cleanup_seconds'] for r in rows),
        generated_tokens=used_output,input_tokens=used_input,finished_utc=utc())
    save(chain_path,result);return result

def frozen_check():
    frozen=read(ROOT/'frozen-files.json')
    assert all(sha(ROOT/name)==expected for name,expected in frozen['files'].items()),'Frozen source or protocol changed'
    return frozen

def main():
    import fcntl
    lock=(ROOT/'main.lock').open('a');fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    protocol=read(ROOT/'protocol.json');frozen_check()
    assert read(ROOT/'controls-summary.json')['passed'] and read(ROOT/'deadline-probe.json')['passed']
    assert read(ROOT/'model-probe.json')['passed']
    generator=Generator(protocol);broker=Broker();items=read(ROOT/'inputs.json')
    tasks=[(item,arm,seed) for item in items for arm in ARMS for seed in SEEDS]
    tasks.sort(key=lambda t:digest('generation-chain-order-v1:'+t[0]['id']+':'+t[1]+':'+str(t[2])))
    save(ROOT/'chain-order.json',[dict(defect=i['id'],arm=a,seed=s) for i,a,s in tasks])
    failures=[]
    try:
        with ThreadPoolExecutor(max_workers=protocol['validation']['workers']) as pool:
            futures=[pool.submit(run_chain,item,arm,seed,broker,time.monotonic()) for item,arm,seed in tasks]
            while not all(f.done() for f in futures):
                try:task=broker.queue.get(timeout=.1)
                except queue.Empty:continue
                task['queue_seconds']=time.monotonic()-task['queued']
                try:task['result']=generator.generate(task['key'],task['prompt'],task['seed'])
                except Exception:task['exception']=traceback.format_exc()
                finally:task['ready'].set()
            for future in futures:
                try:future.result()
                except Exception:failures.append(traceback.format_exc())
        save(ROOT/'main-errors.json',failures)
        assert not failures,'One or more chains failed; preserve completed draws and investigate before resuming'
        frozen_check()
        assert len(list((ROOT/'draws').glob('*.json')))==protocol['maximum_draws']
        assert len(list((ROOT/'chains').glob('*.json')))==protocol['expected_chains']
        save(ROOT/'complete.json',dict(chains=protocol['expected_chains'],draws=protocol['maximum_draws'],utc=utc(),sources_unchanged=True))
    finally:
        generator.release();save(ROOT/'generator-released.json',dict(utc=utc(),owned_model_released=True,pid=os.getpid()))

def probe():
    protocol=read(ROOT/'protocol.json');generator=Generator(protocol,'probe')
    try:
        short='Return exactly one fenced Java block containing a method that returns its integer argument.'
        long='Review the following read-only Java comments.\n'+('// context marker example\n'*2500)+'\nReturn only the Java expression 1 + 1.'
        a=generator.generate('probe-short',short,17,32);b=generator.generate('probe-long',long,17,16)
        result=dict(passed=a['ok'] and b['ok'],short_input_tokens=a['input_tokens'],long_input_tokens=b['input_tokens'],
            generated_tokens=[a['generated_tokens'],b['generated_tokens']],long_peak_allocated_bytes=b.get('peak_allocated_bytes'),
            scope='Synthetic prompts only, no selected defect generated before preregistration')
        save(ROOT/'model-probe.json',result);assert result['passed'];print(json.dumps(result),flush=True)
    finally:generator.release()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--model-probe',action='store_true');a=p.parse_args()
    if a.model_probe:probe()
    else:main()
