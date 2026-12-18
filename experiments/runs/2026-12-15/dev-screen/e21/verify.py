"""Offline cross-check of the frozen E21 development run. No candidate execution."""
import hashlib, json, math, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
D = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_bytes())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
NS = 10**9
A = ('B0','B3','B4','Ours')
def check():
    assert __debug__
    lock,ready,fin,summary = [read(D/(n+'.json')) for n in ('sealed','ready','finished','summary')]
    assert len({r['run'] for r in [lock,ready,fin,summary]}) == 1
    for k,h in {**lock['files'],**ready['hashes']}.items():
        assert sha(D/k) == h
    assert len(fin['jobs']) == 468 and fin['jobs'] == {f.name:sha(f) for f in (D/'jobs').glob('*.json')}
    assert len(lock['blocks']) == 117
    lines = (D/'run.log').read_text(encoding='utf8').splitlines()
    assert len(lines)==938 and lines[0].startswith('READY '+lock['run']) and lines[-1].startswith('E21 completed and checked '+lock['run'])
    assert len(lock['empty'])==7 and lock['empty']==summary['empty']
    assert len({(w['bug'],w['gen']) for w in lock['blocks']}|set(map(tuple,lock['empty'])))==124
    totals = Counter(); counts=Counter();sizes=Counter(); feedback=Counter(); warmup=Counter()
    assert ready['hashes']['models.json']==lock['before']['e20/models.json']
    out = {}
    timeouts, mismatch, fallback = [],[],[]
    last = datetime.fromisoformat(ready['at'])
    models=read(D/'models.json')
    for j,w in enumerate(lock['blocks']):
        b,g,ids=w['bug'],w['gen'],w['ids']
        assert len(set(ids))==len(ids) and 1<=len(ids)<=8
        assert w['methods']==[A[(z+counts[g])%4] for z in [0,1,3,2]]
        counts[g]+=1;sizes[g]+=len(ids)
        base=read(D/'jobs'/f'{j:02}_B0.json')['rows']
        folds=models[g][b.split('-')[0]]
        assert len({n.split('-')[0] for n in folds['train']})==3 and all(not n.startswith(b.split('-')[0]+'-') for n in folds['train'])
        for pos,m in enumerate(w['methods']):
            key=f'{j:02}_{m}'
            k=2*(4*j+pos)+1
            assert lines[k].startswith(f'START {key} {b} {g} ') and lines[k+1].startswith(f'DONE {key} ')
            z=read(D/'jobs'/(key+'.json'))
            assert (z['run'],z['arm'],z['bug'],z['gen'])==(lock['run'],m,b,g)
            assert last <= datetime.fromisoformat(z['start']) <= datetime.fromisoformat(z['finished'])
            last=datetime.fromisoformat(z['finished'])
            assert [v['i'] for v in z['rows']]==ids
            prep=w['prep']
            cost=prep['light'] if m in A[:2] else prep['light_cost']+(prep['multi'] if m=='Ours' else 0)
            proxy=prep['multi' if m=='Ours' else 'light']
            assert z['score']==cost and z['total']==z['wall_ns']/NS+cost
            a=summary['rows'][g][b][m]
            assert a['wall']==z['wall_ns']/NS and a['total']==z['total'] and a['score']==cost
            assert a['proxy_score']==proxy and a['proxy_total']==a['wall']+proxy
            assert a['trigger_available']==z['trigger_available']==True
            path=z['route']
            diag=z['parse']
            assert bool(diag)==path['parse']==(m in ('B3',) if m in A[:2] else .5*folds['C']*sum(path['compile'])>2)
            previous=z['risk_ns']+(diag['ns'] if diag else 0)
            if diag:
                assert diag['ns']>=diag['checkout']['ns']+diag['java_ns']
                if diag['config']!='ok':
                    assert diag['states']==['configuration']*len(ids)
                    assert b.startswith('Codec-')
                    fallback.append(key)
            assert a['fallback']==(sum(s not in ('retain','reject') for s in diag['states']) if diag else 0)
            wrong=[]; by=Counter(); times=Counter()
            if diag:times['syntax']=diag['ns']
            hist=[0,0,0.,0,0.]
            for t,(x,y) in enumerate(zip(z['rows'],base,strict=True)):
                assert x['i']==y['i'] and previous<=x['start_ns']<=x['finish_ns']<=x['end_ns']<=z['wall_ns']
                previous=x['end_ns']
                steps=x['stages']; status=x['status']
                by[status]+=1
                assert status in ('syntax_failed','compile_failed','trigger_failed','tests_failed','passed')
                assert (status=='syntax_failed')==bool(diag and diag['states'][t]=='reject')
                if status=='syntax_failed':
                    assert not steps and y['status']=='compile_failed'
                else:
                    assert steps['checkout']['returncode']==0 and 'apply' in steps and 'compile' in steps
                    comp=steps['compile']
                    assert not comp['timeout']
                    if status=='compile_failed':
                        assert comp['returncode']==1 and comp['diagnostic'] and 'decision' not in x
                    else:
                        assert comp['returncode']==0
                        n,h,ts,nf,fs=hist if m in ('B4','Ours') else [0]*5
                        if m in A[:2]:want=m=='B3'
                        else:
                            prob=(path['fail'][t]+h)/(2+n)
                            full=(2*folds['T']+fs)/(2+nf)
                            one=(.8*folds['T']+ts)/(2+n)
                            want=prob*full>one
                            feedback[g+'_'+m]+=int(want!=(path['fail'][t]*.5*folds['T']>.4*folds['T']))
                            warmup[g+'_'+m]+=int(n+nf>0)
                            assert [x['decision'][f] for f in ('prob','full','one')]==[prob,full,one]
                        assert ('trigger' in steps)==want==x['decision']['use']
                        if want:
                            tr=steps['trigger']
                            assert tr['returncode']==0 and not tr['timeout'] and tr['failures'] in (0,1)
                            assert (x['trigger_state']=='fail')==(tr['failures']==1)==(status=='trigger_failed')
                            hist[0]+=1;hist[1]+=tr['failures'];hist[2]+=tr['ns']/NS
                        if status=='trigger_failed':assert 'full' not in steps
                        else:
                            f=steps['full']
                            assert not f['timeout'] and f['returncode']==0 and (f['failures']==0)==(status=='passed')
                            hist[3]+=1;hist[4]+=f['ns']/NS
                assert sum(v['ns'] for v in steps.values())<=x['finish_ns']-x['start_ns']
                for name,rec in steps.items():
                    times[name]+=rec['ns']
                    totals[name]+=1
                    assert rec.get('timeout',False)==(status==name+'_timeout')
                canonical={'syntax_failed':'compile_failed','trigger_failed':'tests_failed'}.get(status,status)
                if canonical!=y['status']:
                    wrong.append([x['i'],y['status'],status]);mismatch.append([g,b,m,*wrong[-1]])
            assert a['wrong']==wrong and a['types']==by
            assert a['trigger_pass_full_fail']==[x['i'] for x in z['rows'] if x.get('trigger_state')=='pass' and x['status']=='tests_failed']
            passed=[[x['i'],cost+x['finish_ns']/NS] for x in z['rows'] if x['status']=='passed']
            known=[v for v in passed if v[0] not in a['unknown']]
            assert a['passed']==passed and a['known']==known
            assert a['first']==(passed[0][1] if passed else None) and a['correct']==(known[0][1] if known else None)
            assert {i for i,_ in passed}=={x['i'] for x in base if x['status']=='passed'}
            assert a['unknown']==summary['rows'][g][b]['B0']['unknown']
            assert a['triggers']==sum('trigger' in x['stages'] for x in z['rows'])
            assert a['syntax']==bool(diag) and a['timeout']==0
            assert set(a['times'])==set(times) and all(math.isclose(a['times'][p],v/NS,abs_tol=1e-10) for p,v in times.items())
            for cap in (180,600):
                n=sum(cost+x['finish_ns']/NS<=cap for x in z['rows'])
                assert a['caps'][str(cap)]==dict(completed=n,pass_ids=[i for i,v in passed if v<=cap],known_ids=[i for i,v in known if v<=cap])
    for g,S in summary['summary'].items():
        assert S['main'] and not S['adaptive'] and S['known_evaluable']
        rows=summary['rows'][g];assert len(rows)==counts[g]
        out[g]={}
        for m in A:
            v=S['methods'][m]
            for k in ('score','wall','total','proxy_score','proxy_total','timeout','fallback','triggers','syntax'):
                assert math.isclose(sum(a[m][k] for a in rows.values()),v[k],abs_tol=1e-10)
            z=[r[m] for r in rows.values()]
            def times(k):return [q[k] for q in z if q[k] is not None]
            def avg(k):return math.fsum(times(k))/len(times(k))
            assert len(times('first'))==v['pass_bugs'] and len(times('correct'))==v['known']
            assert v['types']==sum((Counter(t['types']) for t in z),Counter())
            for k,t in v['times'].items():assert abs(t-math.fsum(a['times'].get(k,0) for a in z))<1e-9
            caps={}
            for c in ['180','600']:
                q=[t['caps'][c] for t in z]
                caps[c]=dict(completed=sum(t['completed'] for t in q),pass_bugs=sum(bool(t['pass_ids']) for t in q),
                             known_bugs=sum(bool(t['known_ids']) for t in q),passed=sum(len(t['pass_ids']) for t in q),
                             known=sum(len(t['known_ids']) for t in q))
            out[g][m]=dict(**v,known_patches=sum(len(t['known']) for t in z),unknown_patches=sum(len(t['unknown']) for t in z),
                           first_mean=avg('first'),known_mean=avg('correct'),caps=caps,
                           trigger_pass_then_fail=sum(len(t['trigger_pass_full_fail']) for t in z),
                           with_history=warmup[g+'_'+m],changed_from_prior=feedback[g+'_'+m])
        for name,c in S['comparisons'].items():
            m,n=name.split('-')
            d={b:r[n]['total']-r[m]['total'] for b,r in rows.items()}
            assert c['individual']==d
            assert all(math.isclose(sum(t for b,t in d.items() if b!=i),v,abs_tol=1e-10) for i,v in c['drop'].items())
            assert all(math.isclose(sum(t for b,t in d.items() if b.split('-')[0]!=i),v,abs_tol=1e-10) for i,v in c['drop_project'].items())
            assert set(d)==set(c['drop']) and set(c['drop_project'])=={b.split('-')[0] for b in d}
            assert abs(c['saved']-sum(d.values()))<1e-9
            for cap in ('180','600'):
                for key,test in [('lost','known_ids'),('lost_pass','pass_ids')]:
                    lost={b for b,r in rows.items() if any(r[u]['caps'][cap][test] for u in (n,'B0')) and not r[m]['caps'][cap][test]}
                    assert not lost and lost==set(c[key][cap])
            assert c['has_pass'] and c['comparable'] and c['stable']==(min([sum(d.values()),*c['drop'].values(),*c['drop_project'].values()])>0)
            assert c['success']==(c['comparable'] and c['stable'])
        assert set(S['comparisons'])=={'Ours-B3','Ours-B4','Ours-B0','B3-B0','B4-B3'}
        assert S['main']==S['comparisons']['B3-B0']['success']
        assert S['adaptive']==all(S['comparisons']['Ours-'+n]['success'] for n in A[:3])
    assert summary['main'] and not summary['adaptive'] and not mismatch and not timeouts
    assert counts==dict(qwen=60,deepseek=57) and sizes==dict(qwen=460,deepseek=418)
    return dict(run=lock['run'],jobs=468,attempts=3512,requests=878,stage_counts=dict(totals),timeouts=timeouts,
                discrepancies=mismatch,config_fallback=sorted(fallback),methods=out,main=True,adaptive=False)
