"""Defects4J trigger retrieval. Consumes only method locations, folds and encoder output."""
import math,heapq
from collections import Counter,defaultdict
import numpy as np

SCOPES=('permitted','permitted_different','expanded','expanded_different')
THRESHOLD=0.8

def permit_sets(keys,home,folds,alt=False):
    allowed={}
    assert len(set(keys))==len(keys)
    holds=set()
    for v in folds:
        held=v['held'];assert held not in holds
        holds.add(held)
        for k in ['test','excluded','conflict','permission']:
            seq=v[k]
            assert seq==sorted(set(seq)) and all(type(i)is int and 0<=i<len(keys)for i in seq)
        assert sorted(v['excluded']+v['permission']+v['conflict'])==list(range(len(keys)))
        assert v['excluded']==v['test']==[i for i,x in enumerate(keys)if home[x]==held]
        if alt:
            pool=frozenset(x for i,x in enumerate(keys)if home[x]!=held and i not in v['conflict'])
        else:pool=frozenset(keys[i]for i in v['permission'])
        assert not any(home[y]==held for y in pool)
        for i in v['test']:
            x=keys[i]
            assert x not in allowed
            allowed[x]=pool
    assert set(keys)==set(allowed)and holds==set(map(home.__getitem__,keys))
    return allowed

def normalize(a):
    assert a.ndim==2 and np.isfinite(a).all()
    x=np.asarray(a,dtype=np.float64)
    for row in x:
        z=math.sqrt(math.fsum(float(v)**2 for v in row))
        assert z>0. and math.isfinite(z)
        row/=z
    return x

def exact(u,v):
    return 1/(1+math.sqrt(math.fsum(x*x for x in (u-v).tolist())))

def neighbors(pool,dist,unit,idx,target,checked,alt):
    if not len(pool):return []
    # Include all ties and recompute all contenders with a fixed reduction.
    k=min(5,len(pool))
    if alt:
        threshold=max(heapq.nsmallest(k,(dist[i]for i in pool)))
        candidates=[i for i in pool if dist[i]<=threshold+1e-11]
    else:
        d=dist[pool]
        threshold=np.partition(d,k-1)[k-1]
        candidates=np.asarray(pool)[d<=threshold+1e-11].tolist()
    for j in candidates:
        if j not in checked:
            value=exact(unit[target],unit[idx[j]])
            assert 0<value<=1 and abs(value-(1/(1+dist[j])))<1e-12
            checked[j]=value
    if alt:
        ranked=heapq.nsmallest(k,((-checked[i],i)for i in candidates))
        ans=[[int(i),-score]for score,i in ranked]
    else:
        order=sorted(candidates,key=lambda i:(-checked[i],i))
        ans=[[int(i),checked[i]]for i in order[:k]]
    assert len(ans)==k
    return ans

def one(idx,unit,pos,query,home,permitted,reverse,pause):
    corpus=unit[idx]
    group=defaultdict(list)
    for i,key in enumerate(pos):group[key].append(i)
    outputs={s:[[]for _ in query]for s in SCOPES}
    for b,key in enumerate(query):
        if b%12==0:pause()
        all_other=[i for i,x in enumerate(pos)if home[x]!=home[key]]
        main=[i for i,x in enumerate(pos)if x in permitted[key]]
        assert set(main)<=set(all_other)
        for entry in group[key]:
            target=idx[entry]
            diff=corpus-unit[target]
            if reverse:
                dist=np.sqrt(np.einsum('ij,ij->i',diff,diff))
            else:
                dist=np.linalg.norm(diff,axis=1)
            cache={}
            for scope in SCOPES:
                cross=scope.startswith('expanded')
                unique=scope.endswith('_different')
                if reverse:
                    pool=[i for i,x in enumerate(pos)
                          if (home[x]!=home[key]if cross else x in permitted[key])
                          and (not unique or idx[i]!=target)]
                else:
                    base=all_other if cross else main
                    pool=[j for j in base if idx[j]!=target] if unique else base
                selected=neighbors(pool,dist,unit,idx,target,cache,reverse)
                assert all(home[pos[j]]!=home[key]for j,_ in selected)
                outputs[scope][b].append([entry,selected])
    return outputs

def top(a,threshold):
    return [j for j,w in a if w>=threshold]

