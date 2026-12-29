"""G246 independent route: update first-hit pairs one candidate at a time."""
from fractions import Fraction as F
from functools import lru_cache
import G211_CHECK as check
if not __debug__:raise RuntimeError('assertions required')
chance=lru_cache(None)(check.chance)
UNIT=5342931457063200
def options(row,a,b):
    marks=row['known'];n=len(marks)
    order=[row['orders'][v]for v in (a,b)]
    assert all(sorted(q)==list(range(n))for q in order)
    def first(letters):
        return tuple(next((i for i,j in enumerate(z)if marks[j]in letters),n)for z in order)
    def result(t):
        x,y=t
        if x==n:
            assert y==n
            return (0,0,0)
        u,v=[sum(marks[i]=='f'for i in z[:m])for z,m in zip(order,t,strict=True)]
        return (1,UNIT//(x+1)-UNIT//(y+1),v-u)
    start=first('as')
    states={start:0}
    for i in reversed(range(n)):
        if marks[i]!='u':continue
        loc=[q.index(i) for q in order]
        updated=dict(states)
        for t,c in states.items():
            key=tuple(map(min,t,loc))
            if key not in updated or c+1<updated[key]:updated[key]=c+1
        states=updated
    out={}
    for t,c in states.items():
        k=result(t)
        out[k]=min(out.get(k,c),c)
    return result(start),result(first('asu')),out

def limits(rows,k):
    # A candidate pool with no confirmed positive adds a variable denominator.
    cnt=0;bottom=0;top=0;lo=[];hi=[]
    for original,complete,choices in rows:
        if not complete[0]:continue
        v=[t[k]for t in choices if t[0]]
        if original[0]:
            cnt+=1;bottom+=min(v);top+=max(v)
        else:
            lo.append(min(v));hi.append(max(v))
    assert cnt
    def walk(s,alternatives):
        yield F(s,cnt)
        for i,val in enumerate(alternatives,1):
            s+=val
            yield F(s,cnt+i)
    return min(walk(bottom,sorted(lo))),max(walk(top,sorted(hi,reverse=True)))

def cross(rows,k,start):
    # Minimize the oriented sum using an upper bound on allowed changes.
    if start==0:return 0
    sign=(-1 if start<0 else 1)
    state=[0]
    for _,_,items in reversed(rows):
        costs={}
        for value,price in items.items():
            candidate=sign*value[k]
            if price not in costs or costs[price]>candidate:costs[price]=candidate
        assert 0 in costs
        if min(costs.values())==costs[0]:
            state=[v+costs[0]for v in state]
            continue
        state=[min(x+state[min(len(state)-1,i-c)]for c,x in costs.items()if c<=i)
               for i in range(len(state)+max(costs))]
    assert state[0]==abs(start) and state==sorted(state,reverse=True)
    return next((i for i,v in enumerate(state)if v<=0),None)

def signs(rows,k):
    table={(0,0):0}
    for _,_,bag in reversed(rows):
        alternatives={}
        for out,cost in bag.items():
            value=out[k]
            q=0 if not value else value//abs(value)
            if q not in alternatives or alternatives[q]>cost:alternatives[q]=cost
        dest={}
        for delta,inc in alternatives.items():
            for (count,balance),prior in table.items():
                next_key=count+abs(delta),balance+delta
                if next_key not in dest or prior+inc<dest[next_key]:
                    dest[next_key]=prior+inc
        table=dest
    assert all(abs(d)<=n and not(n-d)%2 for n,d in table)
    return {((n+d)//2,(n-d)//2):v for (n,d),v in table.items()}
