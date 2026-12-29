"""Public evidence rules for the same-defect, identical-string union in G196.
Requires Python 3.10+ (standard library). Never execute received code.
The caller supplies arrays of *already adjudicated* grades: a=auto, s=semantic
positive, n=overfit, u=undecided pass, f=execution not passed, m=missing.
x denotes a conflict. Positions are zero based, in FFT, LoRA, Base order.
"""
from collections import Counter
if not __debug__:raise RuntimeError('assertions required')
def state(chars):
    kinds=set(chars)
    assert kinds and kinds<=set('masunf')
    if kinds=={'m'}:return 'mm'
    if 'f'in kinds:
        if kinds-set('fm'):return 'xx'
        return 'ff' if 'm'not in kinds else 'fm'
    if ('s'in kinds or 'a'in kinds)and 'n'in kinds:return 'xx'
    main=next(x for x in 'asnu'if x in kinds)
    strict=main if kinds<=set('as')or kinds=={'n'}else ('m'if'm'in kinds else'u')
    return main+strict

def alternative(chars):
    w=chars.count('m');bad=chars.count('f')
    known=chars.count('s')+chars.count('a')
    negative=chars.count('n')
    size=len(chars)
    if size==w:return 'mm'
    if bad>0 and w+bad!=size or negative and known:return 'xx'
    if bad:base='f'
    elif known:base='a'if chars.count('a')else's'
    elif negative:base='n'
    else:base='u'
    unanimous=known==size or bad==size or negative==size
    return base+(base if unanimous else 'm'if w else 'u')
def synthetic():
    import itertools
    for n in (1,2,3):
        for labels in itertools.product('masunf',repeat=n):
            assert state(labels)==alternative(labels)
            assert state(labels)==state(labels[::-1])
    for code,answer in {'af':'xx','msu':'sm','au':'au','sn':'xx','un':'nu','mm':'mm','mf':'fm','as':'aa','amn':'xx','fmm':'fm','usu':'su'}.items():
        assert state(code)==answer


def measures(merged):
    d=Counter(merged)
    n=d['a']+d['s'];pass_n=n+d['n']+d['u']
    neg=d['f']+d['n']
    d.update(defects=1,items=len(merged),with_code=int(bool(merged)),with_target=int(n>0),
         targets=n,with_auto=int('a'in merged),with_pass=int(pass_n>0),passed=pass_n,
         opposite=int(bool(n*neg)),pairs=n*neg,both_pass=int(bool(n*d['n'])),pass_pairs=n*d['n'])
    return d



def combine(slots,grades):
    assert len(grades)==3
    assert sorted((c,j)for seq in slots for c,j in seq)==[(c,j)for c,g in enumerate(grades)for j in range(len(g))]
    outputs=[]
    for seq in slots:
        assert 1<=len(seq)==len({c for c,j in seq})<=3
        chars=[grades[c][j]for c,j in seq]
        assert all(type(v)is str and len(v)==1 for v in chars)
        answer=state(chars)
        assert alternative(chars)==answer
        outputs.append(answer)
    return tuple(''.join(x[k] for x in outputs)for k in (0,1))

def exercise():
    synthetic()
    slots=[[[0,0],[1,0]],[[0,1]],[[1,1],[2,0]],[[2,1]]]
    a,b=combine(slots,['sf','uu','na'])
    assert (a,b)==('sfna','ufua')
    assert measures(a)['pass_pairs']==2 and measures(b)['opposite']==1
    assert combine([],['','',''])==('','')
    return True
if __name__=='__main__':print(exercise())
