"""Common label-uncertainty analysis after freezing all rankings."""
from collections import Counter
from fractions import Fraction as F
import G216_BOUNDS as main,G216_CHECK as alt
if not __debug__:raise RuntimeError()

def population(rows,arms,reverse=False):
    result=Counter({k:0 for k in ('assigned','both','known_only','unknown_only','neither',
                  'overfit_only','open_known','open_only','known_candidates','open_candidates')})
    by={k:[0,0]for k in arms}
    for row in rows:
        y=row['known']
        known={i for i,c in enumerate(y)if c in 'as'}
        unknown={i for i,c in enumerate(y)if c=='u'}
        result.update(assigned=1,known_candidates=len(known),open_candidates=len(unknown))
        result['both'if known and unknown else'known_only' if known else'unknown_only' if unknown else'neither']+=1
        result['overfit_only']+=int(not known and not unknown and 'n'in y)
        result['open_known'if known else 'open_only']+=len(unknown)
        if not(known and unknown):continue
        for k in arms:
            seq=row['orders'][k]
            if reverse:
                cut=min(seq.index(i)for i in known)
                n=sum(seq.index(i)<cut for i in unknown)
            else:
                n=0
                for j in seq:
                    if y[j]in 'as':break
                    if y[j]=='u':n+=1
            by[k][0]+=int(n>0)
            by[k][1]+=n
    assert result['assigned']==sum(result[k]for k in ('both','known_only','unknown_only','neither'))
    assert result['open_known']+result['open_only']==result['open_candidates']
    return dict(result),by

def panel(rows,pairs,previous,summary,reverse=False):
    assert len(rows)==summary['defects']==previous['allocated']
    arms=sorted({q for a,b in pairs for q in (a,b)})
    count,early=population(rows,arms,reverse)
    known=count['both']+count['known_only']
    assert known==summary['n_known']
    assert count['open_candidates']==summary['grade_u']
    assert count['known_candidates']==summary['grade_a']+summary['grade_s']
    assert known+count['unknown_only']+count['overfit_only']==summary['n_pass']
    tests={}
    for a,b in pairs:
        key=a+'__'+b
        block=(alt.compute if reverse else main.compute)(rows,a,b)
        assert len(block['curve'])==count['unknown_only']+1
        assert block['assigned']==len(rows)and block['known']==known and block['optional']==count['unknown_only']
        assert block['unresolved']==count['open_candidates']
        x=previous['metrics']['known'][a];y=previous['metrics']['known'][b]
        assert x['n']==y['n']==known
        base={'mrr':F(*x['mrr'])-F(*y['mrr']),'roster':F(*x['full_mrr'])-F(*y['full_mrr']),
              'five':F(x['hits'][2]-y['hits'][2],len(rows)),'ten':F(x['hits'][3]-y['hits'][3],len(rows)),
              'kept':F(x['selected10']-y['selected10'])}
        base['fixed']=base['mrr']
        for term,v in block['effects'].items():
            assert F(*v['start'])==base[term]
            assert F(*v['low'])<=min(F(*v['start']),F(*v['all']))<=max(F(*v['start']),F(*v['all']))<=F(*v['high'])
            if v['need']is not None:assert 0<=v['need']<=count['open_candidates']
        assert block['effects']['fixed']['low']==main.frac(block['curve'][0][0],known*main.UNIT)
        assert block['effects']['fixed']['high']==main.frac(block['curve'][0][1],known*main.UNIT)
        assert all(a<=b for a,b in block['curve'])
        tests[key]=dict(effects=block['effects'],curve=block['curve'])
    return dict(population=count,preceding=early,pairs=tests)

def evaluate(data,prior,evidence,model,reverse=False,interrupt=lambda:None):
    pairs=main.MODEL if model else main.LIGHT
    assert len(pairs)==6 and main.UNIT==alt.L
    scores={}
    assert set(data)==set(prior)==set(evidence)=={'FULL','ALIGNED','EXACT'}
    for scope,pools in data.items():
        interrupt()
        common=prior[scope]
        assert common['unit']==main.UNIT and set(pools)==set(common['panels'])==set(evidence[scope])
        table=scores[scope]={}
        for d,rows in pools.items():
            interrupt()
            table[d]=panel(rows,pairs,common['panels'][d],evidence[scope][d],reverse)
    return dict(unit=main.UNIT,panels=scores)
