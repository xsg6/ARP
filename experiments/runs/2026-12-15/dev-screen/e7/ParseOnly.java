import com.sun.source.util.JavacTask;
import javax.tools.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.charset.Charset;
import java.net.URI;
import java.util.*;

/** Reads framed UTF-8 documents on stdin, never writes source text. */
public final class ParseOnly {
    static class Unit extends SimpleJavaFileObject {
        final String text;
        Unit(String value) {
            super(URI.create("mem:///Item.java"),JavaFileObject.Kind.SOURCE);
            text=value;
        }
        public CharSequence getCharContent(boolean ignoreEncodingErrors) {return text;}
    }
    static String inspect(JavaCompiler compiler,StandardJavaFileManager fm,String level,String doc) {
        Unit file=new Unit(doc);
        DiagnosticCollector<JavaFileObject> collector=new DiagnosticCollector<>();
        List<String> opts=Arrays.asList("-proc:none","-source",level,"-target",level,
            "-encoding","UTF-8","-Xlint:-options","-implicit:none");
        JavacTask task=(JavacTask)compiler.getTask(new StringWriter(),fm,collector,opts,null,
                                                  Collections.singletonList(file));
        try {
            int count=0;
            for (Object unit:task.parse()) count++;
            if(count!=1) return "exception";
            Set<String> codes=new TreeSet<>();
            for(Diagnostic<? extends JavaFileObject> d:collector.getDiagnostics()){
                if(d.getKind()!=Diagnostic.Kind.ERROR)continue;
                if(d.getSource()==null || !file.toUri().equals(d.getSource().toUri())
                   || d.getPosition()<0 || d.getPosition()>doc.length()
                   || d.getLineNumber()<1 || d.getColumnNumber()<1
                   || !d.getCode().matches("compiler[.]err[.][a-zA-Z0-9_.-]+"))return "uncertain";
                codes.add(d.getCode());
            }
            return codes.isEmpty()?"ok":"error:"+String.join(",",codes);
        } catch(IOException|RuntimeException|StackOverflowError e){return "exception";}
    }
    public static void main(String[] args) throws Exception {
        if(!"1.8.0_514".equals(System.getProperty("java.version"))
           || !Charset.defaultCharset().equals(StandardCharsets.UTF_8))throw new IllegalStateException();
        JavaCompiler compiler=ToolProvider.getSystemJavaCompiler();
        DataInputStream input=new DataInputStream(new BufferedInputStream(System.in));
        try(StandardJavaFileManager fm=compiler.getStandardFileManager(null,Locale.ROOT,StandardCharsets.UTF_8)){
            int n=input.readInt();
            for(int j=0;j<n;j++){
                int len=input.readInt();
                byte[] data=new byte[len];
                input.readFully(data);
                String text=StandardCharsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(data)).toString();
                System.out.println(inspect(compiler,fm,args[0],text));
            }
        }
    }
}
