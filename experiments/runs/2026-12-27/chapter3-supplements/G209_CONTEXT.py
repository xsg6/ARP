"""G209. Compare method contexts with three lexers, never patch outcomes.
Pass two G123 scanner/term/window modules and javalang.tokenizer.
Only the main R vs DeepSeek union includes the window probe counts.
"""
from itertools import combinations
from functools import lru_cache
if not __debug__:raise RuntimeError("requires assertions")

PAIRS=tuple(combinations(range(4),2))
STATUS=("ok","abnormal_newline","mismatch","unfinished","escape","text_block","empty","lex_error","disagreement")
CLASSES=("missing_source","missing_original","identical","newline_trim","comments","layout",
         "contained","subsequence","changed","uncertain")
META=("class","extended","warning","words_match","literal_match","protected_match","unsafe_removal",
      "has_comment","probes","equal_probes")


def compare(rows,left,right,java):
    def reason(s,x,y):
        if "\r" in s.replace("\r\n","") or any(z in s for z in "\x85\u2028\u2029"):return 1
        if x!=y:return 2
        if any(x[2][2:5]) or any("\n" in t or "\r" in t for t in x[3]):return 3
        if x[2][5]:return 4
        if x[2][6]:return 5
        if not x[3]:return 6
        return 0

    @lru_cache(None)
    def parse(s):
        x,y=left.scan(s),right.scan(s)
        warn=reason(s,x,y)
        plain=tuple(left.terms(s if any(x[2][2:]) else x[0]))
        lit=tuple(x[3])
        # Instrument possible boundary changes if a comment is removed with no space.
        altered=tuple(left.terms(x[1]))!=tuple(left.terms(x[0]))
        external=()
        if not warn:
            try:external=tuple((type(t).__name__,t.value) for t in java.tokenize(s))
            except (java.LexerError,TypeError,IndexError,ValueError):warn=7
            if not external:warn=7
        if sum(x[2][:2]):
            altered=altered or tuple(left.scan(x[1])[3])!=lit
            if not warn and not altered:
                try:
                    shifted=tuple((type(t).__name__,t.value) for t in java.tokenize(x[1]))
                    altered=external!=shifted
                except (java.LexerError,TypeError,IndexError,ValueError):altered=True
        return list(plain),lit,external,warn,altered,bool(sum(x[2][:2]))

    @lru_cache(None)
    def plain(s):
        x=left.scan(s)
        return left.terms(s if any(x[2][2:]) else x[0])

    def comments(s):
        spans=[]
        j=0
        while j<len(s):
            if s[j:j+2] in ("/*","//"):
                end=s.find("*/" if s[j+1]=="*" else "\n",j+2)
                k=len(s) if end<0 else end+2*(s[j+1]=="*")
                spans.append(s[j:k].rstrip("\r"))
                j=k
            elif s[j] in ("'",'"'):
                quote=s[j]
                j+=1
                while j<len(s) and s[j]!=quote:j+=2 if s[j]=="\\" else 1
                j+=1
            else:j+=1
        return spans

    def compare_pair(a,b,items):
        # None represents absent generation. Empty string represents no context.
        if a is None or b is None:return [0]+[0]*9
        if not a or not b:return [1]+[0]*9
        x,y=parse(a),parse(b)
        t0,t1,t2=(x[j]==y[j] for j in range(3))
        warn=min((w for w in (x[3],y[3]) if w),default=0)
        if warn==0 and t1!=t2:warn=8
        safe=bool(not warn and t0 and t1 and t2)
        comment=x[-1] or y[-1]
        if a==b:kind=2
        elif warn:kind=9
        elif t1:
            if a.replace("\r\n","\n").strip()==b.replace("\r\n","\n").strip():kind=3
            elif comment and comments(a)!=comments(b):kind=4
            else:kind=5
        else:
            small,large=sorted([x[2],y[2]],key=len)
            if any(large[j:j+len(small)]==small for j in range(len(large)-len(small)+1)):kind=6
            else:
                seq=iter(large)
                kind=7 if all(t in seq for t in small) else 8
        same=0
        for patch in items:
            words=plain(patch)
            same+=left.win(x[0],words)[0]==left.win(y[0],words)[0]
        assert not t0 or same==len(items)
        return [kind,int(safe),warn,int(t0),int(t1),int(not warn and t2),
                int(x[4] or y[4]),int(comment),len(items),same]

    ans=[]
    for original in rows:
        assert len(original)==4
        values=[s if text else None for s,text in original]
        active=[s for s in values if s is not None]
        if len(active)<2:initial=4
        elif not all(active):initial=2
        elif len(set(active))==1:initial=0
        elif len({tuple(s.split()) for s in active})==1:initial=1
        else:initial=3
        peers={s for s in values[1:] if s is not None}
        assert len(peers)<=1
        union=set(t for _,v in original for t in v)
        focus=compare_pair(values[0],next(iter(peers),None),union)
        detail=[compare_pair(values[i],values[j],()) for i,j in PAIRS]
        ans.append([initial,focus,detail])
    return ans


def summarize(records):
    def total(rows):
        return dict(counts=[sum(t[0]==k for t in rows) for k in range(10)],
                    uncertain=[sum(t[0]>=2 and t[2]==k for t in rows) for k in range(9)],
                    extended=sum(t[1] for t in rows),
                    fields=[sum(t[j] for t in rows) for j in range(3,10)],
                    by_class=[[sum(t[j] for t in rows if t[0]==k) for j in (1,3,4,5,6,7,8,9)]
                              for k in range(10)])
    return dict(original=[sum(t[0]==j for t in records) for j in range(5)],
                focus=total([t[1] for t in records]),
                by_original=[total([t[1] for t in records if t[0]==i]) for i in range(5)],
                pairs=[total([t[2][j] for t in records]) for j in range(6)])


def sensitivity(rows,records):
    output={}
    for v in ["strict","extended"]:
        subset=[]
        for (_,origin,grades),(observed,focus,_) in zip(rows,records,strict=True):
            assert origin==observed
            if not all(len(x)==10 and "m" not in x for x in grades):continue
            if (focus[0]==2 if v=="strict" else focus[1]):subset.append(grades)
        nums=[]
        for q in [(10,0,0,0),(0,10,0,0),(0,0,10,0),(0,0,0,10),(5,5,0,0),(3,3,2,2),(10,10,10,10)]:
            merged=["".join(y[:k] for k,y in zip(q,g)) for g in subset]
            nums.append([sum(bool(set(x)&set("as")) for x in merged),sum("a" in x for x in merged)])
        output[v]=dict(n=len(subset),counts=nums)
    return output
