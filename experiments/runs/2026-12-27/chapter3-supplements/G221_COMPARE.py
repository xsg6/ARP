"""Fixed G221 comparison. No training. No prediction from labels.
Requires the G211 metrics and their audit, and the G216 bounds package.
"""
import G211_METRICS as a,G211_CHECK as b,G216_TABLE as u
from fractions import Fraction as F
from collections import Counter
if not __debug__:raise RuntimeError("assertions required")
CONDITIONS=("raw","clean")
METHODS=("SD","AD","CD","VD","KD")
ARMS=("X10D","TD")+tuple(p+"_"+t for p in CONDITIONS for t in METHODS)
PRIMARY=[("X10D",t)for t in ARMS[2:]]
SENSITIVE=[("X10D",t)for t in ("TD","raw_AD","clean_AD")]
SCOPES=("FULL","ALIGNED","EXACT")


def verify_row(seq,line,rev=False):
    assert type(line)is list and len(line)==13
    n,plain,rounds,*extra=line
    assert type(n)is int and n==len(seq["slots"])==len(seq["family"])==len(seq["groups"])<=40
    assert plain==seq["orders"]["B0"] and rounds==seq["orders"]["TD"]
    for lst in line[1:]:
        assert type(lst)is list and sorted(lst)==list(range(n)) and all(type(i)is int for i in lst)
    fam=seq["family"];risk=list(map(tuple,seq["groups"]))
    for order in [rounds]+extra:
        if rev:
            assert [risk[i]for i in order]==sorted(risk)
            for tier in set(risk):
                q=[j for j in order if risk[j]==tier]
                stages=[sum(fam[j]==fam[i] for j in q[:k])for k,i in enumerate(q)]
                assert stages==sorted(stages)
        else:
            freq=Counter()
            steps=[]
            for i in order:
                key=(risk[i],fam[i])
                steps.append((risk[i],freq[key]))
                freq[key]+=1
            assert steps==sorted(steps)
    return dict(zip(ARMS[2:],extra,strict=True))


def check(index,frozen,rev):
    assert set(frozen)==set(a.BENCH)
    out={}
    for d,lines in zip(a.BENCH,index,strict=True):
        out[d]=[verify_row(z,x,rev) for z,x in zip(frozen[d],lines,strict=True)]
        if rev:assert out[d]==[verify_row(z,x)for z,x in zip(frozen[d],lines,strict=True)]
    return out


def mixed(assigned,new):
    res={s:{}for s in SCOPES}
    for d in a.BENCH:
        lookup={}
        rows=assigned["FULL"][d]
        for p,add in zip(rows,new[d],strict=True):
            base={k:p["orders"][k] for k in ARMS[:2]}
            row=dict(p,orders={**base,**add})
            assert id(p)not in lookup
            lookup[id(p)]=row
        for name in SCOPES:
            items=assigned[name][d]
            assert len(set(map(id,items)))==len(items)
            out=res[name][d]=[lookup[id(t)]for t in items]
            a.checked(out,ARMS)
    return res


def validate(p,reference,old):
    assert all(p['cost']==v['cost'] and p['allocated']==v['allocated']for v in [old,*reference.values()])
    for name in ARMS:
        if name in ARMS[:2]:prior,k=old,name
        else:
            s,k=name.split('_')
            prior=reference[s]
        for tag in a.VIEWS:assert p["metrics"][tag][name]==prior["metrics"][tag][k]
        assert p["concordance"][name]==prior["concordance"][k]


def adjust(scores,saved,rev):
    family={}
    for data in (scores,saved):
        for d,v in data['panels'].items():
            for key,test in v["comparisons"].items():
                name=d+'_'+key
                assert name not in family
                family[name]=F(*test["p"])
    assert len(family)==96
    return b.adjustment(family) if rev else a.holm(family)


def analyze(rows,old,refs,stats,sensitivity,rev,stop=lambda:None):
    method=b if rev else a
    contrasts={}
    boundaries={}
    for level in SCOPES:
        stop()
        scores=method.compute(rows[level],ARMS,PRIMARY if level=="FULL"else [])
        if level=="FULL":
            assert len(scores["combined"])==60 and len(scores["primary"])==20
            contrasts=dict(methods=list(ARMS),joint=adjust(scores,old[level],rev),
                 primary=scores["primary"],combined=scores["combined"],
                 tests={d:table['comparisons']for d,table in scores['panels'].items()})
        bands=boundaries[level]={}
        for d,pan in scores["panels"].items():
            stop()
            earlier=old[level]["panels"][d]
            validate(pan,{t:q[level]['panels'][d]for t,q in refs.items()},earlier)
            z=u.panel(rows[level][d],SENSITIVE,pan,stats[level][d],rev)
            baseline=sensitivity["panels"][level][d]
            assert z["population"]==baseline["population"]
            assert z["pairs"]["X10D__TD"]==baseline["pairs"]["X10D__TD"]
            for arm in ("X10D","TD"):assert z["preceding"][arm]==baseline["preceding"][arm]
            bands[d]=z
    return dict(contrasts=contrasts,bounds=boundaries)


def demo():
    seq=dict(slots=[[],[],[]],family=[0,0,2],groups=[[0,0],[0,0],[0,0]],orders=dict(B0=[0,1,2],TD=[0,2,1]))
    masks=[3,[0,1,2],[0,2,1]]+[[2,0,1]for _ in range(10)]
    assert verify_row(seq,masks,True)==verify_row(seq,masks)
    for bad in [[0,1,2],[0,0,2],[2,0,True],[0,2,3]]:
        for rev in (False,True):
            try:verify_row(seq,masks[:-1]+[bad],rev)
            except AssertionError:pass
            else:raise AssertionError("non-permutation or round mismatch")
    return True
