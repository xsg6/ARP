"""Fixed interface probes. Exceptions compared by class only. No positive labels."""
PROBES={}
def build(b,package,values,statement):
 PROBES[b]=(package+'.Probe', 'package '+package+''';
public final class Probe {
 public static void main(String[] args) {
  StringBuilder buf=new StringBuilder();
  for(String s : new String[]{'''+values+'''}) {
    try { Object v;
    '''+statement+'''
    buf.append(v==null?"null":"value("+v.toString()+")");
    } catch(Exception e) {buf.append("exception("+e.getClass().getName()+")");}
    buf.append("|");
  }
  System.out.println("OBS="+buf);
 }
}''')
basic=r'null,""," ","\t"," a ","a","b-c"'
build('Jsoup-85','org.jsoup.nodes',basic,'Attribute a=new Attribute(s,"x"); v=a.getKey()+"/"+a.getValue();')
build('Jsoup-88','org.jsoup.nodes',basic,'v=new Attribute("a",s).getValue();')
build('Jsoup-51','org.jsoup.parser',basic+',"#","2","Z","é","汉","Ω","\\u00a0"','v=new CharacterReader(s).matchesLetter();')
build('Cli-5','org.apache.commons.cli',basic+',"-","--","-x","--q","---z"','v=Util.stripLeadingHyphens(s);')
build('Cli-40','org.apache.commons.cli','"0","1","2"','Class t=s.equals("0")?Integer.class:(s.equals("1")?String.class:null); v=TypeHandler.createValue("x",t);')
build('Compress-44','org.apache.commons.compress.utils','"00","01","10","11"', '''
 java.util.zip.Checksum c=s.charAt(0)=='0'?null:new java.util.zip.CRC32();
 java.io.InputStream i=s.charAt(1)=='0'?null:new java.io.ByteArrayInputStream(new byte[]{1});
 new ChecksumCalculatingInputStream(c,i);
 v="accepted";''')
build('Jsoup-40','org.jsoup.nodes',basic,'v=new DocumentType(s,"","","").outerHtml();')
build('Jsoup-41','org.jsoup.nodes','"p","span","p id=x"','Node n=org.jsoup.Jsoup.parse("<p></p>").select("p").first(); Node m=org.jsoup.Jsoup.parse("<"+s+"></"+s.split(" ")[0]+">").body().child(0); v=n.equals(m)+"/"+n.equals(n);')
build('Jsoup-20','org.jsoup',r'"<p>text</p>","\ufeff<p>text</p>","<p>a\ufeffb</p>"','v=Jsoup.parse(new java.io.ByteArrayInputStream(s.getBytes("UTF-8")),null,"").body().text();')
PROBES['JacksonDatabind-16']=('com.fasterxml.jackson.databind.introspect.Probe','''package com.fasterxml.jackson.databind.introspect;
@Deprecated public class Probe {
 public static void main(String[] args) {
  AnnotationMap m=new AnnotationMap();
  Deprecated d=Probe.class.getAnnotation(Deprecated.class);
  System.out.println("OBS="+m._add(d)+":"+m._add(d));
 }
}''')
MARKER='''import org.junit.runner.*;
import org.junit.runner.notification.Failure;
public class Marker {
 public static void main(String[] a) throws Exception {
  Result r=new JUnitCore().run(Request.method(Class.forName(a[0]),a[1]));
  if(r.getRunCount()!=1 || r.getIgnoreCount()!=0 || r.getFailureCount()>1) {System.out.println("RESULT=skip"); return;}
  if(r.wasSuccessful()) {System.out.println("RESULT=pass"); return;}
  Failure f=r.getFailures().get(0);
  Throwable e=f.getException();
  if(!a[1].equals(f.getDescription().getMethodName()) || e instanceof LinkageError || e instanceof VirtualMachineError) {
   System.out.println("RESULT=error"); return;
  }
  System.out.println("RESULT=fail:"+e.getClass().getName());
 }
}'''
