"""Conditional first-known-hit extrema for the fixed G136 score equation.
Inputs are one ordered risk block. The per-position static vectors use the
original millionth units. All formulae use the original final tie breaker.
"""
from bisect import bisect_left, bisect_right
from math import fsum, isfinite, log

if not __debug__:
    raise RuntimeError('assertions required')

def grid(features, weights):
    n=len(features)
    assert 1<=n<=10 and len(weights) in (2,14)
    assert all(isfinite(x) for x in weights)
    tab=[]
    for j,x in enumerate(features):
        assert len(x)==len(weights)-2 and all(type(y) is int for y in x)
        base=[-log(j+1)*weights[0]]+[a*(b/1_000_000) for a,b in zip(weights[1:-1],x,strict=True)]
        scores=[16*round(1e8*fsum(base+[abs(weights[-1])*(k/n)]))-j for k in range(1-n,n)]
        assert scores==sorted(scores)
        tab.append(tuple(scores))
    return tuple(tab)

def max_fit(limits):
    # Zero-based prefix. A tie block from i to j takes score index i+j.
    # A feasible subset remains feasible when the chosen caps get larger.
    a=sorted(limits)
    for start in range(len(a)+1):
        possible=[True]
        for j in range(len(a)-start):
            possible.append(any(possible[i] and a[start+i]>=i+j for i in range(j+1)))
        if possible[-1]:
            return len(a)-start
    raise AssertionError('empty set fits')

def bounds(tab, target):
    assert len(tab)==len(target) and any(target)
    good=[x for x,t in zip(tab,target,strict=True) if t]
    others=[x for x,t in zip(tab,target,strict=True) if not t]
    if not others:
        return 1,1
    best=max(row[-1] for row in good)
    low=1+len(others)-max_fit([bisect_left(row,best)-1 for row in others])
    values=sorted({v for row in good for v in row})
    a,b=-1,len(values)-1
    while b-a>1:
        m=(a+b)//2
        caps=[bisect_right(row,values[m])-1 for row in good]
        if max_fit(caps)==len(good):
            b=m
        else:
            a=m
    # For the worst possible first hit, every non-target assigned to a high
    # semantic slot must outrank the *highest* final score among the positives.
    high=1+max_fit([len(row)-1-bisect_right(row,values[b]) for row in others])
    assert 1<=low<=high<=1+len(others)
    return low,high

def muted(tab):
    return sorted(range(len(tab)),key=lambda j:-tab[j][len(tab)-1])
