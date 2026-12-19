"""E26. Compare only fully measured matched lists against archived B3."""
from pathlib import Path
import sys,hashlib,json,math,statistics
from collections import Counter
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
E=D.parent/'e21'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
get=lambda p:json.loads(p.read_bytes())
NS=10**9
A=('fresh','replica')
def sig(x):
    t=x.get('validation') or x
    return (x['status'],t.get('trigger_state'),set(t.get('stages',{}))-{'checkout'})
def audit(x,b,old,labels):
    d=x['parse'];info=x['template'];m=x['arm'];v=x['rows']
    issues=[]
    def need(ok,name):
        if not ok:issues.append(name)
    assert b['ids']==[r['i'] for r in v]==[r['i'] for r in old['rows']]
    assert x['fee']==b['fee'] and d['guard'] in ('clean','changed','unstable','unavailable','off')
    need((d['states'],d['config'])==(old['parse']['states'],old['parse']['config']),'parse_diff')
    need(d['config'] in ('ok','configuration','source') and all(t in ('reject','retain','configuration','source') for t in d['states']),'parse_fault')
    need(not d['checkout']['timeout'] and d['checkout']['returncode']==0,'pre_checkout')
    assert 0<=info['bytes']<=256*1024*1024 and 0<=info['nodes']<=50000
    assert info['status'] in ('ready','disabled','unavailable','copy_fault','no_candidate')
    if m=='fresh':
        assert d['guard']=='off' and not d['scans'] and info['status']=='disabled'
    else:
        need(d['guard'] in ('clean','unavailable'),'integrity')
        need(len(d['scans'])==2 and 'read_fault' not in d['scans'],'tree_read')
        need(info['status']!='copy_fault','template_fault')
        if d['guard']=='clean':
            assert d['scans']==['ok','ok']
            if d['config'] in ('ok','configuration','source') and all(v in ('retain','reject','configuration','source') for v in d['states']):
                if any(v!='reject' for v in d['states']):assert info['status'] in ('ready','copy_fault')
                else:assert info['status']=='no_candidate'
    active=info['status']=='ready'
    assert active==info['verified']
    if active:assert d['guard']=='clean' and info['nodes']>0
    cost=Counter(precheck=d['checkout_ns'],guard=d['before_ns']+d['after_ns'],syntax=d['diagnose_ns'],
                 seed_write=info['write_ns'],seed_check=info['check_ns'],preclean=x['preclean_ns'],release=x['release_ns'])
    counts=Counter();at={};start=0
    for i,(r,ref) in enumerate(zip(v,old['rows'],strict=True)):
        p=r['validation'];mode=r['route'];rec=r['copy'];k=str(i)
        assert start<=r['start_ns']<=r['finish_ns']<=r['end_ns']<=x['wall_ns']
        start=r['end_ns'];cost['cleanup']+=r['cleanup_ns'];counts[mode]+=1
        need(sig(r)==sig(ref),'validation_diff_'+k)
        if d['states'][i]=='reject':
            assert mode=='reject' and r['status']=='syntax_failed' and p is None and rec is None
            continue
        assert p and p['status']==r['status'] and mode in ('checkout','private')
        assert bool(rec)==active
        if rec is not None:
            cost['replica_write']+=rec['write_ns'];cost['replica_check']+=rec['check_ns']
            need(rec['verified'],'replica_fault_'+k)
            assert rec['verified']==(mode=='private')
            if rec['verified']:
                cost['seed_post']+=rec['post_ns']
                need(rec['unchanged'],'seed_mutation_'+k)
                if not rec['unchanged']:active=False
            else:active=False
        else:assert mode=='checkout'
        z=p['stages']
        if r['status']=='prepare_timeout':
            assert 'apply' not in z and set(z)<={'checkout'} and p['elapsed_ns']>=180*NS
            if 'checkout' not in z and mode=='checkout':counts['skipped_checkout']+=1
            need(False,'prepare_timeout_'+k)
        else:assert p['proof_used']==(mode!='checkout')==('checkout' not in z)
        assert r['finish_ns']-r['start_ns']==p['elapsed_ns']
        for phase,st in z.items():
            cost[phase]+=st['ns']
            need(not st.get('timeout'),'timeout_'+k)
            if phase!='checkout' and phase in ref['stages']:
                need(all(st.get(key)==ref['stages'][phase].get(key) for key in ('returncode','diagnostic','failures')),'evidence_'+k)
        need(p['elapsed_ns']<=180*NS and r['status'] in ('compile_failed','trigger_failed','tests_failed','passed'),'status_'+k)
        if r['status']=='passed':need(z['full']['returncode']==0 and z['full']['failures']==0,'pass_'+k)
        if r['status']=='compile_failed':need(z['compile']['returncode']==1 and z['compile']['diagnostic'],'compile_'+k)
        if r['status']=='trigger_failed':need(p.get('trigger_state')=='fail','trigger_'+k)
        if mode=='checkout':need(z.get('checkout',{}).get('returncode')==0,'checkout_'+k)
        if r['status']=='passed':at[r['i']]=r['finish_ns']/NS+x['fee']
    cost['other']=x['wall_ns']-sum(cost.values())
    assert min(cost.values())>=0
    assert counts['private']+counts['checkout']+counts['reject']==len(v)
    hits=[i for i,t in labels['passed']];known=[i for i,t in labels['known']]
    need(list(at)==hits,'pass_set')
    kept=[i for i in at if i in known]
    need(kept==known,'known_set')
    caps={}
    for c in (180,600):
        ok=[r['i'] for r in v if r['finish_ns']/NS+x['fee']<=c]
        caps[str(c)]=dict(completed=len(ok),ids=ok,passed=[i for i in at if i in ok],known=[i for i in kept if i in ok])
    return dict(problems=issues,phase_ns=cost,routes=counts,checkouts=1+counts['checkout']-counts['skipped_checkout'],
        multiple=int(counts['private']>=2),fallback=(counts['checkout']-counts['skipped_checkout'] if m=='replica' else 0),
        template=info['status'],wall=x['wall_ns']/NS,
        total=x['wall_ns']/NS+x['fee'],fee=x['fee'],passed=list(at),known=kept,unknown=[i for i in at if i in labels['unknown']],
        first=min(at.values(),default=None),correct=min((at[i] for i in kept),default=None),caps=caps)
