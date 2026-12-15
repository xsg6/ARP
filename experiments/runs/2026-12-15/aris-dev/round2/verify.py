"""Python >=3.10, stdlib. Replay decision bounds from numeric inputs and immutable round 1 logs."""
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from itertools import product
from hashlib import sha256
import argparse, json, math

R = Path(__file__).resolve().parent
RAW = R.parent/'round1'/'records.zip'
FROZEN = '003ce18715d0b9a74b76ffc0881fe6bd678ab45f05c936f4865ab49472b39cc3'
SIZES = {'historical': (197,4493), 'Qwen2.5-Coder-7B-Instruct': (78,866),
         'deepseek-coder-6.7b-instruct': (78,166)}
TIME = (30,60,90,120,180,600)
ARMS = 'B1 B2 B3 B4 O1 O2 CLOCK O3 MEAN FIX O4'.split()
COL = dict(O3=0, CLOCK=0, O4=1, MEAN=2)
EPS = 1e-8
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def best(available, col, factor, elapsed, t):
    # No outcomes. Log of each positive priority is affine in elapsed time.
    exponent = .25 + .5 * (1 - (t - elapsed) / t)
    def priority(i):
        x = available[i]
        return (-x[col] / max(1., x[3]*factor[x[4]])**exponent, i)
    return min(available, key=priority)

def check(row, data, plan, counts, issues, detail, divergence):
    a, t, b = row['arm'], row['budget'], row['bug']
    ctx = (data['tag'], b, a, t)
    pool, audit = data['items'].copy(), data['audit']
    cost, total = row['setup'], row['decision']
    assert cost == plan['charge'] and min(cost, total) >= 0 and math.isfinite(cost+total), ctx
    assert len(plan['queried']) == row['semantic_calls'] and set(plan['queried']) <= pool.keys(), ctx
    if a in COL:
        assert plan['queried'] == (data['queried'] if a in ('O4','MEAN') else []), ctx
    seq, cut = row['trace'], row['interrupted']
    assert len(seq) == row['completed'] and len(seq)+int(cut is not None) == row['attempted'], ctx
    counts['records'] += 1
    counts['empty'] += int(not pool)
    counts['interrupted'] += int(cut is not None)
    factor, first, unknown, timeouts = [1.,1.], None, 0, 0
    for j, i in enumerate(seq + ([] if cut is None else [cut]), 1):
        assert i in pool and cost < t+EPS, (ctx, j, 'impossible start')
        lo, hi = cost, min(t, cost+total)
        before = factor.copy()
        if a in COL:
            ends = [best(pool, COL[a], factor, x, t) for x in (lo, hi)]
            counts['dynamic_choices'] += 1
            if ends[0] != ends[1]:
                issues.append([*ctx, j, 'ambiguous order', i, ends])
                counts['ambiguous'] += 1
            else:
                assert ends[0] == i, (ctx, j, i, ends)
                counts['matched'] += 1
            if a == 'O3' and divergence and j == divergence[0]:
                plain = [best(pool, 0, [1.,1.], x, t) for x in (lo, hi)]
                counts['different_next'] += 1
                if ends == [i,i] and plain == [divergence[1]]*2:
                    counts['recovered_clock_choice'] += 1
                    counts['recovered_through_first'] += int(divergence[2])
        # Only after the choice. A partial validation cannot change any state.
        seconds, status, correct = audit[i]
        x = pool.pop(i)
        if j > len(seq):
            assert cost+total+seconds > t-EPS and row['seconds'] == t, (ctx, j, 'bad cut')
            counts['boundary_uncertain'] += int(cost+seconds <= t+EPS or cost+total >= t-EPS)
        else:
            cost += seconds
            assert cost <= t+EPS, (ctx, j, 'over budget')
            counts['boundary_uncertain'] += int(cost+total > t+EPS)
            if a in ('O3','MEAN','O4'):
                factor[x[4]] = .5*factor[x[4]] + .5*max(.25,min(4.,seconds/x[3]))
                counts['updates'] += 1
            if status == 'passed' and correct == 1 and first is None:
                first = j
                assert cost-EPS <= row['capped'] <= min(t,cost+total)+EPS, (ctx, j, 'cap')
            unknown += int(status == 'passed' and correct is None)
            timeouts += int(status.endswith('_timeout'))
        if detail and a in COL:
            print(json.dumps(dict(key=ctx, step=j, id=i, interval=[lo,hi], endpoints=ends,
                       scale_before=before, scale_after=factor, predicted=x[3],
                       group=x[4], adjusted=max(1.,x[3]*before[x[4]]),
                       observed_if_completed=seconds if j<=len(seq) else None)))
    assert row['first_attempt'] == first and row['hit'] == int(first is not None), ctx
    assert first is not None or row['capped'] == t, ctx
    assert (row['unknown'], row['archived_timeouts']) == (unknown, timeouts), ctx
    if cut is None:
        assert not pool or cost+total >= t-EPS, (ctx, 'premature stop')
        assert abs(row['seconds'] - min(t,cost+total)) <= EPS, (ctx, 'wall time')
        if pool:
            counts['budget_exit_no_id'] += 1
    counts['unknown_completed'] += unknown
    counts['archived_timeouts'] += timeouts

