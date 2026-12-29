"""G253. Estimate a unit direction per position using training observations only.
Requires NumPy. No file access. All scores are integers. No tie-breaking here.
"""
from collections import Counter
from math import isqrt
import numpy as np
import G214_MODEL as fit
import G214_CHECK as alt

if not __debug__:raise RuntimeError('assertions required')
TASKS=('P','M','F')
REP=('X','Z','S')
N=1_000_000
D=1536
K=(1,2,5,10)
FIELDS=(('1',(9,)),('2',(4,9)),('5',(1,3,5,7,9)),('10',tuple(range(10))))
NAMES=tuple(t+k+q for t in TASKS for k in ('X','Z')for q,_ in FIELDS)+tuple(t+'S'for t in TASKS)
assert len(set(NAMES))==len(NAMES)==27

def select(y,rev):
    """Return (positive IDs, negative IDs) within one allowed training defect."""
    assert set(y)<=set('asfnumx')and len(y)<=40
    out={}
    if not rev:
        pos=[j for j,v in enumerate(y)if v in 'as']
        neg=[j for j,v in enumerate(y)if v=='n']
        full=[j for j,v in enumerate(y)if v in 'nf']
        if pos and neg:
            out['P']=pos,neg
            out['M']=pos,full
        if pos and full:out['F']=pos,full
    else:
        for task in TASKS:
            good=[];bad=[]
            for i in reversed(range(len(y))):
                if y[i]in ('a','s'):good.append(i)
                if y[i]=='n'or (y[i]=='f'and task!='P'):bad.append(i)
            if good and bad and (task=='F'or 'n'in y):out[task]=good[::-1],bad[::-1]
    assert ('P'in out)==('M'in out)
    if 'M'in out:assert out['M']==out['F']
    return out

def shapes(which):
    return (1,12) if which=='S' else (10,D)

def readable(p):
    assert len(p['raw'])==len(p['slots'])==len(p['groups'])<=40
    if not p['raw']:return False
    mode=p['raw'][0][0]is not None
    assert all((k is not None)==mode for k,_ in p['raw'])
    return mode

def array(p,bank,which,rev):
    assert which in REP and readable(p)
    if which=='S':
        if rev:data=[alt.scale(term)for _,term in p['raw']]
        else:data=fit.local(p)
        mat=np.asarray(data,dtype=np.int64)[:,None,:]
    else:
        if rev:
            mat=np.empty((len(p['raw']),10,D),dtype=np.int64)
            for i in reversed(range(len(p['raw']))):mat[i]=bank[p['raw'][i][0]]
        else:mat=np.stack([bank[k]for k,_ in p['raw']]).astype(np.int64)
    assert mat.shape==(len(p['raw']),*shapes(which))and np.max(np.abs(mat))<=N
    return mat

def normalize(a,rev):
    assert a.dtype==np.int64 and a.ndim==2 and abs(a).max()<=10**10
    result=alt.rescale(a)if rev else fit.norm(a)
    assert np.all(np.any(result,axis=1)==np.any(a,axis=1))
    assert result.shape==a.shape and np.issubdtype(result.dtype,np.integer)and np.max(np.abs(result))<=N
    return result.astype(np.int64)

def contrast(mat,ids,rev):
    pos,neg=ids
    assert min(len(pos),len(neg))and not set(pos)&set(neg)
    if not rev:
        gap=mat[pos].sum(0)*len(neg)-mat[neg].sum(0)*len(pos)
    else:
        weights=Counter()
        for i in pos:
            for j in neg:
                weights[i]+=1;weights[j]-=1
        gap=np.einsum('i,ipd->pd',np.array([weights[k]for k in range(len(mat))],dtype=np.int64),mat)
    return normalize(gap,rev)

def estimate(pools,banks,allowed,rev,memo,stop):
    """Cache per-defect terms only, local to one pass on the frozen training side."""
    chosen={t:[]for t in TASKS}
    sums={(t,k):np.zeros(shapes(k),dtype=np.int64)for t in TASKS for k in REP}
    for j,i in enumerate(sorted(allowed,reverse=rev)):
        if j%32==0:stop()
        y=allowed[i]
        assert type(i)is int and 0<=i<len(pools['X'])and len(y)==len(pools['X'][i]['raw'])
        if not readable(pools['X'][i]):
            assert not readable(pools['Z'][i])
            continue
        x,z=pools['X'][i],pools['Z'][i]
        assert readable(z)and len(y)==len(z['raw'])
        ids=select(y,rev)
        if not ids:continue
        identity=(id(x),id(z),id(banks['X']),id(banks['Z']),y)
        if i not in memo:
            nums={}
            for k in REP:
                v=array(z if k=='Z'else x,banks.get(k),k,rev)
                for t,ab in ids.items():nums[t,k]=contrast(v,ab,rev)
            memo[i]=identity,ids,nums
        origin,saved,nums=memo[i]
        assert identity==origin and ids==saved and set(nums)=={(t,k)for t in ids for k in REP}
        for t in ids:
            chosen[t].append(i)
            for k in REP:sums[t,k]+=nums[t,k]
    chosen={t:sorted(ids) for t,ids in chosen.items()}
    assert chosen['P']==chosen['M']and set(chosen['M'])<=set(chosen['F'])<=set(allowed)
    return chosen,{t+k:normalize(sums[t,k],rev)for t in TASKS for k in REP}

