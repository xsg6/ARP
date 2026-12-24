"""Inventory only. Read pinned GitBug-Java ZIP in memory. No execution or checkout."""
from pathlib import Path
import csv,hashlib,io,json,zipfile,collections,re
from datetime import datetime
ROOT=Path(__file__).resolve().parent
PIN='fe986fb7919be62c2a6f611ee16659e849646798'
SHA='7ef6249fccf7b87b424ad437918eb1fdfE5d6f1f9d7752f7dad041cea23cd714'.lower()
D4J="""jfree/jfreechart apache/commons-cli google/closure-compiler apache/commons-codec
apache/commons-collections apache/commons-compress apache/commons-csv google/gson
fasterxml/jackson-core fasterxml/jackson-databind fasterxml/jackson-dataformat-xml
apache/commons-jxpath jhy/jsoup apache/commons-lang apache/commons-math mockito/mockito
jodaorg/joda-time""".split()
def save(path,b):
 if not path.exists():
  with path.open('xb') as out:out.write(b)
 assert path.read_bytes()==b
def inventory():
 raw=(ROOT/'gitbug.local').read_bytes()
 assert hashlib.sha256(raw).hexdigest()==SHA
 z=zipfile.ZipFile(io.BytesIO(raw))
 rows=[]
 for f in sorted(z.namelist()):
  if not re.fullmatch('gitbug-java-'+PIN+r'/data/bugs/[^/]+\.json',f):continue
  for line in z.read(f).splitlines():
   if not line.strip():continue
   x=json.loads(line)
   repo=x['repository']
   assert re.fullmatch(r'[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+',repo)
   sha=x['commit_hash']
   assert re.fullmatch('[0-9a-f]{40}',sha)
   date=datetime.fromisoformat(x['commit_timestamp'].replace('Z','+00:00')).date().isoformat()
   group='shared_project' if repo.casefold() in D4J else 'pending_screen'
   rows.append((repo,sha,date,group))
 assert len({t[1] for t in rows})==len(rows)==199
 rows.sort()
 b=io.StringIO(newline='');w=csv.writer(b,lineterminator='\n')
 w.writerow(['repository','fix_id','date','stratum']);w.writerows(rows)
 roster=b.getvalue().encode()
 save(ROOT/'gitbug.csv',roster)
 counts={}
 for group in ('pending_screen','shared_project'):
  subset=[t[0] for t in rows if t[3]==group]
  counts[group]=dict(projects=len(set(subset)),defects=len(subset))
 info=dict(source='https://codeload.github.com/gitbugactions/gitbug-java/zip/'+PIN,
  commit=PIN,sha256=SHA,roster_sha256=hashlib.sha256(roster).hexdigest(),
  projects=len(set(t[0] for t in rows)),defects=len(rows),strata=counts,
  shared=sorted(set(t[0] for t in rows if t[3]=='shared_project')),
  year_counts=collections.Counter(t[2][:4] for t in rows),reproduced=0,ranked=0,
  pending=['alias and code overlap','toolchain and failure reproduction','frozen evaluation protocol','model contamination unknown'])
 save(ROOT/'gitbug.json',(json.dumps(info,sort_keys=True,indent=2)+'\n').encode())
 print(counts)
if __name__=='__main__':inventory()
