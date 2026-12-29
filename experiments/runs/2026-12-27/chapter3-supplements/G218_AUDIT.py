"""G218. Independent extraction, weighted rankings, tie and tier checks."""
from difflib import SequenceMatcher
from hashlib import sha256
from fractions import Fraction
from math import lcm
import string
if not __debug__:raise RuntimeError('assertions required')
LEADS=set(string.ascii_letters+'_$')
REST=LEADS|set(string.digits)


def contents(full,rewrite):
    old=full.splitlines();new=rewrite.splitlines()
    lines=[]
    left=right=0
    for x,y,s in SequenceMatcher(a=old,b=new,autojunk=False).get_matching_blocks():
        lines+=old[left:x]+new[right:y]
        left=x+s;right=y+s
    words=set()
    for row in lines:
        j=0
        while j<len(row):
            if row[j]not in LEADS:j+=1;continue
            i=j;j+=1
            while j<len(row) and row[j]in REST:j+=1
            words.add(row[i:j])
    return len(lines),words


def ballot(changes,freq):
    n=len(freq)
    ix=list(range(n))
    margins={}
    total=[0]*n
    sums=[Fraction(0)]*n
    for voter in reversed(ix):
        row=[]
        own=changes[voter][1]
        for h in ix:
            other=changes[h][1]
            both=sum(w in own for w in other)
            j=Fraction(both,max(1,len(other)+len(own)-both))
            if h!=voter:sums[h]+=j
            else:j=Fraction(1)
            row.append(j)
        scale=lcm(*(t.denominator for t in row))
        match=[scale*q.numerator//q.denominator for q in row]
        queue=sorted(ix,key=match.__getitem__)
        pos=0
        for k in queue:
            if not pos or match[queue[pos-1]]!=match[k]:start=pos
            finish=pos
            while finish+1<n and match[queue[finish+1]]==match[k]:finish+=1
            total[k]+=freq[voter]*(start+finish)
            pos+=1
        for i in ix:
            for j in ix:
                if match[i]>match[j]:margins[i,j]=margins.get((i,j),0)+freq[voter]
    victories=[0]*n
    for (i,j),a in margins.items():
        if a>margins.get((j,i),0):victories[i]+=1;victories[j]-=1
    return {"C":[q/max(1,n-1)for q in sums],"V":total,"K":victories}


def rebuild(source,patches,freq,risks,clans):
    n=len(patches)
    original=list(range(n))
    h=sorted(original,key=lambda i:sha256(bytes(patches[i],"utf-8")).hexdigest())
    top={"H":original}
    orders={"H":h}
    d=[contents(source,p)for p in patches]if source else []
    values=ballot(d,freq)if source else {k:[0]*n for k in "VKC"}
    values["S"]=[-q[0]for q in d]if source else [0]*n
    values["A"]=freq
    for name,scores in values.items():
        raw=orders[name]=sorted(h,key=scores.__getitem__,reverse=True)
        top[name]=[k for k in original if scores[k]==scores[raw[0]]]
        plain=orders[name+"0"]=[]
        rounds=orders[name+"D"]=[]
        for a in (0,1):
            for b in (0,1):
                selected=[i for i,t in enumerate(risks)if t==[a,b]]
                todo=sorted(selected,key=scores.__getitem__,reverse=True)
                plain+=todo
                while todo:
                    used=set()
                    following=[]
                    for u in todo:
                        if clans[u]in used:following.append(u)
                        else:used.add(clans[u]);rounds.append(u)
                    todo=following
    return orders,top,d
