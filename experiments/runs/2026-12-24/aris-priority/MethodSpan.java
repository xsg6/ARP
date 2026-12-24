import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.tools.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;

/** Parse Java with the JDK. Do not compile the input, run processors or emit its text. */
public final class MethodSpan {
    private MethodSpan() {}
    public static void main(String[] args) throws Exception {
        JavaCompiler jc = ToolProvider.getSystemJavaCompiler();
        if (jc == null) throw new IllegalStateException("No Java compiler");
        DiagnosticCollector<JavaFileObject> ds = new DiagnosticCollector<>();
        try (StandardJavaFileManager fm = jc.getStandardFileManager(ds, Locale.ROOT, StandardCharsets.UTF_8)) {
            JavacTask task = (JavacTask)jc.getTask(null, fm, ds,
                    Arrays.asList("-proc:none", "-source", "8"), null,
                    fm.getJavaFileObjects(new File(args[0])));
            CompilationUnitTree unit = task.parse().iterator().next();
            for (Diagnostic<?> d : ds.getDiagnostics()) {
                if (d.getKind() == Diagnostic.Kind.ERROR) throw new IllegalArgumentException("Java parse error");
            }
            SourcePositions loc = Trees.instance(task).getSourcePositions();
            long left = Long.parseLong(args[1]), right = Long.parseLong(args[2]);
            new TreeScanner<Void,Void>() {
                @Override public Void visitMethod(MethodTree node, Void unused) {
                    BlockTree body = node.getBody();
                    if (body != null) {
                        long begin = loc.getStartPosition(unit,node);
                        long open = loc.getStartPosition(unit,body);
                        long end = loc.getEndPosition(unit,body);
                        if (begin>=0 && begin<open && open<left && left<right && right<end) {
                            long stop = loc.getEndPosition(unit,node);
                            if (stop!=end) throw new IllegalArgumentException("Unexpected end");
                            for (AnnotationTree a : node.getModifiers().getAnnotations()) {
                                if (loc.getStartPosition(unit,a)<begin || loc.getEndPosition(unit,a)>open)
                                    throw new IllegalArgumentException("Annotation out of span");
                            }
                            System.out.println(begin+" "+open+" "+end+" "+
                                node.getModifiers().getAnnotations().size()+" "+
                                (node.getReturnType()==null?1:0));
                        }
                    }
                    return super.visitMethod(node,unused);
                }
            }.scan(unit,null);
        }
    }
}
