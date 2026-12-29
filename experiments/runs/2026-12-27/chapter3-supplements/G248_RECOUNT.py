"""Recalculate sample accounting using only five public aggregate files.
Python 3.10+ standard library. No training, model selection, or new outcomes.
Use python -I -B G248_RECOUNT.py [coverage|comparisons|design] > output.csv
"""
import csv, hashlib, io, json, sys
from fractions import Fraction
from math import comb
from pathlib import Path

if not __debug__:
    raise RuntimeError("Please run with assertions enabled")
ROOT = Path(__file__).resolve().parent
PINS = {
    'G136_UNIQUE.json': '683cd44059b2fccb1c004bcf4c1a249631d447c936345bd3c976535d11c06d76',
    'G208_VERIFIED.json': '2f8bcde05205f993d9cbd62da977b4b0e657563edbcf4882a2b462862d453ecb',
    'G211_VERIFIED.json': 'cf06f13b67f078a095b950e4161da42dbc698b1e468e34fc7321f7248f7bc6f9',
    'G216_VERIFIED.json': '59e31722b44b5a2b077727afce3317e4975747aea3713f8485ca3fc3ba7ab81c',
    'G247_CONTRASTS.csv': '31c21751c0c359110510940ae6309656fae4a8ad45a9b05c1fdbf4342f4f494c',
}

def read(i):
    name = list(PINS)[i]
    # Normalize a text checkout with CRLF in the same way as the published LF files.
    b = (ROOT / name).read_bytes().replace(b'\r\n', b'\n')
    assert hashlib.sha256(b).hexdigest() == PINS[name], name
    return json.loads(b) if name.endswith('.json') else csv.DictReader(io.StringIO(b.decode('utf8')))

def coverage():
    ref = read(0)
    assert ref['total'] == [1293, 2958, 131, 196, 188, 32]
    assert ref['coverage']['known']['n'] == ref['coverage']['optimistic']['n'] == 144
    yield ('benchmark', 'target', 'assigned', 'single_R', 'all_D', 'raw_union', 'R_positions_suppressed_defects',
           'R_target_lost_at_source', 'also_hit_by_D', 'R_retained', 'four_pool', 'in_both_pools',
           'four_only', 'single_only', 'neither_pool', 'aligned_all_four_targets', 'exact_all_four_targets')
    groups, common, status = read(1)['panels'], read(2), read(3)['panels']
    for d, one in groups.items():
        z = common['FULL'][d]
        tally = status['FULL'][d]['population']
        assert z['defects'] == one['n'] == tally['assigned']
        assert z['n_known'] == tally['known_only'] + tally['both']
        assert z['grade_a'] + z['grade_s'] == tally['known_candidates']
        assert z['grade_u'] == tally['open_candidates'] == tally['open_known'] + tally['open_only']
        assert z['grade_x'] == 0 and z['positions'] >= z['kept'] and (z['positions'] - z['kept']) % 10 == 0
        for key, counts in one['masks'].items():
            assert key in ('known', 'auto') and len(counts) == 16 and sum(counts) == one['n']
            def hit(mask):
                return sum(v for bits, v in enumerate(counts) if bits & mask)
            r, deep, whole = (hit(i) for i in (1, 14, 15))
            if d == 'defects4j':
                assert r == ref['coverage']['known' if key == 'known' else 'automatic']['n']
            # G210 removes only R positions. The DeepSeek union is retained, including its overlap.
            assert [hit(i) for i in (2, 4, 8)] == [z[key+'_'+c] for c in 'FLB']
            assert whole == z['raw_'+key]
            y = z['n_'+key]
            assert y == z['kept_'+key]
            retained = z[key+'_R']
            loss = whole - y
            outside = deep - (r + deep - whole)
            inside = r - loss
            rescued = r - retained - loss
            assert outside == sum(counts[2::2]) and inside == y - outside
            assert 0 <= loss <= counts[1] and 0 <= rescued <= sum(counts[3::2])
            assert retained + rescued == inside and loss + inside == r
            assert one['n'] - y - loss == counts[0]
            yield (d, key, one['n'], r, deep, whole, (z['positions']-z['kept'])//10,
                   r-retained, rescued, retained, y, inside, outside, loss, counts[0],
                   common['ALIGNED'][d]['n_'+key], common['EXACT'][d]['n_'+key])

def comparisons():
    ref = read(0)
    yield ('source', 'setting', 'target', 'metric', 'left', 'right', 'eligible', 'better', 'same', 'worse',
           'changed', 'changed_pct', 'win_pct_given_change', 'mean_difference', 'ci_low', 'ci_high')
    for x in read(4):
        m, a, b, c = [int(x[k]) for k in ('defects', 'wins', 'ties', 'losses')]
        assert min(a, b, c) >= 0 and m == a + b + c and a + c
        if x['study'] == '206':
            k = x['left'] + '__' + x['right']
            source = ref['contrasts'][k]
            assert source['wtl'] == [a,b,c] and m == ref['coverage']['known']['n']
            assert abs(float(x['delta']) - source['delta']) < .0000051
        yield (x['study'], x['setting'], x['target'], x['metric'], x['left'], x['right'],
               m, a, b, c, a+c, format(100*(a+c)/m,'.3f'), format(100*a/(a+c),'.3f'),
               x['delta'], x['ci_low'], x['ci_high'])

def exact(n, denominator, p):
    """Two-sided binomial sign test with alpha=1/denominator, conditional on exactly n non-ties."""
    weights = [comb(n,i) for i in range(n+1)]
    total, tail = 2**n, 0
    assert sum(weights) == total and 0 < p < 1
    for k in range(n//2+1):
        if 2 * denominator * (tail + weights[k]) > total:
            break
        tail += weights[k]
    # k is the first point outside the lower rejection region.
    assert k <= n//2 and 2 * tail * denominator <= total < 2 * (tail + weights[k]) * denominator
    num, den = p.numerator, p.denominator
    mass = sum(weights[i] * num**i * (den-num)**(n-i) for i in range(n+1) if i < k or i > n-k)
    return n-k+1, Fraction(2*tail,total), Fraction(mass,den**n)

def design():
    yield ('changed_defects','nominal_alpha','win_probability','upper_critical_wins','null_size','power')
    for n in (21, 55, 87, 100, 150, 250, 400):
        for d in (20,80):
            for win in (60,65,70):
                cutoff, size, power = exact(n,d,Fraction(win,100))
                assert 0 < size <= Fraction(1,d) and size < power < 1
                yield (n,1/d,win/100,cutoff,format(float(size),'.9f'),format(float(power),'.9f'))

if __name__ == '__main__':
    options = dict(coverage=coverage, comparisons=comparisons, design=design)
    if len(sys.argv) != 2 or sys.argv[1] not in options:
        raise SystemExit('Select coverage, comparisons or design')
    csv.writer(sys.stdout,lineterminator='\n').writerows(list(options[sys.argv[1]]()))
