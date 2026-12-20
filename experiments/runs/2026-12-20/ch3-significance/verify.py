"""Independent check of exported ranks and tests via subset counts. Run with python -B."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction as F
import csv, math

HERE=Path(__file__).resolve().parent

def rows(name):
    with (HERE/(name+'.csv')).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))

def check(value,expected):
    if not math.isclose(float(value),float(expected),rel_tol=1e-10,abs_tol=1e-13):
        raise RuntimeError((value,expected))

def permutation(d):
    # Count assignments whose total negative weight is in the smaller tail.
    scale=math.lcm(*(v.denominator for v in d))
    z=[int(v*scale) for v in d if v]
    if not sum(z):
        return F(1)
    bound=(sum(map(abs,z))-abs(sum(z)))//2
    freq=Counter({0:1})
    for weight in sorted(map(abs,z),reverse=True):
        freq.update({s+weight:c for s,c in freq.items() if s+weight<=bound})
    return F(2*sum(freq.values()),2**len(z))

def check_holm(group,p,adj):
    for row in group:
        # At equal p, use the first (largest) factor for the tied block.
        vals=[float(r[p]) for r in group]
        check(row[adj],min(1,max(v*sum(x>=v for x in vals) for v in vals if v<=float(row[p]))))

def check_all():
    ranks=rows('ranks')
    mrr=rows('mrr')
    top=rows('topk')
    for t in mrr+top:
        group=[r for r in ranks if r['labels']==t['labels'] and r['generator']==t['generator']]
        check(len(group),t['eligible'])
        check(len({r['defect'] for r in group}),len(group))
        a,b=([int(r[t[k]]) for r in group] for k in ('left','right'))
        if 'k' in t:
            k=int(t['k'])
            d=[int(x<=k)-int(y<=k) for x,y in zip(a,b)]
            check(t['left_hits'],sum(x<=k for x in a))
            check(t['right_hits'],sum(y<=k for y in b))
            check(t['left_only'],d.count(1))
            check(t['right_only'],d.count(-1))
            check(t['p'],permutation(d))
        else:
            d=[F(y-x,x*y) for x,y in zip(a,b)]
            check(t['delta'],sum(d)/len(d))
            check(t['p'],permutation(d))
            check(t['tie'],d.count(0))
            check(t['win'],sum(x>0 for x in d))
            check(t['loss'],sum(x<0 for x in d))
            blocks=defaultdict(F)
            for r,v in zip(group,d):
                blocks[r['defect'].split('-')[0]]+=v
            check(t['project_p'],permutation(list(blocks.values())))
    check_holm([r for r in mrr if r['primary']=='1'],'p','holm_primary')
    for cohort in ('original','holdout'):
        for source in [mrr,top]:
            group=[r for r in source if r['cohort']==cohort]
            check_holm(group,'p','holm')
            if source is mrr:
                check_holm(group,'project_p','project_holm')
    check(len(mrr),42)
    check(len(top),84)
    print('Verified 42 MRR, 42 project sensitivities, 84 Top-k and all Holm adjustments.')

if __name__=='__main__':
    check_all()
