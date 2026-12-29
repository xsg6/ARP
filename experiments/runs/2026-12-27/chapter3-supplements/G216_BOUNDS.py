"""G216. Partial identification of paired first-hit differences.
Scores of two rankings are always evaluated with a common label assignment.
No individual assignment is written or inferred.
"""
from itertools import combinations
from fractions import Fraction as F
from math import lcm
if not __debug__:raise RuntimeError('requires assertions')
UNIT=lcm(*range(1,41))
LIGHT=[('TD',k)for k in ('T0','D0','I0','R0','B0')]+[('B0','B')]
MODEL=[('X10D',k)for k in ('X1D','X0D','XSD','TD','B0','I0')]
def frac(n,d):
    if d==0:return None
    f=F(n,d);return [f.numerator,f.denominator]

def outcomes(seq,left,right,all_sets=False):
    n=len(seq)
    assert sorted(left)==sorted(right)==list(range(n))and n<=40 and set(seq)<=set('asnumfx')
    have={i for i,k in enumerate(seq)if k in 'as'}
    maybe=[i for i,k in enumerate(seq)if k=='u']
    loc=[{i:j for j,i in enumerate(order,1)}for order in (left,right)]
    def effect(selected):
        first=[min((r[i]for i in selected),default=41)for r in loc]
        a,b=first
        return ((UNIT//a if a<=40 else 0)-(UNIT//b if b<=40 else 0),int(a<=5)-int(b<=5),int(a<=10)-int(b<=10))
    def contribution(i):return int(loc[0][i]<=10)-int(loc[1][i]<=10)
    observed=effect(have);completed=effect(have|set(maybe))
    vals=[effect(have|set(c))for j in range(0 if have else 1,(len(maybe) if all_sets else min(len(maybe),2))+1)
          for c in combinations(maybe,j)]
    ext=[(min(s),max(s))for s in zip(*vals)]if vals else [(0,0)]*3
    known=sum(contribution(i)for i in have)
    pos=sum(contribution(i)==1 for i in maybe)
    neg=sum(contribution(i)==-1 for i in maybe)
    count=(known,known+pos-neg,known-neg,known+pos)
    return dict(fixed=int(bool(have)),optional=int(not have and bool(maybe)),unknown=len(maybe),
                rows=[(a,b,*x)for a,b,x in zip(observed,completed,ext,strict=True)]+[count])

def distance(start,effects):
    if start==0:return 0
    x=abs(start)
    for i,change in enumerate(sorted(effects,reverse=True),1):
        assert change>=0
        x-=change
        if x<=0:return i
    return None

def combine(blocks):
    n=len(blocks);a=sum(r['fixed']for r in blocks)
    b=sum(r['optional']for r in blocks)
    assert n>0 and a>0
    def take(label,rows,scale,counts):
        obs=sum(row[0]for row in rows)
        alt=sum(row[1]for row in rows)
        low=sum(min(row[0],row[2])for row in rows)
        high=sum(max(row[0],row[3])for row in rows)
        assert low<=min(obs,alt)<=max(obs,alt)<=high
        changes=[x-min(z,x)if obs>0 else max(w,x)-x for x,_,z,w in rows]
        need=distance(obs,[1]*sum(changes)if counts else changes)
        return dict(start=frac(obs,scale),all=frac(alt,scale),low=frac(low,scale),high=frac(high,scale),need=need)
    def get(index,subset=blocks):return [v['rows'][index]for v in subset]
    output={}
    for j,name in enumerate(('roster','five','ten','kept')):
        output[name]=take(name,get(j),(n*UNIT,n,n,1)[j],j==3)
    fixed=get(0,[v for v in blocks if v['fixed']])
    extra=get(0,[v for v in blocks if v['optional']])
    output['fixed']=take('fixed',fixed,a*UNIT,False)
    lo=sum(r[2]for r in fixed);hi=sum(r[3]for r in fixed)
    curve=[[lo,hi]]
    for x,y in zip(sorted(r[2]for r in extra),sorted((r[3]for r in extra),reverse=True),strict=True):
        lo+=x;hi+=y;curve.append([lo,hi])
    lower,kmin=min((F(x,(a+k)*UNIT),k)for k,(x,y)in enumerate(curve))
    upper,kmax=min((-F(y,(a+k)*UNIT),k)for k,(x,y)in enumerate(curve))
    out=dict(start=frac(sum(t[0]for t in get(0)),a*UNIT),all=frac(sum(t[1]for t in get(0)),(a+b)*UNIT),
             low=frac(lower,1),high=frac(-upper,1),at_low=a+kmin,at_high=a+kmax,need=output['roster']['need'])
    output['mrr']=out
    assert len(curve)==b+1 and all(lower<=F(*out[k])<=-upper for k in ('start','all'))
    return dict(assigned=n,known=a,optional=b,unresolved=sum(r['unknown']for r in blocks),effects=output,curve=curve)

def compute(rows,a,b):
    return combine([outcomes(x['known'],x['orders'][a],x['orders'][b])for x in rows])

def test():
    import random
    r=random.Random(205)
    rows=[]
    for j in range(60):
        size=j%10
        seq=''.join(r.choices('asfnmuuuuu',k=size))
        x=r.sample(range(size),size)
        y=r.sample(range(size),size)
        q=outcomes(seq,x,y)
        assert q==outcomes(seq,x,y,True)
        rows.append(q)
    t=combine(rows)
    assert t['assigned']==60
    z=combine([outcomes('af',[0,1],[1,0]),outcomes('uf',[1,0],[0,1])])
    assert z['effects']['mrr']==dict(start=[1,2],all=[0,1],low=[0,1],high=[1,2],at_low=2,at_high=1,need=1)
    return True
if __name__=='__main__':print(test())
