"""G255. Group quality and first-only deletion under frozen rankings.
Every unit of evaluation has one complete reference pool.
Inputs, group IDs and per-defect values are never part of the export.
"""
from collections import Counter,defaultdict
from itertools import combinations,product
from math import comb,lcm
from fractions import Fraction as F
import G211_METRICS as original
if not __debug__:raise RuntimeError('assertions required')

DSETS=original.BENCH
VIEWS=('known','strict')
KEYS=('L','X','Z')
ARMS={'T0':'TD','X1':'X1D','X10':'X10D','Z1':'Z1D','Z10':'Z10D'}
LIMITS=(1,3,5,10,40)
GUARDS=('clear','pure')
ALLBINS=tuple('m'+''.join(s)for s in product('01',repeat=3))
COLS=('pairs','mapped','both','failed','overfit','uncertain','neither')
U=lcm(*range(1,41))
assert U==original.UNIT
def blank():return Counter({k:0 for k in COLS})

def mapping(pool,coords,old,new,rev):
    """Build the three candidate keys without consulting outcomes."""
    labels=pool['family'];n=len(labels)
    assert n==len(coords)==len(pool['groups']) and n<=40
    tiers=tuple(tuple(t)for t in pool['groups'])
    assert all(type(i)is int and i==labels.index(i)for i in labels)
    assert all(len(v)==2 and set(v)<={0,1}for v in tiers)
    usable=all(v is not None for v in coords)
    assert usable or all(v is None for v in coords)
    raw=[list(labels)]
    for j,index in enumerate((old,new)):
        if not usable:
            raw.append(list(range(n)));continue
        values=[index[t[j]][1][0]for t in coords]
        assert all(type(k)is str and len(k)==64 for k in values)
        if not rev:raw.append([values.index(v)for v in values])
        else:
            first={}
            raw.append([first.setdefault(v,i)for i,v in enumerate(values)])
    return {k:tuple(v)for k,v in zip(KEYS,raw,strict=True)},tiers,usable

def tally(y,ids,rev):
    """Return group denominators and two nested sets of eligible target items."""
    pos={i for i,x in enumerate(y)if x in 'as'}
    g=Counter()
    keep={s:set()for s in GUARDS}
    if rev:
        sets=[{i for i,v in enumerate(ids)if v==label}for label in sorted(set(ids))]
    else:
        blocks=defaultdict(set)
        for i,v in enumerate(ids):blocks[v].add(i)
        sets=list(blocks.values())
    g.update(assigned=1,nonempty=int(bool(ids)),items=len(ids),families=len(sets),
             eligible=int(bool(pos)),positives=len(pos),multi_items=int(len(pos)>1))
    g.update({k:0 for k in ['positive_families','families_repeated','mixed_failures','mixed_overfit',
                     'mixed_undecided','mixed_other','negative_present','clear_groups','pure_groups']})
    for block in sets:
        valid=pos&block
        if not valid:continue
        if rev:
            bad=any(y[i]in 'nf'for i in block)
            pure=valid==block
            v=[any(y[i]in chars for i in block)for chars in ('f','n','u','mx')]
        else:
            others={y[j]for j in block-valid}
            bad=bool(others&set('nf'));pure=not others
            v=['f'in others,'n'in others,'u'in others,bool(others&set('xm'))]
        g.update(positive_families=1,families_repeated=int(len(valid)>1),negative_present=int(bad),
                 mixed_failures=int(v[0]),mixed_overfit=int(v[1]),mixed_undecided=int(v[2]),mixed_other=int(v[3]))
        if not bad:
            g['clear_groups']+=1;keep['clear'].update(valid)
        if pure:
            g['pure_groups']+=1;keep['pure'].update(valid)
    assert keep['pure']<=keep['clear']<=pos
    g.update(multi_families=int(g['positive_families']>1),repeated_only=int(len(pos)>1 and g['positive_families']==1))
    assert g['clear_groups']+g['negative_present']==g['positive_families']
    for k in GUARDS:
        g[k+'_items']=len(keep[k]);g[k+'_defects']=int(bool(keep[k]))
    return g,keep

