"""Offline verification of the aggregate counts and test families in the Chapter 3 supplements.
Run with Python 3.10+ from any working directory, with the adjacent JSON inputs intact.
The output contains summaries only. It does not recreate models, labels or resamples.
"""
import hashlib
import json
import math
from fractions import Fraction as R
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PINS = {
    'G136_UNIQUE.json': '683cd44059b2fccb1c004bcf4c1a249631d447c936345bd3c976535d11c06d76',
    'G136_TESTS.json': 'c4cf8586f6b8a682a1df9219d4458a36dabf037b6f29ada07c38f39bb471df34',
    'G160_SUMMARY.json': '54da53d68f6b5cf1207df71245cd9fe4de333c330f6914675f00cb7776d5a265',
    'G162_SUMMARY.json': 'cc9b0e56a7c033daf77cc9367fe6d1efa99af32fdc95052452772f3931952f96',
    'G163_SUMMARY.json': 'a0febfd920109019b1da302a5fed4562a10c1461c2de3b4bc0869ff10a2261d7',
    'G164_SUMMARY.json': '1521aadf597874e6b10c6ba9ef98c4634ade993e766cb2d84b5a15651700b95e',
    'G181_SUMMARY.json': '7b5a32f7f4a67fa53daa3968105f188ef0cd817130e0d86d977e023714ea8013',
}
PAPER = {'136': 'defects', '141': 'gitbug', '150': 'humaneval', '153': 'matched_projects'}
DATASETS = ('defects4j', 'gitbugjava', 'humanevaljava')
CONFIGS = ('base', 'lora', 'fft')
CONTROLS = ('G0B', 'RC', 'J1')


def require(flag, message='inconsistent aggregate'):
    if not flag:
        raise ValueError(message)


def load_verified(name):
    require(type(name) is str and name in PINS, 'Input file not listed')
    file = ROOT / name
    require(file.resolve() == file and file.is_file(), name)
    raw = file.read_bytes().replace(b'\r\n', b'\n')
    require(hashlib.sha256(raw).hexdigest() == PINS[name], 'Check file version: ' + name)
    return json.loads(raw)


def as_fraction(x):
    require(type(x) is list and len(x) == 2 and all(type(v) is int for v in x) and x[1] > 0)
    return R(*x)


def sign_p(counts, n):
    """Exact two-sided binomial test on wins and losses, excluding ties."""
    require(len(counts) == 3 and sum(counts) == n)
    require(all(type(v) is int and v >= 0 for v in counts))
    wins, _, losses = counts
    m = wins + losses
    tail = sum(math.comb(m, i) for i in range(1 + min(wins, losses)))
    return min(R(1), R(2 * tail, 2 ** m))


def holm(probs):
    """Step-down adjustment with one hypothesis per input entry."""
    ordered = sorted(probs, key=probs.get)
    result, value = {}, R(0)
    for rank, key in enumerate(ordered):
        require(0 <= probs[key] <= 1)
        value = max(value, min(R(1), (len(ordered) - rank) * probs[key]))
        result[key] = value
    return result


def family(probs, saved, size):
    require(set(probs) == set(saved) and len(probs) == size, 'test family')
    values = holm(probs)
    for key, p in values.items():
        require(p == as_fraction(saved[key]), 'Holm: ' + key)
    return values


def decimal(x):
    return None if x is None else float(format(float(x), '.12g'))


def first_hit(dataset, name, rival, n, a, b, wins, p, delta):
    return dict(dataset=dataset, metric='MRR', method=name, rival=rival, n=n,
                score=decimal(a), reference=decimal(b), difference=decimal(delta),
                win_tie_loss=wins, p=decimal(p))


def repair_first(doc, stats):
    """G136 prints MRR with ten decimals. Restore the unique integer rank sum."""
    data = doc['coverage']['known']
    n, methods = data['n'], data['methods']
    require(n == 144 and doc['coverage']['mixed']['n'] == 5)
    probs, published, result = {}, {}, {}

    def score(method):
        value = R(str(methods[method][0]))
        restored = R(round(value * 2520 * n), 2520 * n)
        require(abs(restored - value) <= R(1, 10**10))
        require(0 <= methods[method][1] <= methods[method][2] <= n)
        return restored

    for baseline in (*CONTROLS, 'C10x'):
        k = 'J10__' + baseline
        item, test = doc['contrasts'][k], stats['tests']['unique']['contrasts'][k]
        p = sign_p(item['wtl'], n)
        require(p == as_fraction(test['p']), k)
        a, b = score('J10'), score(baseline)
        require(abs(a - b - R(str(item['delta']))) <= R(1, 10**10))
        for cutoff, col in [('1', 1), ('5', 2)]:
            gain, loss = test['gains_losses'][cutoff]
            both = methods['J10'][col] - gain
            require(0 <= gain <= item['wtl'][0] and 0 <= loss <= item['wtl'][2])
            require(both >= 0 and both + loss + gain <= n and both + loss == methods[baseline][col])
        probs[k], published[k] = p, test['holm']
        row = first_hit('defects4j', 'J10', baseline, n, a, b, item['wtl'], p, a-b)
        row.update(top5=[methods['J10'][2], methods[baseline][2]], before=[methods['J10'][3], methods[baseline][3]])
        result[k] = row
    for key, adj in family(probs, published, 4).items():
        result[key]['holm4'] = decimal(adj)
    return result


