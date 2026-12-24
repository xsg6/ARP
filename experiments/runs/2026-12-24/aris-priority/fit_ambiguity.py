"""Descriptive cross-tabs: these intersections do not assign any labels."""
from postcheck import D,read,sha,save,enforce,guard
from boundary_review import gate
import os
def main():
 enforce();guard();gate()
 assert os.nice(0)>=19 and sha(D/'fit-edits-check.json')=='d3fb8b713299f1afbfdb817921f25cf999cda67d1ed1480568826afac3c1f408'
 info=read(D/'fit-edits.json')
 assert sha(D/'fit-edits.json')==read(D/'fit-edits-check.json')['summary']
 matrix=read(D/'private-review/fit-edits-observations.json')
 table={}
 for a,panels in matrix.items():
  table[a]={}
  for b,items in panels.items():
   v=info['summary'][a][b]
   assert len(items)==v['rows']
   keys=lambda attr:{r['i'] for r in items if r[attr]}
   observed,strict,opp,included=map(keys,['match','text','opposite','direct'])
   assert strict<=observed and opp<=observed
   assert list(map(len,[observed,strict,opp,included]))==[v[k] for k in ['matched_rows','matching_text','opposite_rows','same_public_id']]
   table[a][b]=dict(direct_but_no_signature_match=len(included-observed),matching_without_same_id=len(observed-included),
      text_without_same_id=len(strict-included),opposite_rows_also_having_text_match=len(strict&opp))
 outcome=dict(program=sha(D/'fit_ambiguity.py'),parent=sha(D/'fit-edits-check.json'),panels=table,analysis='post hoc, source-row intersections only')
 save(D/'fit-intersections.json',outcome)
 print('checked',sha(D/'fit-intersections.json'))
if __name__=='__main__':main()
