from common import *
import collections,gc,copy
verify();placement=choose_gpu(5500)
import javalang,numpy as np,torch
from transformers import AutoTokenizer,AutoModel
from compass_model import PairModel,contrastive
from metrics import evaluate,retention
from sklearn.metrics import roc_auc_score
from scipy.special import expit
torch.set_num_threads(2);torch.set_num_interop_threads(2)
folder=ROOT/'external/compass';folder.mkdir(exist_ok=True)
data=rows();split=read(ROOT/'splits.json')['primary'];spec=read(ROOT/'protocol.json');device=placement['device']
tokenizer=AutoTokenizer.from_pretrained(MODELS/'bert-base-uncased',local_files_only=True)

def lexical(text):
    try:
        tokens=list(javalang.tokenizer.tokenize(text))
        result=' '.join(t.value for t in tokens)
        check=list(javalang.tokenizer.tokenize(result))
        assert [(type(t).__name__,t.value) for t in tokens]==[(type(t).__name__,t.value) for t in check]
        return result,True
    except Exception:
        return text,False

def tokenize(texts):
    return tokenizer(texts,max_length=512,padding='max_length',truncation=True,return_tensors='np')['input_ids'].astype(np.int32)

cache=folder/'tokens.npz'
if not cache.exists():
    texts=[[r['buggy_context'],r['patched_context']] for r in data]
    augmented=[];verified=0
    for a,b in texts:
        aa,ok1=lexical(a);bb,ok2=lexical(b);verified+=ok1+ok2;augmented.append([aa,bb])
    original=np.stack([tokenize([r[j] for r in texts]) for j in [0,1]],axis=1)
    aug=np.stack([tokenize([r[j] for r in augmented]) for j in [0,1]],axis=1)
    corpus={}
    for i,r in enumerate(data):
        if r['defect'] not in split['fit_defects']:continue
        for j,text in enumerate(texts[i]):
            key=hashlib.sha256(text.encode()).hexdigest()
            if not np.array_equal(original[i,j],aug[i,j]):corpus[key]=(original[i,j],aug[i,j])
    keys=sorted(corpus)[:4096];assert len(keys)>=8,'Insufficient lexical-equivalent distinct contrastive views'
    atomic_npz(cache,original=original,augmented=aug,cl=np.asarray([corpus[k] for k in keys]))
    save(folder/'augmentation.json',dict(verified_texts=verified,total_texts=len(data)*2,contrastive_unique_pairs=len(keys),
         corpus_fit_defects=split['fit_defects'],corpus_sha256=hashlib.sha256('\n'.join(keys).encode()).hexdigest(),
         rule='Remove Java comments and reformat whitespace only when lexical token type/value sequences remain exactly equal. Retain unchanged text if lexing fails. No target or validation text in contrastive pretraining.'))
with np.load(cache) as z:
    original=z['original'];aug=z['augmented'];cl=z['cl']
labels=np.array([-1 if r['correct'] is None else r['correct'] for r in data])
valid=np.array([i for i,r in enumerate(data) if r['defect'] in split['validation_defects'] and r['status']=='passed' and labels[i]>=0])
assert set(labels[valid])=={0,1}
def batch_tokens(array):
    return torch.as_tensor(array,dtype=torch.long,device=device)
def infer(net,indices):
    net.eval();scores=[]
    with torch.inference_mode():
        for offset in range(0,len(indices),4):
            ii=indices[offset:offset+4]
            scores.extend(net(batch_tokens(original[ii,0]),batch_tokens(original[ii,1])).cpu().numpy())
    return np.asarray(scores)

