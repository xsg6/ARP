"""G245. Check supervision, center and product against G241 with synthetic data."""
import random
import G245_PRIOR as m,G241_MODEL as ref,G241_SYNTHETIC as original
if not __debug__:raise RuntimeError('assertions required')
def verify():
    assert original.verify() and len(m.FITS)==6 and len(m.FUSED)==10
    rng=random.Random(245)
    designs=[];truth={};order=list(range(10))
    for i in range(13):
        truth[i]=('fnasuxmfnu' if i else 'ffffffffff')
        p=dict(groups=[[0,0]]*6+[[0,1]]*4,family=[0,1,2,0,1,2,6,7,6,7],
            slots=[[[j%4,j//4]]for j in order],
            raw=[[1,[rng.randint(-1000000,1000000)for _ in range(12)]]for _ in order])
        if i==12:p['raw']=[[None,None]]*10
        designs.append(m.design(p,order,False))
    for ids in ([],[0],[12],list(range(13))):
        labels={i:truth[i]for i in ids}
        fit=m.train(ids,designs,labels,False);dup=m.train(ids,designs,labels,True)
        ref.check(fit,dup)
        old=ref.train(ids,designs,labels,False)
        for key,label in [('Cz','C'),('Pr','P'),('Ur','U')]:assert fit[key]==old[label]
        for key in m.FITS:
            goal,center=key
            assert fit[key]['counts']==old[goal]['counts']
            if not ids:assert fit[key]['w']==([0.,0.]if center=='z'else[-1.,1.])+[0.]*25
        for row in designs:
            fresh=m.predict(order,row,fit,False)
            assert fresh==m.predict(order,row,dup,True)
            historical=ref.predict(order,row,old,False)
            for key,k in m.EXISTING.items():assert fresh[key]==historical[k]
            for k,terms in m.FUSED.items():
                if k.startswith('H'):assert terms==('P'+k[1],'C'+k[2])
                for j in [3,4,5,8,9]:assert fresh[k][j]==order[j]
            if not row[1]:assert all(t==order for t in fresh.values())
    return True
if __name__=='__main__':print(verify())
