"""G201. Rebuild pool coordinates and pre-execution orders from integers.
Public dependency modules: G195_FUSION and G198_DIVERSITY.
The data structure for a pool is [slots, family]. No strings are needed.
"""
from collections import Counter
import G195_FUSION as original
import G198_DIVERSITY as lexical
if not __debug__:raise RuntimeError('assertions required')

SIZES=(488,90,162)
NAMES=('defects4j','gitbugjava','humanevaljava')
COLUMNS=('fft','lora','base')
ARMS=(*original.ARMS,'T0','D0','TD')

def walk(v):
    if type(v)is int:assert 0<=v<30
    else:
        assert type(v)is list
        for a in v:walk(a)

def coordinates(point,counts):
    assert type(point)is list and len(point)==2
    walk(point)
    slots,family=point
    assert len(counts)==3 and all(type(c)is int and c in (0,10) for c in counts)
    n=len(slots)
    assert len(family)==n<=30
    for i,f in enumerate(family):
        assert 0<=f<=i and family[f]==f
    arrays=[[-1]*size for size in counts]
    for i,seq in enumerate(slots):
        assert 1<=len(seq)<=3 and len({p[0]for p in seq})==len(seq)
        for c,j in seq:
            assert 0<=c<3 and 0<=j<counts[c] and arrays[c][j]==-1
            arrays[c][j]=i
    assert all(-1 not in a and len(a)==len(set(a))for a in arrays)
    rebuilt=[]
    for j in range(10):
        for c,seq in enumerate(arrays):
            if not seq:continue
            idx=seq[j]
            if idx==len(rebuilt):rebuilt.append([])
            assert idx<len(rebuilt)
            rebuilt[idx].append([c,j])
    assert slots==rebuilt
    return arrays

def recover(point,sources):
    assert len(sources)==3
    assert all(q[1:4]==sources[0][1:4]for q in sources)
    assert all(len(q)==8 and len(q[5])==len(q[6])==len(q[7])for q in sources)
    slots,family=point
    inverse=coordinates(point,[len(q[5])for q in sources])
    parent=next((q[4]for q in sources if q[5]),[])
    assert all(q[4]==parent for q in sources if q[5])
    side=[];raw=[]
    for q in sources:
        checks=[]
        for i,(info,risk,x) in enumerate(zip(*q[5:],strict=True)):
            w,dist,same,count,first=info
            assert first==i+1 and 1<=count<=10 and same in (0,1) and risk in (0,1)
            assert (w is None)==(dist is None)==(x is None)==(not parent)
            if parent:
                assert len(x)==12 and all(type(t)is int and abs(t)<=10**6 for t in x)
            else:assert not same and not risk
            checks.append([int(same),int(risk)])
        side.append(checks)
    base=original.orders([[str(j)for j in col]for col in inverse],side)
    assert base['slots']==slots
    flags=base['groups']
    for seq in slots:
        v=[(sources[c][5][j][:3],sources[c][6][j]) for c,j in seq]
        assert all(t==v[0]for t in v)
        x=[sources[c][7][j] for c,j in seq]
        sums=[sum(col)for col in zip(*x,strict=True)]if parent else None
        raw.append([v[0][0][0],sums])
    ext=lexical.derive(slots,flags,family)
    baseline=base['orders']
    assert baseline['R0']==ext['R0']
    baseline.update(ext)
    assert set(baseline)==set(ARMS)
    return dict(groups=flags,orders=baseline,raw=raw)

def recover_all(mask,table):
    assert type(table)is list and list(map(len,table))==list(SIZES)
    assert set(mask)=={n+'_'+k for n in NAMES for k in COLUMNS}
    out={};total=Counter()
    for d,pools in zip(NAMES,table,strict=True):
        cols=[mask[d+'_'+k]for k in COLUMNS]
        rows=out[d]=[]
        for pin,record in zip(pools,zip(*cols,strict=True),strict=True):
            raw=recover(pin,record)
            rows.append(raw)
            total.update(pools=1,nonempty=int(bool(pin[0])),merged=len(pin[0]),
                         slots=sum(map(len,pin[0])),configs=sum(bool(q[5])for q in record))
    assert total==Counter(pools=740,nonempty=730,merged=18441,slots=21790,configs=2179)
    return out

def example():
    assert coordinates([[],[]],[0,0,0])==[[],[],[]]
    slots=[[[0,j],[2,j]]for j in range(10)]
    family=[0,0]+list(range(2,10))
    point=[slots,family]
    assert coordinates(point,[10,0,10])==[list(range(10)),[],list(range(10))]
    def row(n,a,ok=True):
        return [None,0,0,0,[0]if ok else [],
                [[i if ok else None,1 if ok else None,0,1,i+1]for i in range(n)],
                [0]*n,[[a]*12 if ok else None for i in range(n)]]
    p=[row(10,1),row(0,0),row(10,-3)]
    output=recover(point,p)
    assert output['orders']['TD'][:2]==[0,2]and output['raw'][0]==[0,[-2]*12]
    missing=recover(point,[row(10,0,False),row(0,0,False),row(10,4,False)])
    assert missing['raw']==[[None,None]]*10
    for invalid in [[slots[::-1],family],[slots,[10]*10],[slots,[0,1,True]+[0]*7],
                    [slots[:9]+[[[0,9],[2,10]]],family],[slots,[1]*10]]:
        try:recover(invalid,p)
        except AssertionError:continue
        raise ValueError('invalid position accepted')
    return True
if __name__=='__main__':print(example())
