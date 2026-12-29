"""Evaluate the pre-scored two-threshold AP adaptation with immutable positions."""
from collections import Counter
from fractions import Fraction as F
import G211_METRICS as a, G211_CHECK as b
import G228_SCORE as ap
if not __debug__:raise RuntimeError("assertions required")
SCOPES=('FULL','ALIGNED','EXACT')
ORIGINAL=('B','B0','I0','TD','X1D','X10D')
TAGS=('AP80','APall')
TARGETS=tuple(x+t for x in TAGS for t in ('','D'))
ARMS=ORIGINAL+('AD',)+TARGETS
D='defects4j'

def project(orders,ids,rev):
    if not rev:return {k:ap.splice(order,ids)for k,order in orders.items()}
    selected=set(ids)
    result={}
    for k,v in orders.items():
        pos={item:place for place,item in enumerate(v)}
        p=list(range(len(v)))
        for slot,t in zip(ids,sorted(ids,key=pos.get),strict=True):p[slot]=t
        result[k]=p
    return result

def bind(rows,external,indices,rev):
    lookup={};active={};changed={k:Counter()for k in TAGS}
    for p,entry,x in zip(rows,external,indices,strict=True):
        n=len(p['known'])
        identity=list(range(n))
        assert set(entry)==set(TAGS)and p['orders']['B']==identity
        orders={k:p['orders'][k]for k in ORIGINAL}|{'AD':x['clean_AD']}
        masks=active[id(p)]={}
        for key in TAGS:
            main,single=entry[key]
            assert set(main)=={'scores','active','available','raw','rounds'}and set(main)==set(single)
            scores=main['scores'];u=main['raw'];v=main['rounds'];mask=main['active']
            assert len(scores)==n and all(z is None or type(z)is int and z>0 for z in scores)
            assert sorted(u)==sorted(v)==identity and mask==sorted(set(mask))
            positions=[i for i,z in enumerate(scores)if z is not None]
            assert not positions or main['available']
            if len(set(scores[j]for j in positions))<2:assert not mask and u==v==identity
            else:
                assert positions==mask
                assert [u[j]for j in mask]==sorted(mask,key=lambda k:(-scores[k],k))
            assert all(u[k]==v[k]==k for k in identity if k not in mask)
            masks[key]=mask
            orders[key]=u;orders[key+'D']=v
            changed[key].update(scored=len(positions),distinguishable=int(bool(mask)),
                 fallback=int(bool(n)and not mask),fixed_active=len(mask),
                 changed_raw=int(u!=identity),changed_rounds=int(v!=identity))
        assert id(p)not in lookup
        lookup[id(p)]=dict(p,orders=orders)
    return lookup,active,changed

def audit_row(pan,reference,past):
    assert pan['allocated']==reference['allocated']==past['allocated']
    assert pan['cost']==reference['cost']==past['cost']
    for k in ORIGINAL+('AD',):
        source=reference if k=='AD'else past
        for metric in a.VIEWS:assert pan['metrics'][metric][k]==source['metrics'][metric][k]
        assert pan['concordance'][k]==source['concordance'][k]

def stats(rows,rev):
    if not rows:return None
    a.checked(rows,ARMS)
    return (b.independent if rev else a.profile)(rows,ARMS)[0]

def coverage(rows,masks,rev):
    count=Counter(assigned=0,pool=0,distinct=0,active=0,partial=0,known=0,known_any=0,
            known_supported=0,known_active=0,known_changeable=0,known_all_movable=0)
    for row,mask in zip(rows,masks,strict=True):
        s=row['known']
        if rev:
            h=s.count('a')+s.count('s')
            m=sum(s[k]in 'as'for k in mask)
        else:
            pos={i for i,c in enumerate(s)if c in 'as'}
            h=len(pos);m=len(pos.intersection(mask))
        count.update(assigned=1,pool=int(bool(s)),distinct=int(bool(mask)),active=len(mask),
               partial=int(0<len(mask)<len(s)),known=h,known_any=int(h>0),
               known_supported=int(bool(h and mask)),known_active=m,known_changeable=int(m>0),
               known_all_movable=int(m>0 and h==m))
    return dict(count)

def support(rows,masks,rev,full):
    info=coverage(rows,masks,rev)
    if rev:use=[i for i in range(len(rows))if len(masks[i])>=2]
    else:use=[i for i,t in enumerate(masks)if t]
    assert len(use)==info['distinct']
    chosen=[rows[k]for k in use];shared=[]
    for k in use:
        v=rows[k];mask=masks[k]
        clipped=project(v['orders'],mask,rev)
        for name,seq in clipped.items():
            assert all(seq[j]==j for j in range(len(seq))if j not in mask)
            assert [seq[j]for j in mask]==[t for t in v['orders'][name]if t in mask]
            if name in ('B',full,full+'D'):assert v['orders'][name]==seq
        shared.append(dict(v,orders=clipped))
    for tab in chosen,shared:
        assert len(tab)==info['distinct']and sum(bool(set(t['known'])&set('as'))for t in tab)==info['known_supported']
    plain=stats(chosen,rev);restricted=stats(shared,rev)
    if plain:
        assert plain['cost']==restricted['cost']
        for name in ('B',full,full+'D'):
            assert plain['concordance'][name]==restricted['concordance'][name]
            for view in a.VIEWS:assert plain['metrics'][view][name]==restricted['metrics'][view][name]
    return dict(coverage=info,actual=plain,fixed_slots=restricted)

