"""Reconstruct four-source features and every prediction-only control.
Python 3.10+, dependency: G210_FUSION. All coordinates are integers.
A record has R row number (1-based or zero), status, two origin class
numbers per source, slot lists and family representatives (0-based).
Input per source: [origin fingerprints or None, description, flags, vectors].
"""
from collections import Counter
import G210_FUSION as fusion
if not __debug__:raise RuntimeError("assertions required")
NAMES=('defects4j','gitbugjava','humanevaljava')
SIZES=(488,90,162)
R_SIZES=(480,84,162)
COLS=('fft','lora','base')

def bounded(x):
    if type(x)is int:assert 0<=x<=2960
    else:
        assert type(x)is list
        for v in x:bounded(v)

def classes(data,reverse=False):
    assert all(len(r)in (0,2)for r in data)
    result=[[0,0]for _ in data]
    for j in (0,1):
        first={}
        if reverse:
            for i in range(len(data)-1,-1,-1):
                if data[i]:first[data[i][j]]=i+1
        for i,x in enumerate(data):
            if x:result[i][j]=first.setdefault(x[j],i+1)
    return result

def validate_classes(pairs,signs):
    assert len(pairs)==len(signs)
    bounded(pairs)
    for j in range(2):
        first={};seen={}
        for i,(k,src) in enumerate(zip(pairs,signs,strict=True),1):
            assert len(k)==2 and (k[0]==0)==(k[1]==0)
            n=k[j]
            if n:assert n<=i and pairs[n-1][j]==n
            if src is None:continue
            assert (len(src)==2 and n)or(not src and not n)
            if n:
                assert first.setdefault(src[j],n)==n
                assert seen.setdefault(n,src[j])==src[j]
    return True

def indices(slots,family,sizes):
    assert len(slots)==len(family)<=40
    assert len(sizes)==4 and all(t in (0,10)for t in sizes)
    res=[[-1]*n for n in sizes]
    for i,(row,f)in enumerate(zip(slots,family,strict=True)):
        assert row and 0<=f<=i and family[f]==f
        for c,r in row:
            assert 0<=c<4 and 0<=r<sizes[c]and res[c][r]==-1
            res[c][r]=i
    assert all(-1 not in col for col in res)
    rebuilt=[]
    for p in range(10):
        for c,col in enumerate(res):
            if not col:continue
            i=col[p]
            if i==len(rebuilt):rebuilt.append([])
            assert i<len(rebuilt)
            rebuilt[i].append([c,p])
    assert slots==rebuilt
    return res

def recover(point,sources,reverse=False):
    bounded(point)
    row,status,orig,slots,fam=point
    assert len(orig)==len(sources)==4 and status in range(7)
    sizes=[len(s[1])for s in sources]
    assert all(t in (0,10)for t in sizes)
    assert bool(row)==bool(sizes[0])
    a,b=bool(row),bool(sum(sizes[1:]))
    assert status in ((3,4,5,6) if a and b else (1,) if a else (2,) if b else (0,))
    if status in (3,4):sizes[0]=0
    inv=indices(slots,fam,sizes)
    active=[pair for pair,n in zip(orig,sizes,strict=True)if n]
    assert all(s==active[0]for s in active)
    if status in (5,6):assert active[0][0]
    flags=[]
    for c,(o,q,b,x)in enumerate(sources):
        assert len(q)==len(b)==len(x)
        assert len(orig[c])==2 and bool(orig[c][0])==bool(orig[c][1])
        if o is not None:assert bool(orig[c][0])==bool(o)
        vals=[]
        for j,(desc,r,t)in enumerate(zip(q,b,x,strict=True)):
            w,d,un,count,first=desc
            assert (w is None)==(d is None)==(t is None)==(not orig[c][0])
            assert r in (0,1)and un in (0,1)and 1<=count<=10
            assert 1<=first<=j+1 and desc==q[first-1]and r==b[first-1]and t==x[first-1]
            if t is not None:assert len(t)==12 and all(type(v)is int and abs(v)<=1000000 for v in t)
            else:assert not un and not r
            if sizes[c]:
                assert first==inv[c].index(inv[c][j])+1
                vals.append([int(un),int(r)])
        flags.append(vals)
    streams=[[str(i)for i in col]for col in inv]
    families={str(i):f for i,f in enumerate(fam)}
    rec=(fusion.independent if reverse else fusion.fuse)(streams,flags,families)
    assert rec["slots"]==slots and rec["family"]==fam
    raw=[]
    for i,appear in enumerate(slots):
        # One contribution per configuration that generated the code.
        refs=[(c,j)for c,j in appear if j==inv[c].index(i)]
        if reverse:refs=[(c,seq.index(i))for c,seq in enumerate(inv)if i in seq]
        assert len(refs)==len(set(c for c,_ in appear))>0
        w={sources[c][1][j][0]for c,j in appear}
        assert len(w)==1
        window=w.pop()
        if window is None:sums=None
        elif reverse:sums=[sum(sources[c][3][j][t]for c,j in refs)for t in range(12)]
        else:sums=list(map(sum,zip(*(sources[c][3][j]for c,j in refs),strict=True)))
        raw.append([window,sums])
    return dict(rec,raw=raw)

