"""Evaluate frozen project-rotation caps without using assessment performance to set k."""
from collections import Counter
import G236_CAPS as freeze
from G235_SPLIT import METHODS,ROLES
if not __debug__:raise RuntimeError('assertions required')
VIEWS=('known','strict','automatic','passed')
CONTROLS=('B','B0','TD','AD','X0D','Z1D','X10D')
ANCHORS=('B','B0','I0','TD','T0','Q','QD','AD')
FOCUS='Z10D'

def positive(p,tag,rev):
    if rev:
        if tag=='strict':return {i for i,y in enumerate(p['strict'])if y in ('s','a')}
        take=['a'];take+=['s']if tag!='automatic'else[]
        if tag=='passed':take+=['n','u']
        return {i for i,y in enumerate(p['known'])if y in take}
    s=p['strict'if tag=='strict'else 'known']
    letters=dict(known='as',strict='as',automatic='a',passed='asnu')[tag]
    return {j for j,c in enumerate(s)if c in letters}

def evaluate(rows,method,cap,rev):
    assert 1<=cap<=40
    summary=Counter();observations=[]
    for row in rows:
        seq=row['orders'][method];n=len(row['known'])
        assert n==len(row['strict'])and n<=40 and sorted(seq)==list(range(n))
        take=min(cap,n)
        summary.update(assigned=1,nonempty=int(n>0),pool=n,calls=take,skipped=n-take)
        for key in VIEWS:
            eligible=positive(row,key,rev)
            if rev:
                loc={v:j for j,v in enumerate(seq,1)}
                selected=sum(loc[x]<=cap for x in eligible)
            else:selected=len(eligible&set(seq[:cap]))
            assert 0<=selected<=min(len(eligible),take)
            summary.update({key+'_'+k:v for k,v in dict(positive=int(bool(eligible)),correct=len(eligible),
                hit=int(selected>0),kept=selected).items()})
            if key=='known':observations.append((take,int(selected>0),selected))
    assert len(observations)==len(rows)and summary['calls']+summary['skipped']==summary['pool']
    return dict(summary),observations

def reached(q,kind,pct):
    a,b=('known_hit','known_positive')if kind=='hit'else('known_kept','known_correct')
    return bool(q[b])and q[a]*100>=pct*q[b]

def delta(u,v,rev):
    counts=Counter()
    for a,b in zip(u,v,strict=True):
        for k,x,y in zip(('calls','hit','kept'),a,b,strict=True):
            counts.update({k:x-y,k+'_up':int(x>y),k+'_down':int(x<y),k+'_same':int(x==y)})
    if rev:
        for j,name in enumerate(('calls','hit','kept')):
            assert counts[name]==sum(line[j]for line in u)-sum(line[j]for line in v)
            assert len(u)==sum(counts[name+'_'+t]for t in ('up','down','same'))
    return dict(counts)

def curves(rows,rev,stop):
    lines={}
    for method in METHODS:
        stop()
        out=lines[method]=dict(calls=[],hit=[],kept=[])
        if not rev:
            for cap in range(1,41):
                a=b=c=0
                for p in rows:
                    x=p['orders'][method][:cap]
                    n=sum(p['known'][k]in 'as'for k in x)
                    a+=len(x);b+=n>0;c+=n
                out['calls'].append(a);out['hit'].append(b);out['kept'].append(c)
        else:
            first=Counter();items=Counter();available=Counter()
            for row in rows:
                seq=row['orders'][method]
                where=[seq.index(i)+1 for i,v in enumerate(row['known'])if v=='s'or v=='a']
                items.update(where)
                if where:first[min(where)]+=1
                available.update(range(1,len(seq)+1))
            for field,source in [('calls',available),('hit',first),('kept',items)]:
                out[field]=[sum(source[j]for j in range(1,i+1))for i in range(1,41)]
        assert all(y==sorted(y)and len(y)==40 for y in out.values())
    return lines

def derive(groups,levels,rev,stop):
    assert set(groups)==set(levels)==set(ROLES)
    tables={};changes={};grid={}
    for name in ROLES:
        stop()
        grid[name]=curves(groups[name],rev,stop)
    both=[row for g in ROLES for row in groups[g]]
    grid['ALL']=curves(both,rev,stop)
    for rule,condition,pct in freeze.CELLS:
        stop()
        table=tables[rule]={};pair=changes[rule]={}
        traces={}
        for key in METHODS:
            k_by_role=[];n_ok=0;total=Counter();trace=traces[key]=[]
            for name in ROLES:
                k=levels[name]['levels'][key][rule]['k']
                obs,samples=evaluate(groups[name],key,k,rev)
                prefix=grid[name][key]
                assert [prefix[x][k-1]for x in ('calls','hit','kept')]==[obs[t]for t in ('calls','known_hit','known_kept')]
                trace.extend(samples);total.update(obs);k_by_role.append(k)
                hit=reached(obs,condition,pct)
                n_ok+=hit;table.setdefault(name,{})[key]=dict(obs,k=k,met=hit)
            combined=table.setdefault('ALL',{})
            combined[key]=dict(total,caps=k_by_role,met=reached(total,condition,pct),success=n_ok)
            assert total['assigned']==len(both)and len(trace)==len(both)
            assert sum(t[1]for t in trace)==total['known_hit']
        base=table['ALL'][FOCUS]
        for method in CONTROLS:
            x=delta(traces[FOCUS],traces[method],rev)
            ref=table['ALL'][method]
            for k in ('calls','hit','kept'):
                field=k if k=='calls'else 'known_'+k
                assert x[k]==base[field]-ref[field]
            pair[method]=dict(x,both_met=bool(base['met']and ref['met']),every=base['success']==ref['success']==3)
    assert len(tables)==len(changes)==6
    return dict(settings=tables,comparisons=changes,curves=grid)

def demo():
    def row(s,strict):
        ranks={k:list(range(len(s)))for k in METHODS}
        ranks['Z10D']=ranks['B'][::-1]
        return dict(orders=ranks,known=s,strict=strict)
    e=row('','');p=row('funsaa','funuaa')
    q=row('a','u');u=row('nnu','nnu')
    groups={'ABC':[e,p,q],'BCA':[p,u],'CAB':[q,u]}
    levels={k:freeze.select(w)[0]for k,w in groups.items()}
    assert derive(groups,levels,False,lambda:None)==derive(groups,levels,True,lambda:None)
    z,h=evaluate([e,p,q,u],'Z10D',2,False)
    assert z['known_positive']==z['known_hit']==2 and z['known_correct']==4 and z['known_kept']==3
    assert z['passed_positive']==3 and z['automatic_positive']==2 and z['strict_positive']==1
    assert z['calls']==5 and z['skipped']==5
    assert reached(z,'hit',95)and not reached(z,'kept',90)
    return True