def summarize(rows):
    methods={}
    for m in A:
        items=[r[m] for r in rows.values()]
        v=methods[m]={}
        for k in ('wall','total','fee','checkouts','multiple','fallback'):
            v[k]=math.fsum(t[k] for t in items)
        for k in ('passed','known','unknown'):v[k]=sum(len(t[k]) for t in items)
        for k in ('first','correct'):
            times=[t[k] for t in items if t[k] is not None]
            v[k]=dict(n=len(times),mean=statistics.fmean(times) if times else None)
        for k in ('phase_ns','routes'):
            z=Counter()
            for t in items:z.update(t[k])
            v[k]=z
        v['templates']=Counter(t['template'] for t in items)
        v['budget']={c:dict(completed=sum(t['caps'][c]['completed'] for t in items),
            passed_bugs=sum(bool(t['caps'][c]['passed']) for t in items),
            known_bugs=sum(bool(t['caps'][c]['known']) for t in items)) for c in ('180','600')}
    loss={c:{k:[b for b,r in rows.items() if r['fresh']['caps'][c][k] and not r['replica']['caps'][c][k]]
             for k in ('passed','known')} for c in ('180','600')}
    delta={n:v['net_ns'] for n,v in rows.items()}
    net=sum(delta.values())
    drop={n:net-d for n,d in delta.items()}
    projs={p:sum(d for n,d in delta.items() if n.split('-')[0]!=p) for p in ('Codec','Csv','Gson','JacksonCore')}
    order={m:sum(delta[n] for n,r in rows.items() if r['first']==m) for m in A}
    issues={n:r['issues'] for n,r in rows.items() if r['issues']}
    gates=dict(clean=not issues,faster=net>0,order=min(order.values())>0,bugs=min(drop.values())>0,projects=min(projs.values())>0,
        multiple=methods['replica']['multiple']>0,checkouts=methods['fresh']['checkouts']>methods['replica']['checkouts'],
        retained=not any(x for c in loss.values() for x in c.values()))
    return dict(methods=methods,loss=loss,net_ns=net,delta_ns=delta,drop_ns=drop,projects_ns=projs,order_ns=order,
        issues=issues,gates=gates,success=all(gates.values()))
