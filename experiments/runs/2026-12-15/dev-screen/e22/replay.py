"""E22 offline stage replay. Only the registered E21 pools are visited."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import os,sys,math,json,hashlib
D=Path(__file__).resolve().parent
R=D.parent;E=R/'e21'
RUN='run_20261219_e0783bd6'
PIN={
  "e22/PLAN.md": "b42757f7767514775f105b2bf62edc2daa705c28866375468806769b0944460c",
  "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
  "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
  "e21/summary.json": "a8da4af59abb1916a9e0d885e283542fc081e375b5f849d3f4ae97900c47654a",
  "e21/finished.json": "9fc12828929cf3d5cc0f1e0128d5af90120bc929586545444730ca83a495e8a9",
  "e21/sealed.json": "cad91d19d1f63b09c2c7b04cc69a1cad319f71c376322cda5f54229887f57f16"
}
M=('fixed','direct','recent','light','single','multi')
NS=10**9
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
stamp=lambda:datetime.now(timezone.utc).isoformat()
def save(n,d):
    b=(json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode()
    if (D/n).exists():assert (D/n).read_bytes()==b
    else:
        with (D/n).open('xb') as f:f.write(b)
def choose(m,x,h):
    if m=='direct':return False
    if m=='fixed' or not h:return True
    if m=='recent':return h[-1][1]=='fail'
    # Each entry contains only a previous score and observed trigger state.
    return min(reversed(h),key=lambda y:abs(y[0]-x))[1]=='fail'
def policy(m,rows,features):
    h=[];d=[]
    for x in rows:
        comp=x['stages'].get('compile')
        if not comp or comp['returncode']!=0:continue
        i=x['i'];s=features['light']['score'][i]
        if m in ('single','multi'):s=features[m]['score'][i]/s-.5
        assert math.isfinite(s)
        use=choose(m,s,h)
        d.append([i,use])
        if use:
            t=x['trigger_state'];assert t in ('pass','fail')
            h.append((s,t))
    return d
def prepare():
    assert __debug__ and all(sha(R/n)==v for n,v in PIN.items())
    files=read(E/'finished.json')['jobs']
    assert len(files)==468 and all(sha(E/'jobs'/k)==h for k,h in files.items())
    w=read(E/'sealed.json')
    assert len(w['blocks'])==117 and len(w['empty'])==7
    features={g:read(R/'e1'/(g+'_frozen.json')) for g in ('qwen','deepseek')}
    ans=[]
    for j,b in enumerate(w['blocks']):
        q=features[b['gen']][b['bug']]
        assert q['light']['order'][:8]==b['ids']
        y=read(E/'jobs'/f'{j:02}_B3.json')
        assert (y['gen'],y['bug'],y['arm'])==(b['gen'],b['bug'],'B3')
        assert [x['i'] for x in y['rows']]==b['ids']
        assert q['light']['prep']==y['score'] and q['multi']['prep']==b['prep']['multi']
        fees={m:q[m if m in ('single','multi') else 'light']['prep'] for m in M}
        ans.append(dict(index=j,bug=b['bug'],gen=b['gen'],ids=b['ids'],fees=fees,
                        decisions={m:policy(m,y['rows'],q) for m in M}))
    return dict(run=RUN,inputs=PIN,program=sha(D/'replay.py'),empty=w['empty'],blocks=ans)
def evaluate(b,ref):
    j=b['index'];q=read(E/'jobs'/f'{j:02}_B3.json');a=read(E/'jobs'/f'{j:02}_B0.json')
    assert (a['bug'],a['gen'],a['arm'])==(b['bug'],b['gen'],'B0')
    assert not ref['wrong'] and not ref['timeout'] and q['total']==ref['total']
    costs={};delta={};obs={}
    for x,y in zip(q['rows'],a['rows'],strict=True):
        i=x['i'];assert i==y['i']
        assert {'syntax_failed':'compile_failed','trigger_failed':'tests_failed'}.get(x['status'],x['status'])==y['status']
        if 'trigger' not in x['stages']:
            assert y['status']=='compile_failed'
            continue
        old=x['stages']['trigger']['ns']+x['stages'].get('full',{}).get('ns',0)
        direct=y['stages']['full']['ns']
        assert old>0 and direct>0 and old<=x['finish_ns']-x['start_ns']
        costs[i]=[old,direct];delta[i]=old-direct;obs[i]=x['trigger_state']
    known={i for i,t in ref['known']};modes={}
    ceiling=sum(max(0,v) for v in delta.values())/NS
    for m in M:
        use=dict(b['decisions'][m]);assert use.keys()==delta.keys()
        fee=b['fees'][m];saved=0;lost=0;limit=[];passed=[];tgood=[];prefix=[]
        for x in q['rows']:
            i=x['i'];amount=0
            if i in use and not use[i]:
                amount=delta[i];lost+=int(obs[i]=='fail')
            saved+=amount
            if x['finish_ns']-x['start_ns']-amount>180*NS:limit.append(i)
            at=(x['finish_ns']-saved)/NS+fee
            assert at>=fee and (not prefix or at>=prefix[-1])
            prefix.append(at)
            if x['status']=='passed':
                passed.append([i,at])
                if i in known:tgood.append([i,at])
        assert [i for i,t in passed]==[i for i,t in ref['passed']]
        caps={str(c):dict(completed=sum(t<=c for t in prefix),passed=[i for i,t in passed if t<=c],
                     known=[i for i,t in tgood if t<=c]) for c in (180,600)}
        z=modes[m]=dict(score=fee,wall=(q['wall_ns']-saved)/NS,total=(q['wall_ns']-saved)/NS+fee,
           gross=saved/NS,skips=sum(not v for v in use.values()),missed=lost,
           passed=passed,known=tgood,first=passed[0][1] if passed else None,
           correct=tgood[0][1] if tgood else None,caps=caps,limit=limit)
        assert z['gross']<=ceiling+1e-10
        if m=='fixed':
            assert z['total']==q['total'] and z['first']==ref['first'] and z['correct']==ref['correct']
            assert all(caps[c]['completed']==v['completed'] and caps[c]['passed']==v['pass_ids'] and caps[c]['known']==v['known_ids'] for c,v in ref['caps'].items())
    return dict(costs_ns=costs,trigger=obs,ceiling=ceiling,net_ceiling=ceiling-(b['fees']['multi']-b['fees']['fixed']),methods=modes)
def summarize(rows):
    out={}
    for m in M:
        z=[r['methods'][m] for r in rows.values()]
        s=out[m]={k:math.fsum(v[k] for v in z) for k in ('score','wall','total','gross','skips','missed')}
        for k in ('first','correct'):
            t=[v[k] for v in z if v[k] is not None]
            s[k]=math.fsum(t)/len(t)
        s['limits']=sum(len(v['limit']) for v in z)
        s['loss']={c:{k:[b for b,r in rows.items() if r['methods']['fixed']['caps'][c][k] and not r['methods'][m]['caps'][c][k]]
            for k in ('passed','known')} for c in ('180','600')}
    checks={}
    for other in ('fixed','recent','light','single'):
        ds={b:r['methods'][other]['total']-r['methods']['multi']['total'] for b,r in rows.items()}
        projects=sorted({b.split('-')[0] for b in rows})
        per={i:math.fsum(v for b,v in ds.items() if b!=i) for i in ds}
        proj={p:math.fsum(v for b,v in ds.items() if b.split('-')[0]!=p) for p in projects}
        checks[other]=dict(net=math.fsum(ds.values()),individual=ds,drop=per,drop_project=proj,
            stable=min([math.fsum(ds.values()),*per.values(),*proj.values()])>0)
    z=out['multi']
    ok=(all(t['stable'] for t in checks.values()) and not any(t['limits'] for t in out.values())
        and not any(l for d in z['loss'].values() for l in d.values()) and z['first']<=out['fixed']['first'])
    return dict(methods=out,comparisons=checks,success=ok,
           ceiling=math.fsum(v['ceiling'] for v in rows.values()),net_ceiling=math.fsum(v['net_ceiling'] for v in rows.values()))
def result(d):
    ref=read(E/'summary.json');assert ref['main']
    by={'qwen':{},'deepseek':{}}
    for b in d['blocks']:
        g,k=b['gen'],b['bug'];assert k not in by[g]
        by[g][k]=evaluate(b,ref['rows'][g][k]['B3'])
    summary={g:summarize(rows) for g,rows in by.items()}
    return dict(run=RUN,rows=by,summary=summary,success=all(s['success'] for s in summary.values()))
def sanity():
    assert __debug__
    for m in M:assert choose(m,.5,[])==(m!='direct')
    hist=[(.1,'pass'),(.9,'fail')]
    assert not choose('multi',.2,hist) and choose('single',.5,hist)
    assert choose('recent',.2,hist) and not choose('recent',.2,hist[::-1])
    f={m:{'score':[.5,.5,.5,.5]} for m in ('light','single','multi')}
    q=[dict(i=i,stages={'compile':{'returncode':0}},trigger_state=t) for i,t in enumerate(('pass','fail','fail','fail'))]
    assert policy('recent',q,f)==[[0,True],[1,False],[2,False],[3,False]]
    assert policy('fixed',q,f)==[[i,True] for i in range(4)]
    print('OK synthetic tie, empty history, observed-only updates')
if __name__=='__main__':
    sanity()
    if sys.argv[1:]==['sanity']:sys.exit(0)
    assert sys.argv[1:] in (['run'],['check'])
    if sys.argv[1:]==['run']:
        assert os.getenv('CUDA_VISIBLE_DEVICES')=='' and os.nice(0)>=15 and len(os.sched_getaffinity(0))==1
        assert not (D/'summary.json').exists()
    else:assert (D/'schedule.json').is_file() and (D/'summary.json').is_file()
    d=prepare();save('schedule.json',d)
    print('FROZEN',RUN,stamp(),sha(D/'schedule.json'),flush=True)
    z=result(read(D/'schedule.json'));save('summary.json',z)
    print('CHECKED',RUN,stamp(),sha(D/'summary.json'),z['success'])
