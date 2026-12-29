"""G239. Calculate known first-hit ranks and failures before first hit.
Actual candidate permutations are fixed before these functions receive outcomes.
"""
from collections import Counter
from fractions import Fraction
import G211_METRICS as a,G211_CHECK as b
if not __debug__:raise RuntimeError('assertions required')
METHODS=('B','B0','I0','AD','TD','R4','S2','R2')
PAIRS=[('R4','TD'),('R4','AD'),('R2','S2'),('R2','R4')]
EVIDENCE='fnuxm'

def scan(row,k):
    seq=row['known'];order=row['orders'][k]
    counts=Counter()
    for pos,t in enumerate(order,1):
        if seq[t]in 'as':return pos,dict((c,counts[c])for c in EVIDENCE)
        counts[seq[t]]+=1
    return 0,{}

def back(row,k):
    seq=row['known'];order=row['orders'][k]
    pos={j:i for i,j in enumerate(order,1)}
    hits=[pos[i]for i,c in enumerate(seq)if c in 'as']
    if not hits:return 0,{}
    t=min(hits)
    return t,{code:sum(c==code and pos[i]<t for i,c in enumerate(seq))for code in EVIDENCE}

def fixtures():
    source={'known':'fxmnusaf','orders':dict(X=[1,4,0,3,2,5,7,6],Y=[6,4,7,2,5,3,1,0])}
    assert scan(source,'X')==back(source,'X')==(6,dict.fromkeys(EVIDENCE,1))
    assert scan(source,'Y')==back(source,'Y')==(1,dict.fromkeys(EVIDENCE,0))
    for s in ['','fnmxu']:
        row={'known':s,'orders':{'Z':list(range(len(s)))}}
        assert scan(row,'Z')==back(row,'Z')==(0,{})
    return True

def score(rows,rev,methods=METHODS):
    panel,trace=(b.independent if rev else a.profile)(rows,methods)
    xtra={};fail={}
    for k in methods:
        counts=Counter({x:0 for x in EVIDENCE})
        terms=[];rr=[]
        for row in rows:
            rank,v=(back if rev else scan)(row,k)
            if rev:assert (rank,v)==scan(row,k)
            if not rank:continue
            assert set(v)==set(EVIDENCE)and sum(v.values())==rank-1
            rr.append(a.UNIT//rank)
            terms.append(-v['f']);counts.update(v)
        actual=panel['metrics']['known'][k]
        assert actual['n']==len(terms) and sum(counts.values())==(actual['before']or 0)
        assert trace[k][0]==rr and -sum(terms)==counts['f']
        xtra[k]=dict(counts)
        fail[k]=terms
    return panel,trace,fail,xtra

def contrast(rows,panel,trace,fail,rev,pairs=PAIRS):
    groups=[r['project']for r in rows if set(r['known'])&set('as')]
    contrasts={}
    assert groups
    for x,y in pairs:
        for tag,den in [('mrr',a.UNIT),('failures',1)]:
            left,right=(trace[x][0],trace[y][0])if tag=='mrr'else(fail[x],fail[y])
            assert len(left)==len(right)==len(groups)
            result=(b.contrast if rev else a.delta)(left,right,den)
            result['projects']=(b.projects if rev else a.project_diff)(left,right,groups,den)
            if tag=='mrr':
                known=panel['metrics']['known']
                assert Fraction(*result['delta'])==Fraction(*known[x]['mrr'])-Fraction(*known[y]['mrr'])
            else:assert Fraction(*result['delta'])==Fraction(sum(left)-sum(right),len(groups))
            positive=sum(u>v for u,v in zip(trace[x][0],trace[y][0],strict=True))
            less=sum(u>v for u,v in zip(fail[x],fail[y],strict=True))
            joint=sum(u>v and j>k for u,v,j,k in zip(trace[x][0],trace[y][0],fail[x],fail[y],strict=True))
            assert 0<=joint<=min(positive,less)
            result['both_improve']=joint
            contrasts['__'.join((x,y,tag))]=result
    return contrasts

def evaluate(material,refs,blocks,rev):
    assert a.REPS==10000 and a.SEED==20261229 and fixtures()
    output={};obstructions={}
    for level,bench in material.items():
        panels={};pvalues={};obs=obstructions[level]={}
        for d,rows in bench.items():
            current,trace,fail,v=score(rows,rev)
            panels[d]=current;obs[d]=v
            old=refs[level]['panels'][d]
            assert current['cost']==old['cost']and current['allocated']==old['allocated']
            for arm in METHODS[:5]:
                assert current['concordance'][arm]==old['concordance'][arm]
                for target in a.VIEWS:
                    assert current['metrics'][target][arm]==old['metrics'][target][arm]
            check=blocks[level][d]['known']['before_by_state']
            assert {k:sum(j[k]for j in check.values())for k in EVIDENCE}==v['TD']
            if level=='FULL':
                tests=contrast(rows,current,trace,fail,rev)
                assert len(tests)==8
                current['comparisons']=tests
                for k,r in tests.items():pvalues[d+'_'+k]=Fraction(*r['p'])
        assert set(panels)==set(a.BENCH)
        focus={k:p for k,p in pvalues.items()if k.startswith('defects4j_')}
        assert len(focus)==(8 if level=='FULL'else 0)and len(pvalues)==3*len(focus)
        adjust=b.adjustment if rev else a.holm
        output[level]=dict(panels=panels,primary=adjust(focus),combined=adjust(pvalues),
                           unit=a.UNIT,draws=a.REPS if focus else 0,seed=a.SEED)
    return dict(output,BLOCKS=obstructions)