def pairtab(y,key,mapped,rev):
    n=len(y)
    out={k:blank()for k in ALLBINS}
    if not rev:
        for i,j in combinations(range(n),2):
            t='m'+''.join('1'if key[k][i]==key[k][j]else'0'for k in KEYS)
            a,b=y[i],y[j]
            if b in 'as':a,b=b,a
            tag='neither'if a not in 'as'else 'both'if b in 'as'else 'failed'if b=='f'else 'overfit'if b=='n'else'uncertain'
            out[t].update(pairs=1,mapped=int(mapped));out[t][tag]+=1
    else:
        # For each subset of equalities count all matching pairs. Invert
        # by set inclusion to obtain the eight disjoint equality patterns.
        for mask in range(7,-1,-1):
            code=format(mask,'03b')
            d=defaultdict(Counter)
            for i,v in enumerate(y):
                z=tuple(key[k][i]for j,k in enumerate(KEYS)if code[j]=='1')
                d[z][v]+=1
            node=out['m'+code]
            for q in d.values():
                p=q['a']+q['s'];m=sum(q.values())-p;total=comb(p+m,2)
                node.update(pairs=total,mapped=total*int(mapped),both=comb(p,2),neither=comb(m,2),
                         failed=p*q['f'],overfit=p*q['n'],uncertain=p*(m-q['f']-q['n']))
            for other in range(mask+1,8):
                if (other&mask)==mask:node.subtract(out['m'+format(other,'03b')])
    assert sum(v['pairs']for v in out.values())==comb(n,2)
    for t in out.values():
        assert min(t.values())>=0 and sum(t[k]for k in COLS[2:])==t['pairs'] and t['mapped']==t['pairs']*int(mapped)
    return out

def orderings(order,ids,tiers,rev):
    assert sorted(order)==list(range(len(ids)))and len(ids)==len(tiers)
    assert [tiers[i]for i in order]==sorted(tiers)
    if rev:
        soft=[];hard=[]
        for tier in sorted(set(tiers)):
            rest=[i for i in order if tiers[i]==tier]
            start=True
            while rest:
                seen=set();later=[]
                for i in rest:
                    if ids[i]in seen:later.append(i);continue
                    seen.add(ids[i]);soft.append(i)
                    if start:hard.append(i)
                start=False;rest=later
    else:
        occur=Counter();rank={}
        for i in order:
            z=(tiers[i],ids[i]);rank[i]=occur[z];occur[z]+=1
        soft=sorted(order,key=lambda i:(tiers[i],rank[i]))
        hard=[i for i in order if not rank[i]]
    assert sorted(soft)==sorted(order)and len(hard)==len(set(zip(tiers,ids)))
    assert [i for i in soft if i in set(hard)]==hard
    assert hard[:1]==soft[:1]==list(order[:1])
    return tuple(soft),tuple(hard)

def arrange(row,keys,tiers,rev):
    table={}
    for tag,rotated in ARMS.items():
        order=tuple(row[tag]);table[tag]=order
        for key in KEYS:
            soft,hard=orderings(order,keys[key],tiers,rev)
            if key=='L':assert soft==tuple(row[rotated])
            table[tag+'_round_'+key]=soft
            table[tag+'_first_'+key]=hard
    assert len(table)==35
    return table


