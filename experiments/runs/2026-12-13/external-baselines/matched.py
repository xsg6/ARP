from expdata import *
import torch,gc
from sklearn.metrics import roc_auc_score
from transformers import AutoTokenizer
sys.path.append(str(SRC))
from compass_model import PairModel

folder=HERE/'matched'
folder.mkdir(exist_ok=True)
model=HOME/'models/bert-base-uncased'
device='cuda' if torch.cuda.is_available() else 'cpu'
tok=AutoTokenizer.from_pretrained(model,local_files_only=True)
def encode(data):
    return [[tok.encode(t,truncation=True,max_length=512) for t in r['window']] for r in data]
def get_batch(x,ii):
    return [torch.nn.utils.rnn.pad_sequence([torch.as_tensor(x[i][k]) for i in ii],batch_first=True,padding_value=0).to(device) for k in [0,1]]

@torch.inference_mode()
def predict(net,x,ids):
    net.eval()
    pred=[]
    for i in range(0,len(ids),8):
        pred.extend(net(*get_batch(x,ids[i:i+8])).sigmoid().cpu().tolist())
    return np.asarray(pred)

def fit(seed,x,y,train,val):
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed)
    path=folder/f'head-{seed}.pt'
    net=PairModel(model)
    if path.exists():
        net.load_state_dict(torch.load(path,map_location='cpu',weights_only=True))
        return net.to(device)
    net.encoder.load_state_dict(torch.load(C/f'contrastive-{seed}.pt',map_location='cpu',weights_only=True))
    net.encoder.gradient_checkpointing_enable()
    net.to(device)
    optim=torch.optim.AdamW(net.parameters(),lr=5e-5)
    best=-1;stale=0;history=[]
    pool=[np.asarray(train)[y[train]==cls] for cls in [0,1]]
    for epoch in range(1,31):
        net.train()
        for j in range(math.ceil(len(train)/16)):
            ii=np.concatenate([rng.choice(p,8) for p in pool])
            rng.shuffle(ii);optim.zero_grad(set_to_none=True)
            for chunk in np.split(ii,4):
                logits=net(*get_batch(x,chunk))
                labels=torch.tensor(y[chunk],dtype=torch.float32,device=device)
                loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,labels)/4
                loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            optim.step()
        auc=float(roc_auc_score(y[val],predict(net,x,val)))
        history.append(auc)
        if auc>best:
            best=auc;stale=0;best_epoch=epoch
            torch.save(net.state_dict(),path.with_suffix('.candidate'))
        else:stale+=1
        save(folder/f'head-{seed}.json',dict(seed=seed,validation_auc=history,best_epoch=best_epoch))
        record('epoch',seed=seed,epoch=epoch,validation_auc=auc)
        if stale>=5:break
    path.with_suffix('.candidate').replace(path)
    net.load_state_dict(torch.load(path,map_location='cpu',weights_only=True))
    return net

def run(tag):
    sem=lines(PREV/'semantic.jsonl')
    train,val,target=([i for i,r in enumerate(sem) if r['part']==p] for p in ['fit','validation','target'])
    assert len(train)==406 and len(target)==1215
    assert not ({sem[i]['defect'] for i in train}&{sem[i]['defect'] for i in val+target})
    assert not ({tuple(sem[i]['window']) for i in train}&{tuple(sem[i]['window']) for i in val+target})
    x=encode(sem);y=np.array([r['correct'] for r in sem])
    data,_=getdata(tag);z=encode(data)
    dst=HERE/tag;dst.mkdir(exist_ok=True)
    for seed in SEEDS:
        p=dst/f'compass406-{seed}.json'
        if p.exists():continue
        net=fit(seed,x,y,train,val)
        if tag=='historical':
            vals=predict(net,x,target)
            save(folder/f'semantic-{seed}.json',{sem[i]['id']:float(v) for i,v in zip(target,vals,strict=True)})
        scores=predict(net,z,list(range(len(z))))
        assert np.all(np.isfinite(scores))
        save(p,{r['id']:float(v) for r,v in zip(data,scores,strict=True)})
        del net;gc.collect();torch.cuda.empty_cache()
        record('matched_seed',tag=tag,seed=seed,rows=len(z))
    def ensemble(paths,out):
        a=[read(p) for p in paths]
        assert all(set(d)==set(a[0]) for d in a)
        save(out,{k:float(np.mean([d[k] for d in a])) for k in a[0]})
    ensemble([dst/f'compass406-{s}.json' for s in SEEDS],dst/'compass406.json')
    if tag=='historical':
        ensemble([folder/f'semantic-{s}.json' for s in SEEDS],folder/'semantic.json')
    record('matched_done',tag=tag,device=device)
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else 'historical')
