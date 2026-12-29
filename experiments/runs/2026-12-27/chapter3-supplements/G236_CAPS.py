"""Select per-policy validation caps from development ranks only."""
from itertools import accumulate
from collections import Counter
import G235_SPLIT as split
if not __debug__:raise RuntimeError('assertions required')
TYPES=('hit','kept')
PERCENT=(90,95,100)
CELLS=tuple((t+'_'+str(n),t,n)for t in TYPES for n in PERCENT)

def build(rows,name,rev=False):
    for p in rows:
        n=len(p['known'])
        assert 0<=n<=40 and set(p['known'])<=set('asnfuxm')
        seq=p['orders'][name]
        assert sorted(seq)==list(range(n))and all(type(q)is int for q in seq)
    if not rev:
        buckets={k:[0]*40 for k in TYPES}
        for row in rows:
            order=row['orders'][name]
            positions=[j for j,i in enumerate(order)if row['known'][i]in 'as']
            if positions:buckets['hit'][positions[0]]+=1
            for j in positions:buckets['kept'][j]+=1
        curves={k:list(accumulate(x))for k,x in buckets.items()}
    else:
        lists={k:[]for k in TYPES}
        for p in rows:
            order=p['orders'][name]
            found=[order.index(j)+1 for j,y in enumerate(p['known'])if y=='a'or y=='s']
            if found:lists['hit'].append(min(found))
            lists['kept'].extend(found)
        curves={k:[sum(1 for y in x if y<=r)for r in range(1,41)]for k,x in lists.items()}
    assert curves['hit'][-1]==sum(bool(set(v['known'])&set('as'))for v in rows)
    assert curves['kept'][-1]==sum(v['known'].count('a')+v['known'].count('s')for v in rows)
    out={}
    for cell,kind,rate in CELLS:
        line=curves[kind];n=line[-1]
        needed=(n*rate+99)//100
        if not n:cap=40
        elif rev:
            required=n-((100-rate)*n)//100
            assert needed==required
            cap=sorted(lists[kind])[required-1]
        else:cap=next(i for i,z in enumerate(line,1)if z>=needed)
        before=line[cap-2]if cap>1 else 0
        at=line[cap-1]
        assert (not n and cap==40)or(before*100<rate*n<=at*100 and before<needed<=at)
        out[cell]=dict(k=cap,n=n,needed=needed,previous=before,selected=at)
    for key in TYPES:
        seq=[out[key+'_'+str(r)]['k']for r in PERCENT]
        assert seq==sorted(seq)and all(1<=z<=40 for z in seq)
    return curves,out

def select(rows,rev=False):
    lines={};levels={}
    for name in split.METHODS:lines[name],levels[name]=build(rows,name,rev)
    assert len(levels)==28 and sum(map(len,levels.values()))==168
    return dict(observations=len(rows),nonempty=sum(bool(v['known'])for v in rows),
            count=sum(len(v['known'])for v in rows),levels=levels),lines

def demo():
    def make(s):return dict(known=s,orders={k:list(range(len(s)))for k in split.METHODS})
    few=[make('a')]*18+[make('una'),make('f'*39+'s'),make(''),make('muf')]
    v,y=select(few)
    assert (v,y)==select(few,True)
    z=v['levels']['TD']
    assert [z['hit_'+str(n)]['k']for n in PERCENT]==[1,3,40]
    for rows in ([make('fffaaffas')],[make('')],[make('uaasf'),make('f'*39+'a')],[],[make('unfx')]):
        a=select(rows);assert a==select(rows,True)
        if not any(set(x['known'])&set('as')for x in rows):
            assert all(q['k']==40 for t in a[0]['levels'].values()for q in t.values())
    k=select([make('asfua')])[0]['levels']['X10']
    assert k['hit_95']['k']==1 and k['kept_95']['k']==5
    return True
