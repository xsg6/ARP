"""Read-only reconciliation of paired input measurements with the frozen development roster."""
from postcheck import D,read,save,sha,enforce,guard,fcntl,dev
from collections import defaultdict,Counter
import re
P=D/'private-review'
def summary(x):
 if not x:return []
 z=sorted(x);a,b=z[(len(z)-1)//2],z[len(z)//2]
 return [z[0],(a+b)/2,z[-1]]
def main():
 enforce();guard()
 locks=[(P/'prompt-inputs.lock').open(),(P/'prompt-verify.lock').open('a')]
 for fp in locks:fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pin=sha(D/'prompt-seal.json')
 assert pin=='10fb2be5ddee006ca8b79315dcba7a0368d023679b4d2f91ef7b7e7ddea54406'
 seal=read(D/'prompt-seal.json')
 assert all(sha(D/k)==v for k,v in seal['inputs'].items())
 model=D.parent.parent/'models'/seal['model']
 assert all(sha(model/k)==v for k,v in seal['tokenizer'].items())
 assert seal['limit']==16384 and seal['reserve']==2048 and seal['generated']==0
 assert not seal['gpu'] and not seal['weights_loaded'] and seal['synthetic_checks']==2
 assert sha(P/'methods.json')==read(D/'eligibility.json')['roster_sha']
 original=[v['id'] for v in read(P/'methods.json')]
 files=sorted((P/'prompt-inputs').glob('*.json'),key=lambda f:f.stat().st_mtime_ns)
 assert [f.stem for f in files]==dev()==original and len(files)==70
 src=read(D/'method-check.json')
 out=read(D/'prompt-summary.json')
 assert out['seal']==pin and out['allocated']==70 and not out['generated']
 status=Counter();old=Counter();p=defaultdict(Counter)
 sizes=defaultdict(list);counts=Counter();hashes={};pairs=set()
 for f in files:
  x=read(f);b=f.stem;project=b.split('-')[0]
  prior=read(P/'checkout'/f.name)
  assert b==prior['id']==x['id'] and x['project']==project
  assert x['seal']==pin and x['previous']==prior['reason'] and prior['script']==src['script']
  reason=x['reason'];old[prior['reason']]+=1;status[reason]+=1;p[project][reason]+=1
  hashes[b]=sha(f)
  if prior['reason']!='single_body':
   assert reason=='outside_prior_gate' and not {'method','region'}&set(x);continue
  assert prior['context_match'] and reason!='outside_prior_gate'
  if reason not in ['ready','context_limit']:
   assert reason in ['ambiguous_jdk','outside_jdk','brace_mismatch','delimiter_collision','error'];continue
  assert x['file_sha']==prior['file_sha']
  assert 0<=x['method_start']<x['region_start']<x['region_end']<x['method_end']
  assert x['loc']>=prior['span'][1]-prior['span'][0]>=3
  for k in ('method_sha','region_sha','marked_sha'):assert re.fullmatch('[0-9a-f]{64}',x[k])
  for k in ('method','region'):
   a=x[k]
   for q in ('input_tokens','copy_tokens'):
    assert type(a[q])==int and a[q]>0
    sizes[k,q].append(a[q])
   for n in ('formatted_sha','ids_sha'):
    assert re.fullmatch('[0-9a-f]{64}',a[n])
    assert a[n]!=x['region' if k=='method' else 'method'][n]
  pairs.add((x['method']['ids_sha'],x['region']['ids_sha']))
  m=x['method']['input_tokens'];r=x['region']['input_tokens']
  sizes['difference'].append(m-r)
  assert (max(m,r)<=14336)==(reason=='ready')
  counts['constructors']+=x['constructor']
  counts['annotated']+=int(x['annotation_count']>0)
  counts['measured']+=1
  counts['method_longer']+=int(x['method']['copy_tokens']>x['region']['copy_tokens'])
 assert dict(old)==src['counts'] and status['outside_prior_gate']==40
 assert status==out['counts'] and dict(p)==out['projects']
 assert counts['measured']==status['ready']+status['context_limit']
 for k in ('measured','constructors','annotated'):assert counts[k]==out[k]
 for k in ('method','region'):
  for q in ('input_tokens','copy_tokens'):assert summary(sizes[k,q])==out[q][k]
  assert sum(v>2048 for v in sizes[k,'copy_tokens'])==out['over_reserve'][k]
 save(P/'prompt-digests.json',hashes)
 check=dict(program=sha(D/'prompt_verify.py'),inputs={k:sha(D/k) for k in ['prompt-seal.json','prompt-summary.json','method-check.json']},
  allocated=70,eligible=old['single_body'],ready=status['ready'],out_of_scope=40,
  unique_prompt_pairs=len(pairs),method_minus_region_input=summary(sizes['difference']),
  upstream_dispositions=old,generated=0,**counts)
 save(D/'prompt-verified.json',check)
 print('verified',len(files),counts['measured'],status['ready'],sha(D/'prompt-verified.json'))
if __name__=='__main__':main()
