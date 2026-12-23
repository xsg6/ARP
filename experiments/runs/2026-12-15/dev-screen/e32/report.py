"""Post-run only. Never use old validation events or test outcomes as inputs."""
from run import D,X,read,sha,stamp,complete,setup,inspect,sequence,T,A,G,R,RUN,J,save
import json,random,math,statistics,textwrap,sys
from collections import Counter,defaultdict
import check as base
assert base.D==R/'e27'
def label(items,reference):
    norm=lambda s:textwrap.dedent(s.replace('\r\n','\n')).strip('\n')
    fixed=list(map(norm,reference))
    assert len(fixed)>0 and all(len(i['replacements'])==len(fixed) for i in items)
    # E27 audit uses label only for a newly observed pass; never infer a failure here.
    return [[i,'passed',1 if list(map(norm,t['replacements']))==fixed else None] for i,t in enumerate(items)]
def audit(b,x,ref,truth,nt):
    # No valid trigger name means the frozen runner does no probe and still runs the full suite.
    if nt or x['arm'] in ['B0','M0']:
        r=base.audit(b,x,ref,truth,nt)
    else:
        # Audit an absent trigger as a syntax-only run, preserving the true arm's fee/order.
        k=T.rank(x['arm'])
        v=dict(b,orders={'light':b['orders'][k]},fee={'light':b['fee'][k]})
        r=base.audit(v,dict(x,arm='B1'),ref,truth,0)
        r['issues'].append('trigger_unavailable')
    r['counts']['probe_timeout']=sum(a['status']=='probe_timeout' for a in x['rows'])
    r['parse']={str(key):value for key,value in r['parse'].items()}
    return r
def aggregate(rows,n):
    result={}
    for m in A:
        v=[r[m] for r in rows.values()]
        z=result[m]={k:math.fsum(x[k] for x in v) for k in ('fee','wall','total')}
        for k in ('passed','known','unknown','wrong'):z[k]=sum(len(x[k]) for x in v)
        for k in ('phase_ns','counts'):
            t=Counter()
            for x in v:t.update(x[k])
            z[k]=t
        z['issues']=sum(bool(x['issues']) for x in v)
        for k in ('first','correct'):
            t=[x[k] for x in v if x[k] is not None]
            z[k]=dict(n=len(t),mean=statistics.fmean(t) if t else None)
            for c in (180,600):z[k][str(c)]=(math.fsum(min(a,c) for a in t)+(n-len(t))*c)/n
        z['budget']={}
        for c in ('180','600'):
            t=[x['caps'][c] for x in v]
            z['budget'][c]=dict(completed=sum(len(x['ids']) for x in t),
                passed=sum(bool(x['passed']) for x in t),known=sum(bool(x['known']) for x in t))
    return result
