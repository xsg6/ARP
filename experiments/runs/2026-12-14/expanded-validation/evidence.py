from shared import *
import audit_bytecode as ab
from types import SimpleNamespace
BASEAUD=X/'annotations'
JAR=HOME/'tools/asm/asm-9.7.1.jar'
PROBES={
'Csv-6':"""import java.io.*; import java.util.*; import org.apache.commons.csv.*;
public class Probe {
 public static void main(String[] argv) throws Exception {
  CSVParser p=CSVFormat.DEFAULT.withHeader("A","B","C").parse(new StringReader("a,b\\n"));
  CSVRecord r=p.iterator().next();
  System.out.println(new TreeMap<String,String>(r.toMap()));
  p.close();
 }
}""",
'Lang-39':"""import org.apache.commons.lang3.StringUtils;
public class Probe {
 public static void main(String[] argv) {
  try {System.out.println(StringUtils.replaceEach("abc",new String[]{null,"b"},new String[]{"ignored","x"}));}
  catch(NullPointerException ex) {System.out.println("NPE");}
 }
}"""}
EXPECT={'Csv-6':'{A=a, B=b}','Lang-39':'axc'}
def setup(root):
    dirs(root,'work','reference-localized','candidate','labels','probes')
    args=SimpleNamespace(output=root,jar=JAR,timeout=300,normalizer_sha256=hashlib.sha256(ab.JAVA.encode()+JAR.read_bytes()).hexdigest())
    source=root/'BytecodeAudit.java'
    if not (root/'BytecodeAudit.class').exists():
        source.write_text(ab.JAVA)
        checked(['javac','-cp',JAR,source],root,root/'javac.log')
    return args
def probe(c,root,role):
    b=c['defect'];k=c['id'] if role=='candidate' else b+'-'+role
    folder=root/'probes'/k;dest=folder/'result.json'
    if dest.exists():return read(dest)
    folder.mkdir(exist_ok=True,parents=True)
    try:
        with tempfile.TemporaryDirectory(dir=root/'work') as t:
            d=Path(t);repo=d/'checkout';exe=c['executable']
            checked(fs.checkout_command(exe,c,'f' if role=='fixed' else 'b',repo),d,folder/'checkout.log')
            if role=='candidate':fs.apply_edits(repo,c)
            checked([exe,'compile'],repo,folder/'build.log')
            cp=checked([exe,'export','-p','cp.test'],repo,folder/'classpath.log').strip().splitlines()[-1]
            j=folder/'Probe.java';j.write_text(PROBES[b])
            checked(['javac','-cp',cp,'-d',d,j],repo,folder/'javac.log',60)
            out=checked(['java','-cp',str(d)+os.pathsep+cp,'Probe'],repo,folder/'exec.log',30).strip().splitlines()[-1]
            res=dict(status='ok',observed=out,expected=EXPECT[b],program=digest(PROBES[b]))
    except (ValueError,OSError,IndexError) as err:res=dict(status='error',error=str(err))
    save(dest,res);return res
def verdict(c,refs,args,existing=None,use_probe=False):
    b=c['defect'];cid=c['id'];root=args.output
    out=dict(id=cid,defect=b,correct=None,basis='unresolved',reference_sha=digest(json.dumps(refs)),candidate_sha=digest(json.dumps(c['replacements'])))
    if exact(c,refs):out.update(correct=1,basis='passing_exact_reference');return out
    if use_probe and b in PROBES:
        fixed=probe(c,root,'fixed');cand=probe(c,root,'candidate')
        out.update(fixed_probe=fixed,candidate_probe=cand)
        if fixed.get('observed')==EXPECT[b] and cand['status']=='ok' and cand['observed']!=EXPECT[b]:
            out.update(correct=0,basis='reproducible_counterexample');return out
    if existing is not None and existing.get('candidate_manifest',{}).get('status')=='complete' and existing['fixed_manifest']['status']=='complete' and existing['fixed_manifest']['normalizer_sha256']==args.normalizer_sha256:
        a=existing['fixed_manifest'];z=existing['candidate_manifest'];out['reused_manifest']=True
    else:
        a=ab.inventory(dict(c,replacements=refs),'reference-localized',args)
        z=ab.inventory(c,'candidate',args) if a['status']=='complete' else {}
    out.update(fixed_manifest=a.get('bytecode_manifest_sha256'),candidate_manifest=z.get('bytecode_manifest_sha256'))
    if out['fixed_manifest'] and out['candidate_manifest']==out['fixed_manifest']:
        out.update(correct=1,basis='normalized_compiled_artifacts_match')
    elif not out['fixed_manifest'] or not out['candidate_manifest']:out['audit_issue']='manifest_incomplete'
    if use_probe and b in PROBES and out.get('correct')==1 and out['fixed_probe'].get('observed')!=out['candidate_probe'].get('observed'):
        out.update(correct=None,basis='probe_needs_review')
    return out
def main():
    keeper=lock('annotations');args=setup(BASEAUD)
    known={x['id']:x for x in lines(POOL/'bytecode-audit/evidence.jsonl')}
    work=[]
    for origin in ['historical']+GEN:
        root=POOL if origin=='historical' else NEW
        file=D/'historical.jsonl' if origin=='historical' else NEW/origin/'pool.jsonl'
        for r in lines(file):
            if r['status']=='passed' and r['correct'] is None:
                work.append((origin,r))
    work.sort(key=lambda t:(t[1]['defect'] not in PROBES,t[0]!='historical',t[1]['defect'],t[1]['id']))
    assert len(work)==148
    rows=[]
    for origin,r in work:
        b=r['defect'];cid=r['id'];path=BASEAUD/'labels'/(origin+'-'+cid+'.json')
        if not path.exists():
            spool=POOL/'candidate-spool' if origin=='historical' else NEW/origin/'spool'
            refroot=POOL if origin=='historical' else NEW
            c=read(spool/(cid+'.json'))
            assert c['id']==cid and c['defect']==b
            ref=read(refroot/'references'/(b+'.json'))['replacements']
            result=verdict(c,ref,args,known.get(cid) if origin=='historical' else None,True)
            result.update(source=origin,part=r.get('part','development'),previous=None,annotation_kind='automatic_evidence',utc=now())
            save(path,result)
        rows.append(read(path))
        stats=dict(utc=now(),total=len(work),reviewed=len(rows),positive=sum(x['correct']==1 for x in rows),negative=sum(x['correct']==0 for x in rows),unresolved=sum(x['correct'] is None for x in rows),issues=sum(bool(x.get('audit_issue')) for x in rows),basis=collections.Counter(x['basis'] for x in rows))
        save(BASEAUD/'progress.json',stats)
        jsonl(BASEAUD/'evidence.jsonl',rows)
    log('annotations_complete',stats=stats)
if __name__=='__main__':main()
