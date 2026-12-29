"""G246. Paired unknown-label sensitivity for conditional means and signs.
No observation is relabeled in place. Only summary bounds are returned.
"""
from math import lcm
from functools import lru_cache
from itertools import combinations
from fractions import Fraction as F
import G211_METRICS as base
if not __debug__:raise RuntimeError('assertions required')
UNIT=lcm(*range(1,41))
assert UNIT==base.UNIT
BONF=F(1,20*126)
chance=lru_cache(None)(base.sign)
def pair(q):return [q.numerator,q.denominator]
def options(row,a,b,exhaust=False):
    s=row['known'];n=len(s)
    assert n<=40 and set(s)<=set('asunfmx')
    fixed={i for i,c in enumerate(s)if c in 'as'}
    pool=[i for i,c in enumerate(s)if c=='u']
    idx=[]
    for arm in (a,b):
        rank=row['orders'][arm]
        assert sorted(rank)==list(range(n))
        cnt=0;pos={}
        for r,k in enumerate(rank,1):
            pos[k]=(r,cnt)
            cnt+=int(s[k]=='f')
        idx.append(pos)
    def item(ids):
        targets=fixed|set(ids)
        if not targets:return 0,0,0
        (r,x),(t,y)=(min(q[i]for i in targets)for q in idx)
        return 1,UNIT//r-UNIT//t,y-x
    best={}
    for j in range(1+(len(pool) if exhaust else min(len(pool),2))):
        for ids in combinations(pool,j):best.setdefault(item(ids),j)
    assert item(pool)in best
    return item([]),item(pool),best

def limits(rows,k):
    # Track the numerator extrema at every possible conditional denominator.
    ranges={0:(0,0)}
    for _,_,opts in rows:
        block={}
        for q in opts:
            old=block.get(q[0],(q[k],q[k]))
            block[q[0]]=min(old[0],q[k]),max(old[1],q[k])
        nxt={}
        for m,(a,b)in ranges.items():
            for n,(u,v)in block.items():
                left,right=nxt.get(m+n,(a+u,b+v))
                nxt[m+n]=min(left,a+u),max(right,b+v)
        ranges=nxt
    assert min(ranges)>0
    return min(F(x,n)for n,(x,_)in ranges.items()),max(F(y,n)for n,(_,y)in ranges.items())

def cross(rows,k,start):
    # Every row always includes the original assignment at cost zero.
    if not start:return 0
    partial={0:0};sign=1 if start>0 else -1
    for known,_,opts in rows:
        gains={}
        for q,cost in opts.items():
            change=(known[k]-q[k])*sign
            if change>0:gains[cost]=max(change,gains.get(cost,0))
        if not gains:continue
        nxt=partial.copy()
        for cost,x in partial.items():
            for add,y in gains.items():nxt[cost+add]=max(x+y,nxt.get(cost+add,0))
        partial=nxt
    return min((c for c,v in partial.items()if v>=abs(start)),default=None)

def signs(rows,k):
    # Missing targets and tied first hits both contribute zero non-ties.
    states={(0,0):0}
    for _,_,opts in rows:
        choices={}
        for q,cost in opts.items():
            key=int(q[k]>0),int(q[k]<0)
            choices[key]=min(choices.get(key,cost),cost)
        nxt={}
        for (w,l),prior in states.items():
            for (p,m),add in choices.items():
                code=w+p,l+m
                nxt[code]=min(prior+add,nxt.get(code,prior+add))
        states=nxt
    return states

def summarize(rows,k,scale,second=None):
    start=sum(r[0][k]for r in rows)
    count=sum(r[0][0]for r in rows)
    whole=sum(r[1][k]for r in rows)
    total=sum(r[1][0]for r in rows)
    assert 0<count<=total<=len(rows)
    if not second:
        lo,hi=limits(rows,k)
        cost=cross(rows,k,start)
        states=signs(rows,k)
        test=chance
    else:
        lo,hi=second.limits(rows,k)
        cost=second.cross(rows,k,start)
        states=second.signs(rows,k)
        test=second.chance
    w=sum(r[0][k]>0 for r in rows)
    l=sum(r[0][k]<0 for r in rows)
    assert states[w,l]==0
    ps={key:test(*key)for key in states}
    stop=min((n for key,n in states.items()if ps[key]>=BONF),default=None)
    assert lo<=min(F(start,count),F(whole,total))<=max(F(start,count),F(whole,total))<=hi
    assert (cost is not None)==(lo<=0<=hi)
    assert (stop==0)==(ps[w,l]>=BONF)
    data=dict(n=count,possible=total,wtl=[w,count-w-l,l],original=pair(F(start,scale*count)),
        complete=pair(F(whole,scale*total)),low=pair(lo/scale),high=pair(hi/scale),cross=cost,
        p=pair(ps[w,l]),p_min=pair(min(ps.values())),p_max=pair(max(ps.values())),
        sign_states=len(states),bonf_loss=stop)
    return data,states
