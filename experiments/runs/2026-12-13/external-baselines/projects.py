"""Descriptive breakdown by project after observing full-pool scores. No refit."""
import argparse,csv,collections,statistics
from pathlib import Path

def summarize(path):
    data=collections.defaultdict(lambda:collections.defaultdict(list))
    with (path/'defects.csv').open(encoding='utf8',newline='') as f:
        for x in csv.DictReader(f):
            project=x['defect'].rsplit('-',1)[0]
            data[x['method']][project].append(x)
    with (path/'projects.csv').open('w',encoding='utf8',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['method','project','defects','known_repairable','MRR','top1','replay180','replay600'])
        for m,groups in data.items():
            means=[]
            for project,rows in sorted(groups.items()):
                ranks=[int(r['ranks'].split()[0]) for r in rows if r['ranks']]
                mean=statistics.mean(1/r for r in ranks) if ranks else ''
                if ranks:means.append(mean)
                out.writerow([m,project,len(rows),len(ranks),mean,ranks.count(1),sum(int(r['hit180']) for r in rows),sum(int(r['hit600']) for r in rows)])
            if means:out.writerow([m,'macro_identifiable','','',statistics.mean(means),'','',''])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path,nargs='?',default=Path(__file__).parent/'results')
    summarize(p.parse_args().directory)
