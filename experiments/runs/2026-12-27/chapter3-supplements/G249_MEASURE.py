"""Shared frozen-score accounting for G249 and G250. No parameter fitting."""
import math
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import groupby
import G249_BOUNDS as fast
import G249_REPLAY as replay

if not __debug__:
    raise RuntimeError('assertions required')

ARMS=('J1','J5','J10','O10')
def stamp(p):
    return sha256(p.encode()).hexdigest()

def coefficient_check(meta,rev):
    assert len(meta)==17
    records={}
    for method in ARMS:
        rows=[v[method] for v in meta.values()]
        prior=[v['prior'] for v in rows]
        coef=[v['semantic'] for v in rows]
        gap=[]
        for a,b in zip(prior,coef,strict=True):
            assert .8<a<1.2 and abs(b)<.4
            direct=a*math.log(2)-1.8*abs(b)
            check=min(a*math.log(j)-2*abs(b)*(n-1)/n for n in range(2,11) for j in range(2,n+1))
            assert direct>1e-6 and abs(check-direct)<1e-12
            gap.append(round(check if rev else direct,10))
        records[method]=dict(folds=len(gap),min_prior=min(prior),max_prior=max(prior),
            min_semantic=min(coef),max_semantic=max(coef),negative=sum(b<0 for b in coef),
            max_abs_semantic=max(map(abs,coef)),min_gap=min(gap),positive_gaps=sum(v>1e-8 for v in gap))
    return records

def prepare(side,flags,keys,orders,rev):
    assert len(side)==len(flags)==len(keys)==len(orders)==480
    assert len({z[0] for z in keys})==480 and len({s[0] for s in side})==17
    split=[]
    for (p,row),bad,identity,prior in zip(side,flags,keys,orders,strict=True):
        uid,project,refs=identity
        assert project==p and len(row)==len(bad)==10
        keep=[j for j,t in enumerate(row) if j+1==t[-1]]
        assert [[j+1,row[j][0]] for j in keep]==refs
        old=prior['order']['unique']
        assert old['G']==keep
        missing=row[0][0] is None
        assert all((s[0] is None)==missing for s in row)
        if missing:
            blocks=[[j] for j in keep]
        elif rev:
            def key(j):
                return row[j][2],bad[j]
            blocks=[list(group) for _,group in groupby(sorted(keep,key=key),key)]
        else:
            bins=defaultdict(list)
            for j in keep:
                bins[row[j][2],bad[j]].append(j)
            blocks=[bins[z] for z in sorted(bins)]
        assert sum(blocks,[])==old['G0B']
        split.append((blocks,missing))
    assert sum(missing for blocks,missing in split)==2
    assert sum(len(b) for blocks,_ in split for b in blocks)==4798
    return split

def verify_labels(keys,labels,blocks):
    assert len(labels)==480 and len(blocks)==480
    total=Counter()
    for (uid,pr,refs),(other,p,_,y),(parts,missing) in zip(keys,labels,blocks,strict=True):
        assert uid==other and stamp(p)==pr and len(y)==10
        assert all(type(t) is int and 0<=t<=5 for t in y)
        total.update(y[j] for b in parts for j in b)
        if missing:
            assert all(v<2 for v in y)
    assert [total[i] for i in range(6)]==[1293,2958,131,196,188,32]

def inspect_one(parts,y,x,w,rev):
    """Return the exact rank bounds and the order at zero semantic contribution."""
    engine=replay if rev else fast
    order=[]
    found=None
    for block in parts:
        xs=[x[j] for j in block]
        table=engine.grid(xs,w)
        t=[y[j]>=4 for j in block]
        zero=[block[i] for i in engine.muted(table)]
        if any(t) and found is None:
            offset=len(order)
            n=len(t)
            start=1+offset
            end=1+offset+n-sum(t)
            lo,hi=engine.bounds(table,t)
            off=next(k for k,v in enumerate(zero,1) if y[v]>=4)
            assert 1<=lo<=off<=hi<=n+1-sum(t)
            found=(start,end,lo+offset,hi+offset,off+offset)
        order.extend(zero)
    assert sorted(order)==sorted(sum(parts,[]))
    return order,found

def numbers(ranks,rev):
    assert len(ranks)==144 and all(1<=j<=10 for j in ranks)
    if rev:
        z=Counter(ranks)
        return [sum((2520//j)*v for j,v in z.items()),z[1],sum(z[j] for j in range(1,6)),sum((j-1)*v for j,v in z.items())]
    return [sum(2520//j for j in ranks),ranks.count(1),sum(j<=5 for j in ranks),sum(ranks)-len(ranks)]

def totals(bounds,rev):
    assert len(bounds)==144
    cols=list(zip(*bounds,strict=True))
    assert len(cols)==5
    out={name:numbers(list(col),rev) for name,col in zip(('group_best','group_worst','best','worst','zero'),cols,strict=True)}
    for tag,k in [('group_',0),('',2)]:
        a,b=cols[k],cols[k+1]
        out[tag+'flexible']=sum(i!=j for i,j in zip(a,b))
        out[tag+'first_flexible']=sum(i==1<j for i,j in zip(a,b))
        out[tag+'five_flexible']=sum(i<=5<j for i,j in zip(a,b))
    return out

def check_total(measured,published):
    assert measured[1:]==published[1:4] and abs(measured[0]/(2520*144)-published[0])<5.1e-11

def public_pass(split,labels,meta,report,rev):
    intervals=[]
    for (parts,missing),(_,p,_,y) in zip(split,labels,strict=True):
        c=meta[p]['O10']
        muted,one=inspect_one(parts,y,[[] for _ in y],[c['prior'],c['semantic']],rev)
        assert muted==sum(parts,[])
        if one is not None:
            assert not missing and (one[2]==1)==(one[3]==1)
            intervals.append(one)
    out=totals(intervals,rev)
    base=report['coverage']['known']
    assert base['n']==144
    check_total(out['zero'],base['methods']['G0B'])
    assert out['first_flexible']==0
    assert out['best'][1]==base['methods']['O10'][1]==out['worst'][1]
    contrast=report['contrasts']['O10__G0B']['wtl']
    assert sum(contrast)==144 and contrast[0]+contrast[2]<=out['flexible']
    return dict(allocated=488,nonempty=480,eligible=144,unit=2520,counts=out,observed=contrast,
                coefficients=coefficient_check(meta,rev))
