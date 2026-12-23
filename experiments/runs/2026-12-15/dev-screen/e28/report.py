"""Post-completion accounting for E28. No labels before the full job-and-seal gate."""
from collections import Counter,defaultdict
from pathlib import Path
import sys,math,random,statistics,copy,json
from cohort import G,K,sha,read,OLD,ROOT,pins,counts
from run import D,J,I,RUN,write,validate_saved
A=('B0','B3')
LABELS={'qwen':'a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87',
        'deepseek':'5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94'}
def guard():
    w=read(D/'sealed.json');done=read(D/'finished.json')
    assert done['run']==w['run']==RUN and done['seal']==sha(D/'sealed.json')
    assert w['inputs']==pins and not w['gpu'] and w['counts']==json.loads(json.dumps(counts(w)))
    assert len(w['plan'])==246 and len(w['cases'])==140 and len(done['jobs'])==492
    assert set(done['jobs'])==validate_saved(w)
    for path,h in {**w['program'],'score_ns.json':w['score_ns'],'preflight.json':w['preflight']}.items():
        assert sha(D/path)==h
    assert read(D/'preflight.json')['ok']
    for k,h in pins.items():
        if k.startswith('dev-screen-'):assert sha(ROOT.parent/k)==h
    assert all(sha(J/f)==h for f,h in done['jobs'].items())
    return w,done
def remap(source,old_ids,new_ids,fee):
    assert len(old_ids)==len(new_ids) and len(set(new_ids))==len(new_ids)
    x=copy.deepcopy(source)
    assert [v['i'] for v in x['rows']]==old_ids
    for v,i in zip(x['rows'],new_ids,strict=True):v['i']=i
    x['fee']=fee
    return x
def evaluate():
    w,done=guard()
    sys.path.insert(0,str(OLD))
    import check
    assert Path(check.__file__).resolve()==OLD/'check.py'
    prev=read(OLD/'sealed.json');hist=read(OLD/'finished.json')
    labels={}
    for g in G:
        file=ROOT/'e1'/(g+'_events.json');assert sha(file)==LABELS[g]
        labels[g]=read(file)
    fees=read(D/'score_ns.json')
    issues={read(p)['key'] for p in I.glob('*.json')}
    historic_incidents=set()
    for p in (OLD/'incidents').glob('*.json'):
        event=read(p)
        assert event['run']==prev['run']
        historic_incidents.add((event['index'],event['arm']))
    seq={(b['source'],b['k']):b for b in w['plan']}
    data={g:{} for g in G}
    for i,u in enumerate(w['cases']):
        g=u['gen'];bug=u['bug'];assert u['index']==i and bug not in data[g]
        v=data[g][bug]={}
        assert len(labels[g][bug])==len(u['levels']['50']['ids'])
        for k in K:
            r=u['levels'][str(k)];ids=r['ids'];origin=r['origin'];status=[]
            out=v[k]=dict(origin=origin,n=len(ids),issues=status)
            if not ids:
                assert origin=='empty'
                continue
            if origin=='E27':
                donor=w['cases'][r['donor']]
                assert donor['bug']==bug
                b=prev['plan'][donor['historical']]
                assert b['gen']==donor['gen'] and b['bug']==bug and b['orders']['light']==donor['levels']['50']['ids']
                if k==50:assert donor==u
                docs=OLD/'jobs';f=hist;run=prev['run']
            else:
                assert origin in ('share10','E28') and k!=50
                b=seq[i,10 if origin=='share10' else k]
                assert b['orders']['light']==ids
                docs=J;f=done;run=RUN
            fee=b['fee']['light'] if k==50 else fees[i][str(k)]/1e9
            out.update(source_gen=b['gen'],pair=b['index'],arms=b['arms'])
            pair={}
            for m in A:
                key=f"{b['index']:03}_{m}"
                p=docs/(key+'.json')
                assert sha(p)==f['jobs'][p.name]
                x=read(p)
                assert (x['arm'],x['order'],x['run'],x['index'],x['bug'],x['gen'])==(m,b['arms'].index(m),run,b['index'],bug,b['gen'])
                assert x['fee']==b['fee']['light']
                pair[m]=remap(x,b['orders']['light'],ids,fee)
                if docs==J and key in issues:status.append('interruption')
                if docs==OLD/'jobs' and (b['index'],m) in historic_incidents:
                    status.append('historical_interruption_'+m)
            if pair['B0']['session']!=pair['B3']['session']:status.append('cross_session')
            expect={key:w['metadata'][bug][key] for key in ('trigger_sha','relevant_sha')}
            if expect!=f['metadata'][bug] or expect!=prev_m(prev,bug):status.append('test_metadata')
            ref={r['i']:r['status'] for r in pair['B0']['rows']}
            for m,x in pair.items():
                a=out[m]=check.audit(dict(fee=dict(light=fee),orders=dict(light=ids)),x,ref,labels[g][bug],w['metadata'][bug]['triggers'])
                a['terminal']=dict(Counter(t['status'] for t in x['rows']))
                a['complete_tests']=sum('full' in t['stages'] for t in x['rows'])
                for key in ('first','correct'):
                    a[key+'_path']=a[key]-fee if a[key] is not None else None
                status.extend(m+'_'+s for s in a['issues'])
            for field in ('passed','known'):
                if out['B0'][field]!=out['B3'][field]:status.append('not_retained_'+field)
                for cap in ('180','600'):
                    if out['B0']['caps'][cap][field] and not out['B3']['caps'][cap][field]:
                        status.append('lost_'+field+'_'+cap)
    assert all(set(data[g])==set(w['metadata']) for g in G)
    return w,data
