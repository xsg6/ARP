"""G251. Retrospective analysis of a frozen pool. Words, strings, bugs and
rank changes are counted separately. All inputs are server-side permutations.
Only summary totals are returned. Standard Python 3.10+.
"""
from fractions import Fraction
from collections import Counter,defaultdict
from itertools import accumulate,groupby,product
from math import lcm
import G211_METRICS as met
import G211_CHECK as check
if not __debug__:raise RuntimeError('assertions required')

NAMES=('defects4j','gitbugjava','humanevaljava')
SCOPES=('FULL','ALIGNED','EXACT')
PAIRS=(('D0','R0'),('TD','T0'))+tuple((k+'D',k) for k in ('Q','XS','X0','X1','X5','X10','XW','XJ','XA','XL','U10'))
ARMS=tuple(k for pair in PAIRS for k in pair)
DEPTH=40
U=lcm(*range(1,41))
VIEWS=('known','strict','automatic','passed')
CODES={'known':'as','strict':'as','automatic':'a','passed':'asnu'}
EXTRA='interaction'
assert len(ARMS)==len(set(ARMS))==26 and U==met.UNIT and met.SEED==20261229 and met.REPS==10000

def match(row,pool):
    y=row['known'];n=len(y)
    assert 0<=n<=40 and len(row['strict'])==n and set(y+row['strict'])<=set('asfnmux')
    g=[tuple(t)for t in pool['groups']];f=pool['family']
    assert len(g)==len(f)==n
    assert all(type(v)is int and v==f.index(v) for v in f)
    assert all(len(t)==2 and set(t)<=set((0,1))for t in g)
    assert all(sorted(row['orders'][k])==list(range(n))for k in ARMS)
    assert all(row['orders'][k]==v for k,v in pool['orders'].items())
    return f,g

def rotate(order,f,g,rev):
    if rev:
        out=[]
        for tier in sorted(set(g)):
            remaining=[j for j in order if g[j]==tier]
            while remaining:
                seen=set();later=[]
                for i in remaining:
                    if f[i]in seen:later.append(i)
                    else:out.append(i);seen.add(f[i])
                remaining=later
        return out
    seen=Counter();keys=[]
    for i in order:
        tag=g[i],f[i]
        keys.append((g[i],seen[tag]))
        seen[tag]+=1
    return [order[j]for j in sorted(range(len(order)),key=keys.__getitem__)]

def targets(row,tag,rev):
    if rev:
        word,c=met.first(row,tag)
        return frozenset(i for i in range(len(word))if word[i]in c),word
    word=row['strict' if tag=='strict' else 'known']
    return frozenset(i for i,y in enumerate(word)if y in CODES[tag]),word

def population(y,good,f,g,rev):
    if rev:
        d=defaultdict(list)
        for i in range(len(f)-1,-1,-1):d[f[i]].append(i)
        gt=[q for q in d.values()if not good.isdisjoint(q)]
        sizes=[sum(j in good for j in q)for q in gt]
        neg=[set(y[j] for j in q if j not in good)for q in gt]
        across=sum(any(g[i]!=g[q[0]]for i in q)for q in gt)
        n=len(d)
    else:
        labels={f[j]for j in good};n=len(set(f))
        sizes=[];neg=[];across=0
        for k in sorted(labels):
            ids={j for j,w in enumerate(f) if w==k}
            sizes.append(len(ids&good))
            neg.append({y[j] for j in ids-good})
            across+=int(len({g[i]for i in ids})>=2)
    t=len(sizes);m=len(good)
    assert sum(sizes)==m and int(bool(t))==int(bool(m)) and t<=m
    # Count non-target companions only. In the "passed" view n and u are targets.
    return dict(assigned=1,nonempty=int(bool(f)),items=len(f),families=n,eligible=int(m>0),
            positives=m,positive_families=t,multi_items=int(m>1),multi_families=int(t>1),
            repeated_only=int(m>1 and t==1),families_repeated=sum(w>1 for w in sizes),
            mixed_failures=sum('f'in a for a in neg),mixed_overfit=sum('n'in a for a in neg),
            mixed_undecided=sum('u'in a for a in neg),across_tiers=across)

