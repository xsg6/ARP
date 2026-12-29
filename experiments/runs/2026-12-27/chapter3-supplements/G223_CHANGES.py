"""G223: represent changed lines without using execution outcomes.

The separation of uppercase letters, digits and punctuation follows the
APOSTLE configuration cited in G222. Both routes keep line delimiters.
"""
from difflib import SequenceMatcher
import re
from collections import Counter

def split_lines(before,after,rev=False):
    a,b=before.splitlines(),after.splitlines()
    s=SequenceMatcher(None,a,b,autojunk=False)
    if rev:
        old=list(range(len(a)));new=list(range(len(b)))
        for block in s.get_matching_blocks():
            left,right,n=block
            assert a[left:left+n]==b[right:right+n]
            old[left:left+n]=[None]*n
            new[right:right+n]=[None]*n
        return [a[i]for i in old if i is not None],[b[j]for j in new if j is not None]
    lost=[];gained=[]
    for act,i,k,j,l in s.get_opcodes():
        if act=='equal':
            assert a[i:k]==b[j:l]
            continue
        assert act in ('delete','insert','replace')
        lost.extend(a[i:k]);gained.extend(b[j:l])
    return lost,gained

def tokens(text):
    # Independent one-pass scanner for the second route.
    fragment=''
    for ch in text:
        if not (ch.isalnum() or ch=='_'):
            if fragment:yield fragment
            fragment=''
            if not ch.isspace():yield ch
        else:
            if fragment and ('A'<=ch<='Z'or'0'<=ch<='9'):
                yield fragment
                fragment=''
            fragment+=ch
    if fragment:yield fragment

def words(lines,rev=False):
    seq=[]
    for line in lines:
        x=line.strip()
        if not x or x.startswith('//'):continue
        if rev:seq.extend(tokens(x))
        else:
            for word in re.split(r'([^\w_])',x):
                if not word.strip():continue
                seq.extend(t for t in re.split('(?=[A-Z0-9])',word)if t)
    if rev:return ''.join(t+' 'for t in seq)
    return ' '.join(seq)+' ' if seq else ''

def format_lines(old,new,rev=False):
    a=words(old,rev);b=words(new,rev)
    return [a[:1023],b[:1023],len(a),len(b),int(a==b)]

def prepare(before,after,rev=False):
    return format_lines(*split_lines(before,after,rev),rev)

def check(data):
    a,b,n,m,same=data
    assert type(a)is str and type(b)is str and len(a)==min(1023,n)and len(b)==min(1023,m)
    assert all(type(t)is int and t>=0 for t in (n,m,same)) and same<=1
    assert not same or (n==m and a==b)
    if max(n,m)<=1023:assert same==int(a==b)
    for s,l in ((a,n),(b,m)):
        assert all(ch==' 'or not ch.isspace()for ch in s)
        assert '  'not in s and not s.startswith(' ')
        if l<=1023 and s:assert s.endswith(' ')
    return True

def tally(rows):
    x=Counter()
    for active,patches,flags in rows:
        x['assigned']+=1
        x['pools']+=bool(patches)
        x['no_source_pools']+=bool(patches) and not active
        x['candidates']+=len(patches)
        x['fallback_source_clean']+=int(flags[0])
        x['fallback_candidate_clean']+=int(flags[1])
        for item in patches:
            if not active:
                assert item is None
                x['no_source']+=1
                continue
            assert check(item)
            a,b,n,m,equal=item
            x['empty_both']+=int(n==m==0)
            x['same_nonempty_after_clip']+=int(a==b and bool(a))
            x['same_nonempty_before_clip']+=int(equal and n>0)
            x['same']+=equal
            x['collapse']+=int(not equal and a==b)
            x['distinct']+=int(a!=b)
            x['empty_old']+=int(not a)
            x['empty_new']+=int(not b)
            x['long']+=int(n+m>700)
            x['clip_old']+=int(n>1023)
            x['clip_new']+=int(m>1023)
            x['clip']+=int(max(n,m)>1023)
    assert x['same']+x['collapse']+x['distinct']+x['no_source']==x['candidates']
    assert x['empty_both']+x['same_nonempty_after_clip']+x['distinct']+x['no_source']==x['candidates']
    assert x['empty_both']+x['same_nonempty_before_clip']==x['same']
    assert x['same_nonempty_before_clip']+x['collapse']==x['same_nonempty_after_clip']
    return dict(x)

def demo():
    q='abcFoo_Ä77 + Δx1.t() ;'
    for rev in (False,True):
        assert words([q,'// skipped','   ','{}'],rev)=='abc Foo_Ä 7 7 + Δx 1 . t ( ) ; { } '
        assert prepare('a\nc\nx\nc','a\nb\nx\nc',rev)==['c ','b ',2,2,0]
        assert prepare('p','p',rev)==['','',0,0,1]
        r=prepare('x'*1100+'z','x'*1100+'t',rev)
        assert r[:2]==['x'*1023]*2 and r[2:]==[1102,1102,0] and check(r)
        assert prepare('a\nb\nc','a\nc',rev)==['b ','',2,0,0]
        assert prepare('x','z\nx',rev)==['','z ',0,2,0]
    assert tally([(0,[None],[0,0]),(1,[r],[0,0])])['collapse']==1
    for rev in (False,True):
        items=[prepare('a+b','a + b',rev),prepare('x','x',rev),prepare('q','x',rev),r]
        x=tally([(1,items,[0,0]),(0,[None],[0,0])])
        assert x['same']==2 and x['empty_both']==1 and x['same_nonempty_before_clip']==1
        assert x['same_nonempty_after_clip']==2 and x['collapse']==x['distinct']==x['no_source']==1
    return True
