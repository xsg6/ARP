"""G207. Validate and export only the aggregated, prespecified G203 tables.
No network or per-candidate input. files(summary) returns UTF-8 CSV bytes.
"""
import csv
import io
import math
from fractions import Fraction as F

if not __debug__:
    raise RuntimeError("assertions required")

UNIT = math.lcm(*range(1,31))
VIEWS = ("known", "strict", "automatic", "passed")
MODES = ("PS","P0","P1","P5","P10","PW","PC","PN")
NAMES = ("B","R0","I0","T0","D0","TD","FFT") + tuple(
    m+s for m in MODES for s in ("","D"))
MAIN = [("P10D", b) for b in ("P1D","P0D","PSD","TD","I0","R0")]
DESC = [("P10D", b) for b in ("P5D","PWD","PCD","PND","P10")] + [
    ("P10", b) for b in ("P1","P0","PS","T0")]
SPREAD = [(m+"D", m) for m in MODES]
SETS = {
    "defects4j": (488,478,12338,(171,171,151,231),((171,8320),(28,189))),
    "gitbugjava": (90,90,2249,(19,19,17,30),((19,869),(6,32))),
    "humanevaljava": (162,162,3854,(135,135,114,144),((132,7864),(4,21))),
}
SIZES = {"METHODS":276, "CURVES":2070, "PAIRS":36, "DESCRIPTIVE":102, "SCOPE":3}


def num(i):
    assert type(i) is int and 0 <= i <= 2**63-1
    return i


def fraction(t):
    a,b=t
    assert type(a) is type(b) is int and b>0
    return F(a,b)


def fmt(v):
    assert type(v) is F
    return format(float(v),".15g")


def ci(pair):
    x,y=map(fraction,pair)
    assert -1 <= x <= y <= 1
    return [fmt(x),fmt(y)]


def test_ps(ps, corrected):
    assert set(ps)==set(corrected)
    for k,p in ps.items():
        q=max(v*sum(t>=v for t in ps.values()) for v in ps.values() if v<=p)
        assert fraction(corrected[k])==min(q,F(1))


def profile(r,n,cost):
    curve=list(map(num,r["curve"]))
    assert len(curve)==30 and curve==sorted(curve)
    v=num(r["n"])
    assert 0<v==curve[-1]<=cost[0]
    counts=[x-y for x,y in zip(curve,[0]+curve[:-1])]
    limits=[a-b for a,b in zip(cost,[0]+cost[:-1])]
    assert all(x<=cap for x,cap in zip(counts,limits))
    hits=list(map(num,r["hits"]))
    assert hits==[curve[i] for i in (0,2,4,9)]
    rr=sum(x*(UNIT//j) for j,x in enumerate(counts,1))
    assert rr==num(r["sum_rr_units"])
    assert fraction(r["mrr"])==F(rr,v*UNIT)
    assert fraction(r["full_mrr"])==F(rr,n*UNIT)
    before=num(r["before"])
    assert before==sum(j*x for j,x in enumerate(counts))
    kept=num(r["selected10"])
    assert hits[-1]<=kept<=min(cost[9],sum((10-j)*x for j,x in enumerate(counts[:10])))
    return [v,fmt(F(rr,v*UNIT)),fmt(F(rr,n*UNIT)),*hits,before,kept]


def compare(data,a,b,metric,record,main):
    left,right=(data["metrics"]["known"][k] for k in (a,b))
    n=num(record["n"])
    w,t,l=map(num,record["wtl"])
    assert w+t+l==n
    if metric=="mrr":
        assert n==left["n"]==right["n"]
        diff=fraction(left["mrr"])-fraction(right["mrr"])
        assert F(w,870)-F(29*l,30)<=diff*n<=F(29*w,30)-F(l,870)
    else:
        assert metric=="top10" and n==data["allocated"]
        assert 0<=left["hits"][3]-w==right["hits"][3]-l<=t
        diff=F(w-l,n)
    assert diff==fraction(record["delta"])
    base=[a,b,metric,n,w,t,l,fmt(diff)]
    if not main:
        return base
    p=fraction(record["p"])
    assert p==min(F(1),F(sum(math.comb(w+l,i)*2 for i in range(min(w,l)+1)),2**(w+l)))
    proj=record["projects"]
    k=num(proj["count"])
    signs=list(map(num,proj["group_wtl"]))
    assert 1<=k<=n and sum(signs)==k
    equal=fraction(proj["equal"])
    assert -1<=equal<=1
    if k==1:
        assert equal==diff and proj["leave_out"] is None
        deletion=["",""]
    else:
        deletion=ci(proj["leave_out"])
        assert fraction(proj["leave_out"][0])<=diff<=fraction(proj["leave_out"][1])
    return base+ci(record["interval"])+[fmt(p),k,fmt(equal),*signs,*deletion]


def export(rows):
    assert set(rows)==set(SIZES)
    out={}
    for name,table in rows.items():
        assert len(table)==1+SIZES[name]
        assert len(table[0])==len(set(table[0])) and all(len(r)==len(table[0]) for r in table)
        assert all(type(u) in (str,int) for r in table for u in r)
        stream=io.StringIO(newline="")
        csv.writer(stream,lineterminator="\n").writerows(table)
        b=stream.getvalue().encode("utf-8-sig")
        assert list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))==[list(map(str,r)) for r in table]
        out["G203_"+name+".csv"]=b
    return out


