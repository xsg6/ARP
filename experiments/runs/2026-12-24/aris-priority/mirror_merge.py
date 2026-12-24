"""Rebuild the short parent DAG for each merge. Keep only public identities."""
from mirror_commits import inputs,read,save,valid,cached,C,D
from pathlib import Path
import json,tempfile,re,subprocess,time
def page(h,key):
 assert valid(key)
 f=C/(key+'.graph')
 if not f.exists():
  with tempfile.TemporaryDirectory(dir=C) as tmp:
   dest=Path(tmp)/'page';hdr=Path(tmp)/'headers'
   url='https://api.github.com/repos/'+h['repo']+'/commits?sha='+key+'&per_page=100'
   p=subprocess.run(['curl.exe','--silent','--show-error','--fail','--connect-timeout','12','--max-time','30',
    '--dump-header',str(hdr),'-o',str(dest),url],capture_output=True,timeout=40)
   headers=hdr.read_bytes() if hdr.exists() else b''
   left=re.findall(rb'(?im)^x-ratelimit-remaining: *([0-9]+)',headers)
   status=re.findall(rb'(?m)^HTTP/[^ ]+ ([0-9]{3})',headers)
   if p.returncode or not status or status[-1]!=b'200':raise SystemExit(('stop',p.returncode,status[-1:]))
   rows={x['sha']:[p['sha'] for p in x['parents']] for x in json.loads(dest.read_bytes())}
   assert key in rows and all(valid(k) and all(map(valid,ps)) for k,ps in rows.items())
   save(f,json.dumps(rows,sort_keys=True).encode())
   if left and int(left[-1])<=2:raise SystemExit('quota pause')
   time.sleep(1)
 return json.loads(f.read_bytes())
def walk(start,rows):
 trail={start:None};todo=[start]
 while todo:
  x=todo.pop()
  for p in rows.get(x,[]):
   if p not in trail:trail[p]=x;todo.append(p)
 return trail
def split(x,g):
 # A side branch may join the earlier shared history before the merge base.
 # Require a concrete parent path from the common base to every such join.
 u=set(walk(x['base'],g));v=set(walk(x['head'],g))
 a=u-v;b=v-u
 assert (len(a),len(b))==(x['behind'],x['ahead'])
 assert x['common'] in u&v and all(g.get(k) for k in a|b)
 path=walk(x['common'],g);proof={k:g[k] for k in a|b}
 for t in {p for k in a|b for p in g[k] if p not in a|b}:
  assert t in path
  while t!=x['common']:
   t=path[t];proof[t]=g[t]
 return a,b,proof
def main():
 r,h=inputs();seen,_=cached(r,h);cmp=read('mirror-merge-bases.json')
 fixes={t['fix_id']:i for i,t in r.items()}
 assert set(cmp)=={str(fixes[x]) for x,v in seen.items() if len(v)>1}
 graph={}
 for i,x in cmp.items():
  project=h[r[int(i)]['id']]
  assert x['repo_full_name']==project['repo']
  assert seen[r[int(i)]['fix_id']]==[x['base'],x['head']]
  g={}
  for key in [x['head'],x['base']]:
   if key!=x['common'] and key not in g:g.update(page(project,key))
  a,b,graph[i]=split(x,g)
  assert split(x,graph[i])[:2]==(a,b)
  print(i,len(a),len(b),sorted(fixes[t] for t in a if t in fixes),sorted(fixes[t] for t in b if t in fixes))
 save(D/'mirror-merge-graph.json',(json.dumps(graph,sort_keys=True,indent=2)+'\n').encode())
if __name__=='__main__':main()
