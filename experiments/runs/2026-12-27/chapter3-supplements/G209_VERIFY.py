"""Independent G209 audit: regex regions, Java tokens and reverse comparisons."""
from functools import lru_cache
from collections import Counter
if not __debug__:raise RuntimeError("requires assertions")


def audit(rows,l,r,java):
    @lru_cache(None)
    def extract(s):
        txt,removed,counts,tokens=r.scan(s)
        other=l.scan(s)
        markers=[s.count("\r")!=s.count("\r\n") or bool(set(s)&set("\x85\u2028\u2029")),other!=(txt,removed,counts,tokens),
                 any(counts[2:5]) or any("\n" in t or "\r" in t for t in tokens),
                 counts[5],counts[6],not tokens]
        issue=next((i for i,f in enumerate(markers,1) if f),0)
        java_tokens=[]
        if issue==0:
            try:
                stream=java.JavaTokenizer(s,ignore_errors=False)
                java_tokens=[(type(z).__name__,z.value) for z in stream.tokenize()]
            except (java.LexerError,TypeError,IndexError,ValueError):
                issue=7
            if not java_tokens:issue=7
        comments=[q.group().rstrip("\r") for q in r.regions.finditer(s) if q.group().startswith("/")]
        risks={r.terms(txt)!=r.terms(removed)}
        if comments:
            risks.add(tokens!=r.scan(removed)[3])
            if issue==0:
                try:
                    rawjava=java.JavaTokenizer(removed,ignore_errors=False)
                    risks.add([(type(t).__name__,t.value) for t in rawjava.tokenize()]!=java_tokens)
                except (java.LexerError,TypeError,IndexError,ValueError):
                    risks.add(True)
        return dict(tokens=tokens,words=r.terms(r.prepare(s)),comment=comments,issue=issue,
                    java=java_tokens,trouble=any(risks))

    @lru_cache(None)
    def target(t):return r.terms(r.prepare(t))

    def relation(a,b):
        left,right=a["java"],b["java"]
        if len(left)>len(right):left,right=right,left
        for j in range(len(right)):
            if right[j:j+len(left)]==left:return 6
        i=0
        for y in right:
            if left[i]==y:
                i+=1
                if i==len(left):return 7
        return 8

    def code(x,y,patches):
        if not x[1] or not y[1]:return [0]*10
        one=x[0]
        two=y[0]
        if min(len(one),len(two))==0:return [1]+[0]*9
        a,b=extract(one),extract(two)
        matches=(a["tokens"]==b["tokens"],a["words"]==b["words"],a["java"]==b["java"])
        masks={v for v in (a["issue"],b["issue"]) if v}
        if masks:warning=min(masks)
        elif matches[0]!=matches[2]:warning=8
        else:warning=0
        extended=int(all(matches) and warning==0)
        hit=sum(r.win(a["words"],target(p))[0]==r.win(b["words"],target(p))[0] for p in patches)
        if one==two:k=2
        elif warning:k=9
        elif not matches[0]:k=relation(a,b)
        elif one.strip().replace("\r\n","\n")==two.strip().replace("\r\n","\n"):k=3
        elif a["comment"]!=b["comment"]:k=4
        else:k=5
        return [k,extended,warning,int(matches[1]),int(matches[0]),int(matches[2] and not warning),
                int(a["trouble"] or b["trouble"]),int(bool(a["comment"] or b["comment"])),len(patches),hit]

    results=[]
    for row in rows:
        active=[item for item in row if item[1]]
        if len(active)<=1:origin=4
        elif min(len(item[0]) for item in active)==0:origin=2
        elif all(v[0]==active[0][0] for v in active):origin=0
        elif all(v[0].split()==active[0][0].split() for v in active):origin=1
        else:origin=3
        deep=[z for z in row[1:] if z[1]]
        if deep:assert all(z[0]==deep[-1][0] for z in deep)
        unique=sorted(set().union(*(y for _,y in active)))
        center=code(deep[-1] if deep else ("",[]),row[0],unique)
        pairs=[code(row[i],row[j],[]) for i,j in [(1,0),(2,0),(3,0),(2,1),(3,1),(3,2)]]
        results.append([origin,center,pairs])
    return results


def simplify(records):
    def profiles(pool):
        kinds=Counter()
        why=Counter()
        fields=[0]*7
        ext=0
        cells=[[0]*8 for i in range(10)]
        for info in pool:
            cls,okay,reason,*values=info
            kinds[cls]+=1
            if cls not in (0,1):why[reason]+=1
            ext+=okay
            fields=[x+y for x,y in zip(values,fields,strict=True)]
            cells[cls]=[x+y for x,y in zip([okay]+values,cells[cls],strict=True)]
        return dict(extended=ext,counts=[kinds[i] for i in range(10)],
                    uncertain=[why[i] for i in range(9)],fields=fields,by_class=cells)
    orig,main,pairs=zip(*records,strict=True)
    bins=[[] for _ in range(5)]
    for key,row in zip(orig,main,strict=True):bins[key].append(row)
    return dict(original=[orig.count(i) for i in range(5)],focus=profiles(main),
                by_original=list(map(profiles,bins)),
                pairs=[profiles(data) for data in zip(*pairs,strict=True)])


def evaluate(rows,records):
    pairs=[(10,0,0,0),(0,10,0,0),(0,0,10,0),(0,0,0,10),(5,5,0,0),(3,3,2,2),(10,10,10,10)]
    ans={k:dict(n=0,counts=[[0,0] for q in pairs]) for k in ["strict","extended"]}
    for signal,m in zip(records,rows,strict=True):
        tags=m[2]
        assert m[1]==signal[0]
        if sum(len(t)-t.count("m") for t in tags)<40:continue
        for rule,keep in (("strict",m[1]==0),("extended",signal[1][1]==1)):
            if not keep:continue
            table=ans[rule]
            table["n"]+=1
            for vals,t in zip(pairs,table["counts"],strict=True):
                for j,letters in enumerate(["as","a"]):
                    t[j]+=int(any(any(c in letters for c in text[:limit])
                                  for text,limit in zip(tags,vals,strict=True)))
    return ans
