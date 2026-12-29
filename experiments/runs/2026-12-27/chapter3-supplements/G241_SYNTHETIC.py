"""G241 deterministic synthetic checks only."""
import random
import G241_MODEL as a
if not __debug__:raise RuntimeError('assertions required')
def verify():
    rand=random.Random(241)
    designs=[];orders=[];truth={};raw=[]
    for i in range(33):
        n=16
        groups=[0,1,2,3,4,5,0,1,8,9,8,9,12,13,14,15]
        risk=[[0,0]]*8+[[0,1]]*4+[[1,0]]*4
        p=dict(groups=risk,family=groups,slots=[[[j%4,j//4]]for j in range(n)],
               raw=[[1,[rand.randrange(-1000000,1000001)for t in range(12)]]for j in range(n)])
        if i==0:p['raw']=[[None,None]]*n
        order=list(range(n))
        ds=a.design(p,order,False)
        assert ds==a.design(p,order,True) and ds[0]==[list(range(6)),[8,9],[12,13,14,15]]
        assert bool(ds[1])==bool(i)
        if i:
            assert ds[1][0][4:6]==(1.5,1.5)
            assert ds[1][8][4:6]==(2/3,2/3)
        designs.append(ds);orders.append(order)
        if i<30:truth[i]=''.join(rand.choice('ansufmx')for _ in range(n))if i>1 else 'f'*n
    for ids in [[],[0],[1],list(range(30))]:
        labels={i:truth[i]for i in ids}
        fit=a.train(ids,designs,labels,False)
        dup=a.train(ids,designs,labels,True)
        a.check(fit,dup)
        for p,q in zip(orders,designs,strict=True):
            assert a.predict(p,q,fit,False)==a.predict(p,q,dup,True)
    assert len(fit)==5
    for i,p in enumerate(['asnumxf','ffnuxmf']):
        fake=[([],dict.fromkeys(range(7),[0.]*15))]
        note={'P':[(4,1),(2,3)],'C':[(2,1),(0,1)],'U':[(2,2),(0,4)]}
        for g in note:
            x,y,w,pop=a.batch([0],fake,{0:p},g,15,False)
            assert (pop['positive'],pop['negative'])==note[g][i]
    assert a.logprob(-1000.)==-1000. and a.logprob(1000.)==0.
    return True
if __name__=='__main__':print(verify())
