"""Independent release check for E26. No experiment module imports."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import fmean
import json,hashlib
if not __debug__:raise SystemExit('Assertions required')
D=Path(__file__).resolve().parent
E=D.parent/'e21'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b):assert abs(a-b)<1e-8
def audit():
    pins={
     "sealed.json": "1b912cce3d184835dfcc47028d497f4fdd8a84f32aa5bce200c314ab925a9cf9",
     "preflight.json": "b3327fbaae74bb68e12e1cd8becb8b6f7f61a2a8281aff970bc80e01218128ae",
     "finished.json": "339c0434f3fe5b4de3c848170001b8de457390152b33e6900c996931c153ab66",
     "summary.json": "32cc3d1f6c14a6c8ce43cedfb06277eacf2fae208424eeee8f7eed942ef1e212",
     "progress.json": "ff014dd176c33c42ba3c900f8f80185b59ccfcb7e3585529b55c61846810d59f",
     "run.log": "bc648672756643b8e13c8f95eba20c97edc2aa140809a0dc5ce347df79ac1462"
    }
    w=read(D/'sealed.json');f=read(D/'finished.json');s=read(D/'summary.json')
    for k,h in {**pins,**w['program'],**w['inputs']}.items():assert sha(D/k)==h
    assert len(f['jobs'])==234 and f['jobs']=={p.name:sha(p) for p in (D/'jobs').glob('*.json')}
    assert w['run']==f['run']==s['run'] and not list((D/'incidents').glob('*.json'))
    prior=read(E/'sealed.json');old=read(E/'finished.json')['jobs'];labels=read(E/'summary.json')['rows']
    assert len(w['plan'])==117 and w['empty']==prior['empty'] and len(w['empty'])==7
    log=(D/'run.log').read_text(encoding='utf8').splitlines()
    assert len(log)==470 and log[-1].split()==['VERIFIED',w['run'],pins['summary.json']]
    assert log[0].endswith('nice 18 cpu [34] gpu off')
    stamp=session=log[0].split()[1]
    prog=read(D/'progress.json')
    assert prog['phase']=='measured' and prog['session']==session and prog['utc']>=f['finished']
    assert w['preflight']==pins['preflight.json'] and not w['gpu']
    checks=read(D/'preflight.json')['checks']
    assert [a['bug'] for a in checks]==['Codec-17','Csv-1','Gson-8','JacksonCore-22']
    assert all(a['ok'] and a['intact']==a['verified']==[True,True] for a in checks)
    arms=['fresh','replica'];data={'qwen':{},'deepseek':{}}
    for j,(b,a) in enumerate(zip(w['plan'],prior['blocks'],strict=True)):
        g,n,ids=a['gen'],a['bug'],a['ids'];fee=a['prep']['light']
        assert (j,g,n,ids,fee)==(b['index'],b['gen'],b['bug'],b['ids'],b['fee'])
        assert n not in data[g] and b['arms']==(arms if len(data[g])%2==0 else arms[::-1])
        p=E/'jobs'/f'{j:02}_B3.json';assert sha(p)==old[p.name]
        orig=read(p);base=labels[g][n]['B3']
        assert (orig['gen'],orig['bug'],orig['arm'])==(g,n,'B3')
        expected=s['rows'][g][n];pair=data[g][n]={}
        assert expected['first']==b['arms'][0] and not expected['issues']
        for i,m in enumerate(b['arms']):
            key=f'{j:03}_{m}';x=read(D/'jobs'/(key+'.json'))
            lo,hi=[log[4*j+2*i+h].split() for h in (1,2)]
            assert lo[:2]==['START',key] and hi[:2]==['DONE',key]
            assert stamp<=lo[2]<=x['start']<=x['finished']<=hi[2]
            stamp=hi[2]
            assert [x[k] for k in ('run','session','bug','gen','order','arm','index','fee')]==[w['run'],session,n,g,i,m,j,fee]
            d=x['parse'];v=expected[m];image=x['template'];alt=m=='replica'
            assert d['scans']==(['ok','ok'] if alt else []) and d['guard']==('clean' if alt else 'off')
            assert d['states']==orig['parse']['states'] and d['config']==orig['parse']['config']
            assert d['checkout']['returncode']==0 and not d['checkout']['timeout']
            count=sum(y!='reject' for y in d['states'])
            assert image['status']==(('ready' if count else 'no_candidate') if alt else 'disabled')
            assert image['verified']==(alt and count>0)
            if alt:
                assert 0<image['nodes']<=w['node_cap'] and 0<image['bytes']<=w['byte_cap']
            phases=Counter(precheck=d['checkout_ns'],guard=d['before_ns']+d['after_ns'],syntax=d['diagnose_ns'],
               seed_write=image['write_ns'],seed_check=image['check_ns'],preclean=x['preclean_ns'],release=x['release_ns'])
            passed=[];elapsed=0;completed={180:[],600:[]};when={}
            for ident,y,z,status in zip(ids,x['rows'],orig['rows'],d['states'],strict=True):
                assert ident==y['i']==z['i'] and y['status']==z['status']
                assert elapsed<=y['start_ns']<=y['finish_ns']<=y['end_ns']<=x['wall_ns']
                elapsed=y['end_ns'];phases['cleanup']+=y['cleanup_ns']
                when[ident]=fee+y['finish_ns']/1e9
                for cap in completed:
                    if when[ident]<=cap:completed[cap].append(ident)
                q=y['validation']
                if status=='reject':
                    assert y['route']=='reject' and q is None and y['copy'] is None and y['status']=='syntax_failed'
                else:
                    assert y['route']==('private' if alt else 'checkout') and q['proof_used']==alt
                    if alt:
                        rec=y['copy']
                        assert rec['verified'] and rec['unchanged']
                        phases.update(replica_write=rec['write_ns'],replica_check=rec['check_ns'],seed_post=rec['post_ns'])
                    else:assert y['copy'] is None
                    assert q['elapsed_ns']==y['finish_ns']-y['start_ns']<=180*10**9
                    assert q['status']==y['status'] and q.get('trigger_state')==z.get('trigger_state')
                    assert set(q['stages'])==set(z['stages'])-({'checkout'} if alt else set())
                    for step,t in q['stages'].items():
                        phases[step]+=t['ns']
                        assert not t.get('timeout') and t['ns']>=0
                        for field in ('returncode','failures','diagnostic'):assert t.get(field)==z['stages'][step].get(field)
                    if y['status']=='passed':
                        assert q['stages']['full']['failures']==0
                        passed.append(ident)
            known=[i for i in passed if i not in base['unknown']]
            assert passed==v['passed']==[i for i,t in base['passed']] and v['unknown']==base['unknown']
            assert known==v['known']==[i for i,t in base['known']]
            assert not v['problems'] and v['checkouts']==(1 if alt else count+1) and v['fallback']==0
            assert v['multiple']==(alt and count>=2)
            for cap,cids in completed.items():
                assert v['caps'][str(cap)]==dict(ids=cids,completed=len(cids),passed=[i for i in passed if i in cids],known=[i for i in known if i in cids])
            phases['other']=x['wall_ns']-sum(phases.values())
            assert min(phases.values())>=0 and dict(phases)==v['phase_ns']
            assert v['total']==fee+x['wall_ns']/1e9
            pair[m]=dict(cost=x['wall_ns'],fee=fee,k=count,ids=completed,first=when[passed[0]] if passed else None,
                         correct=when[known[0]] if known else None,order=i,attempts=len(ids),passing=passed,known=known)

    assert stamp<=f['finished']
    out={}
    for g,rows in data.items():
        stats=s['summary'][g]
        assert set(rows)==set(s['rows'][g]) and len(rows)+sum(b==g for a,b in w['empty'])==62
        d={n:v['fresh']['cost']-v['replica']['cost'] for n,v in rows.items()}
        total=sum(d.values())
        assert stats['net_ns']==total and stats['delta_ns']==d and not stats['issues']
        drop={n:total-y for n,y in d.items()}
        proj={p:sum(y for n,y in d.items() if n.split('-')[0]!=p) for p in {n.split('-')[0] for n in d}}
        seq={m:sum(d[n] for n,v in rows.items() if v[m]['order']==0) for m in arms}
        assert (drop,proj,seq)==(stats['drop_ns'],stats['projects_ns'],stats['order_ns'])
        assert stats['gates']==dict(clean=True,multiple=any(t['replica']['k']>=2 for t in rows.values()),checkouts=True,retained=True,
          faster=total>0,order=min(seq.values())>0,projects=min(proj.values())>0,bugs=min(drop.values())>0)
        assert stats['success']==all(stats['gates'].values())
        for m in arms:
            a=stats['methods'][m];items=[v[m] for v in rows.values()]
            close(a['total'],sum(z['fee']+z['cost']/1e9 for z in items))
            close(a['wall'],sum(z['cost'] for z in items)/1e9)
            assert a['checkouts']==len(items)+(sum(x['k'] for x in items) if m=='fresh' else 0)
            assert a['passed']==sum(len(t['passing']) for t in items) and a['known']==sum(len(t['known']) for t in items)
            assert a['unknown']==a['passed']-a['known'] and a['fallback']==0
            cost=Counter()
            for n in rows:cost.update(s['rows'][g][n][m]['phase_ns'])
            assert cost==a['phase_ns'] and sum(cost.values())==sum(t['cost'] for t in items)
            for k in ('first','correct'):
                values=[x[k] for x in items if x[k] is not None]
                assert len(values)==a[k]['n'];close(fmean(values),a[k]['mean'])
            for k in (180,600):
                assert a['budget'][str(k)]==dict(completed=sum(len(x['ids'][k]) for x in items),
                     passed_bugs=sum(bool(set(x['ids'][k])&set(x['passing'])) for x in items),
                     known_bugs=sum(bool(set(x['ids'][k])&set(x['known'])) for x in items))
        changes={}
        for k in (180,600):
            def select(m,field):
                return {(n,i) for n,v in rows.items() for i in v[m]['ids'][k] if not field or i in v[m][field]}
            changes[k]={}
            for key in ('','passing','known'):
                a,b=[select(m,key) for m in arms]
                changes[k][key or 'completed']=dict(fresh=len(a),replica=len(b),only_fresh=sorted(a-b),only_replica=sorted(b-a))
                if key:assert {n for n,i in a}<={n for n,i in b}
        out[g]=dict(pools=len(items),pairs_with_multiple=sum(x['k']>1 for x in items),empty_template=sum(not x['k'] for x in items),
            copies=sum(x['k'] for x in items),inputs_per_arm=sum(x['attempts'] for x in items),net_ns=total,
            faster=sum(x>0 for x in d.values()),worst_leave_one_pool_ns=min(drop.values()),budgets=changes,
            by_count={str(k):dict(n=sum(x['k']==k for x in items),net_ns=sum(d[n] for n,v in rows.items() if v['fresh']['k']==k)) for k in sorted({x['k'] for x in items})})
    assert s['success']==all(x['success'] for x in s['summary'].values())
    return dict(run=w['run'],pairs=117,records=234,by_source=out)
if __name__=='__main__':
    result=json.loads(json.dumps(audit()))
    if (D/'audit.json').is_file():assert read(D/'audit.json')==result
    print(json.dumps(result,sort_keys=True))
