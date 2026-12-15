"""All discordant hits and all changed common-hit prefixes. No filtering by direction."""
from zipfile import ZipFile
import json
from verify import R, RAW, FROZEN, SIZES, TIME, digest, read_rows

def extract():
    assert digest(RAW)==FROZEN
    cases = []
    with ZipFile(RAW) as logs, ZipFile(R/'inputs.zip') as inp:
        data = {(x['tag'], x['bug']):x['audit'] for x in read_rows(inp,'inputs.jsonl')}
        assert digest(R/'inputs.zip') == json.loads((R/'audit.json').read_text())['inputs_sha256']
        for tag in SIZES:
            rows = {(x['bug'],x['budget'],x['arm']):x for x in read_rows(logs,tag+'.trace.jsonl')
                    if x['arm'] in ('O3','CLOCK')}
            for t in TIME:
                for b in sorted({key[0] for key in rows}):
                    a,c = (rows[b,t,arm] for arm in ('O3','CLOCK'))
                    if not (a['hit'] or c['hit']):
                        continue
                    if a['hit'] == c['hit'] and a['trace'][:a['first_attempt']] == c['trace'][:c['first_attempt']]:
                        continue
                    audit = data[tag,b]
                    def summary(r):
                        first = r['first_attempt']
                        k = r['interrupted']
                        first_id = r['trace'][first-1] if first else None
                        return dict(hit=r['hit'], first_rank=first, first_id=first_id,
                                    capped=r['capped'], completed=r['completed'], cut_id=k,
                                    cut_is_known_correct=bool(k and audit[k][1:]==['passed',1]))
                    divergent = next((j for j,(u,v) in enumerate(zip(a['trace'],c['trace']),1) if u!=v),None)
                    cases.append(dict(tag=tag,bug=b,budget=t,hit_delta=a['hit']-c['hit'],
                                      first_difference_completed=divergent,O3=summary(a),CLOCK=summary(c)))
    return cases

if __name__ == '__main__':
    print(json.dumps(extract(), indent=2, sort_keys=True))
