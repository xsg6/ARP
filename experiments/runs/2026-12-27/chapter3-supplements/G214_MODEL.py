"""G214. Identical-pool, family-balanced first-hit ranker. Python 3.10+, NumPy.
Each pool holds the G213 output, its project, and the masked order statistics
of frozen log likelihood. The caller passes permitted training labels only.
"""
from fractions import Fraction as Q
import math
from collections import Counter,defaultdict
import numpy as np
if not __debug__:raise RuntimeError("assertions required")
ARMS={'XS':(), 'X0':('C0','N0','A0'), 'X1':('C1','N1','A1'),
      'X5':('C5','N5','A5'), 'X10':('C10','N10','A10'), 'XW':('CW','NW','AW'),
      'XJ':('C10','N10'), 'XA':('A10',), 'XL':('L',), 'U10':('C10','N10','A10')}
BASE=("B","B0","I","I0","R","R0","T0","D0","TD","Repair","FFT","LoRA","Base")
ORDER=BASE+('Q','QD')+tuple(m+s for m in ARMS for s in ('','D'))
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
    a=np.asarray(t,dtype=np.int64)
    assert 0<a.shape[-1]<=1536 and np.max(np.abs(a))<=10**10
    # Fixed rounding. Re-evaluate near half-integers with exact integer arithmetic.
    flat=a.reshape(-1,a.shape[-1])
    v=flat.astype(np.float64)
    length=np.maximum(1.0,np.sqrt((v*v).sum(axis=1)))[:,None]
    value=np.abs(v)*UNITS/length
    q=np.floor(value+0.5)
    out=(np.sign(v)*q).astype(np.int32)
    for j in np.flatnonzero((np.abs(q-value)>0.49999).any(axis=1)):
        out[j]=unit(flat[j])
    return out.reshape(a.shape)

def has_code(pool):
    return bool(pool['raw'])and pool['raw'][0][0]is not None

def local(pool):
    return [unit(s)for _,s in pool['raw']]

def layers(pool):
    by=defaultdict(list)
    for j in pool['orders']['T0']:by[tuple(pool['groups'][j])].append(j)
    return [by[k]for k in sorted(by)]

def stack(pool,bank):
    static=np.asarray(local(pool),np.int64)
    vectors=np.stack([bank[k]for k,_ in pool['raw']]).astype(np.int64)
    return vectors,static

def families(pool,ids):
    result=defaultdict(list)
    for i in ids:result[pool['family'][i]].append(i)
    return list(result.values())

def centers(groups,arr):
    return norm(np.stack([np.sum(arr[block],axis=0,dtype=np.int64)for block in groups]))

def join(tag,rows,ss):
    assert len(rows)==len(ss)and all(len(v)==10 for v in rows)
    return {tag+'0':list(map(int,ss)),tag+'1':[v[-1]for v in rows],
            tag+'5':[sum(v[1::2])for v in rows],tag+'10':[sum(v)for v in rows],
            tag+'W':[sum(j*x for j,x in enumerate(v,1))for v in rows]}

def annotate(pool,bank):
    if not has_code(pool):return {}
    h,s=stack(pool,bank)
    dots=np.zeros(h.shape[:2],dtype=np.int64)
    stat=np.zeros(len(s),dtype=np.int64)
    for tier in layers(pool):
        arms=families(pool,tier)
        if len(arms)==1:continue
        def support(arr):
            u=centers(arms,arr)
            return norm(u.sum(axis=0,dtype=np.int64)-u)
        other=support(h)
        sf=support(s)
        for j,ids in enumerate(arms):
            dots[ids]=np.sum(h[ids]*other[j],axis=2,dtype=np.int64)
            stat[ids]=np.sum(s[ids]*sf[j],axis=1,dtype=np.int64)
    assert len(pool['lm'])==len(s)
    return dict(L=pool['lm'],**join('A',dots.tolist(),stat.tolist()))

def selective(pool,y):
    assert len(pool['slots'])==len(y) and set(y)<=set('asfnuxm')
    if has_code(pool):
        for tier in layers(pool):
            good=[j for j in tier if y[j]in 'as']
            if good:return good,[j for j in tier if y[j]in 'fn']
    return [],[]

def comparisons(pool,y):
    positive,negative=selective(pool,y)
    if not positive or not negative:return []
    left=families(pool,positive);right=families(pool,negative)
    return [(i,j,len(left)*len(right)*len(a)*len(b))for a in left for b in right for i in a for j in b]

def estimate(pool,y,bank):
    good,bad=selective(pool,y)
    if not good or not bad:return {}
    h,s=stack(pool,bank)
    def side(ids):
        groups=families(pool,ids)
        return [centers(groups,a).sum(axis=0,dtype=np.int64) for a in (h,s)],len(groups)
    u,m=side(good)
    result={}
    for t,items in [('C',bad),('N',[j for j in bad if y[j]=='n'])]:
        if not items:continue
        v,n=side(items)
        z=norm(n*u[0]-m*v[0])
        r=unit(n*u[1]-m*v[1])
        result[t]=z,r
    return result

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
    vs=local(pool);values=dict(pool['extra'])
    for name,(z,s)in directions.items():
        pos=[];v=[]
        for i,(key,_)in enumerate(pool['raw']):
            vec=([0]*10 if z is None else (bank[key].astype(np.int64)*z).sum(axis=1,dtype=np.int64).tolist())
            pos.append(vec)
            v.append(sum(a*b for a,b in zip(vs[i],s,strict=True))if s is not None else 0)
        values.update(join(name,pos,v))
    return values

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
            ranks={}
            for c,r in slots[i]:ranks[c]=min(r+1,ranks.get(c,11))
            f=[-math.log(j)]
            for c in range(4):f.extend((1.,1/ranks[c])if c in ranks else(0.,0.))
            f.extend([value(ranks.values()),value(best[family[i]].values())])
            f.extend(x/(UNITS*len(ranks))for x in pool['raw'][i][1])
            assert len(f)==23
            projected={k:sum((v[i]>v[l])-(v[i]<v[l])for l in keys)/len(keys)for k,v in scores.items()}
            matrix[i]=(f,projected)
    return matrix