def summary(rows,names,reps=5000):
    assert set(rows)<=set(names)
    groups=defaultdict(list)
    for n in sorted(names):groups[n.split('-')[0]].append(n)
    rng=random.Random(20261223)
    samples=[[rng.choice(group) for group in groups.values() for _ in group] for _ in range(reps)]
    def interval(d):
        v=sorted(math.fsum(d.get(n,0) for n in sample) for sample in samples)
        return [v[max(0,int(reps*.025)-1)],v[int(reps*.975)-1]]
    z=aggregate(rows,len(names))
    byproject={p:aggregate({b:rows[b] for b in grp if b in rows},len(grp)) for p,grp in groups.items()}
    pairs={}
    for a,m in [('B0','B3'),('M0','M3'),('B3','M3'),('B0','M3'),('B0','M0')]:
        d={n:r[a]['total']-r[m]['total'] for n,r in rows.items()}
        net=math.fsum(d.values())
        lost={};gain={}
        for c in ('180','600'):
            for k in ('passed','known'):
                def ok(n,arm):return bool(rows[n][arm]['caps'][c][k])
                lost[c+k]=[n for n in rows if ok(n,a) and not ok(n,m)]
                gain[c+k]=[n for n in rows if not ok(n,a) and ok(n,m)]
        dd={n:int(n in gain['600known'])-int(n in lost['600known']) for n in rows}
        issues=[n for n,r in rows.items() if any(r[j]['issues'] for j in (a,m,'B0'))
                or len({r[j]['session'] for j in (a,m,'B0')})!=1
                or any(set(r[a][k])!=set(r[m][k]) for k in ('passed','known'))]
        delete={p:math.fsum(t for n,t in d.items() if n not in grp) for p,grp in groups.items()}
        leave=min([net]+[net-t for t in d.values()])
        valid=not issues and z[a]['known']>0
        gates=dict(clean=not issues,observed_known=z[a]['known']>0,retained=not any(lost.values()),
                   faster=net>0,drop=leave>0,projects=min(delete.values())>0)
        pairs[a+'_'+m]=dict(seconds=net,percent=100*net/z[a]['total'] if z[a]['total'] else None,
            interval_seconds=interval(d),interval_known_count=interval(dd),losses=lost,gains=gain,problems=issues,
            excluding_project=delete,min_drop=leave,by_bug=d,gates=gates,passes_rule=all(gates.values()),
            extra=valid and not lost['600known'] and bool(gain['600known']))
    d={n:r['M0']['total']-r['M3']['total']-r['B0']['total']+r['B3']['total'] for n,r in rows.items()}
    return dict(n=len(names),nonempty=len(rows),aggregate=z,by_project=byproject,pairs=pairs,
                interaction=dict(seconds=math.fsum(d.values()),interval=interval(d)))
def report():
    assert complete(),'wait for original protocol'
    f=read(D/'finished.json')
    assert f['run']==RUN and f['seal']==sha(D/'sealed.json') and len(f['jobs'])==2636
    assert f['jobs']=={p.name:sha(p) for p in J.glob('*.json')}
    data,w=setup()
    w['preflight']=sha(D/'preflight.json')
    assert read(D/'sealed.json')==w and inspect(w)==2636
    assert all(f['metadata'][n]==k['trigger_sha'] for n,k in w['metadata'].items())
    roster=read(D/'roster.json')
    out={ph:{g:{} for g in G} for ph in roster}
    incidents={read(p)['key'] for p in (D/'incidents').glob('*.json')}
    refs={};last=''
    for b,(_,items,ts) in zip(w['plan'],data,strict=True):
        n=b['bug'];g=b['gen'];idx=b['index'];p=X/'roster-data'/'references'/(n+'.json')
        assert p.is_file() and p.resolve().is_relative_to((X/'roster-data/references').resolve())
        refs[n]=sha(p)
        match=label(items,read(p)['replacements'])
        row=out[b['phase']][g][n]={}
        records={m:read(J/f'{idx:03}_{m}.json') for m in A}
        refs0={a['i']:a['status'] for a in records['B0']['rows']}
        for m in b['arms']:
            x=records[m]
            assert last<=x['start']<=x['finished']
            last=x['finished']
            row[m]=audit(b,x,refs0,match,len(ts))
            if f'{idx:03}_{m}' in incidents:row[m]['issues'].append('interruption')
    stats={}
    for ph,names in roster.items():
        stats[ph]={}
        for g in G:
            actual=set(out[ph][g])
            assert actual=={n for n in names if w['coverage'][g][n]['n']}
            stats[ph][g]=summary(out[ph][g],names)
    primary=stats['independent']
    claims={p:all(primary[g]['pairs'][p]['passes_rule'] for g in G) for p in ('B0_B3','M0_M3')}
    claims['added_coverage']=all(primary[g]['pairs']['B3_M3']['extra'] for g in G)
    import hashlib
    return dict(run=RUN,reference_set=hashlib.sha256(json.dumps(refs,sort_keys=True).encode()).hexdigest(),
                claims=claims,summary=stats,rows=out)
if __name__=='__main__':
    v=report()
    p=D/'summary.json'
    if not p.exists():save(p,v)
    assert v==read(p)
    print('VERIFIED',sha(p))
