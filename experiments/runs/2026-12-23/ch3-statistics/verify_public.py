"""Independent numerical verification. Requires only NumPy and the anonymized outputs."""
from pathlib import Path
import gzip,csv,io,json,math,hashlib,itertools,statistics,bisect
from collections import Counter
from fractions import Fraction as F
import numpy as np
D=Path(__file__).resolve().parent
load=lambda name:json.loads((D/name).read_bytes())
def eq(x,y):
    if isinstance(x,(list,tuple,np.ndarray)):
        assert len(x)==len(y)
        for i,j in zip(x,y):eq(i,j)
    elif x is None:assert y is None
    else:assert math.isclose(float(x),float(y),rel_tol=1e-9,abs_tol=2e-11),(x,y)
def sign(v):
    w=[F(x) for x in v if x]
    if not sum(w):return 1.
    scale=math.lcm(*(x.denominator for x in w))
    a=[int(scale*x) for x in w]
    cut=(sum(abs(x) for x in a)-abs(sum(a)))//2
    dp=Counter({0:1})
    for k in sorted(map(abs,a),reverse=True):
        dp.update({i+k:q for i,q in dp.items() if i+k<=cut})
    return 2*sum(dp.values())/(2**len(a))
def adjust(row,table,key):
    if row['p'] is None:
        assert row[key] is None
        return
    v=[1. if s['p'] is None else s['p'] for s in table]
    eq(row[key],min(1,max(x*sum(t>=x for t in v) for x in v if x<=row['p'])))
def distribution(v,seed):
    a=np.array(v,dtype=float)
    i=np.random.default_rng(seed).integers(len(a),size=(3000,len(a)))
    return np.quantile(np.sum(a[i],axis=1)/len(a),[.025,.975])
def ttail(t,d):
    # Substitute x=sqrt(d) tan(theta) in the two-sided Student tail.
    theta=math.atan(abs(t)/math.sqrt(d))
    xx,ww=np.polynomial.legendre.leggauss(128)
    def mass(lower):
        half=(math.pi/2-lower)/2
        return half*math.fsum(ww*np.cos(lower+half*(1+xx))**(d-1))
    return mass(theta)/mass(0)
def check_auc(a,s):
    bugs=sorted(set(x[0] for x in a));n=len(bugs)
    pos=[x for x in a if x[2]==1];neg=[x for x in a if x[2]==0]
    assert len(a)==s['candidates'] and len(pos)==58 and len(neg)+len(pos)==len(a)
    eq(n,s['n'])
    eq(len(set(p[0] for p in pos)),s['positive_defects'])
    eq(len(set(p[0] for p in neg)),s['negative_defects'])
    def u(rows):
        p=[x for x in rows if x[2]]
        q=[x for x in rows if not x[2]]
        if not p or not q:return None
        z=[]
        for j in (3,4):
            ordered=sorted(x[j] for x in q)
            z.append(sum(bisect.bisect_left(ordered,x[j])+bisect.bisect_right(ordered,x[j]) for x in p)/(2*len(p)*len(q)))
        return z
    x,y=u(a);eq([x,y,x-y],[s['full'],s['passing'],s['delta']])
    vals=[u([x for x in a if x[0]!=b]) for b in bugs]
    if None in vals:assert s['p'] is s['se'] is None
    else:
        v=[x-y for x,y in vals]
        se=statistics.stdev(v)*(n-1)/math.sqrt(n)
        eq(se,s['se']);eq(ttail((x-y)/se,n-1),s['p'])
    group={b:[] for b in bugs}
    for x in a:group[x[0]].append(x)
    dist=[]
    for chosen in np.random.default_rng(20261208).choice(bugs,size=(1000,n)):
        pair=u([x for b in chosen for x in group[b]])
        if pair:dist.append(pair[0]-pair[1])
    eq(len(dist),s['valid']);eq(np.percentile(dist,[2.5,97.5]),s['ci'])
