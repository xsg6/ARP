"""Frozen AP input adapter, across both support thresholds. No evaluator."""
from collections import Counter, defaultdict
import math, hashlib, json
import numpy as np

SETTINGS=(('AP80',0.8),('APall',0.))
WIDTH=768
SCALE=10**10
EPS=1e-12

def norm(v,rev):
    a=v.tolist()
    if rev:a.reverse()
    return math.sqrt(math.fsum(x*x for x in a))

def change(rec,ids,matrix,rev):
    if rec is None:return None,False,False
    left,right,n,m=rec
    x=np.asarray(matrix[ids[left]],dtype=np.float64)
    y=np.asarray(matrix[ids[right]],dtype=np.float64)
    assert x.shape==y.shape==(WIDTH,)
    v=-(y-x)if rev else x-y
    d=norm(v,rev)
    assert math.isfinite(d)
    pen=d>0.25 if rev else d/(1+d)>0.2
    long=n>700-m if rev else n+m>700
    return v/d if d else None,long,pen

def average(group,weights,rev):
    assert len(group)==len(weights)>0
    z=math.fsum(weights)
    if not z:weights=[1.]*len(group);z=len(group)
    w=[x/z for x in weights]
    if rev:
        parts=[np.multiply(t,v)for t,v in zip(w[::-1],group[::-1],strict=True)]
        return np.asarray(list(map(math.fsum,zip(*[v.tolist()for v in parts],strict=True))))
    return np.array([math.fsum(q)for q in (np.stack(group)*np.asarray(w)[:,None]).T.tolist()])

def reference(groups,who,lookup,minimum,rev):
    # Exclude invalid references after top 5. There is no backfill from rank 6.
    usable=[];status=Counter(queries=len(groups),passed=0,matched=0,nonzero_links=0,valid_tests=0)
    for k,seq in (groups[::-1]if rev else groups):
        assert len(seq)<=5 and len(seq)==len(set(i for i,w in seq))
        batch=[(lookup[who[i]],w) for i,w in seq if w>=minimum]
        status['passed']+=len(batch);status['matched']+=bool(batch)
        data=[(v,w)for v,w in batch if v is not None]
        status['nonzero_links']+=len(data)
        if data:usable.append(data)
    status['valid_tests']+=len(usable)
    if not usable:return None,status
    centers=[]
    for group in usable:
        weights=[1. if len(usable)==1 else w-minimum for _,w in group]
        centers.append(average([v for v,w in group],weights,rev))
    z=average(centers,[1.]*len(centers),rev)
    r=norm(z,rev)
    assert math.isfinite(r)
    if r<=EPS:return None,status
    return z/r,status

def score(direction,center,long,pen,rev):
    if direction is None or center is None:return None
    dots=(direction*center).tolist()
    cosine=math.fsum(dots[::-1]if rev else dots)
    assert -1.000000000001<=cosine<=1.000000000001
    value=1./(2.-max(-1.,min(cosine,1.)))
    if long:value*=0.55
    if pen:value*=0.95
    return int(round(value*SCALE))

def rotate(seq,tiers,groups,rev):
    if not rev:
        used=Counter();rows=[]
        for j,t in enumerate(seq):
            tier=tuple(tiers[t]);key=(tier,groups[t])
            rows.append((tier,used[key],j,t));used[key]+=1
        return [t for _,_,_,t in sorted(rows)]
    result=[]
    for level in sorted({tuple(tiers[t])for t in seq}):
        todo=[t for t in seq if tuple(tiers[t])==level]
        while todo:
            seen=set();left=[]
            for i in todo:
                if groups[i]in seen:left.append(i)
                else:result.append(i);seen.add(groups[i])
            todo=left
    return result

def splice(order,mask,rev=False):
    assert sorted(order)==list(range(len(order)))and mask==sorted(set(mask))and set(mask)<=set(order)
    accepted=set(mask)
    if rev:
        partial=[k for k in order if k in accepted]
        original=list(range(len(order)))
        for i,k in zip(mask,partial,strict=True):original[i]=k
        return original
    stream=iter([k for k in order if k in accepted])
    return [next(stream) if i in accepted else i for i in range(len(order))]

def sort_pool(scores,tiers,groups,rev):
    b=list(range(len(scores)))
    active=[k for k,z in enumerate(scores)if z is not None]
    if len(set(scores[k]for k in active))<2:return [],b,b
    if rev:rank=sorted(active,key=lambda k:(-scores[k],k))
    else:rank=sorted(active,key=lambda k:scores[k],reverse=True)
    rounded=rotate(rank,tiers,groups,rev)
    gap=[i for i in b if i not in set(active)]
    a=splice(rank+gap,active,rev);d=splice(rounded+gap,active,rev)
    assert [a[i]for i in active]==rank and [d[i]for i in active]==rounded
    return active,a,d