def replay():
    # Exact raw hashes, decisions and summary. Allow for libm rounding only in fitted probabilities.
    import report as r
    raw,_,_=r.inputs()
    lock=read(D/'sealed.json')
    assert r.pick(raw)==(lock['blocks'],lock['empty'])
    r.check(r.ROOT,lock['after'])
    ev={g:r.risk.outcomes(g) for g in r.G};summary=read(D/'summary.json')
    f=read(D/'models.json');maxerr=0.;changed=0
    for j,w in enumerate(lock['blocks']):
        b,g=w['bug'],w['gen']
        fit=f[g][r.project(b)]
        assert set(fit['train'])=={x for x in raw[g] if r.project(x)!=r.project(b)}
        for m in A:
            z=read(D/'jobs'/f'{j:02}_{m}.json')
            q=summary['rows'][g][b][m]
            assert q['known']==[v for v in q['passed'] if ev[g][b][v[0]][2]==1]
            assert q['unknown']==[i for i,t in q['passed'] if ev[g][b][i][2] is None]
            p=r.route(m,raw[g][b],w['ids'],fit)
            assert p['parse']==z['route']['parse']
            for k in ('compile','fail'):
                for v,t in zip(p[k],z['route'][k],strict=True):
                    assert abs(v-t)<=1e-14
                    maxerr=max(maxerr,abs(v-t));changed+=int(v!=t)
            hist=[0]*5
            for i,x in enumerate(z['rows']):
                if 'decision' in x:assert r.trigger(m,p,i,fit['T'],hist)['use']==x['decision']['use']
                r.update(hist,x)
    print('Probability differences:',changed,'max abs',maxerr,'route changes: 0')
    if not changed:assert r.result()==read(D/'summary.json')
if __name__=='__main__':
    data=check()
    if sys.argv[1:]==['--json']:print(json.dumps(data,indent=2,allow_nan=False))
    else:
        assert data==read(D/'audit.json')
        if sys.argv[1:]==['--replay']:replay()
        else:assert len(sys.argv)==1
        print('OK: 468 jobs, 3512 attempts, 0 timeouts, 0 discrepancies. Fixed: true. Adaptive: false.')
