"""Independent E5 recomputation from anonymous inputs; no runtime policy import."""
import math,json,struct,hashlib,collections
from pathlib import Path
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
def check(p,h):assert hashlib.sha256((D/p).read_bytes()).hexdigest()==h,p
def eq(a,b):assert math.isclose(a,b,rel_tol=1.e-10,abs_tol=1.e-8),(a,b)
def proj(b):return b.split('-')[0]
def first_match(seq,key):
    return next((i for i,z in enumerate(seq,1) if key(z)),0)
def norm32(x):return struct.unpack('!f',struct.pack('!f',x))[0]
assert __debug__
run=read('run')
check('PLAN.md',run['plan'])
check('repeat.py',run['script'])
for k,h in read('lock')['inputs'].items():check('../'+k,h)
for k,h in run['artifacts'].items():check(k,h)
assert run['started']<=read('lock')['locked']<=read('sealed')['sealed']<=run['evaluation']<=run['finished']
arms={'light','cheap','light32','lex','win','tok','single','mean','multi'}
decisions=[];attribution=[]
for g,n in [('qwen',1509),('deepseek',1264)]:
    plans=read(g+'_plans')
    check(g+'_plans.json',read('sealed')['plans'][g])
    raw=read('../e1/'+g+'_frozen')
    old=read('../e2/'+g+'_plans')
    events=read('../e1/'+g+'_events')
    assert len(plans)==70 and plans.keys()==raw.keys()==events.keys()
    assert sum(map(len,events.values()))==n
    for b,p in plans.items():
        x=raw[b]
        cheap=old[proj(b)]['choices'][b]['cheap']
        light=x['light']['score']
        order=sorted(range(len(light)),key=lambda j:(-light[j],j))
        assert order==p['order'] and p['keep']==cheap['keep']==[j for j in order if j in cheap['keep']]
        assert set(p['arms'])==arms
        for m,a in p['arms'].items():
            base=cheap['prep']+cheap['extra_ns']/1e9
            if m=='light':base=x['light']['prep']
            if m in ('single','mean','multi'):base+=x[m]['prep']
            eq(base,a['prep'])
            assert a['ns']>=0
            if m in ('light','cheap'):continue
            ids=a['groups']
            assert len(ids)==len(order) and all(ids.index(j)==j for j in ids)
            if m in ('single','mean','multi','light32'):
                keys=[norm32(l if m=='light32' else x[m]['score'][i]/l) for i,l in enumerate(light)]
                assert ids==[keys.index(k) for k in keys]
    s=read('summary')[g]
    safe=True;votes=collections.defaultdict(list)
    for c in ('full','180','600'):
        limit=math.inf if c=='full' else int(c)
        allrows=read(g+'_'+c)
        assert allrows.keys()==arms
        for m,records in allrows.items():
            assert records.keys()==plans.keys()
            report=s['results'][c][m]
            extra=[];static=[]
            for b,r in records.items():
                p=plans[b];a=p['arms'][m];e=events[b]
                order=p['order'] if m=='light' else p['keep']
                keys=a.get('groups',list(range(len(e))))
                static.extend((b,j) for j in p['order'] if j not in order)
                # Total online decision time bounds each prefix's completion time.
                cost=a['prep']+a['ns']/1.e9
                overhead=r['ns']/1.e9
                observations={};skipped=[];done=[];ends=[];partial=None
                for i in order:
                    if cost>=limit:break
                    assert cost+overhead<limit
                    if keys[i] in observations:
                        skipped.append([i,observations[keys[i]]])
                        extra.append((b,i))
                        continue
                    cost+=e[i][0]
                    if cost>limit:
                        partial=i
                        break
                    assert cost+overhead<=limit
                    done.append(e[i]);ends.append(cost)
                    if e[i][1] in ('compile_failed','tests_failed'):observations[keys[i]]=i
                assert r['done']==len(done) and r['skips']==skipped and r['interrupted']==partial
                eq(min(limit,cost+overhead),r['spent'])
                assert r['known']==first_match(done,lambda z:z[2]==1)
                assert r['plausible']==first_match(done,lambda z:z[1]=='passed')
                if r['known']:
                    end=ends[r['known']-1]
                    assert end-1.e-8<=r['capped']<=end+overhead+1.e-8
                else:assert r['capped']==(None if c=='full' else limit)
            for key,ls in [('static',static),('dynamic',extra)]:
                z=report[key]
                assert z['count']==len(ls)
                assert z['status']==collections.Counter(events[b][i][1] for b,i in ls)
                assert sorted(z['passed'])==sorted([b,i] for b,i in ls if events[b][i][1]=='passed')
                assert sorted(z['known'])==sorted([b,i] for b,i in ls if events[b][i][2]==1)
                if m=='multi':safe=safe and not z['passed'] and not z['known']
            for k in ('ns','done','spent'):eq(report[k],math.fsum(z[k] for z in records.values()))
            for k in ('known','plausible'):assert report[k]==sorted(b for b,t in records.items() if t[k])
            eq(report['capped_total'],math.fsum(t['capped'] or 0 for t in records.values()))
            assert report['capped_values']==sum(t['capped'] is not None for t in records.values())
            for pr,t in report['projects'].items():eq(t,math.fsum(z['spent'] for b,z in records.items() if proj(b)==pr))
        for m in arms-{'multi'}:
            q=s['paired'][c][m];base=allrows[m];main=allrows['multi']
            delta={b:base[b]['spent']-main[b]['spent'] for b in plans}
            eq(q['saved'],math.fsum(delta.values()))
            for b in plans:
                eq(q['paired_seconds'][b],delta[b])
                eq(q['delete_one'][b],math.fsum(v for k,v in delta.items() if k!=b))
            eq(q['min_delete_one'],min(q['delete_one'].values()))
            missing={k:sorted(b for b in plans if base[b][k] and not main[b][k]) for k in ('known','plausible')}
            assert q['missed']==missing
            assert q['advance']==(not any(missing.values()) and q['saved']>0 and q['min_delete_one']>0)
            if c!='full':votes[m].append(q['advance'])
    def wins(ms):return all(all(votes[m]) for m in ms)
    assert s['advance']==(safe and wins(('light','cheap','light32')))
    assert s['beats_other_heads']==wins(('single','mean'))
    assert s['beats_input']==wins(('lex','win','tok'))
    decisions.append(s['advance'])
    attribution.append(s['advance'] and s['beats_other_heads'] and s['beats_input'])
    print(g,n,'candidates, 1890 rows OK')
assert run['decision']==('candidate' if all(decisions) else 'stop') and run['attribution']==all(attribution)
print('M3 OK',run['decision'],run['attribution'])
