"""G238 - what can changing the order within and between token groups achieve?
Diagnostic bounds use outcomes. They cannot be used to rank unseen candidates.
Inputs are full permutations with risk tiers, group memberships and outcome codes.
"""
from collections import Counter,defaultdict
from fractions import Fraction
from itertools import groupby,product
from math import lcm
if not __debug__:raise RuntimeError('assertions required')
UNIT=lcm(*range(1,41))
NAMES=('TD','M','F','MF','U')
GOALS=('known','strict','automatic','passed')
COLUMNS=('rr','hit1','hit5','hit10','negative_before')
def sort_members(order,buckets,positive):
    slots=defaultdict(list)
    for j,key in enumerate(buckets):slots[key].append(j)
    result=list(order)
    for positions in slots.values():
        ids=[order[k]for k in positions]
        for k,i in zip(positions,sorted(ids,key=lambda i:i not in positive),strict=True):result[k]=i
    return result

def arrangement(order,risks,groups):
    assert len(order)==len(risks)==len(groups)<=40
    assert sorted(order)==list(range(len(order)))
    series=[];turn=[];seen=Counter()
    for i in order:
        risk=tuple(risks[i]);key=(risk,groups[i])
        series.append(key)
        turn.append((risk,seen[key]));seen[key]+=1
    assert turn==sorted(turn)
    return series,turn

def simulate(order,risks,groups,positive):
    series,turn=arrangement(order,risks,groups)
    assert set(positive)<=set(order)
    if not positive:return (0,)*5,False
    m=sort_members(order,series,positive)
    f=sort_members(order,turn,positive)
    mf=sort_members(m,turn,positive)
    u=sorted(order,key=lambda i:i not in positive)
    ranks=[]
    for arm,items in zip(NAMES,[list(order),m,f,mf,u],strict=True):
        assert sorted(items)==sorted(order)
        if arm!='U':
            keys,clock=arrangement(items,risks,groups)
            assert clock==turn
            if arm=='M':assert keys==series
            if arm in ('F','MF'):
                for k in set(keys):
                    assert [i for i,t in zip(items,keys)if t==k]==[i for i,t in zip(order if arm=='F'else m,series)if t==k]
        ranks.append(next(j+1 for j,i in enumerate(items)if i in positive))
    lost=all(i not in positive for i,x in zip(order,turn)if x[1]==0)
    return tuple(ranks),lost

def direct(order,risks,groups,positive):
    # Minimum admissible position for each success. Does not rearrange slots.
    if not positive:return (0,)*5,False
    n=len(order)
    index={k:j for j,k in enumerate(order)}
    row={i:(tuple(risks[i]),groups[i])for i in order}
    first={key:min(index[i]for i in order if row[i]==key)for key in set(row.values())}
    rr={i:sum(row[j]==row[i]for j in order[:index[i]])for i in order}
    m=min(first[row[i]]+1 for i in positive)
    f=min(1+sum(row[j][0]<row[i][0]or (row[j][0]==row[i][0]and rr[j]<rr[i])for j in order)for i in positive)
    a=min(index[i]+1 for i in positive)
    b=1+sum(row[j][0]<min(row[i][0]for i in positive)for j in order)
    assert 1<=b<=min(m,f)<=max(m,f)<=a<=n
    return (a,m,f,b,1),not any(index[i]==first[row[i]]for i in positive)

