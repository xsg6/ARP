"""Audit the published G114 counts. Standard-library Python 3.10+.
Run python -I -B G187_REPRODUCE.py. Output is an aggregate JSON document.
This audit uses existing data only. It is exploratory and does not refit models.
"""
from pathlib import Path
from fractions import Fraction as F
import hashlib
import json
import math
from functools import lru_cache

SOURCE = '6ee722630b40f0dc28d1c7a581c15e912cde9ddd12b84df02be8a5d67460c6f5'
METHODS = ('ten', 'two', 'five', 'last', 'pool', 'short', 'random', 'tiebreak', 'weighted')
PAIRS = ['ten__' + k for k in ('two','five','last','pool','weighted','random','short')] + ['tiebreak__short']
OUTCOMES = ('concordance','mrr','top1','top5')
UNIT = F(1,10**10)

def require(ok, note='invalid count or inconsistency'):
    if not ok:
        raise ValueError(note)

def ratio(x):
    return [x.numerator,x.denominator]

@lru_cache(None)
def distribution(n):
    # No combinations or cumulative tails in this independent calculation.
    row = [1]
    for _ in range(n):
        row = [a+b for a,b in zip(row+[0],[0]+row)]
    require(sum(row) == 2**n)
    return row

def exact(w,t,l):
    require(all(type(q) is int and q >= 0 for q in [w,t,l]))
    n = w+l
    left = min(w,l)
    a = min(F(1), F(2*sum(math.comb(n,i) for i in range(left+1)),1<<n))
    row = distribution(n)
    b = F(sum(v for i,v in enumerate(row) if abs(2*i-n) >= abs(w-l)),sum(row))
    require(a == b)
    return a

def holm(prob):
    require(prob and all(0 <= p <= 1 for p in prob.values()))
    acc = F(0)
    answer = {}
    for j,k in enumerate(sorted(prob,key=prob.get)):
        acc = max(acc,min(F(1),(len(prob)-j)*prob[k]))
        answer[k] = acc
    # Each distinct threshold enters with all records at or above it.
    grid = {p: min(F(1),p*sum(q >= p for q in prob.values())) for p in set(prob.values())}
    rebuilt = {k:max(z for q,z in grid.items() if q <= p) for k,p in reversed(list(prob.items()))}
    require(answer == rebuilt)
    return answer

def equal(a,b,tol=UNIT):
    require(abs(a-b) <= tol)

def summary(record,n):
    means,pairs = record['means'],record['pairs']
    if not n:
        require(not means and not pairs)
        return
    require(set(means) == set(METHODS) and set(pairs) == set(PAIRS))
    for row in means.values():
        require(len(row)==4 and all(0<=z<=1 for z in row))
    for name in PAIRS:
        x,y = name.split('__')
        gap,signs = pairs[name]
        require(len(gap)==len(signs)==4)
        for j,(v,wtl) in enumerate(zip(gap,signs,strict=True)):
            require(len(wtl)==3 and sum(wtl)==n)
            require(all(type(x) is int and x>=0 for x in wtl))
            # G114 publishes round(float(q),10) separately for each mean and difference.
            # Three half-step rounding errors. The observed differences lie on the decimal grid.
            equal(means[x][j]-means[y][j],v,3*UNIT/2)
            if not wtl[0]:require(v <= 0)
            if not wtl[2]:require(v >= 0)

def verify_means(record,projects,weights):
    n = sum(weights)
    for channel in ('means','pairs'):
        for key in record[channel]:
            def numbers(v):
                val = v[channel][key]
                return val if channel=='means' else val[0]
            for i,v in enumerate(numbers(record)):
                joined=sum(F(w)*numbers(p)[i] for w,p in zip(weights,projects,strict=True))/n
                equal(v,joined)

def sign_range(diffs):
    # If only rounded project differences are available, allow each rounded zero
    # to be a gain, loss or tie. Use published unrounded W/T/L when available.
    w=sum(x>0 for x in diffs)
    l=sum(x<0 for x in diffs)
    u=len(diffs)-w-l
    vals=[exact(w+a,u-a-b,l+b) for a in range(u+1) for b in range(u+1-a)]
    return w,u,l,min(vals),max(vals)

def sanity():
    require(exact(0,10,0)==1 and exact(0,0,0)==1 and exact(9,0,9)==1)
    require(exact(181,0,0)==exact(0,1,181)==F(1,2**180))
    p={'a':F(1,30),'b':F(1,30),'c':F(2,3),'d':F(3,4)}
    q=holm(p)
    require(q==holm(dict(reversed(list(p.items())))))
    require(q==dict(a=F(2,15),b=F(2,15),c=F(1),d=F(1)))
    require(sign_range([UNIT]*4+[0])==(4,1,0,F(1,16),F(3,8)))
    require(sign_range([0]*5)==(0,5,0,F(1,16),F(1)))
    demo={k:[F(1,2)]*4 for k in METHODS}
    demo['ten']=[F(3,5)]*4
    tests={k:[[F(1,10)]*4,[[1,0,0]]*4] for k in PAIRS}
    tests['tiebreak__short']=[[0]*4,[[0,1,0]]*4]
    summary(dict(means=demo,pairs=tests),1)
    tests['ten__last'][0][0]+=2*UNIT
    try:
        summary(dict(means=demo,pairs=tests),1)
    except ValueError:
        pass
    else:
        raise RuntimeError('mean and difference rounding check')
    equal(0,UNIT)
    try:
        equal(0,2*UNIT)
    except ValueError:
        pass
    else:
        raise RuntimeError('rounding guard')

