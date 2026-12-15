"""Regenerate decision inputs only. Never replace the original setup or decision times."""
import sys, json, argparse, math, re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
R = Path(__file__).resolve().parent
sys.path.insert(0, str(R.parent))
import devloop as d

def generate(smoke):
    models, trained, parts = d.training()
    for tag in d.TAGS:
        groups, bugs, _, overlap = d.inputs(tag, trained, parts)
        assert not overlap
        if smoke:
            size = lambda b: len(groups.get(b, []))
            pos = [b for b in bugs if any(r['correct'] == 1 and r['status'] == 'passed'
                                        for r in groups.get(b, []))]
            bugs = sorted(set([min(bugs, key=size), max(bugs, key=size)] + pos[:1]))
        for n, b in enumerate(bugs):
            if n % 50 == 0:
                print(tag, n, '/', len(bugs), flush=True)
            assert re.fullmatch(r'[\w.-]+', b)
            rows = groups.get(b, [])
            public = [d.c.public_input(r) for r in rows]
            cache = d.cached(public)
            plans = {a:d.prepare(a, public, models, cache) for a in ('O3','O4','MEAN')}
            assert plans['O4']['calls'] == plans['MEAN']['calls']
            items, audit = {}, {}
            for r in rows:
                i = r['id']
                assert re.fullmatch('[a-f0-9]{64}', i) and re.fullmatch('[a-z_]+', r['status'])
                base, mix, avg = [p['items'][i] for p in plans.values()]
                assert base[1:] == mix[1:] == avg[1:]
                assert r['correct'] in (None, 0, 1)
                items[i] = [base[0], mix[0], avg[0], base[1], base[2]]
                audit[i] = [float(r['seconds']), r['status'], r['correct']]
            yield dict(tag=tag, bug=b, queried=plans['O4']['calls'], items=items, audit=audit)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', action='store_true')
    smoke = ap.parse_args().smoke
    dest = R / ('smoke.zip' if smoke else 'inputs.zip')
    if dest.exists():
        raise FileExistsError(dest.name)
    data = ''.join(json.dumps(x, separators=(',', ':'), allow_nan=False)+'\n' for x in generate(smoke))
    with ZipFile(dest, 'x') as z:
        z.writestr(ZipInfo('inputs.jsonl'), data, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(dest.name, dest.stat().st_size, 'bytes')