def design_matrix(rows,method):
    return [rows[j][0]+[rows[j][1][k]for k in ARMS[method]]for j in range(len(rows))]

def solve(batches,size,denoms):
    start=np.zeros(size);start[0]=1.
    if not batches:return dict(w=start.tolist(),loss=0.,grad=0.,steps=0,n=0)
    diff=np.asarray([line for block in batches for line in block],dtype=np.float64)
    assert len(batches)==len(denoms) and all(len(a)==len(b)for a,b in zip(batches,denoms,strict=True))
    weights=np.array([1/(len(batches)*t)for row in denoms for t in row])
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
        for t,v in estimate(pools[i],truth[i],bank).items():states[t][i]=v
        choices=comparisons(pools[i],truth[i])
        if choices:assert sum(Q(1,u)for _,_,u in choices)==1
        if choices:by[i]=choices
    assert by.keys()==states['C'].keys() and states['N'].keys()<=states['C'].keys()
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
        batches=[];denoms=[]
        for i,links in by.items():
            design=design_matrix(rows[i],k)
            batches.append([[a-b for a,b in zip(design[x],design[y],strict=True)]for x,y,u in links])
            denoms.append([len(links)if k=='U10'else u for x,y,u in links])
        params[k]=solve(batches,23+len(cols),denoms)
        assert params[k]['n']==sum(map(len,by.values()))
    record=dict(allowed=allowed,source=source,inner=inner,train=sorted(by),pairs=[[i,a,b,w]for i,z in by.items()for a,b,w in z],
                models=params,projected={str(i):v for i,v in projected.items()})
    return direction,record

def ranks(pool,values):
    plain=[];diverse=[]
    for layer in layers(pool):
        order=sorted(layer,key=lambda j:-values[j])
        used=Counter();levels={}
        for i in order:
            group=pool['family'][i]
            levels[i]=used[group];used[group]+=1
        plain.extend(order)
        diverse.extend(sorted(order,key=levels.get))
    return plain,diverse

def predict(pool,direction,bank,params):
    scores=project(pool,bank,direction)
    orders={k:pool['orders'][k]for k in BASE}
    scaled={}
    if not has_code(pool):
        for k in ['Q',*ARMS]:
            orders[k]=pool['orders']['T0']
            orders[k+'D']=pool['orders']['TD']
    else:
        orders['Q'],orders['QD']=ranks(pool,pool['lm'])
        matrix=encode(pool,scores)
        for k in ARMS:
            x=design_matrix(matrix,k);weights=params[k]['w']
            values=[round(1e8*math.fsum(a*b for a,b in zip(weights,row,strict=True)))for row in x]
            scaled[k]=values
            orders[k],orders[k+'D']=ranks(pool,values)
    assert set(orders)==set(ORDER)
    assert all(sorted(v)==list(range(len(pool['slots'])))for v in orders.values())
    return orders,scores,scaled

def exercise():
    slots=[[[0,0],[1,0],[0,1]],[[1,1]],[[1,2]],[[0,3]],[[0,4]],[[0,5]]]
    orders={k:list(range(6))for k in BASE}
    orders['TD']=[0,2,4,1,3,5]
    p=dict(slots=slots,family=[0,0,2,2,4,5],groups=[[0,0]]*5+[[0,1]],
           raw=[[i,[100*(-1)**i]*12] for i in range(6)],orders=orders,project=0,lm=[3,1,2,4,4,0])
    bank={i:np.asarray([[i*200000,j-5]for j in range(10)],dtype=np.int32)for i in range(6)}
    p['extra']=annotate(p,bank)
    q=dict(p,project=1)
    idx=[{0},{1}]
    assert comparisons(p,'asfnfa')==[(i,j,u)for j0,u in [([2,3],8),([4],4)]for i in [0,1]for j in j0]
    assert comparisons(q,'xmufsa')==[(4,3,1)]and comparisons(q,'auuuff')==[(0,4,1)]
    assert comparisons(q,'auuuuf')==[]
    assert partition([0,1],0,[p,q],[{1},{1}])==([],[0],[1])
    d,rec=calibrate([p,q],{0:'asfnfa',1:'xmufsa'},idx,bank)
    assert rec['source']=={'C':[0,1],'N':[0]}and rec['train']==[0,1]
    assert rec['inner'][1]['source']=={'C':[0],'N':[0]}
    order,s,v=predict(q,d,bank,rec['models'])
    assert all(x[-1]==5 for x in order.values())
    d,rec=calibrate([p],{},[set()],bank)
    order,s,v=predict(p,d,bank,rec['models'])
    assert all(order[k]==p['orders']['T0']and order[k+'D']==p['orders']['TD']for k in ARMS)
    assert len(order)==35 and all(not any(row)for k,row in s.items()if k[0] in 'CN')
    for test in ([[0,0,0],[0,-3,4]],[[10**9,-39827],[-1,0]]):
        assert norm(test).tolist()==[unit(x)for x in test]
    return True
if __name__=='__main__':print(exercise())
