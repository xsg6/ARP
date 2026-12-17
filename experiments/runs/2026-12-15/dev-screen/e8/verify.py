"""Recompute E8 from the anonymized caches without importing the experiment."""
import math,hashlib,json,sys,struct
from collections import Counter
from itertools import combinations
from pathlib import Path
D=Path(__file__).resolve().parent
def read(p):
    return json.loads((D/p).read_bytes())
def check(path,h):
    assert hashlib.sha256((D/path).read_bytes()).hexdigest()==h,path
def eq(a,b):
    assert math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-11),(a,b)
def project(b):return b.split('-')[0]
def prior(path):return read('../'+path)
def first(a,f):return next((j for j,i in enumerate(a,1) if f(i)),0)
def provenance():
    run=read('run.json');s=read('sealed.json');lock=read('lock.json')
    assert run['run_id']==lock['run_id']==summary['run_id'] and lock['phase']=='development'
    assert lock['start']<=s['sealed']<=run['evaluated']<=run['finished']
    for doc,field in [(run,'artifacts'),(s,'files')]:
        for k,v in doc[field].items():check(k,v)
    for k,v in [('feedback.py','script'),('PLAN.md','plan'),('report.py','report')]:check(k,lock[v])
    for k,v in {**lock['before'],**lock['after']}.items():check('../'+k,v)
    assert prior('e1/lock.json')['input_hash']==prior('d10/lock.json')['input_hash']
def verify_inputs(g,pp,e,n,totals):
    ps=prior('e5/'+g+'_plans.json')
    x=prior('e1/'+g+'_frozen.json')
    y=prior('e2/'+g+'_plans.json')
    z=prior('d10/'+g+'_scores.json')
    assert pp.keys()==e.keys()==ps.keys()==x.keys()==z.keys()==syntax.keys() and len(pp)==70
    assert sum(len(v) for v in e.values())==n
    for b,p in pp.items():
        base=ps[b];ch=y[project(b)]['choices'][b]['cheap'];item=syntax[b];a=item['data'][g]['arms']['all']
        assert p['n']==len(e[b]) and p['layer']==a['condition']
        assert base['keep']==ch['keep']==a['check']
        assert p['order']==a['order']==[i for i in ch['keep'] if str(i) not in a['codes']]
        assert p['syntax']==[i for i in ch['keep'] if str(i) in a['codes']]
        assert p['static']==[i for i in base['order'] if i not in ch['keep']]
        assert sorted(p['order']+p['static']+p['syntax'])==list(range(p['n']))
        assert all(e[b][i][1]=='compile_failed' for i in p['syntax']+p['static'])
        ns=a['ns']+(item['checkout_ns']+item['cleanup_ns'] if ch['keep'] else 0)
        prep=ch['prep']+ch['extra_ns']*1e-9+ns*1e-9
        eq(p['all_prep'],prep)
        for m,v in p['arms'].items():
            arm=base['arms'][m]
            assert v['groups']==arm['groups']
            if m in ('light32','multi'):
                values=[struct.pack('!f',val if m=='light32' else x[b]['multi']['score'][i]/val)
                        for i,val in enumerate(z[b]['light'])]
                assert v['groups']==[values.index(s) for s in values]
            eq(v['model'],x[b]['multi']['prep'] if m=='multi' else 0)
            assert v['conversion_ns']==(base['arms']['win']['conversion_ns'] if m=='multi' else 0)
            assert v['group_ns']==arm['ns']
            eq(v['prep'],prep+v['model']+1e-9*(arm['ns']+v['conversion_ns']))
    for key,c in totals.items():
        a=[p for b,p in pp.items() if key in ('total',project(b),p['layer'])]
        assert len(a)==c['n'] and sum(p['n'] for p in a)==c['pool']
        for attr in ('static','syntax','remaining'):
            assert sum(len(p[attr if attr!='remaining' else 'order']) for p in a)==c[attr]
        eq(c['baseline'],sum(v['all_prep'] for v in a))
        for m in M:eq(c['prep'][m],sum(v['arms'][m]['prep'] for v in a))
