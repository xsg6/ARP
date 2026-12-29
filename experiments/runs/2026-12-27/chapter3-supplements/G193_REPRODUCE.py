"""G193. Exact operating points from the adjacent public G154 aggregate.
Python 3.10+, standard library, no training, external data, resampling or network.
"""
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys

SOURCE = '4ea27fe50408627412991638f3d0256873267b4d15ff8cc0b94f336949e91059'
ARMS = ('G','G0','G0B','RC','J1','J5','J10','S1x','SAx','SWx','SBx')
CONTROL = ('G','G0B','RC','J1','SWx','SBx')
GOALS = (90,95,100)
RULES = ('defects','patches','adjusted','observed_defects','observed_patches')
COLUMNS = ('k','cal_defects','cal_patches','cost','cost_without_target',
           'defects','patches','compile_failed','test_failed','overfit','unknown',
           'auto','semantic','goal_met')
DETAIL = ('J10_k','control_k','delta_cost','delta_defects','delta_patches',
          'J10_goal_met','control_goal_met','J10_meets_three_conditions')

def check(expr,message='invalid aggregate'):
    if not expr:
        raise ValueError(message)

def target(n,p):
    check(type(n) is int and n>0 and type(p) is int and 0<p<=100)
    return (n*p+99)//100

def levels(rows,unit):
    check(unit in ('defects','patches'))
    return [r[2] if unit=='defects' else r[10]+r[11] for r in rows]

def validate(curve,group,mode):
    check(group in ('cal','test') and mode in ('raw','unique') and len(curve)==10)
    pools,n,patch,den=(128,46,78,1279 if mode=='unique' else 1280) if group=='cal' else (217,70,103,2170)
    prev=[0]*12
    for k,row in enumerate(curve,1):
        check(len(row)==12 and all(type(v)is int and v>=0 for v in row))
        delta=[a-b for a,b in zip(row,prev,strict=True)]
        check(min(delta)>=0 and sum(row[6:])==row[0])
        check(0<delta[0]<=pools and 0<=delta[1]<=pools-n and delta[0]-delta[1]==n)
        check(row[0]<=pools*k and row[3]<=row[2]<=row[5]<=row[4]<=pools)
        check(row[2]<=n and row[2]<=row[10]+row[11]<=k*row[2])
        check(row[3]<=row[10]<=k*row[3])
        check(delta[2]<=delta[10]+delta[11] and delta[3]<=delta[10])
        check(delta[4]<=sum(delta[8:]) and delta[5]<=sum(delta[9:]))
        prev=row
    check(prev[0]==den and prev[1]==den-n*10 and prev[2]==n)
    check(prev[10]+prev[11]==patch and prev[5]==n)
    if group=='test':
        check(prev==[2170,1470,70,59,97,70,535,1365,77,90,85,18])

def choose(seq,p,adjust=False):
    # First cumulative prefix with enough hits. An overflow uses the entire pool.
    n=seq[-1]
    check(len(seq)==10 and n>0 and sorted(seq)==seq and seq[0]>=0)
    required=target(n+int(adjust),p)
    k=next((j for j,v in enumerate(seq,1) if v>=required),10)
    # Independent rank-multiset reconstruction. No random tie breaking.
    values=[]
    for j,(last,now) in enumerate(zip([0]+seq[:-1],seq,strict=True),1):
        values.extend([j]*(now-last))
    if adjust:
        values.append(10)
    check(len(values)==n+int(adjust))
    q=next(idx for idx in range(1,len(values)+1) if 100*idx>=p*len(values))
    check(k==values[q-1] and q==required)
    return k,values[:n]

def omission(seq,p,values):
    bins=Counter()
    for v in values:
        reduced=values.copy()
        reduced.remove(v)
        a=reduced[target(len(reduced),p)-1]
        b=next(k for k,r in enumerate(seq,1) if 100*(r-int(v<=k))>=p*(len(values)-1))
        check(a==b)
        bins[str(a)]+=1
    return dict(bins)

def metric(rule):
    check(rule in RULES)
    return 'patches' if 'patches' in rule else 'defects'

def record(arm,rule,p):
    choice=arm['test'] if rule.startswith('observed_') else arm['cal']
    unit=metric(rule)
    seq=levels(choice,unit)
    k,values=choose(seq,p,rule=='adjusted')
    if rule=='defects':
        check(arm['limits'][str(p)]==dict(k=k,omission=omission(seq,p,values)))
    c=arm['cal'][k-1]
    r=arm['test'][k-1]
    curve=levels(arm['test'],unit)
    met=100*curve[k-1]>=curve[-1]*p
    check(r[:2]==[217*k,147*k])
    if rule.startswith('observed_'):
        check(met and bisect_left(curve,target(curve[-1],p))+1==k)
    return [k,c[2],c[10]+c[11],r[0],r[1],r[2],r[10]+r[11],*r[6:],met]

