"""Independent audit of frozen decisions and splice costs. Read-only."""
from pathlib import Path
import hashlib,json,math
D=Path(__file__).resolve().parent
E=D.parent/'e21'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
same=lambda x,y:math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-9)
NS=10**9
assert __debug__
d=read(D/'schedule.json');s=read(D/'summary.json')
assert d['program']==sha(D/'replay.py') and d['run']==s['run']
assert all(sha(D.parent/k)==h for k,h in d['inputs'].items())
sealed=read(E/'sealed.json');fin=read(E/'finished.json')
assert len(d['blocks'])==117 and d['empty']==sealed['empty'] and len(d['empty'])==7
raw={g:read(D.parent/('e1/'+g+'_frozen.json')) for g in ('qwen','deepseek')}
ref=read(E/'summary.json')
arms=('fixed','direct','recent','light','single','multi')
for j,(v,b) in enumerate(zip(d['blocks'],sealed['blocks'],strict=True)):
    g,n=v['gen'],v['bug']
    assert (v['index'],g,n,v['ids'])==(j,b['gen'],b['bug'],b['ids'])
    r=raw[g][n];w=s['rows'][g][n]
    def job(m):
        name=f'{j:02}_{m}.json';p=E/'jobs'/name
        assert sha(p)==fin['jobs'][name]
        return read(p)
    a=job('B0');q=job('B3')
    assert [x['i'] for x in a['rows']]==[x['i'] for x in q['rows']]==b['ids']
    ids=[i for i,x in enumerate(a['rows']) if 'full' in x['stages']]
    pairs={}
    for i in ids:
        x=q['rows'][i];k=x['i'];t=x['stages']
        pairs[str(k)]=[t['trigger']['ns']+t.get('full',{}).get('ns',0),a['rows'][i]['stages']['full']['ns']]
        assert w['trigger'][str(k)]==x['trigger_state']
    assert pairs==w['costs_ns']
    lim=(sum(x for x,y in pairs.values())-sum(min(x,y) for x,y in pairs.values()))/NS
    assert same(lim,w['ceiling']) and same(lim+r['light']['prep']-r['multi']['prep'],w['net_ceiling'])
    good={k for k,_ in ref['rows'][g][n]['B0']['known']}
    for m in arms:
        vals=r['light']['score']
        def key(i):
            k=b['ids'][i]
            return vals[k] if m not in ('single','multi') else r[m]['score'][k]/vals[k]-.5
        picks=[];hist=[];changes={};lost=0
        z=w['methods'][m]
        for i in ids:
            k=b['ids'][i]
            if m=='direct':use=False
            elif m=='fixed' or not hist:use=True
            else:
                u=hist[-1] if m=='recent' else sorted(hist,key=lambda t:(abs(key(i)-key(t)),-t))[0]
                use=q['rows'][u]['status']=='trigger_failed'
            picks.append([k,use])
            if use:hist.append(i)
            else:
                old,new=pairs[str(k)];changes[k]=new-old
                lost+=int(q['rows'][i]['status']=='trigger_failed')
        assert picks==v['decisions'][m] and z['missed']==lost and z['skips']==len(changes)
        fee=r[m if m in ('single','multi') else 'light']['prep']
        assert z['score']==fee==v['fees'][m]
        assert same(z['total'],q['wall_ns']/NS+sum(changes.values())/NS+fee)
        assert z['gross']<=lim+1e-10 and same(z['gross'],-sum(changes.values())/NS)
        inc=0;ts=[];passed=[];limits=[]
        for x,y in zip(q['rows'],a['rows'],strict=True):
            k=x['i'];inc+=changes.get(k,0)
            t=(x['finish_ns']+inc)/NS+fee;ts.append(t)
            if y['status']=='passed':passed.append([k,t])
            if x['finish_ns']-x['start_ns']+changes.get(k,0)>180*NS:limits.append(k)
        assert z['limit']==limits and z['passed']==passed and z['known']==[p for p in passed if p[0] in good]
        for source,target in [('passed','first'),('known','correct')]:
            assert z[target]==(z[source][0][1] if z[source] else None)
        for c in (180,600):
            p=z['caps'][str(c)]
            assert p['completed']==sum(t<=c for t in ts)
            assert p['passed']==[k for k,t in passed if t<=c] and p['known']==[k for k,t in passed if t<=c and k in good]
for g,z in s['summary'].items():
    rows=s['rows'][g]
    assert set(rows)==set(ref['rows'][g])
    for k in ('ceiling','net_ceiling'):assert same(z[k],sum(v[k] for v in rows.values()))
    for m in arms:
        r=z['methods'][m];items=[v['methods'][m] for v in rows.values()]
        for k in ('total','wall','score','skips','missed','gross'):assert same(r[k],sum(v[k] for v in items))
        for k in ('first','correct'):
            values=[v[k] for v in items if v[k] is not None]
            assert same(r[k],sum(values)/len(values))
        assert r['limits']==sum(len(x['limit']) for x in items)
        for c in ('180','600'):
            for k in ('passed','known'):
                assert set(r['loss'][c][k])=={n for n,v in rows.items() if v['methods']['fixed']['caps'][c][k] and not v['methods'][m]['caps'][c][k]}
    assert set(z['comparisons'])=={'fixed','light','single','recent'}
    for m,v in z['comparisons'].items():
        ds={b:t['methods'][m]['total']-t['methods']['multi']['total'] for b,t in rows.items()}
        assert v['individual']==ds and same(v['net'],sum(ds.values()))
        assert set(ds)==set(v['drop']) and {b.split('-')[0] for b in ds}==set(v['drop_project'])
        assert all(same(t,v['net']-ds[b]) for b,t in v['drop'].items())
        assert all(same(t,sum(x for b,x in ds.items() if not b.startswith(p+'-'))) for p,t in v['drop_project'].items())
        assert v['stable']==(min(v['net'],*v['drop'].values(),*v['drop_project'].values())>0)
    multi=z['methods']['multi']
    assert z['success']==(all(k['stable'] for k in z['comparisons'].values()) and not any(v['limits'] for v in z['methods'].values())
        and not any(i for c in multi['loss'].values() for i in c.values()) and multi['first']<=z['methods']['fixed']['first'])
assert s['success']==all(v['success'] for v in s['summary'].values())
print('OK: 117 pools, six routes, histories, stage splices, envelopes, budgets and deletion checks')
