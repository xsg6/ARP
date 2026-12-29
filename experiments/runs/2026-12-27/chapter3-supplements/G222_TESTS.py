"""G222. Trigger method extraction and independent checks, with Java 8 syntax."""
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
import javalang as jl
import six

def deps():
    pins={
        jl.tokenizer:'b1cd7a292b3588df35db1ee98ef4ee27b37a9ef2e20eac2a4c18afefb24019c9',
        jl.parser:'97dd8353e53c0780854af8f1efcdd5f581589b9369d52607da151816b7a0ea7f',
        jl.tree:'d1fe974d0f36cfeca503382bfc3dafe38242d1e411c8e3c692f2bcf9a44cbbfc',
        six:'c51c91f703d3d4b3696c923cb5fec213e05e75d9215393befac7f2fa6a3904df'}
    assert jl.__version__=='0.13.0' and six.__version__=='1.17.0'
    assert all(sha256(Path(k.__file__).read_bytes()).hexdigest()==v for k,v in pins.items())
    return {k.__name__:v for k,v in pins.items()}

IDENT=r'[a-zA-Z_$][a-zA-Z0-9_$]*'
MOD={'public','private','protected','final','abstract','synchronized','strictfp','static','native'}
STATES={'bad_trigger','missing_file','lexical','no_method','ambiguous','syntax','ok','duplicate'}

def triggers(raw,rev=False):
    # The exception details are never parsed or exposed to either encoder.
    lines=raw.splitlines()
    if rev:
        words=[b.split(b'--- ',1)[1] for b in lines if b[:4]==b'--- ']
    else:words=[b[4:] for b in lines if b.startswith(b'--- ')]
    out=[]
    for b in words:
        value=b.decode('utf8','replace').strip()
        if rev:
            t=value.split('::',1)
            if len(t)==2:
                rawname=t[1]; m=rawname.split('[',1)[0];c=t[0]
                if (all(re.fullmatch(IDENT,w)for w in c.split('.')) and re.fullmatch(IDENT,m)
                    and (rawname==m or rawname[len(m):].endswith(']'))):
                    out.append((c,m));continue
        else:
            m=re.fullmatch(r'('+IDENT+r'(?:\.'+IDENT+r')*)::('+IDENT+r')(?:\[.*\])?',value)
            if m:out.append(m.groups());continue
        out.append(None)
    return out

def decode(raw):
    try:return raw.decode('utf-8-sig'),'utf8'
    except UnicodeDecodeError:return raw.decode('latin1'),'latin1'

def coordinates(src,decoded):
    """Map lexer's unicode escape contraction to the original characters."""
    if src==decoded:return range(len(src)+1)
    idx=[];j=0;backslashes=0
    for z in decoded:
        idx.append(j)
        if j>=len(src):return None
        m=re.match(r'\\u+([a-fA-F0-9]{4})',src[j:])if not backslashes%2 and src[j]=='\\' else None
        if m and chr(int(m[1],16))==z:
            j+=m.end();backslashes=0
        elif src[j]==z:
            j+=1;backslashes=backslashes+1 if z=='\\' else 0
        else:return None
    return idx+[j] if j==len(src)else None

def lex(src):
    lexer=jl.tokenizer.JavaTokenizer(src)
    try:tokens=list(lexer.tokenize())
    except (jl.tokenizer.LexerError,ValueError,IndexError,UnicodeError,RecursionError):return None
    y=lexer.data
    offsets=coordinates(src,y)
    if offsets is None:return None
    start=[0]+[i+1 for i,z in enumerate(y)if z=='\n']
    words=[];pos=[]
    for t in tokens:
        line,col=t.position
        if not 0<line<=len(start)or col<1:return None
        j=start[line-1]+col-1
        if not y.startswith(t.value,j):return None
        words.append(t.value);pos.append((offsets[j],offsets[j+len(t.value)]))
    return words,pos

def boundaries(w,rev=False):
    pairs={}
    if rev:
        end=[]
        for i in range(len(w)-1,-1,-1):
            if w[i]=='}':end.append(i)
            elif w[i]=='{':
                if not end:return None
                pairs[i]=end.pop()
        if end:return None
    else:
        op=[]
        for i,a in enumerate(w):
            if a=='{':op.append(i)
            elif a=='}':
                if not op:return None
                pairs[op.pop()]=i
        if op:return None
    return pairs

def legal_prefix(w,start):
    # Validate the entire prefix. Drop only complete leading annotations.
    j=start-1
    while j>=0 and w[j] not in {'{','}',';'}:
        if w[j]==')':
            z=1;j-=1
            while j>=0 and z:
                z+=int(w[j]==')')-int(w[j]=='(')
                j-=1
            if z:return False
        if j<0 or not re.fullmatch(IDENT,w[j]):return False
        j-=1
        while j>=1 and w[j]=='.' and re.fullmatch(IDENT,w[j-1]):j-=2
        if j<0 or w[j]!='@':return False
        j-=1
    return j>=0

