"""G218. Five fixed-pool selection controls, without evaluation dependencies.
The caller supplies exact distinct strings in round-robin order, support,
risk bits and a lexical group per string. No test or reference is used.
Python 3.10+, standard library only.
"""
import difflib,hashlib,re
from fractions import Fraction as F
from collections import Counter
if not __debug__:raise RuntimeError('assertions required')
RULES=("S","A","C","V","K")
ARMS=["H"]+[t+s for t in RULES for s in ("","0","D")]


def changes(before,after):
    a,b=before.splitlines(),after.splitlines()
    lines=[]
    for tag,i,j,p,q in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if tag!='equal':
            lines.extend(a[i:j])
            lines.extend(b[p:q])
    ids=set(re.findall(r'[a-zA-Z_$][a-zA-Z0-9_$]*','\n'.join(lines)))
    return len(lines),ids


def jaccard(a,b):
    u=a&b
    return F(len(u),len(a|b))if u else F()


def totals(tokens,weight):
    n=len(tokens)
    assert n==len(weight)
    sim=[[jaccard(x,y)if i!=j else F(1)for j,y in enumerate(tokens)]for i,x in enumerate(tokens)]
    central=[(sum(v)-1)/max(n-1,1)for v in sim]
    bord=[0]*n
    margins=[[0]*n for _ in range(n)]
    for row,w in zip(sim,weight,strict=True):
        for i,x in enumerate(row):
            for j in range(i):
                step=(x>row[j])-(x<row[j])
                bord[i]+=w*(1+step)
                bord[j]+=w*(1-step)
                margins[i][j]+=w*step
                margins[j][i]-=w*step
    assert sum(bord)==sum(weight)*n*(n-1)
    cop=[sum((x>0)-(x<0)for x in r)for r in margins]
    assert sum(cop)==0
    return central,bord,cop


def lift(values,keys,groups,clans):
    n=len(keys);ix=range(n)
    assert n==len(values)==len(groups)==len(clans)
    raw=sorted(ix,key=lambda i:(-values[i],keys[i]))
    first=sorted(i for i in raw if values[i]==values[raw[0]])
    base=sorted(ix,key=lambda i:(groups[i],-values[i]))
    turn={};count=Counter()
    for i in base:
        bin0=tuple(groups[i]),clans[i]
        turn[i]=count[bin0]
        count[bin0]+=1
    varied=sorted(base,key=lambda i:(groups[i],turn[i]))
    return raw,base,varied,first


def select(source,patches,weights,risks,groups):
    n=len(patches)
    assert isinstance(source,str) and len(set(patches))==n<=40
    assert len(weights)==len(risks)==len(groups)==n
    assert sum(weights)<=40 and all(type(w)is int and w>0 for w in weights)
    keys=[hashlib.sha256(p.encode()).digest()for p in patches]
    assert len(set(keys))==n
    starts={"H":sorted(range(n),key=keys.__getitem__)}
    ties={"H":list(range(n))}
    diffs=[changes(source,x)for x in patches]if source else []
    vals=dict(A=weights)
    if source:
        vals['S']=[-m for m,_ in diffs]
        vals['C'],vals['V'],vals['K']=totals([tokens for _,tokens in diffs],weights)
    else:
        for k in "SCVK":vals[k]=[0]*n
    for k in RULES:
        starts[k],starts[k+'0'],starts[k+'D'],ties[k]=lift(vals[k],keys,risks,groups)
        assert not n or starts[k][0]in ties[k]
    assert set(starts)==set(ARMS)
    assert all(sorted(v)==list(range(n))for v in starts.values())
    return starts,ties,diffs


def example():
    before='return a + b;'
    patches=['return a;','return a != b;','return 0;',before]
    weights=[4,2,1,3];risks=[[0,0],[0,0],[0,1],[1,0]]
    groups=[0,0,2,3]
    x,t,f=select(before,patches,weights,risks,groups)
    assert t['A']==[0]and t['S']==[3]and t['C']==[0,1,2]
    assert x['SD']==[0,1,2,3] and f[-1]==(0,set())
    assert changes('a\nb\nb','a\n$$ c_4\nb')==(2,{'b','$$','c_4'})
    assert totals([{'x'},set(),{'x'}],[2,5,1])==([F(1,2),F(0),F(1,2)],[14,20,14],[-1,2,-1])
    a,b,_=select("",patches,weights,risks,groups)
    assert a["S"]==a["H"]and len(b["S"])==4 and b["A"]==[0]
    assert select("",[],[],[],[])[0]["CD"]==[]
    return True