def run(base):
    sanity()
    root = base['evaluation']
    scopes = root['scopes']
    ns = dict(tool=58, same=24, public=174, all=181)
    require(set(ns)==set(scopes))
    for name,c in scopes.items():
        require(c['count']['eligible']==ns[name])
        summary(c,ns[name])
    main=scopes['tool']
    by_project=root['projects']
    require(set(by_project)==set(root['leave'])=={'Chart','Closure','Lang','Math','Mockito','Time'})
    sizes={p:v['count']['eligible'] for p,v in by_project.items()}
    require(sum(sizes.values())==58 and sizes['Mockito']==0 and sum(bool(x) for x in sizes.values())==5)
    for field,value in main['count'].items():
        require(sum(z['count'][field] for z in by_project.values())==value,field)
    for p,c in by_project.items():
        summary(c,sizes[p])
    projects=[d for p,d in by_project.items() if sizes[p]]
    verify_means(main,projects,[v for v in sizes.values() if v])
    macro=root['project_equal']
    require(macro['n']==5)
    summary(macro,5)
    verify_means(macro,projects,[1]*5)
    for p,leave in root['leave'].items():
        n=58-sizes[p]
        require(n==leave['n'])
        summary(leave,n)
        kept=[q for q,z in sizes.items() if q!=p and z]
        verify_means(leave,[by_project[q] for q in kept],[sizes[q] for q in kept])
        for k in PAIRS:
            for j in range(4):
                signs=[sum(by_project[q]['pairs'][k][1][j][a] for q in kept) for a in range(3)]
                require(signs==leave['pairs'][k][1][j])
                if p=='Mockito':
                    require(signs==main['pairs'][k][1][j])
    all_p={}
    reports=[]
    for panel,d in scopes.items():
        for k in PAIRS:
            for j,outcome in enumerate(OUTCOMES):
                val=d['pairs'][k][0][j]
                counts=d['pairs'][k][1][j]
                key=panel,k,outcome
                all_p[key]=exact(*counts)
                reports.append(dict(scope=panel,pair=k,outcome=outcome,difference=float(val),
                                    counts=counts,exact=ratio(all_p[key])))
    all_holm=holm(all_p)
    tool=holm({k:v for k,v in all_p.items() if k[0]=='tool'})
    direct=holm({k:v for k,v in all_p.items() if k[:2]==('tool','ten__last') and k[2] in OUTCOMES[:2]})
    require((len(direct),len(tool),len(all_holm))==(2,32,128))
    pos={}
    for row in reports:
        k=row['scope'],row['pair'],row['outcome']
        row['holm128']=ratio(all_holm[k])
        if k in direct:
            row['holm2']=ratio(direct[k])
        if k in tool:
            row['holm32']=ratio(tool[k])
            pair,j=k[1],OUTCOMES.index(k[2])
            values=[d['pairs'][pair][0][j] for d in projects]
            win,zeros,loss,lo,hi=sign_range(values)
            wtl=macro['pairs'][pair][1][j]
            require(wtl[0]>=win and wtl[2]>=loss and wtl[1]<=zeros)
            prob=exact(*wtl)
            require(lo<=prob<=hi)
            pos[k]=prob
            row['project']=dict(counts=wtl,exact=ratio(prob),mean=float(macro['pairs'][pair][0][j]),
                                rounded_only=[win,zeros,loss],bounds=[ratio(lo),ratio(hi)])
            if j<2:
                row['interval']=list(map(float,root['intervals'][pair][j]))
            without=[v['pairs'][pair][0][j] for name,v in root['leave'].items() if sizes[name]]
            row['leave']=[float(min(without)),float(max(without))]
    corrected=holm(pos)
    for r in reports:
        if 'project' in r:
            r['project']['holm32']=ratio(corrected[(r['scope'],r['pair'],r['outcome'])])
    return dict(source=SOURCE,design='exploratory',samples=ns,projects=sizes,
                order=['gain','tie','loss'],rounded_only_order=['gain','unresolved','loss'],
                agreement=dict(defect_tests=128,project_tests=32,units='defects or projects'),
                audit=reports)

def main():
    f=Path(__file__).resolve().parent/'G114_SUMMARY.json'
    require(f.is_file() and f.resolve()==f)
    raw=f.read_bytes().replace(b'\r\n',b'\n')
    require(hashlib.sha256(raw).hexdigest()==SOURCE,'G114 version mismatch')
    out=run(json.loads(raw,parse_float=F))
    print(json.dumps(out,sort_keys=True,separators=(',',':'),allow_nan=False))

if __name__=='__main__':
    main()
