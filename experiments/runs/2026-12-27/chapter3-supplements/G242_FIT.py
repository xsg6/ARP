"""G242. Leave whole projects out for both the projection and the calibrator.
Code reads no files. Production labels are supplied for one outer permission at a time.
"""
from collections import Counter,defaultdict
import G242_PROJECT as projection
import G241_MODEL as model
import G239_GROUPS as vote
if not __debug__:raise RuntimeError('assertions required')
STYLES=projection.STYLES
MODES={'P10':('P',),'C10':('C',),'U10':('U',),'H10':('P','C')}
MODELS=tuple(model.TARGETS)+('H0','H1','H5','HW')+tuple(MODES)
DIM=model.STATIC+projection.EXTRA
assert len(MODELS)==len(set(MODELS))==13

def family(p,bank,rev):
    old=(vote.independent if rev else vote.schedule)(p)
    vote.verify(p,old)
    raw=model.design(p,old['R2'],rev)
    local=projection.similarity(p,raw,bank,rev)
    return old,raw,local

def materialize(pool,bank,rev,guard):
    out=[]
    for j,p in enumerate(pool):
        if j%64==0:guard()
        out.append(family(p,bank,rev))
    return out

def partition(data,keys,allowed,rev):
    projects=sorted({data[i]['project']for i in allowed})
    assert len(set(allowed))==len(allowed)
    records=[]
    if rev:
        by=defaultdict(list);exclusions=defaultdict(set)
        for j in allowed:
            group=data[j]['project'];by[group].append(j)
            for x in keys[j]:exclusions[x].add(j)
    for k in projects:
        if rev:
            test=by[k];cross=set()
            for i in test:
                for x in keys[i]:cross.update(exclusions[x])
            excluded=sorted(cross-set(test))
            train=sorted(set(allowed)-cross-set(test))
        else:
            test=[i for i in allowed if data[i]['project']==k]
            frozen=set().union(*(keys[i]for i in test))
            excluded=[];train=[]
            for j in allowed:
                if data[j]['project']!=k:
                    (excluded if frozen&keys[j]else train).append(j)
        assert sorted(train+test+excluded)==sorted(allowed)
        assert all(data[j]['project']!=k for j in train)
        assert not set().union(*(keys[x]for x in test))&set().union(*(keys[x]for x in train))
        records.append((k,test,train,excluded))
    assert sorted(i for _,test,*_ in records for i in test)==sorted(allowed)
    return records

def transform(items,material,subset,bank,state,training,rev,guard):
    directions,used=projection.fit_direction(state,training,rev)
    assert all(set(ids)<=set(training)for ids in used.values())
    samples={s:{}for s in STYLES}
    for pos,j in enumerate(subset):
        if pos%64==0:guard()
        votes,features,local=material[j]
        points=projection.projections(items[j],features,bank,directions,local,rev)
        v=projection.add(features,points,rev)
        for mode in STYLES:samples[mode][j]=v[mode]
    return samples,used

def fit(pools,keys,bank,shared,allow,truth,rev,guard):
    assert len(allow)==len(truth)and set(allow)==set(truth)
    state={}
    for j,i in enumerate(allow):
        if j%64==0:guard()
        assert len(truth[i])==len(pools[i]['slots'])
        state[i]=projection.estimate(pools[i],shared[i][1],bank,truth[i],rev)
    train={k:{}for k in STYLES};per_fold=[]
    for name,held,source,overlap in partition(pools,keys,allow,rev):
        part,used=transform(pools,shared,held,bank,state,source,rev,guard)
        for style in STYLES:
            assert not set(train[style])&set(part[style])
            train[style].update(part[style])
        per_fold.append(dict(project=name,test=held,source=source,overlap=overlap,directions=used))
    static={i:shared[i][1]for i in allow}
    fitted={'baseline':model.train(allow,static,truth,rev)}
    for style in STYLES:
        guard()
        assert set(train[style])==set(allow)
        settings={k:(k,DIM)for k in ('P','C','U')if style=='10'or k!='U'}
        fitted[style]=model.train(allow,train[style],truth,rev,settings)
        for k,z in fitted[style].items():
            assert z['counts']==fitted['baseline'][k]['counts']
    assert sum(map(len,fitted.values()))==16
    return state,fitted,per_fold

def apply(query,material,test,bank,state,allow,fitted,rev,guard):
    extra,used=transform(query,material,test,bank,state,allow,rev,guard)
    predictions={}
    for i in test:
        base,features,_=material[i]
        order=base['R2']
        row=model.predict(order,features,fitted['baseline'],rev)
        for style in STYLES:
            names=MODES if style=='10'else{'H'+style:('P','C')}
            row.update(model.predict(order,extra[style][i],fitted[style],rev,names))
        assert set(row)==set(MODELS)
        assert all(len(order)==len(r)for r in row.values())
        if not features[1]:assert all(r==order for r in row.values())
        predictions[i]=row
    assert len(predictions)==len(test)
    return predictions,used

def compare(x,y):
    assert set(x)==set(y)=={'baseline',*STYLES}
    for k in x:model.check(x[k],y[k])

def run(pools,keys,bank,folds,labels,rev,guard):
    home='defects4j';base=pools[home];info=keys[home]
    common={name:materialize(items,bank,rev,guard)for name,items in pools.items()}
    complete={name:[None]*len(rows)for name,rows in pools.items()}
    report=[]
    for n,(d,held,test,allow,drop,excluded)in enumerate(folds):
        guard()
        assert len(set(test))==len(test)and test
        assert sorted(allow+drop+excluded)==list(range(len(base))) and allow==sorted(allow)
        assert all(pools[d][j]['held']==held for j in test)
        assert all(base[j]['project']!=held for j in allow)
        assert not set().union(*(keys[d][i]for i in test))&set().union(*(info[j]for j in allow))
        if d==home:assert set(excluded)==set(test)
        y={i:labels(i,rev)for i in allow}
        state,fitted,inner=fit(base,info,bank,common[home],allow,y,rev,guard)
        results,used=apply(pools[d],common[d],test,bank,state,allow,fitted,rev,guard)
        for i in test:
            assert complete[d][i]is None
            complete[d][i]=results[i]
        report.append(dict(fold=[d,held,test,allow,drop,excluded],inner=inner,directions=used,models=fitted))
        print('completed projection',n+1,flush=True)
    assert all(item is not None for panel in complete.values()for item in panel)
    return complete,report
