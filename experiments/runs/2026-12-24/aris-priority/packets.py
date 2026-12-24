"""Attach observational evidence to anonymous cases on the server. Never assign labels."""
from postcheck import D,Q,R,read,save,enforce,guard,sha,defaultdict,os,fcntl
def main():
 enforce();guard()
 p=R/'private';dst=D/'private-review';q=Q/'private'
 lock=(dst/'packets.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 info=read(D/'evidence.json')
 assert info['covered_records']==219 and info['tested']==209
 ids=set(read(p/'codes.json'));assert len(ids)==209
 marks=read(dst/'blind-summary.json');observed=defaultdict(list);flags=set();api=set();mut=set()
 for path,digest in sorted(marks['marks'].items()):
  f=(D.parent/path).resolve()
  assert (p in f.parents or dst in f.parents) and sha(f)==digest
  rec=read(f)
  for case,row in rec['checks'].items():
   if row['status']!='tested':continue
   assert case in ids
   evidence=dict(run=f.parent.name)
   if 'output' in row:
    assert rec.get('valid_probe')
    evidence.update(control=rec['probe'][0],reference=rec['probe'][1],candidate=row['output'])
    if evidence['control']!=evidence['reference']:api.add(case)
   variants={k:v for k,v in row.items() if k.startswith('variant_')}
   if variants:
    evidence.update(trigger=rec.get('trigger'),variants=variants)
    mut.add(case)
   assert variants or 'output' in row
   if row['leads']:flags.add(case)
   observed[case].append(evidence)
 assert set(observed)==ids and flags==set(marks['flags'])
 assert len(api)==info['api_controls_distinguished']
 assert all(sha(D.parent/k)==h for k,h in marks['marks'].items())
 orders={};priority=set();uncovered=defaultdict(set)
 for reviewer in ['A','B']:
  first=read(q/('uncovered-'+reviewer+'.json'));other=read(q/('remaining-'+reviewer+'.json'))
  order=[r['case'] for r in first+other]
  assert len(first)==160 and len(order)==209 and set(order)==ids
  priority.update(v['case'] for v in first)
  orders[reviewer]=order
  packet=[]
  for k in order:
   case=read(p/'blind'/(k+'.json'))
   assert set(case)=={'case','defect','regions','failure','edit','reference'} and case['case']==k
   packet.append(dict(**case,observations=observed[k]))
   if k in flags:uncovered[case['defect']].add(k)
  save(dst/('packet-'+reviewer+'.json'),packet)
 assert orders['A']!=orders['B'] and len(priority)==160
 mapping=read(p/'map.json')
 report=dict(script=sha(D/'packets.py'),source=sha(D/'evidence.json'),packets=2,per_packet=len(ids),
  flagged_unique=len(flags),flagged_assignments=sum(x['case'] in flags for x in mapping),
  flagged_defects=len(uncovered),priority_flags=len(flags&priority),
  api_separates_controls=len(api),trigger_variants_checked=len(mut),
  neither_discriminating_api_nor_variant=len(ids-(api|mut)),automated_labels=0)
 save(D/'packet-audit.json',report)
 print(report)
if __name__=='__main__':main()
