"""Three-way project rotations with paired old/new training and frozen caps."""
from hashlib import sha256
from collections import Counter
if not __debug__:raise RuntimeError("assertions required")
ID=lambda project:sha256(project.encode()).hexdigest()
A={ID(k)for k in ('Closure','Mockito','Time')}
B={ID(k)for k in ('Chart','Math','Lang')}
ROLES=('ABC','BCA','CAB')
FIXED=('B','B0','T0','TD','I0','AD','Q','QD','XS','XSD','X0','X0D')
VARY=tuple(q+m+d for q in ('X','Z')for m in ('1','5','10','W')for d in ('','D'))
METHODS=FIXED+VARY
assert len(set(METHODS))==len(METHODS)==28

def cut(enroll,target,ids,rev):
    if rev:
        remove={i for j in target for i in enroll if not ids[j].isdisjoint(ids[i])}
        return sorted(set(enroll)-remove)
    stop=set().union(*(ids[i]for i in target))
    return [i for i in enroll if not stop&ids[i]]

def plans(pool,ids,rev=False):
    assert len(pool)==len(ids)>0 and all(p['held']==p['project']for p in pool)
    active=set(p['project']for p in pool)
    assert not A&B and A|B<=active and active-(A|B)
    scope={'A':A,'B':B,'C':active-A-B}
    folds=[]
    for roles in ROLES:
        groups=[scope[k]for k in roles]
        train,select,test=[[i for i,t in enumerate(pool)if t['project']in g]for g in groups]
        assert sorted(train+select+test)==list(range(len(pool)))
        permitted=cut(train,select+test,ids,rev)
        setting=cut(select,test,ids,rev)
        assert permitted and set(permitted)<=set(train)and set(setting)<=set(select)
        assert not set(permitted)&set(select+test)
        eligible=sorted({pool[i]['project']for i in permitted})
        inner={}
        for p in eligible:
            kept=[i for i in permitted if pool[i]['project']!=p]
            hold=[i for i in permitted if i not in kept]
            inner[p]=dict(train=cut(kept,hold,ids,rev),hold=hold)
        folds.append(dict(roles=roles,fitting=train,selection=select,assessment=test,train=permitted,dev=setting,inner=inner))
    assert all(sorted(i for v in folds for i in v[k])==list(range(len(pool)))for k in ('fitting','selection','assessment'))
    return folds

def combine(x,z,ad):
    assert all(x[k]==z[k]for k in FIXED if k!='AD')
    out={k:x[k]for k in FIXED if k!='AD'}
    out['AD']=ad
    for k in VARY:out[k]=(x if k[0]=='X'else z)['X'+k[1:]]
    assert set(out)==set(METHODS)
    for m in out:
        assert sorted(out[m])==list(range(len(x['B'])))
        if m.endswith('D')and m[:-1]in out:assert out[m][:1]==out[m[:-1]][:1]
    return out

def check_counts(notes,logs,orders,compare,rev):
    report={};all_test=[]
    assert len(notes)==len(logs)==len(orders)==3
    for fold,data,ranks in zip(notes,logs,orders,strict=True):
        eligible=fold['train'];dev=fold['dev'];test=fold['assessment']
        assert set(data)=={'X','Z'}
        for mode in data.values():
            assert mode['allowed']==eligible and set(mode['inner'])==set(fold['inner'])
            for p,scope in mode['inner'].items():
                allowed=fold['inner'][p]
                assert allowed['hold']==scope['hold']and allowed['train']==scope['train']
                assert set(scope['skipped'])==set(eligible)-set(allowed['hold'])-set(allowed['train'])
            assert len(mode['models'])==10
        x=data['X'];z=data['Z']
        for k in ('allowed','source','train','inner','pairs'):assert x[k]==z[k]
        for k in ('XS','X0','XL'):assert x['models'][k]==z['models'][k]
        assert set(x['projected'])==set(z['projected'])
        for k,v in x['projected'].items():compare(v,z['projected'][k])
        assert sorted(map(int,ranks))==sorted(dev+test)
        assert all(set(r)==set(METHODS)for r in ranks.values())
        n=report[fold['roles']]=dict(fitting=len(fold['fitting']),selection=len(fold['selection']),test=len(test),
          train=len(eligible),dev=len(dev),supervised=len(x['train']),pairs=len(x['pairs']),inner=len(x['inner']),
          n_train=len(x['source']['N']),pre_ranked=len(ranks),dev_pools=sum(bool(ranks[str(i)]['B']) for i in dev),
          test_pools=sum(bool(ranks[str(i)]['B']) for i in test),test_candidates=sum(len(ranks[str(i)]['B'])for i in test))
        n['train_excluded']=n['fitting']-n['train'];n['dev_excluded']=n['selection']-n['dev']
        all_test+=test
    assert sorted(all_test)==list(range(488))and sum(v['test_pools']for v in report.values())==483
    assert sum(v['test_candidates']for v in report.values())==16366
    return dict(verified=True,methods=len(METHODS),models=60,folds=3,groups=488,totals=report)

def demo():
    names=sorted(A)+sorted(B)+[ID('a'),ID('b'),ID('c')]
    tiny=[dict(project=q,held=q)for q in names]
    keys=[{i}for i in range(9)]
    keys[1].update([5,8]);keys[3].add(6)
    r=plans(tiny,keys)
    assert r==plans(tiny,keys,True)
    assert r[0]['train']==[0,2]and r[0]['dev']==[4,5]
    assert r[1]['train']==[4] and r[1]['dev']==[6,7]
    assert r[2]['train']==[7] and r[2]['dev']==[0,2]
    ranks={k:[0,1]for k in METHODS};other=dict(ranks,X1=[1,0],X1D=[1,0])
    u=combine(ranks,other,[1,0])
    assert u['Z1']==[1,0]and u['X1']==[0,1]and u['AD']==[1,0]
    return True
