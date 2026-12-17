"""E4 fixed-list sensitivity, no training or changes to the primary decision."""
from pathlib import Path
import json,math
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g,s in read('summary').items():
    ev=read('../e1/'+g+'_events')
    folds=read(g+'_plans')
    replay=read(g+'_replay')
    stats=out[g]=dict(offline={},sensitivity={})
    for m in ('multi','feedback'):
        stats['offline'][m]=sum(f['fits'][m]['fit_ns'] for f in folds.values())/1e9
    for cap,rr in replay.items():
        lim=int(cap)
        def fee(b,m):
            plan=folds[b.split('-')[0]]['choices'][b]
            adaptive=m in ('feedback','multi')
            base=plan['light' if adaptive else m]
            seq=base['keep']
            # Keep E2's recorded overhead for the static method, omit only E4 timers.
            t=base['prep']+base['ns']/1e9
            if adaptive and len(seq)>1 and t+ev[b][seq[0]][0]<lim and ev[b][seq[0]][1]=='compile_failed':
                t+=plan[m]['prep']
                seq=seq[:1]+plan[m]['keep']
            return min(lim,t+sum(ev[b][i][0] for i in seq))
        def drop(delta):
            return {pr:math.fsum(x for b,x in delta.items() if not b.startswith(pr+'-')) for pr in folds}
        for m,base in s['paired'][cap].items():
            delta={b:fee(b,m)-fee(b,'multi') for b in ev}
            diff=base['paired_seconds']
            assert abs(math.fsum(diff.values())-base['saved'])<1e-7
            stats['sensitivity'].setdefault(cap,{})[m]=dict(drop_project=drop(diff),
                 no_timer_saved=math.fsum(delta.values()),no_timer_min_delete_one=math.fsum(delta.values())-max(delta.values()),
                 no_timer_drop_project=drop(delta))
if (D/'diagnostic.json').exists():
    assert read('diagnostic')==out
else:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('E4 accounting OK')
