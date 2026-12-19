"""E27. Post-run accounting only, requires all 1197 committed arms."""
from pathlib import Path
from collections import Counter,defaultdict
import json,hashlib,random,sys,statistics,math
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
A=['B0','B1','B2','B3','P','A','R','M0','M3']
G=['qwen','deepseek']
def audit(b,x,ref,labels,nt):
    issues=[];m=x['arm'];r='multi' if m in ('M0','M3') else 'light'
    def need(ok,k):
        if not ok:issues.append(k)
    d=x['parse'];fee=x['fee'];rows=x['rows']
    assert fee==b['fee'][r] and [v['i'] for v in rows]==b['orders'][r]
    assert bool(d)==(m in ('B1','B3','P','M3'))
    phases=Counter();counts=Counter();parse={};due={};hits={};truth={};prev=0
    if d:
        phases['syntax']=d['ns'];prev=d['ns']
        need(not d['checkout']['timeout'] and d['checkout']['returncode']==0,'precheck')
        need(len(d['batches'])==(len(rows) if m=='P' else 1),'batches')
        assert len(d['states'])==len(rows)
        for batch in d['batches']:
            need(not batch['original_fault'] and batch['reason'] in ('ok','source','configuration'),'syntax_tool')
        parse={v['i']:a for v,a in zip(rows,d['states'])}
        for a in parse.values():
            counts['syntax_'+a]+=1
            need(a in ('retain','reject','source','configuration','original','uncertain'),'syntax_fault')
    norm={'syntax_failed':'compile_failed','probe_failed':'tests_failed'}
    probes=nt if m=='A' else int(m in ('B2','B3','P','R','M3'))
    for x1 in rows:
        i=x1['i'];s=x1['status'];st=x1['stages'];pr=x1['probes'];counts[s]+=1
        assert prev<=x1['start_ns']<=x1['finish_ns']<=x1['end_ns']<=x['wall_ns']
        prev=x1['end_ns'];phases['cleanup']+=x1['cleanup_ns']
        due[i]=fee+x1['finish_ns']/1e9
        need(norm.get(s,s)==ref[i],'disagreement_'+str(i))
        need(s in ('syntax_failed','compile_failed','passed','tests_failed','probe_failed'),'status_'+str(i))
        assert (s=='syntax_failed')==(parse.get(i)=='reject')
        if s=='syntax_failed':
            assert not st and not pr
            continue
        need(x1['finish_ns']-x1['start_ns']<=180*10**9,'deadline_'+str(i))
        assert 'checkout' in st
        for k,z in st.items():
            phases[k]+=z['ns'];counts[k+'_calls']+=1
            need(not z.get('timeout'),'timeout_'+str(i))
        if s=='compile_failed':
            assert st['compile']['diagnostic'] and st['compile']['returncode']==1
        assert len(pr)<=probes and all(z['state']=='pass' for z in pr[:-1])
        for v in pr:
            assert v['kind']==('relevant' if m=='R' else 'trigger')
            phases[v['kind']]+=v['ns'];counts['probe_'+v['state']]+=1
            if v['state']=='fallback':
                need(False,'probe_evidence_'+v['reason']+'_'+str(i))
            if v['state']=='fail':assert v['reason']=='confirmed'
            if v['state']=='pass':assert v['reason']=='clean'
            need(not v['timeout'] and v['returncode']==0 and v['failures'] is not None,'test_tool_'+str(i))
        if s=='probe_failed':
            assert pr[-1]['state']=='fail' and pr[-1]['failures']>0 and 'full' not in st
        if s in ('passed','tests_failed'):
            assert st['full']['returncode']==0 and st['full']['failures'] is not None
            assert (st['full']['failures']==0)==(s=='passed')
            assert (len(pr)==probes or (pr and pr[-1]['state']=='fallback')) and not any(t['state']=='fail' for t in pr)
            if pr and pr[-1]['state']=='pass' and s=='tests_failed':counts['probe_pass_full_fail']+=1
        if s=='passed':
            hits[i]=due[i]
            _,old,label=labels[i]
            truth[i]='unknown' if old!='passed' or label is None else ('known' if label==1 else 'wrong')
    phases['other']=x['wall_ns']-sum(phases.values())
    assert min(phases.values())>=0
    known={i:t for i,t in hits.items() if truth[i]=='known'}
    caps={str(c):dict(ids=[i for i,v in due.items() if v<=c],passed=[i for i,v in hits.items() if v<=c],
          known=[i for i,v in known.items() if v<=c]) for c in (180,600)}
    return dict(issues=issues,phase_ns=phases,counts=counts,parse=parse,fee=fee,wall=x['wall_ns']/1e9,
        total=fee+x['wall_ns']/1e9,passed=list(hits),known=list(known),unknown=[i for i in hits if truth[i]=='unknown'],
        wrong=[i for i in hits if truth[i]=='wrong'],caps=caps,first=min(hits.values(),default=None),
        correct=min(known.values(),default=None),session=x['session'])
