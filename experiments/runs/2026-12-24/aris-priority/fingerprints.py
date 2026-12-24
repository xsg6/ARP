"""Reference-only fingerprints, independent of candidate generation, scoring and outcomes."""
from pathlib import Path
import csv,hashlib,json,zipfile,io,re
D=Path(__file__).resolve().parent
digest=lambda b:hashlib.sha256(b).hexdigest()
def signature(x):
 return digest(json.dumps(x,ensure_ascii=True,separators=(',',':')).encode())
def normalized(line):
 return ' '.join(line.split())
def record(patch):
 # Header context and absolute line offsets do not affect equality.
 # Preserve code text, with a separate compact whitespace-normalized signature.
 chunks=[];names=[];path=None;body=None
 for s in patch.splitlines():
  if s.startswith(('diff ','index ','Index: ')):
   body=None;continue
  if s.startswith(('--- ','+++ ')):
   slot=s[4:].split('\t',1)[0].split(' ',1)[0].strip('"')
   if slot.endswith('.java'):
    path=slot.split('/')[-1].casefold();names.append(path)
   body=None;continue
  if s.startswith('@@ '):
   body=[];chunks.append(body);continue
  if body is not None and s.startswith(('+','-',' ')):body.append(s)
 raw=[];edits=[];windows=[]
 for lines in chunks:
  changed=[s for s in lines if s[:1] in ('+','-')]
  if not changed:continue
  raw.append(signature(changed))
  mod=[s[0]+normalized(s[1:]) for s in changed if s[1:].strip()]
  if mod:edits.append(signature(mod))
  window=[s[0]+normalized(s[1:]) for s in lines if s[1:].strip()]
  if mod and any(t.startswith(' ') for t in window):windows.append(signature(window))
 return dict(names=sorted(set(map(signature,names))),exact=sorted(raw),edits=sorted(edits),windows=sorted(windows))
def main():
 data=(D/'gitbug.local').read_bytes()
 config=json.loads((D/'gitbug.json').read_bytes())
 assert digest(data)==config['sha256'] and digest((D/'gitbug.csv').read_bytes())==config['roster_sha256']
 z=zipfile.ZipFile(io.BytesIO(data));out={}
 ids={r['fix_id']:r for r in csv.DictReader((D/'gitbug.csv').open(encoding='utf-8'))}
 for f in z.namelist():
  if '/data/bugs/' not in f or not f.endswith('.json'):continue
  for line in z.read(f).splitlines():
   if not line.strip():continue
   t=json.loads(line);k=t['commit_hash']
   assert k in ids and k not in out and ids[k]['repository']==t['repository']
   v=record(t['bug_patch'])
   assert v['exact'] and len(v['exact'])==len(re.findall(r'(?m)^@@ ',t['bug_patch']))
   out[k]=dict(**v,base=t['previous_commit_hash'],layer=ids[k]['stratum'])
 assert set(ids)==set(out) and len(out)==199
 result=(json.dumps(out,separators=(',',':'),sort_keys=True)+'\n').encode()
 f=D/'identity.local'
 if not f.exists():f.write_bytes(result)
 assert result==f.read_bytes()
 print(len(result),digest(result))
if __name__=='__main__':main()