def metric(r):
    assert r>0 and not UNIT%r
    return (UNIT//r,int(r==1),int(r<=5),int(r<=10),1-r)

def shares(v,reverse):
    td,m,f,mf,u=v
    if reverse:
        # Sum marginal improvements over both permutations.
        credit=[0,0]
        for path in [(0,1),(1,0)]:
            state=0
            for effect in path:
                after=state|(1<<effect)
                credit[effect]+=v[after]-v[state]
                state=after
        values=credit+[2*(u-mf)]
    else:values=[m-td+mf-f,f-td+mf-m,2*(u-mf)]
    assert min(values)>=0 and sum(values)==2*(u-td)
    return values

def portion(num,denom):
    if not denom:return None
    x=Fraction(num,denom)
    return [x.numerator,x.denominator]

def table(records,goal,reference,reverse):
    assert goal in GOALS
    hist={k:[0]*40 for k in NAMES}
    out=Counter({k:0 for k in ['n','lost_if_one_per_group','member','family','both','tier','member_only','family_only','either','interaction_only','neither','unrestricted','multiple_targets']})
    # Number of slots before the first known target, split by evidence and relation.
    obstacles={key:{label:0 for label in 'nfuxm'}for key in ('earlier_tier','same_family','other_family')}
    count=[0]*5;credit=[[0]*3 for _ in range(5)]
    for p,risks,groups in records:
        seq=p['strict'if goal=='strict'else'known']
        good={'known':'as','strict':'as','automatic':'a','passed':'asnu'}[goal]
        order=p['orders']['TD']
        assert len(seq)==len(order) and set(seq)<=set('asnfuxm')
        pos={j for j,t in enumerate(seq)if t in good}
        ranks,lost=(direct if reverse else simulate)(order,risks,groups,pos)
        if reverse:assert (ranks,lost)==simulate(order,risks,groups,pos)
        if not pos:
            assert ranks==(0,)*5 and not lost
            continue
        out['n']+=1;out['lost_if_one_per_group']+=lost
        out['multiple_targets']+=len(pos)>1
        t,m,f,b,u=ranks
        assert t>=max(m,f)>=min(m,f)>=b>=u==1
        if goal=='known':
            ix=order[t-1]
            for j in order[:t-1]:
                if reverse:
                    k='other_family'
                    if groups[j]==groups[ix]:k='same_family'
                    if tuple(risks[j])!=tuple(risks[ix]):k='earlier_tier'
                else:k='earlier_tier'if risks[j]!=risks[ix]else'same_family'if groups[j]==groups[ix]else'other_family'
                obstacles[k][seq[j]]+=1
        out['member']+=m<t;out['family']+=f<t;out['both']+=b<t
        out['tier']+=u<b;out['unrestricted']+=u<t
        event='either' if m<t and f<t else 'member_only'if m<t else 'family_only'if f<t else 'interaction_only'if b<t else 'neither'
        out[event]+=1
        for name,r in zip(NAMES,ranks,strict=True):hist[name][r-1]+=1
        for j,values in enumerate(zip(*(metric(r)for r in ranks),strict=True)):
            count[j]+=values[-1]-values[0]
            for k,v in enumerate(shares(values,reverse)):credit[j][k]+=v
    n=out['n']
    assert out['member_only']+out['family_only']+out['either']+out['interaction_only']==out['both']==n-out['neither']
    assert out['member']==out['member_only']+out['either']and out['family']==out['family_only']+out['either']
    assert n==reference['n'] and n<=len(records)
    data={}
    for k,h in hist.items():
        assert sum(h)==n
        units=sum(UNIT//i*c for i,c in enumerate(h,1))
        before=sum(i*c for i,c in enumerate(h))
        hits=[sum(h[:j])for j in (1,3,5,10)]
        data[k]=dict(mrr=portion(units,n*UNIT),hits=hits,before=before,first_rank=h)
        if k=='TD':
            assert (reference['before']or 0)==before and reference['hits']==hits
            assert reference['curve']==[sum(h[:i])for i in range(1,41)]
            assert reference['sum_rr_units']==units
            if goal=='known':assert sum(sum(row.values())for row in obstacles.values())==before
    effect={}
    for j,name in enumerate(COLUMNS):
        denom=UNIT*n if j==0 else 1
        diff=count[j]
        assert sum(credit[j])==2*diff
        effect[name]=dict(maximum_gain=portion(diff,denom),
             parts=[portion(x,2*denom)for x in credit[j]],
             fraction=[portion(x,2*diff)for x in credit[j]])
    return dict(allocated=len(records),counts=dict(out),methods=data,attribution=effect,
                before_by_state=obstacles if goal=='known'else None)

def test():
    assert simulate([],[],[],set())==direct([],[],[],set())==((0,0,0,0,0),False)
    risk=[[0,0]]*3+[[0,1]]*2;fam=[0,1,0,3,3]
    assert simulate(range(5),risk,fam,{2})==((3,1,3,1,1),True)
    assert direct(range(5),risk,fam,{4})==((5,4,5,4,1),True)
    assert simulate(range(5),risk,fam,{2,3})==((3,1,3,1,1),False)
    assert simulate([0,1,2,3],[[0,0]]*4,[0,1,0,1],{3})==((4,2,3,1,1),True)
    total=0
    for n in range(1,6):
        for split in range(n+1):
            raw=list(reversed(range(n)))
            risk=[(int(i>=split),0)for i in range(n)]
            for fam in product(range(2),repeat=n):
                pos=Counter()
                def key(i):
                    k=risk[i],fam[i];pos[k]+=1
                    return risk[i],pos[k]
                order=sorted(raw,key=key)
                for bits in range(1<<n):
                    target={i for i in range(n)if bits>>i&1}
                    a=simulate(order,risk,fam,target)
                    assert a==direct(order,risk,fam,target)
                    total+=1
                    if not bits:continue
                    for w in zip(*(metric(k)for k in a[0])):
                        assert shares(w,False)==shares(w,True)
    data=[(dict(known='unfxma',strict='unfxma',orders={'TD':list(range(6))}),[[0,0]]*6,[0,1,2,3,4,5])]
    ref=dict(n=1,hits=[0,0,0,1],before=5,curve=[0]*5+[1]*35,sum_rr_units=UNIT//6)
    a=table(data,'known',ref,False)
    assert a==table(data,'known',ref,True)
    assert a['before_by_state']['other_family']==dict.fromkeys('nfuxm',1)
    assert a['counts']['family']==1 and a['counts']['member']==0
    return total
if __name__=='__main__':print(test())
