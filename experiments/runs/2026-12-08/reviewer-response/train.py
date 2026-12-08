from common import *
import collections,copy,gc
verify()
placement=choose_gpu(6500)
import numpy as np,torch
from model import Network
from metrics import evaluate,retention
from scipy.special import expit
torch.set_num_threads(2);torch.set_num_interop_threads(2)

data=rows();spec=read(ROOT/'protocol.json');splits=read(ROOT/'splits.json');variants=read(ROOT/'variants.json')
labels=np.array([-1 if r['correct'] is None else r['correct'] for r in data])
with np.load(BASE/'redesign-20261207/features-batched.npz') as z:
    assert z['ids'].tolist()==[r['id'] for r in data];xx=z['diff']
with np.load(PRIOR/'features/instruct.npz') as z:
    assert z['ids'].tolist()==[r['id'] for r in data];hh=z['prefix'];widths=z['widths'].tolist();supported=z['valid']
device=placement['device']
save(ROOT/'training-runtime.json',dict(placement=placement,pid=os.getpid(),utc=utc()))
x=torch.as_tensor(xx,device=device);h=torch.as_tensor(hh,device=device);del xx,hh
options=spec['training']

def infer(net,indices,batch=64):
    net.eval();parts=[]
    with torch.inference_mode():
        for start in range(0,len(indices),batch):
            ii=indices[start:start+batch];parts.append(net(x[ii],h[ii]).cpu().numpy())
    return np.concatenate(parts)

def fit_variant(v,seed):
    folder=ROOT/'heads'/v['name'];folder.mkdir(exist_ok=True)
    target=folder/(str(seed)+'.npz');meta=folder/(str(seed)+'.json')
    if target.exists() and meta.exists():return
    split=splits[v['split']];fitbugs=set(split['fit_defects']);valbugs=set(split['validation_defects'])
    fit=[i for i,r in enumerate(data) if r['defect'] in fitbugs and labels[i]>=0 and supported[i] and (v['domain']=='full' or r['status']=='passed')]
    val=[i for i,r in enumerate(data) if r['defect'] in valbugs]
    assert {labels[i] for i in fit}=={0,1}
    positives=collections.defaultdict(list);negatives=collections.defaultdict(lambda:collections.defaultdict(list));bybug=collections.defaultdict(lambda:{0:[],1:[]})
    for i in fit:
        r=data[i];bybug[r['defect']][labels[i]].append(i)
        if labels[i]==1:positives[r['defect']].append(i)
        else:negatives[r['status']][r['defect']].append(i)
    pairbugs=sorted(b for b,c in bybug.items() if c[0] and c[1])
    rng=np.random.default_rng(seed);torch.manual_seed(seed)
    net=Network(v['source'],v['pooling'],v['k'],widths=widths).to(device)
    opt=torch.optim.AdamW(net.parameters(),lr=options['lr'],weight_decay=options['weight_decay'])
    positivebugs=sorted(positives);strata=sorted(negatives)
    def sample(n):
        pos=[int(rng.choice(positives[rng.choice(positivebugs)])) for _ in range(n//2)]
        neg=[]
        for _ in range(n//2):
            group=negatives[rng.choice(strata)];neg.append(int(rng.choice(group[rng.choice(sorted(group))])))
        return np.asarray(pos+neg)
    history=[];best=-1.;state=None;stale=0;started=time.monotonic()
    # Microbatch accumulation preserves the sampled batch and optimizer-step budget under OOM.
    micro=64;incidents=[]
    for step in range(1,options['max_updates']+1):
        indices=sample(options['batch_size'])
        pairs=np.asarray([[rng.choice(bybug[b][1]),rng.choice(bybug[b][0])] for b in rng.choice(pairbugs,32)]).reshape(-1,2) if pairbugs else np.empty((0,2),int)
        while True:
            failed=False
            try:
                net.train();opt.zero_grad()
                for offset in range(0,len(indices),micro):
                    ii=indices[offset:offset+micro];logits=net(x[ii],h[ii])
                    loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,torch.tensor(labels[ii],dtype=torch.float32,device=device),reduction='sum')/len(indices)
                    loss.backward()
                if v['ranking'] and len(pairs):
                    for offset in range(0,len(pairs),max(1,micro//2)):
                        pp=pairs[offset:offset+max(1,micro//2)]
                        pred=net(x[pp.reshape(-1)],h[pp.reshape(-1)]).sigmoid().reshape(-1,2)
                        rankloss=options['rank_weight']*(options['rank_margin']-pred[:,0]+pred[:,1]).relu().sum()/len(pairs)
                        rankloss.backward()
                opt.step()
            except torch.cuda.OutOfMemoryError:
                failed=True
            if not failed:break
            incidents.append(dict(step=step,microbatch=micro,error='cuda_oom',utc=utc()))
            opt.zero_grad(set_to_none=True);gc.collect();torch.cuda.empty_cache()
            if micro==1:raise RuntimeError('cuda_oom persists at microbatch one')
            micro=max(1,micro//2)
        if step%options['evaluate_every']==0:
            prediction=np.full(len(data),np.nan);prediction[val]=infer(net,val,batch=max(1,micro))
            metric,_=evaluate(data,prediction,valbugs);criterion=metric['mrr_known_repairable']
            assert criterion is not None
            history.append(dict(step=step,validation=metric))
            if criterion>best:
                best=criterion;stale=0;state={k:v.detach().cpu().clone() for k,v in net.state_dict().items()};best_step=step
            else:stale+=1
            if stale>=options['patience']:break
    assert state is not None
    net.load_state_dict(state);predictions=infer(net,np.arange(len(data)),batch=max(1,micro))
    checkpoint=dict(state=state,variant=v,widths=widths,seed=seed,best_step=best_step)
    cp=folder/(str(seed)+'.pt');torch.save(checkpoint,cp.with_suffix('.partial'));cp.with_suffix('.partial').replace(cp)
    atomic_npz(target,logits=predictions)
    save(meta,dict(seed=seed,variant=v,fit=len(fit),fit_counts=dict(collections.Counter(f"{data[i]['status']}:{labels[i]}" for i in fit)),
                   training_pairs_available=len(pairbugs),steps=step,best_step=best_step,history=history,seconds=time.monotonic()-started,
                   parameters=sum(p.numel() for p in net.parameters()),microbatch=micro,oom=incidents,placement=placement,checkpoint_sha256=sha(cp)))
    del net,opt,state;gc.collect()
    if device=='cuda':torch.cuda.empty_cache()
    print(json.dumps(dict(variant=v['name'],seed=seed,done=True)),flush=True)

for v in variants:
    for seed in spec['seeds']:fit_variant(v,seed)
    split=splits[v['split']];members=np.stack([expit(np.load(ROOT/'heads'/v['name']/(str(seed)+'.npz'))['logits']) for seed in spec['seeds']])
    scores=members.mean(0);scores[~supported]=np.nan
    stats,perdefect=evaluate(data,scores,split['target_defects'])
    atomic_npz(ROOT/'results'/(v['name']+'.npz'),ids=np.array([r['id'] for r in data]),scores=scores,members=members,supported=supported)
    save(ROOT/'results'/(v['name']+'.json'),dict(variant=v,ensemble=stats,per_defect=perdefect,
         seeds=[dict(seed=seed,metrics=evaluate(data,members[i],split['target_defects'])[0]) for i,seed in enumerate(spec['seeds'])],
         retention=retention(data,scores,split),exploratory=True))
save(ROOT/'training-complete.json',dict(utc=utc(),variants=len(variants),heads=len(variants)*len(spec['seeds'])))
