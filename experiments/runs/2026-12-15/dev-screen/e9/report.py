"""Analysis only. No alternative order or replay is generated here."""
from static import *
from collections import defaultdict
from statistics import mean
METHODS=('all',)+M+('multi',)+tuple('s_'+m for m in M)
FIELDS='spent prep group_ns extra_ns done pass_rank known_rank pass_time known_time capped hit_pass hit_known omitted_pass omitted_known budget_pass budget_known interrupt'.split()
KEYS='spent prep group_ns extra_ns done hit_pass hit_known omitted_pass omitted_known budget_pass budget_known'.split()
def check_complete():
    seal=read(D/'sealed.json')
    run=read(D/'run.json')
    lock=read(D/'lock.json')
    need={'lock.json',*(g+'_plans.json' for g in G)}
    assert run['run_id']==lock['run_id']==RUN
    assert seal['sealed']<=run['evaluated']<=run['finished']
    assert set(seal['files'])==need
    assert set(run['artifacts'])==need|{'sealed.json'}|{g+'_'+c+'.json' for g in G for c in CAPS}
    for k,h in seal['files'].items():assert run['artifacts'][k]==h
    for k,h in run['artifacts'].items():assert sha(D/k)==h
    for k,h in {**lock['before'],**lock['after']}.items():assert sha(ROOT/k)==h
def case(g,c):
    check_complete()
    base=read(E/(g+'_plans.json'))
    plans=read(D/(g+'_plans.json'))
    ev=read(ROOT/'e1'/(g+'_events.json'))
    rows={'all':read(ROOT/'e7'/(g+'_'+c+'.json'))['all'],**read(E/(g+'_'+c+'.json')),
          **{'s_'+k:v for k,v in read(D/(g+'_'+c+'.json')).items()}}
    return base,plans,ev,rows
def group_details(p,ev,m):
    groups=defaultdict(list)
    for i in p['order']:groups[p['arms'][m]['groups'][i]].append(i)
    return [dict(group=k,items=[[i,ev[i][1],ev[i][2]] for i in ids])
            for k,ids in groups.items() if len(ids)>1 and any(ev[i][1]=='passed' for i in ids)]
def row(m,p,a,ev,r):
    order=p['order']
    if m=='all':
        picked=order[:r['done']];prep=p['all_prep'];omit=[];group=extra=0
        times=[];paid=prep
        for i in picked:
            paid+=ev[i][0]
            times.append(paid)
    else:
        picked=[i for i,t in r['completed']]
        times=[t for i,t in r['completed']]
        key=m.removeprefix('s_')
        group=p['arms'][key]['group_ns']+p['arms'][key]['conversion_ns']
        if m.startswith('s_'):
            u=a[key]
            prep=u['prep'];extra=u['extra_ns'];omit=[i for i,j in u['omit']]
        else:
            prep=p['arms'][key]['prep'];extra=r['decision_ns'];omit=[i for i,j in r['skips']]
    assert not set(picked).intersection(omit)
    budget=[i for i in order if i not in omit and i not in picked]
    def split(ids):
        return [[i for i in ids if ev[i][1]=='passed'],[i for i in ids if ev[i][2]==1]]
    def first(rank):return times[rank-1] if rank else None
    rec=[r['spent'],prep,group,extra,len(picked),r['plausible'],r['known'],first(r['plausible']),
         first(r['known']),r['capped'],*split(picked),*split(omit),*split(budget),r['interrupted']]
    assert len(rec)==len(FIELDS)
    return dict(zip(FIELDS,rec))
def total(d,bugs):
    out={'n':len(bugs)}
    for k in KEYS:
        xs=[d[b][k] for b in bugs]
        out[k]=sum(len(x) if isinstance(x,list) else x for x in xs)
    for t in ('pass','known'):
        hits=[b for b in bugs if d[b][t+'_rank']]
        out[t+'_bugs']=len(hits)
        for k in ('rank','time'):
            out[t+'_'+k]=mean([d[b][t+'_'+k] for b in hits]) if hits else None
    z=[d[b]['capped'] for b in bugs if d[b]['capped'] is not None]
    out['mean_capped']=mean(z) if z else None
    out['interrupted']=sum(d[b]['interrupt'] is not None for b in bugs)
    return out
def diff(d,s,bugs):
    out={}
    for k in ('spent','capped'):
        z={b:d[b][k]-s[b][k] for b in bugs if d[b][k]!=None and s[b][k]!=None}
        v=sum(z.values())
        out[k]=dict(delta=v,n=len(z),positive=sum(x>0 for x in z.values()),negative=sum(x<0 for x in z.values()),
                    del_bug={b:v-z.get(b,0) for b in bugs},
                    del_project={p:sum(x for b,x in z.items() if project(b)!=p) for p in P})
    for t in ('pass','known'):
        k='hit_'+t
        out[t]=dict(dynamic_only=[b for b in bugs if d[b][k] and not s[b][k]],
                    static_only=[b for b in bugs if s[b][k] and not d[b][k]],
                    extra_dynamic={b:sorted(set(d[b][k])-set(s[b][k])) for b in bugs if set(d[b][k])-set(s[b][k])},
                    extra_static={b:sorted(set(s[b][k])-set(d[b][k])) for b in bugs if set(s[b][k])-set(d[b][k])})
    return out
def report():
    summary={}
    for g in G:
        summary[g]={}
        for c in CAPS:
            base,plans,ev,rows=case(g,c)
            strata={'pooled':list(base),**{p:[b for b in base if project(b)==p] for p in P},
                    **{s:[b for b in base if base[b]['layer']==s] for s in L}}
            if c=='full':
                save(g+'_groups',{b:dict(layer=p['layer'],n=p['n'],eligible=len(p['order']),
                                    passing_groups={m:group_details(p,ev[b],m) for m in M}) for b,p in base.items()})
            rec={m:{b:row(m,p,plans[b],ev[b],rows[m][b]) for b,p in base.items()} for m in METHODS}
            pairs={m:diff(rec[m],rec['s_'+m],base) for m in M}
            save(g+'_'+c+'_pairs',dict(fields=FIELDS,rows={m:{b:list(v.values()) for b,v in a.items()} for m,a in rec.items()},
                                        contrasts=pairs))
            summary[g][c]={s:dict(empty=sum(not base[b]['order'] for b in bugs),
                                    methods={m:total(rec[m],bugs) for m in METHODS}) for s,bugs in strata.items()}
            print(g,c,'static, dynamic lex',*[round(summary[g][c]['pooled']['methods'][k]['spent'],4) for k in ('s_lex','lex')])
    save('summary',summary)
if __name__=='__main__':report()
