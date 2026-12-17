"""E3 secondary checks of sealed lists and costs; no new model or threshold."""
import math, json
from pathlib import Path
D=Path(__file__).resolve().parent
def obj(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g,s in obj('summary').items():
    ev=obj('../e1/'+g+'_events')
    fs=obj(g+'_plans')
    costs=obj('../e1/'+g+'_frozen')
    rec=out[g]=dict(offline={},projects={},pairs={},sensitivity={})
    for m in ('cheap','self','kd'):
        rec['offline'][m]=dict(cpu_wall_total=sum(f['fits'][m]['fit_ns'] for f in fs.values())*1.e-9,
            reused=(m=='cheap'))
    for m in ('light_cost','multi'):
        cache=sum(f['training_cache_seconds'][m] for f in fs.values())
        unique=sum(v[m]['prep'] for v in costs.values())
        assert math.isclose(cache,3*unique)
        rec['offline'][m]=dict(per_fold_cache_sum=cache,once=unique)
    for pr,fold in fs.items():
        for m in ('cheap','self','kd'):
            deleted=[ev[b][j] for b,t in fold['choices'].items() for j in range(len(ev[b]))
                     if j not in t[m]['keep']]
            rec['projects'].setdefault(pr,{})[m]=dict(cut=fold['fits'][m]['cut'],removed=len(deleted),
                false_removal=sum(state!='compile_failed' for _,state,_ in deleted),
                removed_seconds=math.fsum(x[0] for x in deleted))
    for m in ('light','cheap','self'):
        diff={}
        for f in fs.values():
            for b,t in f['choices'].items():
                kd=set(t['kd']['keep'])
                ref=set(t[m]['keep'])
                if kd!=ref:
                    diff[b]=dict(kd_only=sorted(kd-ref),ref_only=sorted(ref-kd))
        rec['pairs'][m]=diff
    for cap,refs in s['paired'].items():
        for m,d in refs.items():
            changes={}
            for pr,f in fs.items():
                for b,t in f['choices'].items():
                    def subtotal(arm):
                        return min(int(cap),t[arm]['prep']+sum(ev[b][j][0] for j in t[arm]['keep']))
                    changes[b]=subtotal(m)-subtotal('kd')
            original=d['paired_seconds']
            assert math.isclose(math.fsum(original.values()),d['saved'],abs_tol=1e-8)
            drop=lambda a:{pr:math.fsum(z for b,z in a.items() if b.split('-')[0]!=pr) for pr in fs}
            rec['sensitivity'].setdefault(cap,{})[m]=dict(no_timer_gain=math.fsum(changes.values()),
                   no_timer_min_drop=math.fsum(changes.values())-max(changes.values()),
                   drop_project=drop(original),no_timer_drop_project=drop(changes))
if (D/'diagnostic.json').exists():
    assert obj('diagnostic')==out
else:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('E3 accounting OK')
