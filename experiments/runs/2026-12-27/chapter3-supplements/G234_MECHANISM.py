"""Describe which within-defect candidate distinctions are relevant to correctness."""
from collections import Counter
from itertools import combinations
if not __debug__:raise RuntimeError('assertions required')
PARTS=('windows','joined','directions')
KINDS=('missing','same','collapsed','separated','different')
KEYS=('X10D','Z10D','TD','AD')
STATES=('same_bad','gained','lost','same_good')
MOVES=(('X10D','Z10D'),('TD','Z10D'),('AD','Z10D'),('TD','X10D'),('AD','X10D'),('TD','AD'))
BASIC=('pairs','resolved','failed','overfit','same_risk','uncertain','gained','lost','same_good','same_bad')+KEYS+tuple(a+'_'+b+'_'+c for a,b in MOVES for c in STATES)

def feature(v,primary,fresh):
    if v is None:return None
    left,right=v
    a=primary[left];b=fresh[right]
    assert len(a)==4 and len(b)==3 and len(a[1])==len(b[1])==2
    return [(left,right),(a[1][0],b[1][0]),(a[-1],b[-1])]

def describe(rows,inputs,flags,primary,fresh,rev=False,stop=lambda:None):
    out={k:{s:Counter()for s in KINDS}for k in PARTS}
    for i,(p,coords,tiers)in enumerate(zip(rows,inputs,flags,strict=True)):
        if i%32==0:stop()
        seq=p['known'];n=len(seq)
        assert len(coords)==len(tiers)==n
        assert not any(x is None for x in coords)or all(x is None for x in coords)
        feats=[feature(t,primary,fresh)for t in coords]
        pos={k:{j:h for h,j in enumerate(p['orders'][k])}for k in KEYS}
        assert all(len(r)==n for r in pos.values())
        local={k:{s:Counter()for s in KINDS}for k in PARTS}
        pairs=((a,b)for a in range(n)for b in range(a))if rev else combinations(range(n),2)
        for j,h in pairs:
            a,b=seq[j],seq[h]
            if rev:
                good=[i for i in (j,h)if seq[i]in {'a','s'}]
                bad=[i for i in (j,h)if seq[i]in {'f','n'}]
                x,y=(good[0],bad[0])if good and bad else(None,None)
            elif a in 'as' and b in 'fn':x,y=j,h
            elif b in 'as' and a in 'fn':x,y=h,j
            else:x,y=None,None
            terms={'pairs':1,'uncertain':int('u'in(a,b))}
            if x is not None:
                if rev:
                    hits={k:int(p['orders'][k].index(x)<p['orders'][k].index(y))for k in KEYS}
                else:hits={k:int(pos[k][x]<pos[k][y])for k in KEYS}
                terms.update(resolved=1,failed=int(seq[y]=='f'),overfit=int(seq[y]=='n'),same_risk=int(tiers[x]==tiers[y]),**hits)
                label=('same_bad','gained','lost','same_good')[hits['X10D']*2+hits['Z10D']]
                terms[label]=1
                for first,last in MOVES:
                    x1,x2=hits[first],hits[last]
                    if rev:
                        event='gained' if x2>x1 else 'lost' if x1>x2 else 'same_good' if x1 else 'same_bad'
                    else:event=STATES[(x1<<1)|x2]
                    terms[first+'_'+last+'_'+event]=1
            for m,k in enumerate(PARTS):
                if coords[j]is None or coords[h]is None:s='missing'
                else:
                    l,r=feats[j][m];u,v=feats[h][m]
                    if rev:
                        if l!=u:s='collapsed'if r==v else'different'
                        else:s='same'if r==v else'separated'
                    else:s=('different','collapsed','separated','same')[2*(l==u)+(r==v)]
                local[k][s].update(terms)
        for k,groups in local.items():
            assert sum(v['pairs']for v in groups.values())==n*(n-1)//2
            for tag,v in groups.items():
                for key in BASIC:
                    out[k][tag][key]+=v[key]
                    out[k][tag]['pools_'+key]+=int(v[key]>0)
    result={}
    for k,groups in out.items():
        result[k]={}
        for tag,v in groups.items():
            assert v['failed']+v['overfit']==v['resolved']<=v['pairs']
            assert v['resolved']==v['gained']+v['lost']+v['same_good']+v['same_bad']
            assert v['X10D']==v['same_good']+v['lost'] and v['Z10D']==v['same_good']+v['gained']
            assert v['same_risk']<=v['resolved'] and v['uncertain']+v['resolved']<=v['pairs']
            for u,w in MOVES:
                q=[v[u+'_'+w+'_'+s] for s in STATES]
                assert sum(q)==v['resolved'] and q[1]+q[3]==v[w] and q[2]+q[3]==v[u]
                if (u,w)==('X10D','Z10D'):assert q==[v[s]for s in STATES]
            result[k][tag]=dict(v)
    return result

def check(result,ref,report):
    for k in PARTS:
        groups=result[k]
        if k!='directions':
            assert groups['separated']['pairs']==ref[k+'_separated']and groups['collapsed']['pairs']==ref[k+'_collapsed']
            assert groups['same']['pairs']==ref[k+'_both']
            assert groups['separated']['pools_pairs']==ref[k+'_pools_separated']
            assert sum(groups[t]['pairs']for t in KINDS[1:])==ref[k+'_pairs']
        for name in KEYS:
            t=report['concordance'][name]['all']
            assert t['pairs']==sum(v['resolved']for v in groups.values())
            assert t['ordered']==sum(v[name]for v in groups.values())

def demo():
    rows=[dict(known='anfu',orders={k:[0,2,1,3]if k in ('Z10D','TD')else[1,0,3,2]for k in KEYS})]
    rows+=[dict(known='sf',orders={k:[1,0]for k in KEYS})]
    layouts=[[['x','z'],['x','b'],['y','b'],['y','b']],[None,None]]
    original={'x':[0,['i','o'],1,'A'],'y':[1,['j','r'],2,'B']}
    new={'z':[0,['d','x'],'C'],'b':[1,['e','y'],'C']}
    flags=[[[0,0],[0,0],[0,1],[0,1]],[[0,0],[0,0]]]
    a=describe(rows,layouts,flags,original,new)
    assert a==describe(rows,layouts,flags,original,new,True)
    assert a['windows']['separated']['overfit']==a['joined']['separated']['gained']==1
    assert a['directions']['separated']['resolved']==0 and a['directions']['collapsed']['resolved']==1
    assert a['windows']['missing']['resolved']==1
    assert a['windows']['separated']['TD_AD_lost']==a['windows']['separated']['AD_Z10D_gained']==1
    return True