for seed in spec['seeds']:
    clpath=folder/('contrastive-'+str(seed)+'.pt')
    if not clpath.exists():
        torch.manual_seed(seed);rng=np.random.default_rng(seed)
        encoder=AutoModel.from_pretrained(MODELS/'bert-base-uncased',local_files_only=True).to(device)
        encoder.gradient_checkpointing_enable();encoder.train()
        opt=torch.optim.AdamW(encoder.parameters(),lr=5e-5);history=[];start=time.monotonic()
        for step in range(400):
            ii=rng.choice(len(cl),8,replace=False);opt.zero_grad()
            loss=contrastive(encoder,batch_tokens(cl[ii,0]),batch_tokens(cl[ii,1]))
            loss.backward();opt.step()
            if step%20==0:history.append(dict(step=step,loss=float(loss.detach())))
        torch.save({k:v.detach().cpu() for k,v in encoder.state_dict().items()},clpath.with_suffix('.partial'));clpath.with_suffix('.partial').replace(clpath)
        save(clpath.with_suffix('.json'),dict(seed=seed,steps=400,batch=8,temperature=.5,history=history,seconds=time.monotonic()-start,placement=placement))
        del encoder,opt;gc.collect()
        if device=='cuda':torch.cuda.empty_cache()
    for domain in ['passing','full']:
        key=domain+'-'+str(seed);predfile=folder/(key+'.npz')
        if predfile.exists():continue
        torch.manual_seed(seed);rng=np.random.default_rng(seed)
        net=PairModel(MODELS/'bert-base-uncased')
        net.encoder.load_state_dict(torch.load(clpath,map_location='cpu',weights_only=True),strict=True)
        net.encoder.gradient_checkpointing_enable();net.to(device)
        fit=[i for i,r in enumerate(data) if r['defect'] in split['fit_defects'] and labels[i]>=0 and (domain=='full' or r['status']=='passed')]
        positives=collections.defaultdict(list);negatives=collections.defaultdict(lambda:collections.defaultdict(list))
        for i in fit:
            if labels[i]==1:positives[data[i]['defect']].append(i)
            else:negatives[data[i]['status']][data[i]['defect']].append(i)
        assert positives and negatives
        opt=torch.optim.AdamW(net.parameters(),lr=5e-5);best=-1.;stale=0;state=None;history=[];start=time.monotonic()
        for step in range(1,401):
            ii=[int(rng.choice(positives[rng.choice(sorted(positives))])) for _ in range(8)]
            for _ in range(8):
                group=negatives[rng.choice(sorted(negatives))];ii.append(int(rng.choice(group[rng.choice(sorted(group))])))
            net.train();opt.zero_grad()
            # Fixed effective batch 16; microbatch one avoids shared-server activation spikes.
            for i in ii:
                tokens=aug if rng.random()<.5 else original
                logits=net(batch_tokens(tokens[i:i+1,0]),batch_tokens(tokens[i:i+1,1]))
                loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,torch.tensor([labels[i]],device=device,dtype=torch.float32))/16
                loss.backward()
            opt.step()
            if step%20==0:
                scores=infer(net,valid);auc=float(roc_auc_score(labels[valid],scores));history.append(dict(step=step,validation_auc=auc))
                if auc>best:best=auc;stale=0;beststep=step;state={k:v.detach().cpu().clone() for k,v in net.state_dict().items()}
                else:stale+=1
                if stale>=5:break
        assert state is not None
        net.load_state_dict(state);pred=infer(net,np.arange(len(data)))
        pt=folder/(key+'.pt');torch.save(dict(state=state,seed=seed,domain=domain,beststep=beststep),pt.with_suffix('.partial'));pt.with_suffix('.partial').replace(pt)
        atomic_npz(predfile,logits=pred)
        save(folder/(key+'.json'),dict(seed=seed,domain=domain,fit=len(fit),fit_counts=dict(collections.Counter(f"{data[i]['status']}:{labels[i]}" for i in fit)),
             updates=step,beststep=beststep,history=history,seconds=time.monotonic()-start,placement=placement,checkpoint_sha256=sha(pt)))
        del net,opt,state;gc.collect()
        if device=='cuda':torch.cuda.empty_cache()
        print(json.dumps(dict(compass_domain=domain,seed=seed,done=True)),flush=True)
for domain in ['passing','full']:
    members=np.stack([expit(np.load(folder/(domain+'-'+str(seed)+'.npz'))['logits']) for seed in spec['seeds']]);scores=members.mean(0)
    atomic_npz(folder/(domain+'-scores.npz'),ids=np.array([r['id'] for r in data]),scores=scores,members=members)
    stats,details=evaluate(data,scores,split['target_defects'])
    save(folder/(domain+'-summary.json'),dict(method='ComPass same-pool BERT adaptation',domain=domain,metrics=stats,per_defect=details,retention=retention(data,scores,split),
        deviations=['Contrastive corpus and supervision restricted to fitting defects, rather than upstream external pretraining corpus.',
                    'Lexical-token-equivalent comment removal/format augmentation replaces upstream transformation corpus.',
                    'Explicitly load contrastive weights before fine-tuning: upstream train.py only loads weights when start_epoch>0 despite its shell using start_epoch=0.',
                    'Validation-only early stopping; no target-set checkpoint selection; inactive upstream LSTM omitted because upstream forward does not use it.']))
save(folder/'complete.json',dict(utc=utc(),supervised_heads=10,contrastive_encoders=5))
