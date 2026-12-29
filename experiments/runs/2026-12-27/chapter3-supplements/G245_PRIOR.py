"""G245. Factor the regularization center out of supervision."""
import G241_MODEL as base
from G241_FOLDS import split,D4,DATA,digest,compare
if not __debug__:raise RuntimeError('assertions required')
design=base.design
FITS={g+c:(g,c)for g in 'PCU'for c in 'zr'}
FUSED={k:(k,)for k in FITS}
FUSED.update({'H'+x+y:('P'+x,'C'+y)for x in 'zr'for y in 'zr'})
TARGETS=tuple(FUSED)
EXISTING={'Pr':'P','Cz':'C','Ur':'U','Hrz':'H'}
def train(allowed,designs,truth,rev):
    data={g:base.batch(allowed,designs,truth,g,base.STATIC,rev)for g in 'PCU'}
    result={}
    for key,(goal,center)in FITS.items():
        # base.fit receives observations already labeled in batch. Its goal
        # argument only selects the regularization center and starting point.
        flag='C' if center=='z' else 'P'
        expected=([0.,0.] if center=='z'else[-1.,1.])+[0.]*25
        assert base.prior(flag,base.STATIC).tolist()==expected
        result[key]=base.fit(data[goal],flag,base.STATIC,rev)
    for g in 'PCU':assert result[g+'r']['counts']==result[g+'z']['counts']
    return result

def predict(order,features,fit,rev):
    assert set(fit)==set(FITS)
    return base.predict(order,features,fit,rev,FUSED)

def experiment(designs,baseline,folds,label,rev):
    predictions={d:[None]*len(pools)for d,pools in designs.items()}
    history=[]
    for name,held,test,allowed,drop,excluded in folds:
        truth={j:label(j,rev)for j in allowed}
        fit=train(allowed,designs[D4],truth,rev)
        counts={k:sum(s.count(k)for s in truth.values())for k in 'asnfuxm'}
        history.append(dict(fold=[name,held],allowed=len(allowed),dropped=len(drop),
            excluded=len(excluded),test=len(test),counts=counts,fit=fit))
        for j in test:
            order=baseline[name][j]['R2']
            assert predictions[name][j]is None
            row=predict(order,designs[name][j],fit,rev)
            assert set(row)==set(TARGETS)
            predictions[name][j]=row
    assert all(p is not None for v in predictions.values()for p in v)
    return predictions,history

def summary(history,other,baseline,predictions):
    def bounds(v):return [min(v),max(v)]
    report={}
    for name in DATA:
        idx=[i for i,x in enumerate(history)if x['fold'][0]==name]
        subset=[history[i]for i in idx]
        stats={k:bounds([x[k]for x in subset])for k in ('allowed','dropped','excluded','test')}
        targets={}
        for k in FITS:
            counts={key:bounds([x['fit'][k]['counts'][key]for x in subset])for key in ('defects','positive','negative','mixed')}
            targets[k]=dict(counts=counts,
                newton=bounds([history[i]['fit'][k]['iterations']for i in idx]),
                bfgs=bounds([other[i]['fit'][k]['iterations']for i in idx]))
        stats['changed']={k:sum(item[k]!=src['R2']for item,src in zip(predictions[name],baseline[name],strict=True))for k in TARGETS}
        report[name]=dict(folds=len(idx),training=stats,models=targets)
    return report