def check_row(r,p,events,limit,m):
    a=p['arms'][m] if m!='all' else None
    spent=a['prep'] if a else p['all_prep']
    overhead=0 if not a else r['decision_ns']/1e9
    assert overhead>=0
    done=[];skips=[];cut=None;ends=[]
    for i in p['order']:
        if spent>=limit:break
        assert spent+overhead<limit
        prev=[] if not a else [j for j in done if a['groups'][j]==a['groups'][i] and
                               events[j][1] in ('tests_failed','compile_failed')]
        if prev:
            skips.append([i,prev[-1]])
            continue
        spent+=events[i][0]
        if spent>limit:cut=i;break
        assert spent+overhead<=limit
        done.append(i);ends.append(spent)
    assert r['interrupted']==cut and r['done']==len(done) and r['skips']==skips
    eq(r['spent'],min(spent+overhead,limit))
    if a:
        assert done==[i for i,t in r['completed']]
        for k,(i,t) in enumerate(r['completed']):assert ends[k]-1e-8<=t<=ends[k]+overhead+1e-8
    rank=first(done,lambda i:events[i][2]==1)
    assert r['known']==rank and r['plausible']==first(done,lambda i:events[i][1]=='passed')
    if rank:
        assert ends[rank-1]-1e-8<=r['capped']<=ends[rank-1]+overhead+1e-8
        if a:eq(r['capped'],r['completed'][rank-1][1])
    else:assert r['capped']==(None if math.isinf(limit) else limit)
def verify_audit(g,batch,m,record,old,events,plans,cases):
    lines=[];removed=[];mismatch=[]
    for b,p in plans.items():
        a=membership[b]['data'][g]['audit']
        proof={frozenset([i,j]):v for i,j,v in a['pairs']}
        before=dict(old[m][b]['skips']);now=dict(batch[b]['skips']);ev=events[b]
        for i,j in now.items():
            cause='same' if before.get(i)==j else 'changed' if i in before else 'new'
            reason=proof.get(frozenset([i,j]),'outside')
            if m=='win':assert reason!='outside'
            lines.append([b,i,j,cause,before.get(i),reason,ev[i][1],ev[j][1],ev[i][2],ev[i][0],p['layer']])
        removed.extend([b,i,j] for i,j in before.items() if i not in now)
        ids=p['arms'][m]['groups']
        mismatch.extend([b,i,j,ev[i][1],ev[j][1]] for i,j in combinations(p['order'],2)
                        if ids[i]==ids[j] and ev[i][1]!=ev[j][1])
    assert cases==dict(lines=lines,removed=removed,conflicts=mismatch)
    for k,idx in [('changes',3),('sources',5),('outcome',6)]:assert record[k]==Counter(v[idx] for v in lines)
    assert record['harm']==[v[:3] for v in lines if v[6]=='passed' or v[8]==1]
    assert record['conflicts']==len(mismatch) and record['no_longer']==len(removed)
    assert record['mismatches']==sum(v[6]!=v[7] for v in lines)
    assert record['online_ns']==sum(v['decision_ns'] for v in batch.values())
    eq(record['gross'],sum(v[9] for v in lines))