def prev_m(prev,bug):
    return {key:prev['metadata'][bug][key] for key in ('trigger_sha','relevant_sha')}
def summ(rows):
    names=sorted(rows);groups=defaultdict(list)
    for b in names:groups[b.split('-')[0]].append(b)
    assert len(names)==70
    rng=random.Random(20261223)
    draws=[[rng.choice(group) for group in groups.values() for _ in group] for _ in range(5000)]
    def ci(v):
        if None in v:return None
        a=sorted(v);return [a[124],a[4874]]
    def cost(k,keys):
        b,d=[math.fsum(rows[n][k][m]['wall'] for n in keys if rows[n][k]['n']) for m in A]
        return b-d,100*(b-d)/b if b else None
    def diff(keys):
        a,b=[cost(k,keys)[1] for k in K[:2]]
        return b-a if a is not None and b is not None else None
    def summary(k,keys):
        obs=[rows[n][k] for n in keys]
        full=[r for r in obs if r['n']]
        a,rate=cost(k,keys)
        ans=dict(defects=len(keys),nonempty=len(full),issues=sum(bool(v['issues']) for v in obs),
                 origins=dict(Counter(v['origin'] for v in obs)),saved_seconds=a,saved_pct=rate,
                 slower=sum(v['B0']['wall']<v['B3']['wall'] for v in full))
        for m in A:
            vals=[r[m] for r in full]
            q=ans[m]={f:math.fsum(r[f] for r in vals) for f in ('wall','fee','total')}
            q.update(full_tests=sum(r['complete_tests'] for r in vals),terminal=dict(sum((Counter(r['terminal']) for r in vals),Counter())),
                     syntax=dict(Counter(state for r in vals for state in r['parse'].values())))
            for f in ('passed','known','wrong','unknown'):
                q[f]=dict(defects=sum(bool(r[f]) for r in vals),candidates=sum(len(r[f]) for r in vals))
            for f in ('first','correct','first_path','correct_path'):
                t=[r[f] for r in vals if r[f] is not None]
                q[f]=dict(n=len(t),mean=statistics.fmean(t) if t else None,
                          cap600=(math.fsum(min(600,x) for x in t)+600*(len(keys)-len(t)))/len(keys) if keys else None)
            q['caps']={c:{k:sum(bool(r['caps'][c][k]) for r in vals) for k in ('passed','known')} for c in ('180','600')}
        return ans
    levels={}
    for k in K:
        s=levels[k]=summary(k,names)
        boot=[cost(k,r) for r in draws]
        s.update(seconds_ci=ci([a for a,b in boot]),pct_ci=ci([b for a,b in boot]))
        if k<50:s['new_only']=summary(k,[b for b in names if rows[b][k]['origin']=='E28'])
    change=diff(names);interval=ci([diff(r) for r in draws])
    leave={p:diff([b for b in names if b.split('-')[0]!=p]) for p in groups}
    fresh=[n for n in names if all(rows[n][k]['origin']=='E28' for k in (10,20)) and len({rows[n][k][m]['session'] for k in (10,20) for m in A})==1]
    direct=diff(fresh)
    supports=bool(interval and interval[0]>0 and direct is not None and direct>0 and all(t is not None and t>0 for t in leave.values()) and
                  all(levels[k]['issues']==0 and levels[k]['saved_seconds']>0 for k in (10,20)))
    return dict(levels=levels,change_pp=change,change_ci=interval,drop_project=leave,
                fresh_n=len(fresh),fresh_pp=direct,supports=supports)
def main():
    w,data=evaluate()
    s={g:summ(data[g]) for g in G}
    obj=dict(run=RUN,counts=w['counts'],summary=s,rows=data,increase_supported=all(s[g]['supports'] for g in G),missing=[100])
    target=D/'summary.json'
    if not target.exists():write(target,obj)
    assert read(target)==json.loads(json.dumps(obj,allow_nan=False))
    print('VERIFIED',sha(target))
if __name__=='__main__':main()