def index(text,rev=False):
    src=text.replace('\r\n','\n').replace('\r','\n')
    parsed=lex(src)
    if parsed is None:return None
    w,pos=parsed
    pairs=boundaries(w,rev)
    if pairs is None:return None
    pkg=''
    if 'package' in w:
        i=w.index('package')
        if ';'not in w[i:]:return None
        pkg=''.join(w[i+1:w.index(';',i)])
    # Named top-level and member types only. Local and anonymous types are excluded.
    types={}
    for i,t in enumerate(w[:-1]):
        if t not in ('class','interface','enum')or (i and w[i-1]=='.'):continue
        if not re.fullmatch(IDENT,w[i+1]):continue
        j=i+2
        while j<len(w)and w[j]not in ['{',';','}']:j+=1
        if j in pairs:types[j]=w[i+1]
    names={}
    stack=[]
    for i,t in enumerate(w):
        if t=='{':stack.append(i)
        elif t=='}':stack.pop()
        elif t=='void'and i+4<len(w) and stack and all(v in types for v in stack):
            # Restrict to concrete, no-argument test methods.
            if not re.fullmatch(IDENT,w[i+1])or w[i+2:i+4]!=['(',')']:continue
            start=i
            while start and w[start-1]in MOD:start-=1
            op=i+4
            if w[op]=='throws':
                while op<len(w)and w[op]not in ('{',';','}'):op+=1
            if op not in pairs or pairs[op]>=pairs[stack[-1]]:continue
            parent='$'.join(types[v]for v in stack)
            cls=(pkg+'.'if pkg else '')+parent
            end=pairs[op]
            arg=src[pos[start][0]:pos[end][1]]
            if rev:
                # Independent backward containment and token-extent check.
                spans=sorted(k for k,v in pairs.items()if k<i<v)
                assert spans==stack
                assert [k for k,v in pairs.items()if v==end]==[op]
                assert w[end]=='}'
            value=(arg,w[start:end+1])if legal_prefix(w,start)else(None,None)
            names.setdefault((cls,w[i+1]),[]).append(value)
    return names

def take(names,key):
    if names is None:return 'lexical',None
    matches=names.get(key,[])
    if not matches:return 'no_method',None
    if len(matches)>1:return 'ambiguous',None
    src,expected=matches[0]
    if src is None:return 'syntax',None
    # Check the exact slice again in isolation, including ownership of the last brace.
    rec=lex(src)
    if rec is None or rec[0]!=expected:return 'lexical',None
    try:
        node=jl.parse.parse('class Wrapper {\n'+src+'\n}')
        items=node.types[0].body
        if len(items)!=1 or not isinstance(items[0],jl.tree.MethodDeclaration):return 'syntax',None
        m,=items
        if m.name!=key[1] or m.parameters or m.return_type is not None or m.body is None:return 'syntax',None
    except (jl.parser.JavaSyntaxError,jl.tokenizer.LexerError,IndexError,ValueError,TypeError,RecursionError,StopIteration):
        return 'syntax',None
    return 'ok',src

def resolve(raw,reader,rev=False):
    tags=triggers(raw,rev)
    assert tags
    counts=Counter();dec=Counter();seen=set();kept=[];files={};table={}
    for key in tags:
        if key is None:counts['bad_trigger']+=1;continue
        if key in seen:counts['duplicate']+=1;continue
        seen.add(key)
        base=key[0].split('$',1)[0].replace('.','/')+'.java'
        if base not in files:
            blob=reader(base)
            if blob is None:files[base]=None
            else:
                assert len(blob)<20*1024**2
                files[base]=sha256(blob).hexdigest()
                text,codec=decode(blob);dec[codec]+=1
                table[base]=index(text,rev)
        if files[base] is None:counts['missing_file']+=1;continue
        status,src=take(table[base],key)
        counts[status]+=1
        if status=='ok':
            assert src is not None and lex(src)[0][-1]=='}'
            kept.append([key[0],key[1],src])
    assert set(counts)<=STATES and sum(counts.values())==len(tags)
    assert len(kept)==counts['ok'] and sum(dec.values())==sum(y is not None for y in files.values())
    return dict(files=files,encoding=dict(dec),tests=sorted(kept),counts=dict(counts),lines=len(tags))

def demo():
    deps()
    source=r'''package ex;
    public class Foo {
        @Test(expected=RuntimeException.class)
        public void pic() throws Error {
            if(true){ String x = "}"; } /* }}} */ // }}}
            String s="\u03a3";
            Object x=new Object(){ public void pic() {} };
        }
        public void pic(int a){}
        public static class More {
            @Test public void same() { char x='{'; }
        }
    }'''
    raw=b'--- ex.Foo::pic[0]\nignore\n--- ex.Foo::pic[1]\n--- ex.Foo$More::same\n--- ex.Foo::absent\n--- ex.Other::missing\n--- ../bad::a\n'
    def reader(f):return source.encode()if f=='ex/Foo.java'else None
    a=resolve(raw,reader)
    assert a==resolve(raw,reader,True)
    assert a['counts']==dict(ok=2,no_method=1,duplicate=1,bad_trigger=1,missing_file=1)
    assert a['tests'][0][2].startswith('public void pic()') and r'\u03a3'in a['tests'][0][2]
    assert a['tests'][1][2]=="public void same() { char x='{'; }"
    assert take(index('class B{void f(){}void f(){}}'),('B','f'))[0]=='ambiguous'
    assert take(index('class B{void x(){'),('B','x'))[0]=='lexical'
    assert take(index('class B{void x(){int a = ;}}'),('B','x'))[0]=='syntax'
    assert take(index('class X{public void foo(){}}'),('C','foo'))[0]=='no_method'
    for rev in (False,True):
        assert take(index(r'class X{public void foo(){\u007d}',rev),('X','foo'))[0]=='ok'
        assert take(index('class X{public @Test void foo(){}}',rev),('X','foo'))[0]=='syntax'
        assert take(index('class X{public <T> void foo(){}}',rev),('X','foo'))[0]=='syntax'
        assert take(index('class X{@a.b.Test(x=(1+2)) public void foo(){}}',rev),('X','foo'))[0]=='ok'
    return True
