"""E8. Reuse only the anonymous development cache. No candidate or compiler access."""
from pathlib import Path
from datetime import datetime,timezone
from time import perf_counter_ns as tic
import os,platform,sys,math,hashlib,json,struct
D=Path(__file__).resolve().parent
ROOT=D.parent
G=('qwen','deepseek')
CAPS=('180','600','full')
M=('win','lex','light32','multi')
REF=('all','prior_win','cheap')
P=('Codec','Csv','Gson','JacksonCore')
L=('ok','configuration','none')
RUN='run_20261218_23369129'
REG='c875d8b80ee12a58c3d18bed439bcd76dd864c143792393509f39e5444b0ceef'
BEFORE={
 "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
 "d10/qwen_scores.json": "58db116e29a34a4854a6d8408cc107a8e2021ec6e764bb315e03ff0a4db0ad88",
 "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
 "d10/deepseek_scores.json": "66d604909a23256423661464309c956198d4e5e596e4ece870fb9bfa97c5d760",
 "e2/deepseek_plans.json": "739c7a2c8a45d17d081e454025983143a788594c8940ec23e588828b8824ca46",
 "e2/qwen_plans.json": "3e0bb7036a5c445ad36e59668807dda4d3e6147696f5b8b34533a4fde0b78bf6",
 "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
 "d10/lock.json": "1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1",
 "e5/qwen_plans.json": "c30b9149a5cdfc822d8a4d162322fbfd5f0cf85b4fc792b0def725cb7a92882b",
 "e5/deepseek_plans.json": "20f9cace8d399d99448808d7f00746d3d471e913a430ac8924a66dc5bde086b9",
 "e7/plans.json": "dda48f25ad1c0432683bb29e1184ffb0859cecffaf5d38d581dec01e2f685ce5"
}
AFTER={
 "e1/qwen_events.json": "a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87",
 "e1/deepseek_events.json": "5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94",
 "e5/deepseek_180.json": "c31dc7782e5511d7e7d70b824c1126119b7b48db9b9e3d710d39e92499b4bcc3",
 "e5/deepseek_600.json": "35f9304391479a4920ca2bffd0765218895676c51961a4989d3894295579cf1e",
 "e5/deepseek_full.json": "8ffe65aa94ad33dff8f8abb28845c3d1890f422dae9a149be99527750a08ec83",
 "e5/qwen_180.json": "7965e9a2f81f6e98d3074580467be9a93acfd5147ffb609213734ee942bbbc65",
 "e5/qwen_600.json": "d9fa59c690588c5ff2e7cec2385d199e92c2cdf355b8e25c288f8333b36c7f50",
 "e5/qwen_full.json": "7ecc3a7b7c47f9353655dcf130b203c34c7c977d61ff376a5cdbc9b7322802d5",
 "e6/membership.json": "330cd71be75b184e0a183f4c6cb3684e35d975239350eb43f6a8f2ce2c9c7f2e",
 "e7/deepseek_180.json": "91b3670d4670c4bd426754e851d862cddb65703f9d746fc2fa277e4c8a11bd98",
 "e7/deepseek_600.json": "00977a764af9e3e7541e3cafab4d7913aeeae41dc0632ac13b035a2bd36504c5",
 "e7/deepseek_full.json": "b0dc28ab688cadfc4e21c2f836e216446678e9ed1797c915d376a12066b25c00",
 "e7/qwen_180.json": "7700bb56b5eef6dff10a29863726585deacef42857f79c607d9eb215312b819c",
 "e7/qwen_600.json": "cde1b59e2370ded7820683d5e3f8942ceedeec2358132cf3fa8eb43c750b8e08",
 "e7/qwen_full.json": "5b3ea3205b65151b412069411481c2dd4c8f23cbed8786a809e4c18d802bb14e"
}

def stamp():return datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def take(k,hashes):
    data=(ROOT/k).read_bytes()
    assert hashlib.sha256(data).hexdigest()==hashes[k],k
    return json.loads(data)
def save(name,obj):
    path=D/(name+'.json')
    with path.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(obj,separators=(',',':'),allow_nan=False)+'\n')
def project(b):return b.split('-')[0]
def groups32(x):
    by={}
    return [by.setdefault(struct.pack('!f',v),i) for i,v in enumerate(x)]
