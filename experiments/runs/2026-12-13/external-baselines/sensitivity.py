"""Exploratory tie and coverage sensitivities, added after the primary ranking report."""
from expdata import *
from itertools import groupby
from report import interval
import csv

def first_expected(pre,n,k):
    # In a uniformly ordered tie with k positives out of n, the first positive
    # can occupy local positions 1 through n-k+1.
    denom=math.comb(n,k)
    values={pre+i:math.comb(n-i,k-1)/denom for i in range(1,n-k+2)}
    assert abs(sum(values.values())-1)<1e-10
    return [sum(v/j for j,v in values.items()),sum(v for j,v in values.items() if j==1),sum(v for j,v in values.items() if j<=5)]

def evaluate(group,m):
    def valid(x):return x['scores'][m] is not None
    def key(x):return (not valid(x),-(x['scores'][m] if valid(x) else x['scores']['generation']))
    a=sorted(group,key=lambda x:(key(x),x['id']))
    actual=next(i+1 for i,x in enumerate(a) if x['correct']==1)
    prev=0
    for _,part in groupby(a,key):
        block=list(part);k=sum(r['correct']==1 for r in block)
        if k:
            value,one,five=first_expected(prev,len(block),k)
            return dict(original=1/actual,expected=value,expected_top1=one,expected_top5=five,ambiguous=int(len(block)>k))
        prev+=len(block)
    raise ValueError(m)

def run():
    folder=HERE/'historical';out=HERE/'publication/historical'
    raw=[r for r in lines(folder/'rank-inputs.jsonl') if r['part']=='target']
    summary=read(folder/'results.json')
    assert len(raw)==4493
    names=[m for m,x in summary['full']['arms'].items() if x['valid']]
    assert all(x['scores']['apostle_strict'] is None for x in raw)
    shared=[x for x in raw if all(x['scores'][m] is not None for m in names)]
    audit={'note':'Post hoc. Ties sampled analytically, after preserving support-first ordering. Report primary deterministic results separately.'}
    for key,data in [('full',raw),('shared',shared)]:
        bugs=groups(data)
        eligible=sorted(b for b,v in bugs.items() if any(x['correct']==1 for x in v))
        metrics={}
        for m in names:
            arr=[evaluate(bugs[b],m) for b in eligible]
            v={k:float(sum(a[k] for a in arr)) for k in arr[0]}
            v['original']/=len(arr);v['expected']/=len(arr)
            assert math.isclose(v['original'],summary[key]['arms'][m]['mrr'])
            metrics[m]=v
        audit[key]=dict(candidates=len(data),repairable=len(eligible),by_method=metrics)
    rows=lines(folder/'by-defect.jsonl')
    profiles=collections.defaultdict(dict)
    for r in rows:
        if r['scope']=='full':profiles[r['method']][r['defect']]=r
    contrasts={}
    for a,b in [('multi','entropy'),('multi','light'),('multi','ods'),('multi','apostle_top5'),('multi','compass_full'),('multi','light_compass406'),('gate_cost','gate_compass406_cost'),('thesis_full','entropy')]:
        if b not in names:continue
        contrasts[a+'__minus__'+b]=interval([profiles[a][k]['hit180']-profiles[b][k]['hit180'] for k in sorted(profiles[a])])
    audit['exploratory_180s_differences_over_197']=contrasts
    audit['ranking_input_sha256']=sha(folder/'rank-inputs.jsonl')
    save(out/'sensitivity.json',audit)
    print('Verified',len(names),'arms',audit['full']['by_method']['ods'])
if __name__=='__main__':
    assert first_expected(0,2,1)==[.75,.5,1.]
    assert first_expected(0,5,5)==[1.,1.,1.]
    assert math.isclose(first_expected(2,3,2)[0],(1/3*2+1/4)/3)
    run()
