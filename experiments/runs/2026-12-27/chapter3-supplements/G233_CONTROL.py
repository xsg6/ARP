"""Joint eligibility, invariant controls and reuse checks for the spacing comparison."""
from collections import Counter
if not __debug__:raise RuntimeError("assertions required")
VERSIONS=('X','Z')
STATIC=('XS','X0','XL')
SHARED=('B','B0','I','I0','R','R0','T0','D0','TD','Repair','FFT','LoRA','Base','Q','QD')
CONTROLS=SHARED+tuple(k+t for k in STATIC for t in ('','D'))
FOCUS=('1','5','10','W')
POS=('L','C0','N0','A0')
D='defects4j'

def reusable(log,allowed,rev=False):
    for k in ('name','held','test'):assert log[k]==allowed[k]
    assert log['permission']==allowed['previous']
    if log['permission']!=allowed['permission']:return False
    old=log['fit']['inner']
    groups={k:v for k,v in allowed['inner'].items()if v['target']}
    assert set(groups)==set(old)
    for k,v in groups.items():
        assert old[k]['hold']==v['target']and old[k]['train']==v['previous']
    if rev:
        return not any(set(old[k]['train'])^set(groups[k]['train'])for k in groups)
    return all(v['train']==old[k]['train']for k,v in groups.items())

def compare_orders(left,right):
    assert set(left)==set(right) and len(left)==35
    assert all(left[k]==right[k]for k in CONTROLS)
    n=len(left['B'])
    for mode in (left,right):
        assert all(sorted(v)==list(range(n))for v in mode.values())
        for k in ['XS','X0','XL','X1','X5','X10','XW','XJ','XA','U10','Q']:
            assert mode[k][:1]==mode[k+'D'][:1]

def compare_scores(ls,rs):
    assert set(ls)==set(rs)
    if ls:assert all(ls[k]==rs[k]for k in POS)

def compare_fit(left,right):
    for k in ('name','held','test','permission','excluded','blocked','conflict','training'):
        assert left[k]==right[k]
    x=left['fit'];y=right['fit']
    for k in ('allowed','source','inner','train','pairs'):assert x[k]==y[k]
    for key in STATIC:assert x['models'][key]==y['models'][key]
    assert set(x['projected'])==set(y['projected'])
    for ix,v in x['projected'].items():compare_scores(v,y['projected'][ix])
    assert set(left['features'])==set(right['features'])==set(map(str,left['test']))
    for k,(f,z) in left['features'].items():
        a,b=right['features'][k]
        compare_scores(f,a)
        assert set(z)==set(b)
        if z:assert all(z[k]==b[k]for k in STATIC)

def factors(left,right,records,checks):
    for old,new in zip(records['X'],records['Z'],strict=True):compare_fit(old,new)
    count=Counter()
    assert len(records['X'])==len(records['Z'])==len(checks)==19
    assert set(left)==set(right)
    for key in left:
        for l,r in zip(left[key],right[key],strict=True):
            compare_orders(l,r)
            count.update(assigned=1,nonempty=int(bool(l['B'])))
    assert count['assigned']==740 and count['nonempty']==735
    return dict(verified=True,models=380,orders=51450,folds=19,controls=len(CONTROLS),
          assigned=740,pools=735,reused=sum(checks),refitted=19-sum(checks),
          natural_fits=19,old_fits=19-sum(checks))

def demo():
    prev=dict(name=D,held='a',test=[3],permission=[0,1,2],fit=dict(inner={'b':dict(train=[2],hold=[0,1]),'c':dict(train=[1],hold=[2])}))
    q=dict(name=D,held='a',test=[3],previous=[0,1,2],permission=[0,1,2],
      inner={'b':dict(previous=[2],train=[2],target=[0,1]),'c':dict(previous=[1],train=[1],target=[2])})
    for flag in (False,True):
        assert reusable(prev,q,flag)
        assert not reusable(prev,dict(q,permission=[0,1]),flag)
        v=dict(q['inner'],c=dict(q['inner']['c'],train=[]))
        assert not reusable(prev,dict(q,inner=v),flag)
    allkeys=CONTROLS+tuple(k+t for k in ('X1','X5','X10','XW','XJ','XA','U10')for t in ('','D'))
    x={k:[0,1,2]for k in allkeys}
    compare_orders(x,dict(x,X10=[1,2,0],X10D=[1,0,2]))
    for y in (dict(x,X0=[0,2,1]),dict(x,X10D=[1,2,0])):
        try:compare_orders(x,y)
        except AssertionError:pass
        else:raise AssertionError("control or first rank changed")
    return True
