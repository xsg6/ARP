"""For off-default fixes: check the precise Git ref by name, not a short object id."""
from mirror_commits import inputs,sha,read,valid,D,C,save
import json,re,time,tempfile,subprocess
from pathlib import Path
def request(path):
 with tempfile.TemporaryDirectory(dir=C) as tmp:
  dest=Path(tmp)/'body';hdr=Path(tmp)/'headers'
  url='https://api.github.com/repos/gitbugactions/beanshell/git/'+path
  p=subprocess.run(['curl.exe','--silent','--show-error','--fail','--connect-timeout','12','--max-time','30',
    '--dump-header',str(hdr),'-o',str(dest),url],capture_output=True,timeout=40)
  headers=hdr.read_bytes() if hdr.exists() else b''
  left=re.findall(rb'(?im)^x-ratelimit-remaining: *([0-9]+)',headers)
  status=re.findall(rb'(?m)^HTTP/[^ ]+ ([0-9]{3})',headers)
  if p.returncode or not status or status[-1]!=b'200':
   raise SystemExit(('stop',path,p.returncode,status[-1:]))
  return json.loads(dest.read_bytes()),int(left[-1]) if left else None
def main():
 roster,heads=inputs();forks=read('mirror-forks.json')
 assert sha('identity.local')=='42ea6ffd7421cbb952c459458412fd6c25d1288ee09686fd1c4222da31c78fe5'
 meta=read('identity.local');out={}
 assert sorted(forks)==['28','29']
 for ix,cmp in forks.items():
  row=roster[int(ix)];h=heads[row['id']];fix=row['fix_id'];base=meta[fix]['base']
  assert h['repo']==cmp['repo_full_name']=='gitbugactions/beanshell'
  assert cmp['status']=='diverged' and cmp['head']==h['tip'] and cmp['base']==fix
  out[ix]=record={}
  for label,key in [('prior',base),('fix',fix),('commit',fix)]:
   assert valid(key)
   f=C/(ix+'.'+label+'.ref')
   if not f.exists():
    if label=='commit':
     raw,left=request('commits/'+key)
     item={'sha':raw['sha'],'parents':[p['sha'] for p in raw['parents']]}
     assert item['sha']==key and all(map(valid,item['parents']))
    else:
     raw,left=request('ref/heads/'+key[:8])
     item={'ref':raw['ref'],'type':raw['object']['type'],'sha':raw['object']['sha']}
     assert item['ref']=='refs/heads/'+key[:8] and item['type']=='commit' and valid(item['sha'])
    save(f,json.dumps(item,sort_keys=True).encode())
    if left is not None and left<=2:raise SystemExit('quota pause')
    time.sleep(1)
   record[label]=json.loads(f.read_bytes())
  print(ix,record['fix']['sha']==fix,record['prior']['sha']==base,record['commit']['parents']==[base])
 save(D/'mirror-refs.json',(json.dumps(out,sort_keys=True,indent=2)+'\n').encode())
if __name__=='__main__':main()
