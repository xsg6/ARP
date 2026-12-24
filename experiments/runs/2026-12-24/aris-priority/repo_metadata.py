"""Read-only public project metadata. Do not fetch or execute source code."""
from pathlib import Path
import csv,json,re,subprocess,datetime,time
from eligibility import save
D=Path(__file__).resolve().parent
def query(slug):
 assert re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',slug)
 url='https://api.github.com/repos/'+slug
 import tempfile
 with tempfile.TemporaryDirectory(dir=D/'metadata-cache') as temp:
  dest=Path(temp)/'repo.json';headers=Path(temp)/'headers'
  p=subprocess.run(['curl.exe','--location','--silent','--show-error','--fail','--connect-timeout','12','--max-time','25',
    '--max-redirs','3','--dump-header',str(headers),'-o',str(dest),url],capture_output=True,timeout=31)
  statuses=re.findall(rb'(?m)^HTTP/[^ ]+ ([0-9]{3})',headers.read_bytes()) if headers.exists() else []
  if p.returncode:
   return {'status':statuses[-1].decode() if p.returncode==22 and statuses else 'curl_'+str(p.returncode)}
  value=json.loads(dest.read_bytes())
 assert value['private'] is False
 pick=lambda m:dict(id=str(m['id']),current=m['full_name']) if m else None
 return dict(**pick(value),status='ok',fork=value['fork'],archived=value['archived'],
  parent=pick(value.get('parent')),source=pick(value.get('source')))
def main():
 names=sorted(set(t['repository'] for t in csv.DictReader((D/'gitbug.csv').open(encoding='utf8'))))
 assert len(names)==55
 out=D/'metadata-cache';out.mkdir(exist_ok=True)
 for i,name in enumerate(names):
  dst=out/('%02d.local'%i)
  if dst.exists():
   assert json.loads(dst.read_bytes())['requested']==name
   continue
  row=query(name)
  print(i,row['status'],flush=True)
  if row['status'] in ['403','429','curl_43']:break
  if row['status']=='ok':
   row['requested']=name
   save(dst,(json.dumps(row,sort_keys=True)+'\n').encode())
  time.sleep(.25)
if __name__=='__main__':main()
