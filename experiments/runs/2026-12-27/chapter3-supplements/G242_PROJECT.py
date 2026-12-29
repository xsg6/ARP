"""G242. Anonymous first-round input geometry and training-only projections."""
import numpy as np
from collections import Counter
import G241_MODEL as model
import G214_MODEL as first,G214_CHECK as second
if not __debug__:raise RuntimeError('assertions required')
TAGS=('P','C','U')
STYLES=('0','1','5','10','W')
# Shared four-column order (three trained directions and agreement with other groups).
EXTRA=4

def vectors(p,indices,bank,rev):
    mat=[];light=[]
    for i in indices:
        key,s=p['raw'][i]
        u=bank[key];assert isinstance(u,np.ndarray) and u.ndim==2 and u.shape[0]==10 and 0<u.shape[1]<=1536
        assert u.dtype.kind=='i'and u.dtype.itemsize<=8 and len(s)==12
        mat.append(u);light.append(second.scale(s)if rev else first.unit(s))
    full=np.asarray(mat,np.int64)
    assert full.shape[0]==len(indices) and int(full.min())>=-1000000 and int(full.max())<=1000000
    return full,np.asarray(light,dtype=np.int64)

def unit(v,rev):
    z=second.rescale(v)if rev else first.norm(v)
    return np.asarray(z,dtype=np.int64)

def combine(parts,rev):
    if not parts:return None
    if len(parts)==1:return parts[0]
    def merge(side):
        if rev:return unit(sum(p[side]for p in parts[::-1]),True)
        return unit(np.sum([p[side]for p in parts],axis=0,dtype=np.int64),False)
    return (merge(0),merge(1))

def estimate(p,base,bank,seq,rev):
    # A defect contributes only if both classes occur in the same round and tier.
    leaders,matrix=base
    if not matrix:return {}
    assert len(seq)==len(p['slots'])
    partial={k:[]for k in TAGS}
    for ids in leaders:
        if len(ids)<2:continue
        v,w=vectors(p,ids,bank,rev)
        for goal in TAGS:
            yes,no=model.TYPES[goal]
            good=[j for j,i in enumerate(ids)if seq[i]in yes]
            bad=[j for j,i in enumerate(ids)if seq[i]in no]
            if not good or not bad:continue
            def diff(a):
                if rev:
                    weights=np.array([len(bad)if seq[i]in yes else -len(good)if seq[i]in no else 0 for i in ids],np.int64)
                    z=weights@a.reshape(len(ids),-1)
                    return unit(z.reshape(a.shape[1:]),True)
                return unit(len(bad)*a[good].sum(axis=0)-len(good)*a[bad].sum(axis=0),False)
            partial[goal].append((diff(v),diff(w)))
    return {k:combine(parts,rev)for k,parts in partial.items()if parts}

def fit_direction(states,allowed,rev):
    assert sorted(set(allowed))==sorted(allowed) and all(i in states for i in allowed)
    source={k:[i for i in sorted(allowed)if k in states[i]]for k in TAGS}
    out={k:combine([states[i][k]for i in source[k]],rev)for k in TAGS}
    return out,source

def similarity(p,base,bank,rev):
    leaders,matrix=base
    opposed={}
    if not matrix:return opposed
    for ids in leaders:
        if len(ids)==1:
            opposed[ids[0]]=([0]*10,0);continue
        v,w=vectors(p,ids,bank,rev)
        def terms(a):
            if rev:
                rest=np.stack([sum(a[j]for j in range(len(a))if j!=i)for i in range(len(a))])
                return np.sum(second.rescale(rest)*a,axis=-1,dtype=np.int64)
            remainder=a.sum(axis=0)-a
            return np.einsum('...d,...d->...',a,unit(remainder,False),dtype=np.int64)
        h=terms(v).tolist();u=terms(w).tolist()
        for j,i in enumerate(ids):opposed[i]=(h[j],u[j])
    return opposed

def points(v,static,rev):
    assert len(v)==10 and all(type(x)is int for x in v)and type(static)is int
    if rev:
        coeffs=[[int(j==9)for j in range(10)],[j%2 for j in range(10)],[1]*10,list(range(1,11))]
        return [static]+[sum(t*m for t,m in zip(v,weights,strict=True))for weights in coeffs]
    return [static,v[9],sum(v[1::2]),sum(v),sum(i*t for i,t in enumerate(v,1))]

def projections(p,base,bank,basis,offset,rev):
    ids=list(base[1]);out={}
    if not ids:
        assert not offset
        return out
    assert set(ids)==set(offset)
    v,s=vectors(p,ids,bank,rev)
    if rev:
        for j,i in enumerate(ids):
            z=[]
            for k in TAGS:
                d=basis[k]
                if d is None:a,b=[0]*10,0
                else:a,b=(v[j]*d[0]).sum(axis=1).tolist(),sum(x*y for x,y in zip(s[j].tolist(),d[1].tolist(),strict=True))
                z.append(points(a,b,True))
            out[i]=z+[points(*offset[i],True)]
    else:
        a=np.asarray([basis[k][0]if basis[k]is not None else np.zeros_like(v[0])for k in TAGS],np.int64)
        b=np.asarray([basis[k][1]if basis[k]is not None else np.zeros_like(s[0])for k in TAGS],np.int64)
        hs=np.einsum('npd,kpd->nkp',v,a,dtype=np.int64).tolist()
        ls=(s@b.T).tolist()
        for j,i in enumerate(ids):
            out[i]=[points(h,u,False)for h,u in zip(hs[j],ls[j],strict=True)]+[points(*offset[i],False)]
    return out

def add(base,measures,rev):
    layers,matrix=base
    assert set(measures)==set(matrix)
    result={s:(layers,{})for s in STYLES}
    if not matrix:return result
    for ids in layers:
        n=len(ids)
        for m,k in enumerate(STYLES):
            target=result[k][1]
            cols=[[measures[i][j][m]for i in ids]for j in range(EXTRA)]
            if rev:
                table=[]
                for col in cols:
                    perm=sorted(col)
                    table.append({v:2*perm.index(v)+perm.count(v)-n for v in set(col)})
                for j,i in enumerate(ids):target[i]=matrix[i]+tuple(a[c[j]]/n for a,c in zip(table,cols))
            else:
                for j,i in enumerate(ids):
                    target[i]=matrix[i]+tuple(sum((col[j]>v)-(col[j]<v)for v in col)/n for col in cols)
            assert all(len(target[i])==model.STATIC+EXTRA for i in ids)
    return result