def read_rows(archive, name):
    with archive.open(name) as h:
        for line in h:
            yield json.loads(line)

def verify(smoke, detail):
    pack = R/('smoke.zip' if smoke else 'inputs.zip')
    assert digest(RAW) == FROZEN and __debug__
    result = dict(inputs_sha256=digest(pack), records_sha256=FROZEN, smoke=smoke,
                  cohorts={}, issues=[])
    inputs = {tag:{} for tag in SIZES}
    with ZipFile(pack) as z:
        for d in read_rows(z, 'inputs.jsonl'):
            q = inputs[d['tag']]
            assert d['bug'] not in q and d['items'].keys() == d['audit'].keys()
            for i,x in d['items'].items():
                assert len(x)==5 and min(x)>=0 and x[3]>=1 and x[4] in (0,1) and all(map(math.isfinite,x))
                sec, status, correct = d['audit'][i]
                assert sec > 0 and math.isfinite(sec) and correct in (0,1,None)
            q[d['bug']] = d
    with ZipFile(RAW) as z:
        for tag, data in inputs.items():
            n = sum(len(d['items']) for d in data.values())
            assert data and (smoke or SIZES[tag] == (len(data), n))
            plans, rows = {}, {}
            for what, table, keys in [('plans', plans, ['bug','arm']), ('trace', rows, ['bug','arm','budget'])]:
                for row in read_rows(z, tag+'.'+what+'.jsonl'):
                    if row['bug'] in data:
                        key = tuple(row[k] for k in keys)
                        assert key not in table
                        table[key] = row
            assert set(plans)==set(product(data,ARMS)) and set(rows)==set(product(data,ARMS,TIME))
            q = [len(d['queried']) for d in data.values()]
            bytime = {}
            result['cohorts'][tag] = dict(bugs=len(data), candidates=n, queried=sum(q),
                                            queried_bugs=sum(bool(v) for v in q), by_budget=bytime)
            for t in TIME:
                counts = Counter({k:0 for k in ['matched','ambiguous','boundary_uncertain','budget_exit_no_id',
                                 'different_next','recovered_clock_choice','changed_through_first','recovered_through_first']})
                bytime[str(t)] = counts
                for b,d in data.items():
                    x, y = rows[b,'O3',t], rows[b,'CLOCK',t]
                    changed = x['hit'] and y['hit'] and x['trace'][:x['first_attempt']] != y['trace'][:y['first_attempt']]
                    counts['changed_through_first'] += int(changed)
                    divergence = next(((j,k,changed) for j,(i,k) in enumerate(zip(x['trace'],y['trace']),1) if i!=k), None)
                    for a in ARMS:
                        check(rows[b,a,t],d,plans[b,a],counts,result['issues'],
                              detail == [tag,b,a,str(t)],divergence)
                        counts[a+'_hit'] += rows[b,a,t]['hit']
                    delta = rows[b,'O4',t]['capped'] - rows[b,'B2',t]['capped']
                    counts['O4_vs_B2_'+('earlier' if delta < 0 else 'later' if delta > 0 else 'equal')] += 1
    return json.dumps(result, sort_keys=True, indent=2)+'\n'

if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without -O')
    p = argparse.ArgumentParser()
    p.add_argument('--smoke', action='store_true')
    p.add_argument('--detail', nargs=4, metavar=('POOL','BUG','ARM','BUDGET'))
    p.add_argument('--save', action='store_true')
    args = p.parse_args()
    report = verify(args.smoke, args.detail)
    if args.save:
        path = R / ('smoke.json' if args.smoke else 'audit.json')
        with path.open('x',encoding='utf8',newline='\n') as h:
            h.write(report)
        print(path.name, digest(path))
    elif not args.detail:
        print(report,end='')
