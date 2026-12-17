"""Post hoc checks on recorded E13 traces only. No generation of alternative schedules."""
from pathlib import Path
import hashlib,json
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def describe(g,c):
    f=D.parent/'e1'/(g+'_events.json')
    assert hashlib.sha256(f.read_bytes()).hexdigest()==read(D/'lock.json')['after']['e1/'+g+'_events.json']
    ev=read(f)
    unit=read(D/(g+'_'+c+'_rows.json'))
    r={m:{b:dict(zip(unit['fields'],v)) for b,v in data.items()} for m,data in unit['rows'].items()}
    diffs={};bound={};special={}
    for b,d in r['count'].items():
        s=r['matched'][b];u=r['fixed20'][b]
        assert all(d[k]==s[k] for k in ('ids','partial','timeouts','trace','passed','known','pass_rank','known_rank'))
        assert all(d[k]==r[m][b][k] for m in r for k in ('passed','known'))
        if d['ids']!=u['ids'] or d['partial']!=u['partial']:
            diffs[b]=dict(matched=d['ids'],fixed20=u['ids'],saved=u['trace']-s['trace'])
        if d['timeouts'] or d['partial']!=None or d['reason']=='failure':
            special[b]=dict(count=d['reason'],partial=d['partial'],timeouts=d['timeouts'],done=d['done'],
                            count_partial_s=d['partial_time'],matched_partial_s=s['partial_time'])
        for m in ('matched','fixed20'):
            x=r[m][b]
            passes=[i for i,code in enumerate(x['mask']) if code=='L' and ev[b][i][1]=='passed']
            if passes:
                assert x['passed'] and all(ev[b][i][2] is None for i in passes)
                bound.setdefault(m,{})[b]=dict(first=x['passed'][0],outside=passes)
    lengths={}
    for m in ('light','s_lex','s_win'):
        longer={b:x['done'] for b,x in r[m].items() if x['done']>20}
        lengths[m]=dict(longer=longer,more_than_twenty=len(longer),with_pass=sum(bool(r[m][b]['passed']) for b in longer))
    return dict(equal_records=len(r['count']),matched_vs_fixed20=diffs,outside_passes=bound,
                active_or_interrupted_or_timeout=special,completed_counts=lengths)
if __name__=='__main__':
    assert (D/'gate.json').is_file()
    z={g:{c:describe(g,c) for c in ('180','600','full')} for g in ('qwen','deepseek')}
    p=D/'descriptive.json'
    if p.exists():assert read(p)==z
    else:
        with p.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(z,allow_nan=False)+'\n')
    for g,t in z.items():print(g,sum(v['equal_records'] for v in t.values()),'records, differing lengths vs fixed20',list(t['600']['matched_vs_fixed20']))
