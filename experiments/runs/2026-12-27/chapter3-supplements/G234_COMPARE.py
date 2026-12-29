"""Compare the fixed 8 x 3 tests on each common population, using two independent passes."""
from fractions import Fraction as F
from itertools import product
from collections import Counter
import math
import G211_METRICS as a,G211_CHECK as b,G216_TABLE as bounds
if not __debug__:raise RuntimeError('assertions required')
FOCUS='Z10D'
COMPARE=('X10D','Z1D','Z5D','ZWD','X0D','TD','B0','AD')
SENSITIVE=[(FOCUS,k)for k in ('X10D','Z1D','TD','AD')]
LIGHT=('B','B0','T0','TD','I0')
SHARED=LIGHT+('X0','X0D','XS','XSD','XL','XLD')
TESTED=tuple(v+t+s for v in ('X','Z')for t in ('1','5','10','W')for s in ('','D'))
METHODS=SHARED+TESTED+('AD',)
VIEWS=('FULL','ALIGNED','EXACT')
METRICS=('mrr','auc','top10')
assert len(METHODS)==len(set(METHODS))==28 and len(set(COMPARE))==8

def augment(assigned,orders,votes):
    ready={s:{}for s in VIEWS}
    for d in a.BENCH:
        index={}
        for row,old,new,vote in zip(assigned['FULL'][d],orders['X'][d],orders['Z'][d],votes[d],strict=True):
            assert all(row['orders'][t]==old[t]==new[t]for t in LIGHT)
            assert all(old[t]==new[t]for t in SHARED)
            table={t:old[t]for t in SHARED}
            for name in TESTED:
                table[name]=(old if name[0]=='X'else new)['X'+name[1:]]
            table['AD']=vote['clean_AD']
            assert id(row)not in index
            index[id(row)]=dict(row,orders=table)
        for v in VIEWS:
            rs=ready[v][d]=[index[id(p)]for p in assigned[v][d]]
            assert len(rs)==len(set(map(id,rs)))
            a.checked(rs,METHODS)
    return ready

