"""Independent offline cross-check of the E24 release. No measurement imports."""
import json,hashlib,sys,math,statistics
from collections import Counter,defaultdict
from pathlib import Path
if not __debug__:raise SystemExit('Assertions required')
D=Path(__file__).resolve().parent
E=D.parent/'e21'
def get(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def close(x,y):assert abs(x-y)<1e-9,(x,y)
def run():
    lock=get(D/'sealed.json')
    assert digest(D/'sealed.json')=='aea6686b2a285e3463fee5beed573b06ea61a290c59040c52bfc1e31314e2db6'
    for p,h in dict(lock['inputs'],**lock['program']).items():assert digest(D/p)==h
    prior=get(E/'sealed.json');old=get(E/'finished.json')['jobs']
    assert digest(D/'finished.json')=='66f0d6171b979ac59d2879800778785d4aa35c914dafc093ab26cbd9c6adeab5'
    assert digest(D/'summary.json')=='77205239069ec56408fe113614b24921eba56a6dc0ad09fa03545741f6b68323'
    assert digest(D/'run.log')=='4ed9d46aac8e2a5348f2856a6db231ef8edc4a77a38f8a0b799b44b9dda5b7d3'
    assert not list((D/'incidents').glob('*.json'))
    assert prior['empty']==lock['empty'] and len(lock['empty'])==7
    end=get(D/'finished.json');s=get(D/'summary.json')
    assert lock['run']==end['run']==s['run']
    assert len(end['jobs'])==234 and {p.name:digest(p) for p in (D/'jobs').glob('*.json')}==end['jobs']
    log=(D/'run.log').read_text(encoding='utf8').splitlines()
    assert len(log)==470 and log[0].startswith('SESSION ') and log[0].endswith('nice 18 cpu [34] gpu off')
    assert log[-1].split()==['VERIFIED',lock['run'],digest(D/'summary.json')]
    session=clock=log[0].split()[1]
    modes=['fresh','handoff']
    data={'qwen':{},'deepseek':{}}
    assert len(lock['plan'])==len(prior['blocks'])==117
    for j,(b,base) in enumerate(zip(lock['plan'],prior['blocks'],strict=True)):
        g=base['gen'];bug=base['bug'];ids=base['ids'];fee=base['prep']['light']
        assert bug not in data[g] and b['index']==j
        assert (g,bug,ids,fee)==(b['gen'],b['bug'],b['ids'],b['fee'])
        seq=modes[::-1] if len(data[g])%2 else modes
        assert seq==b['arms']
        ref=E/'jobs'/f'{j:02}_B3.json'
        assert digest(ref)==old[ref.name]
        z=get(ref)
        assert (z['gen'],z['bug'],z['arm'],[x['i'] for x in z['rows']])==(g,bug,'B3',ids)
        y=next((x for x in z['rows'] if x['status']!='syntax_failed'),None)
        which=None if not y else ids.index(y['i'])
        saved=s['rows'][g][bug]
        assert saved['first']==seq[0] and not saved['issues']
        pair=data[g][bug]={}
        for t,m in enumerate(seq):
            key=f'{j:03}_{m}'
            a=get(D/'jobs'/(key+'.json'))
            assert [a[k] for k in ('run','session','index','bug','gen','arm','order','fee')]==[lock['run'],session,j,bug,g,m,t,fee]
            lo,hi=[log[4*j+2*t+q].split() for q in (1,2)]
            assert lo[:2]==['START',key] and hi[:2]==['DONE',key]
            assert clock<=lo[2]<=a['start']<=a['finished']<=hi[2]
            clock=hi[2]
            d=a['parse'];v=a['validation'];h=(m=='handoff')
            assert (d['states'],d['config'])==(z['parse']['states'],z['parse']['config'])
            assert set(d['states'])<={'retain','reject','configuration'} and d['config'] in ('configuration','ok')
            assert [x=='reject' for x in d['states']]==[x['status']=='syntax_failed' for x in z['rows']]
            assert not d['checkout']['timeout'] and d['checkout']['returncode']==0
            assert 0<d['checkout']['ns']<=d['checkout_ns'] and 0<=d['java_ns']<=d['diagnose_ns']
            assert d['guard']==('clean' if h else 'off')
            assert (d['before_ns']>0)==(d['after_ns']>0)==h
            assert a['selected']==which and a['candidate']==(y['i'] if y else None)
            assert a['reused']==(h and bool(y)) and bool(v)==bool(y)
            wall,rt=a['wall_ns'],a['returned_ns']
            assert 0<rt<=wall and wall-rt<=a['cleanup_ns']+1000000
            ph=dict(guard=d['before_ns']+d['after_ns'],parse_checkout=d['checkout_ns'],
                    diagnose=d['diagnose_ns'],cleanup=a['cleanup_ns'])
            result='no_compile'
            if y:
                steps=v['stages']
                assert v['proof_used']==h and set(steps)==set(y['stages'])-({'checkout'} if h else set())
                assert v['status']==y['status'] and v.get('trigger_state')==y.get('trigger_state')
                assert v['elapsed_ns']<=180*10**9 and sum(x['ns'] for x in steps.values())<=v['elapsed_ns']<=rt
                for k,x in steps.items():
                    assert not x.get('timeout') and x['ns']>=0
                    for field in ['returncode','failures','diagnostic']:assert x.get(field)==y['stages'][k].get(field)
                    ph[k]=x['ns']
                if steps['compile']['returncode']==1:
                    assert steps['compile']['diagnostic'];result='compile_failed'
                else:
                    assert steps['compile']['returncode']==0 and steps['trigger']['returncode']==0
                    if steps['trigger']['failures']==1:
                        assert v['trigger_state']=='fail' and 'full' not in steps
                        result='trigger_failed'
                    else:
                        assert v['trigger_state']=='pass' and steps['full']['returncode']==0
                        result='passed' if steps['full']['failures']==0 else 'tests_failed'
                assert result==v['status']
            else:assert wall==rt
            ph['other']=wall-sum(ph.values())
            assert min(ph.values())>=0
            item=saved[m]
            assert item['phases']==ph and item['elapsed']==wall and item['returned']==rt and item['fee']==fee
            assert item['reused']==a['reused'] and not item['problems'] and not item['fallback']
            assert item['checkouts']==1+int('checkout' in ph) and item['candidate']==a['candidate']
            pair[m]=dict(w=wall,r=rt,cost=fee,k=len(ids),ph=ph,order=t,config=d['config'],status=result)
    assert clock<=end['finished']
    out={}
    for g,nn,items in [('qwen',60,460),('deepseek',57,418)]:
        r=data[g];u=s['summary'][g]
        assert set(r)==set(s['rows'][g]) and len(r)==u['count']==nn
        assert sum(p['fresh']['k'] for p in r.values())==items
        assert len(r)+sum(h==g for b,h in lock['empty'])==62
        o=out[g]=dict(pools=nn,inputs=items,configuration_fallback=sum(x['fresh']['config']=='configuration' for x in r.values()))
        cols={}
        for m in modes:
            v=[p[m] for p in r.values()]
            costs=u['costs'][m]
            ph=defaultdict(int)
            for z in v:
                for k,n in z['ph'].items():ph[k]+=n
            assert dict(ph)==costs['phase_ns'] and Counter(z['status'] for z in v)==costs['results']
            assert costs['no_compile']==sum(z['status']=='no_compile' for z in v)
            assert costs['checkout_count']==nn+sum('checkout' in z['ph'] for z in v)
            assert costs['reused']==sum('checkout' not in z['ph'] and 'compile' in z['ph'] for z in v)
            assert costs['fallback']==0 and costs['guard']=={('off' if m=='fresh' else 'clean'):nn}
            close(costs['fee'],sum(z['cost'] for z in v))
            cols[m]=sum(z['w']/1e9+z['cost'] for z in v)
            close(costs['total'],cols[m]);close(costs['return_total'],sum(z['r']/1e9+z['cost'] for z in v))
        gap={n:p['fresh']['w']-p['handoff']['w'] for n,p in r.items()}
        ret=sum(p['fresh']['r']-p['handoff']['r'] for p in r.values())
        assert u['delta_ns']==gap and u['net_ns']==sum(gap.values()) and u['return_net_ns']==ret
        assert u['median_ns']==statistics.median(gap.values()) and u['wins']==sum(d>0 for d in gap.values())
        close(cols['fresh']-cols['handoff'],sum(gap.values())/1e9)
        o['saving_pct']=100*(cols['fresh']-cols['handoff'])/cols['fresh']
        for tag,group in [('eligible',True),('all_rejected',False)]:
            vals=[gap[n] for n,p in r.items() if (p['fresh']['status']!='no_compile')==group]
            o[tag]=dict(n=len(vals),wins=sum(x>0 for x in vals),net_ns=sum(vals))
        projects={n.split('-')[0] for n in gap}
        assert len(projects)==4
        by_proj={p:sum(gap[n] for n in gap if n.split('-')[0]!=p) for p in projects}
        by_bug={n:sum(gap.values())-v for n,v in gap.items()}
        by_order={m:sum(gap[n] for n,p in r.items() if p[m]['order']==0) for m in modes}
        o['first_count']={m:sum(p[m]['order']==0 for p in r.values()) for m in modes}
        assert (by_proj,by_bug,by_order)==(u['drop_project_ns'],u['drop_ns'],u['first_ns'])
        assert not u['issues']
        o['supports']=min(sum(gap.values()),ret,*by_bug.values(),*by_proj.values(),*by_order.values(),o['eligible']['n'])>0
        assert o['supports']==u['success']==all(u['gates'].values())
    assert all(v['supports'] for v in out.values())==s['success']
    return dict(run=lock['run'],pairs=117,paths=234,summary=out)
if __name__=='__main__':
    data=run()
    if (D/'audit.json').is_file():assert get(D/'audit.json')==data
    print(json.dumps(data,sort_keys=True))
