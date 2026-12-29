"""Outcome-free cache tests on tiny generated arrays and invented training labels."""
import numpy as np
import G242_FIT as fit,G242_PROJECT as project,G241_MODEL as base
if not __debug__:raise RuntimeError('assertions required')
def demo():
    rng=np.random.default_rng(242)
    bank={}
    def make(i,project_name):
        kw=dict(held=project_name,project=project_name)
        if i==1:
            return dict(kw,slots=[],family=[],groups=[],orders={'TD':[]},raw=[])
        order=[];raw=[]
        for j in range(10):
            token=str((i,j))
            if i!=2:
                bank[token]=project.first.norm(rng.integers(-500,500,size=(10,14)))
                if j==4:bank[token]=bank[str((i,3))]
                raw.append([token,rng.integers(-100000,100000,12).tolist()])
            else:raw.append([None,None])
        # IDs are indexed by earliest encounter. All ten slots on one source.
        pool=dict(kw,slots=[[[i%4,j]]for j in range(10)],family=[0,1,2,3,4,5,0,1,8,9],
                  groups=[[0,0]]*8+[[1,0]]*2,orders=dict(TD=list(range(10))),raw=raw)
        return pool
    d='defects4j'
    home=[make(i,str(i//4))for i in range(12)]
    data={d:home,'other':[make(30,'extra')]}
    keys={d:[{i}for i in range(12)],'other':[{2}]}
    keys[d][8].add(3)
    y={i:('afnnusfmxa'[i%4:]+'afnnusfmxa'[:i%4])if i!=1 else ''for i in range(12)}
    folds=[]
    for k in range(3):
        test=[4*k+i for i in range(4)]
        blocked=set().union(*(keys[d][j]for j in test))
        conflict=[j for j in range(12)if j not in test and blocked&keys[d][j]]
        train=sorted(set(range(12))-set(test)-set(conflict))
        folds.append([d,str(k),test,train,conflict,test])
    folds.append(['other','extra',[0],[i for i in range(12)if i!=2],[2],[]])
    def run(rev):
        called=[]
        def label(i,opposite):
            assert rev==opposite
            called.append(i)
            return y[i]
        p,t=fit.run(data,keys,bank,folds,label,rev,lambda:None)
        assert called==[i for fold in folds for i in fold[3]]
        return p,t
    first,u=run(False);second,v=run(True)
    assert first==second and len(first[d][0])==13
    for q,r in zip(u,v,strict=True):
        fit.compare(q['models'],r['models'])
        assert all(q[k]==r[k]for k in ('fold','inner','directions'))
        for note in q['inner']:
            assert not set(note['source'])&set(note['test'])
            assert all(set(x)<=set(note['source'])for x in note['directions'].values())
            assert set(note['source'])<=set(q['fold'][3])
    for p in home:
        one=fit.family(p,bank,False)
        two=fit.family(p,bank,True)
        assert one==two
        def values(rev):
            state={0:project.estimate(p,one[1],bank,'afnnusfmxa'if p['slots']else'',rev)}
            directions,ids=project.fit_direction(state,[0],rev)
            scores=project.projections(p,one[1],bank,directions,one[2],rev)
            return scores,project.add(one[1],scores,rev)
        assert values(False)==values(True)
    assert project.points(list(range(1,11)),11,False)==[11,10,30,55,385]
    assert project.points(list(range(1,11)),11,True)==[11,10,30,55,385]
    return True
if __name__=='__main__':print(demo())
