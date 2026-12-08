from pathlib import Path
import datetime,hashlib,json,os,subprocess
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
def read(p):return json.loads(Path(p).read_bytes())
def json_scalar(value):
 if type(value).__module__.startswith('numpy') and hasattr(value,'item'):
  return value.item()
 raise TypeError('Unsupported JSON value: '+type(value).__name__)

def save(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);q=p.with_suffix(p.suffix+'.partial');q.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False,default=json_scalar)+'\n');q.replace(p)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows():return [json.loads(s) for s in (ROOT/'manifest.jsonl').read_text().splitlines()]
def inventory():
 out=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.free','--format=csv,noheader,nounits'],text=True)
 return [dict(index=int(a.strip()),uuid=b.strip(),free=int(c.strip())) for a,b,c in (s.split(',') for s in out.splitlines())]
def select_training_gpu():
 devices=inventory();best=max(devices,key=lambda x:x['free']);assert best['free']>=1800,'No GPU has room for the lightweight scoring head'
 os.environ['CUDA_VISIBLE_DEVICES']=best['uuid'];return best
def verify_frozen():
 for n,h in read(ROOT/'frozen.json')['files'].items():assert sha(ROOT/n)==h,n
