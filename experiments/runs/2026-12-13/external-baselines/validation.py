from expdata import *
from policy import load_decoder,load_heads,semantic,vector,schedule,joblib,public_input,torch
def run():
    folder=HERE/'historical'
    raw,_=getdata()
    data=[r for r in raw if r['part']=='validation']
    records=[];cache={};handle=load_decoder()
    light=joblib.load(PREV/'light.joblib')
    heads={m:load_heads(m) for m in ('single','mean','multi')}
    for bug,rows in sorted(groups(data).items()):
        for r in rows:
            cache[r['id']]=vector(r['window'],handle).astype('float16').astype('float32')
        def score(rr,mode):return semantic(heads[mode],[cache[x['id']] for x in rr])
        for method in ('generation','single','mean','multi','light','light_cost','gate_cost'):
            order,audit=schedule([public_input(r) for r in rows],method,light,score)
            records.append(dict(defect=bug,arm=method,order=order,audit=audit))
    jsonl(folder/'validation-orders.jsonl',records)
    record('validation_done',rows=len(data),defects=len(groups(data)),arms=len(records))
if __name__=='__main__':run()
