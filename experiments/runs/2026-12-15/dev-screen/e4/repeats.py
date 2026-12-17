"""Post-hoc inventory of equal binary32 scores. No execution policy or removal."""
import struct, json
from pathlib import Path
from collections import defaultdict
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g in ('qwen','deepseek'):
    raw=read('../e1/'+g+'_frozen')
    events=read('../e1/'+g+'_events')
    out[g]={}
    for mode in ('light','single','mean','multi'):
        groups=defaultdict(list)
        for b,r in raw.items():
            for i,l in enumerate(r['light']['score']):
                assert l>0
                val=l if mode=='light' else r[mode]['score'][i]/l
                key=struct.pack('!f',val).hex()
                groups[b,key].append(i)
        same=[dict(defect=b,bits=k,ids=ids,status=[events[b][i][1] for i in ids],
                   correct=[events[b][i][2] for i in ids]) for (b,k),ids in groups.items() if len(ids)>1]
        out[g][mode]=dict(groups=len(same),extra=sum(len(t['ids'])-1 for t in same),
             different_status=sum(len(set(t['status']))>1 for t in same),
             any_pass=sum('passed' in t['status'] for t in same),
             different_knowledge=sum(len(set(t['correct']))>1 for t in same),records=same)
if (D/'repeats.json').exists():
    assert read('repeats')==out
else:
    with (D/'repeats.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('Repetition inventory OK')