def files(doc, expected=SETS):
    assert doc["unit"]==UNIT and doc["draws"]==10000 and doc["seed"]==20261229
    assert set(doc["panels"])==set(expected)==set(SETS)
    pair="benchmark method comparator metric n wins ties losses delta "
    rows={
        "SCOPE":["benchmark allocated nonempty candidates budget10 n_known n_strict n_auto n_passed".split()],
        "METHODS":[("benchmark method target n mrr full_mrr top1 top3 top5 top10 before selected10 "
                    "all_n all_pairs all_ordered all_macro passed_n passed_pairs passed_ordered passed_macro").split()],
        "CURVES":["benchmark method k evaluations known strict automatic passed".split()],
        "PAIRS":[(pair+"ci_low ci_high p project_n equal_project up equal down omit_low omit_high holm12 holm36").split()],
        "DESCRIPTIVE":[(pair+"contrast").split()]}
    ps={}
    for d in SETS:
        data=doc["panels"][d]
        n,nonempty,candidates,required,pair_counts=expected[d]
        cost=list(map(num,data["cost"]))
        assert data["allocated"]==n and len(cost)==30 and (cost[0],cost[29])==(nonempty,candidates)
        diffs=[j-i for i,j in zip([0]+cost[:-1],cost)]
        assert diffs==sorted(diffs,reverse=True) and min(diffs)>=0
        views=data["metrics"]
        assert set(views)==set(VIEWS)
        assert all(set(group)==set(NAMES) for group in views.values())
        assert set(data["concordance"])==set(NAMES)
        rows["SCOPE"].append([d,n,nonempty,candidates,cost[9],*required])
        for a in NAMES:
            prop=[]
            for cat,count in zip(("all","pass_only"),pair_counts):
                entry=data["concordance"][a][cat]
                h,j,i=[num(entry[t]) for t in ("n","pairs","ordered")]
                assert (h,j)==count and 0<h<=j and 0<=i<=j
                assert 0<=fraction(entry["macro"])<=1
                prop.extend([h,j,i,fmt(fraction(entry["macro"]))])
            for tag,y in zip(VIEWS,required):
                item=views[tag][a]
                assert item["n"]==y
                rec=profile(item,n,cost)
                rows["METHODS"].append([d,a,tag,*rec,*(prop if tag=="known" else [""]*8)])
                if a in MODES:
                    assert item["hits"][0]==views[tag][a+"D"]["hits"][0]
            for i in range(30):
                cnt=[views[tag][a]["curve"][i] for tag in VIEWS]
                assert max(cnt)<=cnt[3] and max(cnt[1:3])<=cnt[0]
                rows["CURVES"].append([d,a,i+1,cost[i],*cnt])
        for tag,pairs in [("comparisons",MAIN),("description",DESC),("spread",SPREAD)]:
            group=data[tag]
            metrics=("mrr","top10")
            if tag=="spread":
                assert set(group)==set(MODES) and all(set(g)==set(metrics) for g in group.values())
            else:
                assert set(group)=={"__".join((a,b,m)) for a,b in pairs for m in metrics}
            for a,b in pairs:
                for m in metrics:
                    k="__".join((a,b,m))
                    v=group[b][m] if tag=="spread" else group[k]
                    if tag=="spread" and (a,b) in DESC:
                        assert v==data["description"][k]
                    rec=compare(data,a,b,m,v,tag=="comparisons")
                    if tag=="comparisons":
                        key=d+"_"+k
                        ps[key]=fraction(v["p"])
                        p1=fmt(fraction(doc["primary"][key])) if d=="defects4j" else ""
                        p2=fmt(fraction(doc["combined"][key]))
                        rows["PAIRS"].append([d,*rec,p1,p2])
                    else:
                        rows["DESCRIPTIVE"].append([d,*rec,tag])
    test_ps(ps,doc["combined"])
    test_ps({k:v for k,v in ps.items() if k.startswith("defects4j_")},doc["primary"])
    return export(rows)
