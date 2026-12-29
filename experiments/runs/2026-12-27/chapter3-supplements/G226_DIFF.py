"""Recover buggy and repaired sides from a reversed Defects4J unified diff."""
import re
from collections import Counter
import G223_CHANGES as changes
HUNK=re.compile(r'@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@.*')
MISSING='\\ No newline at end of file'
META=('diff ','index ','Index: ','===','new file mode ','deleted file mode ','old mode ','new mode ',
      'similarity index ','rename from ','rename to ','copy from ','copy to ')
class Unsupported(Exception):pass

def need(value):
    if not value:raise Unsupported()

def number(x):
    need(0<len(x)<=18)
    return int(x)

def header(a,b):
    return a.startswith(('--- ','---\t')) and b.startswith(('+++ ','+++\t'))

def lines(b):
    try:s=b.decode('utf-8-sig');enc='utf8'
    except UnicodeDecodeError:s=b.decode('latin1');enc='latin1'
    need('\x00'not in s)
    data=s.split('\n')
    if data and not data[-1]:data.pop()
    return [v.removesuffix('\r')for v in data],enc

def walk(seq):
    tok=[];i=0;files=hunks=0;inside=0;history=[]
    while i<len(seq):
        line=seq[i]
        if i+1<len(seq) and header(line,seq[i+1]):
            need(not files or inside)
            files+=1;inside=0;i+=2;end_old=end_new=0;continue
        m=HUNK.fullmatch(line)
        if not m:
            need(not line.strip() or line.startswith(META))
            i+=1;continue
        need(files)
        left=number(m.group(2)or '1');right=number(m.group(4)or '1')
        need(left+right>0)
        first_old=number(m[1])-int(left!=0)
        first_new=number(m[3])-int(right!=0)
        need(first_old>=end_old and first_new>=end_new)
        end_old=first_old+left;end_new=first_new+right
        history.append([files,left,right])
        hunks+=1;inside+=1;i+=1
        while left or right:
            need(i<len(seq))
            line=seq[i];i+=1
            if not line:line=' '
            sym=line[0]
            need(sym in ' +-')
            left-=sym!='+'
            right-=sym!='-'
            need(left>=0 and right>=0)
            if sym!=' ':tok.append((sym,line[1:]))
            if i<len(seq)and seq[i]==MISSING:i+=1
    need(inside and files and hunks)
    return [s for z,s in tok if z=='+'],[s for z,s in tok if z=='-'],history

def blocks(seq):
    # Consume blocks with a second cursor and compare both declared row counts
    # only once exactly the requested number of lines has been accumulated.
    starts=[i for i,s in enumerate(seq)if HUNK.fullmatch(s)]
    need(starts)
    file=0;last=0;out=[];pos=[];neg=[]
    for idx in starts:
        new=0
        need(idx>=last)
        while last<idx:
            z=seq[last]
            if last+1<idx and header(z,seq[last+1]):
                new+=1;last+=2
            else:
                need(not z.strip()or z.startswith(META))
                last+=1
        need(new<=1)
        file+=new
        need(file)
        if new:prior=[0,0]
        marks=seq[idx].split(' @@',1)[0][3:].split(' ')
        n,m=[number(q.split(',')[1])if ','in q else 1 for q in marks]
        need(n+m>0)
        for side,(tag,width)in enumerate(zip(marks,(n,m),strict=True)):
            start=number(tag[1:].split(',')[0])
            if width:
                need(start>prior[side])
                prior[side]=start+width-1
            else:
                need(start>=prior[side])
                prior[side]=start
        out.append([file,n,m])
        last=idx+1
        batch=[];consumed=0
        while consumed<n+m:
            need(last<len(seq))
            u=seq[last] or ' '
            last+=1
            need(u[0]in (' ','+','-'))
            batch.append(u)
            consumed+=2 if u.startswith(' ')else 1
            if last<len(seq)and seq[last]==MISSING:last+=1
        counts=Counter(a[0]for a in batch)
        need(counts[' ']+counts['+']==m and counts[' ']+counts['-']==n)
        pos.extend(a[1:]for a in batch if a.startswith('+'))
        neg.extend(a[1:]for a in batch if a.startswith('-'))
    need(all(not a.strip()or a.startswith(META)for a in seq[last:]))
    return pos,neg,out

