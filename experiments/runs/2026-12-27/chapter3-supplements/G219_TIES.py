"""G219. Gauge first-choice dependence on tie breaks for raw selectors."""
from fractions import Fraction as F
from collections import Counter
if not __debug__:raise RuntimeError("assertions required")
TARGETS={"known":"as","passed":"asnu"}
METHODS=("H","S","A","C","V","K")
PAIRS=[("TD",k+"D")for k in "SACVK"]


def expected(rows):
    out={}
    for k in METHODS:
        indices=[p['ties'][k]for p in rows]
        body=out[k]={"nonempty":sum(map(bool,indices)),"tied":sum(len(v)>1 for v in indices)}
        for tag,symbols in TARGETS.items():
            lo=hi=point=0;value=F()
            for p in rows:
                top=p['ties'][k]
                if not top:
                    assert not p['known']
                    continue
                assert len(top)==len(set(top))and p["orders"][k][0]in top
                n=sum(p['known'][i]in symbols for i in top)
                point+=int(p['known'][p["orders"][k][0]] in symbols)
                lo+=int(n==len(top));hi+=int(n>0)
                value+=F(n,len(top))
            assert lo<=point<=hi and lo<=value<=hi
            body[tag]=dict(certain=lo,possible=hi,observed=point,expected=[value.numerator,value.denominator])
    return out


def alternative(rows):
    # Histogram over counts in tied head groups.
    tables={k:Counter()for k in METHODS}
    order=("known","passed")
    for p in reversed(rows):
        seq=p["known"]
        targets=[{j for j,q in enumerate(seq)if q in TARGETS[k]}for k in order]
        for k in METHODS:
            ix=p["orders"][k]
            assert sorted(ix)==list(range(len(seq)))
            points=set(p["ties"][k])
            assert points<=set(ix) and len(points)==len(p["ties"][k])
            if not seq:
                assert not points
                continue
            assert ix[0]in points
            tables[k][len(points),tuple(len(g&points)for g in targets),tuple(ix[0]in g for g in targets)]+=1
    result={}
    for k,t in tables.items():
        z=result[k]=dict(nonempty=sum(t.values()),tied=sum(v for (n,_,_),v in t.items()if n>=2))
        for i,key in enumerate(order):
            best=sum(v for (n,a,b),v in t.items()if a[i])
            worst=sum(v for (n,a,b),v in t.items()if a[i]==n)
            hit=sum(v for (n,a,b),v in t.items()if b[i])
            f=sum((F(a[i]*v,n)for (n,a,b),v in t.items()),F())
            z[key]=dict(possible=best,certain=worst,observed=hit,expected=[f.numerator,f.denominator])
    return result


def demo():
    rows=[]
    for t in ("","auf","sf","nmuu","f"):
        rows.append(dict(known=t,orders={k:list(reversed(range(len(t))))for k in METHODS},
            ties={k:list(range(len(t)))for k in METHODS}))
    u=alternative(rows)
    assert u==expected(rows) and u["H"]["known"]["expected"]==[5,6]
    assert u["A"]["passed"]["expected"]==[23,12]
    return True
