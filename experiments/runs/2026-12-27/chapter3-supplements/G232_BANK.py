"""G232. Normalize the ten-position representation and compute shared permissions.
No scoring or training labels. The caller verifies the previous inventory.
"""
from collections import Counter,defaultdict
import numpy as np
from math import isqrt
if not __debug__:raise RuntimeError("assertions required")
N=1536
WIDTH=10*N
SCALE=10**6
D='defects4j'

def direct(data):
    # Finite float16 values * 2**24 are exact integers, with magnitude < 2**40.
    # Relative float64 error even for sequential summation of 1536 squares
    # is below 4e-13. Fall back to integer arithmetic within 1e-5 of a half.
    assert len(data)==WIDTH*2
    array=np.frombuffer(data,dtype='<f2').reshape(10,N).astype(np.float64)*16777216.
    assert np.isfinite(array).all()and np.all(array==np.trunc(array))and np.max(np.abs(array))<2**40
    sq=(array*array).sum(axis=1)
    assert np.all(sq>0)
    raw=np.abs(array)*SCALE/np.sqrt(sq)[:,None]
    nearest=np.floor(raw+0.5)
    out=(nearest*np.sign(array)).astype('<i4')
    for i in np.flatnonzero((np.abs(raw-nearest)>=0.49999).any(axis=1)):
        v=list(map(int,array[i]))
        total=sum(z*z for z in v)
        for j in np.flatnonzero(np.abs(raw[i]-nearest[i])>=0.49999):
            z=v[j];t=abs(z)*SCALE
            lo=isqrt(t*t//total)
            out[i,j]=(lo+int(4*t*t>=(2*lo+1)**2*total))*(-1 if z<0 else 1)
    assert np.any(out,axis=1).all() and np.all(np.abs(out)<=SCALE)
    return out.tobytes()

def independent(data,verify):
    assert len(data)==WIDTH*2
    words=np.frombuffer(data,dtype='<u2').reshape(10,N).tolist()
    result=[]
    for row in words:
        ints=list(map(verify.bits,row))
        assert any(ints)
        result.append(verify.normalize(ints))
    return np.asarray(result,dtype='<i4').tobytes()

def update(pool,old,signature,extras,rev):
    assert len(pool['slots'])==len(pool['raw'])==len(signature)
    out=[];additional=set()
    for (key,static),mapping in zip(pool['raw'],signature,strict=True):
        if mapping is None:
            assert key is None and static is None
            out.append([None,None]);continue
        x,z=mapping
        assert key==x and x in old and z in extras and len(static)==12
        assert len(extras[z])==2
        out.append([z,static])
        if not rev:additional.update([z,*extras[z]])
    if rev:
        new={k for k,v in out if k is not None}
        additional=new|{t for k in new for t in extras[k]}
    assert not any(key is None for key,_ in out)or all(key is None for key,_ in out)
    return out,old|additional

def partition(candidate,target,source,held,rev):
    # candidate already excludes held-out projects. Include all keys from all sources.
    if not rev:
        blocked=set().union(*(held[i]for i in target))
        keep=[i for i in candidate if not source[i]&blocked]
    else:
        keep=[i for i in candidate if all(source[i].isdisjoint(held[j])for j in target)]
    return keep

def record(pools,old,union,reverse,pause=lambda:None):
    train=pools[D]
    projects={p['project']for p in train}
    table=defaultdict(list)
    for d,rows in pools.items():
        assert len(rows)==len(old[d])==len(union[d])
        for j,row in enumerate(rows):
            assert old[d][j]<=union[d][j]
            table[d,row['held']].append(j)
    notes=[]
    for (d,t),target in sorted(table.items()):
        pause()
        notheld=[i for i,p in enumerate(train)if p['project']!=t]
        earlier=partition(notheld,target,old[D],old[d],reverse)
        joint=partition(notheld,target,union[D],union[d],reverse)
        assert set(joint)<=set(earlier)
        extra=sorted(set(earlier)-set(joint))
        if d==D:assert sorted(set(range(len(train)))-set(notheld))==target
        inner={}
        for p in sorted(projects-{t}):
            outer=lambda seq:[i for i in seq if train[i]['project']!=p]
            held=lambda seq:[i for i in seq if train[i]['project']==p]
            base=partition(outer(earlier),held(earlier),old[D],old[D],reverse)
            shared=partition(outer(joint),held(joint),old[D],old[D],reverse)
            strict=partition(outer(joint),held(joint),union[D],union[D],reverse)
            assert set(strict)<=set(shared)
            inner[p]=dict(target=held(joint),previous_target=held(earlier),previous=base,shared=shared,train=strict,
                   extra=sorted(set(shared)-set(strict)),dropped=sorted(set(base)-set(strict)),
                   restored=sorted(set(strict)-set(base)))
        notes.append(dict(name=d,held=t,test=target,previous=earlier,permission=joint,extra=extra,inner=inner))
    return notes

def describe(notes):
    n=Counter();folds=[]
    for i,t in enumerate(notes):
        rows=t['inner'].values()
        a=dict(fold=i+1,dataset=t['name'],test=len(t['test']),earlier=len(t['previous']),joint=len(t['permission']),
          lost=len(t['extra']),inner=len(t['inner']),active=sum(bool(v['target'])for v in rows))
        for name in ['previous','shared','train','extra','dropped','restored']:
            a['inner_'+name]=sum(len(v[name])for v in rows if v['target'])
        a['missing_inner_targets']=sum(not x['target'] and bool(x['previous_target'])for x in rows)
        a['previous_without_target']=sum(len(x['previous'])for x in rows if not x['target']and x['previous_target'])
        assert a['joint']+a['lost']==a['earlier']and a['inner_train']+a['inner_extra']==a['inner_shared']
        assert a['inner_train']+a['inner_dropped']==a['inner_previous']+a['inner_restored']
        n.update({k:v for k,v in a.items()if k not in ('dataset','fold')})
        folds.append(a)
    return dict(totals=dict(n),folds=folds)

def demo(ref):
    a=np.random.default_rng(20261229)
    for scale in (5e-7,0.01,1.,21.,2500):
        w=(a.uniform(-scale,scale,(10,N))).astype('<f2')
        w[0,:8]=[-0.,0.,1.,-1.,65504.,-65504.,6e-8,-6e-8]
        b=w.tobytes()
        assert direct(b)==independent(b,ref)
    for value in [0.,np.inf,-np.inf,np.nan]:
        b=np.full((10,N),value,dtype='<f2').tobytes()
        try:direct(b)
        except AssertionError:pass
        else:raise AssertionError("unexpected vector")
    def item(n):return dict(project=n,held=n)
    p={D:[item(j)for j in 'aabbcd'],'out':[item('x')]}
    x={D:[{j}for j in [1,2,3,4,2,6]],'out':[{6}]}
    z={D:[a|{v}for a,v in zip(x[D],[11,12,13,14,13,15])],'out':[{6,11}]}
    r=record(p,x,z,False)
    assert r==record(p,x,z,True)
    assert r[-1]['permission']==[1,2,3,4]and r[-1]['extra']==[0]
    assert describe(r)['totals']['lost']>=1
    pp={D:[item(j)for j in 'abc'],'out':[item('x')]}
    dd={D:[{1},{2},{3}],'out':[{1}]}
    now={D:[{1},{2,4},{3}],'out':[{1,4}]}
    for rev in (False,True):
        u=describe(record(pp,dd,dd,rev))['folds'][-1]
        assert u['missing_inner_targets']==u['previous_without_target']==0
        u=describe(record(pp,dd,now,rev))['folds'][-1]
        assert u['missing_inner_targets']==u['previous_without_target']==1
    m=dict(slots=[0,1],raw=[['k',[0]*12],['k',[1]*12]])
    for rev in (False,True):
        data,u=update(m,{'k'},[['k','a'],['k','b']],{'a':['c','d'],'b':['e','f']},rev)
        assert u==set('kabcdef') and data[0][0]=='a'and data[1][0]=='b'
    return True
