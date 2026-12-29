"""Independent G214 audit. Reverse pairs, inverse BFGS, separate integer checks."""
import numpy as np
import math
from collections import defaultdict,Counter
from itertools import product
from fractions import Fraction
if not __debug__:raise RuntimeError()
def scale(x):
    items=list(map(int,x))
    denom=sum(i**2 for i in items)
    if not denom:return items
    return [((math.isqrt((i*2000000)**2//denom)+1)//2)*(-1 if i<0 else 1) for i in items]

def rescale(matrix):
    # Reconstruct nearest magnitudes via doubled ratios. Use exact integers near boundaries.
    v=np.asarray(matrix,np.int64)
    rows=v.reshape(-1,v.shape[-1])
    assert v.shape[-1]<=1536 and abs(v).max()<=10**10
    floats=rows.astype(np.float64)
    square=np.einsum("ij,ij->i",floats,floats)
    ratios=2000000.0*np.abs(floats)/np.where(square[:,None]==0,1,np.sqrt(square)[:,None])
    result=(ratios.astype(np.int64)+1)//2*np.sign(rows)
    for j in np.flatnonzero(np.min(np.abs(ratios-(2*np.abs(result)-1)),axis=1)<=0.0001):
        result[j]=scale(rows[j])
    # Also test values just beneath a half step.
    for j in np.flatnonzero(np.min(np.abs(ratios-(2*np.abs(result)+1)),axis=1)<=0.0001):
        result[j]=scale(rows[j])
    return result.reshape(v.shape)

def model_set():
    out={'XS':[],'XJ':['C10','N10'],'XA':['A10'],'XL':['L'],'U10':['C10','N10','A10']}
    for k in ['0','1','5','10','W']:out['X'+k]=[x+k for x in 'CNA']
    return out

def group(p,i):
    a,b=p['groups'][i]
    return 2*a+b

def by_class(p,indices):
    q=defaultdict(list)
    for i in indices:q[p['family'][i]].append(i)
    return q

def blocks(p,ids,bank):
    classes=by_class(p,ids)
    vec=[];static=[]
    for j in sorted(classes):
        members=classes[j]
        v=np.zeros_like(bank[p['raw'][members[0]][0]],dtype=np.int64)
        b=[0]*12
        for i in members:
            w,t=p['raw'][i]
            v+=bank[w]
            b=[l+r for l,r in zip(b,scale(t),strict=True)]
        vec.append(v);static.append(scale(b))
    return sorted(classes),rescale(vec),np.asarray(static,np.int64)

def training(p,y):
    if not p['raw']or p['raw'][0][0]is None:return [],[]
    positive=[i for i,v in enumerate(y)if v in 'sa']
    if not positive:return [],[]
    k=min(group(p,i)for i in positive)
    return [i for i in positive if group(p,i)==k],[i for i,v in enumerate(y)if v in 'nf'and group(p,i)==k]

def representation(p,y,bank):
    results={}
    good,bad=training(p,y)
    if not good or not bad:return results
    _,a,b=blocks(p,good,bank)
    for key,choices in [('N',[i for i in bad if y[i]=='n']),('C',bad)]:
        if not choices:continue
        _,x,t=blocks(p,choices,bank)
        v=np.zeros_like(a[0]);s=np.zeros_like(b[0])
        for j,k in product(range(len(a)),range(len(x))):
            v+=a[j]-x[k]
            s+=b[j]-t[k]
        results[key]=rescale(v),scale(s)
    return results

def directions(pool,indices,source):
    assert set(source)=={'C','N'}
    result={}
    for key in source:
        ids=sorted(i for i in indices if key in pool[i])
        assert ids==source[key]
        if not ids:
            result[key]=(None,None);continue
        if len(ids)==1:
            result[key]=pool[ids[0]][key];continue
        samples=[pool[i][key]for i in ids]
        vec=rescale(sum(t[0]for t in samples))
        static=scale([sum(a)for a in zip(*(v for z,v in samples),strict=True)])
        result[key]=vec,static
    return result

def affinity(p,bank):
    if not p['raw']or p['raw'][0][0]is None:return {}
    out={k:[]for k in ['A0','A1','A5','A10','AW']}
    n=len(p['raw'])
    universe=list(range(n))
    profile={}
    for layer in sorted({group(p,i)for i in universe}):
        members=[i for i in universe if group(p,i)==layer]
        keys,h,s=blocks(p,members,bank)
        hd=[];sd=[]
        for j,u in enumerate(keys):
            outside=[i for i in range(len(keys))if i!=j]
            hd.append(sum((h[k]for k in outside),np.zeros_like(h[0])))
            sd.append(scale(sum((s[k]for k in outside),np.zeros_like(s[0]))))
        normalized=rescale(hd)
        for i in members:
            ix=keys.index(p['family'][i])
            profile[i]=normalized[ix],sd[ix]
    for i,(window,base)in enumerate(p['raw']):
        vector,static=profile[i]
        q=np.einsum("ij,ij->i",bank[window],vector,dtype=np.int64).tolist()
        out['A0'].append(sum(map(int.__mul__,static,scale(base))))
        out['A1'].append(q[9])
        out['A5'].append(q[1]+q[3]+q[5]+q[7]+q[9])
        out['A10'].append(sum(q))
        out['AW'].append(sum(sum(q[t:])for t in range(10)))
    out['L']=p['lm']
    return out

def projections(pool,bank,model):
    result={}
    if not pool['raw']or pool['raw'][0][0]is None:return result
    for k,(v,b)in model.items():
        for j in ('0','1','5','10','W'):result[k+j]=[]
        for name,s in pool['raw']:
            z=scale(s)
            result[k+'0'].append(0 if b is None else sum(map(int.__mul__,b,z)))
            vec=np.einsum('ij,ij->i',bank[name],v,dtype=np.int64).tolist()if v is not None else [0]*10
            for m in [1,5,10]:
                result[k+str(m)].append(sum(t for j,t in enumerate(vec,1)if m*j%10==0))
            result[k+'W'].append(sum(sum(vec[i:])for i in range(10)))
    result.update(pool["extra"])
    return result

def points(p,scores):
    s=p['slots'];names=p['family'];n=len(s)
    factor=math.lcm(*range(61,71))
    def fusion(indices):
        m=[0]*4
        for j in indices:
            for c,r in s[j]:
                m[c]=max(m[c],factor//(61+r))
        return sum(m)*60/factor
    given=p['orders']['T0']
    out=[]
    for i in range(n):
        layer=[j for j in range(n) if group(p,i)==group(p,j)]
        idx=1+sum(given.index(j)<given.index(i)for j in layer)
        common=[-math.log(idx)]
        for c in [0,1,2,3]:
            pos=[r+1 for m,r in s[i]if m==c]
            common.extend([float(bool(pos)),1./min(pos)if pos else 0.])
        common.append(fusion([i]));common.append(fusion([j for j in range(n)if names[j]==names[i]]))
        common.extend(a/(len({c for c,_ in s[i]})*1000000)for a in p['raw'][i][1])
        signal={}
        for k,v in scores.items():
            l=sorted(v[j]for j in layer)
            signal[k]=(2*l.index(v[i])+l.count(v[i])-len(l))/len(l)
        out.append((common,signal))
    return out

def matrix(desc,keys):
    return np.asarray([c+[s[k]for k in keys]for c,s in desc],np.float64)

def bfgs(x,prob,dim,primary):
    # x stores a negative candidate minus a positive one.
    center=np.array([1.]+[0.]*(dim-1))
    def measure(w):
        mu=x@w
        assert np.max(np.abs(mu))<300
        residual=w-center
        L=prob@np.log1p(np.exp(mu))+(residual@residual)/40
        G=residual/20+(prob/(1+np.exp(-mu)))@x
        return float(L),G
    z=center.copy();h=np.identity(dim)*4
    if len(x)==0:
        assert primary['loss']==primary['grad']==primary['n']==0 and z.tolist()==primary['w']
        return z,0
    loss,g=measure(z)
    for j in range(180):
        if np.max(np.abs(g))<=3e-14:break
        step=-h@g
        fac=1.
        for _ in range(55):
            candidate=z+step*fac
            new,d=measure(candidate)
            if new<=loss+fac*(g@step)/10000+2e-15:break
            fac=fac/2
        else:raise ArithmeticError('line search')
        dx=candidate-z;dg=d-g
        curvature=dx@dg
        if curvature>1e-31:
            a=np.eye(dim)-np.outer(dx,dg)/curvature
            h=a@h@a.T+np.outer(dx,dx)/curvature
        else:
            assert np.max(np.abs(d))<=1e-11
            z,loss,g=candidate,new,d
            break
        z,loss,g=candidate,new,d
    else:raise ArithmeticError('BFGS iterations')
    actual=np.array(primary['w'])
    v,t=measure(actual)
    assert max(abs(v-loss),abs(loss-primary['loss']),abs(v-primary['loss']))<=1e-12
    assert max(np.max(abs(t)),np.max(abs(g)),primary['grad'])<=1e-9 and np.max(abs(z-actual))<=1e-9
    return z,j

def certify(pools,truth,ids,bank,record,stop):
    permit=sorted(truth)
    assert record['allowed']==permit
    pool={};matches={}
    for j in permit:
        if j%16==0:stop()
        p=pools[j];y=truth[j]
        pool[j]=representation(p,y,bank)
        if 'C'not in pool[j]:continue
        pos,neg=training(p,y)
        a=Counter(p['family'][i]for i in pos);b=Counter(p['family'][i]for i in neg)
        row=[(i,k,len(a)*len(b)*a[p['family'][k]]*b[p['family'][i]])for i in neg for k in pos]
        assert row and sum(Fraction(1,t)for _,_,t in row)==1
        matches[j]=row
    assert sorted(matches)==record['train']
    assert sorted(record['pairs'])==sorted([j,b,a,w]for j,z in matches.items()for a,b,w in z)
    assert set(record['inner'])=={pools[j]['project']for j in permit}
    obs={};history={}
    for k,fold in record['inner'].items():
        stop()
        keep=lambda j:pools[j]['project']!=k
        test=[j for j in permit if not keep(j)]
        use=[j for j in permit if keep(j)and all(ids[j].isdisjoint(ids[i])for i in test)]
        excluded=sorted(set(permit)-set(test+use))
        need=sorted(matches.keys()&set(test))
        assert [fold[t]for t in ('train','hold','skipped','test')]==[use,test,excluded,need]
        local=directions(pool,use,fold['source'])
        for i in need:
            assert i not in obs
            y=history[str(i)]=projections(pools[i],bank,local)
            obs[i]=points(pools[i],y)
    assert record['projected']==history and obs.keys()==matches.keys()
    assert set(record['models'])==set(model_set())
    direct=directions(pool,permit,record['source'])
    fitted={};iters=[]
    for label,keys in model_set().items():
        stop()
        blocks=[];weights=[]
        for i,items in matches.items():
            features=matrix(obs[i],keys)
            blocks.extend(features[a]-features[b]for a,b,w in items)
            weights.extend(float(Fraction(1,len(matches)*(len(items)if label=="U10"else w))) for a,b,w in items)
        params=record['models'][label]
        assert len(blocks)==len(record['pairs'])==params['n']
        check,it=bfgs(np.array(blocks),np.array(weights),23+len(keys),params)
        fitted[label]=check.tolist()
        iters.append(it)
    return direct,fitted,iters

def by_score(p,values):
    rank=sorted(range(len(values)),key=lambda i:(group(p,i),-values[i],p['orders']['T0'].index(i)))
    remain=rank.copy()
    spread=[]
    while remain:
        layer=min(group(p,i)for i in remain)
        found=set()
        for i in list(remain):
            f=p['family'][i]
            if group(p,i)==layer and f not in found:
                spread.append(i);remain.remove(i);found.add(f)
    return rank,spread

def verify(p,bank,weights,params,fitted,entry,frozen,scaled):
    obs=projections(p,bank,weights)
    assert obs==frozen and set(p['orders'])==set("B B0 I I0 R R0 T0 D0 TD Repair FFT LoRA Base".split())
    assert set(entry)==set(p['orders'])|{k+s for k in [*fitted,'Q']for s in ('','D')}
    assert all(entry[k]==v for k,v in p['orders'].items())
    n=len(p['slots'])
    for seq in entry.values():assert sorted(seq)==list(range(n))
    if not obs:
        assert not scaled
        for k in [*fitted,'Q']:
            assert entry[k]==entry['T0'] and entry[k+'D']==entry['TD']
        return
    assert by_score(p,p['lm'])==(entry['Q'],entry['QD'])
    data=points(p,obs)
    assert scaled.keys()==fitted.keys()
    for method,keys in model_set().items():
        xx=matrix(data,keys).tolist()
        for choice,w in enumerate((params[method]['w'],fitted[method])):
            scores=[round(1e8*math.fsum(map(float.__mul__,w,row)))for row in xx]
            if choice==0:assert scores==scaled[method]
            rank,spread=by_score(p,scores)
            if rank!=entry[method]or spread!=entry[method+'D']:
                error=ArithmeticError('different orders')
                error.diagnostic=dict(method=method,order=rank,diverse=spread,first=entry[method],other=entry[method+'D'],
                    values=scores,original=scaled[method],source=choice)
                raise error
