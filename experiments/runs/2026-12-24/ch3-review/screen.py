"""Flag a small set of inspectable equivalence arguments for review. Never assign labels."""
from prepare import check,save,D,P,os,collections
from trial2 import inputs
import re
check()
os.umask(0o077)
def describe(c):
 e=c['edit'];r=c['reference'];b=c['defect']
 flags=[];evidence=[]
 if len(e)==len(r)==1:
  s=e[0].strip();a=r[0].strip();context=c['regions'][0]['context']
  if b=='Cli-5' and re.fullmatch(r'if\s*\(str\s*==\s*null\)\s*\{\s*return str;\s*\}',s) and re.fullmatch(r'if\s*\(str\s*==\s*null\)\s*\{\s*return null;\s*\}',a):
   evidence.append('Confirm local str is unchanged between test and return. On the true branch str already denotes null. Otherwise both fall through.')
  if b=='Jsoup-72' and re.fullmatch(r'if\s*\(count\s*<=\s*0\)\s*return "";',s) and re.fullmatch(r'if\s*\(count\s*<\s*1\)\s*return "";',a) and re.search(r'\bint\s+count\b',str(context)):
   evidence.append('For primitive int count, count <= 0 and count < 1 select exactly the same values. Check side effects and fallthrough.')
  if b=='Jsoup-51' and s=='return Character.isLetter(c);' and a=="return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || Character.isLetter(c);":
   evidence.append('Both ASCII ranges are subsets of Character.isLetter. Check that c is a primitive local, the call resolves to java.lang.Character and all other inputs take the original predicate.')
  if re.fullmatch(r'return\s+(true|false|null|[-+]?\d+|"")\s*;',s) and not re.fullmatch(r'return\s+(true|false|null|[-+]?\d+|"")\s*;',a):flags.append('constant_instead_of_expression')
 t='\n'.join(e)
 for k,pattern in [('null_handling',r'\bnull\b'),('exception_path',r'\b(?:throw|catch|requireNonNull|Validate)\b'),('conditional',r'\bif\s*\(|\?'),('state_or_call',r'\w+\.\w+\s*(?:\(|=[^=])')]:
  if re.search(pattern,t):flags.append(k)
 return dict(case=c['case'],inspect=flags,equivalence_arguments=evidence,verdict=None)
rows=[describe(c) for cases in inputs().values() for c in cases]
assert len(rows)==209
save(P/'review-prompts.json',rows)
s=dict(reviewed_by_rules=len(rows),flags=dict(collections.Counter(f for r in rows for f in r['inspect'])),equivalence_hints=sum(bool(r['equivalence_arguments']) for r in rows),new_labels=0)
save(D/'screen.json',s);print(s)
