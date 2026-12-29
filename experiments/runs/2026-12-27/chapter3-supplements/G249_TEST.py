"""Small all-weak-order checks for G249 and G250. Synthetic inputs only."""
from itertools import product
import math, random
import G249_BOUNDS as first
import G249_REPLAY as second

if not __debug__:
    raise RuntimeError('assertions required')

def brute(x, w):
    n=len(x)
    out=set()
    for m in range(1,n+1):
        for v in product(range(m),repeat=n):
            if len(set(v))!=m:
                continue
            def value(i):
                z=(sum(j<v[i] for j in v)-sum(j>v[i] for j in v))/n
                terms=[-math.log(i+1)]+[t/1e6 for t in x[i]]+[z]
                return -round(math.fsum(a*b for a,b in zip(terms,w,strict=True))*1e8)
            out.add(tuple(sorted(range(n),key=value)))
    return out

def check(x,w,masks,small):
    n=len(x)
    p,q=first.grid(x,w),second.grid(x,w)
    assert first.muted(p)==second.muted(q)
    assert p==tuple(tuple(16*a+b for a,b in row) for row in q)
    if small:
        perms=brute(x,w)
        assert tuple(first.muted(p)) in perms
    tested=0
    for mask in masks:
        y=[(mask>>i)&1 for i in range(n)]
        a=first.bounds(p,y)
        b=second.bounds(q,y)
        assert 1<=a[0]<=a[1]<=n and a==b
        if small:
            hits=[next(j for j,k in enumerate(z,1) if y[k]) for z in perms]
            assert a==(min(hits),max(hits))
        tested+=1
    return tested

def verify():
    rnd=random.Random(20261229)
    def static(n):
        return [[rnd.randint(-1000000,1000000) for _ in range(12)] for _ in range(n)]
    def full():
        return [rnd.randint(-4,8)/7 for _ in range(14)]
    count=0
    for n in range(1,6):
        for x,w in [([[]]*n,[1.,0.]),([[]]*n,[1.,.6]),([[]]*n,[1.,-.4]),
                   ([[]]*n,[0.,-.000000006]),([[]]*n,[0.,0.]),(static(n),full()),(static(n),full())]:
            count+=check(x,w,range(1,1<<n),True)
    assert count==399
    for n in range(6,11):
        for _ in range(2):
            count+=check(static(n),full(),[1,1<<(n-1),(1<<n)-1,(1<<n)-2,rnd.randint(1,(1<<n)-1)],False)
    assert count==449
    for w in ([1.,.2633],[.9,-.26],[1.,0.]):
        a=first.grid([[] for _ in range(10)],w)
        assert a[0][0]>max(row[-1] for row in a[1:])
    return count

if __name__=='__main__':
    print('synthetic cases',verify())
