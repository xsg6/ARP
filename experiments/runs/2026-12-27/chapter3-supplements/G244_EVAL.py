"""G244. Compare group projections within exactly the same first-round seats."""
import G239_GROUPS as vote,G239_MEASURE as prior,G241_MODEL as static
from fractions import Fraction as F
if not __debug__:raise RuntimeError('assertions required')
a=prior.a;b=prior.b
EXTRA=static.TARGETS+('H0','H1','H5','HW','P10','C10','U10','H10')
METHODS=prior.METHODS+EXTRA
PAIRS=[('H10',k)for k in ('H1','H0','R2','H','H5','HW','P10','C10','U10','TD','AD')]
assert len(METHODS)==len(set(METHODS))==21 and len(set(PAIRS))==11

def verify(p,base,learned,rev):
    assert set(learned)==set(EXTRA)
    blocks=static.select(p,base,rev)
    start={i:j for j,i in enumerate(base)}
    fixed=set(base)-{j for z in blocks for j in z}
    fallback=not base or p['raw'][0][0]is None
    for name,order in learned.items():
        assert sorted(order)==sorted(base)
        if fallback:assert order==base
        for v in blocks:assert {order[start[j]]for j in v}==set(v)
        for j in fixed:assert order[start[j]]==j

def augment(evidence,pools,orders,votes,rev):
    result={s:{}for s in evidence}
    for d in a.BENCH:
        index={}
        for q,p,record,positions in zip(evidence['FULL'][d],pools[d],orders[d],votes[d],strict=True):
            init=(vote.independent if rev else vote.schedule)(p)
            vote.verify(p,init)
            assert init['TD']==q['orders']['TD']
            verify(p,init['R2'],record,rev)
            ranks={k:q['orders'][k]for k in ('B','B0','I0')}
            ranks.update(init,AD=positions['clean_AD'])
            assert set(ranks)==set(prior.METHODS)
            assert id(q)not in index
            index[id(q)]=dict(q,orders={**ranks,**record})
        for key in evidence:
            rows=result[key][d]=[index[id(z)]for z in evidence[key][d]]
            assert len(set(map(id,rows)))==len(rows)
            a.checked(rows,METHODS)
    return result

def test():
    assert prior.fixtures()and vote.demo()
    p=dict(family=[0,1,0,3],groups=[[0,0]]*3+[[1,1]],raw=[[1,None]]*4)
    ok={t:[1,0,2,3]for t in EXTRA}
    for rev in (False,True):
        verify(p,[0,1,2,3],ok,rev)
        for bad in ([0,2,1,3],[0,3,2,1]):
            try:verify(p,[0,1,2,3],dict(ok,H10=bad),rev)
            except AssertionError:pass
            else:raise AssertionError('crossed rounds')
        try:verify(dict(p,raw=[[None,None]]*4),[0,1,2,3],ok,rev)
        except AssertionError:pass
        else:raise AssertionError('fallback')
        verify(dict(p,raw=[] ,family=[],groups=[]),[],{t:[]for t in EXTRA},rev)
    return True

def evaluate(views,ref,matched,rev,guard):
    assert test()and a.REPS==10000 and a.SEED==20261229
    tables={};blocks={};family={}
    for scope,cohorts in views.items():
        allpanels=tables[scope]={}
        failures=blocks[scope]={}
        for d,rows in cohorts.items():
            guard()
            panel,trace,fail,status=prior.score(rows,rev,METHODS)
            allpanels[d]=panel;failures[d]=status
            for series,methods in [(239,prior.METHODS),(241,static.TARGETS if matched[d]else())]:
                old=ref[series][scope]['panels'][d]
                assert old['allocated']==panel['allocated'] and old['cost']==panel['cost']
                for k in methods:
                    assert panel['concordance'][k]==old['concordance'][k]
                    for goal in a.VIEWS:assert panel['metrics'][goal][k]==old['metrics'][goal][k]
                    assert status[k]==ref[series]['BLOCKS'][scope][d][k]
            if scope=='FULL':
                trials={}
                for pair in PAIRS:
                    guard()
                    trials.update(prior.contrast(rows,panel,trace,fail,rev,[pair]))
                assert len(trials)==22
                panel['comparisons']=trials
                for k,x in trials.items():family[d+'_'+k]=F(*x['p'])
    adjust=b.adjustment if rev else a.holm
    focus={k:v for k,v in family.items()if k.startswith('defects4j_')}
    assert len(focus)==22 and len(family)==66
    output={k:dict(panels=v,unit=a.UNIT,seed=a.SEED,draws=a.REPS if k=='FULL'else 0,
             primary=adjust(focus)if k=='FULL'else{},combined=adjust(family)if k=='FULL'else{})for k,v in tables.items()}
    return dict(output,BLOCKS=blocks)
if __name__=='__main__':print(test())
