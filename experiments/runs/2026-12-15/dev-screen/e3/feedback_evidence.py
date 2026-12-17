"""Post-hoc development inventory only. Do not fit a feedback policy here."""
from pathlib import Path
from collections import Counter
import json,math
D=Path(__file__).resolve().parent
def obj(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g in ('qwen','deepseek'):
    src=obj('../e1/'+g+'_frozen')
    ev=obj('../e1/'+g+'_events')
    rows={}
    for b,records in ev.items():
        order=src[b]['light']['order']
        if len(order)<2:continue
        first=records[order[0]]
        tail=[records[j] for j in order[1:]]
        rows[b]=dict(first=first[1],tail=len(tail),compile_failed=sum(s=='compile_failed' for t,s,k in tail),
            failed_seconds=math.fsum(t for t,s,k in tail if s=='compile_failed'),
            later_pass=any(s=='passed' for t,s,k in tail),later_known=any(k==1 for t,s,k in tail))
    groups={}
    for tag in sorted(set(r['first'] for r in rows.values())):
        sub={b:v for b,v in rows.items() if v['first']==tag}
        groups[tag]=dict(defects=len(sub),tail=sum(r['tail'] for r in sub.values()),
                        failures=sum(r['compile_failed'] for r in sub.values()),
                        failed_seconds=math.fsum(r['failed_seconds'] for r in sub.values()),
                        later_pass=[b for b,r in sub.items() if r['later_pass']],
                        later_known=[b for b,r in sub.items() if r['later_known']])
    out[g]=dict(groups=groups,excluded_sizes=Counter(str(len(r)) for r in ev.values() if len(r)<2),details=rows)
if (D/'feedback_evidence.json').exists():
    assert obj('feedback_evidence')==out
else:
    with (D/'feedback_evidence.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('Inventory OK')
