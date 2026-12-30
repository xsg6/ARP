"""Recompute historical E27/B3 costs only. Python 3.10+, standard library.

Use on the evaluation side. No source patches, Java tools or new experiments.
Each cap counts post-syntax steps separately within each (generator, defect).
"""
import argparse
import csv
import sys
from pathlib import Path

from build_cohort import DEFAULT, build, read_source, require


def summarize(rows, depth):
    selected = [r for r in rows if depth is None or r['step'] <= depth]
    failed = [r for r in selected if r['status'] == 'compile_failed']
    # A prior index of 0 is valid. Only the empty string denotes no earlier failure.
    first = [r for r in failed if r['prior_failure_id'] == '']
    repeated = [r for r in failed if r['prior_failure_id'] != '' and not r['representative']]
    targets = [r for r in failed if r['target']]
    require(len(first) + len(repeated) + len(targets) == len(failed), 'failure partition')
    require(len(first) == len({(r['g'], r['b']) for r in failed}), 'first failure per pool')
    first_ns = sum(r['compile_ns'] for r in first)
    target_ns = sum(r['compile_ns'] for r in targets)
    return dict(depth=depth or 'all', candidates=len(selected), failures=len(failed),
                first_failures=len(first), first_compile_s=f'{first_ns / 1e9:.4f}',
                later_repeat_failures=len(repeated), later_new_failures=len(targets),
                later_new_compile_s=f'{target_ns / 1e9:.4f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT, help='dev-screen directory')
    args = parser.parse_args()
    rows = build(read_source(args.source))['eligibility.csv']
    table = [summarize(rows, k) for k in (1, 5, 10, None)]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(table[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(table)


if __name__ == '__main__':
    main()
