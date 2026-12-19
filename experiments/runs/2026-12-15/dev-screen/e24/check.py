"""E24. Read-only audit of complete records and deterministic report."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
from math import fsum
from statistics import median
if not __debug__:raise SystemExit('optimized Python disabled')
D=Path(__file__).resolve().parent
E=D.parent/'e21'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
NS=10**9
A=('fresh','handoff')
def signature(v):
    if v is None:return None
    return [v['status'],v.get('trigger_state'),[k for k in ('apply','compile','trigger','full') if k in v['stages']]]
def audit(x,old,b):
    d=x['parse'];v=x['validation'];reasons=[]
    def require(ok,k):
        if not ok:reasons.append(k)
    def good(step):
        return step['returncode']==0 and not step['timeout']
    assert x['fee']==b['fee'] and 0<x['returned_ns']<=x['wall_ns']
    assert len(d['states'])==len(b['ids']) and d['guard'] in ('off','unavailable','clean','changed','unstable')
    held=x['arm']=='handoff'
    assert (d['guard']!='off')==(held and good(d['checkout']))
    require(good(d['checkout']),'parse_checkout')
    require(d['guard'] not in ('changed','unstable'),'integrity')
    ok=(d['config'] in ('ok','source','configuration') and
        all(s in ('reject','retain','configuration','source') for s in d['states']))
    require(ok,'parse_fault')
    require((d['config'],d['states'])==(old['parse']['config'],old['parse']['states']),'parse_difference')
    selected=[i for i,t in zip(b['ids'],d['states']) if t!='reject']
    candidate=selected[0] if selected else None
    assert x['candidate']==candidate and x['selected']==(b['ids'].index(candidate) if selected else None)
    assert x['reused']==(held and d['guard']=='clean' and ok and bool(selected))
    ref=next((r for r in old['rows'] if r['status']!='syntax_failed'),None)
    require(candidate==(ref['i'] if ref else None),'id')
    require(signature(v)==signature(ref),'path')
    assert bool(v)==bool(selected)
    assert 0<=d['checkout']['ns']<=d['checkout_ns']
    assert 0<=d['java_ns']<=d['diagnose_ns']
    phases=dict(parse_checkout=d['checkout_ns'],diagnose=d['diagnose_ns'],
                guard=d['before_ns']+d['after_ns'],cleanup=x['cleanup_ns'])
    if v is None:
        assert x['returned_ns']==x['wall_ns']
    else:
        z=v['stages']
        assert v['proof_used']==x['reused']==('checkout' not in z)
        if 'checkout' in z:require(good(z['checkout']),'item_checkout')
        require(v['status'] in ('compile_failed','trigger_failed','tests_failed','passed'),'status')
        require(v['elapsed_ns']<=180*NS and not any(t.get('timeout') for t in z.values()),'timeout')
        if v['status']=='compile_failed':
            require(z['compile']['returncode']==1 and z['compile']['diagnostic'],'compile_evidence')
        if v['status'] in ('trigger_failed','tests_failed','passed'):
            require(good(z['compile']),'compile')
            if 'trigger' in z:
                tr=z['trigger']
                require(good(tr) and v['trigger_state'] in ('pass','fail') and tr['failures']==int(v['trigger_state']=='fail'),'trigger')
            if v['status']=='trigger_failed':require(v.get('trigger_state')=='fail' and 'full' not in z,'trigger_evidence')
            else:require(good(z['full']) and ((z['full']['failures']==0)==(v['status']=='passed')),'full')
        phases.update({k:t['ns'] for k,t in z.items()})
        assert sum(t['ns'] for t in z.values())<=v['elapsed_ns']<=x['returned_ns']
    phases['other']=x['wall_ns']-sum(phases.values())
    assert min(phases.values())>=0
    return dict(problems=reasons,phases=phases,checkouts=1+int(v is not None and not x['reused']),
                reused=x['reused'],guard=d['guard'],candidate=candidate,result=signature(v),
                fallback=held and bool(selected) and not x['reused'],elapsed=x['wall_ns'],returned=x['returned_ns'],fee=x['fee'])
def summarize(rows):
    costs={}
    for m in A:
        v=[x[m] for x in rows.values()]
        t=Counter()
        for y in v:t.update(y['phases'])
        fee=fsum(x['fee'] for x in v)
        costs[m]=dict(phase_ns=dict(t),fee=fee,total=sum(t.values())/NS+fee,
            return_total=sum(x['returned'] for x in v)/NS+fee,
            checkout_count=sum(x['checkouts'] for x in v),reused=sum(x['reused'] for x in v),
            fallback=sum(x['fallback'] for x in v),no_compile=sum(x['candidate'] is None for x in v),
            guard=Counter(x['guard'] for x in v),results=Counter(x['result'][0] if x['result'] else 'no_compile' for x in v))
    delta={n:v['fresh']['elapsed']-v['handoff']['elapsed'] for n,v in rows.items()}
    order={m:sum(d for n,d in delta.items() if rows[n]['first']==m) for m in A}
    omit={n:sum(delta.values())-d for n,d in delta.items()}
    project={p:sum(d for n,d in delta.items() if not n.startswith(p+'-')) for p in ('Codec','Gson','Csv','JacksonCore')}
    issues={n:v['issues'] for n,v in rows.items() if v['issues']}
    ret=sum(v['fresh']['returned']-v['handoff']['returned'] for v in rows.values())
    tests=dict(clean=not issues,elapsed=sum(delta.values())>0,returned=ret>0,
        by_order=min(order.values())>0,by_bug=min(omit.values())>0,by_project=min(project.values())>0,
        reuse=costs['handoff']['reused']>0,checkout=costs['handoff']['checkout_count']<costs['fresh']['checkout_count'])
    return dict(count=len(rows),costs=costs,delta_ns=delta,net_ns=sum(delta.values()),return_net_ns=ret,
        median_ns=median(delta.values()),wins=sum(d>0 for d in delta.values()),first_ns=order,
        drop_ns=omit,drop_project_ns=project,issues=issues,gates=tests,success=all(tests.values()))
def report():
    lock=read(D/'sealed.json');fin=read(D/'finished.json')
    for k,h in {**lock['inputs'],**lock['program']}.items():assert sha(D/k)==h
    w=read(E/'sealed.json');saved=read(E/'finished.json')['jobs']
    assert lock['run']==fin['run'] and w['empty']==lock['empty'] and len(w['empty'])==7
    assert len(fin['jobs'])==234 and {p.name for p in (D/'jobs').glob('*.json')}==set(fin['jobs'])
    out={'qwen':{},'deepseek':{}}
    for j,(b,z) in enumerate(zip(lock['plan'],w['blocks'],strict=True)):
        g=b['gen'];n=b['bug'];cohort=out[g]
        assert j==b['index'] and (g,n,b['ids'],b['fee'])==(z['gen'],z['bug'],z['ids'],z['prep']['light'])
        assert n not in cohort and tuple(b['arms'])==(A[::-1] if len(cohort)%2 else A)
        p=E/'jobs'/f'{j:02}_B3.json'
        assert sha(p)==saved[p.name]
        old=read(p)
        assert (old['bug'],old['gen'],old['arm'])==(n,g,'B3') and [v['i'] for v in old['rows']]==b['ids']
        t=cohort[n]=dict(first=b['arms'][0],issues=[])
        runs=[]
        for i,m in enumerate(b['arms']):
            p=D/'jobs'/f'{j:03}_{m}.json'
            assert not p.is_symlink() and sha(p)==fin['jobs'][p.name]
            x=read(p)
            assert (x['run'],x['bug'],x['gen'],x['index'],x['order'],x['arm'])==(lock['run'],n,g,j,i,m)
            t[m]=audit(x,old,b)
            t['issues'].extend(m+'_'+k for k in t[m]['problems'])
            runs.append(x)
        if runs[0]['session']!=runs[1]['session']:t['issues'].append('split_session')
        if runs[0]['finished']>runs[1]['start']:t['issues'].append('clock_order')
    assert [len(v) for v in out.values()]==[60,57]
    for p in sorted((D/'incidents').glob('*.json')):
        incident=read(p)
        assert incident['run']==lock['run']
        out[incident['gen']][incident['bug']]['issues'].append('aborted_'+incident['arm'])
    sums={g:summarize(v) for g,v in out.items()}
    return dict(run=lock['run'],rows=out,summary=sums,success=all(v['success'] for v in sums.values()))
if __name__=='__main__':
    assert sys.argv[1:] in (['report'],['check'])
    x=report()
    buf=(json.dumps(x,allow_nan=False,separators=(',',':'),sort_keys=True)+'\n').encode()
    p=D/'summary.json'
    if sys.argv[1]=='report' and not p.exists():
        tmp=D/'summary.pending';tmp.write_bytes(buf);tmp.replace(p)
    assert p.read_bytes()==buf
    print('VERIFIED',x['run'],sha(p))