def aggregate(rows):
    out={}
    for m in A:
        v=[r[m] for r in rows.values()]
        z=out[m]={k:math.fsum(x[k] for x in v) for k in ('fee','wall','total')}
        for k in ('passed','known','unknown','wrong'):z[k]=sum(len(x[k]) for x in v)
        for k in ('phase_ns','counts'):
            t=Counter()
            for x in v:t.update(x[k])
            z[k]=t
        z['issues']=sum(bool(x['issues']) for x in v)
        for k in ('first','correct'):
            t=[x[k] for x in v if x[k] is not None]
            z[k]=dict(n=len(t),mean=statistics.fmean(t) if t else None)
            for c in (180,600):z[k][str(c)]=(math.fsum(min(a,c) for a in t)+(70-len(t))*c)/70
        z['budget']={}
        for c in ('180','600'):
            t=[x['caps'][c] for x in v]
            z['budget'][c]=dict(completed=sum(len(x['ids']) for x in t),
                passed=sum(bool(x['passed']) for x in t),known=sum(bool(x['known']) for x in t))
    return out
def summarize(rows,names,meta):
    result=aggregate(rows)
    groups=defaultdict(list)
    for n in sorted(names):groups[n.split('-')[0]].append(n)
    rng=random.Random(20261219)
    samples=[[rng.choice(group) for group in groups.values() for _ in group] for j in range(5000)]
    def interval(d):
        v=sorted(sum(d.get(n,0) for n in sample) for sample in samples)
        return [v[124],v[4874]]
    comparisons={}
    for a,m in [('B0','B3'),('B1','B3'),('B2','B3'),('P','B3'),('A','B3'),('R','B3'),
                ('M0','M3'),('B0','M0'),('B3','M3'),('B0','M3'),('B2','A')]:
        delta={n:r[a]['total']-r[m]['total'] for n,r in rows.items()}
        net=math.fsum(delta.values())
        losses={};gains={}
        for c in ('180','600'):
            for k in ('passed','known'):
                def hit(r,j):return bool(r[j]['caps'][c][k])
                losses[c+k]=[n for n,r in rows.items() if hit(r,a) and not hit(r,m)]
                gains[c+k]=[n for n,r in rows.items() if not hit(r,a) and hit(r,m)]
        diff={n:int(n in gains['600known'])-int(n in losses['600known']) for n in rows}
        bad=[n for n,r in rows.items() if r[a]['issues'] or r[m]['issues'] or r['B0']['issues']
            or len({r[k]['session'] for k in (a,m,'B0')})!=1
            or any(set(r[a][k])!=set(r[m][k]) for k in ('passed','known'))
            or (a=='P' and r['P']['parse']!=r['B3']['parse'])]
        proj={p:math.fsum(y for n,y in delta.items() if n not in group) for p,group in groups.items()}
        leave=min(net-v for v in delta.values())
        gates=dict(clean=not bad,retained=not any(losses.values()),faster=net>0,drop=leave>0,projects=min(proj.values())>0)
        z=comparisons[a+'_'+m]=dict(net=net,by_bug=delta,excluding_project=proj,min_drop=leave,
            savings_interval=interval(delta),known_change_interval=interval(diff),losses=losses,gains=gains,problems=bad,
            gates=gates,passes_time_rule=all(gates.values()),extra_coverage=not bad and not losses['600known'] and bool(gains['600known']))
        if 'A' in (a,m):
            z['trigger_split']={}
            for many in (False,True):
                subset=[b for b in rows if (meta[b]['triggers']>1)==many]
                z['trigger_split']['multiple' if many else 'single']=dict(n=len(subset),net=math.fsum(delta[n] for n in subset),
                   per_arm={k:math.fsum(rows[n][k]['total'] for n in subset) for k in (a,m)})
    interaction={}
    for k,(a,b,c,d) in dict(syntax_trigger=('B0','B1','B2','B3'),ranking_validation=('M0','M3','B0','B3')).items():
        v={n:r[a]['total']-r[b]['total']-r[c]['total']+r[d]['total'] for n,r in rows.items()}
        interaction[k]=dict(net=math.fsum(v.values()),interval=interval(v))
    return dict(methods=result,comparisons=comparisons,interaction=interaction)