def report():
    lock=get(D/'sealed.json');fin=get(D/'finished.json')
    assert fin['run']==lock['run'] and len(fin['jobs'])==234
    assert {p.name for p in (D/'jobs').glob('*.json')}==set(fin['jobs'])
    for k,h in {**lock['program'],**lock['inputs']}.items():assert sha(D/k)==h
    before=get(E/'finished.json')['jobs'];labels=get(E/'summary.json')['rows']
    assert sha(D/'preflight.json')==lock['preflight']
    pre=get(D/'preflight.json')
    assert pre['ok'] and pre['run']==fin['run'] and len(pre['checks'])==4
    assert all(t['verified']==t['intact']==[True,True] and t['has_eligible'] and t['ok'] for t in pre['checks'])
    orig=get(D.parent/'e25/sealed.json')
    assert orig['empty']==lock['empty']
    data={'qwen':{},'deepseek':{}}
    for j,(b,prev) in enumerate(zip(lock['plan'],orig['plan'],strict=True)):
        g,n=b['gen'],b['bug']
        assert b==dict(prev,arms=list(A if len(data[g])%2==0 else A[::-1]))
        assert b['index']==j and n not in data[g]
        p=E/'jobs'/f'{j:02}_B3.json';assert sha(p)==before[p.name]
        old=get(p);assert (old['bug'],old['gen'])==(n,g)
        z=data[g][n]=dict(first=b['arms'][0],issues=[])
        pair={}
        for i,m in enumerate(b['arms']):
            p=D/'jobs'/f'{j:03}_{m}.json'
            assert not p.is_symlink() and sha(p)==fin['jobs'][p.name]
            x=pair[m]=get(p)
            assert (x['run'],x['index'],x['order'],x['arm'],x['bug'],x['gen'])==(lock['run'],j,i,m,n,g)
            z[m]=audit(x,b,old,labels[g][n]['B3'])
            z['issues'].extend(m+'_'+v for v in z[m]['problems'])
        if len({v['session'] for v in pair.values()})!=1:z['issues'].append('split_session')
        if pair[b['arms'][0]]['finished']>pair[b['arms'][1]]['start']:z['issues'].append('order')
        z['net_ns']=pair['fresh']['wall_ns']-pair['replica']['wall_ns']
    assert [len(v) for v in data.values()]==[60,57]
    for p in (D/'incidents').glob('*.json'):
        a=get(p);assert a['run']==lock['run']
        data[a['gen']][a['bug']]['issues'].append('aborted_'+a['arm'])
    sums={g:summarize(v) for g,v in data.items()}
    return dict(run=lock['run'],rows=data,summary=sums,success=all(x['success'] for x in sums.values()))
if __name__=='__main__':
    assert sys.argv[1:] in (['report'],['check'])
    v=report();raw=(json.dumps(v,separators=(',',':'),sort_keys=True,allow_nan=False)+'\n').encode()
    p=D/'summary.json'
    if sys.argv[1]=='report' and not p.exists():
        tmp=D/'summary.pending';tmp.write_bytes(raw);tmp.replace(p)
    assert p.read_bytes()==raw
    print('VERIFIED',v['run'],sha(p))
