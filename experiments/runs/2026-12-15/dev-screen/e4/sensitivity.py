"""Fixed-list zero added cost check, post-review. No training or decision change."""
from pathlib import Path
from collections import Counter
import math,json
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g,s in read('summary').items():
    ev=read('../e1/'+g+'_events')
    status=Counter(t[1] for records in ev.values() for t in records)
    assert set(status)<={'compile_failed','tests_failed','test_timeout','passed'}
    assert all(k!=1 or a=='passed' for row in ev.values() for t,a,k in row)
    r=out[g]=dict(status=status)
    for cap,v in read(g+'_replay').items():
        assert all(t['fired']==v['feedback'][b]['fired'] and t['removed']==v['feedback'][b]['removed']
                   for b,t in v['multi'].items())
        fee=math.fsum(min(int(cap),t['initial']+math.fsum(y[0] for j,y in enumerate(ev[b])
                                                     if j not in t['removed'])) for b,t in v['multi'].items())
        r[cap]=dict(waived=fee,excess_over_cheap=fee-s['results'][cap]['cheap']['spent'])
if (D/'sensitivity.json').exists():
    assert read('sensitivity')==out
else:
    with (D/'sensitivity.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('E4 sensitivity OK')