def rebuild(table,mask,repairs,reverse=False):
    bounded(table)
    assert tuple(map(len,table))==SIZES and set(repairs)==set(NAMES)
    assert set(mask)=={d+"_"+c for d in NAMES for c in COLS}
    output={};allclasses=[];signatures=[];info=Counter()
    for d,n,items in zip(NAMES,R_SIZES,table,strict=True):
        rows=output[d]=[]
        assert sorted(pt[0]for pt in items if pt[0])==list(range(1,n+1))and len(repairs[d])==n
        cols=[mask[d+"_"+cfg]for cfg in COLS]
        for pt,*group in zip(items,*cols,strict=True):
            ref,status,orig,slots,fam=pt
            assert all(q[1:4]==group[0][1:4]and len(q)==8 for q in group)
            if ref:
                k,p,o,desc,flag,x=repairs[d][ref-1]
                assert (k is None or k==group[0][1])and p==group[0][3]and len(desc)==10
                r=[o,desc,flag,x]
            else:r=[[],[],[],[]]
            src=[r]+[q[4:]for q in group]
            z=recover(pt,src,reverse)
            rows.append(z)
            allclasses.extend(orig)
            signatures.extend(q[0]for q in src)
            info.update(assigned=1,nonempty=int(bool(slots)),positions=sum(map(len,slots)),unique=len(slots),
                        groups=len(set(fam)),orders=len(z["orders"])*int(bool(slots)),
                        windows=sum(t[0]is not None for t in z['raw']))
    assert len(allclasses)==2960 and validate_classes(allclasses,signatures)
    assert [info[k]for k in ('assigned','nonempty','positions','unique','groups','orders')]==[740,735,28260,24909,17088,9555]
    info.update(word_classes=len({k for k,_ in allclasses if k}),literal_classes=len({k for _,k in allclasses if k}))
    return output,dict(info)

def example():
    from copy import deepcopy
    a=[['a','x'],['a','y'],[],['b','y']]
    assert classes(a)==classes(a,True)==[[1,1],[1,2],[0,0],[4,2]]
    assert validate_classes(classes(a),a)
    empty=[[],[],[],[]]
    assert not recover([0,0,[[0,0]]*4,[],[]],[empty]*4)['slots']
    def col(coords,t):
        return [['a','x'],[[i,1,0,1,coords.index(i)+1] for i in coords],[0]*10,[[t]*12 for _ in coords]]
    u=[0,0]+list(range(2,10));v=list(range(10))
    sl=[[[0,0],[1,0],[0,1]],[[1,1]]]+[[[0,k],[1,k]]for k in range(2,10)]
    pt=[1,5,[[1,1],[1,1],[0,0],[0,0]],sl,v]
    q=[col(u,1),col(v,-3),empty,empty]
    z=recover(pt,q)
    assert z==recover(pt,q,True)and z['raw'][0]==[0,[-2]*12]
    sl=[[[1,i]]for i in range(10)]
    assert recover([1,3,[[1,1],[2,2],[0,0],[0,0]],sl,v],q)['raw'][0]==[0,[-3]*12]
    blank=[[],[[None,None,0,1,i+1]for i in v],[0]*10,[None]*10]
    assert recover([0,2,[[0,0]]*4,sl,v],[empty,blank,empty,empty])['raw']==[[None,None]]*10
    for k in range(5):
        bad=deepcopy(pt)
        if k==0:bad[3][-1][-1][1]=10
        if k==1:bad[3][0].pop()
        if k==2:bad[4][1]=True
        if k==3:bad[4][-1]=-1
        if k==4:bad[2][0]=[2,2]
        try:recover(bad,q)
        except AssertionError:continue
        raise ValueError("malformed input accepted")
    try:validate_classes([[2,2],[2,2]],a[:2])
    except AssertionError:return True
    raise ValueError("invalid classes")
if __name__=="__main__":print(example())
