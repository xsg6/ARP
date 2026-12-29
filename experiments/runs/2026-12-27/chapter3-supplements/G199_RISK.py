"""G199. Ordinal effects of two fixed binary checks; no model or patch execution."""
from fractions import Fraction as F
from collections import Counter
if not __debug__:raise RuntimeError('requires assertions')
FAMILIES=['R','I','B','V']
CODES=['O','U','P','UP']
SETTINGS=['00','01','10','11']
LABELS='afsumxn'

def split(order,risk):
    assert sorted(order)==list(range(len(risk)))
    return dict(O=list(order),U=sorted(order,key=lambda i:risk[i][0]),
                P=sorted(order,key=lambda i:risk[i][1]),UP=sorted(order,key=lambda i:tuple(risk[i])))

def rank_pool(entry):
    flags=entry['groups']
    assert all(len(g)==2 and all(type(c)is int and c in (0,1)for c in g)for g in flags)
    perms={}
    for k in FAMILIES:
        output=split(entry['orders'][k],flags)
        assert output['UP']==entry['orders'][k+'0']
        perms[k]=output
    return perms

def tag(x):return str(x[0])+str(x[1])
def metric(pos):
    return [F(1,pos),int(pos==1),int(pos<=5),int(pos<=10),pos-1]

def pack(values):
    return [[x.numerator,x.denominator]for x in values]

def decompose(t):
    components={k:[]for k in ['delta','unchanged','parse','interaction']}
    for o,u,p,b in zip(*(t[c]for c in CODES),strict=True):
        x=F(u-o+b-p,2)
        y=F(p-o+b-u,2)
        assert x+y==b-o
        components['unchanged'].append(x)
        components['parse'].append(y)
        components['delta'].append(b-o)
        components['interaction'].append(b-u-p+o)
    return {k:pack(v)for k,v in components.items()}

def analyse(pools):
    nitems=Counter()
    cases=Counter()
    for entries,risks,y in pools:
        assert len(risks)==len(y) and set(entries)==set(FAMILIES)
        for i,c in enumerate(y):
            assert c in LABELS
            nitems[tag(risks[i])+c]+=1
        cases.update(assigned=1,nonempty=int(bool(y)),known=int(bool(set(y)&set('as'))))
    table={};parts={};support={};flows={}
    for k in FAMILIES:
        tally={c:[F(),0,0,0,0]for c in CODES}
        change={c:[0,0,0]for c in CODES}
        events=Counter()
        for rules,g,y in pools:
            if not(set(y)&set('as')):continue
            hit={};before={}
            for c in CODES:
                perm=rules[k][c]
                assert sorted(perm)==list(range(len(y)))
                r=next(j for j,i in enumerate(perm) if y[i]in 'as')
                hit[c]=perm[r];before[c]=set(perm[:r])
                new=metric(r+1)
                tally[c]=[x+z for x,z in zip(tally[c],new,strict=True)]
                diff=len(before[c])-len(before['O'])
                change[c][0 if diff<0 else 2 if diff>0 else 1]+=1
            events['switched']+=int(hit['O']!=hit['UP'])
            for name,s in [('out',before['O']-before['UP']),('in',before['UP']-before['O']),
                           ('kept',before['O']&before['UP'])]:
                for i in s:events[name+'_'+tag(g[i])+y[i]]+=1
        n=cases['known']
        assert n>0
        for v in tally.values():v[0]/=n
        assert sum(v for a,v in events.items()if a.startswith(('out_','kept_')))==tally['O'][4]
        assert sum(v for a,v in events.items()if a.startswith(('in_','kept_')))==tally['UP'][4]
        support[k]=change;parts[k]=decompose(tally)
        table[k]={c:pack(v)for c,v in tally.items()};flows[k]=dict(events)
    return dict(counts=dict(cases),strata=dict(nitems),metrics=table,effects=parts,shifts=support,transitions=flows)

def exercise():
    flags=[[1,0],[0,1],[0,0],[1,1],[0,0]]
    order=list(range(5))
    x=split(order,flags)
    assert x==dict(O=order,U=[1,2,4,0,3],P=[0,2,4,1,3],UP=[2,4,1,0,3])
    q=analyse([({k:x for k in FAMILIES},flags,'ufans')])
    assert q['metrics']['R']['O']==[[1,3],[0,1],[1,1],[1,1],[2,1]]
    z=q['effects']['R']
    assert z['delta'][0]==[2,3] and z['interaction'][0]==[1,3]
    assert z['unchanged'][0]==[1,3] and z['parse'][0]==[1,3]
    assert q['transitions']['R']=={'switched':0,'out_10u':1,'out_01f':1}
    return True
if __name__=='__main__':print(exercise())
