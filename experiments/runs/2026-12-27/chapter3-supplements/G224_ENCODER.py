"""Offline encoders for the test retrieval and the change comparison.

This module receives strings and a model directory. It has no label,
prediction or evaluation reader. See G222 and G224 for input definitions.
"""
from pathlib import Path
import hashlib,sys,time,json,math
from collections import Counter
from time import monotonic_ns as clock
import numpy as np

if not __debug__:raise RuntimeError('assertions required')
PINS={"unixcoder-base":{"vocab.json":"81c76e8f61bb1df102044d9b3d72070e3b2ac4d484b087ecb23b8633d6874f4b","merges.txt":"3b84414c9f8804a621da0fd4bfe77104ef536c350baaaf3c99003356b0cc85f4","config.json":"a7c07558348da020fb6055541fd593f21a6f0142a398da17bc452d50d3aef927","tokenizer_config.json":"44b6e7a4fd703a619b6f8c297a8799f71ac14fdcb7f2d1ad8d8211649abed5e4","special_tokens_map.json":"c611b1f7d416eb001ee4f293d903ea8c88e703463f1d403f1866a0352743fd00","pytorch_model.bin":"6732b60037b086557e4c731c3748c99b4fec735d9ffe3c4c70061fd142e6b9d9"},"codebert-base":{"config.json":"742474d6148a061fa975dadc09ce93725fa9673c55421ed316ef75532cc6b7aa","merges.txt":"1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5","vocab.json":"06b4d46c8e752d410213d9548eb27a54db70fda0319b6271fb8d59dead5e1cab","pytorch_model.bin":"28b61fd8fa069f6bc966f4cb9572a4026ab2a784fca8fb224020d91b744e32d6"}}
WIDTH=768
TOL=0.0002
SEED=20261229

def assets(root,which):
    root=Path(root)
    assert root.name==which and root.resolve(strict=True)==root and root.is_dir()
    files={p.name for p in root.iterdir()}
    extra={'download-manifest.json','configuration.json'} if which=='unixcoder-base'else set()
    assert set(PINS[which])<=files<=set(PINS[which])|extra
    for f,expected in PINS[which].items():
        p=root/f
        assert p.is_file()and p.resolve(strict=True)==p
        with p.open('rb')as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==expected
    return dict(PINS[which])

def tokenize(tok,texts,test,guard):
    assert isinstance(texts,list)and len(texts)>0 and all(type(x)is str for x in texts)
    first,sep,pad=tok.cls_token_id,tok.sep_token_id,tok.pad_token_id
    assert (first,sep,pad,tok.eos_token_id)==(0,2,1,2)
    cap=1019 if test else 510
    mode=tok.convert_tokens_to_ids('<encoder-only>')if test else None
    if test:assert mode not in (None,0,1,2,tok.unk_token_id)
    lookup={};seq=[];sizes=[];inverse=[]
    for j,s in enumerate(texts):
        if j%250==0:guard()
        if s not in lookup:
            tokens=tok.tokenize(s)
            ids=tok.convert_tokens_to_ids(tokens)
            other=tok.encode(s,add_special_tokens=False,truncation=False)
            assert ids==other
            stream=([tok.cls_token,'<encoder-only>',tok.sep_token]if test else[tok.cls_token])+tokens[:cap]+[tok.sep_token]
            words=tuple(tok.convert_tokens_to_ids(stream))
            assert tuple(([0,mode,2]if test else[0])+other[:cap]+[2])==words
            assert all(type(q)is int and 0<=q<(51416 if test else 50265)for q in words)
            if not test:assert pad not in words
            lookup[s]=(words,len(ids))
        row,n=lookup[s];seq.append(row);sizes.append(n)
    ordered=sorted(set(seq),key=lambda v:(len(v),v))
    ids={v:j for j,v in enumerate(ordered)}
    inverse=[ids[q]for q in seq]
    meta=dict(tests=test,short=cap,positions=len(seq),strings=len(lookup),unique=len(ordered),
              clipped=sum(n>cap for n in sizes),longest=max(sizes),max_input=max(map(len,ordered)))
    return dict(meta=meta,ids=list(map(list,ordered)),index=inverse,lengths=sizes)

