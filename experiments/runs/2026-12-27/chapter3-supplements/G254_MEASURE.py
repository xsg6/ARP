"""G254. Evaluate sealed integer scores and deterministic orders.
Only functions in this module restrict evaluation rows by outcome.
All probabilities and estimates are exact fractions until display.
"""
from collections import Counter,defaultdict
from fractions import Fraction as F
from functools import lru_cache
from itertools import product,permutations
from math import comb,lcm
from random import Random
import G211_CHECK as second
import G211_METRICS as first
if not __debug__:raise RuntimeError('assertions required')
POINTS=tuple(a+b+str(p)for a in 'PMF'for b in 'XZ' for p in (1,2,5,10))+('PS','MS','FS')
BASE=('B','B0','TD','AD','X1D','X10D','Z1D','Z10D')
METHODS=POINTS+BASE+('Random',)
VIEWS=('judged','passed','shared','full')
PANELS=first.BENCH
SEED=20261229
DRAWS=10000
assert len(set(METHODS))==len(METHODS)==36
assert first.SEED==SEED and first.REPS==DRAWS

@lru_cache(maxsize=10000)
def hit(h,n,r,rev):
    assert 0<=h and 1<=r<=n and n+h<=40
    if not rev:
        pmf=[F(comb(n-j,r-1),comb(n,r))for j in range(1,n-r+2)]
    else:
        pmf=[];survival=F(1)
        for j in range(n-r+1):
            chosen=survival*r/(n-j)
            pmf.append(chosen)
            survival-=chosen
        assert not survival
    assert sum(pmf)==1 and min(pmf)>0
    return (sum(p/(h+j)for j,p in enumerate(pmf,1)),)+tuple(
        sum(pmf[:max(0,k-h)],F())for k in (1,5,10))

def pick(y,mode,rev):
    assert mode in VIEWS and set(y)<=set('asfnuxm')and len(y)<=40
    if rev:
        a={j for j,k in enumerate(y)if k=='a'or k=='s'}
        b={j for j,k in enumerate(y)if k=='n'}
        if mode!='full'and (not a or not b):return None
        if mode in ('shared','full'):
            ids=set(range(len(y)))
            b.update(j for j,k in enumerate(y)if k=='f')
        elif mode=='judged':ids=a|b
        else:ids=a|b|{j for j,k in enumerate(y)if k=='u'}
        return tuple(sorted(ids)),tuple(sorted(a)),tuple(sorted(b))
    if mode!='full'and ('n'not in y or not set(y)&set('as')):return None
    allowed={'judged':'asn','passed':'asnu'}.get(mode,'asfnuxm')
    ids=tuple(j for j,x in enumerate(y)if x in allowed)
    return ids,tuple(i for i in ids if y[i]in 'as'),tuple(i for i in ids if y[i]in 'fn')

def one(s,ids,a,b,rev):
    if not a:return None,None,0,0,0
    if not rev:
        top=max(s[i]for i in a)
        h=sum(s[i]>top for i in ids)
        n=sum(s[i]==top for i in ids)
        r=sum(s[i]==top for i in a)
        win=sum(s[i]>s[j]for i in a for j in b)
        equal=sum(s[i]==s[j]for i in a for j in b)
    else:
        # Walk score levels and count negatives already seen at lower levels.
        groups=defaultdict(lambda:[0,0,0])
        for i in ids:groups[s[i]][0]+=1
        for i in a:groups[s[i]][1]+=1
        for i in b:groups[s[i]][2]+=1
        win=equal=lower=seen=0
        for k in sorted(groups):
            count,positive,negative=groups[k]
            if positive:
                h=len(ids)-seen-count;n=count;r=positive
                win+=positive*lower
                equal+=positive*negative
            seen+=count;lower+=negative
        assert seen==len(ids)
    pairs=len(a)*len(b)
    assert 0<=win+equal<=pairs
    return hit(h,n,r,rev),F(2*win+equal,2*pairs)if pairs else None,win,equal,pairs-win-equal

def freeze(q,row,rev):
    n=len(row['known'])
    assert set(q)==set(POINTS)
    result=dict(q)
    result['Random']=[0]*n
    for k in BASE:
        order=row['orders'][k]
        assert sorted(order)==list(range(n))
        if rev:v=[-order.index(i)for i in range(n)]
        else:
            v=[None]*n
            for j,i in enumerate(order):v[i]=-j
        result[k]=v
    assert set(result)==set(METHODS)
    assert all(len(s)==n and all(type(v)is int and abs(v)<=10*1536*10**12 for v in s)for s in result.values())
    return result

