"""Check E7 outputs with standard Python. Does not import the decision or Java code."""
import sys,json,hashlib,math
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
E=D.parent/'e5'
S=D.parent/'e6'
BASE=('light','cheap','light32','lex','win','multi','guard')
MAINS=('window','text','all')
NEW=MAINS+tuple(m+'_ready' for m in MAINS)
def read(p):return json.loads(p.read_bytes())
def check(p,h):assert hashlib.sha256(p.read_bytes()).hexdigest()==h,p.name
def eq(x,y):assert math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-8),(x,y)
def project(b):return b.split('-')[0]
def provenance():
    run=read(D/'run.json');lock=read(D/'lock.json');seal=read(D/'sealed.json')
    for p,h in run['artifacts'].items():check(D/p,h)
    for k,p in [('script','syntax.py'),('plan','PLAN.md'),('tool','ParseOnly.java'),('replay','replay.py')]:
        check(D/p,lock[k])
    for k in ('plans','lock'):check(D/(k+'.json'),seal[k])
    assert lock['start']<=seal['sealed']<=run['started']<=run['finished']
    assert run['run_id']==lock['run_id'] and lock['phase']==run['phase']=='development'
    for k,h in lock['inputs'].items():check(D.parent/k,h)
    for path in (E,S):
        for k,h in read(path/'run.json')['artifacts'].items():check(path/k,h)
    return run
def selection(p,m):
    if m=='all':return p['keep']
    key=p['arms']['lex' if m=='text' else 'win']['groups']
    return [i for i in p['keep'] if any(i!=j and key[i]==key[j] for j in p['keep'])]
def initial(plan,z,g,m):
    name=m.split('_')[0];a=z['data'][g]['arms'][name]
    units=[a['ns']]
    if name!='all':units.append(plan['arms'][{'text':'lex','window':'win'}[name]]['ns'])
    if a['check'] and name==m:units.extend([z['checkout_ns'],z['cleanup_ns']])
    return plan['arms']['cheap']['prep']+sum(units)*1e-9
def simulate(events,order,cost,limit):
    known=passed=partial=None;ends=[]
    for i in order:
        if cost>=limit:break
        t,state,label=events[i]
        assert t>=0
        cost+=t
        if cost>limit:
            partial=i
            break
        ends.append(cost)
        if state=='passed' and passed is None:passed=len(ends)
        if label==1 and known is None:known=len(ends)
    return min(cost,limit),partial,len(ends),known or 0,passed or 0,ends[known-1] if known else (None if limit==math.inf else limit)
def check_inputs(g,plans,ev,summary):
    reports={}
    for name in MAINS:
        stats=summary['info'][name];codes=Counter();conditions=Counter();removed=[];meta=Counter()
        settings=Counter();by=defaultdict(Counter);irregular=[];inconsistent=[]
        diff=[]
        for b,p in plans.items():
            z=sets[b];v=z['data'][g];a=v['arms'][name]
            chosen=selection(p,name)
            assert a['check']==chosen and set(a['states'])==set(map(str,chosen))
            assert 0<=a['jvm_ns']<=a['ns']
            meta['submitted']+=len(a['submitted'])
            assert set(a['submitted'])<=set(chosen)
            assert all(i in a['submitted'] for i in chosen if a['states'][str(i)] in ('retain','reject'))
            assert sorted(p['order'])==list(range(len(ev[b])))
            if chosen:
                meta['restores']+=1
                meta['restore_ns']+=z['checkout_ns']+z['cleanup_ns']
                settings[(a.get('source','?'),a.get('encoding','?'))]+=1
                if a['condition']!='ok':irregular.append([b,a['condition']])
            meta['jvm_ns']+=a['jvm_ns'];meta['total_ns']+=a['ns']
            if name!='all':meta['group_ns']+=p['arms']['win' if name=='window' else 'lex']['ns']
            expected=[]
            for i in p['keep']:
                if i not in chosen:expected.append(i);continue
                value=a['states'][str(i)]
                conditions[value]+=1
                by[project(b)]['checked']+=1
                reference=v['arms']['all']
                if value!=reference['states'][str(i)] or a['codes'].get(str(i))!=reference['codes'].get(str(i)):
                    inconsistent.append([b,i])
                if value!='reject':
                    expected.append(i)
                    assert str(i) not in a['codes']
                    continue
                assert v['checked']==len(ev[b]) and a['condition']=='ok'
                assert a['originals'] and set(a['originals'])=={'ok'}
                assert a['source'] in ('1.5','1.6','1.7','1.8') and a['encoding'] in ('utf-8','iso-8859-1')
                assert a['codes'][str(i)] and all(k.startswith('compiler.err.') for k in a['codes'][str(i)])
                removed.append([b,i])
                by[project(b)]['rejected']+=1
                codes.update(a['codes'][str(i)])
                if ev[b][i][1]!='compile_failed' or ev[b][i][2]==1:diff.append([b,i])
            assert expected==a['order']
            if a['condition']=='ok':assert a['jvm_ns']>0
        assert sum(conditions.values())==stats['selected'] and stats['submitted']==meta['submitted'] and stats['valid']==conditions['reject']+conditions['retain'] and conditions==stats['conditions']
        assert codes==stats['codes'] and len(removed)==stats['new'] and stats['mistakes']==diff
        assert stats['static']==sum(len(p['order'])-len(p['keep']) for p in plans.values())
        assert stats['status']==Counter(ev[b][i][1] for b,i in removed)
        eq(stats['gross'],sum(ev[b][i][0] for b,i in removed))
        assert dict(meta)==stats['cost']
        expected_diff=[[b,i] for b,z in sets.items() for m,i in z['data'][g]['discrepancies'] if m==name]
        assert expected_diff==inconsistent
        reports[name]=dict(by_project=by,irregular=irregular,inconsistent=inconsistent,
                           profiles={' '.join(k):v for k,v in settings.items()},removed=removed)
    return reports
