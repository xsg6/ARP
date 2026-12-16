"""Export only the completed cold-start experiment. No training, validation or new timing."""
import csv, hashlib, io, json, math, re
from collections import Counter, defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent.parent
def read(p):
    return json.loads((R / p).read_bytes())
def sha(p):
    with (R / p).open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()
def lines(p):
    with (R / p).open(encoding='utf-8') as fp:
        for line in fp:
            if line.strip():
                yield json.loads(line)
def compact(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()
def save(name, data):
    target = D / name
    if target.exists():
        assert target.read_bytes() == data, name
    else:
        with target.open('xb') as fp:
            fp.write(data)

assert __debug__
status = read('status.json')
summary = read('summary.json')
assert status['phase'] == 'completed' and status['jobs'] == 1970
assert summary['finished'] == summary['expected'] == 1970 and summary['statuses'] == {'completed':1970}
assert summary['utc'] >= status['utc'] and not (R / 'failure.json').exists()
assert read('implementation-check.json')['passed'] and read('live-canary/summary.json')['passed']
frozen = read('frozen.json')['files']
spools = read('candidate-fingerprints.json')
assert len(spools) == 4493
for i, (path, digest) in enumerate(list(frozen.items()) + list(spools.items())):
    assert sha(path) == digest, ('fingerprint mismatch', i)
spec = read('protocol.json')
methods = spec['methods']
coverage = read('coverage-audit.json')
policy = read('policies.json')
limits = {m: policy[m]['k'] for m in methods}
assert limits == coverage['policy_k'] and len(methods) == 5
cohort = set(spec['live']['cohort'])
assert len(cohort) == 197
assert all(re.fullmatch(r'[A-Za-z0-9]+-\d+', b) for b in cohort)
plan = read('live/job-plan.json')['jobs']
assert len(plan) == 1970 and len({j['key'] for j in plan}) == 1970
assert {j['key'] for j in plan} == {p.stem for p in (R / 'live/jobs').glob('*.json')}
assert {(j['repetition'], j['defect'], j['method']) for j in plan} == {
    (r, b, m) for r in [0,1] for b in cohort for m in methods}
runner = list(lines('runner.log'))
assert len(runner) == len(plan)
labels, pools, scores = {}, defaultdict(list), {}
for row in lines('manifest.jsonl'):
    if row['defect'] in cohort:
        ident = row['id']
        assert ident not in labels
        labels[ident] = {1:'K', 0:'N', None:'U'}[row['correct']]
        pools[row['defect']].append(ident)
        scores[ident] = row['gen_score']
for bug in pools:
    pools[bug].sort()
assert len(labels) == 4493 and Counter(labels.values()) == {'K':58, 'U':123, 'N':4312}
assert set(pools) == cohort and sum(any(labels[i]=='K' for i in ids) for ids in pools.values()) == 23
online = set()
for row in lines('live/online-input.jsonl'):
    assert not set(row).intersection(['correct','status','label_basis','passed'])
    assert row['id'] in pools[row['defect']] and row['id'] not in online
    assert scores[row['id']] == row['gen_score']
    online.add(row['id'])
assert online == set(labels)
masks = {b: ''.join(labels[i] for i in ids) for b,ids in pools.items()}
codes = {'compile_failed':'C','tests_failed':'F','passed':'P','source_span_mismatch':'E',
         'test_timeout':'T','checkout_timeout':'H','compile_timeout':'B'}
markers = defaultdict(Counter)
exceptions, unique_timeout, unique_encode, retries = [], set(), set(), []
buffers, writers = {}, {}
for i,m in enumerate(methods):
    buffers[m] = io.StringIO(newline='')
    writers[m] = csv.writer(buffers[m],lineterminator='\n')
    writers[m].writerow(['order','defect','rep','total_s','feature_s','worker_s','retries','picks'])
totals = Counter()
peak = defaultdict(float)
maxima = defaultdict(float)
source_checks = Counter()
for number,(item, log) in enumerate(zip(plan,runner)):
    key, m, b, rep = item['key'], item['method'], item['defect'], item['repetition']
    assert item['k'] == limits[m] and item['goals'] == [.95] and item['candidate_timeout'] == 180
    j = read('live/jobs/'+key+'.json')
    assert all(j['job'][k] == v for k,v in item.items())
    assert j['returncode'] == 0 and j['status'] == log['status'] == 'completed' and key == log['job']
    attempts = j['supervised_attempts']
    assert 1 <= len(attempts) == log['attempts'] == j['retry_count'] + 1 <= 3
    assert sum(q['seconds'] for q in attempts) == j['total_elapsed_seconds'] == log['seconds']
    assert 0 <= j['feature_seconds'] <= j['worker_seconds'] <= j['total_elapsed_seconds']
    for idx, att in enumerate(attempts, 1):
        folder = R / 'live/logs' / (key+'-attempt'+str(idx))
        supervised = read(folder/'supervised.json')
        assert att['number'] == idx and att['seconds'] == supervised['parent_elapsed_seconds']
        assert supervised['returncode'] == att['returncode'] and supervised['status'] == att['status']
        assert supervised['job']['key'] == key
        if idx < len(attempts):
            tail = (folder/'worker.log').read_text(errors='replace')[-16000:].lower()
            retries.append(dict(key=key, attempt=idx, status=att['status'], returncode=att['returncode'],
                                seconds=att['seconds'], cuda_oom='cuda out of memory' in tail,
                                reserve_gib=read(folder/'resource.json')['reserve_gb'],
                                next_reserve_gib=read(R/'live/logs'/(key+'-attempt'+str(idx+1))/'resource.json')['reserve_gb'],
                                total_seconds=j['total_elapsed_seconds']))
    assert all(j[k] == v for k,v in supervised.items())
    fresh = read(folder/'fresh-ranking.json')
    ids, values = fresh['ids'], fresh['scores']
    assert ids == pools[b] and len(ids) == len(values) and fresh['feature_seconds'] == j['feature_seconds']
    assert fresh['parity'] == j['score_parity']
    if fresh['parity'] is not None:
        parity = fresh['parity']
        assert parity['compared'] == sum(v is not None for v in values)
        if parity['max_absolute_score_error'] is not None:
            peak[m] = max(peak[m],parity['max_absolute_score_error'])
            assert peak[m] <= .02
        source_checks[m] += parity['compared']
    if m == 'generation':
        assert values == [scores[i] for i in ids]
    order = sorted(range(len(ids)),key=lambda k: (values[k] is None,
                   -scores[ids[k]] if values[k] is None else -values[k], ids[k]))[:limits[m]]
    assert [ids[k] for k in order] == fresh['selected'] == j['selected_ids'] == [a['id'] for a in j['attempts']]
    picks = []
    for rank,(pos,attempt) in enumerate(zip(order, j['attempts']),1):
        code, ident = codes[attempt['status']], ids[pos]
        label = labels[ident]
        picks.append(str(pos)+code)
        if code in 'TEHB':
            assert read(folder/('attempt-'+str(rank-1)+'.json')) == attempt
            if code == 'E':
                err = read(folder/str(rank-1)/'apply-error.json')['error']
                assert 'UnicodeEncodeError' in err and 'latin-1' in err
                unique_encode.add(ident)
            else:
                unique_timeout.add(ident)
            markers[code][label] += 1
            exceptions.append([number,rank,pos,code,label])
    writers[m].writerow([number,b,rep,j['total_elapsed_seconds'],j['feature_seconds'],
                         j['worker_seconds'],j['retry_count'],''.join(picks)])
    totals[m] += j['total_elapsed_seconds']
    maxima[m] = max(maxima[m], j['total_elapsed_seconds'])
for m in methods:
    assert math.isclose(totals[m],summary['methods'][m]['seconds_including_retries'],rel_tol=1e-10)
assert sum(totals.values()) < 240*3600
files = {'summary.json':(R/'summary.json').read_bytes(),'labels.json':compact(masks),
         'exceptions.json':compact(exceptions)}
for i,m in enumerate(methods):
    files['jobs-'+str(i)+'.csv'] = buffers[m].getvalue().encode()
audit = dict(registered_commit=read('github-preregistration.json')['commit'],finished=status['utc'],
             summary_utc=summary['utc'], phase=status['phase'], exploratory=summary['exploratory'],
             hashes={k:sha(k) for k in ['runner.log','frozen.json','protocol.json','policies.json',
             'live/job-plan.json','candidate-fingerprints.json','live/online-input.jsonl','manifest.jsonl',
             'implementation-check.json','live-canary/summary.json','status.json']},
             methods=methods, seeds=spec['seeds'], coverage=coverage, frozen_verified=len(frozen),
             spool_verified=len(spools), runner_records=len(runner), stages_verified=len(plan),
             check_passed=True, canaries=[[x['id'],x['status']] for x in read('live-canary/summary.json')['records']],
             jobs_complete=len(plan), candidate_timeout_s=180, job_timeout_s=7200, total_limit_h=240,
             bootstrap_seed=20261209, bootstrap_resamples=3000, elapsed_seconds=sum(totals.values()),
             longest_job_s=maxima, retries=retries, exception_counts=markers, status_codes=codes,
             timeout_candidates=len(unique_timeout), encoding_candidates=len(unique_encode),
             parity_compared=source_checks, parity_max_abs=peak,
             output_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
files['audit.json'] = compact(audit)
for name, data in files.items():
    assert not re.search(rb'/(?:home|root|Users)/|-----BEGIN|(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|(?:passwor[d]|uui[d])',data,re.I)
    save(name, data)
print('OK', len(plan), 'jobs,', len(exceptions), 'exceptions,', len(retries), 'retries')
