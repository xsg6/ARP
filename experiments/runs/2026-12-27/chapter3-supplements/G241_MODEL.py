"""G241. Two supervised events for prioritizing the first round in each tier.
This numerical module accepts only explicitly supplied training observations.
"""
import math
from collections import defaultdict,Counter
from fractions import Fraction
import numpy as np
if not __debug__:raise RuntimeError('assertions required')
POSITIONS=15
STATIC=27
TYPES={'P':('asnu','f'),'C':('as','n'),'U':('as','nf')}
TARGETS=('P','C','U','H','HP')
FITS={'P':('P',STATIC),'C':('C',STATIC),'U':('U',STATIC),
      'PP':('P',POSITIONS),'CP':('C',POSITIONS)}
FUSED={'P':('P',),'C':('C',),'U':('U',),'H':('P','C'),'HP':('PP','CP')}

def select(p,order,reverse):
    """Return first-round seats. No target, project or execution state is used."""
    group=p['family'];tier=p['groups'];n=len(group)
    assert sorted(order)==list(range(n))
    if reverse:
        picks={}
        for j in order[::-1]:picks[tuple(tier[j]),group[j]]=j
        first=set(picks.values())
        found={t:[j for j in order if j in first and tuple(tier[j])==t]for t in sorted(set(map(tuple,tier)))}
    else:
        bins=defaultdict(list);used=set()
        for j in order:
            key=tuple(tier[j]),group[j]
            if key not in used:bins[key[0]].append(j)
            used.add(key)
        found=dict(bins)
    assert list(found)==sorted(found)
    for t,items in found.items():
        layer=[j for j in order if tuple(tier[j])==t]
        assert layer[:len(items)]==items and len(set(group[j]for j in layer))==len(items)
    return list(found.values())

def design(p,order,rev):
    assert len(order)==len(p['raw'])==len(p['family'])==len(p['slots'])==len(p['groups'])
    leaders=select(p,order,rev)
    if not order or p['raw'][0][0]is None:
        assert all(w is None and s is None for w,s in p['raw'])
        return leaders,{}
    assert all(w is not None and len(s)==12 for w,s in p['raw'])
    matrix={}
    earliest=defaultdict(dict)
    if not rev:
        for f,seats in zip(p['family'],p['slots'],strict=True):
            for c,r in seats:earliest[f][c]=min(r+1,earliest[f].get(c,99))
    for members in leaders:
        for rank,j in enumerate(members,1):
            f=p['family'][j];g=p['groups'][j]
            if rev:
                seats=[(c,k+1)for i,row in enumerate(p['slots'])if p['family'][i]==f for c,k in row]
                top=[min([k for c,k in seats if c==u]or[0])for u in range(4)]
                r=[Fraction(1,k)if k else 0 for k in top]
                r4=sum(r);r2=r[0]+max(r[1:])
                v=[float(i)for pair in zip(map(bool,top),r) for i in pair]
                width=len([i for i in order if p['family'][i]==f and p['groups'][i]==g])
                den=10**6*sum(any(z==c for z,_ in p['slots'][j])for c in range(4))
            else:
                h=earliest[f];r4=sum(Fraction(1,t)for t in h.values())
                r2=Fraction(1,h[0])if 0 in h else Fraction()
                if set(h)-{0}:r2+=Fraction(1,min(k for c,k in h.items()if c))
                v=[]
                for u in range(4):
                    v.extend((1.,1/h[u])if u in h else(0.,0.))
                width=sum(a==f and b==g for a,b in zip(p['family'],p['groups']))
                den=1000000*len(set(c for c,_ in p['slots'][j]))
            base=[1.,-math.log(rank),*map(float,g),float(r2),float(r4),*v,math.log(width)]
            assert len(base)==POSITIONS and den>0 and j not in matrix
            base.extend(s/den for s in p['raw'][j][1])
            assert len(base)==STATIC and all(math.isfinite(v)for v in base)
            matrix[j]=tuple(base)
    return leaders,matrix

def prior(goal,n):
    w=np.zeros(n,dtype=np.float64)
    if goal!='C':w[:2]=[-1.,1.]
    return w

