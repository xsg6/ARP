"""G215. Paired evaluation for 35 rankings; requires G211_METRICS and G211_CHECK.
Each row carries known and strict adjudication, project and orders only.
"""
from fractions import Fraction as Q
from collections import Counter
import G211_METRICS as calc
import G211_CHECK as alt
if not __debug__:raise RuntimeError("assertions required")
LEARNED=('XS','X0','X1','X5','X10','XW','XJ','XA','XL','U10')
SERIES=calc.ARMS+('Q','QD')+tuple(t+s for t in LEARNED for s in ('','D'))
PRIMARY=[('X10D',b)for b in ['X1D','X0D','XSD','TD','B0','I0']]
EXTRA=[('X10D',b)for b in ['X5D','XWD','XJD','XAD','XLD','U10D','X10','QD','T0','R0']]
EXTRA+=[('X10',b)for b in ['X1','X0','XS','XL']]
SCOPES=('FULL','ALIGNED','EXACT')
assert len(SERIES)==len(set(SERIES))==35
assert len(set(PRIMARY+EXTRA))==20

def vectors(row,arm,rev):
    seq=row['known'];order=row['orders'][arm]
    if rev:
        loc={i:k+1 for k,i in enumerate(order)}
        pos=[loc[j] for j,g in enumerate(seq) if g in 'as']
    else:
        pos=[j for j,i in enumerate(order,1)if seq[i]in 'as']
    k=min(pos,default=41)
    return k,int(k<41)*(calc.UNIT//k),sum(z<=10 for z in pos)

def counts(v):
    return [sum(x>0 for x in v),sum(x==0 for x in v),sum(x<0 for x in v)]

def describe(rows,rev):
    out={}
    step=PRIMARY+EXTRA
    cache={a:[vectors(p,a,rev)for p in rows]for a in SERIES}
    for a,b in step:
        states=list(zip(cache[a],cache[b],strict=True))
        assert all((x==41)==(y==41)for (x,*_),(y,*_)in states)
        rr=[u-v for (i,u,_),(j,v,_)in states if i<=40]
        result=dict(n=len(rr),mrr=calc.fraction(sum(rr),len(rr)*calc.UNIT),direction=counts(rr),
            retained=sum(x-y for (_,_,x),(_,_,y)in states),prior=sum(x[0]-y[0]for x,y in states))
        for k in (1,5,10):
            if rev:
                x={j for j,(rank,_,_)in enumerate(cache[a])if rank<=k}
                y={j for j,(rank,_,_)in enumerate(cache[b])if rank<=k}
                tags=[len(x-y),len(x&y),len(y-x),len(rows)-len(x|y)]
            else:
                q=Counter((u[0]<=k,v[0]<=k)for u,v in states)
                tags=[q[i,j]for i,j in [(1,0),(1,1),(0,1),(0,0)]]
            result['top'+str(k)]=tags
        out[a+'__'+b]=result
    return out

def check_entry(row):
    for k in ['Q',*LEARNED]:
        assert row['orders'][k][:1]==row['orders'][k+'D'][:1]
    assert calc.profile([row],SERIES)==alt.independent([row],SERIES)

def verify(rows,stats,known,desc):
    assert stats['allocated']==len(rows)==known['allocated'] and stats['cost']==known['cost']
    for tag,methods in stats['metrics'].items():
        assert set(methods)==set(SERIES)
        for k in calc.ARMS:assert known['metrics'][tag][k]==methods[k]
        assert all(v['n']==v['curve'][-1]for v in methods.values())
    for k in calc.ARMS:assert stats['concordance'][k]==known['concordance'][k]
    for key,t in desc.items():
        x,y=[stats['metrics']['known'][k]for k in key.split('__')]
        assert x['n']==y['n']==t['n']==sum(t['direction'])
        if t['n']:
            assert Q(*x['mrr'])-Q(*y['mrr'])==Q(*t['mrr'])
            assert t['prior']==x['before']-y['before']
        else:assert t['mrr']is None and t['prior']==0
        assert t['retained']==x['selected10']-y['selected10']
        for i,k in [(0,1),(2,5),(3,10)]:
            g,c,l,z=t['top'+str(k)]
            assert g+c==x['hits'][i]and l+c==y['hits'][i]and g+c+l+z==len(rows)
        if 'comparisons'in stats and tuple(key.split('__'))in PRIMARY:
            tests=stats['comparisons'];g,c,l,z=t['top10']
            assert tests[key+'__mrr']['wtl']==t['direction']
            assert tests[key+'__mrr']['delta']==t['mrr']
            assert tests[key+'__top10']['wtl']==[g,c+z,l]

def aggregate(data,prior,reverse=False,stop=lambda:None):
    out={};info={}
    compute=alt.compute if reverse else calc.compute
    for scope in SCOPES:
        stop()
        groups=data[scope]
        o=out[scope]=compute(groups,names=SERIES,comparisons=PRIMARY if scope=='FULL'else [])
        assert len(o['combined'])==(36 if scope=='FULL'else 0)
        assert len(o['primary'])==(12 if scope=='FULL'else 0)
        tabs=info[scope]={}
        for d,rows in groups.items():
            stop()
            x=tabs[d]=describe(rows,reverse)
            verify(rows,o['panels'][d],prior[scope]['panels'][d],x)
    return out,info

def display(x):
    # Only pairs encode rational values, all ordinary count arrays have length != 2.
    if type(x)is dict:
        return {k:display(v)for k,v in x.items()if k!='sum_rr_units'}
    if type(x)is list:
        if len(x)==2 and all(type(v)is int for v in x):
            return float(Q(*x))
        return list(map(display,x))
    assert x is None or type(x)is int
    return x

def example():
    import random
    rng=random.Random(112)
    rows=[]
    for j in (0,3,12,40):
        order={}
        for k in SERIES:
            seq=list(range(j))
            if k in [a+'D'for a in ('Q',*LEARNED)]:
                prior=order[k[:-1]]
                if prior:seq=prior[:1]+list(reversed(prior[1:]))
            else:rng.shuffle(seq)
            order[k]=seq
        y=('asfumnxf'*5)[:j]
        row=dict(orders=order,known=y,strict=y.replace('s','u'),project=j%3)
        check_entry(row)
        rows.append(row)
    v=describe(rows,False)
    assert v==describe(rows,True)
    new,_=calc.profile(rows,SERIES)
    saved,_=alt.independent([dict(p,orders={k:p['orders'][k]for k in calc.ARMS})for p in rows],calc.ARMS)
    verify(rows,new,saved,v)
    assert display([[1,2],[7,4]])==[.5,1.75]
    return True
if __name__=='__main__':print(example())