def layout(spec,n,test):
    assert set(spec)=={'meta','ids','index','lengths'}
    meta=spec['meta']; rows=spec['ids']
    cap,added=(1019,4)if test else(510,2)
    assert meta['short']==cap and meta['tests'] is test
    assert 1<=len(rows)==meta['unique']<=meta['strings']<=meta['positions']==n
    assert sorted(set(map(tuple,rows)),key=lambda v:(len(v),v))==list(map(tuple,rows))
    assert len(spec['index'])==len(spec['lengths'])==n
    assert meta['clipped']==sum(x>cap for x in spec['lengths'])and meta['longest']==max(spec['lengths'])
    assert meta['max_input']==max(map(len,rows)) and set(spec['index'])==set(range(len(rows)))
    for k,t in zip(spec['index'],spec['lengths'],strict=True):
        assert type(k)is int and type(t)is int and t>=0 and len(rows[k])==min(t,cap)+added
    for r in rows:
        assert r[0]==0 and r[-1]==2 and len(r)<=cap+added
        assert all(type(x)is int and 0<=x<(51416 if test else 50265)for x in r)
        if test:assert r[1]==rows[0][1]and r[1]not in (0,1,2,3)and r[2]==2
        else:assert 1 not in r
    return True

def batches(rows,maximum):
    assert type(maximum)is int and 1<=maximum<=16
    first=0
    while first<len(rows):
        j=first+1
        while j<len(rows)and j-first<maximum and len(rows[j])*(j-first+1)<=2048:j+=1
        assert max(map(len,rows[first:j]))*(j-first)<=2048
        yield first,j
        first=j

def compare(main,check,n,second=False):
    assert main.shape==check.shape==(n,WIDTH)and main.dtype==check.dtype==np.dtype('<f4')
    assert np.isfinite(main).all() and np.isfinite(check).all()
    maxerr=chord=0.
    for i in range(n-1,-1,-1)if second else range(n):
        a=np.asarray(main[i],dtype='float64');b=np.asarray(check[i],dtype='float64')
        if second:
            sa=math.sqrt(float(a@a));sb=math.sqrt(float(b@b))
            assert min(sa,sb)>0
            u=a/sa-b/sb
            e,z=float(np.max(np.abs(a-b))),math.sqrt(float(u@u))
        else:
            sa=np.linalg.norm(a);sb=np.linalg.norm(b)
            assert min(sa,sb)>0
            e,z=float(np.linalg.norm(a-b,ord=np.inf)),float(np.linalg.norm(a/sa-b/sb))
        assert math.isfinite(e)and math.isfinite(z)and max(e,z)<=TOL
        maxerr=max(maxerr,e);chord=max(chord,z)
    return dict(max_abs=maxerr,max_unit_l2=chord,rows=n,width=WIDTH)

def demo():
    class Fake:
        cls_token='<s>';sep_token='</s>';cls_token_id=0
        eos_token_id=2;sep_token_id=2;pad_token_id=1;unk_token_id=3
        def tokenize(self,s):return list(s)
        def convert_tokens_to_ids(self,x):
            if isinstance(x,list):return list(map(self.convert_tokens_to_ids,x))
            return {'<s>':0,'</s>':2,'<encoder-only>':6}.get(x,10+ord(x[0]))
        def encode(self,s,**kwargs):return [10+ord(z) for z in s]
    for test in (True,False):
        texts=['','a','a','b'*1200,'b'*1201]
        s=tokenize(Fake(),texts,test,lambda:None)
        assert layout(s,5,test) and s['index']==[0,1,1,2,2]
        assert s['meta']['clipped']==2 and s['meta']['unique']==3
        assert s['meta']['max_input']==(1023 if test else 512)
        for cap in (1,2,4,8,16):
            rows=sorted(s['ids']*20,key=len)
            assert [k for a,b in batches(rows,cap)for k in range(a,b)]==list(range(60))
    a=np.ones((3,WIDTH),dtype='<f4');q=a.copy();q[0,2]+=0.00001
    assert compare(a,q,3)==compare(a,q,3,True)
    for x in (0.,float('inf'),float('nan'),1.2):
        b=np.full((3,WIDTH),x,dtype='<f4')
        try:compare(a,b,3)
        except AssertionError:continue
        raise AssertionError('tolerance')
    return True