def stamp(digest,identity,vector,long=False,pen=False):
    label=json.dumps([identity,vector is not None,bool(long),bool(pen)],separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
    digest.update(len(label).to_bytes(8,'little')+label)
    if vector is not None:
        assert vector.shape==(WIDTH,)and np.isfinite(vector).all()
        buf=np.asarray(vector,dtype='<f8').copy()
        buf[buf==0.0]=0.0
        digest.update(buf.tobytes(order='C'))

def evaluate(layout,ids,matrices,neighbors,who,panels,rev=False,pause=lambda:None,trace=None):
    digest=hashlib.sha256(b'G228 v1')
    assert len(matrices)==2 and matrices[0].shape==matrices[1].shape
    assert matrices[0].shape==(len(set(ids)),WIDTH) and set(ids)==set(range(len(set(ids))))
    assert all(np.isfinite(x).all()for x in matrices)
    result={};orders=[];hist=[];base=Counter()
    for kind in range(2):
        bank={}
        for key,record in layout['history']:
            assert key not in bank
            parts=change(record,ids,matrices[kind],rev)
            stamp(digest,['history',kind,key,record is None],*parts)
            bank[key]=parts[0]
        hist.append(bank)
    assert hist[0].keys()==hist[1].keys()
    for key in hist[0]:assert (hist[0][key]is None)==(hist[1][key]is None)
    base['historical_total']=len(hist[0])
    base['historical_nonzero']=sum(z is not None for z in hist[0].values())
    totals={tag:Counter()for tag,t in SETTINGS}
    for b,(rr,near,panel)in enumerate(zip(layout['candidates'],neighbors,panels,strict=True)):
        if b%15==0:pause()
        group,tiers=panel
        assert len(group)==len(tiers)==len(rr)
        n=len(rr)
        row={};base.update(assigned=1,pools=int(bool(n)),candidates=n)
        feats=[[change(rec,ids,x,rev)for rec in rr]for x in matrices]
        for i in range(n):
            for mk in range(2):stamp(digest,['candidate',mk,b,i,rr[i]is None],*feats[mk][i])
            u,w,e=feats[0][i];v,k,f=feats[1][i]
            assert (u is None)==(v is None) and w==k
            base.update(nonzero=int(u is not None),long=int(w),semantic=int(e),penalty_changed=int(e!=f))
        for tag,cut in SETTINGS:
            c=totals[tag];sides=[]
            for k in (0,1):
                center,z=reference(near,who,hist[k],cut,rev)
                stamp(digest,['center',k,b,tag,cut],center)
                scores=[score(v,center,long,pen,rev)for v,long,pen in feats[k]]
                permitted,plain,rotate_=sort_pool(scores,tiers,group,rev)
                sides.append(dict(available=center is not None,scores=scores,active=permitted,raw=plain,rounds=rotate_))
                if k==0:
                    c.update(z)
                    m=sum(t is not None for t in scores)
                    c.update(retrieved=int(z['passed']>0),center=int(center is not None),
                        supported_nonempty=int(n>0 and center is not None),scored=sum(t is not None for t in scores),
                        scorable_pools=int(m>0),partial_scores=int(0<m<n),all_scored=int(n>0 and m==n),
                        distinguishable=int(bool(permitted)),partial_active=int(0<len(permitted)<n),
                        fallback=int(bool(n)and not permitted),fixed_active=m if permitted else 0,
                        no_support=int(bool(n)and not z['passed']),
                        no_direction=int(bool(n)and z['passed']>0 and center is None),
                        no_spread=int(bool(n)and center is not None and not permitted),
                        changed_raw=int(plain!=list(range(n))),changed_rounds=int(rotate_!=list(range(n))))
            a,h=sides
            c.update(center_changed=int(a['available']!=h['available']),active_changed=int(a['active']!=h['active']),
                     raw_changed_single=int(a['raw']!=h['raw']),rounds_changed_single=int(a['rounds']!=h['rounds']))
            row[tag]=sides
        orders.append(row)
    for tag,u in totals.items():
        assert u['fallback']==u['no_support']+u['no_direction']+u['no_spread']
        assert u['distinguishable']+u['fallback']==base['pools']
        assert u['partial_scores']+u['all_scored']==u['scorable_pools']
        result[tag]=dict(u)
    if trace is not None:trace.append(digest.hexdigest())
    return orders,dict(all=dict(base),settings=result)

def demo():
    a=np.eye(3,WIDTH,dtype='<f4')
    matrix=np.vstack([np.zeros(WIDTH,dtype='<f4'),a,a[0]*0.10])
    layout=dict(candidates=[[[0,1,1,1],[0,0,2,2],[1,0,2,2],None,[4,0,20,30]],[]],
                history=[('h',[1,0,2,3]),('g',[0,0,1,2])])
    links=[[[2,[[0,0.8],[1,0.79]]]],[]]
    args=(layout,list(range(5)),[matrix,matrix],links,['h','g','q'],[([0,1,2,3,2],[[0,0]]*5),([],[])])
    first=[];second=[]
    seq,tab=evaluate(*args,trace=first)
    assert (seq,tab)==evaluate(*args,True,trace=second)and first==second and len(first)==1
    for mode in (False,True):
        assert change([1,0,345,355],[0,1],matrix,mode)[1:]==(False,True)
        assert change([4,0,345,356],list(range(5)),matrix,mode)[1:]==(True,False)
    assert seq[0]['AP80'][0]['active']==[0,2,4]
    assert seq[0]['AP80'][0]['raw']==[4,1,2,3,0]
    assert seq[0]['AP80'][0]['rounds']==[4,1,0,3,2]
    assert tab['settings']['AP80']['partial_active']==1
    assert score(a[0],a[0],True,True,True)==5225000000
    assert score(a[0],-a[0],False,False,False)==3333333333
    assert sort_pool([1,None,1],[[1],[1],[0]],[0,1,2],False)==([],list(range(3)),list(range(3)))
    z=[[0,[[0,.8],[1,.8]]],[1,[[1,.8],[0,.8]]]]
    for rev in (False,True):
        h,_=reference(z,[0,1],{0:a[0],1:-a[0]},.8,rev)
        assert h is None
        x,_=reference(z,[0,1],{0:a[0],1:a[1]},.8,rev)
        assert abs(x[0]-x[1])<1e-13
        assert reference(z,[0,1],{0:a[0],1:a[1]},.9,rev)[0]is None
    return True
