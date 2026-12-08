"""Post-run description of sampled resources and paired timing, without causal claims."""
from pathlib import Path
import csv, datetime, io, json, statistics

ROOT = Path('/home/keyan/TYY/thesis-experiments/live-failure-20261208')

def read(path):
    return json.loads(path.read_text())

def dist(values):
    return dict(n=len(values), minimum=min(values), median=statistics.median(values),
                mean=statistics.mean(values), maximum=max(values)) if values else None

report = read(ROOT/'analysis/report.json')
assert report['complete']
samples = [json.loads(line) for line in (ROOT/'resource-samples.jsonl').read_text().splitlines()]
gpus = []
for sample in samples:
    for row in csv.reader(io.StringIO(sample['gpu_csv'])):
        if not row or int(row[0]) != 1:
            continue
        gpus.append(dict(utc=sample['utc'], uuid=row[1].strip(), used_mib=float(row[2]),
                         free_mib=float(row[3]), utilization_percent=float(row[4]),
                         memory_utilization_percent=float(row[5]), power_watts=float(row[6]),
                         temperature_celsius=float(row[7])))
rows = read(ROOT/'analysis/paired-outcomes.json')
lookup = {(r['defect'], r['budget'], r['arm']): r for r in rows}
protocol = read(ROOT/'protocol.json')
pairs = []
for budget in protocol['budgets']:
    for left, right in [('fusion5_format', 'fusion5_mean'),
                        ('fusion5_format_feedback', 'fusion5_format'),
                        ('fusion5_format_typed', 'fusion5_format_feedback')]:
        same, changed, diagnostics = [], [], []
        for bug in protocol['defects']:
            a, b = [lookup[bug, budget, arm] for arm in (left, right)]
            if not a['returned_id'] or a['returned_id'] != b['returned_id']:
                continue
            orders = []
            for r in (a, b):
                events = [json.loads(line) for line in (ROOT/'events'/(r['key']+'.jsonl')).read_text().splitlines()]
                orders.append([e['id'] for e in events if e.get('event') == 'selection'])
            delta = a['decision_seconds'] - b['decision_seconds']
            (same if orders[0] == orders[1] else changed).append(delta)
            diagnostics.append(dict(defect=bug, same_order=orders[0] == orders[1],
                                    decision_seconds_left_minus_right=delta,
                                    feature_seconds_left_minus_right=a['feature_seconds']-b['feature_seconds']))
        pairs.append(dict(budget=budget, left=left, right=right,
                          same_return_and_identical_observed_order=dist(same),
                          same_return_and_changed_observed_order=dist(changed),
                          details=diagnostics))
result = dict(
    analysis_role='Post-run descriptive audit only; not used to tune or select the frozen policies.',
    samples=len(samples), first_utc=samples[0]['utc'], last_utc=samples[-1]['utc'],
    physical_gpu=1, gpu_uuid=sorted({r['uuid'] for r in gpus}),
    gpu_sample_statistics={k: dist([r[k] for r in gpus]) for k in
                           ('used_mib','free_mib','utilization_percent','memory_utilization_percent','power_watts','temperature_celsius')},
    host_load_average_1m=dist([r['load_average'][0] for r in samples]),
    feature_request_time=dist([r['feature_seconds'] for r in rows]),
    gpu_resident_after_main=False if (ROOT/'gpu-service-stop.json').exists() else None,
    paired_same_return_timing=pairs,
    limitations=[
        'GPU readings are approximately 15-second point samples; observed memory peaks can miss instantaneous peaks.',
        'nvidia-smi device memory and host load include any other users; these are not process-attributed resource costs.',
        'GPU utilization can be zero while CPU compilation/tests run. Resident model memory is not evidence of continuous GPU computation.',
        'Each arm/budget has one live repetition per development defect. Timing deltas do not establish causal speedup or repeatability.',
        'Same returned candidate and order do not imply identical work timing: feature-service, CPU, filesystem, and Java execution vary.',
        'Admission queue and cleanup are reported separately in report.json; no fully cold-start or generation-inclusive claim.'])
(ROOT/'analysis/resource-timing-audit.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k != 'paired_same_return_timing'}))
