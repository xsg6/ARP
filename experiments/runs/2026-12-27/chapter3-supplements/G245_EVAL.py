"""G245. Matched comparisons under two coefficient centers."""
import G245_PRIOR as model,G239_MEASURE as prev
from fractions import Fraction as F
if not __debug__:raise RuntimeError('assertions required')
a=prev.a;b=prev.b
METHODS=('R2','TD','AD')+model.TARGETS
PAIRS=[(g+'z',g+'r')for g in 'PCU']+[
    ('Cz','Pz'),('Cz','Uz'),('Cr','Pr'),('Cr','Ur'),
    ('Hzz','Cz'),('Hrr','Cr'),('Hzz','Hrz'),('Hzr','Hrr'),
    ('Cz','R2'),('Cz','TD'),('Cz','AD')]

def collect(source,d,rev,raw,bygroup):
    for k,v in source.items():
        key=d+'_'+k
        assert key not in raw and key not in bygroup
        raw[key]=F(*v['p'])
        w,t,l=v['projects']['group_wtl']
        assert w+t+l==v['projects']['count']
        bygroup[key]=(b.chance if rev else a.sign)(w,l)
        assert 0<=bygroup[key]<=1

def compare(views,ref,labels,rev):
    assert prev.fixtures()and len(PAIRS)==len(set(PAIRS))==14
    reports={};blocks={};audit={}
    adjust=b.adjustment if rev else a.holm
    def focus(group):return {k:v for k,v in group.items()if k.startswith('defects4j_')}
    for scope,cohorts in views.items():
        panels={};family={};projects={};block=blocks[scope]={}
        oldfam={};oldproj={}
        for d,items in cohorts.items():
            assert items and all(set(q['orders'])==set(prev.METHODS+model.TARGETS)for q in items)
            rows=[dict(q,orders={k:q['orders'][k]for k in METHODS})for q in items]
            a.checked(rows,METHODS)
            if d=='defects4j'and scope=='FULL':
                for i,row in enumerate(rows):assert labels(i,rev)==row['known']
            panel,trace,fail,status=prev.score(rows,rev,METHODS)
            panels[d]=panel
            block[d]=status
            old=ref[scope]['panels'][d]
            assert old['allocated']==panel['allocated'] and old['cost']==panel['cost']
            for k,r in {**model.EXISTING,'R2':'R2','TD':'TD','AD':'AD'}.items():
                assert panel['concordance'][k]==old['concordance'][r]
                for goal in a.VIEWS:assert panel['metrics'][goal][k]==old['metrics'][goal][r]
                assert status[k]==ref['BLOCKS'][scope][d][r]
            if scope=='FULL':
                trials=prev.contrast(rows,panel,trace,fail,rev,PAIRS)
                assert len(trials)==28
                panel['comparisons']=trials
                collect(trials,d,rev,family,projects)
                collect(old['comparisons'],d,rev,oldfam,oldproj)
        if scope=='FULL':
            assert len(focus(family))==28 and len(family)==84 and len(oldfam)==42
            assert not set(family)&set(oldfam)
            assert adjust(oldfam)==ref[scope]['combined']and adjust(focus(oldfam))==ref[scope]['primary']
            audit=dict(defects126=adjust({**oldfam,**family}),projects126=adjust({**oldproj,**projects}),
                projects84=adjust(projects),projects28=adjust(focus(projects)),
                projects_p={k:[v.numerator,v.denominator]for k,v in projects.items()})
            assert all(len(audit[g])==126 for g in ('defects126','projects126'))
        reports[scope]=dict(panels=panels,primary=adjust(focus(family)),combined=adjust(family),
                   draws=10000 if family else 0,unit=a.UNIT,seed=20261229)
    reports.update(BLOCKS=blocks,EXPANDED=audit)
    return reports
