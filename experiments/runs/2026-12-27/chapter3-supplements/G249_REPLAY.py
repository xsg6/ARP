"""Independent recount by fixed tied-rank multisets and matching."""
import math
from functools import lru_cache

if not __debug__:
    raise RuntimeError('assertions required')

def grid(features, weights):
    n=len(features)
    def key(pos,step):
        q=(step+1-n if weights[-1]>=0 else n-1-step)/n
        design=[-math.log(pos+1),*(t/1000000 for t in features[pos]),q]
        s=math.fsum(v*u for u,v in zip(design,weights,strict=True))
        return round(s*10**8),-pos
    return tuple(tuple(key(i,z) for z in range(2*n-1)) for i in range(n))

@lru_cache(None)
def partitions(n):
    assert 1<=n<=10
    if n==1:
        return ((0,),)
    out=[]
    for mask in range(1<<(n-1)):
        p=0
        row=[]
        for q in range(n):
            if q==n-1 or (1<<q)&mask:
                row.extend([p+q]*(q-p+1))
                p=q+1
        assert len(row)==n
        out.append(tuple(row))
    return tuple(out)

def capacity(tables, seats, boundary, behind):
    # Each row's permissible seats form a prefix (behind) or a suffix (ahead).
    # Nested neighborhoods have a maximum matching by ascending degree.
    degrees=[]
    for row in tables:
        if behind:
            d=sum(row[s]<boundary for s in seats)
        else:
            d=sum(row[s]>boundary for s in seats)
        degrees.append(d)
    matched=0
    for degree in sorted(degrees):
        if degree>matched:
            matched+=1
    return matched

def bounds(tab, target):
    yes=tuple(row for i,row in enumerate(tab) if target[i])
    no=tuple(row for i,row in enumerate(tab) if not target[i])
    a,b=len(yes),len(no)
    assert a
    if not b:
        return 1,1
    @lru_cache(None)
    def bottleneck(slots):
        # Minimum achievable maximum positive key for this ascending slot multiset.
        i=len(slots)-1
        if not i:
            return yes[0][slots[0]]
        return min(max(yes[i][s],bottleneck(slots[:k]+slots[k+1:]))
                   for k,s in enumerate(slots) if not k or slots[k-1]!=s)
    front,back=0,0
    for z in partitions(a+b):
        # Highest positive key for best rank. Other positives can take
        # the spare high slots so that non-targets receive the first b.
        peak=max(row[z[-1]] for row in yes)
        if front<b:
            front=max(front,capacity(no,z[:b],peak,True))
        if back<b:
            ceiling=bottleneck(z[:a])
            back=max(back,capacity(no,z[a:],ceiling,False))
    bottleneck.cache_clear()
    return b+1-front,1+back

def muted(tab):
    pairs=[(row[len(tab)-1],j) for j,row in enumerate(tab)]
    return [j for key,j in sorted(pairs,reverse=True)]
