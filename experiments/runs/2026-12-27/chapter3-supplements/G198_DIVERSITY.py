"""G198. Four label-blind permutations of an unchanged set of items.
slots and groups come from G195_FUSION.orders. family contains integer
similarity classes, numbered independently within each defect.
"""
from collections import defaultdict,Counter
from fractions import Fraction as Q
if not __debug__:raise RuntimeError('assertions required')
NAMES=['R0','T0','D0','TD']

def score(slots):
    best={}
    for cfg,j in slots:
        if cfg not in best or j<best[cfg]:best[cfg]=j
    return sum((Q(1,61+j)for j in best.values()),Q())

def derive(slots,groups,family):
    n=len(slots)
    assert n==len(groups)==len(family)<=30
    assert all(len(x)==2 and all(v in (0,1)for v in x)for x in groups)
    assert all(type(f)is int and f>=0 for f in family)
    merged=defaultdict(list)
    seen=set()
    for members,k in zip(slots,family,strict=True):
        assert 1<=len(members)==len({c for c,r in members})
        for c,r in members:
            assert type(c)is type(r)is int and c in range(3)and r in range(10)
            assert (c,r)not in seen
            seen.add((c,r))
        merged[k].extend(members)
    group_score={k:score(v)for k,v in merged.items()}
    raw=[score(v)for v in slots]
    risks=[tuple(x)for x in groups]
    first=sorted(range(n),key=lambda i:(risks[i],-raw[i],i))
    family_first=sorted(range(n),key=lambda i:(risks[i],-group_score[family[i]],-raw[i],i))
    def spread(ids):
        prior=Counter();level={}
        for i in ids:
            tag=risks[i],family[i]
            level[i]=prior[tag];prior[tag]+=1
        return sorted(ids,key=lambda i:(risks[i],level[i]))
    return dict(R0=first,T0=family_first,D0=spread(first),TD=spread(family_first))

def self_test():
    assert derive([],[],[])==dict.fromkeys(NAMES,[])
    assert score([[1,0],[1,1],[2,2]])==Q(1,61)+Q(1,63)
    flags=[[0,0]]*4+[[1,0]]
    slots=[[[0,0]],[[0,1]],[[1,2]],[[2,4]],[[2,8]]]
    r=derive(slots,flags,[1,2,2,4,4])
    assert r['R0']==[0,1,2,3,4]
    assert r['T0']==[1,2,0,3,4] and r['D0']==[0,1,3,2,4]
    assert r['TD']==[1,0,3,2,4]
    return True
if __name__=='__main__':print(self_test())
