"""Unsupervised fusion of up to three ordered candidate lists.
Inputs in priority order FFT, LoRA and Base. Strings are compared exactly.
The caller supplies one pair of binary, pre-execution risk flags per occurrence.
No patch execution. Returns zero-based positions only.
"""
from fractions import Fraction

PRIORITY=('FFT','LoRA','Base')
ARMS=('B','V','I','R','B0','V0','I0','R0',*PRIORITY)

def require(expr):
    if not expr:raise ValueError('inconsistent candidates or order')

def orders(blocks,groups):
    require(len(blocks)==len(groups)==3)
    for seq,risk in zip(blocks,groups,strict=True):
        require(len(seq)==len(risk)<=10 and len(set(seq))==len(seq))
        require(all(type(k)is str for k in seq))
        require(all(len(g)==2 and all(type(x)is int and x in (0,1) for x in g) for g in risk))
    index={}
    occurrences=[];tags=[]
    for rank in range(10):
        for cfg,seq in enumerate(blocks):
            if rank>=len(seq):continue
            text=seq[rank];risk=list(groups[cfg][rank])
            if text not in index:
                index[text]=len(index)
                tags.append(risk);occurrences.append([])
            pos=index[text]
            require(tags[pos]==risk)
            occurrences[pos].append([cfg,rank])
    n=len(index);result={}
    for arm in ('B','V','I','R'):
        weights=[]
        for slots in occurrences:
            if arm=='B':score=0
            elif arm=='V':score=len(slots)
            else:
                offset=60 if arm=='R' else 0
                score=sum(Fraction(1,offset+j+1)for _,j in slots)
            weights.append(score)
        result[arm]=sorted(range(n),key=lambda i:(-weights[i],i))
        result[arm+'0']=sorted(result[arm],key=lambda i:tags[i])
    for first,arm in enumerate(PRIORITY):
        source=[first]+[c for c in range(3)if c!=first]
        result[arm]=list(dict.fromkeys(index[x]for c in source for x in blocks[c]))
    require(set(result)==set(ARMS))
    require(all(sorted(row)==list(range(n))for row in result.values()))
    return dict(groups=tags,slots=occurrences,orders=result)

def examples():
    empty=orders([[],[],[]],[[],[],[]])
    require(all(not x for x in empty['orders'].values()))
    demo=orders([['x','q','z'],['r','q'],['e','z','x']],
                [[[1,0],[0,0],[0,1]],[[0,0],[0,0]],[[0,0],[0,1],[1,0]]])
    require(demo['slots']==[[[0,0],[2,2]],[[1,0]],[[2,0]],[[0,1],[1,1]],[[2,1],[0,2]]])
    require(demo['orders']['B']==[0,1,2,3,4]and demo['orders']['R']==[0,3,4,1,2])
    require(demo['orders']['B0']==[1,2,3,4,0]and demo['orders']['R0']==[3,1,2,4,0])
    require(demo['orders']['Base']==[2,4,0,3,1])
    require(demo['orders']['LoRA']==[1,3,0,4,2])
    require(orders([[''],[' '],['']],[[[0,0]]]*3)['slots']==[[[0,0],[2,0]],[[1,0]]])
    for seq,g in [([['a','a'],[],[]],[[[0,0],[0,0]],[],[]]),
                  ([['b'],[],['b']],[[[0,1]],[],[[0,0]]])]:
        try:orders(seq,g)
        except ValueError:continue
        raise ValueError('invalid example accepted')
    return demo

if __name__=='__main__':
    import json
    print(json.dumps(examples(),sort_keys=True))
