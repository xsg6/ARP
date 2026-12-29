"""G202 pooled multi-position ranker. Python >=3.10 and NumPy only.
The caller isolates projects, removes overlapping inputs and passes only
the permitted outcomes. A pool carries slots, family, orders, groups, raw,
and project. raw holds [window_key, sum_of_static_units] per candidate.
"""
import math
from fractions import Fraction as Q
from collections import Counter,defaultdict
import numpy as np
if not __debug__:raise RuntimeError('assertions required')
ARMS={'PS':(), 'P0':('C0','N0'), 'P1':('C1','N1'), 'P5':('C5','N5'),
      'P10':('C10','N10'),'PW':('CW','NW'),'PC':('C10',),'PN':('N10',)}
BASE=('B','R0','I0','T0','D0','TD','FFT')
ORDER=BASE+tuple(name+s for name in ARMS for s in ('','D'))
UNITS=10**6
def unit(row):
    r=list(map(int,row))
    d=sum(x*x for x in r)
    if not d:return r
    def q(x):
        n=abs(x)*UNITS
        a=math.isqrt(n*n//d)
        return (-1 if x<0 else 1)*(a+int((2*n)**2>=(2*a+1)**2*d))
    return list(map(q,r))

def norm(t):
    return np.asarray([unit(x)for x in t],dtype=np.int32)

def has_code(pool):
    return bool(pool['raw'])and pool['raw'][0][0]is not None

def local(pool):
    return [unit(s)for _,s in pool['raw']]

def difference(pool,truth,bank,task):
    assert len(pool['slots'])==len(truth) and set(truth)<=set('asfnuxm')
    assert task in ('C','N')
    if not has_code(pool):return None
    p=[i for i,c in enumerate(truth)if c in 'as']
    q=[i for i,c in enumerate(truth)if c in ('nf'if task=='C'else'n')]
    if not p or not q:return None
    static=local(pool)
    def distance(read):
        def total(ids):return np.sum([read(i)for i in ids],axis=0,dtype=np.int64)
        return len(q)*total(p)-len(p)*total(q)
    z=norm(distance(lambda i:bank[pool['raw'][i][0]]))
    vs=unit(distance(lambda i:static[i]))
    return z,vs,len(p),len(q)

def projectors(states,train):
    out={};sources={}
    for name,data in states.items():
        ids=[i for i in train if i in data]
        sources[name]=ids
        if not ids:out[name]=(None,None)
        elif len(ids)==1:out[name]=data[ids[0]][:2]
        else:
            vectors=norm(np.sum([data[i][0]for i in ids],axis=0,dtype=np.int64))
            static=unit([sum(row)for row in zip(*(data[i][1]for i in ids),strict=True)])
            out[name]=vectors,static
    return out,sources

def project(pool,bank,directions):
    if not has_code(pool):return {}
    vs=local(pool);values={}
    for name,(z,s)in directions.items():
        output={tag:[]for tag in ('0','1','5','10','W')}
        for i,(key,_)in enumerate(pool['raw']):
            vec=([0]*10 if z is None else (bank[key].astype(np.int64)*z).sum(axis=1,dtype=np.int64).tolist())
            assert len(vec)==10
            output['0'].append(sum(x*y for x,y in zip(vs[i],s,strict=True)) if s is not None else 0)
            output['1'].append(vec[-1])
            output['5'].append(sum(vec[1::2]))
            output['10'].append(sum(vec))
            output['W'].append(sum(t*x for t,x in enumerate(vec,1)))
        values.update({name+k:v for k,v in output.items()})
    return values

def layers(pool):
    by=defaultdict(list)
    for j in pool['orders']['T0']:by[tuple(pool['groups'][j])].append(j)
    return [by[k]for k in sorted(by)]

def encode(pool,scores):
    # The lower bound for each per-configuration rank is one.
    slots=pool['slots'];family=pool['family']
    best=defaultdict(dict)
    for group,at in zip(family,slots,strict=True):
        for c,r in at:best[group][c]=min(best[group].get(c,100),r+1)
    value=lambda a:float(sum((Q(60,60+x)for x in a),Q()))
    matrix={}
    for keys in layers(pool):
        for j,i in enumerate(keys,1):
            ranks={c:r+1 for c,r in slots[i]}
            f=[-math.log(j)]
            for c in range(3):f.extend((1.,1/ranks[c])if c in ranks else(0.,0.))
            f.extend([value(ranks.values()),value(best[family[i]].values())])
            f.extend(x/(UNITS*len(slots[i]))for x in pool['raw'][i][1])
            assert len(f)==21
            projected={k:sum((v[i]>v[l])-(v[i]<v[l])for l in keys)/len(keys)for k,v in scores.items()}
            matrix[i]=(f,projected)
    return matrix

def design_matrix(rows,method):
    return [rows[j][0]+[rows[j][1][k]for k in ARMS[method]]for j in range(len(rows))]

def pairs(pool,truth):
    if not has_code(pool):return []
    return [(x,y)for g in layers(pool)for x in g if truth[x]in 'as'for y in g if truth[y]in 'fn']

def solve(batches,size):
    start=np.zeros(size);start[0]=1.
    if not batches:return dict(w=start.tolist(),loss=0.,grad=0.,steps=0,n=0)
    diff=np.asarray([line for block in batches for line in block],dtype=np.float64)
    weights=np.array([1/(len(batches)*len(b))for b in batches for _ in b])
    assert abs(weights.sum()-1)<1e-13 and diff.shape==(len(weights),size)
    def f(w):
        d=w-start
        return float(np.dot(weights,np.logaddexp(0.,-(diff@w)))+.025*(d@d))
    w=start.copy()
    for step in range(70):
        objective=f(w)
        p=np.exp(-np.logaddexp(0.,diff@w))
        grad=.05*(w-start)-diff.T@(p*weights)
        peak=float(np.abs(grad).max())
        if peak<2e-14:break
        h=.05*np.eye(size)+(diff.T*(weights*p*(1-p)))@diff
        delta=np.linalg.solve(h,grad)
        factor=1.
        for _ in range(50):
            trial=w-factor*delta
            if f(trial)<=objective-1e-4*factor*float(grad@delta)+1e-15:break
            factor*=.5
        else:raise ArithmeticError('backtracking')
        w=trial
    else:raise ArithmeticError('solver')
    assert all(map(math.isfinite,w))
    return dict(w=w.tolist(),loss=objective,grad=peak,steps=step,n=len(diff))

def partition(allowed,project,pools,ids):
    held=[i for i in allowed if pools[i]['project']==project]
    blocked=set().union(*(ids[i]for i in held))
    use=[];lost=[]
    for i in allowed:
        if pools[i]['project']!=project:
            (lost if ids[i]&blocked else use).append(i)
    return use,held,lost

def calibrate(pools,truth,ids,bank,stop=lambda:None):
    allowed=sorted(truth)
    states={k:{}for k in 'CN'}
    by={}
    for i in allowed:
        if i%16==0:stop()
        for t in states:
            v=difference(pools[i],truth[i],bank,t)
            if v is not None:states[t][i]=v
        choices=pairs(pools[i],truth[i])
        if choices:by[i]=choices
    assert by.keys()<=states['C'].keys() and states['N'].keys()<=states['C'].keys()
    inner={};projected={};rows={}
    for p in sorted({pools[i]['project']for i in allowed}):
        stop()
        train,hold,skipped=partition(allowed,p,pools,ids)
        direction,source=projectors(states,train)
        test=[i for i in hold if i in by]
        inner[p]=dict(train=train,hold=hold,skipped=skipped,test=test,source=source)
        for i in test:
            assert i not in projected
            projected[i]=project(pools[i],bank,direction)
            rows[i]=encode(pools[i],projected[i])
    assert rows.keys()==by.keys()
    direction,source=projectors(states,allowed)
    params={}
    for k,cols in ARMS.items():
        stop()
        batches=[]
        for i,comparisons in by.items():
            design=design_matrix(rows[i],k)
            batches.append([[a-b for a,b in zip(design[x],design[y],strict=True)]for x,y in comparisons])
        params[k]=solve(batches,21+len(cols))
        assert params[k]['n']==sum(map(len,by.values()))
    record=dict(allowed=allowed,source=source,inner=inner,train=sorted(by),pairs=[[i,a,b]for i,z in by.items()for a,b in z],
                models=params,projected={str(i):v for i,v in projected.items()})
    return direction,record

def predict(pool,direction,bank,params):
    scores=project(pool,bank,direction)
    orders={k:pool['orders'][k]for k in BASE}
    scaled={}
    if not has_code(pool):
        for k in ARMS:
            orders[k]=pool['orders']['T0']
            orders[k+'D']=pool['orders']['TD']
    else:
        matrix=encode(pool,scores)
        for k in ARMS:
            x=design_matrix(matrix,k)
            weights=params[k]['w']
            values=[round(1e8*math.fsum(a*b for a,b in zip(weights,row,strict=True)))for row in x]
            scaled[k]=values
            plain=[];diverse=[]
            for layer in layers(pool):
                order=sorted(layer,key=lambda j:-values[j])
                used=Counter();levels={}
                for i in order:
                    group=pool['family'][i]
                    levels[i]=used[group];used[group]+=1
                plain.extend(order)
                diverse.extend(sorted(order,key=levels.get))
            orders[k]=plain;orders[k+'D']=diverse
    assert set(orders)==set(ORDER)
    assert all(sorted(v)==list(range(len(pool['slots'])))for v in orders.values())
    return orders,scores,scaled

def exercise():
    slots=[[[0,0],[1,0]],[[0,1]],[[1,2]],[[0,3]]]
    orders={k:list(range(4))for k in BASE}
    orders['TD']=[0,2,1,3]
    p=dict(slots=slots,family=[0,0,2,3],groups=[[0,0],[0,0],[0,0],[0,1]],
           raw=[[i,[100*(-1)**i]*12] for i in range(4)],orders=orders,project=0)
    q=dict(p,project=1);idx=[{0},{1}]
    bank={i:np.asarray([[(i+1)*1000,j-5]for j in range(10)],dtype=np.int32)for i in range(4)}
    assert pairs(p,'anfu')==[(0,1),(0,2)]and pairs(q,'xmuf')==[]
    assert partition([0,1],0,[p,q],[{1},{1}])==([],[0],[1])
    d,rec=calibrate([p,q],{0:'anfu',1:'fusa'},idx,bank)
    assert rec['source']=={'C':[0,1],'N':[0]}and rec['train']==[0,1]
    assert rec['inner'][1]['source']=={'C':[0],'N':[0]}
    order,s,v=predict(q,d,bank,rec['models'])
    assert all(x[-1]==3 for k,x in order.items()if k.startswith('P'))
    d,rec=calibrate([p],{},[set()],bank)
    order,s,v=predict(p,d,bank,rec['models'])
    assert all(order[k]==p['orders']['T0']and order[k+'D']==p['orders']['TD']for k in ARMS)
    assert len(order)==23 and all(not any(row)for row in s.values())
    return True
if __name__=='__main__':print(exercise())
