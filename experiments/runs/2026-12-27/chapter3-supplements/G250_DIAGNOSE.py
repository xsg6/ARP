"""G250. Diagnose score constraints on existing out-of-fold predictions.
Known targets appear only for the retrospective measurement. No model training.
"""
from collections import Counter
import G249_MEASURE as g
import g135math as original

if not __debug__:
    raise RuntimeError('assertions required')

def first(order,y,rev):
    if rev:
        positions=[order.index(i)+1 for i in order if y[i] in (4,5)]
        return min(positions) if positions else 0
    return next((j for j,i in enumerate(order,1) if y[i]>=4),0)

def wtl(left,right,rev):
    assert len(left)==len(right)==144
    changes=[a-b for a,b in zip(left,right)]
    if rev:
        equal=sum(c==0 for c in changes)
        earlier=sum(t<0 for t in changes)
        return [earlier,equal,len(changes)-equal-earlier]
    return [sum((d>0)-(d<0)==i for d in changes) for i in (-1,0,1)]

def check_block(order,parts):
    c=0
    for block in parts:
        assert sorted(order[c:c+len(block)])==block
        c+=len(block)
    assert c==len(order)

def classify(d):
    a,b=d['J10'],d['J1']
    if a['hit']!=b['hit']:
        return 'earlier' if a['hit']<b['hit'] else 'later'
    v,t=a['range'],b['range']
    if v[0]==v[1]:
        return 'group_locked'
    if v[2]==v[3] and t[2]==t[3]:
        assert v[2]==t[2]
        return 'both_locked'
    return 'free_same_order' if a['actual']==b['actual'] else 'free_different_order'

def study(side,flags,keys,static,weights,pred,labels,stats,meta,rev,interrupt):
    split=g.prepare(side,flags,keys,pred,rev)
    g.verify_labels(keys,labels,split)
    assert len(static)==len(pred)==len(weights)==480
    assert g.coefficient_check(meta,rev)
    rows=[]
    for i,((project,row),risk,(blocks,missing),x,models,placed,(_,p,_,y)) in enumerate(
            zip(side,flags,split,static,weights,pred,labels,strict=True)):
        if not i%32:
            interrupt()
        assert project==g.stamp(p) and (missing or len(x)==10)
        order=placed['order']['unique']
        rc=original.predict(row,risk,x,models['RC'],False)
        assert rc==order['RC']
        obs={k:first(order[k],y,rev) for k in ('RC','G0B')}
        for k in g.ARMS:
            w=models[k]
            assert w[0]==meta[p][k]['prior'] and w[-1]==meta[p][k]['semantic']
            features=x if k!='O10' else [[] for _ in row]
            if missing:
                zero,interval=sum(blocks,[]),None
            else:
                zero,interval=g.inspect_one(blocks,y,features,w,rev)
            assert zero==original.predict(row,risk,x,w,False,static=k!='O10',semantic=[0]*len(row))
            if k=='O10':
                assert zero==order['G0B']
            check_block(order[k],blocks)
            r=first(order[k],y,rev)
            z=first(zero,y,rev)
            if interval is not None:
                assert 1<=interval[0]<=interval[2]<=r<=interval[3]<=interval[1]<=len(zero)
                assert z==interval[-1]
            else:
                assert not r and not z
            if missing:
                assert zero==order[k]==order['G']
            obs[k]=dict(actual=order[k],zero=zero,hit=r,off=z,range=interval)
        assert len({bool(obs[q]['hit']) for q in g.ARMS}|{bool(obs['RC']),bool(obs['G0B'])})==1
        rows.append(obs)
    targets=[d for d in rows if d['G0B']]
    assert len(targets)==144
    base=stats['coverage']['known']
    assert base['n']==144
    for k in ('RC','G0B'):
        g.check_total(g.numbers([d[k] for d in targets],rev),base['methods'][k])
    counts={}
    for k in g.ARMS:
        measures=g.totals([d[k]['range'] for d in targets],rev)
        actual=[d[k]['hit'] for d in targets]
        off=[d[k]['off'] for d in targets]
        measures['actual']=g.numbers(actual,rev)
        g.check_total(measures['actual'],base['methods'][k])
        assert g.numbers(off,rev)==measures['zero']
        measures['actual_vs_zero']=wtl(actual,off,rev)
        for group,items in (('nonempty',rows),('eligible',targets)):
            measures[group+'_order']=sum(d[k]['actual']!=d[k]['zero'] for d in items)
            measures[group+'_top']=sum(d[k]['actual'][0]!=d[k]['zero'][0] for d in items)
        assert measures['actual_vs_zero'][1]>=144-measures['flexible']
        assert measures['eligible_order']>=144-measures['actual_vs_zero'][1]
        assert measures['best'][0]>=measures['actual'][0]>=measures['worst'][0]
        if k=='O10':
            assert measures['nonempty_top']==0 and measures['actual_vs_zero']==stats['contrasts']['O10__G0B']['wtl']
        counts[k]=measures
    for k in counts['J10']:
        if k.startswith('group_'):
            assert all(v[k]==counts['J10'][k] for v in counts.values())
    wt={}
    for key in ('hit','off'):
        wt[key]=wtl([u['J10'][key] for u in targets],[u['J1'][key] for u in targets],rev)
    assert wt['hit']==stats['contrasts']['J10__J1']['wtl']==[13,123,8]
    types=('group_locked','both_locked','free_same_order','free_different_order','earlier','later')
    cases=Counter(classify(d) for d in targets)
    assert sum(cases[k] for k in types[:4])==123 and cases['earlier']==13 and cases['later']==8
    a,b=counts['J10'],counts['J1']
    components=[a['actual'][0]-a['zero'][0],b['actual'][0]-b['zero'][0],a['zero'][0]-b['zero'][0]]
    total=a['actual'][0]-b['actual'][0]
    assert total==components[0]-components[1]+components[2]
    assert abs(total/(144*2520)-stats['contrasts']['J10__J1']['delta'])<5.1e-11
    moved={k:sum(d['J10']['actual']!=d['J1']['actual'] for d in items)
           for k,items in (('nonempty',rows),('eligible',targets))}
    summary=dict(allocated=488,nonempty=480,eligible=144,unit=2520,counts=counts,
                 tie_reasons={k:cases[k] for k in types},paired=wt,order_differences=moved,
                 components=components,total=total)
    return summary,rows
