"""Descriptive accounting on completed traces, without testing another stopping rule."""
from pathlib import Path
import json,hashlib
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def events(k):
    p=D.parent/k
    assert hashlib.sha256(p.read_bytes()).hexdigest()==read(D/'lock.json')['after'][k]
    return read(p)
def calc(g,c):
    hist=events('e1/'+g+'_events.json')
    orig=events('e10/'+g+'_'+c+'.json')['s_lex']
    record=read(D/(g+'_'+c+'.json'))
    table=read(D/(g+'_'+c+'_rows.json'))
    rows={m:{b:dict(zip(table['fields'],v)) for b,v in d.items()} for m,d in table['rows'].items()}
    gap={};delta={};shared=[];timeouts={}
    for b,x in rows['s_lex'].items():
        a=rows['pair'][b];z=rows['count'][b]
        assert a['passed']==z['passed'] and a['known']==z['known']
        assert a['done']<=z['done']<=x['done']
        if a['passed']:
            assert a['passed']==x['passed'] and a['pass_rank']==x['pass_rank']==z['pass_rank']
            shared.append(b)
        if x['passed'] and not a['passed']:
            assert x['passed']==x['unknown'] and a['reason']==z['reason']=='failure'
            obs=[hist[b][i][1] for i,t,n in orig[b]['completed']]
            assert obs[-1]=='passed'
            gap[b]=dict(first=x['passed'][0],rank=x['pass_rank'],prefix=obs[:-1],
                       pair=a['done'],count=z['done'],at=x['pass_time'],pair_spent=a['spent'],count_spent=z['spent'])
        if a['done']!=z['done'] or a['partial']!=z['partial']:
            assert a['reason']=='failure'
            delta[b]=dict(done=[a['done'],z['done']],saved=z['spent']-a['spent'],
                         pair_status=[v[3] for v in record['pair'][b]['completed']])
        for m in ['pair','count']:
            for i,t,n,s,u in record[m][b]['completed']:
                if s=='test_timeout':timeouts.setdefault(b,[]).append([m,i,hist[b][i][0]])
    return dict(lost=gap,shared=shared,changed=delta,timeouts=timeouts)
if __name__=='__main__':
    assert (D/'gate.json').is_file()
    results={g:{c:calc(g,c) for c in ['180','600','full']} for g in ['qwen','deepseek']}
    path=D/'descriptive.json'
    if path.exists():assert read(path)==results
    else:
        with path.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(results,allow_nan=False)+'\n')
    for g,r in results.items():print(g,[(c,len(v['shared']),len(v['lost']),len(v['changed'])) for c,v in r.items()])
