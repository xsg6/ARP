"""Read public Git parent identities only. No diff or source retrieval."""
from pathlib import Path
import hashlib,subprocess,tempfile,csv,re,json,time
from eligibility import save
D=Path(__file__).resolve().parent
def identity(repo,key):
 assert re.fullmatch(r'[0-9a-f]{40}',key) and repo in {'traccar/traccar','jhy/jsoup','iipc/jwarc'}
 with tempfile.TemporaryDirectory(dir=D/'parent-cache') as tmp:
  dest=Path(tmp)/'resp';hdr=Path(tmp)/'status'
  url=f'https://api.github.com/repos/{repo}/git/commits/{key}'
  proc=subprocess.run(['curl.exe','--silent','--show-error','--fail','--connect-timeout','12','--max-time','25',
      '--dump-header',str(hdr),'-o',str(dest),url],capture_output=True,timeout=30)
  if proc.returncode:
   status=re.findall(rb'(?m)^HTTP/[^ ]+ ([0-9]{3})',hdr.read_bytes()) if hdr.exists() else []
   return {'error':status[-1].decode() if proc.returncode==22 and status else 'transport'}
  obj=json.loads(dest.read_bytes());assert obj['sha']==key
  parents=[t['sha'] for t in obj['parents']]
  assert parents and all(re.fullmatch('[0-9a-f]{40}',t) for t in parents)
  return {'fix':key,'parents':parents}
def main():
 dest=D/'parent-cache';dest.mkdir(exist_ok=True)
 assert hashlib.sha256((D/'gitbug.csv').read_bytes()).hexdigest()==json.loads((D/'gitbug.json').read_bytes())['roster_sha256']
 rows={i:t for i,t in enumerate(csv.DictReader((D/'gitbug.csv').open()),1)}
 ids=sorted({int(x[q]) for x in csv.DictReader((D/'pair-revisions.csv').open()) for q in ('earlier','later')},key=lambda k:(k!=168,k))
 assert len(ids)==26
 summary={}
 for k in ids:
  f=dest/(str(k)+'.local')
  if f.exists():val=json.loads(f.read_bytes())
  else:
   val=identity(rows[k]['repository'],rows[k]['fix_id'])
   if 'error' in val:
    print(k,val,flush=True)
    if val['error'] in ['403','429']:break
    continue
   save(f,(json.dumps(val,sort_keys=True)+'\n').encode())
   time.sleep(.25)
  assert val['fix']==rows[k]['fix_id']
  summary[k]=val
  print(k,len(val['parents']),flush=True)
 if set(summary)==set(ids):
  save(D/'pair-parents.json',(json.dumps(summary,sort_keys=True,indent=1)+'\n').encode())
if __name__=='__main__':main()