def numbers(order,y,good,f,rev):
    """Trace is one-based hit position, identity for on-server comparisons,
    failures strictly before the hit, and cumulative retained item/group counts."""
    if rev:
        loc=[0]*len(order)
        for i,v in enumerate(order,1):loc[v]=i
        w=min(good,key=loc.__getitem__,default=None)
        hit=loc[w]if w is not None else 41
        failures=sum(loc[i]<hit and c=='f' for i,c in enumerate(y))if good else 0
        def curve(ids,unique):
            best={}
            for i in ids:
                k=f[i]if unique else i
                best[k]=min(best.get(k,41),loc[i])
            counts=Counter(best.values())
            return list(accumulate(counts[i]for i in range(1,41)))
        return hit,w,failures,curve(good,False),curve(good,True),curve(range(len(f)),True)
    items=[];types=[];groups=[];p=0;a=set();b=set();hit=41;w=None;fail=0
    for j in range(1,41):
        if j<=len(order):
            k=order[j-1];b.add(f[k])
            if k in good:
                p+=1;a.add(f[k])
                if w is None:w=k;hit=j
            if w is None and y[k]=='f':fail+=1
        items.append(p);types.append(len(a));groups.append(len(b))
    return hit,w,fail if good else 0,items,types,groups

def mechanism(order,f,g,base,new,rev):
    r,i,bf=base[:3];s,j,nf=new[:3]
    assert 1<=r<=40 and 1<=s<=40 and i is not None and j is not None
    if rev:
        earlier=next(k for k in order if (g[k],f[k])==(g[i],f[i]))!=i
    else:
        earlier=any(f[k]==f[i]and g[k]==g[i]for k in order[:r-1])
    assert earlier or s<=r
    change='earlier' if s<r else 'later' if s>r else 'tie'
    key=change+('_same' if i==j else '_other')
    return dict(**{a+'_'+b:int(key==a+'_'+b) for a in ('earlier','tie','later')for b in ('same','other')},
            earlier_member=int(earlier),delayed_after_other=int(earlier and s>r),
            gained10=int(s<=10<r),lost10=int(r<=10<s),failures_plain=bf,failures_rotated=nf,
            before_plain=r-1,before_rotated=s-1)

def sumrows(block):
    total=Counter()
    for q in block:total.update(q)
    return dict(total)

