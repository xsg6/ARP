from shared import *
from policy import load_heads,vector,semantic,schedule,joblib,torch
import numpy as np
from evaluate import replay_one
from transfer import convert
from transformers import AutoTokenizer,AutoModelForCausalLM
sys.path.append(str(BASE/'reviewer-response-20261208'))
from compass_model import PairModel

ARMS=['generation','light','single','mean','multi','gate_single','gate_multi','light_cost','gate_cost']
def load_model():
    name=HOME/'models'/MODEL
    dev='cuda' if torch.cuda.is_available() else 'cpu'
    tok=AutoTokenizer.from_pretrained(name,local_files_only=True)
    net=AutoModelForCausalLM.from_pretrained(name,local_files_only=True,dtype=torch.bfloat16 if dev=='cuda' else torch.float32).to(dev).eval()
    return tok,net
@torch.inference_mode()
def compass(rows):
    device='cuda' if torch.cuda.is_available() else 'cpu'
    name=HOME/'models/bert-base-uncased'
    tok=AutoTokenizer.from_pretrained(name,local_files_only=True)
    net=PairModel(name);out=[];elapsed=[]
    for seed in SEEDS:
        net.load_state_dict(torch.load(E/'matched'/f'head-{seed}.pt',map_location='cpu',weights_only=True))
        net.to(device).eval()
        values=[]
        for r in rows:
            start=time.monotonic()
            ids=[tok.encode(x,truncation=True,max_length=512,return_tensors='pt').to(device) for x in r['window']]
            values.append(net(*ids).sigmoid().item())
            elapsed.append(time.monotonic()-start)
        out.append(values)
    return np.mean(out,axis=0),np.sum(np.asarray(elapsed).reshape(len(SEEDS),-1),axis=0)
def run(name,block):
    root=data(name);ids=read(X/'blocks.json')[block]
    dst=root/'predictions'/f'{block}.jsonl'
    light=joblib.load(D/'light.joblib')
    byid={};pool={}
    for b in ids:
        g=read(root/'generation'/(b+'.json'))
        candidates=[public_input(convert(read(root/'spool'/(c+'.json')))) for c in g['ids']]
        pool[b]=candidates
        byid.update({x['id']:x for x in candidates})
    outputs=[];weights={};costs={}
    if byid:
        t=time.monotonic();net=load_model()
        heads={mode:load_heads(mode) for mode in ['multi','single','mean']}
        init=time.monotonic()-t
        for cid,r in byid.items():
            t=time.monotonic();weights[cid]=vector(r['window'],net).astype('float16').astype('float32')
            costs[cid]=time.monotonic()-t
        del net;torch.cuda.empty_cache()
        vals,times=compass(list(byid.values()))
        aux=dict(zip(byid,vals.tolist()));aux_cost=dict(zip(byid,times.tolist()))
        log('representation_scored',name=name,block=block,candidates=len(byid),decoder_load=init)
    for b,rows in pool.items():
        bag={}
        for arm in ARMS:
            def callback(rr,m):return semantic(heads[m],[weights[r['id']] for r in rr])
            t=time.monotonic();order,audit=schedule(rows,arm,light,callback)
            dt=time.monotonic()-t+sum(costs[i] for i in audit['selected'])
            bag[arm]=dict(order=order,audit=audit,resident=dt)
        for arm,base in [('light_compass406','light'),('gate_compass406_cost','light_cost')]:
            values=bag[base]['audit']['scores']
            selected=list(values) if base=='light' else bag['gate_cost']['audit']['selected']
            scores={i:v*(.5+aux[i] if i in selected else 1) for i,v in values.items()}
            bag[arm]=dict(order=sorted(scores,key=lambda i:(-scores[i],i)),audit=dict(scores=scores,calls=len(selected),selected=selected),resident=bag[base]['resident']+sum(aux_cost[i] for i in selected))
        for arm,entry in bag.items():
            assert set(entry['order'])=={r['id'] for r in rows} and len(entry['order'])==len(rows)
            outputs.append(dict(defect=b,arm=arm,**entry))
    jsonl(dst,outputs)
    log('predictions_done',name=name,block=block,defects=len(ids),candidates=len(byid))
if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]))
