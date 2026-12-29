"""G203. Paired comparisons for the G200 design using G197_METRICS.
Project keys are used only to group records and are never included in output.
"""
from collections import defaultdict,Counter
from fractions import Fraction as F
import G197_METRICS as metrics
if not __debug__:raise RuntimeError('requires assertions')
PRIMARY=[('P10D',t)for t in ['P1D','P0D','PSD','TD','I0','R0']]
SECONDARY=[('P10D',t) for t in ['P5D','PWD','PCD','PND','P10']]+[('P10',t)for t in ['P1','P0','PS','T0']]
MODES=['PS','P0','P1','P5','P10','PW','PC','PN']
BASE=['B','R0','I0','T0','D0','TD','FFT']
NAMES=BASE+[k+s for k in MODES for s in ('','D')]

def project_diff(left,right,projects,unit):
    diffs=defaultdict(list)
    for x,y,k in zip(left,right,projects,strict=True):diffs[k].append(F(x-y,unit))
    m=len(diffs)
    means=[sum(v)/len(v)for v in diffs.values()]
    omissions=[]
    if m>1:
        for i in diffs:
            rest=[q for k,l in diffs.items()if k!=i for q in l]
            omissions.append(sum(rest)/len(rest))
    return dict(count=m,equal=metrics.pair(sum(means)/m)if m else None,
                leave_out=[metrics.pair(min(omissions)),metrics.pair(max(omissions))]if omissions else None,
                group_wtl=[sum(x>0 for x in means),means.count(0),sum(x<0 for x in means)])
def extra(a,b,unit):
    v=list(map(int.__sub__,a,b))
    return dict(n=len(v),wtl=[sum(x>0 for x in v),v.count(0),sum(x<0 for x in v)],
                delta=metrics.fraction(sum(v),len(v)*unit))
def panel(rows,delay=lambda:None):
    stats,track=metrics.profile(rows,NAMES)
    tests={};descriptions={}
    for name in MODES:
        for row in rows:
            assert row['orders'][name][:1]==row['orders'][name+'D'][:1]
    for i,(label,den) in enumerate([('mrr',metrics.UNIT),('top10',1)]):
        projects=[r['project']for r in rows if i or set(r['known'])&set('as')]
        for a,b in PRIMARY+SECONDARY:
            delay()
            tag=a+'__'+b+'__'+label
            x,y=track[a][i],track[b][i]
            assert len(projects)==len(x)==len(y)
            if (a,b) in PRIMARY:
                tests[tag]=metrics.delta(x,y,den)
                tests[tag]['projects']=project_diff(x,y,projects,den)
            else:descriptions[tag]=extra(x,y,den)
    spread={}
    for name in MODES:
        x,y=track[name+'D'],track[name]
        spread[name]=dict(mrr=extra(x[0],y[0],metrics.UNIT),top10=extra(x[1],y[1],1))
    stats.update(comparisons=tests,description=descriptions,spread=spread)
    return stats
def run(groups,delay=lambda:None):
    assert set(groups)==set(metrics.BENCH)
    stats={};ps={}
    for source in metrics.BENCH:
        data=stats[source]=panel(groups[source],delay)
        for k,v in data['comparisons'].items():ps[source+'_'+k]=F(*v['p'])
    focus={k:v for k,v in ps.items()if k.startswith('defects4j_')}
    assert len(ps)==36 and len(focus)==12
    return dict(panels=stats,primary=metrics.holm(focus),combined=metrics.holm(ps),
                draws=metrics.REPS,unit=metrics.UNIT,seed=metrics.SEED)
def exercise():
    assert metrics.example()
    v=project_diff([0,3,2,0],[1,0,1,2],['a','a','b','c'],1)
    assert v==dict(count=3,equal=[0,1],leave_out=[[-1,2],[1,1]],group_wtl=[2,0,1])
    assert project_diff([1],[1],['a'],1)['leave_out']is None
    assert project_diff([],[],[],1)['equal']is None
    assert len(set(NAMES))==23
    return True
if __name__=='__main__':print(exercise())
