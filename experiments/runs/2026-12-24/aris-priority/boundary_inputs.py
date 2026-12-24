"""New API boundary cases for the complete set of remaining eligible edits.
Fixed by defect only. Synthetic, in-memory values. No model, file or ranking data."""
from cases import put,P
PROBES={};COUNT={}
def add(b,package,values,body,decl=''):
 assert len(set(values))==len(values) and b not in COUNT
 put(b,package,values,body,decl)
 PROBES[b]=P[b];COUNT[b]=len(values)
db='com.fasterxml.jackson.databind'
add('JacksonDatabind-58',db,[
 '{"message":"m","cause":{"message":"n"}}',
 '{"cause":{"message":"c"},"message":"p"}',
 '{"message":"a","cause":null}',
 '{"cause":{"message":"b","cause":null}}',
 '{"message":"abc"}','{"cause":{}}','{}'],'''
 ObjectMapper m=new ObjectMapper();
 Ignored a=m.readValue(s,Ignored.class);
 v=a.getMessage()+"/"+(a.getCause()==null?"none":a.getCause().getMessage());
''','''
 @com.fasterxml.jackson.annotation.JsonIgnoreProperties({"cause"})
 public static class Ignored extends Exception {
  public Ignored(){super();}
  public Ignored(String m){super(m);}
 }
''')
add('JacksonDatabind-83',db,['"not-a-number"','" "','"1.5x"','"123"','"-3"','"n/a"'],'''
 ObjectMapper m=new ObjectMapper();
 final int[] seen={0};
 m.addHandler(new com.fasterxml.jackson.databind.deser.DeserializationProblemHandler(){
  public Object handleWeirdStringValue(DeserializationContext c,Class<?> type,String value,String message) throws IOException {
   seen[0]++;return Integer.valueOf(17);
  }
 });
 v=m.readValue(s,Integer.class)+"/"+seen[0];
''')
add('Cli-8','org.apache.commons.cli',[
 'a\nb','\nleading','line\n','x\n\ny','ab cd\n  ef gh','ab cd\r\nef gh','  12 34 56',
 '1 2\t3 4','12345\n67890','abcd  efgh  ijkl','x   \n  y','one\n   two\n three','1    1    1'],
 '''
 StringWriter sw=new StringWriter();PrintWriter p=new PrintWriter(sw);
 new HelpFormatter().printWrapped(p,5,2,s);p.flush();v=sw.toString();
''')
add('Jsoup-20','org.jsoup',['\ufeffa','\ufeff<html><body>abc</body></html>',
 '\ufeff<meta charset="UTF-8"><p>x','\ufeff\ufeffabc','\ufeff<title>z</title>hello',
 '\ufeff<html><head><meta http-equiv="content-type" content="text/html; charset=utf-8"></head><body>x</body></html>',
 'x\ufeffz','\ufeff'],'''
 byte[] bytes=s.getBytes("UTF-8");
 org.jsoup.nodes.Document doc=Jsoup.parse(new ByteArrayInputStream(bytes),"UTF-8","");
 v=doc.outerHtml()+"/"+doc.body().text();
''')
add('Jsoup-24','org.jsoup',[
 '<script><!-- unpaired " comment -->\n</script><i>tail</i>',
 "<script><!-- don't -->\n</script><p>ok",
 '<script><!-- \\' + '"' + ' -->\n</script><div>after</div>',
 '<script type="text/javascript">\n<!--\n// "quote\n//-->\n</script>after',
 '<script><!-- a = "str"; // -->\n</script><b>t</b>',
 '<script>/* unmatched " */</script>tail','<script>// unmatched \'\n</script>tail',
 '<script><!-- " -->var a=2;</script><p>after</p>'],'''
 org.jsoup.nodes.Document d=Jsoup.parse(s);
 v=d.getElementsByTag("script").size()+"/"+d.body().text()+"/"+d.outerHtml();
''')
add('Compress-31','org.apache.commons.compress.archivers.tar',[
 '0000000 ','0000123 ','00000000',' 000023 ','7777777 ','000111  ','0000000#','00017#  ','########',
 '00##    ','  #  #  ','00000000012 ',' 0000000017#','00000017#  '],'''
 byte[] a=("xx"+s+"xx").replace('#',(char)0).getBytes("US-ASCII");
 v=TarUtils.parseOctal(a,2,a.length-4);
''')
add('Compress-34','org.apache.commons.compress.archivers.zip',[
 '0','128','255','256','32768','65535','2147483647','2147483648','4294967295'],'''
 X7875_NewUnix z=new X7875_NewUnix();z.setUID(Long.parseLong(s));z.setGID(65537);
 byte[] data=z.getLocalFileDataData();byte[] padded=new byte[data.length+6];
 System.arraycopy(data,0,padded,3,data.length);
 X7875_NewUnix a=new X7875_NewUnix();
 a.parseFromLocalFileData(padded,3,data.length);
 a.parseFromCentralDirectoryData(new byte[0],0,0);
 v=a.getUID()+"/"+a.getGID()+"/"+Arrays.toString(a.getLocalFileDataData());
''')
xp='org.apache.commons.jxpath'
add('JxPath-12',xp,['count(/q:root/q:child)','count(/q:root/*)','count(/*/q:child/@p:id)',
 'string(/q:root/q:child/@p:id)','count(/*/child)','count(/q:root/q:child/child)','count(//q:child)'],'''
 javax.xml.parsers.DocumentBuilderFactory f=javax.xml.parsers.DocumentBuilderFactory.newInstance();
 f.setNamespaceAware(true);
 String xml="<root xmlns='urn:q' xmlns:t='urn:p'><child t:id='1'><child xmlns=''/></child><child xmlns=''/></root>";
 Object doc=f.newDocumentBuilder().parse(new ByteArrayInputStream(xml.getBytes("UTF-8")));
 JXPathContext c=JXPathContext.newContext(doc);
 c.registerNamespace("q","urn:q");c.registerNamespace("p","urn:p");v=c.getValue(s);
''')
for b in ['JxPath-20','JxPath-21']:
 add(b,xp,['$n + $m = 5','$n * $m = 6','$n + $m = $list','$list = $n + $m',
  '$n + $m != $list','a = b','a != b','a = missing','a != missing',
  'missing = other','missing != other','a = $list','b = $list','a != $list',
  'a = null()','a != null()','count(a | b)','count($list | a)','boolean(a)','boolean(missing)'],'''
 Map<String,Object> input=new TreeMap<String,Object>();
 input.put("a",null);input.put("b",Arrays.asList(2,5));
 JXPathContext c=JXPathContext.newContext(input);
 c.getVariables().declareVariable("n",2);c.getVariables().declareVariable("m",3);
 c.getVariables().declareVariable("list",new int[]{1,2,5});
 v=c.getValue(s);
''')
assert len(PROBES)==10