def verify_group(g,n,s):
    p=read(E/(g+'_plans.json'));ev=read(D.parent/'e1'/(g+'_events.json'))
    assert set(p)==set(ev)==set(sets) and len(p)==70 and sum(map(len,ev.values()))==n
    reports=check_inputs(g,p,ev,s);extra={}
    info={};actions=0
    for c in ('180','600','full'):
        cap=math.inf if c=='full' else int(c)
        s0=s['budgets'][c]
        e5=read(E/(g+'_'+c+'.json'));e6=read(S/(g+'_'+c+'.json'))
        table={m:e5[m] for m in BASE[:-1]};table['guard']=e6['guard']
        trial=read(D/(g+'_'+c+'.json'))
        assert set(trial)==set(NEW)
        table.update(trial)
        data=read(D/(g+'_'+c+'_paired.json'))
        keys=data['keys']
        assert len(keys)==len(sets) and set(keys)==set(sets)
        info[c]={}
        for m,r in table.items():
            assert set(r)==set(ev)
            charge=0
            for b,z in r.items():
                if m not in NEW:continue
                start=initial(p[b],sets[b],g,m)
                charge+=start
                order=sets[b]['data'][g]['arms'][m.split('_')[0]]['order']
                spent,cut,done,known,passed,first=simulate(ev[b],order,start,cap)
                assert not z['skips'] and z['ns']==0
                eq(spent,z['spent'])
                assert (cut,done,known,passed)==(z['interrupted'],z['done'],z['known'],z['plausible'])
                if first is not None:eq(first,z['capped'])
                else:assert z['capped']==None
                actions+=1
            info[c][m]=dict(prep=charge if m in NEW else None)
            for pr in ('Codec','Csv','Gson','JacksonCore','total'):
                a=[x for b,x in r.items() if pr=='total' or project(b)==pr]
                z=s0['stats'][m] if pr=='total' else s0['projects'][m][pr]
                eq(sum(x['spent'] for x in a),z['spent'])
                assert z['done']==sum(x['done'] for x in a)
                for k in ('known','plausible'):assert sum(x[k]>0 for x in a)==z[k]
                eq(sum(x['capped'] or 0 for x in a),z['capped'])
                assert sum(x['capped']!=None for x in a)==z['n']
            assert s0['stats'][m]['rank_changes']==[b for b,x in r.items() if x['known']!=table['light'][b]['known']]
        for m in NEW:
            for k in BASE+MAINS:
                if k==m:continue
                v=s0['paired'][m][k];r=data['data'][m][k]
                d=[table[k][b]['spent']-trial[m][b]['spent'] for b in keys]
                assert d==r[0]
                total=math.fsum(d)
                eq(total,v['saved']);eq(min(r[1]),v['min_delete_one'])
                assert r[1]==[total-x for x in d]
                for pr in v['omit_project']:
                    eq(v['omit_project'][pr],sum(t for b,t in zip(keys,d) if project(b)!=pr))
                missing={field:sorted(b for b in keys if table[k][b][field] and not trial[m][b][field])
                         for field in ('known','plausible')}
                assert missing==v['missed']
                assert v['advance']==(total>0 and min(r[1])>0 and not any(missing.values()))
        if c=='600':
            for m in MAINS:
                assert not any(x['interrupted']!=None for x in table[m].values())
                pool=reports[m]['removed']
                by_policy={}
                for other in ['win','lex','light32','guard']:
                    not_skipped=[[b,i] for b,i in pool if i not in dict(table[other][b]['skips'])]
                    by_policy[other]=dict(n=len(not_skipped),seconds=math.fsum(ev[b][i][0] for b,i in not_skipped))
                extra[m]=by_policy
    credible=all(z['data'][g]['checked']==len(ev[b]) for b,z in sets.items() if p[b]['keep'])
    consistent=not any(z['data'][g]['discrepancies'] for z in sets.values())
    for m in MAINS:
        passed=credible and consistent and not s['info'][m]['mistakes'] and all(
            s['budgets'][c]['paired'][m][k]['advance'] for c in ('180','600') for k in BASE+MAINS if m!=k)
        assert passed==s['screen'][m]
    print(g,n,'candidates,',actions,'new replays,',len(BASE)*70*3,'prior controls checked')
    return dict(credible=credible,consistent=consistent,prepared=info,details=reports,other_executions=extra)

assert __debug__
run=provenance()
sets=read(D/'plans.json')
summary=read(D/'summary.json')
result={g:verify_group(g,n,summary[g]) for g,n in [('qwen',1509),('deepseek',1264)]}
assert run['screen']=={m:all(z['screen'][m] for z in summary.values()) for m in MAINS}
assert run['decision']==('candidate' if run['screen']['window'] else 'stop')
if sys.argv[1:]==['save']:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(result,allow_nan=False,separators=(',',':'))+'\n')
else:assert result==read(D/'diagnostic.json')
print('M3 OK',run['decision'])
