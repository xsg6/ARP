"""Verify D6 reported results from the archived development files only."""
from pathlib import Path
from statistics import mean
from datetime import datetime
from math import isclose, fsum
from hashlib import sha256
import json

D = Path(__file__).resolve().parent
D5 = D.parent / 'd5'
def read(path):
    return json.loads(path.read_bytes())
def digest(path):
    return sha256(path.read_bytes()).hexdigest()
def check(x, y):
    assert isclose(x, y, rel_tol=1e-10, abs_tol=1e-9), (x, y)
def project(b):
    return b.split('-')[0]

assert __debug__
s = read(D / 'summary.json')
for k, path in [('d1', D.parent / 'dev70.json'), ('d5', D5 / 'summary.json'),
                ('plan', D / 'PLAN.md'), ('script', D / 'control_times.py')]:
    assert digest(path) == s[k]
assert set(s['models']) == {'qwen', 'deepseek'}
previous = read(D5 / 'summary.json')
methods = ['pooled', 'local', 'count']
seen = {}
for m, a in s['models'].items():
    file = m + '.json'
    assert digest(D / file) == a['sha256']
    assert digest(D5 / file) == previous['models'][m]['sha256']
    rows, prior = read(D / file), read(D5 / file)
    assert len(rows) == 70 and set(rows) == set(prior)
    assert set(map(project, rows)) == set(a['projects']) == set(a['folds']) == {
        'Csv', 'Codec', 'Gson', 'JacksonCore'}
    for bug, r in rows.items():
        n = r['n']
        assert n == prior[bug]['n'] and r['actual'] == prior[bug]['full']
        assert r['ns'] >= 0
        if n:
            assert datetime.fromisoformat(r['control_mtime']) < datetime.fromisoformat(r['first_generation'])
            assert len(bytes.fromhex(r['control_sha256'])) == 32
            assert len(r['seconds']) == 3 and min(r['seconds']) > 0
            stamp = (r['control_mtime'], r['control_sha256'], r['seconds'])
            assert seen.setdefault(bug, stamp) == stamp
        else:
            assert not r['control_sha256'] and not r['control_mtime']
            assert sum(r['seconds']) == r['ns'] == r['actual'] == 0
        outside = [j for j in rows if project(j) != project(bug)]
        total = sum(prior[j]['n'] for j in outside)
        p = sum(prior[j]['n_test'] for j in outside) / total
        per = fsum(prior[j]['full'] for j in outside) / total
        f = a['folds'][project(bug)]
        assert f['n'] == total
        check(p, f['p'])
        check(per, f['per'])
        for i in range(3):
            check(f['avg'][i], fsum(rows[j]['seconds'][i] * prior[j]['n'] for j in outside) / total)
        def unit(j):
            x, y, z = rows[j]['seconds']
            return x + y + p * z
        check(r['pred']['local'], n * unit(bug))
        check(r['pred']['pooled'], n * fsum(unit(j) * prior[j]['n'] for j in outside) / total)
        check(r['pred']['count'], n * per)
    check(a['avg_ns'], mean(r['ns'] for r in rows.values()))
    check(a['fee_s'], mean(sum(r['seconds']) for r in rows.values()))
    for proj, agg in [(None, a['overall']), *a['projects'].items()]:
        ids = [b for b in rows if rows[b]['n'] and (not proj or project(b) == proj)]
        assert len(ids) == agg['nonempty']
        def err(b, k):
            return abs(prior[b]['full'] - rows[b]['pred'][k])
        for k in methods:
            check(mean(err(b, k) for b in ids), agg['mae'][k])
            if k == 'local':
                continue
            dif = {b: err(b, 'local') - err(b, k) for b in ids}
            check(mean(dif.values()), agg[k]['delta'])
            check(max(mean(dif[j] for j in ids if j != b) for b in ids), agg[k]['max_loo'])
            assert dif[agg[k]['worst']] == max(dif.values())
            assert dif[agg[k]['omit']] == min(dif.values())
            assert sorted(b for b in ids if dif[b] > 0) == agg[k]['worse']
    assert set(a['arms']) == {'gate_cost', 'light_cost'}
    for name, ar in a['arms'].items():
        old = {b: v['arms'][name] for b, v in prior.items()}
        ranks = [v['full'][0] for v in old.values() if v['full'][0]]
        assert len(ranks) == ar['known'] and ar['top1'] == ranks.count(1)
        check(mean(1 / rank for rank in ranks), ar['mrr'])
        check(1000 * mean(v['prep'] for v in old.values()), ar['prep_ms'])
        for budget in (180, 600):
            for mode in ('reuse', 'extra'):
                a0 = ar[str(budget)][mode]
                actual, caps, hits = set(), [], []
                flagged = {k: set() for k in methods}
                for b, r in rows.items():
                    v = r['arms'][name]
                    rank, h180, h600, t180, t600 = old[b]['full']
                    assert rank == v['rank'] and old[b]['prep'] == v['prep']
                    assert not rank or (h600 and t600 < 600)
                    assert bool(h180) == bool(rank and t600 <= 180)
                    check(t180, min(180, t600))
                    inc = r['ns'] * 1e-9 + (sum(r['seconds']) if mode == 'extra' else 0)
                    limit = budget - inc - v['prep']
                    tight, flags, h, cap = v[str(budget)][mode]
                    assert tight == (prior[b]['full'] > limit)
                    if tight:
                        actual.add(b)
                    for key in methods:
                        assert flags[key] == (r['pred'][key] > limit)
                        if flags[key]:
                            flagged[key].add(b)
                    assert h == bool(rank and t600 + inc <= budget)
                    check(cap, t600 + inc if h else budget)
                    caps.append(cap)
                    hits.append(h)
                assert len(actual) == a0['tight'] and sum(hits) == a0['hits']
                check(mean(caps), a0['capped_s'])
                for k in methods:
                    assert sorted(flagged[k] - actual) == a0[k]['fp']
                    assert sorted(actual - flagged[k]) == a0[k]['fn']
                assert sorted((actual & flagged['pooled']) - flagged['local']) == a0['new_misses']
    assert all(a['overall'][k]['delta'] > 0 for k in ['pooled', 'count'])
    assert a['arms']['gate_cost']['180']['reuse']['new_misses']
    print(m, 'OK', len(rows), a['overall']['nonempty'], 'stop')
print('distinct pre-generation control records', len(seen))
print('summary SHA256', digest(D / 'summary.json'))
