"""Independent verification for G216. Single witness and global dynamic programs."""
from fractions import Fraction
if not __debug__:raise RuntimeError
L=5342931457063200
def ratio(x):
    v=Fraction(x)
    return [v.numerator,v.denominator]
def read_case(row,left,right):
    labels=row['known'];n=len(labels)
    u={i for i,c in enumerate(labels)if c=='u'}
    known={i for i,c in enumerate(labels)if c in ('s','a')}
    orders=[row['orders'][k]for k in (left,right)]
    assert all(sorted(x)==list(range(n))for x in orders)
    def grade(order,new):
        i=next((j+1 for j,k in enumerate(order)if k in new or k in known),None)
        return (L//i if i else 0,int(i is not None and i<=5),int(i is not None and i<=10),
                sum(k in new or k in known for k in order[:10]))
    def diff(candidate):
        a,b=[grade(z,candidate)for z in orders]
        return [s-t for s,t in zip(a,b)]
    base=diff(set())
    all_y=diff(u)
    one=[diff({i})for i in sorted(u)]
    return base,all_y,one,bool(known)
def add(states,m,k):
    nxt=list(states)+[None]
    for j,(lo,hi)in enumerate(states):
        a,b=lo+m,hi+k
        if nxt[j+1]is not None:
            c,d=nxt[j+1];a=min(a,c);b=max(b,d)
        nxt[j+1]=(a,b)
    return nxt
def endpoints(records,q):
    # one change at a time, preserving the shared assignment
    prev=[(0,0)]
    count=all_count=0
    for origin,all_at_once,steps,active in records:
        initial=origin[q]
        count+=initial;all_count+=all_at_once[q]
        if q==3:
            assert sum(v[3]-initial for v in steps)==all_at_once[3]-initial
            for v in steps:
                change=v[3]-initial
                if change:prev=add(prev,change,change)
        elif steps:
            moves=[v[q]-initial for v in steps]
            prev=add(prev,min(moves),max(moves))
    lows=[lo+count for lo,hi in prev];highs=[hi+count for lo,hi in prev]
    cost=next((n for n,(lo,hi)in enumerate(zip(lows,highs))if (lo<=0 if count>=0 else hi>=0)),None)
    assert min(lows)<=all_count<=max(highs)
    return [count,all_count,min(lows),max(highs)],cost
def compute(rows,left,right):
    records=[read_case(p,left,right)for p in rows]
    positive=[r for r in records if r[3]]
    optional=[r for r in records if not r[3]and r[2]]
    n=len(rows);m=len(positive);h=len(optional)
    result={}
    for name,q,den in [('roster',0,L*n),('five',1,n),('ten',2,n),('kept',3,1),('fixed',0,L*m)]:
        values,cost=endpoints(positive if name=='fixed'else records,q)
        entry=dict(zip(('start','all','low','high'),[ratio(Fraction(v,den))for v in values]))
        entry['need']=cost
        result[name]=entry
    possible=[(sum(min([original[0]]+[z[0]for z in one])for original,full,one,flag in positive),
               sum(max([original[0]]+[z[0]for z in one])for original,full,one,flag in positive))]
    for _,_,one,_ in optional:
        v=[r[0]for r in one]
        possible=add(possible,min(v),max(v))
    lo=[Fraction(pair[0],(m+i)*L)for i,pair in enumerate(possible)]
    hi=[Fraction(pair[1],(m+i)*L)for i,pair in enumerate(possible)]
    result['mrr']=dict(start=ratio(Fraction(*result['roster']['start'])*n/m),
            all=ratio(Fraction(*result['roster']['all'])*n/(m+h)),
            low=ratio(min(lo)),high=ratio(max(hi)),at_low=m+lo.index(min(lo)),at_high=m+hi.index(max(hi)),
            need=result['roster']['need'])
    return dict(effects=result,curve=[list(pair)for pair in possible],assigned=n,known=m,optional=h,unresolved=sum(len(r[2])for r in records))