def restore(b,reverse=False):
    try:
        seq,enc=lines(b)
        bug,fix,hunks=(blocks if reverse else walk)(seq)
    except Unsupported:return None,dict(unsupported=1)
    ob=changes.format_lines(bug,fix,reverse)
    assert changes.check(ob)
    return ob,dict(supported=1,files=hunks[-1][0],hunks=len(hunks),bug_lines=len(bug),fix_lines=len(fix),
        latin1=int(enc=='latin1'),same=int(ob[0]==ob[1]),empty_both=int(not ob[0]and not ob[1]),
        clip=int(max(ob[2:4])>1023),long=int(sum(ob[2:4])>700))

def dictionary(query,ref):
    # Keys for ref are already in project/id order. Layout is separate from texts.
    strings=[]
    def add(x):
        if x is None:return None
        assert changes.check(x)
        k=len(strings);strings.extend(x[:2])
        return [k,k+1,x[2],x[3]]
    active=[]
    for source,rows,flags in query:
        assert all((r is None)==(not source)for r in rows)
        active.append([add(r) for r in rows])
    past=[add(x)for x in ref]
    return strings,active,past

def check_dict(query,ref):
    values=[];active=[[] for _ in query];past=[]
    flat=[(i,r)for i,(_,rows,_)in enumerate(query)for r in rows]+[(len(query),r)for r in ref]
    for i,x in flat:
        if x is None:row=None
        else:
            assert changes.check(x)
            values+=x[:2];row=[len(values)-2,len(values)-1]+x[2:4]
        if i<len(query):active[i].append(row)
        else:past.append(row)
    return values,active,past

def demo():
    b=b'--- f\n+++ f\n@@ -2,2 +2,2 @@ c\n foo\n-fixed\n+buggy\n'
    c=b'--- f2\n+++ f2\n@@ -1 +1 @@\n--- lang\n+++ plus\n\\ No newline at end of file\n'
    d=b'--- x\n+++ x\n@@ -0,0 +1 @@\n+add\n@@ -4 +5,0 @@\n-deleted\n'
    for x in (b,c,d,b+c,b+d+c,b.replace(b'\n',b'\r\n'),b.replace(b'foo',b'')):
        assert restore(x)==restore(x,True)and restore(x)[0] is not None
    assert restore(b)[0][:2]==['buggy ','fixed ']
    assert restore(c)[0][:2]==['+ + plus ','- - lang ']
    assert restore(d)[0][:2]==['add ','deleted ']
    for y in (b+b'@@ -2,2 +13 @@\n-w\n-t\n+x\n', b.replace(b'-2,2',b'-0,2'),
              b'--- f\n+++ f\n@@ -1 +1 @@\n-f\n+b\n@@ -1 +1 @@\n-c\n+d\n'):
        assert restore(y)==restore(y,True)==(None,dict(unsupported=1))
    for x in (b'',b.replace(b'-2,2',b'-'+b'9'*5000+b',2'),b[:-9],b.replace(b'+2,2',b'+1,7'),b'Binary files x and y differ\n',b+c+b'garbage',b.replace(b'fixed',b'a\x00')):
        assert restore(x)==restore(x,True)==(None,dict(unsupported=1))
    q=[[1,[restore(b)[0],restore(c)[0]],[0,0]],[0,[None],[0,0]],[0,[],[0,0]]]
    assert dictionary(q,[restore(d)[0],None])==check_dict(q,[restore(d)[0],None])
    return True
