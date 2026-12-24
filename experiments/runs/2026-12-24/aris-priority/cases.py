"""Additional hand-authored API inputs, never executing externally supplied data."""
import json
P={}
def put(b,package,values,statement,decl=''):
 cls=package+'.Probe'
 code='package '+package+''';
import java.io.*;
import java.util.*;
public class Probe {
'''+decl+'''
 public static void main(String[] args) {
  StringBuilder buf=new StringBuilder();
  for(String s:new String[]{'''+','.join(json.dumps(v) for v in values)+'''}) {
   try {
    Object v=null;
    '''+statement+'''
    String y=(v==null?"NULL":"V:"+String.valueOf(v));
    buf.append(Base64.getEncoder().encodeToString(y.getBytes("UTF-8")));
   } catch(Exception ex) {
    Throwable t=ex instanceof java.lang.reflect.InvocationTargetException && ex.getCause()!=null?ex.getCause():ex;
    buf.append("EX:").append(t.getClass().getName());
   }
   buf.append('|');
  }
  System.out.println("OBS="+buf);
 }
}'''
 P[b]=cls,code
js='org.jsoup';jp=js+'.parser';cl='org.apache.commons.cli';ac='org.apache.commons.compress.archivers.'
db='com.fasterxml.jackson.databind'
put('JacksonDatabind-58',db,['{}','{"message":"z"}','{"cause":null}','{"cause":{"message":"m"}}','{"tag":"x"}','{"cause":{},"tag":"z"}'],'''
 ObjectMapper o=new ObjectMapper();
 o.setVisibility(com.fasterxml.jackson.annotation.PropertyAccessor.FIELD,com.fasterxml.jackson.annotation.JsonAutoDetect.Visibility.ANY);
 Problem e=o.readValue(s,Problem.class);
 v=e.getMessage()+"/"+(e.getCause()==null?"no-cause":e.getCause().getMessage())+"/"+e.tag;
''','public static class Problem extends Exception { public String tag; public Problem(){} public Problem(String m){super(m);} }')
put('JacksonDatabind-90',db,['[]','["x"]','["a","b"]','[null]','{}','"z"'],'''
 Entry e=new ObjectMapper().readValue(s,Entry.class);v=Arrays.toString(e.val);
''','public static class Entry {public final String[] val; @com.fasterxml.jackson.annotation.JsonCreator public Entry(String[] a){val=a;} }')
put('JacksonDatabind-70',db,['{}','{"a":"x"}','{"A":"a","B":2}','{"b":9}','{"child":{}}'],'''
 ObjectMapper m=new ObjectMapper().enable(MapperFeature.ACCEPT_CASE_INSENSITIVE_PROPERTIES);
 Box x=m.readValue(s,Box.class); v=x.a+"/"+(x.child==null?"null":x.child.b);
''','public static class Box {public String a; @com.fasterxml.jackson.annotation.JsonUnwrapped public Inner child;} public static class Inner{ public int b;}')
put('JacksonDatabind-71',db,['{}','{"k":2}','{"":3,"xx":5}'],'''
 Map<CharSequence,Integer> x=new ObjectMapper().readValue(s,new com.fasterxml.jackson.core.type.TypeReference<TreeMap<CharSequence,Integer>>(){});v=x;
''')
put('JacksonDatabind-83',db,['""','"0"','"bad-uuid"','"00000000-0000-0000-0000-000000000000"','null'], 'v=new ObjectMapper().readValue(s,java.util.UUID.class);')
put('JacksonDatabind-8',db,['""','"xyz"','"4"','4','null'], 'v=new ObjectMapper().readValue(s,StringBuilder.class);')
put('JacksonDatabind-12',db,['{}','{"x":3}','{"a":null,"b":"test"}'],'''
 v=new ObjectMapper().readValue(s,new com.fasterxml.jackson.core.type.TypeReference<TreeMap<String,Object>>(){});
''')
put('JacksonDatabind-34',db,['int','decimal','double'],'''
 ObjectMapper m=new ObjectMapper();
 m.acceptJsonFormatVisitor(s.equals("int")?Integer.class:s.equals("double")?Double.class:java.math.BigDecimal.class,new com.fasterxml.jackson.databind.jsonFormatVisitors.JsonFormatVisitorWrapper.Base(){
 public com.fasterxml.jackson.databind.jsonFormatVisitors.JsonNumberFormatVisitor expectNumberFormat(JavaType t){
  buf.append("num"); return new com.fasterxml.jackson.databind.jsonFormatVisitors.JsonNumberFormatVisitor.Base(){
  public void numberType(com.fasterxml.jackson.core.JsonParser.NumberType n){buf.append(n.name());}};}
 });
 v="done";
''')
put('JacksonDatabind-93',db,['{}','{"id":"a"}','null'], 'v=new ObjectMapper().readValue(s,TreeMap.class);')
put('Cli-37',cl,['-last','-l','-lx','--last','-last=5','-','-q','--'],'''
 Options opts=new Options(); opts.addOption("f",true,"input");opts.addOption("l","last",false,"end");
 CommandLine res=new DefaultParser().parse(opts,new String[]{"-f",s});v=res.getOptionValue("f")+"/"+res.hasOption("l")+"/"+Arrays.toString(res.getArgs());
''')
for b in ('Cli-17','Cli-19'):
 put(b,cl,['-a','-az','-abq','-za','--','-','a','--bad'],'''
 Options o=new Options();o.addOption("a",false,"first");o.addOption("b",false,"second");
 CommandLine r=new PosixParser().parse(o,new String[]{s,"-b"},true);
 v=r.hasOption("a")+"/"+r.hasOption("b")+"/"+Arrays.toString(r.getArgs());
''')
for b in ['Cli-8','Cli-32']:
 put(b,cl,['a', 'abc def ghi','12345678901234567890','12345678 12345678 9','a\nb c','word\tword plus more'],'''
 StringWriter out=new StringWriter();new HelpFormatter().printWrapped(new PrintWriter(out),8,1,s);v=out.toString();''')
