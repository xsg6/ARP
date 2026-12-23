"""Offline check of anonymized E32 coverage and arm order. No results."""
from pathlib import Path
from collections import Counter
import hashlib,json,math
D=Path(__file__).resolve().parent
read=lambda f:json.loads((D/f).read_bytes())
sha=lambda f:hashlib.sha256((D/f).read_bytes()).hexdigest()
w=read('sealed.json');cohorts=read('roster.json')
assert read('preflight.json')['ok'] and sha('preflight.json')==w['preflight']
assert sha('roster.json')=='8e3a297201ca0bc4b28df12132bafac4b93bc64085ea0f3425ea2adb6bc722ea'
for k,h in {**w['pins'],**w['program']}.items():assert sha(k)==h
pool={(p['bug'],p['gen']):p for p in w['plan']}
empty=set(map(tuple,w['empty']))
assert not set(pool)&empty and len(pool)==len(w['plan'])==659 and len(empty)==len(w['empty'])==73
expected={(n,g) for phase in cohorts.values() for n in phase for g in ('qwen','deepseek')}
assert expected==set(pool)|empty
sequence=[];off=Counter();counts={};groups={}
for phase,ids in cohorts.items():
    assert len(ids)==len(set(ids))==(323 if phase=='independent' else 43)
    for i,b in enumerate(ids):
        assert w['metadata'][b]['phase']==phase
        for g in (('deepseek','qwen') if i%2 else ('qwen','deepseek')):
            c=w['coverage'][g][b]
            k=b.split('-')[0]
            z=counts.setdefault(phase,{}).setdefault(g,Counter())
            for t in (z,groups.setdefault(k,{}).setdefault(g,Counter())):
                t['assigned']+=1;t[c['status']]+=1;t['nonempty']+=int(c['n']>0)
                t['eligible']+=int(w['metadata'][b]['eligible'])
                t['draws']+=c['draws'];t['unparsed']+=c['draws']-c['parsed']
                t['duplicates']+=c['parsed']-c['n'];t['candidates']+=c['n']
            assert 0<=c['n']<=c['parsed']<=c['draws']<=50
            if (b,g) in empty:
                assert c['n']==0
                continue
            e=pool[b,g];j=off[g,k];off[g,k]+=1
            assert e['index']==len(sequence) and e['phase']==phase and e['n']==c['n']>0
            assert e['arms']==[['B0','B3','M3','M0'],['B3','M0','B0','M3'],['M0','M3','B3','B0'],['M3','B0','M0','B3']][j%4]
            assert set(e['orders'])==set(e['fee'])=={'light','multi'}
            assert all(sorted(o)==list(range(c['n'])) for o in e['orders'].values())
            assert all(math.isfinite(v) and v>=0 for v in e['fee'].values())
            sequence.append(e)
assert sequence==w['plan']
out=dict(run=w['run'],sealed=sha('sealed.json'),cohorts=counts,projects=groups,nonempty=len(pool),empty=len(empty),
         arms=4*len(pool),requests=sum(e['n'] for e in sequence),processing=sum(4*e['n'] for e in sequence))
assert out['processing']==54064
f=D/'coverage.json'
if not f.exists():f.write_bytes((json.dumps(out,indent=2)+'\n').encode())
assert read('coverage.json')==out
print(json.dumps(counts))
print('ok',out['processing'],out['sealed'])
