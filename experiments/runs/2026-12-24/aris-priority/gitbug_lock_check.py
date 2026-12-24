"""Independent fixed-point traversal and filename scan for this specific lock and platform."""
from pathlib import Path
import re,hashlib,json,zipfile,tomllib
D=Path(__file__).resolve().parent
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def linux(v):
 if v in ('any','linux_x86_64','manylinux1_x86_64','manylinux2010_x86_64','manylinux2014_x86_64'):return True
 m=re.fullmatch('manylinux_2_([0-9]+)_x86_64',v)
 return bool(m and 5<=int(m[1])<=39)
def wheel(f):
 if not f.endswith('.whl'):return False
 tags,abi,platform=f[:-4].rsplit('-',3)[1:]
 if not any(linux(t) for t in platform.split('.')):return False
 if abi=='none':return 'py3' in tags.split('.') or tags in ('cp312','py312')
 if abi=='cp312':return tags=='cp312'
 if abi=='abi3' and tags.startswith('cp3') and tags[3:].isdigit():return 2<=int(tags[3:])<=12
 return False
def main():
 doc=json.loads((D/'gitbug-lock.json').read_bytes())
 assert sha(D/'gitbug_lock.py')==doc['script']
 arc=D/'gitbug.local';assert sha(arc)=='7ef6249fccf7b87b424ad437918eb1fdfe5d6f1f9d7752f7dad041cea23cd714'
 z=zipfile.ZipFile(arc);base=z.namelist()[0]
 for path,h in doc['pins'].items():assert hashlib.sha256(z.read(base+path)).hexdigest()==h
 meta=tomllib.loads(z.read(base+'pyproject.toml').decode())
 lock=tomllib.loads(z.read(base+'poetry.lock').decode())
 deps=meta['tool']['poetry']['dependencies']
 body={p['name']:p for p in lock['package']}
 assert len(body)==len(lock['package'])==51
 g={k:set() for k in body}
 for k,p in body.items():
  for src,attr in p.get('dependencies',{}).items():
   n=src.lower().replace('_','-')
   mark=attr.get('markers','') if isinstance(attr,dict) else ''
   if mark in ('platform_system == "Windows"','sys_platform == "win32"'):continue
   assert mark in ('','platform_python_implementation != "PyPy"','python_version >= "3.12"','extra == "crypto"')
   if 'crypto' in mark:assert body['pygithub']['dependencies']['pyjwt']['extras']==['crypto']
   g[k].add(n)
 g['root']=set(deps)-{'python'}
 reach={'root'};steps=0
 while True:
  larger=reach.union(*(g[k] for k in reach))
  if larger==reach:break
  reach=larger;steps+=1
 assert sorted([k,t] for k in reach for t in g[k])==doc['edges']
 reach.remove('root')
 assert set(doc['files'])==reach
 assert sorted(set(body)-reach)==doc['excluded']
 categories={'universal_available':0,'native_only':0,'source_only':0};n=0
 for k in sorted(reach):
  items=body[k]['files']
  wheels=sorted(x['file'] for x in items if wheel(x['file']))
  assert wheels==doc['files'][k]['wheel_names']
  assert body[k]['version']==doc['files'][k]['version']
  n+=len(wheels)
  if not wheels:
   assert k=='fire' and len(items)==1 and items[0]['file']=='fire-0.7.0.tar.gz'
   categories['source_only']+=1
  elif any(w.endswith('none-any.whl') for w in wheels):categories['universal_available']+=1
  else:categories['native_only']+=1
 assert sum(categories.values())==45 and doc['no_wheel']==['fire']
 rep=dict(summary=sha(D/'gitbug-lock.json'),checker=sha(Path(__file__)),dependency_depth=steps,
  active_edges=len(doc['edges']),direct=len(g['root']),packages=len(reach),wheel_names=n,types=categories,
  source_pin=body['fire']['files'][0]['hash'],artifacts_downloaded=0,installations=0,admitted=0)
 f=D/'gitbug-lock-check.json';raw=(json.dumps(rep,indent=2,sort_keys=True)+'\n').encode()
 if not f.exists():
  with f.open('xb') as out:out.write(raw)
 assert f.read_bytes()==raw
 print(rep)
if __name__=='__main__':main()