def check_group(g,n):
    s=summary['generators'][g];e=prior('e1/'+g+'_events.json')
    plans=read(g+'_plans.json')
    verify_inputs(g,plans,e,n,s['cost'])
    saved=read(g+'_pairs.json');ids=saved['ids']
    assert len(ids)==len(set(ids))==70 and set(ids)==set(plans)
    cases=read(g+'_audit.json')
    for c in ('180','600','full'):
        limit=math.inf if c=='full' else int(c)
        batch=read(g+'_'+c+'.json')
        base=prior('e7/'+g+'_'+c+'.json')['all']
        old=prior('e5/'+g+'_'+c+'.json')
        data=s['budgets'][c];r={**batch,'all':base,'cheap':old['cheap'],'prior_win':old['win']}
        assert set(batch)==set(M)
        different={}
        for b in ids:
            w=dict(batch['win'][b]['skips']);t=dict(batch['lex'][b]['skips'])
            if w!=t:different[b]=dict(layer=plans[b]['layer'],win_only=sorted(set(w)-set(t)),
                lex_only=sorted(set(t)-set(w)),changed=[[i,w[i],t[i]] for i in sorted(set(t)&set(w)) if w[i]!=t[i]],
                saved=batch['lex'][b]['spent']-batch['win'][b]['spent'])
        assert different==data['vs_lex']
        for m,rows in r.items():
            assert set(rows)==set(ids)
            for key,a in data['metrics'][m].items():
                part=[x for b,x in rows.items() if key in ('total',project(b),plans[b]['layer'])]
                assert len(part)==a['n'] and a['skipped']==sum(len(x['skips']) for x in part)
                assert a['done']==sum(x['done'] for x in part)
                assert a['passed']==sum(x['plausible']>0 for x in part)
                assert a['known']==sum(x['known']>0 for x in part)
                assert a['den']==sum(x['capped']!=None for x in part)
                assert a['interrupted']==sum(x['interrupted']!=None for x in part)
                eq(a['spent'],sum(x['spent'] for x in part))
                eq(a['first'],sum(x['capped'] or 0 for x in part))
            if m in ('cheap','prior_win'):continue
            for b in ids:check_row(rows[b],plans[b],e[b],limit,m)
            if m=='all':continue
            info=data['safety'][m]
            assert info['rank_changes']==[b for b in ids if rows[b]['known']!=base[b]['known']]
            verify_audit(g,rows,m,info,old,e,plans,cases[c][m])
            assert set(data['paired'][m])==set(r)-{m}
            for k,v in data['paired'][m].items():
                a,loo=saved['data'][c][m][k]
                assert a==[r[k][b]['spent']-rows[b]['spent'] for b in ids]
                total=math.fsum(a);eq(v['saved'],total)
                assert loo==[total-x for x in a];eq(min(loo),v['delete_one'])
                for pr,x in v['omit'].items():eq(x,sum(t for t,b in zip(a,ids) if project(b)!=pr))
                for layer,x in v['layer'].items():eq(x,sum(t for t,b in zip(a,ids) if plans[b]['layer']==layer))
                lost={field:[b for b in ids if r[k][b][field] and not rows[b][field]] for field in ('plausible','known')}
                assert lost==v['lost'] and v['stable']==(not any(lost.values()) and min(loo+list(v['omit'].values())+[total])>0)
                assert v['faster']==sum(x>0 for x in a) and v['slower']==sum(x<0 for x in a)
    both=[s['budgets'][c] for c in ('180','600')]
    for m in M:
        ok=all(not v['safety'][m]['harm'] for v in s['budgets'].values())
        assert s['screen'][m]==(ok and all(v['paired'][m]['all']['stable'] for v in both))
    assert s['increment']==(s['screen']['win'] and all(v['paired']['win'][m]['stable'] and v['paired']['win'][m]['layer']['ok']>0
                               for m in ('light32','lex','multi') for v in both))
    print(g,n,'inputs, 840 feedback decisions, 630 controls, 5040 paired differences verified')
assert __debug__
M=['win','lex','light32','multi']
summary=read('summary.json')
provenance()
syntax=prior('e7/plans.json')
membership=prior('e6/membership.json')
for g,n in [('qwen',1509),('deepseek',1264)]:check_group(g,n)
assert summary['screen']==dict(general=all(t['screen']['lex'] for t in summary['generators'].values()),
                             window_increment=all(t['increment'] for t in summary['generators'].values()))
print('M3 OK',summary['screen'])