def pairs(cell, method, rival, comparison):
    n = cell['defects']
    require(0 < n <= cell['pairs'])
    for m in (method, rival):
        require(0 <= cell['ordered'][m] <= cell['pairs'])
    a = as_fraction(cell['macro'][method])
    b = as_fraction(cell['macro'][rival])
    require(0 <= a <= 1 and 0 <= b <= 1 and a - b == as_fraction(comparison['difference']))
    p = sign_p(comparison['wins'], n)
    require(p == as_fraction(comparison['exact']))
    return p, dict(metric='within_defect_AUC', n=n, pairs=cell['pairs'], method=method, rival=rival,
                   score=decimal(a), reference=decimal(b), difference=decimal(a-b),
                   delta_correct_pairs=cell['ordered'][method] - cell['ordered'][rival],
                   win_tie_loss=comparison['wins'], p=decimal(p))


def repair_pairs(doc, sensitivity):
    """Preserve both the original family and the explicit auxiliary comparison."""
    report, individual, projects = {}, {}, {}
    for run, source in PAPER.items():
        panel = doc[source]
        unit = sensitivity['panels'][run]
        score = panel['strata']['correct']
        require(unit['counts']['defects'] == score['defects'])
        rivals = ('HB', 'HW', 'SBx') if run == '153' else CONTROLS
        for rival in rivals:
            key = run + '_' + rival
            result = panel['contrasts'][rival]
            individual[key], info = pairs(score, 'J10', rival, result)
            report[key] = info
            detail = unit['systems'][rival]
            require(as_fraction(detail['defect'][0]) == as_fraction(result['difference']))
            lo, hi = map(as_fraction, detail['defect'][1:3])
            require(-1 <= lo <= hi <= 1)
            require(len(detail['defect']) == 5 and all(lo <= as_fraction(q) <= hi for q in detail['defect'][3:]))
            info['range_when_unresolved_completed'] = [decimal(lo), decimal(hi)]
            if run != '150':
                n = detail['projects']
                require(n == result['projects'])
                require(as_fraction(detail['project'][0]) == as_fraction(result['project_mean']))
                p = sign_p(detail['wins'], n)
                require(p == as_fraction(detail['sign']))
                projects[key] = p
                info.update(projects=n, project_p=decimal(p), project_delta=decimal(as_fraction(result['project_mean'])))
    for table, published, primary_n, adj in [
            (individual, doc['tests'], 11, 'holm11'), (projects, sensitivity, 8, 'project_holm8')]:
        primary = {k:v for k,v in table.items() if k != '153_SBx'}
        for key, p in family(primary, published['primary'], primary_n).items():
            report[key][adj] = decimal(p)
        for key, p in family(table, published['extended'], primary_n+1).items():
            report[key][adj + '_plus_SBx'] = decimal(p)
    return report


def agreement(tab):
    a,b,c,d = tab['cells']
    n = a + b + c + d
    require(n == tab['n'] and min(a,b,c,d) >= 0)
    chance = (a+b)*(a+c) + (c+d)*(b+d)
    if n:
        require(R(a+d,n) == as_fraction(tab['observed']))
    else:
        require(tab['observed'] is None)
    if min(a+b,c+d,a+c,b+d) == 0:
        require(tab['kappa'] is None)
    else:
        require(as_fraction(tab['kappa']) == R(n*(a+d)-chance, n*n-chance))


def coverage(data, older, later):
    """Do not equate default false flags with direct negative reviews."""
    slots, patches = data['slots'], data['positions']
    q = later['counts']
    require(slots['assigned'] == q['assigned'])
    require(slots['assigned'] == sum(slots.get(k,0) for k in ('evaluated','missing','empty','absent')))
    require(patches['positions'] == 10 * slots['has_pool'] == q['positions'])
    require(q['positions'] == q['passed']+q['m']+q['f'])
    require(q['m'] == patches.get('missing',0))
    require(q['passed'] == patches['pass'] == sum(q[k] for k in ('a','s','n','u')))
    require(q['a'] == patches['auto'])
    require(q['target'] == q['automatic_pool']+q['semantic_pool'])
    require(q['automatic_pool'] == slots['auto'] <= q['target'] <= slots['terminal'] <= slots['pass'])
    require(q['both'] <= min(q['negative_pool'], q['semantic_pool'], q['pairs']))
    require(older['agreement'] == later['agreement'])
    first = older['counts']
    for k in ('a','m','f','passed','positions','assigned','direct_reviewer_pair','same_blob'):
        require(first[k] == q[k])
    require(sum(later['reasons'].values()) == q['passed'])
    for k, name in [('s','positive'), ('n','negative')]:
        require(q[k] == q['agreed_'+name] + q['adjudicated_'+name])
        require(q[k] == first[k] + q['adjudicated_'+name])
    require(first['u'] - q['u'] == q['adjudicated_negative']+q['adjudicated_positive'])
    require(q['direct_reviewer_pair'] == later['agreement']['n'])
    agreement(later['agreement'])
    return {k:q[k] for k in ('assigned','positions','passed','a','s','n','u','automatic_pool',
                              'semantic_pool','target','both','pairs')}


