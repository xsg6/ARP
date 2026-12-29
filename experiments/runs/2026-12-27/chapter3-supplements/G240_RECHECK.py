"""G240: verify the expanded family and quantify the effect of pending labels."""
from fractions import Fraction
import G239_MEASURE as m,G240_VOTES as vote,G216_TABLE as bounds
if not __debug__:raise RuntimeError('assertions required')
a=m.a;b=m.b
METHODS=m.METHODS+vote.NEW
EXTRA=[('R2',r)for r in ('TD','AD','B0','F2','L2','B2')]+[('R2B','R4B')]
BANDS=[('R2',k)for k in ('R4','TD','AD','B0')]

def project_observation(values,rev):
    out={}
    for k,v in values.items():
        w,t,l=v['projects']['group_wtl']
        assert w+t+l==v['projects']['count']
        z=(b.chance if rev else a.sign)(w,l)
        if w+l<2:assert z==1
        out[k]=z
    return out

def expanded(rows,old,verified,rev):
    assert m.fixtures()and vote.test()and bounds.main.test()
    out={};sensitivity={};block={};project={}
    adjust=b.adjustment if rev else a.holm
    for scope,groups in rows.items():
        isfull=scope=='FULL'
        prior=old[scope]
        panels={};hypotheses={};extra=block[scope]={}
        bands=sensitivity[scope]={}
        for d,part in groups.items():
            assert part
            here,trace,fail,v=m.score(part,rev,METHODS)
            panels[d]=here;extra[d]=v
            before=prior['panels'][d]
            assert here['allocated']==before['allocated']and here['cost']==before['cost']
            for arm in m.METHODS:
                assert here['concordance'][arm]==before['concordance'][arm]
                for goal in a.VIEWS:assert here['metrics'][goal][arm]==before['metrics'][goal][arm]
                assert v[arm]==old['BLOCKS'][scope][d][arm]
            if isfull:
                tests=m.contrast(part,here,trace,fail,rev,m.PAIRS+EXTRA)
                assert len(tests)==22 and len(before['comparisons'])==8
                assert all(tests[k]==x for k,x in before['comparisons'].items())
                here['comparisons']=tests
                candidates={d+'_'+k:q for k,q in tests.items()}
                assert not(set(candidates)&set(hypotheses))
                hypotheses.update({k:Fraction(*q['p'])for k,q in candidates.items()})
                project.update(project_observation(candidates,rev))
            bands[d]=bounds.panel(part,BANDS,here,verified[scope][d],rev)
        d4={k:p for k,p in hypotheses.items()if k.startswith('defects4j_')}
        assert len(d4)==(22 if isfull else 0)and len(hypotheses)==3*len(d4)
        out[scope]=dict(panels=panels,primary=adjust(d4),combined=adjust(hypotheses),
                        seed=20261229,draws=10000 if isfull else 0,unit=a.UNIT)
    assert set(project)==set(out['FULL']['combined'])
    out['BLOCKS']=block;out['BOUNDS']=sensitivity
    out['PROJECTS']=dict(raw={k:[p.numerator,p.denominator]for k,p in project.items()},holm=adjust(project))
    return out
