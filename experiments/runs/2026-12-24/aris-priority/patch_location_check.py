"""Cross-check each accepted diff with a second parser, then join records by sorted location."""
from patch_locations import D,rows,locate,hash256,key,edit_text,emit,source
from itertools import groupby
from collections import Counter,defaultdict
import json,re,base64
def second(raw):
 norm=raw.replace(b'\r\n',b'\n')
 names=re.findall(rb'^--- [^\n]*?(/(?:org|com)/[A-Za-z0-9_.$/-]+\.java)(?=[\t \n]|$)',norm,re.M)
 files=re.split(rb'^--- [^\n]+\n\+\+\+ [^\n]+\n',norm,flags=re.M)[1:]
 assert len(names)==len(files)>0
 blocks=[]
 for path,part in zip(names,files):
  for chunk in re.split(rb'^@@ -',part,flags=re.M)[1:]:
   meta,_,body=chunk.partition(b'\n')
   a,b=meta.split(b' @@')[0].split(b' +')
   start=int(a.split(b',')[0]);left=int(a.split(b',')[1]) if b',' in a else 1
   right=int(b.split(b',')[1]) if b',' in b else 1
   line=start+(left==0);mark=line;old=new=0
   for context,segment in groupby(body.split(b'\n'),key=lambda x:x[:1] not in (b'+',b'-')):
    v=list(segment)
    if context:
     count=sum(z.startswith(b' ') for z in v)
     old+=count;new+=count;line+=count
    else:
     x=tuple(z[1:] for z in v if z.startswith(b'-'))
     y=tuple(z[1:] for z in v if z.startswith(b'+'))
     if x!=y:blocks.append((path,line,x,y))
     line+=len(x);old+=len(x);new+=len(y)
   assert (old,new)==(left,right) and line==mark+left
 return tuple(sorted(blocks))
def run():
 prior=json.loads((D/'patch-locations.json').read_bytes())
 assert prior['program']==hash256((D/'patch_locations.py').read_bytes())
 assert prior['source']==hash256((D/'source-audit.json').read_bytes())
 bad=set();groups=defaultdict(set);all_s=set();all_c=set()
 accepted=[];errors=Counter();seen=Counter()
 cc=base64.b64decode(json.loads((D/'ccblob.local').read_bytes())['content'])
 assert hash256(cc)==source['ComPass'][2]
 for z in map(json.loads,cc.splitlines()):
  q=z['patch_info']
  all_c.add(key('%s-%d'%(q['project'],int(q['bug_id'])),(z['buggy_code'],z['fixed_code'])))
 for a,name,b,y,raw in rows():
  t=key(b,edit_text(raw))
  if a=='p':
   groups[t].add(y)
   if name in ('Patch7','Patch26','Patch54','Patch192'):bad.add(t)
  else:all_s.add(t)
  try:anchor=locate(raw)
  except ValueError as e:errors[a+'_'+str(e)]+=1;continue
  again=second(raw);assert again and again==anchor
  seen[a]+=1
  accepted.append(((b,again),a,name,y,t))
 bad.update(k for k,ys in groups.items() if len(ys)>1)
 assert len(bad)==5
 good=set(groups)-bad
 assert (len(good),len(good&all_s),len(good&all_c),len(good-all_s-all_c))==(337,140,123,177)
 n=Counter();mix=defaultdict(lambda:defaultdict(set));collisions=[];labels=defaultdict(Counter)
 for loc,vals in groupby(sorted(accepted,key=lambda row:row[0]),key=lambda row:row[0]):
  rows_here=list(vals);p=[x for x in rows_here if x[1]=='p'];s=[x for x in rows_here if x[1]=='s']
  if p:n['p']+=1
  if s:n['s']+=1
  if p and s:n['matched']+=1
  for a,entries in [('p',p),('s',s)]:
   if len({row[3] for row in entries})>1:n['inconsistent_'+a]+=1
  if not p or any(t in bad for _,_,_,_,t in p):continue
  if len({v[3] for v in rows_here})>1:
   collisions.append(dict(defect=loc[0],sources=[dict(dataset=a,ref=k,label=y) for _,a,k,y,_ in rows_here]))
   continue
  tags=['consistent','matched' if s else 'not_matched']
  if not s and all(x[4] not in all_s and x[4] not in all_c for x in p):tags.append('neither_screen_matches')
  for tag in tags:
   labels[tag][p[0][3]]+=1;mix[tag][loc[0]].add(p[0][3])
 assert all(n[k]==v for k,v in prior['all_keys'].items())
 assert errors==prior['unparsed'] and len(collisions)==prior['conflicts_on_clean']
 for tag,g in mix.items():
  assert prior[tag]==dict(groups=sum(labels[tag].values()),defects=len(g),labels=labels[tag],mixed=sum(len(v)==2 for v in g.values()))
 assert len(mix)==4
 return dict(checker=hash256((D/'patch_location_check.py').read_bytes()),result=hash256((D/'patch-locations.json').read_bytes()),
    parsed_twice=seen,excluded=sum(errors.values()),reconciled_buckets=sorted(mix),conflict_index=collisions,
    notes='p = Poracle config ID. s = Shibboleth file and zero-based record number. Both source statements retained. No adjudication.')
if __name__=='__main__':emit('patch-location-check.json',run())
