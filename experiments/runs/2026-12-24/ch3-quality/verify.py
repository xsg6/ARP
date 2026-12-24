"""Split javac's numeric escape codes. Count the ceiling on defect coverage."""
from audit import *
def main():
 enforce();guard();a=read(D/'audit.json')
 base=read(D/'manifest.json')
 assert all(sha(D/name)==h for name,h in base['inputs'].items())
 ans={}
 ids=dev()
 regions={'development':ids,'holdout':sorted(t['id'] for t in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if t['phase']=='independent')}
 for part,bs in regions.items():
  sets=defaultdict(set);result={};guard()
  for i,name in enumerate(models):
   source=X/'pools'/name;old=a[part][labels[i]]
   chars=Counter();pools=defaultdict(set);records=Counter();confirmed=Counter()
   for b in bs:
    rows=read(source/'validation'/(b+'.json'))['records']
    if rows:pools['pool'].add(b)
    for row in rows:
     status=row['status'];records[status]+=1
     if status=='passed':
      pools['passed'].add(b)
      if row['correct']==1:pools['reference'].add(b)
      else:
       f=source/'compiled/labels'/(row['id']+'.json')
       r=read(f)
       if r['correct']==1:pools['extra'].add(b)
     if status!='compile_failed':continue
     path=source/'validation-logs'/row['id']/str(row['attempts'])/'compile.log'
     s=path.read_text(errors='replace')
     m=re.search(r'\.java:(\d+): (?:error: )?([^\n]{1,220})',s);assert m
     reason=m[2].strip()
     if 'illegal character' in reason:
      if reason in [r'illegal character: \92',r"illegal character: '\'"]:chars['backslash']+=1
      elif reason in [r'illegal character: \96',"illegal character: '\u0060'"]:chars['backtick']+=1
      else:chars['other']+=1
   pools['supplement']=pools['reference']|pools['extra']
   assert records['compile_failed']==old['total']['compile_failed']
   assert len(pools['reference'])==old['total']['any_reference'] and len(pools['passed'])==old['total']['any_pass']
   causes=old['failures'].copy()
   other=causes.pop('illegal_backslash')
   # The old field counted escaped numeric representations, including \96.
   assert chars['backslash']<=other<=sum(chars.values())
   causes['syntax']-=sum(chars.values())-other
   causes['illegal_character']=sum(chars.values())
   assert sum(causes.values())==records['compile_failed']
   result[labels[i]]=dict(causes=causes,illegal_character_details=chars)
   for key in ['pool','passed','reference','supplement']:sets[key]|=pools[key]
  result['union']={k:len(v) for k,v in sets.items()}
  result['union']['pass_only_without_supplement']=len(sets['passed']-sets['supplement'])
  assert sets['reference']<=sets['supplement']<=sets['passed']<=sets['pool']
  print(part,result['union']);ans[part]=result
 assert ans['holdout']['union']['reference']==18 and ans['holdout']['union']['supplement']==28
 save(D/'quality.json',ans)
if __name__=='__main__':main()