put('Cli-11',cl,['','name','x y'],'''
 Options o=new Options();Option a=new Option("f",true,"file");a.setArgName(s);o.addOption(a);
 StringWriter w=new StringWriter();new HelpFormatter().printUsage(new PrintWriter(w),60,"app",o);v=w.toString();''')
put('Compress-7',ac+'tar',['','z','a±b','±ÿ','™','ab\u0000cd'],'''
 byte[] b=s.getBytes("ISO-8859-1");v=TarUtils.parseName(b,0,b.length);''')
for b in ['Compress-27','Compress-31']:
 put(b,ac+'tar',['00','  ',' \u0000','\u0000\u0000','01 ',' 07\u0000',' 8 ','77','00 0','  0000  '],'''
 byte[] b=s.getBytes("US-ASCII");v=TarUtils.parseOctal(b,0,b.length);''')
put('Compress-38',ac+'tar',['a','a/','a/b/'],'''
 v=new TarArchiveEntry(s,(byte)'x').isDirectory()+"/"+new TarArchiveEntry(s,(byte)'0').isDirectory();''')
put('Compress-13',ac+'zip',['a','a\\b','dir/','ä\\','a/b\\c'], 'v=new ZipArchiveEntry(s).getName();')
put('Compress-34',ac+'zip',['0','1','255','65536'],'''
 X7875_NewUnix a=new X7875_NewUnix();a.setUID(Long.parseLong(s));a.setGID(1);byte[] data=a.getLocalFileDataData();
 X7875_NewUnix z=new X7875_NewUnix();z.parseFromLocalFileData(data,0,data.length);v=z.getUID()+"/"+z.getGID()+"/"+Arrays.toString(z.getCentralDirectoryData());''')
put('Compress-23','org.apache.commons.compress.archivers.sevenz',['0','1','127','128','255'],'''
 Class<?> cc=Class.forName("org.apache.commons.compress.archivers.sevenz.Coder");
 java.lang.reflect.Constructor<?> ctor=cc.getDeclaredConstructor();ctor.setAccessible(true);
 Object coder=ctor.newInstance();java.lang.reflect.Field props=cc.getDeclaredField("properties");props.setAccessible(true);
 props.set(coder,new byte[]{93,0,0,(byte)Integer.parseInt(s),0});
 Class<?> dec=Class.forName("org.apache.commons.compress.archivers.sevenz.Coders$LZMADecoder");
 java.lang.reflect.Constructor<?> dc=dec.getDeclaredConstructor();dc.setAccessible(true);Object obj=dc.newInstance();
 for(java.lang.reflect.Method f:dec.getDeclaredMethods()) if(f.getName().equals("decode") && f.getParameterTypes().length==3){
   f.setAccessible(true); f.invoke(obj,new ByteArrayInputStream(new byte[8]),coder,null);v="decoded";}
''')
def html(b,vals,ret):
 put(b,js,vals,'org.jsoup.nodes.Document d=Jsoup.parse(s);d.outputSettings().prettyPrint(false);v='+ret+';')
