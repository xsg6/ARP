"""Input tables and independent expectations for four unresolved ordinary API cases."""
from cases import put,P
order=['Compress-31','Compress-34','JxPath-12','JxPath-20']
requests={};answers={};probes={}
def provide(name,package,inputs,expected,body):
 assert len(inputs)==len(expected)==len(set(inputs))==12
 requests[name]=inputs;answers[name]=['V:'+str(y) for y in expected]
 put(name,package,inputs,body)
 probes[name]=P[name]
provide(order[0],'org.apache.commons.compress.archivers.tar',
 ['12#34   ',' 3#71  ','62#4#  ','011#2   ','007#X   ','1##5  ','5#  6   ',' 1#7#  ',' 017   ','72## ','0015#','  24  '],
 ['rejected']*8+[15,58,13,20],'''
 byte[] data=("zz"+s+"zz").replace('#',(char)0).getBytes("US-ASCII");
 try {v=TarUtils.parseOctal(data,2,data.length-4);}
 catch(IllegalArgumentException ex){v="rejected";}
''')
pairs=[(0,0),(1,42),(127,128),(128,127),(255,256),(256,255),(511,1023),(65535,1),
       (65536,65537),(999999,65535),(1048576,0),(2147483647,1234567)]
provide(order[1],'org.apache.commons.compress.archivers.zip',
 [str(x)+','+str(y) for x,y in pairs],['0/0/true/true']*12,'''
 String[] p=s.split(",");
 long u=Long.parseLong(p[0]),g=Long.parseLong(p[1]);
 X7875_NewUnix a=new X7875_NewUnix();a.setUID(u);a.setGID(g);
 byte[] local=a.getLocalFileDataData();
 X7875_NewUnix z=new X7875_NewUnix();z.parseFromLocalFileData(local,0,local.length);
 int size=z.getCentralDirectoryLength().getValue();
 byte[] cd=z.getCentralDirectoryData();
 v=size+"/"+cd.length+"/"+(z.getUID()==u&&z.getGID()==g)+"/"+(z.getLocalFileDataLength().getValue()==local.length);
''')
xp='org.apache.commons.jxpath'
queries=['/top/b:leaf','/top/b:twig','/top/b:leaf/@key','/top/b:twig/@key']
provide(order[2],xp,[k+q for k in ['U','D','A'] for q in queries],
 ['amber','teal','k1','k2']*3,'''
 boolean aware=s.charAt(0)=='A';
 String ns=s.charAt(0)=='U'?"":" xmlns:b='urn:shade'";
 String xml="<top"+ns+"><b:leaf key='k1'>amber</b:leaf><b:twig key='k2'>teal</b:twig></top>";
 javax.xml.parsers.DocumentBuilderFactory f=javax.xml.parsers.DocumentBuilderFactory.newInstance();
 f.setNamespaceAware(aware);
 org.w3c.dom.Document doc=f.newDocumentBuilder().parse(new ByteArrayInputStream(xml.getBytes("UTF-8")));
 JXPathContext c=JXPathContext.newContext(doc);c.registerNamespace("b","urn:shade");
 v=c.getValue("string("+s.substring(1)+")");
''')
expressions=['$x + $y < $z','$x + $y <= $z','$x + $y > $z','$x + $y >= $z',
 '$x * $y < $z','$x * $y > $z','$z < $x + $y','$z > $x + $y',
 '$x + $y <= $z - 1','$x + $y >= $z - 1','$x + $y < 6','6 > $x + $y']
provide(order[3],xp,expressions,['true','true','false','false','false','false','false','true','true','true','true','true'],'''
 JXPathContext c=JXPathContext.newContext(new TreeMap<String,Object>());
 c.getVariables().declareVariable("x",Integer.valueOf(2));
 c.getVariables().declareVariable("y",Integer.valueOf(3));
 c.getVariables().declareVariable("z",Integer.valueOf(6));
 v=c.getValue(s);
''')
assert list(requests)==order
