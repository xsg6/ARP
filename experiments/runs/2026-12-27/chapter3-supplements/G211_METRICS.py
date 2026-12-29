"""G211. Reuses G197 with up to 40 positions. Aggregate evaluation for complete, deterministic candidate permutations.
No network, raw patch data or external libraries. Python 3.10+.
Each input row contains 'known' and 'strict' strings over {a,s,n,f,m,u,x} and a
dictionary 'orders' of candidate permutations indexed from zero.
"""
from collections import Counter,defaultdict
from fractions import Fraction as Q
from itertools import accumulate
from math import lcm,comb
from random import Random
if not __debug__:raise RuntimeError('assertions required')

DEPTH=40
UNIT=lcm(*range(1,DEPTH+1))
VIEWS=('known','strict','automatic','passed')
ARMS=("B","B0","I","I0","R","R0","T0","D0","TD","Repair","FFT","LoRA","Base")
PRIMARY=[("TD",k)for k in ("T0","D0","I0","R0","B0")]+[("B0","B")]
BENCH=('defects4j','gitbugjava','humanevaljava')
REPS=10000
SEED=20261229

def pair(q):
    return [q.numerator,q.denominator]

def fraction(a,b):
    return pair(Q(a,b))if b else None

def sign(w,l):
    n=w+l
    return min(Q(1),Q(2*sum(comb(n,j) for j in range(min(w,l)+1)),2**n))

def holm(ps):
    keys=sorted(ps,key=lambda k:ps[k])
    r={};p=Q(0)
    for i,k in enumerate(keys):
        p=max(p,(len(ps)-i)*ps[k])
        r[k]=pair(min(p,Q(1)))
    return r

def interval(values,unit):
    n=len(values)
    if not n:return None
    if len(set(values))==1:return [fraction(values[0],unit)]*2
    rng=Random(SEED)
    v=sorted(sum(values[rng.randrange(n)] for _ in range(n))for __ in range(REPS))
    return [fraction(v[i],n*unit)for i in [249,9749]]

def delta(x,y,unit):
    values=[l-r for l,r in zip(x,y,strict=True)]
    w=sum(v>0 for v in values);l=sum(v<0 for v in values)
    return dict(n=len(values),wtl=[w,len(values)-w-l,l],delta=fraction(sum(values),unit*len(values)),
           interval=interval(values,unit),p=pair(sign(w,l)))

def first(groups,tag):
    if tag=='strict':return groups['strict'],'as'
    return groups['known'],{'known':'as','automatic':'a','passed':'asnu'}[tag]

def checked(rows,names):
    for p in rows:
        n=len(p['known'])
        assert n<=DEPTH and n==len(p['strict'])
        assert all(set(p[t])<=set('asnumfx') for t in ['known','strict'])
        assert set(p['orders'])==set(names)
        for arm in names:
            order=p['orders'][arm]
            assert sorted(order)==list(range(n)) and all(type(i)is int for i in order)

def measure(rows,tag,arm):
    counts=[0]*(DEPTH+1)
    positions=[];hit10=[];selected=0
    for p in rows:
        seq,positive=first(p,tag)
        rank=None
        for i,k in enumerate(p['orders'][arm],1):
            if seq[k]in positive:
                if rank is None:rank=i
                if i<=10:selected+=1
        if rank is not None:
            counts[rank]+=1
            positions.append(rank)
        hit10.append(int(rank is not None and rank<=10))
    rrs=[UNIT//r for r in positions]
    curve=list(accumulate(counts[1:]))
    n=len(rrs)
    assert sum(hit10)==curve[9] and n==curve[-1]
    before=sum(r-1 for r in positions)
    v=dict(n=n,sum_rr_units=sum(rrs),mrr=fraction(sum(rrs),n*UNIT),
           full_mrr=fraction(sum(rrs),len(rows)*UNIT),before=before if n else None,
           hits=[curve[r-1]for r in (1,3,5,10)],curve=curve,selected10=selected)
    return v,(rrs,hit10)

def concordance(rows,arm,bad):
    macro=Q();n=pairs=ordered=0
    for p in rows:
        seq=p['known'];preceding=den=good=0
        for k in p['orders'][arm]:
            if seq[k] in 'as':preceding+=1
            elif seq[k] in bad:good+=preceding
        den=preceding*sum(c in bad for c in seq)
        if den:
            n+=1
            macro+=Q(good,den)
            pairs+=den;ordered+=good
    return dict(n=n,pairs=pairs,ordered=ordered,macro=pair(macro/n)if n else None)

def profile(rows,names=ARMS):
    assert rows and names and len(set(names))==len(names)
    checked(rows,names)
    groups={};data={};auc={}
    cost=[sum(min(len(p['known']),j)for p in rows)for j in range(1,DEPTH+1)]
    for tag in VIEWS:
        t=groups[tag]={}
        for a in names:
            t[a],trace=measure(rows,tag,a)
            if tag=='known':
                data[a]=trace
                auc[a]={v:concordance(rows,a,neg)for v,neg in (('all','fn'),('pass_only','n'))}
        assert len({m['n']for m in t.values()})==1
    return dict(allocated=len(rows),cost=cost,metrics=groups,concordance=auc),data

def project_diff(left,right,projects,unit):
    diffs=defaultdict(list)
    for x,y,k in zip(left,right,projects,strict=True):diffs[k].append(Q(x-y,unit))
    m=len(diffs)
    means=[sum(v)/len(v)for v in diffs.values()]
    omissions=[]
    if m>1:
        for i in diffs:
            rest=[q for k,l in diffs.items()if k!=i for q in l]
            omissions.append(sum(rest)/len(rest))
    return dict(count=m,equal=pair(sum(means)/m)if m else None,
                leave_out=[pair(min(omissions)),pair(max(omissions))]if omissions else None,
                group_wtl=[sum(x>0 for x in means),means.count(0),sum(x<0 for x in means)])

def panel(rows,names=ARMS,comparisons=PRIMARY):
    stats,trace=profile(rows,names)
    if not comparisons:return stats
    values=stats['comparisons']={}
    for i,(metric,unit)in enumerate([('mrr',UNIT),('top10',1)]):
        projects=[r['project']for r in rows if i or set(r['known'])&set('as')]
        for a,b in comparisons:
            key='__'.join((a,b,metric))
            assert key not in values and a!=b
            left,right=trace[a][i],trace[b][i]
            assert len(left)==len(right)==len(projects)
            m=values[key]=delta(left,right,unit)
            m['projects']=project_diff(left,right,projects,unit)
    return stats


def compute(groups,names=ARMS,comparisons=PRIMARY):
    assert set(groups)==set(BENCH)
    p={}
    result={}
    for key in BENCH:
        test=groups[key]
        stats=result[key]=panel(test,names,comparisons)
        for k,v in stats.get('comparisons',{}).items():p[key+'_'+k]=Q(*v['p'])
    assert len(p)==6*len(comparisons)
    focus={k:v for k,v in p.items()if k.startswith('defects4j_')}
    assert len(focus)==2*len(comparisons)
    return dict(panels=result,primary=holm(focus),combined=holm(p),
                unit=UNIT,draws=REPS if comparisons else 0,seed=SEED)
