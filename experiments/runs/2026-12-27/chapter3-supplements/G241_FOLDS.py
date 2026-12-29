"""G241: keep the first round and training authorization separate from scoring.
This module is independent of particular benchmark storage layouts.
"""
from collections import defaultdict,Counter
import math
from hashlib import sha256
import G241_MODEL as model
if not __debug__:raise RuntimeError('assertions required')
D4='defects4j'
DATA=(D4,'gitbugjava','humanevaljava')
digest=lambda b:sha256(b).hexdigest()

def split(info,keys,rev):
    assert set(info)==set(DATA)and set(keys)==set(DATA)
    assert len(info[D4])==488 and len({p[1]for p in info[D4]})==17
    assert all(a==b for a,b in info[D4]) and digest(b'Jsoup')in {b for a,b in info[D4]}
    for d,w in zip(DATA[1:],[b'Jsoup',b'HumanEval-Java']):
        assert {a for a,b in info[d]}=={digest(w)}
    assert all(len(info[d])==len(keys[d])for d in DATA)
    groups=defaultdict(list)
    for name in DATA:
        for i,(held,proj)in enumerate(info[name]):
            assert len(held)==len(proj)==64
            groups[name,held].append(i)
    assert len(groups)==19
    inverted=defaultdict(set)
    if rev:
        for j,record in enumerate(keys[D4]):
            for key in record:inverted[key].add(j)
    result=[]
    for (name,held),test in sorted(groups.items()):
        if rev:
            denied={i for i,(_,project)in enumerate(info[D4])if project==held}
            overlapping=set()
            for t in test:
                for key in keys[name][t]:overlapping.update(inverted.get(key,()))
            authorized=sorted(set(range(488))-denied-overlapping)
            drop=sorted(overlapping-denied);excluded=sorted(denied)
        else:
            target=set().union(*(keys[name][j]for j in test))
            authorized=[];drop=[];excluded=[]
            for j,(_,p)in enumerate(info[D4]):
                if p==held:excluded.append(j)
                elif not keys[D4][j].isdisjoint(target):drop.append(j)
                else:authorized.append(j)
        assert sorted(authorized+drop+excluded)==list(range(488))
        assert all(info[D4][j][1]!=held for j in authorized)
        if name==D4:assert test==excluded
        assert not set().union(*(keys[D4][j]for j in authorized))&set().union(*(keys[name][j]for j in test))
        result.append([name,held,test,authorized,drop,excluded])
    for d in DATA:
        assert sorted(j for n,_,test,*_ in result if d==n for j in test)==list(range(len(info[d])))
    return result

def experiment(designs,baseline,folds,label,rev):
    predictions={d:[None]*len(pools)for d,pools in designs.items()}
    history=[]
    for name,held,test,allowed,drop,excluded in folds:
        truth={j:label(j,rev)for j in allowed}
        fit=model.train(allowed,designs[D4],truth,rev)
        counts={k:sum(s.count(k)for s in truth.values())for k in 'asnfuxm'}
        history.append(dict(fold=[name,held],allowed=len(allowed),dropped=len(drop),
            excluded=len(excluded),test=len(test),counts=counts,fit=fit))
        for j in test:
            order=baseline[name][j]['R2']
            assert predictions[name][j]is None
            row=model.predict(order,designs[name][j],fit,rev)
            assert set(row)==set(model.TARGETS)
            predictions[name][j]=row
    assert all(p is not None for v in predictions.values()for p in v)
    return predictions,history

def compare(left,right):
    assert len(left)==len(right)==19
    for x,y in zip(left,right,strict=True):
        assert {k:v for k,v in x.items()if k!='fit'}=={k:v for k,v in y.items()if k!='fit'}
        model.check(x['fit'],y['fit'])

def summary(history,other,baseline,predictions):
    def bounds(v):return [min(v),max(v)]
    report={}
    for name in DATA:
        idx=[i for i,x in enumerate(history)if x['fold'][0]==name]
        subset=[history[i]for i in idx]
        stats={k:bounds([x[k]for x in subset])for k in ('allowed','dropped','excluded','test')}
        targets={}
        for k in model.FITS:
            counts={key:bounds([x['fit'][k]['counts'][key]for x in subset])for key in ('defects','positive','negative','mixed')}
            targets[k]=dict(counts=counts,
                newton=bounds([history[i]['fit'][k]['iterations']for i in idx]),
                bfgs=bounds([other[i]['fit'][k]['iterations']for i in idx]))
        stats['changed']={k:sum(item[k]!=src['R2']for item,src in zip(predictions[name],baseline[name],strict=True))for k in model.TARGETS}
        report[name]=dict(folds=len(idx),training=stats,models=targets)
    return report
