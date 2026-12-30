"""Rebuild E27/B3 evaluation cohorts from anonymized Git files. Python >= 3.10."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent.parent.parent / 'experiments/runs/2026-12-15/dev-screen'
MODELS = ('qwen', 'deepseek')
PROJECTS = ('Codec', 'Gson', 'Csv', 'JacksonCore')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_source(source):
    with (HERE / 'source_blobs.csv').open(encoding='utf-8-sig', newline='') as f:
        manifest = list(csv.DictReader(f))
    data = {}
    for item in manifest:
        path = item['relative_path']
        buf = (source / path).read_bytes()
        # Compare with Git's blob of the repository bytes, even on CRLF checkouts.
        if len(buf) != int(item['bytes']):
            buf = buf.replace(b'\r\n', b'\n')
        blob = hashlib.sha1(b'blob %d\0' % len(buf) + buf).hexdigest()
        require(blob == item['git_blob_sha'] and len(buf) == int(item['bytes']),
                f'{path}: source differs from pinned Git blob')
        data[path] = json.loads(buf)
    require(len(data) == len(manifest) == 137, 'source manifest')
    return data


def build(data):
    lock = data['e27/sealed.json']
    summary = data['e27/summary.json']['rows']
    order, rows, totals = [], [], {}
    for plan in lock['plan']:
        g, b, job = plan['gen'], plan['bug'], plan['index']
        pool = (g, b)
        require(pool not in totals and g in MODELS and b.split('-')[0] in PROJECTS, pool)
        m = data[f'e5/{g}_plans.json'][b]
        z = summary[g][b]['B3']
        x = data[f'e27/jobs/{job:03d}_B3.json']
        require((x['bug'], x['gen'], x['run'], x['arm'], x['index'])
                == (b, g, lock['run'], 'B3', job), f'job {job}')
        ids = [v['i'] for v in x['rows']]
        require(m['order'] == plan['orders']['light'] == ids, f'order {pool}')
        windows = m['arms']['win']['groups']
        require(len(windows) == plan['n'] and sorted(ids) == list(range(plan['n'])), pool)
        passed = {v['i'] for v in x['rows'] if v['status'] == 'passed'}
        require(set(z['known']) <= passed == set(z['passed']), f'labels {pool}')
        totals[pool] = z['total']
        seen, first, step = set(), None, 0
        for rank, v in enumerate(x['rows'], 1):
            i, status = v['i'], v['status']
            key = dict(job=job, g=g, b=b, rank=rank, i=i)
            order.append(key)
            if status == 'syntax_failed':
                continue
            step += 1
            win = windows[i]
            new = win not in seen
            seen.add(win)
            risk = new and first is not None
            fail = status == 'compile_failed'
            c = v['stages']['compile']
            require(not c['timeout'] and c['returncode'] == int(fail)
                    and (not fail or c['diagnostic'] is True), f'compile evidence {key}')
            rows.append(dict(**key, win=win, status=status, known=int(i in z['known']),
                             ns=v['end_ns'] - v['start_ns'], compile_ns=c['ns'],
                             pool_total_s=z['total'], step=step, representative=int(new),
                             prior_failure_id='' if first is None else first,
                             at_risk=int(risk), target=int(risk and fail)))
            if fail and first is None:
                first = i
    require(len(order) == 2773 and len(totals) == 133 and len(rows) == 1387, 'scope')
    require(Counter(r['status'] for r in rows) == dict(compile_failed=871, probe_failed=385,
            tests_failed=27, passed=104) and sum(r['known'] for r in rows) == 19, 'outcomes')
    require(sum(r['representative'] for r in rows) == 1184, 'window count')
    targets = [r for r in rows if r['target']]
    controls = [r for r in rows if r['at_risk'] and not r['target']]
    require(Counter(r['g'] for r in targets) == dict(qwen=354, deepseek=325), 'targets')
    require(Counter(r['g'] for r in controls) == dict(qwen=134, deepseek=85), 'controls')
    require(Counter(r['status'] for r in controls) == dict(probe_failed=183, tests_failed=2,
            passed=34) and sum(r['known'] for r in controls) == 1, 'control outcomes')
    return {'targets679.csv': targets, 'controls219.csv': controls,
            'scope.csv': aggregate(rows, totals), 'eligibility.csv': rows,
            'order.csv': order}


def aggregate(rows, totals):
    stats = []
    for model in (*MODELS, 'both'):
        for project in ('ALL', *PROJECTS):
            def include(g, b):
                return ((model == 'both' or g == model)
                        and (project == 'ALL' or b.startswith(project + '-')))
            base = sum(v for pool, v in totals.items() if include(*pool))
            part = [r for r in rows if include(r['g'], r['b'])]
            risk = [r for r in part if r['at_risk']]
            tgt = [r for r in risk if r['target']]
            ns = sum(r['ns'] for r in tgt)
            comp = sum(r['compile_ns'] for r in tgt)
            stats.append(dict(model=model, project=project, total_s=round(base, 4),
                              after_syntax=len(part),
                              distinct_windows=sum(r['representative'] for r in part),
                              risk=len(risk), target=len(tgt), control=len(risk)-len(tgt),
                              pass_controls=sum(r['status'] == 'passed' for r in risk),
                              known_controls=sum(r['known'] for r in risk),
                              gross_target_s=round(ns/1e9, 4), compile_only_s=round(comp/1e9, 4),
                              max_gross_pct=round(ns/1e7/base, 4)))
    return stats


def as_csv(rows):
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=DEFAULT, help='dev-screen directory')
    p.add_argument('--out', type=Path, help='new local directory for evaluation and order files')
    args = p.parse_args()
    result = build(read_source(args.source))
    for name in ('targets679.csv', 'controls219.csv', 'scope.csv'):
        require((HERE / name).read_text(encoding='utf-8-sig') == as_csv(result[name]),
                f'snapshot mismatch: {name}')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, rows in result.items():
            (args.out / name).write_bytes(as_csv(rows).encode('utf-8'))
    print('OK: 137 Git blobs, 133 pools, 2773 ordered, 1387 post-syntax, '
          '898 eligible = 679 failed + 219 compiled. No candidate was executed.')


if __name__ == '__main__':
    main()
