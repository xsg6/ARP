"""Four ordered sources, one exact-code candidate pool per defect.
Inputs have four lists of zero or ten candidate strings in the order
RepairLLaMA, DeepSeek FFT, LoRA and Base. family_id maps a string to
its within-pool token class. Unknown classes must be singletons.
"""
from collections import Counter,defaultdict
from fractions import Fraction as F
from math import lcm
if not __debug__:raise RuntimeError("assertions required")
SOURCES=("Repair","FFT","LoRA","Base")
METHODS=("B","B0","I","I0","R","R0","T0","D0","TD")+SOURCES


def best(slots):
    top={}
    for c,i in slots:top[c]=min(i,top.get(c,10))
    return top


def score(slots,offset):
    return sum((F(1,i+1+offset)for i in best(slots).values()),F())


def rotate(order,groups,family):
    counts=Counter()
    rows=[]
    for t,i in enumerate(order):
        risk=tuple(groups[i])
        tag=risk,family[i]
        rows.append((risk,counts[tag],t,i))
        counts[tag]+=1
    return [i for _,_,_,i in sorted(rows)]


def orders(slots,groups,family):
    n=len(slots)
    assert n==len(groups)==len(family)<=40
    assert all(len(g)==2 and all(type(x)is int and x in (0,1)for x in g)for g in groups)
    assert all(type(f)is int and f==family.index(f) for f in family)
    assert all(row and row==sorted(row,key=lambda v:v[::-1]) for row in slots)
    seen=[tuple(s)for row in slots for s in row]
    assert len(seen)==len(set(seen))
    assert all(c in range(4)and j in range(10)for c,j in seen)
    assert all(sum(int(i==c)for i,j in seen)in (0,10)for c in range(4))
    anchor=[row[0][::-1] for row in slots]
    assert anchor==sorted(anchor)
    index=list(range(n))
    result=dict(B=index,B0=sorted(index,key=groups.__getitem__))
    for tag,offset in [("I",0),("R",60)]:
        values=[score(row,offset) for row in slots]
        result[tag]=sorted(index,key=lambda k:-values[k])
        result[tag+"0"]=sorted(result[tag],key=groups.__getitem__)
    clusters=defaultdict(list)
    for f,row in zip(family,slots,strict=True):clusters[f].extend(row)
    support={f:score(row,60)for f,row in clusters.items()}
    result["T0"]=sorted(result["R0"],key=lambda j:(groups[j],-support[family[j]]))
    for name,tag in [("D0","R0"),("TD","T0")]:
        result[name]=rotate(result[tag],groups,family)
    for c,name in enumerate(SOURCES):
        result[name]=sorted(index,key=lambda i:best(slots[i]).get(c,10))
    assert set(result)==set(METHODS)
    for order in result.values():assert sorted(order)==index
    return result


def fuse(streams,flags,family_id):
    assert len(streams)==len(flags)==4
    assert all(len(x)==len(y)in (0,10)for x,y in zip(streams,flags,strict=True))
    assert set(family_id)=={x for part in streams for x in part}
    code={}
    first={}
    fam=[]
    slots=[]
    risk=[]
    for j in range(10):
        for i,v in enumerate(streams):
            if not v:continue
            x=v[j]
            assert type(x)is str
            if x not in code:
                u=code[x]=len(slots)
                fam.append(first.setdefault(family_id[x],u))
                slots.append([])
                risk.append(list(flags[i][j]))
            k=code[x]
            assert risk[k]==list(flags[i][j])
            slots[k].append([i,j])
    return dict(slots=slots,family=fam,groups=risk,orders=orders(slots,risk,fam))


def independent(streams,flags,family_id):
    # Configuration-first inverse indexing, integer reciprocal scores,
    # and an explicit queue for each class in a risk tier.
    addresses=defaultdict(set)
    for i,stream in enumerate(streams):
        for j,s in enumerate(stream):addresses[s].add((j,i))
    seq=sorted(addresses,key=lambda v:min(addresses[v]))
    n=len(seq)
    buckets=defaultdict(list)
    for j,key in enumerate(seq):buckets[family_id[key]].append(j)
    family=[min(buckets[family_id[k]]) for k in seq]
    raw=[]
    early=[]
    groups=[]
    for k in seq:
        options={tuple(flags[c][r]) for r,c in addresses[k]}
        assert len(options)==1
        groups.append(list(options.pop()))
        raw.append([[c,r] for r,c in sorted(addresses[k])])
        early.append([v.index(k)+1 if k in v else 11 for v in streams])
    ix=list(range(n))
    def weights(order,b):
        unit=lcm(*range(b+1,b+11))
        return sum(unit//(b+k)for k in order if k<11)
    iv=[weights(g,0) for g in early]
    rv=[weights(g,60) for g in early]
    tv=[weights([min(early[j][c]for j in buckets[family_id[k]])for c in range(4)],60)for k in seq]
    ranks={"B":ix,"I":sorted(ix,key=lambda i:(-iv[i],i)),"R":sorted(ix,key=lambda i:(-rv[i],i))}
    for k,name in enumerate(SOURCES):
        start=list(dict.fromkeys(streams[k]))
        ranks[name]=[seq.index(t)for t in start]+[i for i,s in enumerate(seq)if s not in start]
    for tag in ["B0","I0","R0","T0","D0","TD"]:ranks[tag]=[]
    for a in (0,1):
        for b in (0,1):
            tier=[i for i in ix if groups[i]==[a,b]]
            ranks["B0"].extend(tier)
            ranks["I0"].extend(sorted(tier,key=lambda i:(-iv[i],i)))
            r=sorted(tier,key=lambda i:(-rv[i],i))
            t=sorted(tier,key=lambda i:(-tv[i],-rv[i],i))
            ranks["R0"].extend(r)
            ranks["T0"].extend(t)
            for name,queue in (("D0",r),("TD",t)):
                while queue:
                    took=set()
                    later=[]
                    for u in queue:
                        if family[u] in took:later.append(u)
                        else:
                            ranks[name].append(u)
                            took.add(family[u])
                    queue=later
    return dict(slots=raw,family=family,groups=groups,orders=ranks)