def project(mat,direction,rev):
    # Products and sums are signed int64. Absolute sum <= 10*1536*10^12 < 2^63.
    assert mat.ndim==3 and mat.shape[1:]==direction.shape and mat.dtype==direction.dtype==np.int64
    assert max(np.max(abs(mat)),np.max(abs(direction)))<=N
    if rev:return np.einsum('ipd,pd->ip',mat,direction)
    return (mat*direction[None,:,:]).sum(axis=2)

def forecast(pools,banks,models,rev):
    x=pools['X'];z=pools['Z']
    present=readable(x)
    assert present==readable(z)and len(x['raw'])==len(z['raw'])
    assert x['slots']==z['slots']and all(s==t for (_,s),(_,t)in zip(x['raw'],z['raw'],strict=True))
    n=len(x['raw'])
    if not present:return {k:[0]*n for k in NAMES}
    scores={}
    for k in REP:
        mat=array(z if k=='Z'else x,banks.get(k),k,rev)
        for t in TASKS:
            dots=project(mat,models[t+k],rev)
            if k=='S':
                scores[t+k]=list(map(int,dots[:,0]))
            elif rev:
                for points in K:
                    dest=t+k+str(points)
                    scores[dest]=[sum(int(row[10*j//points-1])for j in range(1,points+1))for row in dots]
            else:
                for q,indices in FIELDS:scores[t+k+q]=dots[:,indices].sum(1).tolist()
    assert set(scores)==set(NAMES)and all(len(s)==n for s in scores.values())
    assert all(type(y)is int and abs(y)<=10*1536*N**2 for s in scores.values()for y in s)
    return scores

def synthetic():
    from itertools import product
    seen=0
    for n in range(5):
        for v in product('asfnumx',repeat=n):
            y=''.join(v);a=select(y,False)
            assert a==select(y,True)
            assert ('P'in a)==(bool(set(y)&set('as'))and 'n'in y)
            assert ('F'in a)==(bool(set(y)&set('as'))and bool(set(y)&set('nf')))
            seen+=1
    for row in [[0]*12,[1,-1]*6,[10**10,-10**10,7],[1],[0,2,3,4,-1,8,1]]:
        a=np.array([row],dtype=np.int64)
        exact=[]
        denom=sum(i*i for i in row)
        for i in row:
            if not i:exact.append(0);continue
            k=isqrt(i*i*N*N//denom)
            exact.append((1 if i>0 else -1)*(k+int(4*i*i*N*N>=(2*k+1)**2*denom)))
        assert normalize(a,False).tolist()==normalize(a,True).tolist()==[exact]
    rng=np.random.default_rng(20261229)
    banks={rep:{i:rng.integers(-N,N+1,size=(10,D),dtype=np.int32)for i in range(7)}for rep in ('X','Z')}
    labels=['asfnufu','fsu','ansn','xaf','nf','u','']
    def fake(y,usable=True):
        return {'slots':[[i]for i in range(len(y))],'groups':[[0,0]for _ in y],
                'raw':[(i if usable else None,[0,1,-1]*4)for i in range(len(y))]}
    p=[fake(y)for y in labels]+[fake('fnsa',False)]
    data={'X':p,'Z':list(p)}
    grades=dict(enumerate(labels+['fnsa']))
    out=[]
    for rev in [False,True]:
        memo={};sel,d=estimate(data,banks,grades,rev,memo,lambda:None)
        assert sel=={'P':[0,2],'M':[0,2],'F':[0,1,2,3]}
        deny={0:grades[0],5:grades[5]}
        small,other=estimate(data,banks,deny,rev,memo,lambda:None)
        assert small=={k:[0]for k in TASKS}
        empty,zero=estimate(data,banks,{4:grades[4]},rev,memo,lambda:None)
        assert all(not x for x in empty.values())and all(not t.any()for t in zero.values())
        assert all(not u.any()for k,u in d.items()if k.endswith('S'))
        pred=[forecast({m:x for m in ('X','Z')},banks,d,rev)for x in p]
        assert pred[-2]=={k:[]for k in NAMES}and pred[-1]=={k:[0]*4 for k in NAMES}
        for k in ['PX','MZ','FZ']:
            rows=[sum(int(u)*int(v)for u,v in zip(r,t,strict=True))for r,t in zip(banks[k[-1]][0],d[k],strict=True)]
            assert pred[0][k+'1'][0]==rows[9] and pred[0][k+'2'][0]==rows[4]+rows[9]
            assert pred[0][k+'5'][0]==sum(rows[1::2])and pred[0][k+'10'][0]==sum(rows)
        out.append((pred,{k:v.tolist()for k,v in d.items()},{k:v.tolist()for k,v in other.items()}))
    assert out[0]==out[1]
    return seen
