"""Recompute study totals and paired intervals from the de-identified CSVs. Requires NumPy."""
from collections import Counter, defaultdict
from pathlib import Path
import csv, hashlib, json, math, re
import numpy as np

D = Path(__file__).resolve().parent
def load(name):
    return json.loads((D / name).read_bytes())
def near(x,y):
    assert math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-8), (x,y)
assert __debug__
a = load('audit.json')
assert a['hashes']['frozen.json'] == '5c55021f3096951ad366330859235d14f79f29c205779207d3479603e1566c25'
for filename, digest in a['output_sha256'].items():
    assert hashlib.sha256((D / filename).read_bytes()).hexdigest() == digest
s, labels = load('summary.json'), load('labels.json')
assert len(labels)==197 and Counter(''.join(labels.values())) == {'N':4312,'U':123,'K':58}
repairable = set(b for b,mask in labels.items() if 'K' in mask)
assert len(repairable) == s['known_repairable_denominator'] == 23 and s['known_correct_denominator'] == 58
with (D/'known.csv').open(newline='') as fp:
    records = list(csv.DictReader(fp))
assert len(records)==len({t['id'] for t in records})==58
assert all(re.fullmatch('[a-f0-9]{64}',t['id']) for t in records)
assert {(t['defect'],int(t['index'])) for t in records} == {
    (b,j) for b,mask in labels.items() for j,c in enumerate(mask) if c=='K'}
assert Counter(t['label_basis'] for t in records) == {
    'independent_review':35, 'same_reference_text_after_common_indent_and_green_tests':23}
assert s['finished'] == s['expected'] == a['runner_records'] == a['jobs_complete'] == 1970
assert s['statuses'] == {'completed':1970} and s['exploratory']
methods = a['methods']
assert len(set(methods)) == 5 and set(s['methods']) == set(methods)
names = {v:k for k,v in a['status_codes'].items()}
ids, times, selected, passed, counters = set(), {}, {}, {}, defaultdict(Counter)
exc, retries = [], []
for i,m in enumerate(methods):
    w = s['methods'][m]
    with (D / f'jobs-{i}.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == w['jobs'] == w['completed'] == 394
    counts = Counter()
    k = a['coverage']['policy_k'][m]
    assert k == [22,20,18,19,20][i]
    for row in rows:
        n,b,r = int(row['order']),row['defect'],int(row['rep'])
        assert n not in ids and r == n//985 and b in labels
        ids.add(n)
        item = (m,b,r)
        assert item not in times
        times[item] = float(row['total_s'])
        assert 0 <= float(row['feature_s']) <= float(row['worker_s']) <= times[item]
        if int(row['retries']):
            assert row['retries']=='1'
            retries.append((f'{b}-{m}-k{k}-r{r}', times[item]))
        picks = re.findall(r'(\d+)([A-Z])',row['picks'])
        assert ''.join(x+y for x,y in picks) == row['picks']
        selected[item] = [int(j) for j,c in picks]
        assert len(selected[item]) == len(set(selected[item])) == min(len(labels[b]),k)
        passed[item] = []
        for rank,(j,code) in enumerate(picks,1):
            pos = int(j)
            lab = labels[b][pos]
            counts[names[code]] += 1
            if code=='P':
                passed[item].append(pos)
            if code in 'TEHB':
                exc.append([n,rank,pos,code,lab])
                counters[code][lab] += 1
    assert dict(counts) == w['candidate_statuses']
    assert sum(int(t['retries']) for t in rows) == w['retry_count']
    near(sum(float(t['total_s']) for t in rows), w['seconds_including_retries'])
    for r in [0,1]:
        t = w['repetitions'][r]
        assert t['completed_defects'] == 197 and t['observed_known_correct_denominator'] == 58
        known = {(b,j) for b in labels for j in selected[m,b,r] if labels[b][j]=='K'}
        verified = {(b,j) for b in labels for j in passed[m,b,r] if labels[b][j]=='K'}
        unknown = {(b,j) for b in labels for j in passed[m,b,r] if labels[b][j]=='U'}
        assert known == verified
        assert len(known)==t['selected_known_correct']==t['fresh_known_correct_passed']
        assert len({b for b,_ in known})==t['retained_defects']
        assert len(unknown)==t['fresh_unknown_passed']
        near(len(known)/58,t['full_cohort_retention'])
    assert all(selected[m,b,0]==selected[m,b,1] for b in labels)
    print(m, 'known/defects',len(known),t['retained_defects'],'hours per round',round(w['seconds_including_retries']/7200,4))
assert ids == set(range(1970)) and sorted(exc) == load('exceptions.json')
assert counters == a['exception_counts'] and len(retries) == len(a['retries']) == 1
assert retries == [(z['key'],z['total_seconds']) for z in a['retries']]
near(sum(times.values()),a['elapsed_seconds'])
assert len(s['paired']) == 8
assert {(t['method'],t['stratum']) for t in s['paired']} == {
    (m,g) for m in methods[1:] for g in ['all_target','known_repairable']}
for pair in s['paired']:
    bugs = sorted(repairable if pair['stratum']=='known_repairable' else labels)
    assert pair['complete'] and len(bugs)==pair['expected_defects']==pair['paired_defects']
    assert bugs == [v['defect'] for v in pair['pairs']]
    means = lambda method: np.array([(times[method,b,0]+times[method,b,1])/2 for b in bugs])
    base, new = means('generation'), means(pair['method'])
    diff = new-base
    for idx,v in enumerate(pair['pairs']):
        for key,arr in [('generation',base),('method',new),('difference',diff)]:
            near(v[key],arr[idx])
    near(diff.mean(),pair['mean_difference'])
    near(1-new.sum()/base.sum(),pair['seconds_reduction'])
    dist = np.random.default_rng(20261209).choice(diff,(3000,len(bugs))).mean(axis=1)
    for x,y in zip(np.quantile(dist,[.025,.975]),pair['descriptive95']):
        near(x,y)
print('Verified 1970 jobs, 8 paired intervals,',len(exc),'exception observations and all aggregate counts.')
