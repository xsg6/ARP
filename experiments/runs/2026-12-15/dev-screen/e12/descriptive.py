"""Post hoc accounting on E12 and frozen traces only. No counterfactual execution."""
from pathlib import Path
import json,hashlib
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def checked(k):
    p=D.parent/k
    assert hashlib.sha256(p.read_bytes()).hexdigest()==read(D/'lock.json')['after'][k]
    return read(p)
def calc(g,c,rules):
    ev=checked('e1/'+g+'_events.json')
    stem=g+'_'+c
    ref=checked('e10/'+stem+'.json')
    original=checked('e11/'+stem+'.json')
    fresh=read(D/(stem+'.json'))
    table=read(D/(stem+'_rows.json'))
    data={m:{b:dict(zip(table['fields'],v)) for b,v in x.items()} for m,x in table['rows'].items()}
    outcome=dict(lost={},recovered={},by_method={},detail={})
    for m in ['pair','count']:
        losses={};recoveries={};detail={};active=0;cost=0
        for b,x in data[m].items():
            baseline=data['s_lex'][b];old=data['single_'+m][b]
            result=fresh[m][b];seq=result['completed']
            if m=='count':
                assert all(x['passed']==data[k][b]['passed'] and x['known']==data[k][b]['known'] for k in ['s_lex','s_win','light'])
                assert x['pass_rank']==baseline['pass_rank']
            ids=[v[0] for v in seq];lex=[v[0] for v in ref['s_lex'][b]['completed']]
            prev=[v[0] for v in original[m][b]['completed']]
            assert ids==lex[:len(ids)] and prev==ids[:len(prev)]
            assert x['passed']==[i for i in ids if ev[b][i][1]=='passed']
            if baseline['passed'] and not x['passed']:
                assert baseline['passed']==baseline['unknown'] and result['reason']=='failure'
                losses[b]=dict(first=baseline['passed'][0],rank=baseline['pass_rank'],done=len(ids),
                               prefix=[ev[b][i][1] for i in lex],at=baseline['pass_time'])
            if x['passed'] and not old['passed']:
                assert x['passed']==x['unknown']
                recoveries[b]=dict(first=x['passed'][0],rank=x['pass_rank'],old_done=len(prev),extra=x['spent']-old['spent'])
            timeouts=[i for i in ids if ev[b][i][1]=='test_timeout']
            ncomp=sum(ev[b][i][1]=='compile_failed' for i in ids)
            ntest=sum(ev[b][i][1]=='tests_failed' for i in ids)
            if result['reason']=='failure':
                if m=='count':assert ncomp+ntest==rules[b.split('-')[0]]['max_total']+1
                active+=1
                cost+=baseline['spent']-x['spent']
            if result['reason'] in ('failure','budget') or timeouts:
                detail[b]=dict(done=len(ids),lex_done=len(lex),compile_failed=ncomp,tests_failed=ntest,timeout= timeouts,
                               partial=x['partial'],reason=result['reason'],lex_saved=baseline['spent']-x['spent'])
        outcome['lost'][m]=losses;outcome['recovered'][m]=recoveries;outcome['detail'][m]=detail
        outcome['by_method'][m]=dict(active=active,saved_on_active=cost)
    return outcome
if __name__=='__main__':
    assert (D/'gate.json').is_file()
    rules=read(D/'rules.json')
    z={g:{c:calc(g,c,rules) for c in ('180','600','full')} for g in ('qwen','deepseek')}
    path=D/'descriptive.json'
    if path.exists():assert read(path)==z
    else:
        with path.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(z,allow_nan=False)+'\n')
    for g,r in z.items():print(g,[(c,len(v['lost']['pair']),len(v['lost']['count']),v['by_method']['count']['active']) for c,v in r.items()])
