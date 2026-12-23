"""Build the frozen development prefixes in memory. Only ordinals may be exported."""
import os, sys, hashlib, json, re, collections, shutil
from pathlib import Path
from time import perf_counter_ns as clock
if not __debug__:raise SystemExit('assertions required')
ROOT=Path(__file__).resolve().parent.parent
X=ROOT.parent/'expanded-validation-20261214'
B=ROOT.parent/'budgeted-repair-20261213'
OLD=ROOT/'e27'
G=('qwen','deepseek')
K=(10,20,50)
pins={
 'dev-screen-20261215/d10/qwen_scores.json':'58db116e29a34a4854a6d8408cc107a8e2021ec6e764bb315e03ff0a4db0ad88',
 'dev-screen-20261215/d10/deepseek_scores.json':'66d604909a23256423661464309c956198d4e5e596e4ece870fb9bfa97c5d760',
 'dev-screen-20261215/e27/sealed.json':'0442a8fc82006e83b0e5b1e9cc72f3567d7544784e9d5c128d12dca9295713eb',
 'dev-screen-20261215/e27/finished.json':'cfbb401c439489545b8d7ce9a44f8a990cbd4cba0cf84c8af6d1181f40983a78',
 'dev-screen-20261215/e27/trial.py':'03d8b42e00998eecfdc6e0b042f033e4561dcccfefb3e145c886a9a763ed6fa5',
 'dev-screen-20261215/e27/check.py':'ea5fd758ec408de84e1a87f5b51327b1eacd6867d4ffaca1d38b9d2ece791362',
 'dev-screen-20261215/e1/qwen_frozen.json':'36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb',
 'dev-screen-20261215/e1/deepseek_frozen.json':'fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a',
 'expanded-validation-20261214/formats.py':'ea36b7f6bf9cd2de79d84ed14ce1ffa99f5b35152602c496a8157fb17826c57d',
 'expanded-validation-20261214/shared.py':'e59fd01e1b2c9d84b1f1352961632399750a6d06bcd920bb10b20dddee7a5bbf',
 'expanded-validation-20261214/generate.py':'0336c64f051ba76eb05a93c9f2801f1cfa56217fc55d0acef5a14ff1f7bc5b75',
 'budgeted-repair-20261213/common.py':'2833bc97a125e3d0608c45d14ab4d0e75d9704d7f971fdd2f2b7265c552f9772',
 'budgeted-repair-20261213/policy.py':'047cca93d1ca716482212d15b8a10883258cecf4cfc612d64aaabb87324520db',
 'budgeted-repair-20261213/transfer.py':'d11c78a5e30de59559dbb7167187625ec3cf8925bbb09ba7104db70d22846ff6',
 'budgeted-repair-20261213/light.joblib':'e2fe0694d3d520c39f24b67c03e916ec7dacb1cc080e25ca1f93da7632189e90',
 'full-analysis-code/full_suite.py':'4fca440255c456c1861204a64e78598572fd8783cf178ee6a8636679c5349c08'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def verify():
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and len(os.sched_getaffinity(0))==1 and os.nice(0)>=15
    for k,v in pins.items():
        p=ROOT.parent/k
        assert p.resolve()==p and sha(p)==v,k
def orderpairs(case,offsets):
    # Balance prefix order (outer) and within-pair order by project and source.
    x=case['levels'];todo=[]
    for k in (10,20):
        t=x[str(k)]
        if 'donor' in t:t['origin']='E27'
        elif not t['ids']:t['origin']='empty'
        elif t['ids']==x['50']['ids']:t['origin']='E27'
        elif k==20 and t['ids']==x['10']['ids']:t['origin']='share10'
        else:
            t['origin']='E28'
            todo.append(k)
    x['50']['origin']='E27' if x['50']['ids'] else 'empty'
    key=(case['gen'],case['bug'].split('-')[0],tuple(todo))
    v=offsets[key];offsets[key]+=1
    if v%2:todo.reverse()
    out=[]
    for k in todo:
        flip=(v//2+int(k==20))%2 if len(todo)==2 else v%2
        out.append((k,['B3','B0'] if flip else ['B0','B3']))
    return out
def census(fees=None):
    verify()
    sys.path[:0]=[str(X),str(B)]
    import formats as F,common as C
    from transfer import convert
    import policy
    policy.torch.set_num_threads(1)
    assert Path(F.fs.__file__).resolve()==ROOT.parent/'full-analysis-code/full_suite.py'
    assert Path(policy.__file__).resolve()==B/'policy.py'
    assert Path(F.__file__).resolve()==X/'formats.py'
    lm=policy.joblib.load(B/'light.joblib')
    assert lm[0].n_jobs==1
    prior=read(OLD/'sealed.json')
    old={(p['bug'],p['gen']):p for p in prior['plan']}
    empty=set(map(tuple,prior['empty']))
    frozen={g:read(ROOT/'e1'/(g+'_frozen.json')) for g in G}
    for g in G:
        prev=read(ROOT/'d10'/(g+'_scores.json'))
        assert prev.keys()==frozen[g].keys()
        for b in prev:frozen[g][b]['generation']=prev[b]['generation']
    assert len(old)==133 and len(empty)==7
    names=sorted(prior['metadata'],key=lambda b:C.digest('E28|'+b))
    assert len(names)==70 and set(names)==set(frozen['qwen'])==set(frozen['deepseek'])
    pairs_by_content={};index=[];data={};offsets=collections.Counter();jobs=[];raw=hashlib.sha256()
    def private(p):
        assert p.is_file() and p.resolve()==p
        payload=p.read_bytes();raw.update(hashlib.sha256(payload).digest())
        return json.loads(payload)
    for j,b in enumerate(names):
        assert re.fullmatch(r'(Codec|Csv|Gson|JacksonCore)-[0-9]+',b)
        meta=prior['metadata'][b]
        for g in G[::(-1)**j]:
            tag=C.GEN[G.index(g)]
            folder=X/'pools'/tag
            info=private(folder/'generation'/(b+'.json'))
            assert info['phase']=='development' and info['defect']==b and info['model']==tag
            assert info['status'] in ('generated','ineligible','prompt_too_long')
            total=info['draws'];assert total==(50 if info['status']=='generated' else 0)
            assert (b,g) in (old if total else empty)
            record=dict(bug=b,gen=g,status=info['status'],index=len(index),levels={},
                        historical=old[b,g]['index'] if total else None)
            index.append(record)
            draws=[];ids=sorted(info['ids']);byid={v:i for i,v in enumerate(ids)}
            assert len(byid)==info['unique']==len(frozen[g][b]['generation'])
            assert {p.name for p in (folder/'draws'/b).glob('*.json')}=={str(a)+'.json' for a in range(0,total,2)}
            if total:
                c=private(C.NEW/'roster'/(b+'.json'))
                assert c['id']==b and c['project']+'-'+c['bug']==b and c['harness']=='2.0.1/java8'
                assert all(not Path(r['file']).is_absolute() and '..' not in Path(r['file']).parts for r in c['regions'])
                trigger=C.HOME/'tools/defects4j/framework/projects'/c['project']/'trigger_tests'/c['bug']
                assert sha(trigger)==meta['trigger_sha']
                names_t=sorted(set(re.findall(r'^--- ([A-Za-z0-9_.$]+::[A-Za-z0-9_$]+)\s*$',trigger.read_text(),re.M)))
                assert names_t and len(names_t)==meta['triggers']
                assert info['prefix']==F.prefix(c)
            times={};earlier=set()
            for k in K:
                while len(draws)<min(k,total):
                    a=len(draws);chunk=private(folder/'draws'/b/(str(a)+'.json'))
                    assert len(chunk)==2
                    for d in chunk:
                        assert d['draw']==len(draws) and d['assistant_prefix']==info['prefix']
                        string=d['assistant_prefix']+d['raw']
                        assert C.digest(string)==d['raw_sha256']
                        assert F.parse(string,c)==(d['replacements'],d['parse'])
                        draws.append(d)
                cs=F.fs.defect_candidates(c,draws) if total else []
                new={p['id'] for p in cs}
                assert earlier<=new<=set(ids);earlier=new
                if k==50:assert [x['id'] for x in cs]==info['ids']
                count=sum(d['replacements'] is not None for d in draws)
                level=record['levels'][str(k)]=dict(draws=len(draws),parsed=count,duplicates=count-len(cs),
                    parse_counts=dict(collections.Counter(d['parse'] for d in draws)),ids=[],first=[])
                if not cs:continue
                start=clock()
                rows=[C.public_input(convert(x)) for x in cs]
                order,audit=policy.schedule(rows,'light',lm,None)
                times[k]=clock()-start
                assert audit['calls']==0 and set(order)==new and len(order)==len(cs)
                u=frozen[g][b]
                for x in cs:
                    i=byid[x['id']]
                    assert x['source_draws'] and max(x['source_draws'])<k
                    assert x['gen_score']==u['generation'][i]
                    assert abs(audit['scores'][x['id']]-u['light']['score'][i])<1e-12
                pairs_by_content.setdefault((b,tuple(order)),[]).append((record,k))
                level['ids']=[byid[x] for x in order]
                level['first']=[[byid[x['id']],min(x['source_draws'])] for x in cs]
                if k==50:
                    assert level['ids']==old[b,g]['orders']['light']==u['light']['order']
                    items=[None]*len(ids)
                    for v in cs:
                        items[byid[v['id']]]=dict(regions=c['regions'],replacements=v['replacements'])
                    data[record['index']]=(c,items,names_t)
            if fees is not None:fees.append({str(k):times.get(k,0) for k in K})
    # Share any exact ordered list, including the one cross-source list.
    for eq in pairs_by_content.values():
        full=[r for r,k in eq if k==50]
        if full:
            assert len(full)==1
            for r,k in eq:
                r['levels'][str(k)]['donor']=full[0]['index']
        else:
            assert len({a['gen'] for a,k in eq})==1
    for record in index:
        for k,arms in orderpairs(record,offsets):
            jobs.append(dict(index=len(jobs),source=record['index'],bug=record['bug'],gen=record['gen'],k=k,
                orders=dict(light=record['levels'][str(k)]['ids']),arms=arms))
    assert len(index)==140 and len(data)==133
    assert [sum(len(i['levels']['50']['ids']) for i in index if i['gen']==g) for g in G]==[1509,1264]
    return dict(inputs=pins,raw_digest=raw.hexdigest(),cases=index,plan=jobs,metadata=prior['metadata']),data
def counts(lock):
    return {g:{str(k):dict(draws=sum(r['draws'] for r in ls),parsed=sum(r['parsed'] for r in ls),
                    unique=sum(len(r['ids']) for r in ls),origins=dict(collections.Counter(r['origin'] for r in ls)))
                    for k in K for ls in [[a['levels'][str(k)] for a in lock['cases'] if a['gen']==g]]} for g in G}
if __name__=='__main__':
    c,_=census()
    print(json.dumps(counts(c)),len(c['plan']),sum(len(t['orders']['light']) for t in c['plan']),c['raw_digest'])
