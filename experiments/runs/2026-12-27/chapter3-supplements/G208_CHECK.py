"""G208. Auditing coverage by direct prefix scanning."""
from fractions import Fraction as F
from random import Random
from itertools import product
from collections import defaultdict
if not __debug__:raise RuntimeError("use assertions")


def ratio(a,b):
    if not b:return None
    f=F(a,b)
    return [f.numerator,f.denominator]


def view(rows,quota):
    n=used=0
    hits=[[],[]]
    for _,_,streams in rows:
        line="".join(x[:k] for x,k in zip(streams,quota,strict=True))
        n+=len(line)
        used+=len(line)-line.count("m")
        hits[0].append(bool(set(line)&set("as")))
        hits[1].append("a" in line)
    return [n,used,*map(sum,hits)],hits


def compare(x,y,rows):
    cells=[0]*4
    sub=[0]*4
    psets=defaultdict(list)
    n=len(x)
    for i,j,(group,origin,parts) in zip(x,y,rows,strict=True):
        k=3-2*i-j
        cells[k]+=1
        psets[group].append(int(i)-int(j))
        if not origin and all(u.count("m")==0 and len(u)==10 for u in parts):
            sub[k]+=1
    both,win,loss,none=cells
    # Second binomial tail implementation.
    m=win+loss
    mass=F(1,2**m)
    total=F()
    for r in range(m+1):
        if abs(2*r-m)>=abs(win-loss): total+=mass
        mass=mass*(m-r)/(r+1)
    rng=Random(20261229)
    cap=both+win
    end=cap+loss
    choose=rng.random
    reps=[]
    for _ in range(10000):
        s=0
        for j in range(n):
            u=choose()*n
            if both<=u<cap:s+=1
            if cap<=u<end:s-=1
        reps.append(s)
    reps.sort()
    vals=[]
    means=[]
    for key,values in psets.items():
        means.append(F(sum(values),len(values)))
        if len(psets)>1:
            rest=[v for k,g in psets.items() if k!=key for v in g]
            vals.append(F(sum(rest),len(rest)))
    def fr(v):return [v.numerator,v.denominator]
    return dict(cells=cells,strict_cells=sub,n=n,delta=ratio(sum(x)-sum(y),n),
                strict_delta=ratio(sub[1]-sub[2],sum(sub)),groups=len(psets),
                equal=fr(sum(means)/len(means)),p=fr(total),
                ci=[ratio(reps[j],n) for j in (249,9749)],
                omit=[fr(min(vals)),fr(max(vals))] if vals else None)


def holm(v):
    ans={}
    for k,x in v.items():
        largest=max(p*sum(t>=p for t in v.values()) for p in v.values() if p<=x)
        ans[k]=ratio(min(largest,F(1)),1)
    return ans


def run(groups):
    data={}
    ps={}
    for d,rows in groups.items():
        quotas=[q for q in product(range(11),repeat=4) if sum(q)==10]
        budgets=[view(rows,q)[0] for q in quotas]
        bal=[]
        for n in (10,20,30,40):
            allocations=[0]*4
            for i in range(n):
                allocations[i%4]+=1
            bal.append(view(rows,allocations)[0])
        features={k:view(rows,s)[1] for k,s in zip("RFAD",[(10,0,0,0),(0,10,0,0),(5,5,0,0),(3,3,2,2)])}
        tests={}
        masks={}
        for j,tag in enumerate(("known","auto")):
            hist=[0]*16
            for _,_,v in rows:
                bits="".join("1" if ("a" in t or j==0 and "s" in t) else "0" for t in reversed(v))
                hist[int(bits,2)]+=1
            assert sum(hist)==len(rows) and sum(hist[1:])==bal[-1][2+j]
            masks[tag]=hist
            for mix,base in product("AD","RF"):
                key=mix+"_"+base+"_"+tag
                x=tests[key]=compare(features[mix][j],features[base][j],rows)
                ps[d+"_"+key]=F(*x["p"])
        counts={sum(e["strict_cells"]) for e in tests.values()}
        assert len(counts)==1
        orig=[sum(row[1]==j for row in rows) for j in range(5)]
        data[d]=dict(n=len(rows),complete=counts.pop(),original=orig,masks=masks,quotas=budgets,balanced=bal,tests=tests)
    return dict(panels=data,seed=20261229,draws=10000,primary=holm({k:p for k,p in ps.items() if k[:9]=="defects4j"}),combined=holm(ps))
