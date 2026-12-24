"""Offline dependency eligibility based exclusively on the pinned tool archive. No installation."""
import hashlib,json,zipfile,tomllib,re
from pathlib import Path
from packaging import __version__
from packaging.utils import canonicalize_name as clean,parse_wheel_filename
from packaging.specifiers import SpecifierSet
from packaging.markers import Marker
from packaging.tags import cpython_tags,compatible_tags
from collections import defaultdict
D=Path(__file__).resolve().parent
digest=lambda b:hashlib.sha256(b).hexdigest()
def config():
 a=json.loads((D/'gitbug.json').read_bytes());z=D/'gitbug.local'
 assert digest(z.read_bytes())==a['sha256']
 files=zipfile.ZipFile(z);root='gitbug-java-'+a['commit']+'/'
 read=lambda x:files.read(root+x)
 p=tomllib.loads(read('pyproject.toml').decode())['tool']['poetry']
 l=tomllib.loads(read('poetry.lock').decode())
 assert not p['package-mode'] and p['dependencies']['python']==l['metadata']['python-versions']=='^3.12'
 pk={clean(x['name']):x for x in l['package']}
 assert len(pk)==len(l['package'])==51
 return p,pk,{k:digest(read(k)) for k in ['pyproject.toml','poetry.lock','gitbug-java','bin/act']}
def valid(ver,s):
 if s=='*':return True
 if s.startswith('^'):
  seq=list(map(int,s[1:].split('.')))
  i=next(i for i,x in enumerate(seq) if x)
  s='>='+s[1:]+',<'+'.'.join(map(str,seq[:i]+[seq[i]+1]))
 if s[0].isdigit():s='=='+s
 return SpecifierSet(s).contains(ver)
def eligible(req,links):
 env=dict(implementation_name='cpython',implementation_version='3.12.3',platform_machine='x86_64',
   platform_python_implementation='CPython',os_name='posix',platform_system='Linux',
   python_version='3.12',python_full_version='3.12.3',sys_platform='linux')
 return any(Marker(req.get('markers','python_version >= "0"')).evaluate({**env,'extra':k}) for k in links|{''})
def solve(p,pk):
 queue=[(k,v,'root',set()) for k,v in p['dependencies'].items() if k!='python']
 expanded={};edges=set();off=set()
 while queue:
  k,v,parent,extra=queue.pop(0);k=clean(k)
  spec={'version':v} if isinstance(v,str) else v
  if not eligible(spec,extra):
   off.add((parent,k));continue
  edges.add((parent,k))
  assert valid(pk[k]['version'],spec['version']) and valid('3.12.3',pk[k]['python-versions'])
  opts=set(spec.get('extras',[]))|expanded.get(k,set())
  if k in expanded and expanded[k]==opts:continue
  expanded[k]=opts
  for key,val in pk[k].get('dependencies',{}).items():queue.append((key,val,k,opts))
 assert expanded['pyjwt']=={'crypto'} and 'cryptography' in expanded
 return sorted(expanded),sorted(edges),sorted(off-edges)
def write(name,doc):
 data=(json.dumps(doc,indent=2,sort_keys=True)+'\n').encode()
 f=D/name
 if not f.exists():
  with f.open('xb') as s:s.write(data)
 assert f.read_bytes()==data
def main():
 p,pk,pins=config()
 packages,edges,excluded=solve(p,pk)
 platforms=['manylinux_2_%d_x86_64'%j for j in range(39,4,-1)]+['manylinux2014_x86_64','manylinux2010_x86_64','manylinux1_x86_64','linux_x86_64']
 tags=set(cpython_tags((3,12),abis=['cp312'],platforms=platforms))|set(compatible_tags((3,12),'cp312',platforms=platforms))
 summary={}
 for name in packages:
  info=pk[name];wheels=[];source=[]
  for item in info['files']:
   f=item['file'];assert re.fullmatch('sha256:[0-9a-f]{64}',item['hash'])
   if f.endswith('.whl'):
    k,v,_,t=parse_wheel_filename(f);assert k==name and str(v)==info['version']
    if t&tags:wheels.append(f)
   elif f.endswith(('.tar.gz','.zip')):source.append(f)
  summary[name]=dict(version=info['version'],wheel_names=sorted(wheels),sdist_names=sorted(source))
 report=dict(checker=__version__,script=digest(Path(__file__).read_bytes()),pins=pins,
   target='CPython 3.12.3, Linux x86_64, glibc 2.39',direct=sorted(set(p['dependencies'])-{'python'}),
   in_lock=len(pk),included=len(packages),excluded=sorted(set(pk)-set(packages)),filtered_edges=excluded,edges=edges,
   files=summary,no_wheel=[k for k in packages if not summary[k]['wheel_names']],
   executed=False,installed=False,admitted_defects=0)
 write('gitbug-lock.json',report)
 print(len(packages),len(edges),report['excluded'],report['no_wheel'],[(k,x['version']) for k,x in summary.items() if len(x['wheel_names'])!=1])
if __name__=='__main__':main()
