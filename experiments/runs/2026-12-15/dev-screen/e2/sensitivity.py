"""Additional post-review sensitivity analysis of the existing lists, no refit."""
import math,json
from pathlib import Path
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
outputs={}
for g,v in read('summary').items():
    folds=read(g+'_plans')
    events=read('../e1/'+g+'_events')
    outputs[g]={}
    for k in ('180','600'):
        bound=read('diagnostic')[g]['bound'][k]['minimum_excess_seconds_even_free_multi']
        free=math.fsum(min(float(k),math.fsum(events[b][i][0] for i in r['multi']['keep']))
                       for f in folds.values() for b,r in f['choices'].items())
        multi,cheap=[v['arms'][name][k] for name in ('multi','cheap')]
        gap=free-cheap['spent']
        assert gap>=bound-1e-8
        drop={pr:math.fsum(multi['projects'][p]-cheap['projects'][p] for p in folds if p!=pr)
              for pr in folds}
        outputs[g][k]=dict(zero_preparation_excess=gap,original_excess_omitting_one_project=drop)
if (D/'sensitivity.json').exists():
    assert read('sensitivity')==outputs
else:
    with (D/'sensitivity.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(outputs,separators=(',',':'),allow_nan=False)+'\n')
print('E2 sensitivity OK')
