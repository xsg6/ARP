from common import *
import textwrap
def controls():
    fs=fullsuite()
    for name in ['roster','roster-logs','references','controls','work','jobs']:(NEW/name).mkdir(exist_ok=True,parents=True)
    summary=[]
    for item in read(ROOT/'new-cohort.json'):
        path=NEW/'roster'/(item['id']+'.json')
        if path.exists():item=read(path)
        else:
            try:item=fs.build_one(item,NEW,300)
            except Exception as e:
                item.update(status='build_error',error=repr(e));save(path,item)
        row=dict(id=item['id'],status=item['status'],eligible=False)
        if item['status']=='ready':
            for variant in ['b','f']:
                check=NEW/'controls'/(item['id']+'-'+variant+'.json')
                ans=read(check) if check.exists() else fs.validation_job(item,NEW,300,variant,1)
                if ans['status'] in fs.TRANSIENT and ans['attempt']==1:ans=fs.validation_job(item,NEW,300,variant,2)
                row[variant]=ans['status']
            row['eligible']=row['b']=='tests_failed' and row['f']=='passed'
        summary.append(row)
        save(NEW/'controls-progress.json',dict(utc=now(),finished=len(summary),eligible=sum(x['eligible'] for x in summary),records=summary))
    save(NEW/'controls-final.json',summary)
    assert any(x['eligible'] for x in summary),'No eligible controls'
def prompt(fs,item):
    p=fs.repair_prompt(item)
    if len(item['regions'])>1 or not item['regions'][0]['original']:
        p+='\nUse exactly these region keys, one JSON object, no explanation: '+json.dumps({r['id']:'<Java source>' for r in item['regions']})
    return p
def generate(name):
    from policy import load_decoder
    import torch
    fs=fullsuite();folder=NEW/name;tok,net=load_decoder(name)
    save(folder/'loaded.json',dict(utc=now(),device=str(net.get_input_embeddings().weight.device),model=name,placement={k:str(v) for k,v in getattr(net,'hf_device_map',{}).items()}))
    for row in read(NEW/'controls-final.json'):
        bug=row['id'];done=folder/'generation'/(bug+'.json')
        if done.exists():continue
        if not row['eligible']:save(done,dict(defect=bug,status='failed_controls',unique=0));continue
        item=read(NEW/'roster'/(bug+'.json'));p=prompt(fs,item)
        inputs=tok.apply_chat_template([{'role':'user','content':p}],add_generation_prompt=True,tokenize=True,return_tensors='pt',return_dict=True)
        size=inputs.input_ids.shape[1]
        if size>4096:
            save(done,dict(defect=bug,status='prompt_too_long',tokens=size,unique=0));continue
        inputs=inputs.to(net.get_input_embeddings().weight.device)
        draws=[]
        for index in range(0,20,2):
            checkpoint=folder/'draws'/bug/(str(index)+'.json')
            if not checkpoint.exists():
                seed=int(digest('budget-20261213:'+bug+':'+str(index))[:12],16)
                batch=fs.generate_batch(net,tok,inputs,2,seed,384)
                for offset,a in enumerate(batch):
                    replacements,tag=fs.parse_output(a['raw'],item)
                    a.update(draw=index+offset,replacements=replacements,parse=tag,seed=seed,prompt_sha256=digest(p))
                save(checkpoint,batch)
            draws+=read(checkpoint)
        cs=fs.defect_candidates(item,draws)
        for c in cs:save(folder/'spool'/(c['id']+'.json'),c)
        save(done,dict(defect=bug,status='generated',draws=len(draws),unique=len(cs),tokens=size,parse=collections.Counter(a['parse'] for a in draws),prompt=p,ids=[c['id'] for c in cs]))
        event('draws',model=name,defect=bug,unique=len(cs))
def convert(c):
    parts=[[],[],[],[]]
    for region,rep in zip(c['regions'],c['replacements'],strict=True):
        before=region['context'].splitlines(keepends=True);start=min(16,region['start']);stop=start+region['stop']-region['start']
        after=''.join(before[:start])+(rep+'\n' if rep else '')+''.join(before[stop:])
        prefix=F"// region {region['id']}: {region['file']}\n" if len(c['regions'])>1 else ''
        for dst,s in zip(parts,[region['original'],rep,region['context'],after]):dst.append(prefix+s)
    a,b,x,y=['\n'.join(p) for p in parts]
    return dict(id=c['id'],defect=c['defect'],original=a,patch=b or '/* deleted region */',gen_score=c['gen_score'],window=change(x,y))
def validate(name):
    fs=fullsuite();folder=NEW/name
    for n in ['jobs','work']:(folder/n).mkdir(exist_ok=True,parents=True)
    out=[];duplicates=[];semfit={semantic_id(r) for r in lines(ROOT/'semantic.jsonl') if r['part']=='fit'}
    for bug in read(NEW/'controls-final.json'):
        k=bug['id'];gen=read(folder/'generation'/(k+'.json'))
        for cid in gen.get('ids',[]):
            c=read(folder/'spool'/(cid+'.json'));r=convert(c);chk=folder/'jobs'/(cid+'.json')
            if semantic_id(r) in semfit:duplicates.append(cid)
            v=read(chk) if chk.exists() else fs.validation_job(c,folder,180,None,1)
            if v['status'] in ['checkout_failed','test_harness_error'] and v['attempt']==1:v=fs.validation_job(c,folder,180,None,2)
            reference=read(NEW/'references'/(k+'.json'))['replacements']
            match=[textwrap.dedent(x).strip('\r\n') for x in c['replacements']]==[textwrap.dedent(x).strip('\r\n') for x in reference]
            known=1 if match and v['status']=='passed' else 0 if v['status'] in ['compile_failed','tests_failed'] else None
            r.update(status=v['status'],correct=known,seconds=v['seconds'],label_basis='passing_reference_match' if known==1 else 'failed_validation' if known==0 else 'unresolved',fit_window_collision=cid in duplicates)
            out.append(r)
        save(folder/'validation-progress.json',dict(utc=now(),last_defect=k,rows=len(out),known_correct=sum(x['correct']==1 for x in out)))
    jsonl(folder/'pool.jsonl',out)
    save(folder/'coverage.json',dict(utc=now(),cohort=78,candidates=len(out),defects_with_candidates=len(groups(out)),statuses=collections.Counter(x['status'] for x in out),known_correct=sum(x['correct']==1 for x in out),unresolved=sum(x['correct'] is None for x in out),fit_window_collisions=duplicates))
if __name__=='__main__':
    if sys.argv[1]=='controls':controls()
    elif sys.argv[1]=='generate':generate(GEN[int(sys.argv[2])])
    else:validate(GEN[int(sys.argv[2])])
