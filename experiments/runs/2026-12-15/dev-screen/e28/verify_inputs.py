"""Verify the ordinal manifest and schedule in isolation, before inspecting any outcomes."""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib,json
D=Path(__file__).resolve().parent
get=lambda p:json.loads(p.read_bytes())
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
w=get(D/'sealed.json')
prior=get(D.parent/'e27/sealed.json')
for k,h in w['program'].items():assert digest(D/k)==h
assert digest(D/'preflight.json')==w['preflight'] and get(D/'preflight.json')['ok']
assert digest(D/'score_ns.json')==w['score_ns']
assert w['raw_digest']=='f982e32f1f0710828ace3d563fbfc888137613416479e020e0709ca0ebc8edac'
assert w['metadata']==prior['metadata'] and not w['gpu']
assert len(w['cases'])==140 and len(w['plan'])==246
assert len({(d['gen'],d['bug']) for d in w['cases']})==140
scheduled={(j['source'],j['k']):j for j in w['plan']}
assert len(scheduled)==246
levels=defaultdict(Counter);seen=set();pairs=0;fees=get(D/'score_ns.json')
for g in ('qwen','deepseek'):
    original=get(D.parent/'e1'/(g+'_frozen.json'))
    for row in w['cases']:
        if row['gen']!=g:continue
        i=row['index'];bug=row['bug']
        assert row==w['cases'][i] and bug in original
        ranks=original[bug]['light']['order']
        v=row['levels']
        first=v['50']['first']
        assert sorted(k for k,a in first)==list(range(len(ranks)))
        assert (row['status']=='generated')==bool(ranks)
        for k in [10,20,50]:
            part=v[str(k)]
            assert part['first']==[[n,t] for n,t in first if t<k]
            assert part['ids']==[n for n in ranks if n in {j for j,t in first if t<k}]
            size=len(part['ids'])
            assert part['draws']==sum(part['parse_counts'].values())==(k if ranks else 0)
            assert part['parsed']==size+part['duplicates'] and 0<=size<=part['parsed']<=part['draws']
            q=part['origin'];tot=levels[g+'_'+str(k)]
            tot.update(dict(defects=1,unique=size,draws=part['draws'],parsed=part['parsed']));tot[q]+=1
            if q=='E28':
                p=scheduled[i,k];seen.add((i,k))
                assert p['fee']['light']==fees[i][str(k)]/1e9>0
                assert p['orders']['light']==part['ids'] and sorted(p['arms'])==['B0','B3']
                assert p['bug']==bug and p['gen']==g and size>0
                pairs+=size
            elif q=='share10':
                assert k==20 and v['10']['origin']=='E28' and part['ids']==v['10']['ids']
            elif q=='E27':
                donor=w['cases'][part['donor']];b=prior['plan'][donor['historical']]
                assert donor['bug']==b['bug']==bug and donor['gen']==b['gen'] and size==b['n']
                if b['gen']==g:assert b['orders']['light']==part['ids']
            else:assert q=='empty' and size==0
assert seen==set(scheduled) and pairs==2040
assert [p['index'] for p in w['plan']]==list(range(246))
for name,z in levels.items():
    g,k=name.split('_')
    assert z['defects']==70
    c=w['counts'][g][k]
    assert all(z[t]==c[t] for t in ['draws','parsed','unique'])
    assert all(z[t]==n for t,n in c['origins'].items())
print(json.dumps(dict(run=w['run'],sealed_sha256=digest(D/'sealed.json'),new_pairs=len(seen),jobs=2*len(seen),
    executions=2*pairs,levels=levels,all_ordinal_checks=True),sort_keys=True,indent=2))