def mean(items):
    return sum(items,F())/len(items)if items else None

def summary(out,seq):
    v=[x[0]for x in seq if x[0]is not None];m=[x[1]for x in seq if x[1]is not None]
    assert len(v)==out['eligible']and len(m)==out['mixed']
    count=[sum(q[j]for q in seq)for j in (2,3,4)]
    assert sum(count)==out['pairs']
    assert len(seq)==out['included']
    t={k:mean([z[i]for z in v])for i,k in enumerate(('mrr','rank1','top5','top10'))}
    t.update(auc=mean(m),all_mrr=sum((z[0]for z in v),F())/len(seq)if seq else None,
             ahead=count[0],equal=count[1],behind=count[2])
    return t

def compatible(t,ref,tag,n):
    # All deterministic methods keep their complete ranking in the full view.
    v=ref['metrics']['known'][tag];a=ref['concordance'][tag]['all']
    assert n['allocated']==ref['allocated']and n['eligible']==v['n']and n['mixed']==a['n']
    assert t['equal']==0 and n['pairs']==a['pairs']and t['ahead']==a['ordered']
    assert t['mrr']==F(*v['mrr'])and t['all_mrr']==F(*v['full_mrr'])and t['auc']==F(*a['macro'])
    assert [t[k]*v['n'] for k in ('rank1','top5','top10')]==[v['hits'][j]for j in (0,2,3)]

def score_panel(group,scores,ref,rev,stop):
    ready=[freeze(p,row,rev)for p,row in zip(scores,group,strict=True)]
    if rev:
        for fixed,q,row in zip(ready,scores,group,strict=True):
            assert fixed==freeze(q,row,False)
    views={};paired={}
    for tag in VIEWS:
        stop()
        scope=Counter({k:0 for k in ('allocated','included','nonempty','eligible','mixed','items','positive','negative','pairs')})
        scope['allocated']=len(group)
        seq={k:[]for k in METHODS};project={'mrr':[],'auc':[]}
        for i,(row,q)in enumerate(zip(group,ready,strict=True)):
            if i%32==0:stop()
            selected=pick(row['known'],tag,rev)
            if rev:assert selected==pick(row['known'],tag,False)
            if selected is None:continue
            ids,pos,neg=selected
            assert set(pos).isdisjoint(neg)and (set(pos)|set(neg))<=set(ids)
            scope.update(dict(included=1,nonempty=int(bool(ids)),eligible=int(bool(pos)),mixed=int(bool(pos and neg)),
                              items=len(ids),positive=len(pos),negative=len(neg),pairs=len(pos)*len(neg)))
            if pos:project['mrr'].append(row['project'])
            if pos and neg:project['auc'].append(row['project'])
            for k in METHODS:
                item=one(q[k],ids,pos,neg,rev)
                if rev:assert item==one(q[k],ids,pos,neg,False)
                seq[k].append(item)
        out={k:summary(scope,seq[k])for k in METHODS}
        views[tag]=dict(counts=dict(scope),methods=out)
        paired[tag]=dict(project=project,auc={k:[x[1]for x in v if x[1]is not None]for k,v in seq.items()},
                         mrr={k:[x[0][0]for x in v if x[0]is not None]for k,v in seq.items()})
        if tag=='full':
            assert len(group)==scope['included']
            if ref:
                for k in BASE:compatible(out[k],ref,k,scope)
        else:assert scope['included']==scope['eligible']==scope['mixed']
    a,b,c,d=[views[t]['counts']for t in VIEWS]
    assert a['positive']+a['negative']==a['items']<=b['items']<=c['items']<=d['items']
    assert a['positive']==b['positive']==c['positive']<=d['positive']
    assert a['negative']==b['negative']<=c['negative']<=d['negative']
    assert a['pairs']==b['pairs']<=c['pairs']<=d['pairs']
    assert all(paired[t]['project']==paired['judged']['project']for t in ('passed','shared'))
    assert paired['judged']['auc']==paired['passed']['auc']
    assert all(views['judged']['methods'][k]['equal']==views['passed']['methods'][k]['equal']for k in METHODS)
    if ref:
        for k in BASE:
            expected=ref['concordance'][k]['pass_only'];actual=views['judged']['methods'][k]
            assert a['pairs']==expected['pairs'] and a['mixed']==expected['n']
            assert actual['ahead']==expected['ordered']and actual['auc']==F(*expected['macro'])
    return views,paired


