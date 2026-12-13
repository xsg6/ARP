from common import *
import numpy as np
import torch
from torch import nn
import math,joblib
from sklearn.ensemble import ExtraTreesClassifier,ExtraTreesRegressor
torch.set_num_threads(2)

def cheap(r):
    a,b=r['original'],r['patch'];ta=norm(a).split();tb=norm(b).split()
    overlap=len(set(ta)&set(tb))/max(1,len(set(ta)|set(tb)))
    return [float(r['gen_score']),math.log1p(len(a)),math.log1p(len(b)),len(tb)-len(ta),len(b.splitlines()),overlap,
            abs(len(b)-len(a)),int(not b.strip()),sum(b.count(c) for c in ';{}'),len(set(tb)-set(ta)),
            *[abs((b.count(x)-b.count(y))-(a.count(x)-a.count(y))) for x,y in ['()','[]','{}']]]
def gap(p):
    q=sorted(p,reverse=True)
    return (q[0]-q[1])/max(q[0],1e-9) if len(q)>=2 else 1.
def fit_light(data):
    clean=[r for r in data if r['part']=='fit' and r['status'] in ['compile_failed','tests_failed','passed'] and r['label_basis']!='control_unverified_or_failed']
    x=[cheap(r) for r in clean];y=[int(r['status']=='passed') for r in clean]
    kw=dict(n_estimators=150,min_samples_leaf=6,random_state=20261213,n_jobs=1)
    passed=ExtraTreesClassifier(**kw).fit(x,y)
    cost=ExtraTreesRegressor(**kw).fit(x,np.log1p([r['seconds'] for r in clean]))
    val=groups([r for r in data if r['part']=='validation'])
    threshold=float(np.median([gap(passed.predict_proba([cheap(r) for r in rr])[:,1]) for rr in val.values() if len(rr)>=2]))
    joblib.dump((passed,cost,threshold),ROOT/'light.joblib')
    save(ROOT/'light-fit.json',dict(utc=now(),fit_rows=len(x),passing=sum(y),validation_bugs=len(val),gate_gap=threshold,parameters=kw,uses_observed_cost_at_inference=False))
class Head(nn.Module):
    def __init__(self,mode,width):
        super().__init__();self.mode=mode
        self.output=nn.Linear(width,1)
        if mode=='multi':self.att=nn.Sequential(nn.Linear(width,16),nn.Tanh(),nn.Linear(16,1,bias=False))
    def forward(self,x):
        x=torch.nn.functional.layer_norm(x,(x.shape[-1],))
        if self.mode=='single':v=x[:,-1]
        elif self.mode=='mean':v=x.mean(1)
        else:v=(self.att(x).softmax(1)*x).sum(1)
        return self.output(v).flatten()
def load_decoder(name=MODEL):
    from transformers import AutoTokenizer,AutoModelForCausalLM
    folder=HOME/'models'/name
    tok=AutoTokenizer.from_pretrained(folder,local_files_only=True)
    kwargs=dict(local_files_only=True,dtype='auto',low_cpu_mem_usage=True)
    if torch.cuda.is_available():
        reserve=int(os.environ.get('BUDGET_RESERVE','3'))
        mem={i:max(0,int(torch.cuda.mem_get_info(i)[0])-reserve*1024**3) for i in range(torch.cuda.device_count())}
        kwargs.update(device_map='auto',max_memory=dict(mem,cpu=64*1024**3),offload_folder=str(ROOT/'offload'/str(os.getpid())))
    else:kwargs['device_map']={'':'cpu'}
    net=AutoModelForCausalLM.from_pretrained(folder,**kwargs).eval()
    return tok,net
@torch.inference_mode()
def vector(window,handle):
    tok,net=handle
    pre=tok.encode('Original Java:\n'+window[0]+'\nProposed Java:\n',add_special_tokens=False)[-512:]
    post=tok.encode(window[1],add_special_tokens=False)[:512] or [tok.eos_token_id]
    ids=torch.tensor([pre+post],device=net.get_input_embeddings().weight.device)
    hidden=net.base_model(input_ids=ids,use_cache=False).last_hidden_state
    pos=[len(pre)+max(1,len(post)*j//10)-1 for j in range(1,11)]
    v=hidden[0,pos].float().cpu().numpy()
    assert np.isfinite(v).all()
    return v
def load_heads(mode,ablation='all'):
    heads=[]
    for seed in SEEDS:
        obj=torch.load(ROOT/'heads'/f'{ablation}-{mode}-{seed}.pt',map_location='cpu',weights_only=True)
        net=Head(mode,obj['width']);net.load_state_dict(obj['state']);heads.append(net.eval())
    return heads
@torch.inference_mode()
def semantic(heads,v):
    x=torch.as_tensor(np.stack(v),dtype=torch.float32)
    return np.mean([net(x).sigmoid().numpy() for net in heads],axis=0)
def schedule(rows,arm,light,callback):
    assert arm in ARMS and all(set(r)=={'id','defect','original','patch','gen_score','window'} for r in rows)
    ids=[r['id'] for r in rows];n=len(ids)
    if n==0:return [],dict(calls=0,selected=[],scores=[],gap=None)
    called=[];delta=None
    if arm=='generation':scores=np.asarray([r['gen_score'] for r in rows])
    else:
        passed,cost,threshold=light;x=[cheap(r) for r in rows];scores=passed.predict_proba(x)[:,1].copy()
        delta=float(gap(scores));order=sorted(range(n),key=lambda i:(-scores[i],ids[i]))
        mode='single' if arm in ['single','gate_single'] else 'mean' if arm=='mean' else 'multi'
        if arm in ['multi','single','mean']:called=order
        elif arm in ['gate_single','gate_multi','gate_cost'] and n>=2 and delta<=threshold:called=order[:5]
        if called:
            q=callback([rows[i] for i in called],mode)
            assert len(q)==len(called) and np.isfinite(q).all()
            scores[called]*=(.5+np.asarray(q))
        if arm in ['gate_cost','light_cost']:scores/=np.maximum(1,np.expm1(cost.predict(x)))
    assert np.isfinite(scores).all()
    return [ids[i] for i in sorted(range(n),key=lambda i:(-scores[i],ids[i]))],dict(calls=len(called),selected=[ids[i] for i in called],scores=dict(zip(ids,map(float,scores))),gap=delta)