def lock_one(g,inputs):
    data=inputs['e7/plans.json']
    early=inputs['e1/'+g+'_frozen.json']
    scores=inputs['d10/'+g+'_scores.json']
    cheap=inputs['e2/'+g+'_plans.json']
    prior=inputs['e5/'+g+'_plans.json']
    assert len(data)==70 and set(map(project,data))==set(P)
    assert data.keys()==early.keys()==scores.keys()==prior.keys()
    plans={}
    for b,z in data.items():
        p=prior[b];a=p['arms'];base=cheap[project(b)]['choices'][b]['cheap']
        x=early[b];light=x['light']['score'];n=len(light)
        assert light==scores[b]['light'] and all(v>0 for v in light)
        assert p['order']==x['light']['order']==sorted(range(n),key=lambda i:(-light[i],i))
        assert p['keep']==base['keep']==[i for i in p['order'] if i in base['keep']]
        fee=base['prep']+base['extra_ns']/1e9
        assert fee==a['cheap']['prep'] and fee>=0
        t=z['data'][g]['arms']['all'];layer=t['condition']
        assert layer in L and z['bug']==b and t['check']==p['keep']
        assert (layer=='none')==(not p['keep'])
        assert not z['data'][g]['discrepancies']
        if p['keep']:assert z['data'][g]['checked']==n
        assert set(map(int,t['states']))==set(p['keep'])
        if layer=='ok':
            assert set(t['originals'])=={'ok'} and t['submitted']==p['keep']
            assert set(t['states'].values())<={'reject','retain'}
        else:assert not t['submitted'] and set(t['states'].values())<={'configuration'}
        drop=[i for i in p['keep'] if t['states'][str(i)]=='reject']
        assert set(drop)==set(map(int,t['codes']))
        assert t['order']==[i for i in p['keep'] if i not in drop]
        restore=z['checkout_ns']+z['cleanup_ns'] if p['keep'] else 0
        total=fee+(t['ns']+restore)/1e9
        heads=x['multi']['score']
        assert len(heads)==n and groups32(light)==a['light32']['groups']
        assert groups32([v/w for v,w in zip(heads,light)])==a['multi']['groups']
        arms={}
        for m in M:
            model=x['multi']['prep'] if m=='multi' else 0
            conv=a['win']['conversion_ns'] if m=='multi' else 0
            assert a[m]['prep']==fee+model and conv>=0 and a[m]['ns']>=0
            ids=a[m]['groups']
            assert len(ids)==n and all(ids.index(v)==v for v in ids)
            arms[m]=dict(groups=ids,model=model,conversion_ns=conv,group_ns=a[m]['ns'],
                         prep=total+model+(conv+a[m]['ns'])/1e9)
        plans[b]=dict(n=n,layer=layer,static=[i for i in p['order'] if i not in p['keep']],
                      syntax=drop,order=t['order'],all_prep=total,arms=arms)
    assert sum(p['n'] for p in plans.values())==dict(qwen=1509,deepseek=1264)[g]
    assert sum(len(p['order']) for p in plans.values())==dict(qwen=840,deepseek=545)[g]
    return plans

def schedule(order,groups,prep,cap,observe):
    paid=min(cap,prep);ns=0;failed={};skips=[];done=[];partial=None
    for i in order:
        if paid>=cap:break
        if groups is not None:
            t=tic()
            key=groups[i]
            trigger=failed.get(key)
            if trigger is not None:skips.append([i,trigger])
            delta=tic()-t
            ns+=delta;paid=min(cap,paid+delta/1e9)
            if paid>=cap:
                if trigger is not None:skips.pop()
                break
            if trigger is not None:continue
        result=observe(i,paid,cap)
        if result is None:
            paid=cap;partial=i;break
        dt,state=result
        paid=min(cap,paid+dt)
        done.append([i,paid])
        if groups is not None and paid<cap:
            t=tic()
            if state in ('compile_failed','tests_failed'):failed[key]=i
            delta=tic()-t
            ns+=delta;paid=min(cap,paid+delta/1e9)
    return dict(spent=paid,decision_ns=ns,skips=skips,completed=done,interrupted=partial)
def trial(order,groups,prep,limit,events):
    def observe(i,paid,cap):
        if paid+events[i][0]>cap:return None
        return events[i][0],events[i][1]
    r=schedule(order,groups,prep,limit,observe)
    # Independent outcomes become visible to reporting only here.
    done=r['completed']
    known=next((j for j,(i,t) in enumerate(done,1) if events[i][2]==1),0)
    plausible=next((j for j,(i,t) in enumerate(done,1) if events[i][1]=='passed'),0)
    r.update(done=len(done),known=known,plausible=plausible,
             capped=done[known-1][1] if known else (None if limit==math.inf else limit))
    return r
