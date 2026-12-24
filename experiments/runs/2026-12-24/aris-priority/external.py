"""Reproducible public ascertainment audit. No raw patches or new correctness judgments exported."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,re,base64,zipfile,hashlib,json,difflib
D=Path(__file__).resolve().parent
hash256=lambda data:hashlib.sha256(data).hexdigest()
source={
 'Poracle':('UNIST-LOFT/poracle','19da701f007690c4880cc8f85977c35ebffc535c','c81c3d857868347468310c03623895a2854685d46ff72ce1a8e261ca4fc13b70','GPL-3.0 text at root'),
 'Shibboleth':('ali-ghanbari/shibboleth','4eade97fd3a5dc206dc2f781bc92640ab90e8489','614864e40848133e0f2f7fc6e247a1bc26da8ad3ee29c89a27d83b37e40ebeca','Apache-2.0 text at root'),
 'ComPass':('iSEngLab/ComPass','e140adab3870dcd5889d4ff8680f3458dec3b58a','8f61e430b660abb097d4d66b60f80735f07c62fe22715afeb45feedd2c1d5f03','no root LICENSE in inspected tree')}
def archive(filename,key):
 f=D/filename
 assert hash256(f.read_bytes())==source[key][2]
 z=zipfile.ZipFile(f);r=z.namelist()[0]
 assert r.endswith(source[key][1]+'/')
 return z,r
def edit_text(s):
 # Conservative screen only. Lines within hunks, no file timestamps or hunk offsets.
 before=[];after=[];start=False
 for line in s.decode('latin1').splitlines():
  if line.startswith(('diff ','--- ','+++ ','Index: ')):start=False;continue
  if line.startswith('@@ '):start=True;continue
  if start and line.startswith('-'):before.append(line[1:].strip())
  if start and line.startswith('+'):after.append(line[1:].strip())
 return '\n'.join(before),'\n'.join(after)
def key(b,edit):
 # Token edits may merge aliases and miss equivalent edits. Never inferred to be semantic identity.
 old,new=[re.findall(r'[A-Za-z_$0-9]+|[^\s]',x) for x in edit]
 if old==new:return None
 ops=[(old[a:b1],new[c:d]) for tag,a,b1,c,d in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if tag!='equal']
 return b,hash256(json.dumps(ops).encode())
def audit():
 split=D.parent/'reviewer-response-20261208/splits.json'
 assert hash256(split.read_bytes())=='a324ec84a7bba7d42b992c88824ddf041b99e37c83307011f572e3ee0217d77e'
 parts=json.loads(split.read_bytes())['primary']
 parts={k:set(v) for k,v in parts.items() if k.endswith('_defects')}
 assert sum(map(len,parts.values()))==len(set.union(*parts.values()))==395
 sz,sr=archive('shib.local','Shibboleth')
 cz=base64.b64decode(json.loads((D/'ccblob.local').read_bytes())['content'])
 assert hash256(cz)==source['ComPass'][2]
 ss,cc=set(),set();sbugs,cbugs=set(),set();miss=Counter()
 for f in ('info.csv','info-ext.csv'):
  for row in csv.reader(sz.read(sr+'Data Set/'+f).decode().splitlines()):
   b=row[1]+'-'+str(int(row[2]));sbugs.add(b)
   name=sr+'Data Set/'+row[4].removeprefix('./')
   if name not in sz.NameToInfo:miss['shib_unlinked']+=1;continue
   k=key(b,edit_text(sz.read(name)))
   if k:ss.add(k)
   else:miss['shib_no_signature']+=1
 for row in cz.splitlines():
  u=json.loads(row);v=u['patch_info']
  b=v['project']+'-'+str(int(v['bug_id']));cbugs.add(b)
  k=key(b,(u['buggy_code'],u['fixed_code']))
  if k:cc.add(k)
  else:miss['compass_no_signature']+=1
 z,root=archive('poracle.local','Poracle')
 mis={s[len(root):].split('/')[1] for s in z.namelist() if s.startswith(root+'mislabeled_patches/') and not s.endswith('/')}
 assert mis=={'Patch7','Patch26','Patch54','Patch192'}
 vals=defaultdict(list);ids=set();auto=[];dev=[];witness=set();raw=Counter();auto_ids=set()
 for f in sorted(z.namelist()):
  if not re.fullmatch(re.escape(root)+r'configs/[^/]+\.json',f):continue
  u=json.loads(z.read(f));pid=u['ID'];assert pid not in ids;ids.add(pid)
  b=u['project']+'-'+str(int(u['bug_id']))
  y=u['correctness']
  assert y in ('Correct','Incorrect')
  patch=z.read(root+'patches/'+pid)
  raw[y]+=1;k=key(b,edit_text(patch))
  if u['tool'].casefold()=='developer':
   dev.append(b);continue
  auto.append((b,y));auto_ids.add((b,hash256(patch)))
  if pid in mis:
   witness.add(pid);assert y=='Incorrect'
  if k:vals[k].append((y,pid in mis))
  else:miss['poracle_apr_no_signature']+=1
 assert witness==mis and len(ids)==536 and len(dev)==78
 bugs=set(x[0] for x in auto)
 conflicts={k for k,v in vals.items() if len(set(q[0] for q in v))!=1}
 disputes={k for k,v in vals.items() if any(q[1] for q in v)}
 clean=set(vals)-conflicts-disputes
 def stats(keys):
  g=defaultdict(set);counts=Counter()
  for k in keys:
   b=k[0];y=vals[k][0][0];g[b].add(y);counts[y]+=1
  return dict(groups=len(keys),defects=len(g),mixed=sum(len(x)>1 for x in g.values()),labels=counts)
 out=dict(sources=source,dev_refs=len(dev),configs=len(ids),raw_labels=raw,apr_records=len(auto),
  apr_unique_raw_per_defect=len(auto_ids),apr_labels=Counter(y for b,y in auto),apr_defects=len(bugs),
  token_groups=len(vals),conflicting_groups=len(conflicts),witness_ids=sorted(witness),witness_groups=len(disputes),
  groups_after_quarantine=stats(clean),same_defect_edits_shibboleth=len(clean&ss),same_defect_edits_compass=len(clean&cc),
  groups_not_matched_to_either=stats(clean-cc-ss),defects_in_shibboleth=len(bugs&sbugs),
  defects_in_compass=len(bugs&cbugs),defects_in_old_split={k:len(bugs&v) for k,v in parts.items()},
  defects_outside_old_split=len(bugs-set.union(*parts.values())),unusable=miss,independent_labels_added=0,
  caveat='No new independent units inferred. Screen only. Token equality and absence are not conclusive. No verdict used as ground truth.')
 return out
if __name__=='__main__':
 out=audit();data=(json.dumps(out,sort_keys=True,indent=2)+'\n').encode()
 f=D/'source-audit.json'
 if not f.exists():f.write_bytes(data)
 assert f.read_bytes()==data
 print({k:v for k,v in out.items() if k not in ['sources','caveat']})
