"""G246. Exact ranges for existing same-defect comparisons, with synthetic tests."""
from itertools import product
from fractions import Fraction as F
import G246_OPTIONS as a,G246_REPLAY as b
import G216_BOUNDS as first,G216_CHECK as second
if not __debug__:raise RuntimeError('assertions required')
MEASURES=(('mrr',a.UNIT),('failures',1))
assert a.UNIT==b.UNIT==first.UNIT==second.L

def comparison(rows,left,right,rev):
    generator=b.options if rev else a.options
    items=[generator(row,left,right)for row in rows]
    if rev:assert items==[a.options(row,left,right)for row in rows]
    result={}
    for k,(metric,scale)in enumerate(MEASURES,1):
        term,states=a.summarize(items,k,scale,b if rev else None)
        if rev:assert (term,states)==a.summarize(items,k,scale)
        result[metric]=term
    old=(second if rev else first).compute(rows,left,right)['effects']['mrr']
    for orig,new in [('start','original'),('all','complete'),('low','low'),('high','high')]:
        assert old[orig]==result['mrr'][new]
    return result

def apply(rows,definitions,reports,prior,rev,guard=lambda:None):
    original={};lower={};upper={};output={}
    for d,panel in rows.items():
        out=output[d]={}
        for g,pairs in definitions.items():
            known=reports[g]['panels'][d]['comparisons']
            assert len(known)==2*len(pairs)
            for u,v in pairs:
                guard()
                actual=comparison(panel,u,v,rev)
                for tag,obj in actual.items():
                    key='__'.join((u,v,tag));long=d+'_'+key
                    ref=known[key]
                    assert obj['n']==ref['n']and obj['wtl']==ref['wtl']
                    assert obj['original']==ref['delta']and obj['p']==ref['p']
                    assert long not in original and key not in out
                    original[long]=F(*obj['p'])
                    lower[long]=F(*obj['p_min']);upper[long]=F(*obj['p_max'])
                    assert lower[long]<=original[long]<=upper[long]
                    out[key]=dict(obj,study=g)
    adjust=b.check.adjustment if rev else a.base.holm
    adjusted=adjust(original)
    assert adjusted==prior
    lo=adjust(lower);hi=adjust(upper)
    for d,group in output.items():
        for key,record in group.items():
            name=d+'_'+key
            assert F(*lo[name])<=F(*adjusted[name])<=F(*hi[name])
            record.update(holm=adjusted[name],lower_holm=lo[name],upper_holm=hi[name])
    return output

def test():
    import random
    rng=random.Random(246)
    def build(seq):
        n=len(seq)
        return dict(known=seq,orders={'X':rng.sample(range(n),n),'Y':rng.sample(range(n),n)})
    checked=0
    for seq in ('','uuuuu','uasa','fnns','usxfumuf','u'*9,'mfuxf','a','aafn','uaufuuufumu'):
        p=build(seq)
        assert a.options(p,'X','Y',True)==a.options(p,'X','Y')==b.options(p,'X','Y')
    for trial in range(67):
        group=[build('auufn')]+[build(''.join(rng.choices('saunufxum',k=rng.randint(0,5))))for _ in range(3)]
        part=[a.options(r,'X','Y',True)for r in group]
        assert part==[b.options(r,'X','Y')for r in group]
        results=comparison(group,'X','Y',False)
        assert results==comparison(group,'X','Y',True)
        for k,(label,scale)in enumerate(MEASURES,1):
            x=results[label];observed=F(*x['original'])
            means=[];flips=[];stops=[];states={}
            for choices in product(*(d.items()for _,_,d in part)):
                checked+=1
                nonempty=sum(y[0]for y,c in choices)
                cost=sum(c for y,c in choices)
                value=F(sum(y[k]for y,c in choices),scale*nonempty)
                means.append(value)
                if value*observed<=0:flips.append(cost)
                data=[y[k]for y,c in choices]
                key=sum(t>0 for t in data),sum(t<0 for t in data)
                states[key]=min(states.get(key,cost),cost)
                if a.chance(*key)>=a.BONF:stops.append(cost)
            assert states==a.signs(part,k)==b.signs(part,k)
            assert [min(means),max(means)]==[F(*x[z])for z in ('low','high')]
            assert x['cross']==min(flips,default=None)and x['bonf_loss']==min(stops,default=None)
    # 14 original wins, with zero, one and two alterable wins.
    sure=dict(known='af',orders=dict(X=[0,1],Y=[1,0]))
    swing=dict(known='au',orders=dict(X=[0,1],Y=[1,0]))
    for n in (0,1,2):
        rows=[sure]*(14-n)+[swing]*n
        v=comparison(rows,'X','Y',True)['mrr']
        assert v['bonf_loss']==(2 if n==2 else None)
    return checked
if __name__=='__main__':print(test())