def sanity():
    e=[[1,'passed',None],[1,'test_timeout',None],[1,'compile_failed',0],[1,'passed',1],[1,'tests_failed',0],[1,'passed',1]]
    groups=[0,0,0,0,4,4]
    r=trial([0,1,2,3,4,5],groups,0,math.inf,e)
    assert r['skips']==[[3,2],[5,4]] and r['known']==0 and r['plausible']==1
    assert trial([1,3],groups,0,math.inf,e)['known']==2
    assert trial([3],groups,0,math.inf,e)['known']==1
    s=trial([2,3],groups,0,.5,e)
    assert not s['skips'] and s['interrupted']==2 and not s['done']
    assert trial([3],groups,2,1,e)['spent']==1
    assert trial([],[],0,math.inf,[])['capped'] is None
    calls=[]
    edge=trial([0],None,179.8,180,[[.2,'passed',1]])
    assert edge['known']==1 and edge['capped']==180 and edge['interrupted'] is None
    late=trial([0],None,179.8,180,[[.2001,'passed',1]])
    assert late['known']==0 and late['interrupted']==0
    def seen(i,paid,cap):
        calls.append(i)
        return (1,'tests_failed')
    assert schedule([2,3,0],groups,0,10,seen)['skips']==[[3,2],[0,2]] and calls==[2]
    print('M0 OK',stamp())
def stage():
    assert __debug__ and sha(D/'PLAN.md')==REG
    inputs={k:take(k,BEFORE) for k in BEFORE}
    assert len(inputs['e1/lock.json']['blocks'])==24
    assert inputs['e1/lock.json']['input_hash']==inputs['d10/lock.json']['input_hash']
    return {g:lock_one(g,inputs) for g in G}
def run():
    assert __debug__ and not os.environ.get('CUDA_VISIBLE_DEVICES') and os.nice(0)>=10
    assert not list(D.glob('*.json'))
    start=stamp()
    plans=stage()
    save('lock',dict(run_id=RUN,start=start,phase='development',before=BEFORE,after=AFTER,
                     plan=REG,script=sha(D/'feedback.py'),report=sha(D/'report.py')))
    for g in G:save(g+'_plans',plans[g])
    save('sealed',dict(sealed=stamp(),files={k.name:sha(k) for k in sorted(D.glob('*.json'))}))
    print('M1 OK',stamp(),flush=True)
    evaluate=stamp()
    obs={k:take(k,AFTER) for k in AFTER}
    for g in G:
        plans=read(D/(g+'_plans.json'))
        ev=obs['e1/'+g+'_events.json']
        assert plans.keys()==ev.keys()
        for b,p in plans.items():
            assert p['n']==len(ev[b])
            assert all(dt>=0 and state in ('passed','test_timeout','compile_failed','tests_failed') for dt,state,label in ev[b])
            assert all(ev[b][i][1]=='compile_failed' for i in p['static']+p['syntax'])
        for c in CAPS:
            limit=math.inf if c=='full' else int(c)
            prior=obs['e7/'+g+'_'+c+'.json']['all']
            record={m:{} for m in M}
            for j,(b,p) in enumerate(plans.items()):
                baseline=trial(p['order'],None,p['all_prep'],limit,ev[b])
                for k in ('spent','known','plausible','done','interrupted','capped'):
                    assert baseline[k]==prior[b][k],(g,c,b,k)
                offset=(j+CAPS.index(c)+G.index(g))%len(M)
                for m in M[offset:]+M[:offset]:
                    a=p['arms'][m]
                    record[m][b]=trial(p['order'],a['groups'],a['prep'],limit,ev[b])
            save(g+'_'+c,record)
            print('M2',g,c,len(plans)*len(M),stamp(),flush=True)
    save('run',dict(run_id=RUN,phase='development',nice=os.nice(0),gpu=False,python=platform.python_version(),
                    evaluated=evaluate,finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
if __name__=='__main__':
    assert __debug__
    if sys.argv[1:] == ['sanity']:
        sanity()
        print('frozen plan counts',[(k,len(v)) for k,v in stage().items()])
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('expected sanity or run')
