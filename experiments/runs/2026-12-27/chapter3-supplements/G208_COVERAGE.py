"""Coverage of known and automatic targets in fixed source prefixes.
Each input item contains anonymized project, original-agreement class,
and per-position strings of asnufm grades in R,F,L,B source order.
No labels are transferred. Public output has no identifiers or positions.
"""
from fractions import Fraction as F
from itertools import product
from collections import Counter,defaultdict
from math import comb
from random import Random

if not __debug__:
    raise RuntimeError("assertions required")
DATA=("defects4j","gitbugjava","humanevaljava")
SPEC={"R":(10,0,0,0),"F":(0,10,0,0),"A":(5,5,0,0),"D":(3,3,2,2)}
QUOTAS=[(r,f,l,10-r-f-l) for r in range(11) for f in range(11-r) for l in range(11-r-f)]
BALANCED=[tuple(q+(i<t) for i in range(4)) for q,t in (divmod(j,4) for j in (10,20,30,40))]
assert len(QUOTAS)==len(set(QUOTAS))==286 and BALANCED[0]==SPEC["D"]
METRICS={"known":"as","auto":"a"}
SEED=20261229
DRAWS=10000


def q(x):
    return [x.numerator,x.denominator]


def earliest(x):
    assert len(x) in (0,10) and set(x)<=set("asnumf")
    return tuple(next((j for j,y in enumerate(x,1) if y in marks),11)
                 for marks in METRICS.values())


def describe(parts):
    assert len(parts)==4
    hits=[earliest(seq) for seq in parts]
    return hits,[[[min(j,len(seq)), sum(c!="m" for c in seq[:j])] for j in range(11)]
                 for seq in parts]


def response(info,quota):
    m,z=info
    return [sum(z[i][j][k] for i,j in enumerate(quota)) for k in range(2)] + [
        int(any(m[i][k]<=j for i,j in enumerate(quota))) for k in range(2)]


def budget(info,quota):
    return [sum(x) for x in zip(*(response(e,quota) for e in info),strict=True)]


def paired(a,b):
    assert len(a)==len(b)
    w=sum(x>y for x,y in zip(a,b))
    l=sum(y>x for x,y in zip(a,b))
    h=sum(x*y for x,y in zip(a,b))
    return [h,w,l,len(a)-h-w-l]


def detail(a,b,projects):
    n=len(a)
    assert n==len(b)==len(projects)>0
    h,w,l,z=paired(a,b)
    p=min(F(1),F(2*sum(comb(w+l,i) for i in range(min(w,l)+1)),2**(w+l)))
    rng=Random(SEED)
    # Draw n paired defects, resampling the four joint outcome categories.
    dist=sorted(sum(rng.choices((0,1,-1,0),cum_weights=(h,h+w,h+w+l,n),k=n))
                for _ in range(DRAWS))
    sums=Counter()
    totals=Counter(projects)
    for x,y,k in zip(a,b,projects,strict=True):
        sums[k]+=x-y
    equal=sum(F(sums[k],cnt) for k,cnt in totals.items())/len(totals)
    omit=[F(w-l-sums[k],n-cnt) for k,cnt in totals.items() if n>cnt]
    return dict(n=n,cells=[h,w,l,z],delta=q(F(w-l,n)),p=q(p),
                ci=[q(F(dist[i],n)) for i in (249,9749)],groups=len(totals),equal=q(equal),
                omit=[q(min(omit)),q(max(omit))] if omit else None)


def holm(ps):
    values={}
    last=F(0)
    for i,k in enumerate(sorted(ps,key=ps.get)):
        last=max(last,min(F(1),ps[k]*(len(ps)-i)))
        values[k]=q(last)
    return values


def panel(rows):
    info=[describe(row[2]) for row in rows]
    projects=[p for p,_,_ in rows]
    seen=Counter(t for _,t,_ in rows)
    assert set(seen)<=set(range(5))
    full=[i for i,(_,t,parts) in enumerate(rows)
          if t==0 and all(len(v)==10 and "m" not in v for v in parts)]
    hist={}
    totals={}
    for j,metric in enumerate(METRICS):
        ways=Counter(sum((v[j]<=10)<<i for i,v in enumerate(x)) for x,_ in info)
        hist[metric]=[ways[x] for x in range(16)]
        for mix,control in product(("A","D"),("R","F")):
            a,b=([response(t,SPEC[k])[j+2] for t in info] for k in (mix,control))
            cells=paired([a[i] for i in full],[b[i] for i in full])
            rec=detail(a,b,projects)
            rec["strict_cells"]=cells
            rec["strict_delta"]=q(F(cells[1]-cells[2],len(full))) if full else None
            totals[mix+"_"+control+"_"+metric]=rec
    return dict(n=len(rows),complete=len(full),original=[seen[i] for i in range(5)],
                masks=hist,quotas=[budget(info,z) for z in QUOTAS],
                balanced=[budget(info,z) for z in BALANCED],tests=totals)


def run(panels):
    assert set(panels)==set(DATA)
    stats={k:panel(panels[k]) for k in DATA}
    ps={k+"_"+j:F(*v["p"]) for k,g in stats.items() for j,v in g["tests"].items()}
    assert len(ps)==24
    return dict(panels=stats,primary=holm({k:p for k,p in ps.items() if k.startswith("defects4j_")}),
                combined=holm(ps),seed=SEED,draws=DRAWS)
