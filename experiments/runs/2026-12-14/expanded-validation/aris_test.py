"""Isolated unit fixtures. Never copy fixture outputs to any experiment result."""
import aris_queue as q,aris_summary as s,analysis14 as a
from shared import *
def main():
    arms=['generation','light','single','mean','multi','gate_single','gate_multi','light_cost','gate_cost','light_compass406','gate_compass406_cost']
    with tempfile.TemporaryDirectory(prefix='aris-qa-',dir=QREAL) as temp:
        t=Path(temp);local=t/'queue';local.mkdir()
        q.X=s.X=t;q.Q=s.Q=local
        s.BASE=t;s.D=t/'budget'
        q.data=s.data=lambda tag:t/'pool'/tag
        q.subjects=s.subjects=lambda:[dict(id=b,phase='independent') for b in ['empty','present']]
        save(t/'controls-status.json',{})
        save(s.D/'status.json',dict(phase='complete'))
        save(t/'full-target-timing-20261209/status.json',dict(phase='complete'))
        for b in ('empty','present'):save(t/f'admission/{b}.json',dict(eligible=True))
        def put(count):
            jobs={k:dict(status='completed' if i<count else 'pending') for i,k in enumerate(q.spec)}
            save(local/'queue_state.json',dict(run_id='test',jobs=jobs,counts=dict(completed=count)))
        put(627)
        assert not s.snapshot()['replay_ready'] and not (local/'report.md').exists()
        gt={'c':dict(id='c',defect='present',status='passed',seconds=2.,correct=1),
            'u':dict(id='u',defect='present',status='passed',seconds=2.,correct=None)}
        rows=[dict(defect=b,arm=m,order=[] if b=='empty' else ['c','u'] if m=='multi' else ['u','c'],audit=dict(calls=0),resident=0.) for b in ('empty','present') for m in arms]
        for k,name in enumerate(GEN):
            for kind in ('validated','supplement'):
                path=t/'results'/'independent'/name/kind
                a.analyse(rows,gt,{'present','empty'},path)
                save(path/'overlap.json',dict(count=0))
                r=read(path/'metrics.json')
                assert r['known_repairable']==r['unknown_passing']==1 and r['defects']==2
                assert r['comparisons']['multi-vs-single']['rr']['delta']==.5
                assert r['comparisons']['gate_cost-vs-light_cost']['resident600']['n']==2
                key=f'report-{k}-independent-{kind}'
                save(t/q.spec[key]['expected_output'],dict(rc=0,job=key,args=q.spec[key]['cmd'].split()[1:]))
                assert q.verify_result(key)==sha(path/'metrics.json')
        put(628)
        assert s.snapshot()['replay_ready'] and '尚未全部结束' in (local/'report.md').read_text()
        save(t/'timing-cohort.json',['empty','present'])
        for k,name in enumerate(GEN):
            folder=t/'timing'/'live'/name/'cold'
            for i in range(8):save(folder/'jobs'/f'{i}.json',{})
            v={'empty':dict(hit=False,seconds=.1),'present':dict(hit=True,seconds=5.)}
            save(folder/'paired.json',{m:dict(all_defects_hit=a.paired(v,v,'hit'),wall_seconds=a.paired(v,v,'seconds'),incomplete=0) for m in ['generation','light_cost','gate_multi']})
            key=f'wall-{k}'
            save(t/q.spec[key]['expected_output'],dict(rc=0,job=key,args=q.spec[key]['cmd'].split()[1:]))
            assert q.verify_result(key)==sha(folder/'paired.json')
        put(630)
        assert s.snapshot()['completed'] and '冷启动串行实测' in (local/'report.md').read_text()
        save(folder/'paired.json',{})
        try:q.verify_result(key)
        except AssertionError:pass
        else:raise AssertionError('invalid evidence accepted')
    rec=dict(utc=now(),test_only=True,verified=['no interim ranking at 627','empty pool coverage','unknown pass','paired MRR','replay at 628','cold at 630','invalid evidence rejected'],passed=True)
    save(QREAL/'aris-test.json',rec);print(json.dumps(rec))
if __name__=='__main__':
    QREAL=q.Q
    main()