def report():
    w=read(D/'sealed.json');f=read(D/'finished.json')
    assert len(f['jobs'])==1197 and f['run']==w['run'] and not w['gpu']
    assert f['jobs']=={p.name:sha(p) for p in (D/'jobs').glob('*.json') if not p.is_symlink()}
    for k,h in {**w['program'],**w['inputs'],'preflight.json':w['preflight']}.items():assert sha(D/k)==h
    assert read(D/'preflight.json')['ok'] and len(w['plan'])==133 and len(w['empty'])==7
    for k,h in {**w['before'],**w['after']}.items():assert sha(D.parent/k)==h
    assert set(f['metadata'])==set(w['metadata'])
    changed=[n for n,h in w['metadata'].items() if f['metadata'][n]!={k:h[k] for k in ('trigger_sha','relevant_sha')}]
    labels={g:read(D.parent/'e1'/(g+'_events.json')) for g in G}
    data={g:{} for g in G};offset=Counter();last=''
    for j,b in enumerate(w['plan']):
        g,n=b['gen'],b['bug'];off=(g,n.split('-')[0]);i=offset[off];offset[off]+=1
        seq=[0,1,8,2,7,3,6,4,5]
        assert b['arms']==[A[(x+i)%9] for x in (seq[::-1] if i//9%2 else seq)]
        assert b['index']==j and n not in data[g] and len(labels[g][n])==b['n']
        assert all(sorted(x)==list(range(b['n'])) for x in b['orders'].values())
        base=read(D/'jobs'/f'{j:03}_B0.json')
        ref={x['i']:x['status'] for x in base['rows']}
        r=data[g][n]={}
        for z,m in enumerate(b['arms']):
            x=read(D/'jobs'/f'{j:03}_{m}.json')
            assert (x['run'],x['index'],x['arm'],x['order'],x['gen'],x['bug'])==(w['run'],j,m,z,g,n)
            assert last<=x['start']<=x['finished']
            last=x['finished']
            r[m]=audit(b,x,ref,labels[g][n],w['metadata'][n]['triggers'])
            if n in changed:r[m]['issues'].append('test_metadata_changed')
    for p in (D/'incidents').glob('*.json'):
        x=read(p);assert x['run']==w['run']
        data[x['gen']][x['bug']][x['arm']]['issues'].append('interruption')
    assert [len(data[g]) for g in G]==[68,65]
    assert [sum(len(t['B0']['counts'])>=1 and len(t['B0']['parse'])==0 for t in data[g].values()) for g in G]==[68,65]
    assert [sum(b['n'] for b in w['plan'] if b['gen']==g) for g in G]==[1509,1264]
    assert all(set(data[g])|{n for n,k in w['empty'] if k==g}==set(w['metadata']) for g in G)
    totals={g:summarize(data[g],w['metadata'],w['metadata']) for g in G}
    ok={k:all(t['comparisons'][k]['passes_time_rule'] for t in totals.values()) for k in
        ('B0_B3','B1_B3','B2_B3','P_B3','A_B3','R_B3','M0_M3')}
    ok['additional_known_coverage']=all(t['comparisons']['B3_M3']['extra_coverage'] for t in totals.values())
    return dict(run=w['run'],summary=totals,rows=data,claims=ok,changed_test_metadata=changed)
if __name__=='__main__':
    assert sys.argv[1:] in (['report'],['check'])
    body=(json.dumps(report(),separators=(',',':'),sort_keys=True,allow_nan=False)+'\n').encode()
    p=D/'summary.json'
    if sys.argv[1]=='report' and not p.exists():
        t=D/'summary.pending';t.write_bytes(body);t.replace(p)
    assert p.read_bytes()==body
    print('VERIFIED',sha(p))