html('Jsoup-45',['<table><th>a<th>b','<table><td>x<th>y','<table><tr><th>1</th><td>2</td>','<th>x</th>','<table><th><p>a</p><td>b'],'d.body().html()')
html('Jsoup-17',['<p>a\u0000b</p>','<a href="x\u0000y">z</a>','a\u0000','<title>\u0000</title>','<p>0','<p>\ufffd'],'d.outerHtml()')
html('Jsoup-6',['<p>&#36;','<p>&#92;','<p>$1 &amp;','<p>&#x24;1','<p>&#92;abc'],'d.body().text()')
html('Jsoup-24',['<script><!--"a"--></script><p>b','<script><!--foo\\\'--></script>','<script><!--a="-->"--></script>'],'d.outerHtml()')
html('Jsoup-64',['<style/>text<p>x','<style />a{}</style>ok','<br/>x','<style></style>text'],'d.outerHtml()')
html('Jsoup-75',['<input checked>','<input checked="checked">','<input checked="">','<input foo="">','<input value="a">'],'d.body().html()')
html('Jsoup-70',['<pre>'+'<span>'*i+'a    b\nc'+'</span>'*i+'</pre>' for i in (0,1,2,4,5,6,8,12)]+['<p>a   b</p>'],'d.body().text()')
put('Jsoup-34',jp,['a','abc','abab','aaaax','012345678','abababa'],'''
 CharacterReader r=new CharacterReader(s);v=r.nextIndexOf("ababa")+"/"+r.nextIndexOf("123456789012");''')
put('Jsoup-72',jp,['','a','a&b','&','abc','abc&def'],'''
 CharacterReader c=new CharacterReader(s);v=c.consumeTo('&')+"/"+c.consumeTo('z');''')
put('Jsoup-48','org.jsoup.helper',['a','a,b','a,b,c','a,,c'],'''
 Class<?> c=Class.forName("org.jsoup.helper.HttpConnection$Response");java.lang.reflect.Constructor<?> ctor=c.getDeclaredConstructor();ctor.setAccessible(true);Object o=ctor.newInstance();
 Map<String,List<String>> map=new HashMap<>();map.put("Cache-Control",Arrays.asList(s.split(",")));
 for (java.lang.reflect.Method f:c.getDeclaredMethods()) if(f.getParameterTypes().length==1 && f.getParameterTypes()[0]==Map.class && f.getName().toLowerCase().contains("header")){
  f.setAccessible(true);f.invoke(o,map);v=((org.jsoup.Connection.Response)o).header("Cache-Control");}
''')
xp='org.apache.commons.jxpath'
for b in ['JxPath-16','JxPath-12','JxPath-22']:
 put(b,xp,['//a/following::node()','//c/preceding::node()','//*','//b','//text()','//a/@z'],'''
 javax.xml.parsers.DocumentBuilderFactory f=javax.xml.parsers.DocumentBuilderFactory.newInstance();f.setNamespaceAware(true);
 String xml="<x xmlns='urn:t'><a xmlns='' z='1'/>text<!-- cm --><b xmlns=''/><c xmlns=''/></x>";
 Object x=f.newDocumentBuilder().parse(new ByteArrayInputStream(xml.getBytes("UTF-8")));
 JXPathContext context=JXPathContext.newContext(x);StringBuilder ans=new StringBuilder();
 Iterator it=context.iteratePointers(s);int n=0;while(it.hasNext() && n++<24)ans.append(((Pointer)it.next()).asPath()).append(";");
 v=ans.toString();
''')
for b in ['JxPath-5','JxPath-8','JxPath-20','JxPath-21']:
 put(b,xp,['0 div 0 < 0','0 div 0 > 0','0 div 0 >= 0','$a + $b <= $c','$a + $b > $c','map/b != map/a','map/b = map/a','count($a | $b)','count(map/a | $a)'],'''
 Map<String,Object> obj=new TreeMap<>();obj.put("map",new TreeMap<String,Object>());
 JXPathContext ctx=JXPathContext.newContext(obj);
 ctx.getVariables().declareVariable("a",1);ctx.getVariables().declareVariable("b",2);ctx.getVariables().declareVariable("c",new int[]{1,2,3,4});
 v=ctx.getValue(s);
''')
