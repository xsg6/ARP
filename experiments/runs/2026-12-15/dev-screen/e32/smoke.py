"""Synthetic self-check. No study outcomes used."""
def check():
    import run as u,report as r
    from pathlib import Path
    import json
    assert Path(r.__file__).resolve()==Path(__file__).resolve().with_name('report.py')
    assert len({(a,b) for i in range(4) for a,b in zip(u.schedule(i),u.schedule(i)[1:])})==12
    assert all({u.schedule(i)[j] for i in range(4)}==set(u.A) for j in range(4))
    assert u.T.tests('B0',['t'])==u.T.tests('M0',['t'])==u.T.tests('B3',[])==[]
    assert u.T.tests('M3',['t','u'])==['t']
    lab=r.label([{'replacements':['  abc']},{'replacements':['abcX']}],['abc'])
    assert [v[2] for v in lab]==[1,None]
    b=dict(fee={'light':1.,'multi':3.},orders={'light':[0,1],'multi':[1,0]})
    def z(m):
        rank=u.T.rank(m);staged=m.endswith('3')
        batch=dict(ns=10,checkout=dict(timeout=False,returncode=0),states=['retain']*2,
                   batches=[dict(reason='ok',original_fault=False)])
        ok=dict(timeout=False,returncode=0,failures=0,ns=1)
        rows=[dict(i=k,status='passed',start_ns=10+i*100,finish_ns=80+i*100,end_ns=90+i*100,
            stages=dict(checkout=ok,compile=ok,full=ok),cleanup_ns=10,
            probes=[dict(ok,kind='trigger',state='pass',reason='clean')] if staged else []) for i,k in enumerate(b['orders'][rank])]
        x=dict(arm=m,session='same',rows=rows,fee=b['fee'][rank],parse=batch if staged else None,
               wall_ns=(4 if staged else 5)*10**9)
        out=r.audit(b,x,{0:'passed',1:'passed'},lab,1)
        assert not out['issues'] and out['known']==[0] and out['unknown']==[1]
        return out
    v={m:z(m) for m in u.A}
    w=r.summary({'A-1':v,'B-1':v},['A-1','B-1','B-2'],40)
    obj=dict(rows=v,summary=w)
    assert json.loads(json.dumps(obj,allow_nan=False))==obj
    assert w['pairs']['B0_B3']['passes_rule'] and w['pairs']['M0_M3']['seconds']==2
    assert w['nonempty']==2 and w['aggregate']['M3']['correct']['600']>200
    assert not w['pairs']['B3_M3']['extra']
    v['B3']['issues'].append('timeout')
    assert not r.summary({'A-1':v,'B-1':v},['A-1','B-1'],40)['pairs']['B0_B3']['passes_rule']
    return 'orders, fees, paired timings, unknown, no trigger, empty, unresolved error'
if __name__=='__main__':print(check())
