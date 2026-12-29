"""G240 - generator identity controls, unconditional on any execution data."""
from fractions import Fraction
from collections import defaultdict
from itertools import groupby
from math import lcm
import G239_GROUPS as prev
if not __debug__:raise RuntimeError('assertions required')
SCHEMES={'R2':(0,False),'R4':(None,False),'F2':(1,False),'L2':(2,False),
         'B2':(3,False),'R2B':(0,True),'R4B':(None,True)}
NEW=tuple(k for k in SCHEMES if k not in prev.ARMS)
UNIT=lcm(*range(1,11))

def compute(row):
    slots,tier,group,td=prev.check(row)
    clock=prev.clock(td,tier,group)
    source=defaultdict(list)
    for j,rr in enumerate(slots):source[group[j]].extend(rr)
    out={}
    for arm,(alone,base)in SCHEMES.items():
        val={}
        for g,occ in source.items():
            ranks={}
            for c,k in occ:
                b=c if alone is None else int(c==alone)
                ranks[b]=min(ranks.get(b,11),k+1)
            val[g]=sum(Fraction(1,k)for k in ranks.values())
        order=sorted(range(len(td)),key=lambda x:(clock[x],-val[group[td[x]]],td[x]if base else x))
        out[arm]=[td[x]for x in order]
    return out

def independent(row):
    slots,tier,group,td=prev.check(row)
    weights=defaultdict(lambda:[0]*4)
    for j in reversed(range(len(td))):
        for c,r in slots[j][::-1]:
            z=weights[group[j]]
            z[c]=max(z[c],UNIT//(r+1))
    schedule=defaultdict(list)
    for j in td:
        r=sum(tier[k]==tier[j] and group[k]==group[j]for k in td[:td.index(j)])
        schedule[tuple(tier[j]),r].append(j)
    out={k:[]for k in SCHEMES}
    for block in sorted(schedule):
        for arm in out:
            entries=[]
            for j in schedule[block]:
                a,b,c,d=weights[group[j]]
                v={'R2':a+max(b,c,d),'F2':b+max(a,c,d),'L2':c+max(a,b,d),
                   'B2':d+max(a,b,c),'R4':a+b+c+d}[arm[:2]]
                entries.append((-v,j if arm.endswith('B')else td.index(j),j))
            out[arm].extend(item[-1]for item in sorted(entries))
    return out

def valid(row,old,new):
    slots,tier,group,td=prev.check(row)
    assert row['orders']['B']==list(range(len(td)))
    assert new['R2']==old['R2'] and new['R4']==old['R4']
    assert old['TD']==td and set(new)==set(SCHEMES)
    timeline=prev.clock(td,tier,group)
    for v in new.values():
        assert sorted(v)==sorted(td) and prev.clock(v,tier,group)==timeline
        assert all(timeline[j]==timeline[td.index(i)]for j,i in enumerate(v))
        for r in range(1,len(td)+1):
            if r==len(td) or timeline[r]!=timeline[r-1]:assert set(v[:r])==set(td[:r])

def test():
    assert prev.demo()
    slots=[[[0,0]],[[0,1],[1,1]],[[1,0],[2,0],[3,0]]]
    seen={tuple(t)for r in slots for t in r}
    slots.append([[c,r]for c in range(4)for r in range(10)if(c,r)not in seen])
    # TD may place an otherwise tied group first because it has more support.
    row=dict(slots=slots,groups=[[0,0]]*3+[[1,0]],family=[0,1,2,3],
             orders=dict(TD=[2,1,0,3],B=[0,1,2,3]))
    z=compute(row)
    assert z==independent(row)
    valid(row,prev.schedule(row),z)
    assert z['R2']==[2,1,0,3] and z['R2B']==[0,1,2,3]
    assert z['R4']==[2,1,0,3] and z['R4B']==[2,0,1,3]
    assert z['F2']==[2,1,0,3]
    row=dict(slots=[],groups=[],family=[],orders=dict(TD=[],B=[]))
    valid(row,prev.schedule(row),compute(row))
    return True
if __name__=='__main__':print(test())