def calculate(order,pos,rev):
    if rev:
        inv={i:k+1 for k,i in enumerate(order)}
        p=[inv[i]for i in pos if i in inv]
        first=min(p,default=41)
        items=[sum(r<=k for r in p)for k in LIMITS]
        rank=[int(first<=k)for k in LIMITS]
    else:
        flags=[i in pos for i in order]
        first=flags.index(True)+1 if any(flags)else 41
        items=[sum(flags[:k])for k in LIMITS]
        rank=[int(n>0)for n in items]
    assert all(0<=r<=b<=min(k,len(order))for r,b,k in zip(rank,items,LIMITS))
    if rev:
        curve=[max((U//j for j in p if j<=k),default=0)for k in LIMITS]
    else:curve=[U//first if first<=k else 0 for k in LIMITS]
    return dict(positions=[min(k,len(order))for k in LIMITS],hits=rank,retained=items,truncated=curve,
                reciprocal=U//first if first<=40 else 0,found=rank[-1])

def make(progress,k,entry,baseline):
    if k not in progress:
        progress[k]=dict(positions=[0]*5,hits=[0]*5,retained=[0]*5,truncated=[0]*5,reciprocal=0,
                         gain10=0,loss10=0,lost_all=0)
    dest=progress[k]
    for s in ('positions','hits','retained','truncated'):
        dest[s]=[a+b for a,b in zip(dest[s],entry[s],strict=True)]
    dest['reciprocal']+=entry['reciprocal']
    movement=entry['hits'][3]-baseline['hits'][3]
    dest['gain10']+=int(movement>0)
    dest['loss10']+=int(movement<0)
    dest['lost_all']+=baseline['found']-entry['found']
    assert baseline['found']>=entry['found']

def finalize(scores,eligible,all_groups):
    assert 0<=eligible<=all_groups
    for key,t in scores.items():
        assert t['hits'][4]+t['lost_all']==eligible
        if '_first_'not in key:assert not t['lost_all']
        assert 0<=t['reciprocal']<=U*eligible
        t['eligible']=eligible
        t['mrr']=float(F(t['reciprocal'],U*eligible))if eligible else None
        t['initial_mrr']=float(F(t['reciprocal'],U*all_groups))if all_groups else None
        raw=t.pop('truncated')
        assert raw==sorted(raw)and raw[-1]==t['reciprocal']and raw[0]==t['hits'][0]*U
        for count,r,k in zip(t['hits'],raw,LIMITS,strict=True):
            assert count*(U//k)<=r<=count*U
        t['mrr_at']=[float(F(z,U*eligible))if eligible else None for z in raw]
        t['initial_mrr_at']=[float(F(z,U*all_groups))if all_groups else None for z in raw]
        assert t['mrr_at'][-1]==t['mrr'] and t['initial_mrr_at'][-1]==t['initial_mrr']
        del t['reciprocal']

def analyze(rows,pools,coords,old,new,target,ref,rev,stop):
    records={k:Counter()for k in KEYS}
    cells={code:blank()for code in ALLBINS}
    scores={};sensitive={s:{}for s in GUARDS}
    for i,(row,pool,ids)in enumerate(zip(rows,pools,coords,strict=True)):
        if i%64==0:stop()
        keys,tiers,mapped=mapping(pool,ids,old,new,rev)
        sequences=arrange(row['orders'],keys,tiers,rev)
        if rev:
            assert (keys,tiers,mapped)==mapping(pool,ids,old,new,False)
            assert sequences==arrange(row['orders'],keys,tiers,False)
        y=row[target]
        assert set(y)<=set('asfnuxm')and len(y)==len(tiers)
        positive={j for j,v in enumerate(y)if v in 'as'}
        guarded={}
        for key,values in keys.items():
            g,keep=tally(y,values,rev)
            if rev:assert (g,keep)==tally(y,values,False)
            records[key].update(g)
            if key=='L':guarded=keep
        z=pairtab(y,keys,mapped,rev)
        if rev:assert z==pairtab(y,keys,mapped,False)
        for k,v in z.items():cells[k].update(v)
        for name,permitted in [('main',positive)]+list(guarded.items()):
            main=name=='main'
            dest=scores if main else sensitive[name]
            here={}
            for k,order in sequences.items():
                if not main and '_'in k and not k.endswith('_round_L'):continue
                here[k]=calculate(order,permitted,rev)
                if rev:assert here[k]==calculate(order,permitted,False)
            for k,item in here.items():make(dest,k,item,here[k.split('_')[0]])
    n=records['L']['eligible']
    assert n==sum(any(y in 'as'for y in r[target])for r in rows)
    if ref:
        source=ref['metrics'][target]
        for a,b in ARMS.items():
            for key,tag in [(a,a),(a+'_round_L',b)]:
                gold=source[tag];v=scores[key]
                assert gold['n']==n and v['reciprocal']==gold['sum_rr_units']
                assert v['hits']==gold['hits']+[n] and v['retained'][3]==gold['selected10']
                assert v['positions']==[ref['cost'][k-1]for k in LIMITS]
                sizes=[v-u for v,u in zip(gold['curve'],[0]+gold['curve'][:-1],strict=True)]
                assert v['truncated']==[sum(cnt*(U//j)for j,cnt in enumerate(sizes[:k],1))for k in LIMITS]
    for k,v in scores.items():
        a=k.split('_')[0]
        assert v['hits'][0]==scores[a]['hits'][0]
        assert v['hits'][3]-scores[a]['hits'][3]==v['gain10']-v['loss10']
    finalize(scores,n,n)
    for g in GUARDS:finalize(sensitive[g],records['L'][g+'_defects'],n)
    assert len(scores)==35 and all(len(v)==10 for v in sensitive.values())
    return dict(groups={k:dict(t)for k,t in records.items()},pairs={k:dict(z)for k,z in cells.items()},
                scores=scores,guards=sensitive)

def verify(result,label,reference,history,geometry):
    a=result['groups'];m=result['pairs'];o=result['scores'];g=a['L']
    original_stats=history[label]['counts']
    for key in g:
        if key in original_stats:assert g[key]==original_stats[key]
    assert g['items']==geometry['candidates']and g['assigned']==geometry['assigned']
    for k in KEYS:
        v=a[k]
        assert v['items']==g['items']and v['positives']==g['positives']and v['eligible']==g['eligible']
        assert v['clear_groups']+v['negative_present']==v['positive_families']
    assert sum(t['mapped']for t in m.values())==geometry['joined_pairs']
    for j,s in [(2,'old'),(3,'new')]:
        assert sum(t['mapped']for k,t in m.items()if k[j]=='1')==geometry['joined_'+s]
    for x,y,s in [('1','0','separated'),('0','1','collapsed'),('1','1','both')]:
        assert sum(t['mapped']for k,t in m.items()if k[2:]==x+y)==geometry['joined_'+s]
    if label=='known':
        p=reference['concordance']['TD']
        assert sum(t['failed']+t['overfit']for t in m.values())==p['all']['pairs']
        assert sum(t['overfit']for t in m.values())==p['pass_only']['pairs']
    for name,tag in [('T0','T0'),('T0_round_L','TD')]:
        expected=history[label]['methods'][tag]
        assert o[name]['hits'][:4]==[p[0]for p in expected]
        assert o[name]['retained'][:4]==[p[1]for p in expected]
    for k in KEYS:
        assert all(o[arm+'_first_'+k]['positions'][-1]>=a[k]['families']for arm in ARMS)

def evaluate(data,pools,archive,old,new,geometry,history,ref,rev,stop):
    assert all(set(v)==set(DSETS)for v in (data,pools,archive,geometry,history,ref))
    report={}
    for d in DSETS:
        report[d]={}
        for target in VIEWS:
            stop()
            panel=analyze(data[d],pools[d],archive[d],old,new,target,ref[d],rev,stop)
            verify(panel,target,ref[d],history[d],geometry[d])
            report[d][target]=panel
    assert sum(v['known']['groups']['L']['items'] for v in report.values())==24909
    assert report['defects4j']['known']['scores']['T0_first_L']['lost_all']==6
    return report


def trial():
    strings=orders=0
    for n in range(5):
        order=tuple(range(n))
        for bits in product((0,1),repeat=n):
            ids=tuple(bits.index(t)for t in bits)
            for cut in range(n+1):
                tiers=((0,0),)*cut+((0,1),)*(n-cut)
                z=orderings(order,ids,tiers,False)
                assert z==orderings(order,ids,tiers,True)
                for f in z:
                    for mask in product((False,True),repeat=n):
                        target={j for j,b in enumerate(mask)if b}
                        assert calculate(f,target,False)==calculate(f,target,True)
                orders+=1
        keys=dict(L=tuple(j%2 for j in order),X=tuple(0 for j in order),Z=tuple(j//2 for j in order))
        for y in map(''.join,product('asfnuxm',repeat=n)):
            strings+=1
            for k,v in keys.items():assert tally(y,v,True)==tally(y,v,False)
            assert pairtab(y,keys,True,True)==pairtab(y,keys,True,False)
    samples=['','m','fu','fsua','fs','ns','aaas','nunx','asnu','famsxn','an','uaf','axm','fsa','au','nfsa']
    rows=[];pools=[];coordinates=[]
    prev={j:[None,[str(j)*64,''],None,None]for j in range(4)}
    newer={j:[None,[str(j)*64,''],None]for j in range(8)}
    for i,y in enumerate(samples):
        n=len(y);ids=[j//2*2 for j in range(n)]
        tier=[(0,int(bool(i%2 and j>=3)))for j in range(n)]
        coords=[(j//3,j)for j in range(n)]if i%4 else [None]*n
        pools.append(dict(family=ids,groups=tier))
        coordinates.append(coords);tab={}
        for j,(a,b)in enumerate(ARMS.items()):
            order=sorted(range(n),key=lambda h:(tier[h],h if j%2==0 else -h))
            tab[a]=order;tab[b]=list(orderings(order,ids,tier,False)[0])
        rows.append(dict(known=y,strict=y.replace('s','u'),orders=tab))
    basic=original.profile(rows,tuple(rows[0]['orders']))[0]
    for label in VIEWS:
        def run(reverse):return analyze(rows,pools,coordinates,prev,newer,label,basic,reverse,lambda:None)
        ans=run(False)
        assert run(True)==ans
        assert ans['groups']['L']['clear_defects']>=ans['groups']['L']['pure_defects']
        if label=='known':
            assert ans['scores']['T0_first_L']['lost_all']>0
            assert ans['groups']['L']['mixed_failures']and ans['groups']['L']['mixed_overfit']
            assert ans['groups']['L']['mixed_undecided']and ans['groups']['L']['mixed_other']
            assert ans['groups']['L']['clear_defects']>ans['groups']['L']['pure_defects']
    assert strings==2801 and orders==129
    return dict(strings=strings,orders=orders,example=len(rows),panels=6,sequences=35,conservative=20)