def ranks(rows,methods,rev):
    locations={k:[]for k in methods};projects=[];den=[]
    for p in rows:
        s=p['known']
        if rev:
            positive={i for i,t in enumerate(s)if t in 'as'}
            negative={i for i,t in enumerate(s)if t in 'fn'}
            count=len(positive)*len(negative)
        else:count=(s.count('a')+s.count('s'))*(s.count('f')+s.count('n'))
        if not count:continue
        projects.append(p['project']);den.append(count)
        for method in methods:
            seq=p['orders'][method]
            if rev:
                index={v:t for t,v in enumerate(seq)}
                correct=sum(index[x]<index[y]for x,y in product(positive,negative))
            else:
                seen=correct=0
                for j in seq:
                    if s[j]in 'as':seen+=1
                    if s[j]in 'fn':correct+=seen
            assert 0<=correct<=count
            locations[method].append(correct)
    if rev:
        unit=1
        for k in sorted(set(den)):unit*=k//math.gcd(unit,k)
    else:unit=math.lcm(*den)
    arrays={k:[u*(unit//v)for u,v in zip(q,den,strict=True)]for k,q in locations.items()}
    return unit,arrays,projects

def test(rows,panel,trace,rev,stop):
    names=(FOCUS,)+COMPARE
    units,auc,groups=ranks(rows,names,rev)
    for k in names:
        p=panel['concordance'][k]['all']
        assert len(auc[k])==p['n']==len(groups)
        assert a.fraction(sum(auc[k]),len(groups)*units)==p['macro']
    all_projects=[p['project']for p in rows]
    observed=[p['project']for p in rows if any(t in 'as'for t in p['known'])]
    sources=[(a.UNIT,observed,{k:trace[k][0]for k in names}),
             (units,groups,auc),(1,all_projects,{k:trace[k][1]for k in names})]
    results={}
    for tag,(den,projects,columns)in zip(METRICS,sources,strict=True):
        for other in COMPARE:
            stop()
            x=columns[FOCUS];y=columns[other]
            assert len(projects)==len(x)==len(y)>0
            v=(b.contrast if rev else a.delta)(x,y,den)
            v['projects']=(b.projects if rev else a.project_diff)(x,y,projects,den)
            def value(k):
                if tag=='mrr':return F(*panel['metrics']['known'][k]['mrr'])
                if tag=='auc':return F(*panel['concordance'][k]['all']['macro'])
                return F(panel['metrics']['known'][k]['hits'][3],len(rows))
            assert v['n']==len(x)==sum(v['wtl']) and F(*v['delta'])==value(FOCUS)-value(other)
            results['__'.join([FOCUS,other,tag])]=v
    assert len(results)==24
    return results

def history(tab,ref,old,reused):
    assert tab['allocated']==ref['allocated']==old['allocated']
    assert tab['cost']==ref['cost']==old['cost']
    for k in METHODS:
        if k=='AD':where=ref
        elif k in LIGHT or (reused and k.startswith('X')):where=old
        else:continue
        assert tab['concordance'][k]==where['concordance'][k]
        for m in a.VIEWS:assert tab['metrics'][m][k]==where['metrics'][m][k]
    for view in a.VIEWS:
        h=tab['metrics'][view]
        assert h['TD']['hits'][0]==h['T0']['hits'][0]
        assert h['AD']['hits'][0]==ref['metrics'][view]['A0']['hits'][0]
        for k in [v for v in METHODS if v.startswith(('X','Z'))and v.endswith('D')]:
            assert h[k]['hits'][0]==h[k[:-1]]['hits'][0]
        h['A0']=ref['metrics'][view]['A0']
    tab['concordance']['A0']=ref['concordance']['A0']

def run(rows,saved,anchors,count,reused,rev,stop):
    family={};parts={};tables={};sensitive={};comparisons={}
    assert a.SEED==20261229 and a.REPS==10000 and a.UNIT==b.UNIT
    adjust=b.adjustment if rev else a.holm
    for tag in VIEWS:
        panels=tables[tag]={};checks=sensitive[tag]={}
        for d in a.BENCH:
            stop()
            seq=rows[tag][d]
            tab,trace=(b.independent if rev else a.profile)(seq,METHODS)
            history(tab,anchors[tag]['panels'][d],saved[tag]['panels'][d],reused)
            panels[d]=tab
            if tag=='FULL':
                trials=comparisons[d]=test(seq,tab,trace,rev,stop)
                values={k:F(*v['p'])for k,v in trials.items()}
                parts[d]=adjust(values)
                family.update({d+'_'+k:p for k,p in values.items()})
            checks[d]=bounds.panel(seq,SENSITIVE,tab,count[tag][d],rev)
    assert len(family)==72 and all(len(part)==24 for part in parts.values())
    return tables,dict(comparisons=comparisons,panels=parts,combined=adjust(family),draws=a.REPS,seed=a.SEED),sensitive

def demo():
    inputs=[('fnsa','a'),('ssnfuf','a'),('ua','b'),('mxn','c'),('','d')]
    rows=[]
    for s,k in inputs:
        e=list(range(len(s)))
        q={m:e for m in METHODS}
        q[FOCUS]=e[::-1]
        rows.append(dict(orders=q,known=s,strict=s,project=k))
    main,t=a.profile(rows,METHODS)
    second,u=b.independent(rows,METHODS)
    assert main==second and t==u
    data=test(rows,main,t,False,lambda:None)
    assert data==test(rows,second,u,True,lambda:None)
    assert data['Z10D__TD__auc']['wtl']==[1,0,1]
    assert data['Z10D__TD__auc']['delta']==[0,1]
    assert data['Z10D__B0__mrr']['n']==3 and data['Z10D__AD__top10']['n']==5
    return True