def counts(seq,positions,threshold,rev):
    if rev:
        rows=[(bug,k,i) for bug,grp in enumerate(seq) for k,rec in grp for i,p in rec if p>=threshold]
        return dict(assigned=len(seq),available=len([x for x in seq if x]),queries=sum(map(len,seq)),
                    matched=len({b for b,k,i in rows}),tests=len({k for b,k,i in rows}),links=len(rows),
                    references=len({positions[i]for b,k,i in rows}),historical_tests=len({i for b,k,i in rows}))
    have=matched=tests=queries=links=0;refs=set();tests_seen=set()
    for group in seq:
        have+=bool(group)
        found=False
        for k,rec in group:
            queries+=1
            hits=top(rec,threshold)
            found=found or bool(hits)
            tests+=bool(hits);links+=len(hits)
            for j in hits:refs.add(positions[j]);tests_seen.add(j)
        matched+=found
    return dict(assigned=len(seq),available=have,queries=queries,matched=matched,tests=tests,
                links=links,references=len(refs),historical_tests=len(tests_seen))

def compare(a,b):
    tests=changed=diff=rank=switched=flip=ties=0
    for g,h in zip(a,b,strict=True):
        left=right=False
        for (i,m),(j,q)in zip(g,h,strict=True):
            assert i==j and len(m)==len(q)
            tests+=1
            x=top(m,THRESHOLD);y=top(q,THRESHOLD)
            left|=bool(x);right|=bool(y)
            switched+=bool(x)!=bool(y)
            changed+=x!=y
            diff+=set(top(m,0))!=set(top(q,0))
            rank+=top(m,0)!=top(q,0)
            ties+=int(len({score for _,score in m})<len(m))
        flip+=left!=right
    return dict(tests=tests,threshold_order=changed,five_set=diff,five_order=rank,
                threshold_support=switched,bug_support=flip,top_with_tie=ties)

def evaluate(main,single,index,locations,roster,homes,folds,reverse=False,pause=lambda:None,capture=None):
    assert len(locations)==len(index)>0 and all(k in homes for k in locations+roster)
    assert main.shape==single.shape and set(index)==set(range(main.shape[0]))
    permit=permit_sets(roster,homes,folds,reverse)
    assert len(permit)==len(roster)
    results=[]
    for x in (main,single):
        unit=normalize(x.copy())
        results.append(one(index,unit,locations,roster,homes,permit,reverse,pause))
    full,check=results
    if capture is not None:capture(results)
    summary={}
    for scope in SCOPES:
        left,right=full[scope],check[scope]
        record=dict(primary=counts(left,locations,THRESHOLD,reverse),
                    relaxed=counts(left,locations,0,reverse),
                    single=counts(right,locations,THRESHOLD,reverse),
                    changes=compare(left,right))
        summary[scope]=record
        for k in ('matched','tests','links'):
            assert record['primary'][k]<=record['relaxed'][k]
    for k in ('primary','relaxed','single'):
        for j in ('matched','tests','links'):
            p,q,x,y=(summary[t][k][j] for t in SCOPES)
            assert q<=p<=x and q<=y<=x
    return full['permitted'],summary

def demo():
    keys=list('XYZ')
    home=dict(X='x',Y='y',Z='z',A='a')
    folds=[]
    for i,b in enumerate(keys):
        folds.append(dict(held=home[b],test=[i],excluded=[i],permission=[j for j in range(3)if j!=i],conflict=[]))
    data=np.array([[1.,0.],[0.,1.],[-1.,0.]],dtype='<f4')
    where=['X']+['Y']*6+['A']
    ix=[0,0,0,0,0,0,0,1]
    ix[-2]=2
    a=evaluate(data,data,ix,where,keys,home,folds)
    assert a==evaluate(data,data,ix,where,keys,home,folds,True)
    table,metrics=a
    assert table[0]==[[0,[[i,1.]for i in range(1,6)]]]
    assert table[2]==[]and metrics['permitted']['primary']['matched']==2
    assert metrics['permitted_different']['primary']['matched']==0
    assert top([[1,0.8],[2,0.7999999999]],THRESHOLD)==[1]
    folds[0].update(permission=[],conflict=[1,2])
    assert evaluate(data,data,ix,where,keys,home,folds)[0][0]==[[0,[]]]
    folds[0]['permission']=[0]
    try:permit_sets(keys,home,folds)
    except AssertionError:return True
    raise AssertionError('leakage')
