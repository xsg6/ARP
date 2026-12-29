"""G204. Balancing first hits and patch retention at a fixed cutoff.
Use only index permutations, family membership and adjudicated grades.
All input pools, including empty pools, are retained. Python 3.10+.
"""
from fractions import Fraction as F
from math import lcm
if not __debug__:raise RuntimeError('requires assertions')
SPLITS=[f'H{i}'for i in range(11)]
BASE=['R0','I0','D0','T0','TD']
ARMS=BASE+SPLITS
RIVALS=['R0','I0','T0','TD']
UNIT=lcm(*range(1,31))
VIEWS={'known':'as','strict':'as','automatic':'a','passed':'asnu'}

def hybrid(front,back,b):
    assert sorted(front)==sorted(back)==list(range(len(front)))
    assert type(b)is int and 0<=b<=10
    head=front[:b]
    return head+[i for i in back if i not in head]

def merge(base,risk):
    assert set(base)==set(BASE)
    merged=dict(base)
    for j,name in enumerate(SPLITS):
        merged[name]=hybrid(base['TD'],base['T0'],j)
    assert merged['H0']==base['T0'] and merged['H10'][:10]==base['TD'][:10]
    for name,order in merged.items():
        assert sorted(order)==list(range(len(risk)))
        assert [risk[i]for i in order]==sorted(risk)
    return merged

def prefix(records,arm,view):
    target=VIEWS[view];field='strict'if view=='strict'else'known'
    demand=0;curve=[0]*30;rr=[0]*30;captures=[0]*30;tokens=[0]*30
    pairs=[];count=[];found=[]
    for p in records:
        truth=p[field];family=p['family'];order=p['orders'][arm]
        assert len(truth)==len(family)==len(order)<=30
        assert set(truth)<=set('asnumxf')and sorted(order)==list(range(len(truth)))
        n=sum(c in target for c in truth)
        demand+=int(n>0)
        first=0;classes=set();actual=0
        for j in range(30):
            if j<len(order) and truth[order[j]]in target:
                if not first:first=j+1
                classes.add(family[order[j]])
                actual+=1
            curve[j]+=int(first!=0)
            rr[j]+=UNIT//first if first else 0
            captures[j]+=actual
            tokens[j]+=len(classes)
            if j==9:
                count.append(actual)
                found.append(int(bool(first)))
        assert actual==n
        if first:pairs.append(UNIT//first)
    assert len(pairs)==demand==curve[-1] and sum(pairs)==rr[-1]
    assert captures[9]==sum(count) and curve[9]==sum(found)
    return dict(n=demand,hits=curve,retained=captures,families=tokens,rr=rr),(pairs,found,count)

def changes(traces):
    output={}
    for i,name in [(1,'top10'),(2,'items10')]:
        step=[]
        for a,b in zip(SPLITS[:-1],SPLITS[1:],strict=True):
            pairs=list(zip(traces[b][i],traces[a][i],strict=True))
            w=sum(x>y for x,y in pairs)
            l=sum(x<y for x,y in pairs)
            step.append([w,len(pairs)-w-l,l,sum(x-y for x,y in pairs)])
        output[name]=step
    return output

def exercise():
    w=[0,2,1,3]
    u=[0,1,2,3]
    assert hybrid(w,u,0)==u and hybrid(w,u,1)==u and hybrid(w,u,2)==w
    assert hybrid([],[],10)==[]
    test=[dict(known='auns',strict='muns',family=[0,1,2,0],orders={'H5':w}),
          dict(known='',strict='',family=[],orders={'H5':[]})]
    v,trace=prefix(test,'H5','known')
    assert v['retained'][:4]==[1,1,1,2] and v['families']==[1]*30
    assert trace==([UNIT],[1,0],[2,0])
    z,t=prefix(test,'H5','strict')
    assert z['rr'][:4]==[0,0,0,UNIT//4]and t==([UNIT//4],[1,0],[1,0])
    return True
if __name__=='__main__':print(exercise())
