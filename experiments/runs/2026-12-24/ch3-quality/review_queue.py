"""Order the blinded packets by possible additional coverage, without any ranking scores."""
from audit import *
def main():
 enforce();guard()
 r=D.parent/'ch3-review-20261224'
 p=r/'private';m=read(p/'map.json')
 assert len(m)==219 and len(set(u['case'] for u in m))==209
 result=read(D/'quality.json')['holdout']['union']
 held=set(x['id'] for x in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if x['phase']=='independent')
 archive=zipfile.ZipFile(X/'publication/replay-20261216/replay.zip')
 known=set();support=set()
 for name in models:
  source='independent/'+name+'/supplement/by-defect.jsonl'
  # Only the existence of a pre-existing match determines coverage.
  known.update(z['defect'] for z in map(json.loads,archive.read(source).splitlines()) if z['correct_ranks'])
 assert len(known)==result['supplement']
 by=defaultdict(set);leads=set();tested=set();rows=Counter()
 for item in m:
  b=item['defect'];assert b in held
  rows[b]+=1;by[b].add(item['case'])
 for folder in ['evidence','compat']:
  for f in (p/folder).glob('*.json'):
   v=read(f)
   for k,row in v['checks'].items():
    assert k in by[v['defect']]
    if row['status']=='tested':tested.add(k)
    if row['leads']:leads.add(k)
 first=set(by)-known
 assert len(first)==result['pass_only_without_supplement']==40
 agg={}
 for group,bugs in [('uncovered',first),('remaining',set(by)-first)]:
  tokens=set.union(*(by[b] for b in bugs))
  agg[group]=dict(defects=len(bugs),rows=sum(rows[b] for b in bugs),unique=len(tokens),tested=len(tokens&tested),differences=len(tokens&leads))
  for rev in ['A','B']:
   seq=[u for u in read(p/f'reviewer_{rev}.json') if u['case'] in tokens]
   assert len(seq)==len(tokens)
   save(P/f'{group}-{rev}.json',[dict(case=v['case'],evidence=None,decision=None,reason=None) for v in seq])
 save(D/'review-counts.json',dict(all_review_cases=len(set.union(*by.values())),tested=len(tested),differences=len(leads),additional_labels=0,groups=agg))
 print(agg)
if __name__=='__main__':main()
