"""Fixed positions for the paired character-preservation study.

Real inputs are pairs of strings in a digest-keyed dictionary. External tokenizers
and the frozen decoder are passed in by the local runner. No correctness fields.
"""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json,struct
if not __debug__:raise RuntimeError("assertions required")
DS=('defects4j','gitbugjava','humanevaljava')
WIDTH=1536
BYTES=20*WIDTH
BLOCK=32

def signature(obj):
    b=json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()+b'\n'
    return sha256(b).hexdigest()

def window_key(x):
    assert type(x)is list and len(x)==2 and all(type(s)is str and s for s in x)
    return sha256(json.dumps(x,ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def make(pre,post,other,sizes,loc):
    assert all(type(j)is int and j>0 for j in sizes)
    assert [len(t)for t in [pre,post,other]]==[min(512,n)for n in sizes]
    assert all(type(i)is int and 0<=i<151936 for t in [pre,post,other]for i in t)
    p,q=len(pre),len(post)
    assert len(loc)==10 and min(loc)>=p and loc==sorted(loc)and loc[-1]==p+q-1
    return dict(ids=signature([pre,post]),counterpart=signature([pre,other]),
                joined=signature(pre+post),original=signature(pre+other),sizes=sizes,
                changed=post!=other,pre=p,post=q,loc=loc)

def prepare(window,tok,core):
    pre,post,copy,sizes=core.tokens(window,tok)
    loc=core.geometry(len(pre),post,copy)[0][0]
    return pre+post,make(pre,post,copy,sizes,loc)

def independent(window,tok):
    # Use a whole-string call without add_special_tokens and an explicit boundary.
    prompt='\n'.join(['Original Java:',window[0],'Proposed Java:',''])
    enc=lambda txt:list(tok(txt,add_special_tokens=False,return_attention_mask=False,
                         return_token_type_ids=False)['input_ids'])
    a=enc(prompt);b=enc(window[1])or[tok.eos_token_id];c=enc(window[0])
    h=a[max(0,len(a)-512):];p=b[:512];o=c[:512]
    where=[len(h)-1+max(1,divmod(len(p)*k,10)[0]) for k in range(1,11)]
    return h+p,make(h,p,o,[len(a),len(b),len(c)],where)

def vector(window,tok,net,core,torch,np):
    joined,info=prepare(window,tok,core)
    with torch.inference_mode():
        ids=torch.tensor([joined],device=net.get_input_embeddings().weight.device)
        hs=net.model(input_ids=ids,use_cache=False).last_hidden_state
        assert hs.dtype==torch.bfloat16 and tuple(hs.shape)==(1,len(joined),WIDTH)
        y=hs[0,info['loc']].float().cpu().numpy()
    z=y.astype('<f2')
    assert np.isfinite(z).all()and np.any(z,axis=1).all()
    return info,z.tobytes(order='C')

def verify(info,b,np,reverse=False):
    assert type(b)is bytes and len(b)==BYTES
    loc=info['loc'];n=info['post'];p=info['pre']
    assert 1<=p<=512 and 1<=n<=512
    assert loc==[p+max(1,n*j//10)-1 for j in range(1,11)]
    if reverse:
        bits=np.frombuffer(b,dtype='<u2').reshape((10,WIDTH))
        mag=bits&32767
        assert (mag<31744).all() and (mag.max(axis=1)>0).all()
        for x,y in combinations(range(10),2):
            if loc[x]==loc[y]:assert np.array_equal(bits[x],bits[y])
    else:
        z=np.frombuffer(b,dtype='<f2').reshape(10,WIDTH)
        assert np.isfinite(z).all()and np.any(z,axis=1).all()
        seen={}
        for i,r in enumerate(z):
            assert seen.setdefault(loc[i],r.tobytes())==r.tobytes()
    return sha256(b).hexdigest()

def paired(rows,previous,fresh,rev=False):
    counts=Counter()
    for row in rows:
        valid=[p for p in row if p is not None]
        counts.update(assigned=1,pools=int(bool(row)),candidates=len(row),mapped=len(valid),with_source=int(bool(valid)),missing=len(row)-len(valid))
        for x,y in valid:
            u=previous[x];v=fresh[y]
            counts.update(changed_input=int(u['joined']!=v['joined']),old_same=int(not u['changed']),new_same=int(not v['changed']),
                separated_change=int(v['changed']and not u['changed']),collapsed_change=int(u['changed']and not v['changed']))
            for prefix,r in [('old_',u),('new_',v)]:
                a,b,c=r['sizes']
                counts.update({prefix+'prompt_cut':int(a>512),prefix+'patch_cut':int(b>512),prefix+'copy_cut':int(c>512),
                    prefix+'any_cut':int(max(a,b)>512),prefix+'prompt':a,prefix+'patch':b,prefix+'tokens':r['pre']+r['post'],
                    prefix+'unique_positions':len(set(r['loc'])),prefix+'repeated':int(len(set(r['loc']))<10)})
        for name,left,right in [('windows',[x for x,y in valid],[y for x,y in valid])]+[
               (key,[previous[x][key]for x,y in valid],[fresh[y][key]for x,y in valid])for key in ('ids','joined')]:
            if not rev:
                equal=lambda seq:sum(k*(k-1)//2 for k in Counter(seq).values())
                old=equal(left);new=equal(right);both=equal(zip(left,right,strict=True))
                sep=old-both;loss=new-both
            else:
                old=new=sep=loss=both=0
                for i,j in combinations(range(len(valid)),2):
                    a=left[i]==left[j];b=right[i]==right[j]
                    old+=a;new+=b;both+=a and b;sep+=a and not b;loss+=b and not a
            assert both==old-sep==new-loss
            counts.update({name+'_'+k:v for k,v in dict(pairs=len(valid)*(len(valid)-1)//2,old=old,new=new,separated=sep,collapsed=loss,both=both,
                pools_separated=int(bool(sep)),pools_collapsed=int(bool(loss))).items()})
    return dict(counts)

def demo(core,np):
    class Tok:
        eos_token_id=27
        def encode(self,s,add_special_tokens=False):
            assert not add_special_tokens
            return [ord(i)%100 for i in s]
        def __call__(self,s,**kw):
            assert not any(kw.values())
            return dict(input_ids=self.encode(s))
    tok=Tok()
    for w in [['x',''],['x','c'],['x'*700,'z'*513],['x\r\n','abcdefghijklmnopqr']]:
        seq,entry=prepare(w,tok,core)
        assert (seq,entry)==independent(w,tok)
        assert core.sha(core.data([seq[:entry['pre']],seq[entry['pre']:]]))==entry['ids']
        b=np.asarray([[x]*WIDTH for x in entry['loc']],dtype='<f2').tobytes()
        assert verify(entry,b,np)==verify(entry,b,np,True)
    a=prepare(['A','B'],tok,core)[1];b=prepare(['A','C'],tok,core)[1]
    args=([[],[None],[['a','a'],['a','b'],['b','b']]],{'a':a,'b':b},{'a':a,'b':b})
    report=paired(*args)
    assert report==paired(*args,True)
    assert report['joined_separated']==report['joined_collapsed']==1
    return True
