"""G220 comment-controlled selection. Preserve every input candidate.
clean(text) -> (canonical string, unsafe flag) must be a deterministic,
code-only transformation. The two functions use separate ranking paths.
"""
import hashlib
from collections import Counter,defaultdict
import G218_CHOICE as original,G218_AUDIT as alt
if not __debug__:raise RuntimeError("assertions required")
RULES=original.RULES


def clean(text,lexer,back=False):
    # Keep the raw code for line boundaries the comment scanners
    # cannot both interpret unambiguously (Python and Java differ).
    if (any(x in text for x in '\v\f\x1c\x1d\x1e\x85\u2028\u2029')
        or '\r' in text.replace('\r\n','') or '\\\n' in text or '\\\r' in text):
        return text,1
    safe,_,flags,_=lexer.scan(text)
    invalid=any(flags[2:])
    if invalid:return text,1
    if back:
        lines=safe.splitlines()
        return '\n'.join(map(str.strip,filter(str.strip,lines))),0
    return '\n'.join(t.strip()for t in safe.splitlines()if t.strip()),0


def outcome(source,patches,freq,tiers,clans,lexer):
    canon,flag=clean(source,lexer)
    changed=[clean(p,lexer)for p in patches]
    if not canon:canon=source
    classes=Counter()
    for (key,_),n in zip(changed,freq,strict=True):classes[key]+=n
    items=list(classes)
    assert all(n>0 for n in classes.values())
    if canon:
        variants=[original.changes(canon,x)for x in items]
        c,v,k=original.totals([q for j,q in variants],list(classes.values()))
        rank={"C":c,"V":v,"K":k,"S":[-z for z,_ in variants]}
    else:rank={k:[0]*len(items)for k in 'SCVK'}
    rank["A"]=list(classes.values())
    n=len(patches)
    hashes=[hashlib.sha256(p.encode()).digest()for p in patches]
    assert len(set(hashes))==n
    orders={"H":sorted(range(n),key=hashes.__getitem__)}
    top={"H":list(range(n))}
    for name in RULES:
        restored=[rank[name][items.index(x)]for x,_ in changed]
        orders[name],orders[name+'0'],orders[name+'D'],top[name]=original.lift(restored,hashes,tiers,clans)
    meta=dict(allocated=1,pools=int(n>0),missing=int(bool(n and not source)),raw=n,
       positions=sum(freq),canon=len(items),merged=n-len(items),collisions=int(n>len(items)),
       repeated=sum(m>1 for m in Counter(x for x,_ in changed).values()),
       unsafe_src=flag,unsafe_code=sum(y for x,y in changed),
       src_return=int(bool(source and not clean(source,lexer)[0])),
       changed=sum(int(x!=s)for (x,_),s in zip(changed,patches,strict=True)))
    return orders,top,meta


def repeat(source,patches,freq,tiers,clans,lexer):
    groups=defaultdict(list)
    tally=Counter()
    for j in reversed(range(len(patches))):
        token,skip=clean(patches[j],lexer,True)
        groups[token].append(j)
        tally['unsafe_code']+=skip
        tally['changed']+=int(token!=patches[j])
    tokens=sorted(groups)
    weights=[sum(freq[j]for j in groups[x])for x in tokens]
    empty,rare=clean(source,lexer,True)
    actual=empty or source
    if actual:
        lines=[alt.contents(actual,v)for v in tokens]
        ballots=alt.ballot(lines,weights)
        ballots["S"]=[-count for count,ids in lines]
    else:ballots={k:[0]*len(tokens)for k in ["S","C","V","K"]}
    ballots["A"]=weights
    ix=list(range(len(freq)))
    base=sorted(ix,key=lambda j:hashlib.sha256(bytes(patches[j],"utf8")).hexdigest())
    orders={"H":base}
    ties={"H":ix}
    for name,values in ballots.items():
        votes={j:val for key,val in zip(tokens,values,strict=True)for j in groups[key]}
        assert set(votes)==set(ix)
        raw=orders[name]=sorted(base,key=votes.get,reverse=True)
        ties[name]=[j for j in ix if votes[j]==votes[raw[0]]]
        first=orders[name+"0"]=[]
        spread=orders[name+"D"]=[]
        for risk in sorted(set(map(tuple,tiers))):
            in_group=sorted((j for j in ix if tuple(tiers[j])==risk),key=lambda j:(-votes[j],j))
            first.extend(in_group)
            per=defaultdict(list)
            for j in in_group:per[clans[j]].append(j)
            for k in range(max(map(len,per.values()))):
                spread.extend(j for j in in_group if len(per[clans[j]])>k and per[clans[j]][k]==j)
    sizes=[len(y)for y in groups.values()]
    q=dict(allocated=1,pools=int(bool(ix)),missing=int(bool(ix)and not source),raw=sum(sizes),
       positions=sum(weights),canon=len(sizes),merged=sum(k-1 for k in sizes),
       collisions=int(any(v>1 for v in sizes)),repeated=sum(k>=2 for k in sizes),
       unsafe_src=rare,unsafe_code=tally['unsafe_code'],src_return=int(source!=""and empty==""),
       changed=tally['changed'])
    return orders,ties,q


def combine(original_entry,new):
    prior,heads=original_entry
    order,ties,counts=new
    n=counts["raw"]
    assert set(prior)==set(order)==set(original.ARMS)
    assert set(heads)==set(ties)==set("HSACVK")
    assert prior["H"]==order["H"]and heads["H"]==ties["H"]
    for t,o in order.items():
        assert sorted(o)==list(range(n))
        counts[t+"_reranked"]=int(o!=prior[t])
        counts[t+"_new_first"]=int(o[:1]!=prior[t][:1])
    for t,top in ties.items():
        assert sorted(set(top))==top and all(k in range(n)for k in top)
        assert (not n and not top)or(n and order[t][0]in top)
        counts[t+"_ties"]=int(len(top)>1)
        counts[t+"_top"]=len(top)
        if t!="H":assert order[t+"0"][:1]==order[t+"D"][:1]
    return [order,ties],counts


def example(left,right):
    for suffix in ('\r','\v','\f','\x1c','\x1d','\x1e','\x85','\u2028','\u2029','\\\n','\\\r\n'):
        for prob in ('int x; //old'+suffix+'return y;', 'String s="ab'+suffix+'cd";'):
            assert clean(prob,left)==clean(prob,right,True)==(prob,1)
    assert clean("a;// test\r\nb;",left)==clean("a;// test\r\nb;",right,True)==("a;\nb;",0)
    for src in ["","/**/","    ","int y;\nreturn y;","x = \"//keep\";"]:
        for xs in [[],["// id",""],[" a","a // old","b","a/* old */","b /*",'"//"','"//"\t']]:
            n=len(xs)
            args=src,xs,[1]*n,[[int(k==4),k%2]for k in range(n)],[k%3 for k in range(n)]
            a=outcome(*args,left)
            b=repeat(*args,right)
            assert a==b and a[2]['raw']==n
            if n==7:
                assert a[2]['canon']==4 and a[2]['unsafe_code']==1
                assert a[1]['A']==[0,1,3]
            if n==2:assert a[2]['canon']==1 and a[1]['V']==[0,1]
            combine(original.select(*args)[:2],a)
    return True