def specifications():
    out=[]
    for b in 'XZ':
        ten='P'+b+'10'
        last='P'+b+'1'
        mix='M'+b+'10'
        more='F'+b+'10'
        out.extend((ten,last,t,k)for t,k in
                   [('judged','auc'),('judged','mrr'),('shared','mrr'),('full','mrr')])
        out+=[(mix,ten,'full','mrr'),(more,mix,'full','mrr')]
    assert len(set(out))==len(out)==12
    return out

def interval(blocks,rev,stop):
    size=sum(map(len,blocks))
    assert size and all(blocks)
    unit=lcm(*(v.denominator for block in blocks for v in block))
    values=[[v.numerator*(unit//v.denominator)for v in block]for block in blocks]
    rng=Random(SEED)
    if not rev:
        totals=[]
        for j in range(DRAWS):
            if j%1000==0:stop()
            totals.append(sum(sum(a[rng.randrange(len(a))]for _ in a)for a in values))
        totals.sort()
        return [F(totals[k],unit*size)for k in (249,9749)]
    freq=Counter()
    ns=[(len(t),len(t).bit_length(),t)for t in values]
    for j in range(DRAWS):
        if j%1000==0:stop()
        acc=0
        for n,width,a in ns:
            for _ in range(n):
                selected=rng.getrandbits(width)
                while selected>=n:selected=rng.getrandbits(width)
                acc+=a[selected]
        freq[acc]+=1
    result=[];count=0
    for x in sorted(freq):
        for k in (250,9750):
            if count<k<=count+freq[x]:result.append(F(x,size*unit))
        count+=freq[x]
    assert count==DRAWS and len(result)==2
    return result

def comparison(a,b,projects,roster,rev,stop):
    diff=[x-y for x,y in zip(a,b,strict=True)]
    assert len(diff)==len(projects)>0 and all(isinstance(z,F)and -1<=z<=1 for z in diff)
    assert len(set(roster))==len(roster) and set(projects)<=set(roster)
    if not rev:
        bins=defaultdict(list)
        for p,d in zip(projects,diff):bins[p].append(d)
        blocks=[bins[p]for p in roster if p in bins]
        w=sum(d>0 for d in diff)
        lose=sum(d<0 for d in diff)
        p=first.sign(w,lose)
        omitted=[(sum(diff)-sum(t))/(len(diff)-len(t))for t in blocks if len(t)<len(diff)]
        average=mean(diff)
    else:
        blocks=[[d for d,r in zip(diff,projects)if r==z]for z in roster if z in projects]
        w=sum(x>y for x,y in zip(a,b));lose=sum(x<y for x,y in zip(a,b))
        p=second.chance(w,lose)
        omitted=[mean([v for v,r in zip(diff,projects)if r!=z])for z in roster if z in projects]if len(blocks)>1 else []
        average=mean(a)-mean(b)
    assert sum(map(len,blocks))==len(diff)
    project=[mean(t)for t in blocks]
    endpoints=[min(omitted),max(omitted)]if omitted else None
    pw=sum(x>0 for x in project);pl=sum(x<0 for x in project)
    detail=dict(count=len(blocks),equal=mean(project),leave_out=endpoints,group_wtl=[pw,len(blocks)-pw-pl,pl])
    return dict(n=len(diff),delta=average,interval=interval(blocks,rev,stop),wtl=[w,len(diff)-w-lose,lose],p=p,projects=detail)

def exact(v,display=False):
    if isinstance(v,F):return float(v)if display else [v.numerator,v.denominator]
    if type(v)in (tuple,list):return [exact(a,display)for a in v]
    if type(v)is dict:return {k:exact(a,display)for k,a in v.items()}
    assert v is None or type(v)is int
    return v

def adjusted(ps,rev):
    result=(second.adjustment if rev else first.holm)(ps)
    return {k:F(*v)for k,v in result.items()}

def measure(data,scores,archived,rev,stop):
    assert set(data)==set(scores)==set(archived)==set(PANELS)
    values={};tests={};all_p={};main_p={}
    for d in PANELS:
        stop()
        roster=list(dict.fromkeys(t['project']for t in data[d]))
        assert all(type(t)in (str,int)for t in roster)
        table,paired=score_panel(data[d],scores[d],archived[d],rev,stop)
        assert table['judged']['counts']['mixed']==dict(defects4j=44,gitbugjava=9,humanevaljava=10)[d]
        if d=='defects4j':
            tot=table['full']['counts']
            assert (tot['allocated'],tot['items'],tot['eligible'],tot['positive'],tot['mixed'],tot['pairs'])==(488,16366,197,685,197,16609)
            assert table['judged']['counts']['pairs']==348
        values[d]=table
        tests[d]={}
        for a,b,t,m in specifications():
            scope=paired[t]
            result=comparison(scope[m][a],scope[m][b],scope['project'][m],roster,rev,stop)
            assert result['delta']==table[t]['methods'][a][m]-table[t]['methods'][b][m]
            k='__'.join((a,b,t,m))
            tests[d][k]=result
            all_p[d+'_'+k]=result['p']
            if d=='defects4j':main_p[d+'_'+k]=result['p']
    assert len(main_p)==12 and len(all_p)==36
    evidence=dict(comparisons=tests,primary=adjusted(main_p,rev),combined=adjusted(all_p,rev),seed=SEED,draws=DRAWS)
    report=dict(tables=values,tests=evidence)
    return exact(report),exact(report,True)


def demo():
    # Exhaust all orders inside a tie including several positives.
    ties=visits=outcomes=0
    for h in (0,1,3,4,5,7,9,10,11,30):
        for n in range(1,7):
            for r in range(1,n+1):
                a=hit(h,n,r,False)
                assert a==hit(h,n,r,True)
                places=[h+next(i for i,v in enumerate(seq,1)if v<r)for seq in permutations(range(n))]
                brute=(mean([F(1,j)for j in places]),)+tuple(F(sum(j<=k for j in places),len(places))for k in (1,5,10))
                assert a==brute
                ties+=1;visits+=len(places)
    for n in range(5):
        for s in product('asfnuxm',repeat=n):
            y=''.join(s);outcomes+=1
            for tag in VIEWS:
                take=pick(y,tag,False)
                assert take==pick(y,tag,True)
                if take is not None:
                    for scores in [[0]*n,list(range(n)),[0,1,1,-2][:n]]:
                        left=one(scores,*take,False)
                        right=one(scores,*take,True)
                        assert left==right
                        if len(set(scores))==1 and left[1]is not None:assert left[1]==F(1,2)
    group=[];items=[]
    for i,y in enumerate(['','u','anumfx','sn','s','xmsfa','uu','nnf','anmnsf','usnan','af','assnas']):
        group.append(dict(project=i%3,known=y,orders={k:list(reversed(range(len(y))))for k in BASE}))
        items.append({k:[j%2 for j in range(len(y))]for k in POINTS})
    view,paired=score_panel(group,items,None,False,lambda:None)
    assert (view,paired)==score_panel(group,items,None,True,lambda:None)
    assert view['judged']['counts']['included']==5 and view['full']['counts']['included']==12
    assert view['full']['methods']['Random']['auc']==F(1,2)
    assert view['judged']['methods']['Random']['mrr']>=view['passed']['methods']['Random']['mrr']>=view['shared']['methods']['Random']['mrr']
    a=[F(1,3),F(2,3),F(0),F(1,2),F(1,2),F(3,11)]
    b=[F(1,2),F(0),F(1),F(1,2),F(3,11),F(1,2)]
    p=[7,3,8,8,7,7];order=[8,4,3,7]
    x=comparison(a,b,p,order,False,lambda:None)
    assert x==comparison(a,b,p,order,True,lambda:None)
    assert x['wtl']==[2,1,3] and x['projects']['count']==3 and x['p']==1
    assert comparison(a,a,[0]*6,[0],True,lambda:None)['projects']['leave_out']is None
    ps={j:first.sign(j,20-j)for j in range(21)}
    assert ps=={j:second.chance(j,20-j)for j in ps}and adjusted(ps,False)==adjusted(ps,True)
    assert ties==210 and outcomes==2801 and len(METHODS)==36 and len(specifications())==12
    return dict(ties=ties,permutations=visits,strings=outcomes,draws=DRAWS,methods=len(METHODS),tests=len(specifications())*3)
