"""Post-run explanation of output-format failures; no proposal is repaired or rescored."""
from pathlib import Path
from collections import Counter,defaultdict
import json,re,sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
from pilot_common import *
assert read(ROOT/'complete.json')['draws']==read(ROOT/'protocol.json')['maximum_draws']
items={r['id']:r for r in read(ROOT/'inputs.json')}
rows=[read(p) for p in sorted((ROOT/'draws').glob('*.json'))]
details=[];summaries=[]
for row in rows:
    item=items[row['defect']]
    detail=dict(key=row['key'],defect=row['defect'],arm=row['arm'],regions=len(item['regions']),
        parse_status=row['parse_status'],truncated=not row['stopped_on_eos'],generated_tokens=row['generated_tokens'])
    if row['parse_status']=='invalid_region_map':
        match=re.fullmatch(r'\s*```(?:java|json)?[^\S\n]*\n(.*?)\n?```\s*',row['raw'],re.S)
        value=json.loads(match[1] if match else row['raw'])
        expected={r['id'] for r in item['regions']}
        detail['output_type']=type(value).__name__
        if isinstance(value,dict):
            detail.update(missing_keys=sorted(expected-set(value)),extra_keys=sorted(set(value)-expected),
                non_string_keys=sorted(k for k,v in value.items() if not isinstance(v,str)))
    if row['parse_status']!='parsed':details.append(detail)
for arm in ARMS:
    selected=[r for r in details if r['arm']==arm]
    maps=[r for r in selected if r['parse_status']=='invalid_region_map']
    summaries.append(dict(arm=arm,invalid_or_unchanged=len(selected),parse_counts=dict(Counter(r['parse_status'] for r in selected)),
        invalid_map_missing_keys=sum(bool(r.get('missing_keys')) for r in maps),
        invalid_map_extra_keys=sum(bool(r.get('extra_keys')) for r in maps),
        invalid_map_non_string_values=sum(bool(r.get('non_string_keys')) for r in maps),
        invalid_map_non_object=sum(r['output_type']!='dict' for r in maps),
        invalid_or_unchanged_truncated=sum(r['truncated'] for r in selected),
        invalid_or_unchanged_by_defect=dict(Counter(r['defect'] for r in selected))))
result=dict(scope='Post-hoc diagnostic inventory only; no filtering, correction, policy selection or rerun of proposals.',
    summary=summaries,failures=details,
    caveats=['Missing/extra/non-string categories can overlap within one JSON output.',
        'A format-valid candidate can still be uncompilable or semantically incorrect.',
        'This analysis does not establish that a future constrained-output or longer-generation intervention will improve correct repairs.'])
save(ROOT/'analysis/output-format-diagnostics.json',result)
print(json.dumps(summaries))