def batch(allowed,designs,truth,goal,n,rev):
    yes,no=TYPES[goal];rows=[];labels=[];weights=[]
    assert set(allowed)==set(truth) and len(allowed)==len(truth)
    pops=Counter()
    for i in (list(reversed(allowed))if rev else allowed):
        matrix=designs[i][1];y=truth[i]
        if rev:
            perm=[j for j in reversed(range(len(y)))if y[j]in yes+no and j in matrix]
        else:perm=[j for j in matrix if y[j]in yes or y[j]in no]
        if not perm:continue
        pops['defects']+=1
        pops['mixed']+=int({y[j]in yes for j in perm}=={True,False})
        for j in perm:
            h=int(y[j]in yes)
            rows.append(matrix[j][:n]);labels.append(h);weights.append(1/len(perm))
            pops['positive'if h else 'negative']+=1
    x=np.array(rows,dtype=np.float64).reshape(-1,n)
    y=np.array(labels,dtype=np.float64)
    wt=np.array(weights,dtype=np.float64)/max(1,pops['defects'])
    assert len(wt)==len(x)==len(y) and np.isfinite(x).all()
    assert abs(math.fsum(wt)-bool(len(x)))<1e-12
    return x,y,wt,{k:pops[k]for k in ('defects','mixed','positive','negative')}

def objective(x,y,wt,initial,w,rev):
    v=w-initial
    if rev:
        sign=1.-2.*y
        t=sign*(x@w)
        loss=wt@np.logaddexp(0.,t)+.025*np.dot(v,v)
        der=wt*sign*np.exp(-np.logaddexp(0.,-t))
        grad=x.T@der+.05*v
        return float(loss),grad,None
    z=x@w
    cost=float(np.dot(wt,np.logaddexp(z,0.)-z*y)+.025*(v@v))
    h=np.exp(-np.logaddexp(0.,-z))
    grad=.05*v+(wt*(h-y))@x
    hess=.05*np.eye(len(v))+x.T@((wt*h*(1-h))[:,None]*x)
    return cost,grad,hess

def fit(data,goal,n,rev):
    x,y,wt,pop=data;w0=prior(goal,n);w=w0.copy()
    ih=np.eye(n)*10
    def step(v):return objective(x,y,wt,w0,v,rev)
    loss,g,h=step(w)
    for it in range(400):
        err=float(np.max(np.abs(g)))
        assert np.isfinite(loss)and np.isfinite(err)
        if err<2e-14:break
        direction=-(ih@g if rev else np.linalg.solve(h,g))
        slope=float(direction@g)
        assert slope<0
        for k in range(55):
            a=2.**(-k)
            trial=w+direction*a
            val,g2,h2=step(trial)
            if val<=loss+1e-4*a*slope+8e-16*(1+abs(loss)):break
        else:raise ArithmeticError('line search')
        if rev:
            u=trial-w;v=g2-g
            d=float(u@v)
            if d>1e-31:
                z=np.eye(n)-np.outer(u,v)/d
                ih=z@ih@z.T+np.outer(u,u)/d
                ih=(ih+ih.T)*.5
            else:ih=np.eye(n)*5
        loss,g,h,w=val,g2,h2,trial
    else:raise ArithmeticError('gradient')
    assert err<=1e-8 and len(w)==n and np.isfinite(w).all()
    return dict(w=w.tolist(),iterations=it,loss=loss,gradient=err,counts=pop)

def train(allowed,designs,truth,rev,settings=FITS):
    return {k:fit(batch(allowed,designs,truth,g,n,rev),g,n,rev)for k,(g,n)in settings.items()}

def check(left,right):
    assert set(left)==set(right)
    for k,v in left.items():
        t=right[k]
        assert t['counts']==v['counts']
        assert max(v['gradient'],t['gradient'])<=1e-8 and abs(t['loss']-v['loss'])<=1e-12
        assert max(abs(a-b)for a,b in zip(v['w'],t['w'],strict=True))<=1e-8

def logprob(z):
    return min(0.,z)-math.log1p(math.exp(-abs(z)))

def predict(order,features,fitset,rev,targets=FUSED):
    members,matrix=features
    if not matrix:return {k:list(order)for k in targets}
    by={}
    for j,x in matrix.items():
        val=by[j]={}
        for k,v in fitset.items():
            w=v['w']
            assert len(w)<=len(x)
            z=math.fsum(a*b for a,b in zip(w,x[:len(w)],strict=True))
            val[k]=logprob(z)
    out={}
    for scheme,terms in targets.items():
        scores={j:round(math.fsum(t[k]for k in terms)*100000000)for j,t in by.items()}
        if rev:
            copy=order[:]
            for block in members:
                for i,j in enumerate(block):
                    pos=sum(scores[t]>scores[j]or(scores[t]==scores[j]and p<i)for p,t in enumerate(block))
                    copy[order.index(block[pos])]=j
        else:
            change={}
            for block in members:
                change.update(zip(block,sorted(block,key=lambda j:-scores[j]),strict=True))
            copy=[change.get(j,j)for j in order]
        assert sorted(copy)==sorted(order)
        assert all(copy[i]==j for i,j in enumerate(order)if j not in matrix)
        for v in members:assert set(copy[order.index(j)]for j in v)==set(v)
        out[scheme]=copy
    return out
