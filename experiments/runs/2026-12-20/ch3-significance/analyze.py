"""Recompute chapter 3 paired tests. Python >=3.9, standard library only."""
import argparse
import csv
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/'plan.json').read_bytes())


def require(cond, detail):
    if not cond:
        raise ValueError(detail)


def close(a, b):
    require(abs(float(a)-float(b)) < 1e-11, (a, b))


def exact(diff):
    """Count both inclusive tails using integer arithmetic and two half-sums."""
    vals = [F(x) for x in diff if x]
    den = math.lcm(*(x.denominator for x in vals))
    signed = [int(x * den) for x in vals]
    limit = abs(sum(signed))
    size = 1 << len(vals)
    if limit == 0:
        return F(1)
    def sums(seq):
        out = [0]
        for v in seq:
            out = [s+t for s in out for t in (-v, v)]
        return out
    mid = len(signed)//2
    right = sorted(sums(signed[mid:]))
    count = sum(bisect_right(right, -limit-x) + len(right) - bisect_left(right, limit-x)
                for x in sums(signed[:mid]))
    return F(count, size)


def mcnemar(w, l):
    return min(F(1), F(2*sum(math.comb(w+l,i) for i in range(min(w,l)+1)), 2**(w+l)))


def holm(rows, raw='p', key='holm'):
    prev = F(0)
    for i, row in enumerate(sorted(rows, key=lambda s:s[raw])):
        prev = min(F(1), max(prev, (len(rows)-i)*row[raw]))
        row[key] = prev


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def show(x):
    if isinstance(x, (F,float)):
        return format(float(x), '.12g')
    return x


def write(path, rows):
    with path.open('w', encoding='utf8', newline='') as f:
        names = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(f, fieldnames=names, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:show(v) for k,v in row.items()})


def process(data, pairs, phase, model, intervals, checks, counts, output):
    """data[(arm,defect)] = (number of candidates, all positive ranks)."""
    cohort = 'original' if phase == 'historical' else 'holdout'
    methods = sorted(set(a for pair in pairs for a in pair))
    ids = sorted({d for a,d in data})
    first, sizes = {}, {}
    for d in ids:
        require(len({(data[a,d][0],len(data[a,d][1])) for a in methods}) == 1, d)
        sizes[d] = data[methods[0],d][0]
        for a in methods:
            n, ranks = data[a,d]
            require(ranks == sorted(set(ranks)) and all(0<r<=n for r in ranks), (a,d))
            if ranks:
                first[a,d] = ranks[0]
    eligible = [d for d in ids if (methods[0],d) in first]
    n = len(eligible)
    require((len(ids),sum(sizes.values()),n) == counts, (phase,model,counts))
    meta = dict(cohort=cohort, labels=phase, generator=model, assigned=len(ids),
                candidates=sum(sizes.values()), eligible=n)
    for d in eligible:
        output['ranks'].append(dict(**meta, defect=d, pool=sizes[d],
                                     **{a:first[a,d] for a in methods}))
    for a in methods:
        for k in [1,5]:
            require(sum(first[a,d]<=k for d in eligible)==checks[a]['top'+str(k)], (a,k))
        close(sum(F(1,first[a,d]) for d in eligible)/n,checks[a]['mrr'])
    for a,b in pairs:
        x = [F(1,first[a,d]) for d in eligible]
        y = [F(1,first[b,d]) for d in eligible]
        diff = [u-v for u,v in zip(x,y)]
        wins, losses = sum(t>0 for t in diff), sum(t<0 for t in diff)
        blocks = defaultdict(F)
        for d,t in zip(eligible,diff):
            blocks[d.rsplit('-',1)[0]] += t
        base = dict(**meta, left=a, right=b)
        delta = sum(diff)/n
        ref = intervals[a,b]
        close(delta,ref['delta'])
        require((n,wins,losses)==(ref['n'],ref['win'],ref['loss']), (a,b,model))
        lo,hi = ref['ci95']
        p = exact(diff)
        is_main = phase=='validated' and b==PLAN['primary']
        output['mrr'].append(dict(**base,primary=int(is_main),left_mrr=sum(x)/n,
            right_mrr=sum(y)/n,delta=delta,lower95=lo,upper95=hi,
            win=wins,tie=n-wins-losses,loss=losses,nonzero=wins+losses,
            permutations=2**(wins+losses),p=p,projects=len(blocks),
            nonzero_projects=sum(v!=0 for v in blocks.values()),project_p=exact(blocks.values())))
        for k in (1,5):
            A = [first[a,d]<=k for d in eligible]
            B = [first[b,d]<=k for d in eligible]
            w = sum(u and not v for u,v in zip(A,B))
            l = sum(v and not u for u,v in zip(A,B))
            require(mcnemar(w,l)==exact([u-v for u,v in zip(A,B)]), (a,b,k))
            output['topk'].append(dict(**base,k=k,left_hits=sum(A),right_hits=sum(B),
                delta_rate=F(w-l,n),delta_over_assigned=F(w-l,len(ids)),
                left_only=w,right_only=l,both=sum(A)-w,neither=n-sum(A)-l,p=mcnemar(w,l)))


