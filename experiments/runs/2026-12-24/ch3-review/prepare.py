"""Blind review materials. Private data never leaves this directory."""
import json,os,hashlib,collections,secrets,zipfile,sys,datetime
from pathlib import Path
D=Path(__file__).resolve().parent
X=D.parent/'expanded-validation-20261214'
P=D/'private'
read=lambda f:json.loads(f.read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def save(p,v):
 p.parent.mkdir(exist_ok=True,parents=True)
 x=raw(v)+b'\n'
 if p.exists():assert p.read_bytes()==x,p.name
 else:
  t=p.with_suffix('.tmp')
  t.write_bytes(x);os.link(t,p);t.unlink()
def lines(f):return [json.loads(l) for l in f.read_bytes().splitlines() if l.strip()]
models=['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
def check():
 assert __debug__ and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.sched_getaffinity(0)=={35} and os.nice(0)>=18
 assert sha((X/'subjects.jsonl').read_bytes())=='f31c2dd59a81da3f8758b5a73aab5ddfbf850c4bafbc5fdcb9d5d7109e60e035'
 assert sha((X/'blocks.json').read_bytes())=='2846c60facc26c5c8fe8fa26e6ed4d6aad05c1a09eecd1b139b70c38218613e1'
 z=X/'publication/replay-20261216/replay.zip'
 assert sha(z.read_bytes())=='733b8dbc75919d9ccc95f2e51ea1fa97f204f5a3a4f290496b81169c39bab93b'
 frozen=json.loads(zipfile.ZipFile(z).read('checks/jobs.json'))
 ids={r['id'] for r in lines(X/'subjects.jsonl') if r['phase']=='independent'}
 blocks={i:bs for i,bs in enumerate(read(X/'blocks.json')) if set(bs)&ids}
 assert len(ids)==323 and set(sum(blocks.values(),[]))==ids
 return frozen,blocks
def readblock(frozen,d,i,j,role):
 folder={'validate':'validated','predict':'predictions','evidence':'supplement'}[role]
 p=d/folder/(str(j)+'.jsonl')
 assert sha(p.read_bytes())==frozen[f'{role}-{i}-{j}']['sha256']
 return lines(p)
def main():
 os.umask(0o077)
 frozen,blocks=check()
 P.mkdir(exist_ok=True)
 salt=P/'key.local'
 if not salt.exists():
  with salt.open('xb') as fp:fp.write(secrets.token_bytes(32))
 def anon(data):return sha(salt.read_bytes()+raw(data))[:20]
 cases={};mapping=[];audit=[];summary=[];issues=collections.Counter()
 for i,name in enumerate(models):
  d=X/'pools'/name;rows=[];n0=len(mapping)
  for j in blocks:
   va={r['id']:r for r in readblock(frozen,d,i,j,'validate')}
   a=readblock(frozen,d,i,j,'evidence')
   assert len(va)==len(a)
   for r in a:
    cid=r['id'];b=r['defect'];v=va[cid]
    assert b in blocks[j] and all(v[k]==r[k] for k in ('defect','id','patch','original','status','window'))
    if r['status']!='passed' or r['correct'] is not None:continue
    assert v['correct'] is None
    c=read(d/'spool'/(cid+'.json'))
    ref=read(X/'roster-data/references'/(b+'.json'))
    assert c['id']==cid and c['defect']==b==ref['id'] and c['phase']=='independent'
    assert len(c['regions'])==len(c['replacements'])==len(ref['replacements'])
    e=read(d/'compiled/labels'/(cid+'.json'))
    assert e['id']==cid and e['defect']==b and e['correct'] is None and e['basis']=='unresolved'
    for k,val in [('reference_sha',ref['replacements']),('candidate_sha',c['replacements'])]:
     assert e[k]==sha(json.dumps(val).encode())
    complete=bool(e.get('fixed_manifest') and e.get('candidate_manifest'))
    assert not complete or e['fixed_manifest']!=e['candidate_manifest']
    if not complete:issues['incomplete_manifest']+=1
    token=anon([b,c['replacements']])
    case=dict(case=token,defect=b,regions=c['regions'],failure=c['failure'],edit=c['replacements'],reference=ref['replacements'])
    if token in cases:assert cases[token]==case
    else:cases[token]=case
    mapping.append(dict(case=token,source=i,candidate=cid,defect=b,complete=complete))
   rows+=a
  assert len(rows)==len({r['id'] for r in rows})==[7014,5158][i]
  assert sum(r['status']=='passed' for r in rows)==[194,88][i]
  assert sum(r['correct']==1 for r in rows)==[44,19][i]
  assert len(mapping)-n0==[150,69][i]
  summary.append(dict(candidates=len(rows),unknown=len(mapping)-n0,defects=len(set(t['defect'] for t in mapping[n0:]))))
 assert len(mapping)==219 and len({r['defect'] for r in mapping})==57
 for token,case in cases.items():save(P/'blind'/f'{token}.json',case)
 assert len(list((P/'blind').glob('*.json')))==len(cases)
 assert not {'rank','score','order','gen_score','source','prediction','candidate_id'}.intersection(set().union(*(v.keys() for v in cases.values())))
 save(P/'map.json',mapping)
 save(P/'codes.json',sorted(cases))
 for reviewer in ['A','B']:
  save(P/f'reviewer_{reviewer}.json',[dict(case=k,decision=None,reason=None,evidence=None) for k in sorted(cases,key=lambda k:anon([k,reviewer]))])
 cover=dict(rows=len(mapping),defects=len(set(r['defect'] for r in mapping)),unique=len(cases),issues=dict(issues),duplicates=len(mapping)-len(cases),groups=summary,blind_digest=sha(raw(cases)),plan=sha((D/'PLAN.md').read_bytes()),status='blinded_for_review',new_labels=0)
 save(D/'coverage.json',cover)
 print(cover)
if __name__=='__main__':main()
