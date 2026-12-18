"""Check individual paths and report preregistered comparisons after the whole run."""
from protocol import *
from collections import Counter
def analyze(block,m,r,base,raw,f,events):
    assert r['run']==RUN and r['bug']==block['bug'] and r['gen']==block['gen'] and r['arm']==m
    assert [x['i'] for x in r['rows']]==block['ids']
    sc=block['prep']['multi' if m in ('M0','Ours') else 'light']
    assert r['score']==sc and math.isclose(r['total'],r['wall_ns']/NS+sc)
    path=route(m,raw,block['ids'],f)
    assert path==r['route'] and path['parse']==bool(r['parse'])
    hist=[0]*5;times=Counter();types=Counter();wrong=[];unknown=[];passed=[];known=[];first=None;good=None
    t=0;fallback=0;timeout=0
    if r['parse']:
        times['syntax']=r['parse']['ns']/NS
        fallback+=sum(v not in ('reject','retain') for v in r['parse']['states'])
    for j,x in enumerate(r['rows']):
        i=x['i'];st=x['stages'];kind=x['status'];types[kind]+=1
        assert t<=x['start_ns']<=x['finish_ns']<=x['end_ns']<=r['wall_ns'];t=x['end_ns']
        assert (kind=='syntax_failed')==bool(r['parse'] and r['parse']['states'][j]=='reject')
        if kind=='syntax_failed':assert not st
        else:assert 'checkout' in st
        if 'decision' in x:
            assert x['decision']==trigger(m,path,j,f['T'],hist)
            assert x['decision']['use']==('trigger' in st)
        if 'trigger' in st:assert 'decision' in x
        if kind=='compile_failed':assert st['compile']['diagnostic'] and st['compile']['returncode']==1
        if kind=='trigger_failed':
            assert x['trigger_state']=='fail' and st['trigger']['failures']==1 and 'full' not in st
        if 'full' in st:assert 'decision' in x and x.get('trigger_state')!='fail'
        if kind in ('passed','tests_failed'):
            assert st['full']['returncode']==0 and not st['full']['timeout']
            assert (st['full']['failures']==0)==(kind=='passed')
        for k,z in st.items():times[k]+=z['ns']/NS
        fallback+=int(x.get('trigger_state')=='fallback')
        timeout+=int(kind.endswith('_timeout'))
        update(hist,x)
        actual={'syntax_failed':'compile_failed','trigger_failed':'tests_failed'}.get(kind,kind)
        ref=base['rows'][j]['status']
        if ref!=actual or kind=='compile_unconfirmed':wrong.append([i,ref,kind])
        if kind=='passed':
            at=sc+x['finish_ns']/NS;passed.append([i,at])
            if first is None:first=at
            if events[i][2]==1:
                known.append([i,at])
                if good is None:good=at
            elif events[i][2] is None:unknown.append(i)
    caps={}
    for cap in [180,600]:
        caps[str(cap)]=dict(completed=sum(sc+x['finish_ns']/NS<=cap for x in r['rows']),
            pass_ids=[i for i,a in passed if a<=cap],known_ids=[i for i,a in known if a<=cap])
    return dict(total=r['total'],wall=r['wall_ns']/NS,score=sc,first=first,correct=good,passed=passed,
        known=known,unknown=unknown,caps=caps,wrong=wrong,timeout=timeout,fallback=fallback,
        times=dict(times),types=dict(types),syntax=bool(r['parse']),triggers=sum('trigger' in x['stages'] for x in r['rows']))
def compare(rows,left,right):
    ds={k:r[right]['total']-r[left]['total'] for k,r in rows.items()}
    drops={k:sum(v for b,v in ds.items() if k!=b) for k in ds}
    groups={p:sum(v for b,v in ds.items() if project(b)!=p) for p in P}
    ok=all(not (r[m]['timeout'] or r[m]['wrong']) for r in rows.values() for m in ('B0',left,right))
    loss={c:[b for b,r in rows.items() if (r[right]['caps'][c]['known_ids'] or r['B0']['caps'][c]['known_ids'])
          and not r[left]['caps'][c]['known_ids']] for c in ['180','600']}
    stable=min([sum(ds.values())]+list(drops.values())+list(groups.values()))>0
    return dict(saved=sum(ds.values()),individual=ds,drop=drops,drop_project=groups,comparable=ok,
                lost=loss,stable=stable,success=ok and not any(loss.values()) and stable)
def result():
    lock=read(D/'sealed.json');ready=read(D/'ready.json');final=read(D/'finished.json')
    assert final['run']==RUN==ready['run']==lock['run'] and len(final['jobs'])==128
    check(D,ready['hashes']);check(D,lock['files']);check(JOBS,final['jobs'])
    raw,before,after=inputs();assert before==lock['before'] and after==lock['after']
    assert pick(raw)==lock['blocks']
    check(ROOT,after)
    models=read(D/'models.json');events={g:risk.outcomes(g) for g in G}
    by={g:{} for g in G}
    for k,v in enumerate(lock['blocks']):
        b=v['bug'];g=v['gen'];f=models[g][project(b)]
        assert set(f['train'])=={n for n in raw[g] if project(n)!=project(b)}
        def job(m):
            n=f'{k:02d}_{m}.json';assert n in final['jobs'];return read(JOBS/n)
        base=job('B0')
        by[g][b]={m:analyze(v,m,job(m),base,raw[g][b],f,events[g][b]) for m in M}
    summary={}
    for g,rows in by.items():
        methods={}
        for m in M:
            items=[r[m] for r in rows.values()]
            a=methods[m]={k:sum(v[k] for v in items) for k in ['total','wall','score','triggers','timeout','fallback','syntax']}
            a['wrong']=sum(len(v['wrong']) for v in items)
            a['known']=sum(v['correct'] is not None for v in items)
            a['pass_bugs']=sum(v['first'] is not None for v in items)
            a['types']=dict(sum([Counter(v['types']) for v in items],Counter()))
            a['times']=dict(sum([Counter(v['times']) for v in items],Counter()))
        comparisons={l+'-'+r:compare(rows,l,r) for l,r in [('Ours',n) for n in M[:5]+('M0',)]+[('B4','L0'),('B1','B0'),('B2','B0'),('B3','B0')]}
        decision=all(comparisons['Ours-'+n]['success'] for n in M[:5])
        summary[g]=dict(methods=methods,comparisons=comparisons,main=decision)
    return dict(run=RUN,rows=by,summary=summary,main=all(v['main'] for v in summary.values()))
JOBS=D/'jobs'
if __name__=='__main__':
    v=result()
    if (D/'summary.json').is_file():assert read(D/'summary.json')==v
    else:save('summary.json',v)
    print('E20 completed and checked',RUN,stamp(),'128 groups, 1024 requests. Main gate:',v['main'])