def load_new(archive, out):
    plan = PLAN
    with ZipFile(archive) as z:
        ids = json.loads(z.read('config/partitions.json'))
        hold = {d for d,t in ids.items() if t=='independent'}
        pairs = [(plan['test_arm'],a) for a in plan['controls']]
        for phase in plan['phases']:
            for i,model in enumerate(plan['models']):
                prefix = 'independent/'+model+'/'+phase+'/'
                metrics = json.loads(z.read(prefix+'metrics.json'))
                raw = z.read(prefix+'by-defect.jsonl').splitlines()
                data = {}
                for row in map(json.loads,raw):
                    key = row['arm'],row['defect']
                    require(key not in data and key[1] in hold,key)
                    ranks = row['correct_ranks']
                    data[key] = row['n'],ranks
                    if ranks:
                        close(row['rr'],1/ranks[0])
                    else:
                        require(row['rr'] is None,key)
                ci = {(a,b):metrics['comparisons'][a+'-vs-'+b]['rr'] for a,b in pairs}
                n = ([15,7] if phase=='validated' else [22,10])[i]
                process(data,pairs,phase,('Qwen','DeepSeek')[i],ci,metrics['metrics'],
                        (323,[7014,5158][i],n),out)


def load_original(old, out):
    pairs = [(a,b) for a in PLAN['old_arms'] for b in PLAN['controls']+PLAN['old_extra']]
    data = {}
    for row in read_csv(old/'defects.csv'):
        key = row['method'],row['defect']
        require(key not in data,key)
        data[key] = int(row['n']),list(map(int,row['ranks'].split()))
    checks = {r['method']:dict(mrr=float(r['MRR']),top1=int(r['Top1']),top5=int(r['Top5']))
              for r in read_csv(old/'ranking.csv')}
    ci = {tuple(r['comparison'].split('__minus__')):dict(n=int(r['n']),win=int(r['wins']),
          loss=int(r['losses']),delta=float(r['delta_mrr']),
          ci95=[float(r['lower95']),float(r['upper95'])]) for r in read_csv(old/'paired.csv')}
    process(data,pairs,'historical','Qwen',ci,checks,(197,4493,23),out)


def main():
    root = HERE.parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', type=Path, default=root/'2026-12-14/expanded-validation/publication/replay-20261216/replay.zip')
    parser.add_argument('--old', type=Path, default=root/'2026-12-13/external-baselines/results')
    parser.add_argument('--out', type=Path, default=HERE)
    args = parser.parse_args()
    for name,valid in PLAN['sources'].items():
        path = args.archive if name == 'replay.zip' else args.old/name
        require(sha(path)==valid, 'Input hash mismatch for '+name)
    out = dict(mrr=[],topk=[],ranks=[])
    load_new(args.archive,out)
    load_original(args.old,out)
    main_rows = [r for r in out['mrr'] if r['primary']]
    require(len(main_rows)==2, 'primary family')
    holm(main_rows,key='holm_primary')
    for cohort,num in [('holdout',20),('original',22)]:
        rows = [r for r in out['mrr'] if r['cohort']==cohort]
        hits = [r for r in out['topk'] if r['cohort']==cohort]
        require((len(rows),len(hits))==(num,2*num),cohort)
        holm(rows)
        holm(rows,'project_p','project_holm')
        holm(hits)
        print(cohort,'MRR',num,'Holm rejections',sum(r['holm']<=PLAN['alpha'] for r in rows),
              'Top-k',2*num,'Holm rejections',sum(r['holm']<=PLAN['alpha'] for r in hits))
    args.out.mkdir(parents=True,exist_ok=True)
    for name,rows in out.items():
        write(args.out/(name+'.csv'),rows)
        print(name,len(rows),sha(args.out/(name+'.csv')))


if __name__ == '__main__':
    main()
