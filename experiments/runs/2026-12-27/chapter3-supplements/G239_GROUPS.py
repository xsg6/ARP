"""G239. Rank only within a risk tier and round. No outcome information."""
from collections import Counter,defaultdict
from fractions import Fraction
from itertools import groupby
from math import lcm
if not __debug__:raise RuntimeError('assertions required')
ARMS=('TD','R4','S2','R2')

def check(row):
    slots=row['slots'];groups=row['groups'];ids=row['family'];td=row['orders']['TD']
    n=len(td)
    assert 0<=n<=40 and sorted(td)==list(range(n))
    assert len(slots)==len(groups)==len(ids)==n
    allpos=[]
    for i,g in enumerate(groups):
        assert len(g)==2 and all(type(x)is int and x in (0,1)for x in g)
        assert type(ids[i])is int and ids[i]==ids.index(ids[i])
        assert slots[i]
        for c,k in slots[i]:
            assert type(c)is int and 0<=c<4 and type(k)is int and 0<=k<10
            allpos.append((c,k))
    assert len(allpos)==len(set(allpos))
    assert all(sorted(k for j,k in allpos if j==c)in ([],list(range(10))) for c in range(4))
    return slots,groups,ids,td

def clock(order,groups,ids):
    turn=Counter();out=[]
    for j in order:
        p=tuple(groups[j]);k=(p,ids[j])
        out.append((p,turn[k]));turn[k]+=1
    assert sorted(out)==out
    return out

def schedule(row):
    slots,groups,ids,td=check(row)
    earliest=defaultdict(dict)
    for j,occ in enumerate(slots):
        b=earliest[ids[j]]
        for c,k in occ:b[c]=min(k+1,b.get(c,11))
    ticks=clock(td,groups,ids)
    out={}
    for label in ARMS:
        weight=60 if label in ('S2','TD')else 0
        scores={}
        for g,by in earliest.items():
            rs=list(by.values())
            if label.endswith('2'):
                rs=([by[0]]if 0 in by else[])+([min(r for c,r in by.items()if c)]if set(by)-{0}else[])
            scores[g]=sum(Fraction(1,r+weight)for r in rs)
        out[label]=[td[q]for q in sorted(range(len(td)),key=lambda q:(ticks[q],-scores[ids[td[q]]]))]
    return out

def independent(row):
    slots,groups,ids,td=check(row)
    slots_by_key=defaultdict(list)
    for j in td:
        k=(tuple(groups[j]),ids[j]);slots_by_key[k].append(j)
    tier=defaultdict(list)
    for (g,_),s in slots_by_key.items():
        for r,j in enumerate(s):tier[g,r].append(j)
    def count(j,offset,collapse):
        den=lcm(*range(1+offset,11+offset));best=[0]*4
        for k in reversed(range(len(slots))):
            if ids[k]!=ids[j]:continue
            for c,r in reversed(slots[k]):
                assert den%(r+1+offset)==0
                best[c]=max(best[c],den//(r+1+offset))
        return best[0]+(max(best[1:])if collapse else sum(best[1:]))
    orders={k:[]for k in ARMS}
    for item,pad in [('R4',0),('R2',0),('TD',60),('S2',60)]:
        for time,part in sorted(tier.items()):
            orders[item].extend(sorted(part,key=lambda j:(-count(j,pad,item in ('S2','R2')),td.index(j))))
    return orders

def verify(row,out):
    slots,groups,ids,td=check(row)
    assert set(out)==set(ARMS)and out['TD']==td
    base=clock(td,groups,ids)
    ends=[i for i in range(1,len(td)+1)if i==len(td)or base[i]!=base[i-1]]
    for name,order in out.items():
        assert sorted(order)==sorted(td)
        assert clock(order,groups,ids)==base
        for i in ends:assert set(order[:i])==set(td[:i])
        for j in td:
            assert base[td.index(j)]==base[order.index(j)]
    return len(ends)

def demo():
    empty=dict(slots=[],family=[],groups=[],orders=dict(TD=[]))
    assert schedule(empty)==independent(empty) and verify(empty,schedule(empty))==0
    # A high first position competes with mediocre cross-source support.
    seats=[[[0,0]],[[1,7],[2,7],[3,7]],[[0,1]],[[0,2]],[[1,0]],[[2,0]]]
    used={tuple(x)for g in seats for x in g}
    seats.append([[c,r]for r in range(10)for c in range(4)if (c,r)not in used])
    row=dict(slots=seats,groups=[[0,0]]*4+[[1,1]]*3,family=[0,1,0,3,4,4,6],
             orders=dict(TD=[1,0,3,2,6,4,5]))
    a=schedule(row)
    assert a==independent(row) and verify(row,a)==4
    assert a['R4'][:4]==[0,1,3,2] and a['S2'][:4]==[0,3,1,2]
    assert a['R2'][:4]==[0,3,1,2]
    bad=dict(a,R2=[0,2,1,3,6,4,5])
    try:verify(row,bad)
    except AssertionError:pass
    else:raise AssertionError('crossed rounds')
    return True
if __name__=='__main__':print(demo())
