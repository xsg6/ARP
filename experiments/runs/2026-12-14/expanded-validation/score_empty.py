"""Compatibility adapter for empty pools. Keep the registered scorer unchanged."""
from shared import *
import score
from policy import schedule as frozen_schedule

def schedule(rows,arm,light,callback):
    order,audit=frozen_schedule(rows,arm,light,callback)
    if not rows:
        assert not order and not audit['selected'] and not audit['calls']
        assert audit['scores']==[] or audit['scores']=={}
        audit=dict(audit,scores={})
    return order,audit

def check():
    from evaluate import replay_one
    from analysis14 import analyse
    import tempfile
    with tempfile.TemporaryDirectory(dir=X) as t:
        folder=Path(t)
        score.X=folder
        score.data=lambda tag:folder/tag
        save(folder/'blocks.json',[['too-long','ineligible']])
        for b in ['too-long','ineligible']:save(folder/'test'/'generation'/(b+'.json'),dict(ids=[]))
        score.run('test',0)
        preds=lines(folder/'test/predictions/0.jsonl')
        assert len(preds)==22 and all(r['audit']['scores']=={} and not r['order'] for r in preds)
        analyse(preds,{},set(['too-long','ineligible']),folder/'result')
        res=read(folder/'result/metrics.json')
        assert res['defects']==2 and res['known_repairable']==0
        assert all(v['mrr'] is None and v['resident600']==0 for v in res['metrics'].values())
        rows=[dict(id=k,defect='demo',original='x',patch=k,window=['x',k],gen_score=s) for k,s in [('c',-2.),('b',-1.)]]
        assert schedule(rows,'generation',None,None)==frozen_schedule(rows,'generation',None,None)
    save(X/'empty-regression.json',dict(utc=now(),passed=True,defects=2,score_rows=22,arms=11,known_repairable=0,mrr=None,nonempty_generation_unchanged=True))

if __name__=='__main__':
    score.schedule=schedule
    if sys.argv[1]=='--test':check()
    else:score.run(sys.argv[1],int(sys.argv[2]))