def compare(left,right,rule):
    i=5 if metric(rule)=='defects' else 6
    meets=left[-1] and left[i]>=right[i] and left[3]<right[3]
    return [left[0],right[0],left[3]-right[3],left[5]-right[5],left[6]-right[6],
            left[-1],right[-1],meets]

def history(tests,points,checks):
    check(set(tests)==set(CONTROL))
    for key in CONTROL:
        a,b=points['J10'],points[key]
        t=tests[key]
        totals=[217,a[3],b[3],70,a[5],b[5]]
        check(t['k']==[a[0],b[0]] and t['totals']==totals)
        check(len(t['groups'])==len(t['omitted'])==11)
        check(list(map(sum,zip(*t['groups'].values(),strict=True)))==totals)
        for label,row in t['groups'].items():
            check([x+y for x,y in zip(row,t['omitted'][label],strict=True)]==totals)
        check(sum(t['wtl'])==70 and t['wtl'][0]-t['wtl'][2]==a[5]-b[5])
        check(t['meets'] is checks[key][-1])

def replay(d,mode):
    doc=d['summary'][mode]
    check(set(doc['arms'])==set(ARMS) and doc['fit'][0]==(1350 if mode=='raw' else 1349))
    check(d['checks']['checks'][mode]==dict(arms=11,calibration_omissions=1518,curve_entries=220,paired=6,verified=True))
    for arm in doc['arms'].values():
        for group in ('cal','test'):
            validate(arm[group],group,mode)
            check(arm[group][-1]==doc['arms']['G'][group][-1])
    rows={}; pairs={}
    for rule in RULES:
        rows[rule]={}; pairs[rule]={}
        for p in GOALS:
            items={key:record(doc['arms'][key],rule,p) for key in ARMS}
            check(all(len(a)==len(COLUMNS) for a in items.values()))
            comp={key:compare(items['J10'],items[key],rule) for key in CONTROL}
            check(all(len(b)==len(DETAIL) for b in comp.values()))
            rows[rule][str(p)]=items
            pairs[rule][str(p)]=comp
            if p==95 and rule=='defects':
                history(doc['tests'],items,comp)
    return rows,pairs

def self_test():
    for vals in ([0]*9+[46],[46]*10,[1,1,2,23,43,44,44,45,45,46],[0]*2+[1]*8):
        for p in GOALS:
            for adj in (False,True):
                k,s=choose(vals,p,adj)
                check(len(s)==vals[-1])
                check(k==10 if adj and p==100 else vals[k-1]>=target(vals[-1]+int(adj),p) or k==10)
    check(choose([1,1,2,23,43,44,44,45,45,46],95)[0]==6)
    check(choose([1,1,2,23,43,44,44,45,45,46],95,True)[0]==8)
    check(choose([78]*10,100)[0]==1 and choose([78]*10,100,True)[0]==10)
    check(target(103,95)==98 and target(70,95)==67 and target(78,95)==75)
    check(omission([1,2,3,3,3,3,3,3,3,3],95,[1,2,3])=={'2':1,'3':2})
    for bad in ([0]*10,[3]+[1]*9,[1]*9):
        try:
            choose(bad,95)
        except ValueError:
            continue
        raise ValueError('invalid histogram accepted')

def run(d):
    self_test()
    check(d['checks']['stage']=='verified' and d['audit']['verified'] is True)
    check(d['audit']['orders']==7590 and d['audit']['train']==135)
    check(d['checks']['primary']==6 and d['checks']['arms']==11)
    check(set(d['summary'])=={'raw','unique'})
    rows,pairs=replay(d,'unique')
    alt,diff=replay(d,'raw')
    for arm in ARMS:
        check(d['summary']['raw']['arms'][arm]['test']==d['summary']['unique']['arms'][arm]['test'])
    # Publish both kinds of changes, including any changes to selection counts alone.
    differences=[]; deltas=[]
    for rule in RULES:
        for p in map(str,GOALS):
            for key in ARMS:
                if rows[rule][p][key]!=alt[rule][p][key]:
                    differences.append([rule,p,key,alt[rule][p][key]])
            for key in CONTROL:
                if pairs[rule][p][key]!=diff[rule][p][key]:
                    deltas.append([rule,p,key,diff[rule][p][key]])
    return dict(source=SOURCE,observed='description only',columns=COLUMNS,comparison=DETAIL,
                selection=dict(defects=46,patches=78,pools=128),
                evaluation=dict(defects=70,patches=103,pools=217),
                methods=rows,j10_vs=pairs,raw_method_changes=differences,raw_comparison_changes=deltas)

def main():
    f=Path(__file__).resolve().parent/'G154_SUMMARY.json'
    check(f.resolve()==f and f.is_file())
    b=f.read_bytes().replace(b'\r\n',b'\n')
    check(hashlib.sha256(b).hexdigest()==SOURCE,'G154 version mismatch')
    out=json.dumps(run(json.loads(b)),sort_keys=True,separators=(',',':'),allow_nan=False)
    sys.stdout.buffer.write(out.encode('ascii')+b'\n')

if __name__=='__main__':
    main()
