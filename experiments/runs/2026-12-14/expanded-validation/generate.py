from formats import *
def contiguous(model,memory):
    # Pack whole decoder layers onto free VRAM before considering CPU offload.
    from accelerate import init_empty_weights
    from transformers import AutoConfig,AutoModelForCausalLM
    cfg=AutoConfig.from_pretrained(model,local_files_only=True)
    with init_empty_weights():probe=AutoModelForCausalLM.from_config(cfg)
    layers=[('model.embed_tokens',probe.model.embed_tokens)]
    layers.extend(('model.layers.'+str(i),l) for i,l in enumerate(probe.model.layers))
    layers.extend([('model.norm',probe.model.norm),('lm_head',probe.lm_head)])
    dev=0;left=memory.copy();plan={}
    for key,layer in layers:
        size=sum(p.numel() for p in layer.parameters())*2
        while dev in left and left[dev]<size:dev+=1
        if dev not in left:return 'auto'
        plan[key]=dev;left[dev]-=size
    if hasattr(probe.model,'rotary_emb'):plan['model.rotary_emb']=0
    return plan
def decoder(name):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    model=HOME/'models'/name
    tok=AutoTokenizer.from_pretrained(model,local_files_only=True)
    if torch.cuda.is_available():
        reserves=int(os.getenv('RESERVE_MIB','3000'))*1024**2
        memory={i:max(0,torch.cuda.mem_get_info(i)[0]-reserves) for i in range(torch.cuda.device_count())}
        opts=dict(device_map=contiguous(model,memory),max_memory=dict(memory,cpu=56*1024**3),dtype=torch.bfloat16)
    else:opts=dict(device_map={'':'cpu'},dtype=torch.float32)
    net=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,low_cpu_mem_usage=True,**opts).eval()
    net.generation_config.repetition_penalty=1.0
    log('loaded',model=name,placement=collections.Counter(map(str,net.hf_device_map.values())),hardware=device_summary())
    return tok,net
def encoding(tok,item):
    import torch
    source=prompt(view(item));hdr=prefix(item)
    ids=tok.apply_chat_template([dict(role='user',content=source)],tokenize=True,add_generation_prompt=True)
    ids+=tok.encode(hdr,add_special_tokens=False)
    return torch.tensor([ids],dtype=torch.long),source,hdr
def draw_one(item,folder,name,handle,count):
    import torch
    tok,net=handle
    ids,message,hdr=encoding(tok,item)
    b=item['id'];size=ids.shape[1]
    if size>4096:return dict(defect=b,status='prompt_too_long',tokens=size,unique=0,ids=[],draws=0)
    ids=ids.to(net.get_input_embeddings().weight.device)
    from transformers import BatchEncoding
    inp=BatchEncoding(dict(input_ids=ids,attention_mask=torch.ones_like(ids)))
    draws=[];batch=int(os.environ.get('DRAW_BATCH','2'))
    if size>2304:batch=min(batch,2)
    # Use fixed two-draw checkpoints; OOM retry may split them into singletons.
    for start in range(0,count,2):
        p=folder/'draws'/b/(str(start)+'.json')
        if not p.exists():
            block=[]
            for offset in range(start,min(start+2,count),batch):
                seed=int(digest('expand14:'+name+':'+b+':'+str(offset))[:13],16)
                n=min(batch,count-offset,start+2-offset)
                result=fs.generate_batch(net,tok,inp,n,seed,384)
                for j,a in enumerate(result):
                    raw=hdr+a['raw'];v,why=parse(raw,item)
                    a.update(draw=offset+j,parse=why,replacements=v,seed=seed,microbatch=n,assistant_prefix=hdr,raw_sha256=digest(raw))
                    block.append(a)
            save(p,block)
        draws.extend(read(p))
    assert [r['draw'] for r in draws]==list(range(count))
    candidates=fs.defect_candidates(item,draws)
    for c in candidates:save(folder/'spool'/(c['id']+'.json'),c)
    return dict(defect=b,status='generated',draws=count,unique=len(candidates),ids=[c['id'] for c in candidates],
        tokens=size,prompt=message,prompt_sha256=digest(message),prefix=hdr,counts=collections.Counter(d['parse'] for d in draws),eos=sum(d['stopped_on_eos'] for d in draws))
def main(name,block):
    trial=block=='canary'
    if not trial:verify()
    rows=subjects()
    if trial:
        ready=[r for r in rows if r['phase']=='development' and read(X/'admission'/(r['id']+'.json'))['eligible']]
        rows=[next(r for r in ready if one(read(NEW/'roster'/(r['id']+'.json')))==kind) for kind in [True,False]]
    else:
        byid={r['id']:r for r in rows}
        rows=[byid[k] for k in read(X/'blocks.json')[int(block)]]
    folder=X/'canary'/name if trial else data(name)
    dirs(folder,'spool','draws','generation')
    handle=None
    for row in rows:
        b=row['id'];p=folder/'generation'/(b+'.json')
        if p.exists():continue
        info=read(X/'admission'/(b+'.json'))
        if not info['eligible']:r=dict(defect=b,status='ineligible',draws=0,unique=0,ids=[])
        else:
            if handle is None:handle=decoder(name)
            item=read(reference_root(row)/'roster'/(b+'.json'))
            r=draw_one(item,folder,name,handle,4 if trial else 50)
        r.update(phase=row['phase'],model=name,utc=now())
        save(p,r)
        log('generation',tag=name,block=block,defect=b,draws=r['draws'],unique=r['unique'],counts=r.get('counts',{}))
    if trial:
        assert sum(read(folder/'generation'/(r['id']+'.json'))['unique'] for r in rows)>0
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
