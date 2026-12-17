"""Post hoc accounting only. No policy evaluation, thresholds, new orders or tuning."""
from pathlib import Path
import json,hashlib
from collections import Counter
D=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('assertions required')
def read(p):return json.loads(p.read_bytes())
def describe(g,c):
    raw=read(D/(g+'_'+c+'_rows.json'))
    rows={m:{b:dict(zip(raw['fields'],v)) for b,v in w.items()} for m,w in raw['rows'].items() if m.startswith('stop_')}
    assert len(rows)==6
    base=rows['stop_s_lex']
    assert all(r[b]['passed']==x['passed'] and r[b]['known']==x['known'] for r in rows.values() for b,x in base.items())
    path=D.parent/'e1'/(g+'_events.json')
    assert hashlib.sha256(path.read_bytes()).hexdigest()==read(D/'lock.json')['after']['e1/'+g+'_events.json']
    ev=read(path)
    result={}
    for b,x in base.items():
        seen=[e for code,e in zip(x['mask'],ev[b]) if code=='D']
        assert len(seen)==x['done']
        result[b]=dict(through=x['pass_rank'],known=x['known_rank'],spent=x['spent'],
                       states=dict(Counter(e[1] for e in seen)),
                       seconds={s:sum(e[0] for e in seen if e[1]==s)
                                for s in ('compile_failed','tests_failed','test_timeout','passed')},
                       win_done=rows['stop_s_win'][b]['done'],win_saved=x['spent']-rows['stop_s_win'][b]['spent'])
    def part(hit):
        selected=[v for v in result.values() if bool(v['through'])==hit]
        states=Counter()
        seconds=Counter()
        for v in selected:
            states.update(v['states']);seconds.update(v['seconds'])
        return dict(n=len(selected),empty=sum(not v['states'] for v in selected),
                    spent=sum(v['spent'] for v in selected),states=dict(states),seconds=dict(seconds))
    return dict(with_pass=part(True),without_pass=part(False),rows=result)
if __name__=='__main__':
    assert (D/'gate.json').is_file()
    z={g:{c:describe(g,c) for c in ('180','600','full')} for g in ('qwen','deepseek')}
    p=D/'descriptive.json'
    if p.exists():assert read(p)==z
    else:
        with p.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(z,allow_nan=False)+'\n')
    for g,w in z.items():print(g,w['600']['without_pass'],w['600']['with_pass']['states'])
