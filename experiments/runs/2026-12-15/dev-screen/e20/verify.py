"""Offline cross-check of the frozen E20 development run. No candidate execution."""
import hashlib, json, math, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
D = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_bytes())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
NS = 10**9
A = ('B0','B1','B2','B3','B4','Ours','L0','M0')
def check():
    assert __debug__
    lock,ready,fin,summary = [read(D/(n+'.json')) for n in ('sealed','ready','finished','summary')]
    assert len({r['run'] for r in [lock,ready,fin,summary]}) == 1
    for k,h in {**lock['files'],**ready['hashes']}.items():
        assert sha(D/k) == h
    assert len(fin['jobs']) == 128 and fin['jobs'] == {f.name:sha(f) for f in (D/'jobs').glob('*.json')}
    assert len(lock['blocks']) == 16
    lines = (D/'run.log').read_text(encoding='utf8').splitlines()
    assert len(lines)==258 and lines[0].startswith('READY '+lock['run']) and lines[-1].startswith('E20 completed and checked '+lock['run'])
    totals = Counter()
    out = {}
    timeouts, mismatch, fallback = [],[],[]
    last = datetime.fromisoformat(ready['at'])
    models=read(D/'models.json')
    for j,w in enumerate(lock['blocks']):
        b,g,ids=w['bug'],w['gen'],w['ids']
        assert len(set(ids))==len(ids)==8
        assert w['methods']==[A[(z+j)%8] for z in [0,1,7,2,6,3,5,4]]
        base=read(D/'jobs'/f'{j:02}_B0.json')['rows']
        folds=models[g][b.split('-')[0]]
        assert len({n.split('-')[0] for n in folds['train']})==3 and all(not n.startswith(b.split('-')[0]+'-') for n in folds['train'])
        for pos,m in enumerate(w['methods']):
            key=f'{j:02}_{m}'
            k=2*(8*j+pos)+1
            assert lines[k].startswith(f'START {key} {b} {g} ') and lines[k+1].startswith(f'DONE {key} ')
            z=read(D/'jobs'/(key+'.json'))
            assert (z['run'],z['arm'],z['bug'],z['gen'])==(lock['run'],m,b,g)
            assert last <= datetime.fromisoformat(z['start']) <= datetime.fromisoformat(z['finished'])
            last=datetime.fromisoformat(z['finished'])
            assert [v['i'] for v in z['rows']]==ids
            cost=w['prep']['multi' if m in ('Ours','M0') else 'light']
            assert z['score']==cost and z['total']==z['wall_ns']/NS+cost
            a=summary['rows'][g][b][m]
            assert a['wall']==z['wall_ns']/NS and a['total']==z['total'] and a['score']==cost
            path=z['route']
            diag=z['parse']
            assert bool(diag)==path['parse']==(m in ('B1','B3') if m in A[:4] else .5*folds['C']*sum(path['compile'])>2)
            previous=z['risk_ns']+(diag['ns'] if diag else 0)
            if diag:
                assert diag['ns']>=diag['checkout']['ns']+diag['java_ns']
                if diag['config']!='ok':
                    assert diag['states']==['configuration']*8
                    fallback.append(key)
            wrong=[]; by=Counter(); times=Counter()
            if diag:times['syntax']=diag['ns']
            hist=[0,0,0.,0,0.]
            for t,(x,y) in enumerate(zip(z['rows'],base,strict=True)):
                assert x['i']==y['i'] and previous<=x['start_ns']<=x['finish_ns']<=x['end_ns']<=z['wall_ns']
                previous=x['end_ns']
                steps=x['stages']; status=x['status']
                by[status]+=1
                assert status in ('syntax_failed','compile_failed','trigger_failed','tests_failed','full_timeout')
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
                        if m in A[:4]:want=m in ('B2','B3')
                        else:
                            prob=(path['fail'][t]+h)/(2+n)
                            full=(2*folds['T']+fs)/(2+nf)
                            one=(.8*folds['T']+ts)/(2+n)
                            want=prob*full>one
                            assert [x['decision'][f] for f in ('prob','full','one')]==[prob,full,one]
                        assert ('trigger' in steps)==want==x['decision']['use']
                        if want:
                            tr=steps['trigger']
                            assert tr['returncode']==0 and not tr['timeout'] and tr['failures'] in (0,1)
                            assert (x['trigger_state']=='fail')==(tr['failures']==1)==(status=='trigger_failed')
                            hist[0]+=1;hist[1]+=tr['failures'];hist[2]+=tr['ns']/NS
                        if status=='trigger_failed':assert 'full' not in steps
                        elif status=='full_timeout':
                            assert steps['full']['timeout'] and (x['finish_ns']-x['start_ns'])>=180*NS
                            timeouts.append([g,b,m,x['i'],steps['full']['ns']])
                        else:
                            f=steps['full']
                            assert not f['timeout'] and f['returncode']==0 and f['failures']>0
                            hist[3]+=1;hist[4]+=f['ns']/NS
                assert sum(v['ns'] for v in steps.values())<=x['finish_ns']-x['start_ns']
                for name,rec in steps.items():
                    times[name]+=rec['ns']
                    totals[name]+=1
                    assert rec.get('timeout',False)==(status==name+'_timeout')
                canonical={'syntax_failed':'compile_failed','trigger_failed':'tests_failed'}.get(status,status)
                if canonical!=y['status']:
                    wrong.append([x['i'],y['status'],status]);mismatch.append([g,b,m,*wrong[-1]])
            assert a['wrong']==wrong and a['types']==by and not a['passed'] and not a['known'] and a['first']==a['correct']==None
            assert set(a['times'])==set(times) and all(math.isclose(a['times'][p],v/NS,abs_tol=1e-10) for p,v in times.items())
            for cap in (180,600):
                n=sum(cost+x['finish_ns']/NS<=cap for x in z['rows'])
                assert a['caps'][str(cap)]==dict(completed=n,pass_ids=[],known_ids=[])
    for g,S in summary['summary'].items():
        assert not S['main']
        rows=summary['rows'][g];assert len(rows)==8
        out[g]={}
        for m in A:
            v=S['methods'][m]
            for k in ('score','wall','total','timeout','fallback','triggers','syntax'):
                assert math.isclose(sum(a[m][k] for a in rows.values()),v[k],abs_tol=1e-10)
            out[g][m]=dict(wall=v['wall'],score=v['score'],total=v['total'],syntax_s=v['times'].get('syntax',0),trigger_s=v['times'].get('trigger',0),caps={c:sum(r[m]['caps'][c]['completed'] for r in rows.values()) for c in ['180','600']})
        for name,c in S['comparisons'].items():
            m,n=name.split('-')
            d={b:r[n]['total']-r[m]['total'] for b,r in rows.items()}
            assert c['individual']==d
            assert all(math.isclose(sum(t for b,t in d.items() if b!=i),v,abs_tol=1e-10) for i,v in c['drop'].items())
            assert all(math.isclose(sum(t for b,t in d.items() if b.split('-')[0]!=i),v,abs_tol=1e-10) for i,v in c['drop_project'].items())
            assert c['comparable']==(g=='qwen') and c['stable']==(min([sum(d.values()),*c['drop'].values(),*c['drop_project'].values()])>0)
            assert c['success']==(c['comparable'] and c['stable'])
    assert not summary['main'] and len(mismatch)==6 and len(timeouts)==2 and len(fallback)==24
    assert all(row[:2]==['deepseek','JacksonCore-3'] and row[3]==3 for row in timeouts+mismatch)
    return dict(run=lock['run'],jobs=128,attempts=1024,requests=128,stage_counts=dict(totals),timeouts=timeouts,discrepancies=mismatch,config_fallback=fallback,methods=out,main=False)
def replay():
    # Exact raw hashes, decisions and summary. Allow for libm rounding only in fitted probabilities.
    import report as r
    raw,_,_=r.inputs()
    lock=read(D/'sealed.json')
    assert r.pick(raw)==lock['blocks']
    f=read(D/'models.json');maxerr=0.;changed=0
    for j,w in enumerate(lock['blocks']):
        b,g=w['bug'],w['gen']
        fit=f[g][r.project(b)]
        assert set(fit['train'])=={x for x in raw[g] if r.project(x)!=r.project(b)}
        for m in A:
            z=read(D/'jobs'/f'{j:02}_{m}.json')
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
        print('OK: 128 jobs, 1024 attempts, 2 timeouts, 6 discrepancies, no passes. Gate: false.')
