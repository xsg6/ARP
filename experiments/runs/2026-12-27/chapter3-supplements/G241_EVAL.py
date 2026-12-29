"""G241. Evaluate independently of the generation of model ranks."""
import G241_MODEL as model,G239_MEASURE as prev
from fractions import Fraction as F
if not __debug__:raise RuntimeError('assertions required')
a=prev.a;b=prev.b
METHODS=prev.METHODS+model.TARGETS
PAIRS=[('H',k)for k in ('R2','P','C','U','HP','TD','AD')]

def compare(views,ref,labels,rev):
    assert prev.fixtures()and len(PAIRS)==7
    reports={};blocks={}
    for scope,cohorts in views.items():
        panels={};family={};block=blocks[scope]={}
        for d,rows in cohorts.items():
            assert rows
            if d=='defects4j'and scope=='FULL':
                for i,row in enumerate(rows):assert labels(i,rev)==row['known']
            panel,trace,fail,status=prev.score(rows,rev,METHODS)
            panels[d]=panel
            block[d]=status
            old=ref[scope]['panels'][d]
            assert old['allocated']==panel['allocated'] and old['cost']==panel['cost']
            for k in prev.METHODS:
                assert panel['concordance'][k]==old['concordance'][k]
                for goal in a.VIEWS:assert panel['metrics'][goal][k]==old['metrics'][goal][k]
                assert status[k]==ref['BLOCKS'][scope][d][k]
            if scope=='FULL':
                trials=prev.contrast(rows,panel,trace,fail,rev,PAIRS)
                assert len(trials)==14
                panel['comparisons']=trials
                for k,x in trials.items():family[d+'_'+k]=F(*x['p'])
        adjust=b.adjustment if rev else a.holm
        focus={k:v for k,v in family.items()if k.startswith('defects4j_')}
        assert len(focus)==(14 if scope=='FULL'else 0)and len(family)==len(focus)*3
        reports[scope]=dict(panels=panels,primary=adjust(focus),combined=adjust(family),
                   draws=10000 if focus else 0,unit=a.UNIT,seed=20261229)
    reports['BLOCKS']=blocks
    return reports