def tests(rows,panel,availability,rev,stop=lambda:None):
    recomputed,out=(b.independent if rev else a.profile)(rows,ARMS)
    assert recomputed==panel
    pvals={};records={}
    for target in TARGETS:
        stop()
        tag=target.removesuffix('D')
        use=bool(availability[tag])
        for j,metric in enumerate(('mrr','top10')):
            x,y=out['X10D'][j],out[target][j]
            scale=(a.UNIT,1)[j]
            projects=[v['project']for v in rows if j or 'a'in v['known']or 's'in v['known']]
            assert len(x)==len(y)==len(projects)
            key='X10D__'+target+'__'+metric
            val=(b.contrast if rev else a.delta)(x,y,scale)
            val['projects']=(b.projects if rev else a.project_diff)(x,y,projects,scale)
            assert val['n']==sum(val['wtl'])==len(x)
            l=panel['metrics']['known']['X10D'];r=panel['metrics']['known'][target]
            if j:
                assert F(*val['delta'])==F(l['hits'][3]-r['hits'][3],len(rows))
            else:assert F(*val['delta'])==F(*l['mrr'])-F(*r['mrr'])
            if not use:val['p']=[1,1]
            val['supported']=use
            records[key]=val;pvals[key]=F(*val['p'])
    assert len(records)==len(pvals)==8
    return dict(contrasts=records,holm=(b.adjustment if rev else a.holm)(pvals),
                draws=10000,seed=20261229,methods=list(ARMS))

def analyze(assigned,external,extra,saved,anchors,evidence,rev,stop=lambda:None):
    assert a.UNIT==b.UNIT and a.SEED==20261229 and a.REPS==10000
    lookup,masks,movements=bind(assigned['FULL'][D],external,extra[D],rev)
    assert len(lookup)==len(masks)==488
    for tag,c in movements.items():
        for key,v in c.items():assert v==evidence['settings'][tag][key]
    panels={};diag={}
    for name in SCOPES:
        stop()
        ids=[id(z)for z in assigned[name][D]]
        assert len(ids)==len(set(ids))and set(ids)<=set(lookup)
        rows=[lookup[k]for k in ids]
        p=panels[name]=stats(rows,rev)
        audit_row(p,anchors[name],saved[name]['panels'][D])
        info=diag[name]={}
        for k in TAGS:
            stop()
            info[k]=support(rows,[masks[i][k]for i in ids],rev,k)
            if name=='FULL':
                c=info[k]['coverage']
                assert c['assigned']==488 and c['pool']==483 and c['known_any']==197 and c['known']==685
                assert c['distinct']==movements[k]['distinguishable']and c['active']==movements[k]['fixed_active']
        common=[lookup[i]for i in ids if all(masks[i][k]for k in TAGS)]
        info['joint']=stats(common,rev)
        if name=='FULL':
            source=tests(rows,p,{k:info[k]['coverage']['distinct']for k in TAGS},rev,stop)
            assert all(v['n']==(197 if k.endswith('mrr')else 488)for k,v in source['contrasts'].items())
    return {'PANELS':panels,'SUPPORT':diag,'TESTS':source}

def demo():
    def create(s,pr):
        n=len(s);q=list(range(n))
        return dict(known=s,strict=s,project=pr,orders={k:q for k in ARMS})
    rows=[create('fnau','a'),create('ufm','b'),create('','c')]
    rows[0]['orders']['X10D']=[2,3,1,0]
    rows[0]['orders']['AD']=[1,3,2,0]
    rows[0]['orders']['AP80']=[2,1,0,3]
    masks=[[0,2],[],[]]
    pro=project(rows[0]['orders'],masks[0],False)
    assert pro==project(rows[0]['orders'],masks[0],True) and pro['X10D']==[2,1,0,3]
    values=[]
    for rev in (False,True):
        k=stats(rows,rev);t=tests(rows,k,{'AP80':1,'APall':0},rev)
        g=support(rows,masks,rev,'AP80');h=support(rows,[[],[],[]],rev,'APall')
        v=t['contrasts']['X10D__APall__mrr']
        assert v['p']==[1,1]and v['supported']is False and v['delta']==[2,3]
        assert g['coverage']['known_active']==g['actual']['allocated']==1 and h['actual']is h['fixed_slots']is None
        assert g['actual']['metrics']['known']['AD']['mrr']==[1,3]
        assert g['fixed_slots']['metrics']['known']['AD']['mrr']==[1,1]
        values.append([k,t,g,h])
    assert values[0]==values[1]
    return True