def deepseek(doc, pairs_doc, labels):
    ps, qs, mrr, auc, counts = {}, {}, {}, {}, {}
    for dataset in DATASETS:
        for config in CONFIGS:
            group = dataset+'_'+config
            cohort = doc[dataset]['models'][config]
            counts[group] = coverage(cohort['coverage'], labels['initial']['panels'][group],
                                     labels['updated']['panels'][group])
            positions = cohort['panels']['auto']
            cell = pairs_doc['panels'][group]['auto']
            n = positions['n']
            require(0 < cell['defects'] <= n == counts[group]['automatic_pool'])
            for rival in CONTROLS:
                key = group+'_'+rival
                test = cohort['pairs'][rival]
                require(n == test['n'])
                u, v = (positions['sums'][m] for m in ('J10',rival))
                require(u[0]-v[0] == test['total'])
                for k, col in [('1',1),('5',2)]:
                    gain, both, loss = test['hits'][k]
                    require(0 <= gain <= test['wtl'][0] and 0 <= loss <= test['wtl'][2])
                    require(both >= 0 and both + gain + loss <= n)
                    require([both+gain,both+loss] == [u[col],v[col]])
                ps[key] = sign_p(test['wtl'], n)
                require(ps[key] == as_fraction(test['p']))
                a, b = R(u[0], n*2520), R(v[0], n*2520)
                mrr[key] = first_hit(dataset,'J10',rival,n,a,b,test['wtl'],ps[key],a-b)
                mrr[key].update(top5=[u[2],v[2]], before=[u[3],v[3]])
                qs[key],auc[key] = pairs(cell,'J10',rival,pairs_doc['comparisons'][key])
    for table, tests, output in [(ps,doc['stats'],mrr), (qs,pairs_doc,auc)]:
        for name,p in family(table,tests['combined'],27).items():
            output[name]['holm27'] = decimal(p)
        part = {k:v for k,v in table.items() if k.startswith('defects4j_')}
        for name,p in family(part,tests['primary'],9).items():
            output[name]['holm9'] = decimal(p)
    return dict(automatic_MRR=mrr, automatic_AUC=auc, coverage=counts)


def self_test():
    require(decimal(R(1, 2**488)) > 0)
    require(sign_p([0,0,0],0) == sign_p([0,7,0],7) == 1)
    require(sign_p([0,4,5],9) == sign_p([5,4,0],9) == R(1,16))
    require(holm({'a':R(1,10),'b':R(1,10),'c':R(4,5)}) == {'a':R(3,10),'b':R(3,10),'c':R(4,5)})
    agreement(dict(n=0, cells=[0,0,0,0], observed=None, kappa=None))
    agreement(dict(n=4, cells=[1,1,1,1], observed=[1,2], kappa=[0,1]))
    agreement(dict(n=3, cells=[1,2,0,0], observed=[1,3], kappa=None))
    for broken in (lambda:sign_p([1,1,1],2), lambda:sign_p([-1,0,3],2),
                   lambda:load_verified('unlisted'),lambda:as_fraction([1,0]),lambda:family({'x':R(1,4)},{'x':[1,3]},1)):
        try:
            broken()
        except ValueError:
            continue
        raise RuntimeError('negative control was not rejected')


def main():
    self_test()
    data = {k:load_verified(k) for k in PINS}
    first = repair_first(data['G136_UNIQUE.json'],data['G136_TESTS.json'])
    relative = repair_pairs(data['G160_SUMMARY.json'],data['G162_SUMMARY.json']['summary'])
    deep = deepseek(data['G163_SUMMARY.json'],data['G164_SUMMARY.json']['summary'],data['G181_SUMMARY.json'])
    return dict(verified=True, inputs=PINS, repair_first=first, repair_pairs=relative, deepseek=deep)


if __name__ == '__main__':
    require(len(sys.argv) == 1, 'No arguments required')
    output = json.dumps(main(),sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)
    sys.stdout.buffer.write(output.encode('ascii') + b'\n')