def panel(rows,pools,tag,reference,rev,stop):
    assert len(rows)==len(pools)==reference['allocated']>0
    pop=[];paths={a:[]for a in ARMS}
    events={a:[]for a,b in PAIRS}
    for ix,(row,pool)in enumerate(zip(rows,pools,strict=True)):
        if ix%64==0:stop()
        f,g=match(row,pool)
        good,word=targets(row,tag,rev)
        pop.append(population(word,good,f,g,rev))
        for a,b in PAIRS:
            initial=row['orders'][b];end=row['orders'][a]
            assert list(map(g.__getitem__,initial))==sorted(g)
            assert end==rotate(initial,f,g,rev) and end[:1]==initial[:1]
            for arm in (a,b):paths[arm].append(numbers(row['orders'][arm],word,good,f,rev))
            if good:
                events[a].append(mechanism(initial,f,g,paths[b][-1],paths[a][-1],rev))
    p=sumrows(pop)
    assert p['multi_items']==p['multi_families']+p['repeated_only']
    assert p['eligible']<=p['positive_families']<=p['positives']<=p['items']
    assert p['positive_families']<=p['families']<=p['items']
    chosen=[sum(min(len(t['known']),j)for t in rows)for j in (1,3,5,10)]
    assert chosen==[reference['cost'][j-1]for j in (1,3,5,10)]
    group={'counts':p,'methods':{},'moves':{},'cost':chosen}
    tracks={}
    curve={}
    for a,tr in paths.items():
        old=reference['metrics'][tag][a]
        ranks=[v[0]for v in tr if v[0]<=40]
        first=[U//i for i in ranks];ten=[int(v[0]<=10) for v in tr]
        assert len(ranks)==p['eligible']==old['n'] and sum(first)==old['sum_rr_units']
        assert sum(r-1 for r in ranks)==(old['before']or 0)
        assert sum(ten)==old['hits'][3]
        vectors=[[sum(z)for z in zip(*(q[j]for q in tr),strict=True)]for j in [3,4,5]]
        items,types,groups=vectors
        covered=[sum(r<=j for r in ranks)for j in range(1,41)]
        assert covered==old['curve'] and items[9]==old['selected10']
        assert items[-1]==p['positives']and types[-1]==p['positive_families']and groups[-1]==p['families']
        assert all(0<=h<=t<=min(i,z)<=max(i,z)<=c for h,t,i,z,c in zip(covered,types,items,groups,reference['cost'],strict=True))
        assert all(all(a<=b for a,b in zip(v,v[1:]))for v in vectors)
        curve[a]=dict(hit=covered,positive_items=items,positive_groups=types,visited_groups=groups)
        group['methods'][a]=[[v[j-1]for v in [covered,*vectors]]for j in (1,3,5,10)]
        tracks[a]=first,ten
    for a,b in PAIRS:
        columns='earlier_same earlier_other tie_same tie_other later_same later_other earlier_member delayed_after_other gained10 lost10 failures_plain failures_rotated before_plain before_rotated'.split()
        ev=sumrows(events[a]) if events[a] else dict.fromkeys(columns,0)
        assert set(ev)==set(columns)
        if p['eligible']:
            assert sum(ev[k+'_'+t]for k in ('earlier','later','tie')for t in ('same','other'))==p['eligible']
            assert ev['delayed_after_other']==ev['later_same']+ev['later_other']
            assert ev['gained10']-ev['lost10']==sum(tracks[a][1])-sum(tracks[b][1])
            assert ev['before_plain']==reference['metrics'][tag][b]['before']
            assert ev['before_rotated']==reference['metrics'][tag][a]['before']
        group['moves'][a]=ev
    return group,curve,tracks

def test_family(rows,tracks,events,rev,stop):
    result={}
    sign=check.contrast if rev else met.delta
    proj=check.projects if rev else met.project_diff
    for n,(metric,unit)in enumerate((('mrr',U),('top10',1))):
        projects=[row['project']for row in rows if n or any(g in 'as'for g in row['known'])]
        for a,b in (*PAIRS,('interaction','')):
            stop()
            if a==EXTRA:
                t=lambda k:tracks[k][n]
                u,v,w,z=[t(k)for k in ('X10D','X10','X1D','X1')]
                if rev:
                    left=list(map(int.__sub__,u,w));right=list(map(int.__sub__,v,z))
                else:
                    left=[i-j for i,j in zip(u,v,strict=True)]
                    right=[i-j for i,j in zip(w,z,strict=True)]
                key=a+'__'+metric
            else:
                left,right=tracks[a][n],tracks[b][n]
                key='__'.join((a,b,metric))
            assert len(left)==len(right)==len(projects)>0
            q=result[key]=sign(left,right,unit)
            q['projects']=proj(left,right,projects,unit)
            if a!=EXTRA:
                m=events[a]
                if metric=='mrr':
                    assert q['wtl']==[m[t+'_same']+m[t+'_other']for t in ('earlier','tie','later')]
                else:
                    assert q['wtl'][::2]==[m['gained10'],m['lost10']]
            else:
                parts=[Fraction(*result[x+'__'+x[:-1]+'__'+metric]['delta'])for x in ('X10D','X1D')]
                assert Fraction(*q['delta'])==parts[0]-parts[1]
    assert len(result)==28
    return result

def evaluate(grouped,original,saved,extra,prior,order_names,rev,stop):
    stats={};curves={};tests={};pv={}
    for d in NAMES:
        all_rows=grouped['FULL'][d]
        link={id(q['orders']):i for i,q in enumerate(all_rows)}
        assert len(link)==len(original[d])==len(all_rows)
        for scope in SCOPES:
            stop()
            rows=grouped[scope][d]
            which=[link[id(x['orders'])]for x in rows]
            assert which==sorted(set(which)) and all(all_rows[i]==x for i,x in zip(which,rows,strict=True))
            pools=[original[d][i]for i in which]
            base=saved[scope]['panels'][d]
            # Recalculate the 35 methods using two existing independent measurements.
            reference,trace=(check.independent if rev else met.profile)(rows,order_names)
            assert all(base[k]==v for k,v in reference.items())
            content=stats.setdefault(scope,{}).setdefault(d,{})
            for t in VIEWS:
                stop()
                group,path,retrieved=panel(rows,pools,t,reference,rev,stop)
                content[t]=group
                if t!='known':continue
                for a,v in retrieved.items():assert v==trace[a]
                m=group['moves']['X10D']
                old=extra[scope][d]['X10D__X10']
                assert old['direction']==[m[k+'_same']+m[k+'_other']for k in ('earlier','tie','later')]
                assert old['top10'][::2]==[m['gained10'],m['lost10']]
                if scope=='FULL':
                    curves[d]=dict(cost=base['cost'],methods=path)
                    tests[d]=test_family(rows,retrieved,group['moves'],rev,stop)
                    for k,q in tests[d].items():
                        if k.startswith('TD__T0__'):assert q==prior['panels'][d]['comparisons'][k]
                        if k=='X10D__X10__mrr':assert q['delta']==old['mrr']
                        pv[d+'_'+k]=Fraction(*q['p'])
    assert len(pv)==84
    primary={k:v for k,v in pv.items()if k.startswith('defects4j_')}
    assert len(primary)==28
    adjustment=check.adjustment if rev else met.holm
    return dict(summary=stats,curves=curves,tests=dict(comparisons=tests,primary=adjustment(primary),
           combined=adjustment(pv),seed=20261229,draws=10000))

def synthetic():
    from itertools import permutations
    # All binary token partitions across two risk tiers and two outcomes.
    cases=0
    for n in range(5):
        for bits in product(range(2),repeat=n):
            if bits and bits[0]:continue
            f=[bits.index(v)for v in bits]
            for split in range(n+1):
                g=[(0,int(i>=split))for i in range(n)]
                for order in permutations(range(n)):
                    if [g[j]for j in order]!=sorted(g):continue
                    x=list(order);z=rotate(x,f,g,False)
                    assert z==rotate(x,f,g,True)and z[:1]==x[:1]
                    for y in product('af',repeat=n):
                        good=frozenset(i for i,t in enumerate(y)if t=='a')
                        assert population(y,good,f,g,False)==population(y,good,f,g,True)
                        a,b=[numbers(k,y,good,f,False)for k in (x,z)]
                        assert [a,b]==[numbers(k,y,good,f,True)for k in (x,z)]
                        if good:assert mechanism(x,f,g,a,b,False)==mechanism(x,f,g,a,b,True)
                        cases+=1
    f=[0,0,2,2,4,4];g=[(0,0)]*3+[(0,1)]*3
    row=dict(known='fansuu',strict='funsuu')
    for tag in VIEWS:
        assert targets(row,tag,True)==targets(row,tag,False)
        good,word=targets(row,tag,False)
        assert population(word,good,f,g,False)==population(word,good,f,g,True)
        for k in (list(range(6)),list(reversed(range(6)))):
            assert numbers(k,word,good,f,False)==numbers(k,word,good,f,True)
    assert numbers(list(range(6)),'u'*6,set(),f,False)==numbers(list(range(6)),'u'*6,set(),f,True)
    assert rotate(list(range(6)),f,g,False)==[0,2,1,3,4,5]
    return cases
