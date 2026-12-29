"""G211. Rebuild the full evaluation using histograms and reverse indexes."""
from collections import Counter
from fractions import Fraction as F
import math,itertools,random
if not __debug__:raise RuntimeError()
UNIT=math.lcm(*range(1,41))
def ratio(t,x):
    if not x:return None
    f=t/x if isinstance(t,F)else F(t,x)
    return [f.numerator,f.denominator]

def independent(rows,arms):
    expected={};tracks={};auc={}
    expenses=[0]*40
    for row in rows:
        for j in range(len(row['known'])):expenses[j]+=1
    for i in range(1,40):expenses[i]+=expenses[i-1]
    for tag,codes in [('automatic','a'),('known','as'),('passed','asnu'),('strict','as')]:
        m=expected[tag]={}
        for k in arms:
            hit=[0]*40
            hits=firsts=before=0
            rr=[];top=[]
            pairs={s:[0,0,0,F()]for s in ['all','pass_only']}
            for p in rows:
                seq=p['strict'if tag=='strict'else'known']
                assert set(p['orders'])==set(arms)
                order=p['orders'][k]
                assert len(order)==len(seq) and set(order)==set(range(len(seq)))
                loc={v:j+1 for j,v in enumerate(order)}
                pos=[loc[j]for j,t in enumerate(seq)if t in codes]
                hits+=sum(v<11 for v in pos)
                top.append(int(any(v<11 for v in pos)))
                if not pos:continue
                r=min(pos)
                assert UNIT%r==0
                firsts+=1;before+=r-1;rr.append(UNIT//r)
                for z in range(r-1,40):hit[z]+=1
                if tag=='known':
                    for s,bad in [('all','nf'),('pass_only','n')]:
                        neg=[loc[j]for j,t in enumerate(seq)if t in bad]
                        if not neg:continue
                        x=sum(a<b for a,b in itertools.product(pos,neg));y=len(pos)*len(neg)
                        v=pairs[s];v[0]+=1;v[1]+=y;v[2]+=x;v[3]+=F(x,y)
            if tag=='known':
                tracks[k]=(rr,top)
                auc[k]={z:dict(n=a,pairs=b,ordered=c,macro=ratio(d,a))for z,(a,b,c,d)in pairs.items()}
            m[k]=dict(n=firsts,sum_rr_units=sum(rr),mrr=ratio(sum(rr),firsts*UNIT),
                full_mrr=ratio(sum(rr),len(rows)*UNIT),before=before if firsts else None,
                hits=[hit[x]for x in (0,2,4,9)],curve=hit,selected10=hits)
    return dict(allocated=len(rows),cost=expenses,metrics=expected,concordance=auc),tracks

def chance(w,l):
    t=w+l
    return F(sum(math.comb(t,r)for r in range(t+1)if abs(2*r-t)>=abs(w-l)),1<<t)
def contrast(x,y,den):
    diff=list(map(int.__sub__,x,y));n=len(diff)
    a,b=sum(z>0 for z in diff),sum(z<0 for z in diff)
    p=chance(a,b)
    if n:
        if max(diff)!=min(diff):
            rng=random.Random(20261229)
            bits=n.bit_length()
            samples=Counter()
            for _ in range(10000):
                total=0
                for __ in range(n):
                    i=rng.getrandbits(bits)
                    while i>=n:i=rng.getrandbits(bits)
                    total+=diff[i]
                samples[total]+=1
            acc=0;ci=[]
            for total,count in sorted(samples.items()):
                for q in [250,9750]:
                    if acc<q<=acc+count:ci.append(ratio(total,n*den))
                acc+=count
            assert acc==10000 and len(ci)==2
        else:ci=[ratio(min(diff),den)]*2
    else:ci=None
    return dict(n=n,wtl=[a,n-a-b,b],delta=ratio(sum(diff),n*den),p=[p.numerator,p.denominator],interval=ci)
def adjustment(values):
    out={}
    for k,p in values.items():
        q=min(F(1),max(v*sum(t>=v for t in values.values())for v in set(values.values())if v<=p))
        out[k]=[q.numerator,q.denominator]
    return out


def projects(x,y,groups,den):
    assert len(x)==len(y)==len(groups)
    values=list(map(int.__sub__,x,y));n=len(values)
    total=sum(values);u=Counter();c=Counter(groups)
    for i,t in enumerate(groups):u[t]+=values[i]
    equal=sum(F(u[k],num*den)for k,num in c.items())
    leaves=[F(total-u[k],(n-count)*den)for k,count in c.items() if count<n]
    return dict(count=len(c),equal=ratio(equal,len(c)),group_wtl=[sum(u[k]>0 for k in c),sum(u[k]==0 for k in c),
       sum(u[k]<0 for k in c)],leave_out=[ratio(min(leaves),1),ratio(max(leaves),1)]if leaves else None)

ARMS=['Base','LoRA','FFT','Repair','B','B0','D0','TD','I0','R0','T0','I','R']
PRIMARY=[('B0','B')]+[('TD',k)for k in ('B0','I0','R0','D0','T0')]


def compute(data,names=ARMS,comparisons=PRIMARY):
    scores={};pv={}
    for d,rows in data.items():
        tab,out=independent(rows,names)
        scores[d]=tab
        if not comparisons:continue
        main=tab['comparisons']={}
        units=[[p['project']for p in rows if 'a'in p['known']or 's'in p['known']],[p['project']for p in rows]]
        for source,other in comparisons:
            for i,name in enumerate(['mrr','top10']):
                den=[UNIT,1][i]
                k='__'.join([source,other,name])
                x=out[source][i];y=out[other][i]
                assert len(x)==len(y)==len(units[i])
                m=main[k]=contrast(x,y,den)
                m['projects']=projects(x,y,units[i],den)
                pv[d+'_'+k]=F(*m['p'])
        assert len(main)==2*len(comparisons)
    assert len(pv)==6*len(comparisons)
    return dict(panels=scores,primary=adjustment({k:v for k,v in pv.items()if k.startswith('defects4j_')}),
                combined=adjustment(pv),unit=UNIT,draws=10000 if comparisons else 0,seed=20261229)