def main():
    if not __debug__:raise RuntimeError
    buf=gzip.decompress((D/'public-pairs.json.gz').read_bytes());v=json.loads(buf);r=load('results.json');res=r['tests']
    assert hashlib.sha256(buf).hexdigest()=='67100aac07942f525dc1489e8944cf37f0440bc0dbf4aab1341d518a7941af15'
    check=list(csv.DictReader(io.StringIO((D/'tests.csv').read_text(encoding='utf8'))))
    assert len(res)==len(check)==len(set((t['family'],t['contrast']) for t in res))==47
    for g,stats in r['old_main'].items():
        d={b['defect']:F(1,b['multi'])-F(1,b['single']) for b in v['held'] if b['generator']==g}
        eq([len(d),statistics.mean(d.values()),sign(d.values())],[stats['n'],stats['delta'],stats['p']])
        for pr,value in stats['without_project'].items():
            eq(statistics.mean(y for key,y in d.items() if key.split('-')[0]!=pr),value)
        eq(min(1,2**(1-sum(bool(k) for k in d.values()))),stats['minimum_p'])
    raw=v['cold']['data'];ids=sorted(raw)
    times=np.array([[((b[0]+b[1])-(row[0][0]+row[0][1]))*.5 for b in row[1:]] for k in ids for row in [raw[k]]])
    tails=np.zeros(4,dtype=int)
    rng=np.random.default_rng(20261223)
    for i in range(0,199999,1000):
        bits=rng.integers(0,2,size=(min(1000,199999-i),197),dtype=np.int8)
        mask=bits.astype(bool)
        for j in range(4):
            zz=times[:,j]
            dif=np.where(mask,zz,-zz).sum(axis=1)
            tails[j]+=int(np.count_nonzero(np.abs(dif)+1e-9>=abs(math.fsum(zz))))
    for row,t in zip(check,res):
        c=t['contrast'];f=t['family']
        assert row['contrast']==c and row['family']==f
        for k in ('n','delta','p','holm','holm47'):eq(t[k],float(row[k]) if row[k] else None)
        adjust(t,res,'holm47');adjust(t,[s for s in res if s['family']==f],'holm')
        if f=='auc':
            z=[x for x in v['auc'] if c=='all_known' or x[1]=='passed' or (c=='compilable' and x[1]=='tests_failed')]
            check_auc(z,t);continue
        if f in ('seconds','coverage'):
            k=['A','P','S','ComPass'].index(c.split('-')[0])
            if f=='seconds':
                diff=times[:,k].tolist()
                eq(tails[k],t['tail']);eq((1+tails[k])/200000,t['p'])
                eq(distribution(diff,20261209),t['ci']);eq(math.fsum(diff),t['total'])
            else:
                diff=[int(bool(raw[b][k+1][2]))-int(bool(raw[b][0][2])) for b in v['cold']['eligible']]
                eq(sum(len(raw[b][k+1][2]) for b in ids),t['kept'])
        else:
            a,b=[r['codes'][i] for i in c.split('@')[0].split('-')]
            def values(fold):
                for name,item in sorted(v['folds'][fold].items()):
                    x,y=item['ranks'][a],item['ranks'][b]
                    if not item['correct']:
                        assert x==y==0
                    elif f=='topk':
                        cut=int(c[-1]);yield int(x<=cut)-int(y<=cut)
                    else:yield F(y-x,x*y)
            if f=='lopo':
                parts={k[5:]:list(values(k)) for k in v['folds'] if k!='primary'}
                diff=[statistics.mean(p) for p in parts.values()]
                eq(t['weighted'],statistics.mean(itertools.chain.from_iterable(parts.values())))
                for name,s in parts.items():eq([len(s),statistics.mean(s)],t['folds'][name])
            else:
                diff=list(values('primary'))
                if f=='mrr':eq(distribution(diff,20261208),t['ci'])
        eq(len(diff),t['n']);eq(statistics.mean(diff),t['delta'])
        eq([sum(x>0 for x in diff),diff.count(0),sum(x<0 for x in diff)],t['wtl'])
        if f!='seconds':eq(sign(diff),t['p'])
    checks=dict(verified=True,tests=len(res),unestimable=sum(s['p'] is None for s in res),prior=2,mc_rows=199999,
                hashes={p:hashlib.sha256((D/p).read_bytes()).hexdigest() for p in ['public-pairs.json.gz','results.json','tests.csv']})
    out=D/'public-checks.json'
    if not out.exists():out.write_bytes((json.dumps(checks,indent=2)+'\n').encode())
    assert checks==load('public-checks.json')
    print('PASS',len(res),'contrasts, effects, p-values, multiplicity and intervals; two prior primary comparisons')
if __name__=='__main__':main()
