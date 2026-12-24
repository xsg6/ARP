"""Reconstruct all observed endpoints. Does not use the producer's parser or counters."""
from postcheck import D,R,read,sha,save,enforce,guard
from collections import Counter,defaultdict
import json,base64,re,fcntl
P=D/'private-review'
def decode(s):
 if s.startswith('EX:'):
  assert re.fullmatch(r'EX:[\w.$]+',s)
  return ('exception',s[3:])
 b=base64.b64decode(s,validate=True)
 assert base64.b64encode(b).decode('ascii')==s
 v=b.decode('utf8')
 if v=='NULL':return ('null',None)
 assert v.startswith('V:')
 return ('value',v[2:])
def repeated(v,n):
 assert len(v)==2 and v[0]==v[1]
 parts=v[0].split('|')
 assert parts.pop()=='' and len(parts)==n
 return [decode(x) for x in parts]
def main():
 enforce();guard()
 locks=[(P/'boundary.lock').open(),(P/'boundary-check.lock').open('a')]
 for f in locks:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 h=sha(D/'boundary-seal.json')
 assert h=='c4dbe34768670d71ff2bc0c286eab8f58787221c39e98e314ddf7446aac8fd3e'
 seal=read(D/'boundary-seal.json')
 assert sha(R/'trial2.py')==seal['script'] and all(sha(D/k)==v for k,v in seal['manifest'].items())
 assert sha(D/'boundary-summary.json')=='a3f49d338762695eed44130bcd6608b5239d4470b1541812565c08267e66e55b'
 s=read(D/'boundary-summary.json')
 assert s['seal']==h and s['new_labels']==seal['assigned_labels']==0
 packets={k:read(P/('packet-'+k+'.json')) for k in 'AB'}
 previous={k:read(P/('additional-'+k+'.json')) for k in 'AB'}
 idx=lambda v:{x['case']:x for x in v}
 assert idx(packets['A'])==idx(packets['B']) and idx(previous['A'])==idx(previous['B'])
 keyset=set(idx(packets['A']))
 for k in 'AB':
  assert len(packets[k])==len(keyset)==len(previous[k])==209
  assert [x['case'] for x in packets[k]]==[x['case'] for x in previous[k]]
 m=read(R/'private/map.json')
 assert len(m)==219 and {t['case'] for t in m}==keyset
 orig=read(P/'blind-summary.json')
 for f,v in orig['marks'].items():assert sha(D.parent/f)==v
 leads=set(orig['flags']);assert len(leads)==22 and leads<=keyset
 by=defaultdict(set);has_extra=set()
 for x,y in zip(packets['A'],previous['A']):
  obs=x['observations'];k=x['case']
  if any(row.get('variants') or row.get('control')!=row.get('reference') for row in obs):
   assert not y['observations'];continue
  if y['observations']:has_extra.add(k)
  else:by[x['defect']].add(k)
 assert len(has_extra)==18 and {b:len(v) for b,v in by.items()}==seal['groups']
 files=sorted((P/'boundary').glob('*.json'),key=lambda p:p.stat().st_mtime_ns)
 assert [p.stem for p in files]==seal['order']==sorted(by,key=lambda k:(-len(by[k]),k))
 assert len(by)==len(files)==11
 notes={};covered=set();differences=set();aggregate=Counter();metrics=Counter();defects=set();manifest={}
 for f in files:
  b=f.stem;a=read(f);keys=by[b];manifest[b]=sha(f)
  assert a['seal']==h and a['defect']==b and a['roster']==sorted(keys)
  assert 'aborted' not in a
  c=Counter(cases=len(keys),errors=len(a['errors']),aborted=0)
  rows=a['checks'];n=seal['planned_inputs'].get(b,0)
  if b=='JacksonDatabind-93':
   assert a['skipped'] and not n and not rows and not c['errors']
   c['skipped']=len(keys)
  else:
   c.update(attempted=len(keys),inputs=n)
   assert n and set(rows)==keys|{'BUGBASE'}
   native=repeated(a['probe'][0],n)
   if b=='Cli-8':
    assert not a['valid_probe'] and a['probe'][1]==['!error','!error']
    assert c['errors']==2 and all('HelpFormatter.renderWrappedText' in e for e in a['errors'])
    assert all(z['status']=='no_usable_check' and not z.get('output') for z in rows.values())
    metrics.update(failed_reference_calls=2,blocked_cases=len(keys),blocked_inputs=n)
   else:
    assert not c['errors'] and a['valid_probe'] and all(z['status']=='tested' for z in rows.values())
    ref=repeated(a['probe'][1],n);rebuilt=repeated(rows['BUGBASE']['output'],n)
    assert native==rebuilt
    c['stable_controls']=1
    use=[i for i in range(n) if ref[i][0]!='exception' and ref[i]!=native[i]]
    metrics.update(stable_inputs=n,reference_exceptions=sum(t[0]=='exception' for t in ref))
    c['discriminating_inputs']=len(use)
    if use:defects.add(b)
    for k in sorted(keys):
     observed=repeated(rows[k]['output'],n);c['stable_candidates']+=1
     if not use:continue
     notes[k]=[]
     covered.add(k);c['covered']+=1
     for i in use:
      metrics['case_input_pairs']+=1
      notes[k].append(dict(input_index=i+1,original=native[i],overlay=rebuilt[i],reference=ref[i],observed=observed[i]))
      if observed[i]!=ref[i]:
       metrics['different_pairs']+=1;differences.add(k)
     if k in differences:c['contrasts']+=1
  assert dict(c)==s['summary'][b],b
  aggregate.update(c)
 assert dict(aggregate)==s['counts']
 assert aggregate['cases']==36 and aggregate['inputs']==112
 assert aggregate['covered']==len(covered) and aggregate['contrasts']==len(differences)
 assert not has_extra&covered
 assert aggregate['inputs']==metrics['stable_inputs']+metrics['blocked_inputs']
 assert differences<=covered<=set.union(*by.values())<=keyset
 for k,packet in packets.items():
  name=P/('boundary-observations-'+k+'.json')
  save(name,[dict(case=x['case'],observations=notes.get(x['case'],[])) for x in packet])
  assert [x['case'] for x in read(name)]==[x['case'] for x in packet]
 assert idx(read(P/'boundary-observations-A.json'))==idx(read(P/'boundary-observations-B.json'))
 save(P/'boundary-observation-digests.json',dict(jobs=manifest,
  packets={k:sha(P/('boundary-observations-'+k+'.json')) for k in 'AB'}))
 out=dict(program=sha(D/'boundary_check.py'),inputs={f:sha(D/f) for f in
   ['boundary-seal.json','boundary-summary.json','controls-check.json','packet-audit.json']},
  assignments=len(m),unique=len(keyset),weak_before=36,additional_evidence=len(covered),
  weak_after=36-len(covered),ever_covered=len(keyset)-36+len(covered),covered_defects=len(defects),
  prior_leads=len(leads),overlapping_leads=len(leads&differences),new_leads=len(differences-leads),
  unique_leads=len(leads|differences),pending_also_flagged=len((set.union(*by.values())-covered)&(leads|differences)),
  stable_uninformative=aggregate['stable_candidates']-len(covered),skipped=aggregate['skipped'],
  packet_sizes=[len(packets[k]) for k in 'AB'],new_labels=0,**metrics)
 save(D/'boundary-check.json',out)
 print('verified',out['additional_evidence'],out['new_leads'],out['weak_after'],sha(D/'boundary-check.json'))
if __name__=='__main__':main()