def initialize(folder,which):
    import torch,transformers
    assert str(torch.__version__)=='2.9.1+cu128'and transformers.__version__=='4.57.3'
    assert np.__version__=='2.2.6'
    assert torch.cuda.is_available()and torch.cuda.device_count()==1
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    torch.use_deterministic_algorithms(True)
    torch.cuda.reset_peak_memory_stats(0)
    pin=assets(folder,which)
    test=which=='unixcoder-base'
    tok=transformers.RobertaTokenizer.from_pretrained(str(folder),local_files_only=True)
    if test:tok.add_tokens(['<mask0>'],special_tokens=True)
    assert not tok.add_prefix_space
    cfg=transformers.RobertaConfig.from_json_file(str(Path(folder)/'config.json'))
    assert cfg.model_type=='roberta'and cfg.hidden_size==WIDTH and cfg.num_hidden_layers==12
    assert cfg.pad_token_id==1 and cfg.vocab_size==(51416 if test else 50265)
    assert cfg.max_position_embeddings==(1026 if test else 514)
    cfg.is_decoder=test
    cfg.use_cache=False
    net,info=transformers.RobertaModel.from_pretrained(str(folder),config=cfg,local_files_only=True,
        weights_only=True,use_safetensors=False,attn_implementation='eager',dtype=torch.float32,
        add_pooling_layer=False,output_loading_info=True)
    assert not info.get('missing_keys')and not info.get('mismatched_keys')and not info.get('error_msgs')
    unused=sorted(info.get('unexpected_keys',[]))
    assert all(not k.startswith(('encoder.layer.','roberta.encoder.layer.')) for k in unused)
    assert net.config._attn_implementation=='eager'
    assert assets(folder,which)==pin
    net=net.eval().requires_grad_(False).to('cuda:0')
    assert all(p.device==torch.device('cuda:0')and p.dtype==torch.float32 and not p.requires_grad for p in net.parameters())
    assert not net.training
    env=dict(torch=str(torch.__version__),transformers=transformers.__version__,numpy=np.__version__,seed=SEED,
             device=torch.cuda.get_device_name(0),pins=pin,mode=which,unused=unused,tf32=False,
             dtype='float32',max_positions=cfg.max_position_embeddings,tokenizer=type(tok).__name__)
    return tok,net,env

def forward(net,values,test,one=False):
    import torch
    assert values and (not one or len(values)==1)
    mx=max(map(len,values))
    x=torch.tensor([v+[1]*(mx-len(v))for v in values],device='cuda:0',dtype=torch.long)
    mask=x.ne(1)
    with torch.inference_mode():
        if test:
            visible=mask.unsqueeze(1)&mask.unsqueeze(2)
            h=net(input_ids=x,attention_mask=visible,use_cache=False,return_dict=False)[0]
        else:
            h=net(input_ids=x,attention_mask=mask,return_dict=False)[0]
        assert tuple(h.shape)==(len(values),mx,WIDTH)and h.dtype==torch.float32
        if one:
            # No right padding. Independently pool non-pad tokens, using the host.
            arr=h[0].cpu().numpy()
            valid=np.asarray(values[0])!=1
            assert valid.any()
            q=np.mean(arr[valid],axis=0,dtype=np.float32)[None,:]
        else:
            q=((h*mask.unsqueeze(-1)).sum(1)/mask.sum(1,keepdim=True)).cpu().numpy()
    assert q.shape==(len(values),WIDTH) and np.isfinite(q).all()
    return q

def encode(texts,folder,which,maximum,guard,progress):
    import torch
    t0=clock()
    guard()
    tok,net,environment=initialize(folder,which)
    guard()
    t1=clock()
    test=which=='unixcoder-base'
    spec=tokenize(tok,texts,test,guard)
    assert layout(spec,len(texts),test)
    rows=spec['ids']
    one=np.empty((len(rows),WIDTH),dtype='<f4')
    alt=np.empty_like(one)
    t2=clock()
    steps=0
    for i,j in batches(rows,maximum):
        if steps%8==0:guard()
        one[i:j]=forward(net,rows[i:j],test)
        steps+=1
        if steps%50==0 or j==len(rows):progress('main',j,len(rows))
    t3=clock()
    for i in range(len(rows)-1,-1,-1):
        if i%64==0 or i==len(rows)-1:guard()
        alt[i]=forward(net,rows[i:i+1],test,True)[0]
        if i%500==0:progress('single',len(rows)-i,len(rows))
    t4=clock()
    errors=compare(one,alt,len(rows))
    assert assets(folder,which)==environment['pins']
    guard()
    t5=clock()
    return (spec,one,alt,dict(meta=spec['meta'],environment=environment,batches=steps,maximum=maximum,
            tolerance=TOL,errors=errors,peak=int(torch.cuda.max_memory_allocated(0)),
            timing_ns=dict(model=t1-t0,tokenize=t2-t1,main=t3-t2,single=t4-t3,checks=t5-t4)))
