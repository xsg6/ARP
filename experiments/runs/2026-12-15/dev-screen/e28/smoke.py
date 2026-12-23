"""Synthetic checks only. No production input, GPU, experiment actions or network."""
import collections,json
from cohort import orderpairs,counts
from report import remap,guard,summ
from run import D
stats=counts(dict(cases=[]))
assert json.loads(json.dumps(stats))==stats and set(stats['deepseek'])=={'10','20','50'}
def fake(i,j,donor=False):
    return dict(bug='Csv-1',gen='qwen',levels={'10':dict(ids=i,**({'donor':0} if donor else {})),
        '20':dict(ids=j,**({'donor':0} if donor else {})), '50':dict(ids=[3,2,1,0])})
c=collections.Counter();x=fake([1],[1]);assert len(orderpairs(x,c))==1 and x['levels']['20']['origin']=='share10'
x=fake([1],[1],True);assert not orderpairs(x,c) and x['levels']['10']['origin']=='E27'
x=fake([],[]);assert not orderpairs(x,c) and x['levels']['10']['origin']=='empty'
rot=[orderpairs(fake([2],[3,2]),c) for _ in range(4)]
for k in (10,20):
    assert sorted((r[0][0]==k,dict(r)[k][0]) for r in rot)==[(a,b) for a in [False,True] for b in ['B0','B3']]
x=dict(fee=10,rows=[dict(i=4),dict(i=1)])
y=remap(x,[4,1],[7,0],3);assert x['fee']==10 and x['rows'][0]['i']==4 and y['rows']==[dict(i=7),dict(i=0)] and y['fee']==3
if not (D/'finished.json').exists():
    try:guard()
    except FileNotFoundError:pass
    else:raise AssertionError('incomplete run gate')
def arm(v):
    return dict(wall=v,fee=1,total=v+1,session='a',complete_tests=0,terminal={},parse={},passed=[],known=[],wrong=[],unknown=[],
                first=None,correct=None,first_path=None,correct_path=None,caps={c:dict(passed=[],known=[]) for c in ('180','600')})
rows={f'P{i%4}-{i}':{k:dict(origin='E28',n=1,issues=[],B0=arm(10),B3=arm(7 if k==10 else 5)) for k in (10,20,50)} for i in range(70)}
t=summ(rows);assert t['change_pp']==20 and t['change_ci']==[20,20] and t['supports']
rows['P0-0'][10]['issues'].append('timeout')
assert not summ(rows)['supports']
print('SYNTHETIC_OK')
