"""Keep exact characters within fixed lexical spans, and audit what is lost."""
import re,json,hashlib
from collections import Counter
SPLIT=re.compile(r'\w+|[^\w\s]')
MULTI=('>>>=','<<=','>>=','>>>','...','==','!=','<=','>=','++','--','>>','<<','->','::',
       '&&','||','+=','-=','*=','/=','%=','|=','&=','^=')
LITERALS=re.compile(r'''"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'|'''+r'|'.join(map(re.escape,MULTI)))

def fingerprint(pair):
    return hashlib.sha256(json.dumps(pair,ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def locate(text,reverse):
    if not reverse:
        return [(m.start(),m.end(),m.group())for m in SPLIT.finditer(text)]
    out=[];i=0
    while i<len(text):
        if text[i].isspace():i+=1;continue
        j=i+1
        if text[i]=='_'or text[i].isalnum():
            while j<len(text)and (text[j].isalnum()or text[j]=='_'):j+=1
        out.append((i,j,text[i:j]));i=j
    return out

def scopes(text,reverse):
    # Only called on a successfully scanned, comment-free source.
    if not reverse:
        return [(m.start(),m.end(),'literal'if m[0][0]in '"\''else'operator')for m in LITERALS.finditer(text)]
    spans=[];j=0
    while j<len(text):
        u=text[j]
        if u in '"\'':
            p=j;j+=1
            while j<len(text)and text[j]!=u:
                j+=2 if text[j]=='\\'else 1
            if j>=len(text):return None
            j+=1
            spans.append((p,j,'literal'))
        else:
            op=next((v for v in MULTI if text.startswith(v,j)),None)
            if op:
                spans.append((j,j+len(op),'operator'));j+=len(op)
            else:j+=1
    return spans

def base(text,lexer,reverse):
    safe,unused,flags,_=lexer.scan(text)
    fallback=bool(any(flags[2:]))
    s=text if fallback else safe
    assert s==lexer.prepare(text)
    sections=locate(s,reverse)
    tokens=[w[-1]for w in sections]
    assert tokens==lexer.terms(s)
    features=[]if fallback else scopes(s,reverse)
    assert features is not None
    return s,sections,tokens,features,fallback

def portion(side,head,tail,reverse):
    text,parts,tokens,features,fallback=side
    n=len(parts)
    begin=max(0,head-16);end=min(n,n-tail+16)
    assert 0<=begin<=end<=n
    if not reverse:
        segments=[(begin,end)]
        if end-begin>200:segments=[(begin,begin+100),(end-100,end)]
    else:
        ix=[j for j in range(n)if j+16>=head and n-1-j>=tail-16]
        assert ix==list(range(begin,end))
        if len(ix)>200:ix=ix[:100]+ix[-100:]
        segments=[]
        for i in ix:
            if segments and i==segments[-1][1]:segments[-1]=(segments[-1][0],i+1)
            else:segments.append((i,i+1))
    stat=Counter(fallback=int(fallback),gap=int(end-begin>200),empty=int(begin==end))
    if begin==end:return '<empty>','<empty>',stat,()
    traces=[];words=[];pieces=[]
    for a,b in segments:
        left=parts[a][0];right=parts[b-1][1]
        exact=text[left:right]
        if reverse:
            assert exact==''.join(text[x:y]for x,y in zip(
                [parts[j][0]for j in range(a,b)],[parts[j][0]for j in range(a+1,b)]+[right],strict=True))
        assert SPLIT.findall(exact)==tokens[a:b]
        pieces.append(exact);words.append(' '.join(tokens[a:b]))
        traces.append((a,b,left,right))
        for u,v,k in features:
            if left<=u<v<=right:
                raw=text[u:v]
                if raw!=' '.join(SPLIT.findall(raw)):stat[k]+=1
            elif u<left<v or u<right<v:stat['cut_'+k]+=1
    old=' <gap> '.join(words);new=' <gap> '.join(pieces)
    assert len(pieces)==1+int(end-begin>200)
    return old,new,stat,tuple(traces)

def compare(x,y,lexer,reverse=False):
    a,b=x[2],y[2]
    old,head,tail=lexer.win(a,b)
    assert a[:head]==b[:head] and 0<=head+tail<=min(map(len,[a,b]))
    if tail:assert a[-tail:]==b[-tail:]
    parts=[portion(s,head,tail,reverse)for s in (x,y)]
    assert [p[0]for p in parts]==old
    new=[p[1]for p in parts]
    c=Counter()
    for key,p in zip(('before','after'),parts,strict=True):
        c[key+'_altered']+=int(p[0]!=p[1])
        for k in ('gap','empty','fallback','operator','literal','cut_operator','cut_literal'):
            c[key+'_'+k]+=int(bool(p[2][k]))
    c['text_changed']+=int(new!=old)
    c['old_same']+=int(old[0]==old[1])
    c['new_same']+=int(new[0]==new[1])
    c['split_change']+=int(old[0]==old[1]and new[0]!=new[1])
    c['lost_change']+=int(old[0]!=old[1]and new[0]==new[1])
    c['op_any']+=int(any(r[2]['operator']for r in parts))
    c['literal_any']+=int(any(r[2]['literal']for r in parts))
    c['cut_any']+=int(any(r[2]['cut_operator']or r[2]['cut_literal']for r in parts))
    c['unsafe_any']+=int(any(r[2]['fallback']for r in parts))
    assert c['old_same']-c['new_same']==c['split_change']-c['lost_change']
    return fingerprint(old),new,dict(c),(head,tail,parts[0][3],parts[1][3])

def paired(sigs,rev):
    out=Counter()
    for row in sigs:
        if not row:continue
        if not rev:
            count=lambda arr:sum(w*(w-1)//2 for w in Counter(arr).values())
            a=count([q for q,t in row]);b=count([t for q,t in row]);both=count(row)
            p=a-both;q=b-both
        else:
            a=b=both=p=q=0
            for i,(x,y)in enumerate(row):
                for u,v in row[:i]:
                    a+=x==u;b+=y==v;both+=x==u and y==v
                    p+=x==u and y!=v;q+=x!=u and y==v
        assert a-p==both==b-q
        out.update(dict(with_windows=1,units=len(row),pairs=len(row)*(len(row)-1)//2,
                   equal_old=a,equal_new=b,both=both,separated=p,collapsed=q,
                   pools_separated=int(p>0),pools_collapsed=int(q>0)))
    return dict(out)

def demo(a,b):
    samples=[
        ('a==b','a = = b'),('if(x) { a++; }','if(x) { a+=2; }'),
        ('return "x y";','return "x  y";'),('/*test*/',' '),
        ("return ' ' ;","return 'a' ;"),('x /* v */ == y','x // m\n != y'),
        ('char a=1;','"unterminated'),(' '.join(map(str,range(251))),'z'),
        ('a\\u0020b','b'),('x\n  y\t z','x\n  y\t z'),('throw "===f";','throw "!==g";')]
    def run(u,v,t,rev):return compare(base(u,t,rev),base(v,t,rev),t,rev)
    for x,y in samples:
        l=run(x,y,a,False);r=run(x,y,b,True)
        assert l==r
    w=run(*samples[0],a,False)
    assert w[1]==list(samples[0])and w[2]['split_change']==w[2]['op_any']==1
    assert run(*samples[2],a,False)[2]['literal_any']==1
    assert not run(*samples[-1],a,False)[2]['op_any']
    assert run(*samples[3],a,False)[1]==['<empty>']*2
    assert run(*samples[7],a,False)[2]['before_gap']==1
    data=[[('a','A'),('a','A'),('a','B'),('b','B')],[]]
    assert paired(data,True)==paired(data,False)and paired(data,False)['separated']==2 and paired(data,False)['collapsed']==1
    return True
