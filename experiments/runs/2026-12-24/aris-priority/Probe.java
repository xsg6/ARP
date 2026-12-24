package com.fasterxml.jackson.databind;

import com.fasterxml.jackson.databind.deser.BeanDeserializerModifier;
import com.fasterxml.jackson.databind.introspect.AnnotatedField;
import com.fasterxml.jackson.databind.introspect.AnnotatedMember;
import com.fasterxml.jackson.databind.introspect.BeanPropertyDefinition;
import com.fasterxml.jackson.databind.module.SimpleModule;
import java.io.IOException;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;

/** In-memory POJOs and public round-trip outputs. Never change flags or read a Field. */
public final class Probe {
    public static final class Named {
        private String cause = "initial";
        public String getCause() { return cause; }
    }
    public static final class Other {
        private String note = "initial";
        public String getNote() { return note; }
    }
    public static final class Setter {
        private String storage = "initial";
        public void setCause(String v) { storage = v; }
        public String getCause() { return storage; }
    }
    private static final class Monitor extends BeanDeserializerModifier {
        private final Class<?> target;
        private Field field;
        private int count;
        private boolean before;
        Monitor(Class<?> target) { this.target = target; }

        @Override public List<BeanPropertyDefinition> updateProperties(
            DeserializationConfig config, BeanDescription bean, List<BeanPropertyDefinition> properties) {
            if (bean.getBeanClass() == target && Throwable.class.isAssignableFrom(target)) {
                for (BeanPropertyDefinition def : properties) {
                    if (!"cause".equals(def.getName())) continue;
                    AnnotatedMember m = def.getNonConstructorMutator();
                    if (m instanceof AnnotatedField && m.getDeclaringClass() == Throwable.class) {
                        count++;
                        field = ((AnnotatedField)m).getAnnotated();
                        before = field.isAccessible();
                    }
                }
            }
            return properties;
        }
        String trace() {
            if (count != 1) return count == 0 ? "none" : "multiple";
            return (before ? "1" : "0") + (field.isAccessible() ? "1" : "0");
        }
    }
    private static String encode(String x) {
        return Base64.getEncoder().encodeToString(x.getBytes(StandardCharsets.UTF_8));
    }
    private static String text(String v) { return v == null ? "-" : "+"+encode(v); }
    private static String read(Class<?> type, String input, Monitor monitor) {
        try {
            ObjectMapper mapper = new ObjectMapper();
            mapper.disable(MapperFeature.OVERRIDE_PUBLIC_ACCESS_MODIFIERS);
            if (monitor != null) {
                SimpleModule module = new SimpleModule();
                module.setDeserializerModifier(monitor);
                mapper.registerModule(module);
            }
            Object obj = mapper.readValue(input,type);
            String result;
            if (obj instanceof Throwable) {
                Throwable ex = (Throwable)obj;
                Throwable cause = ex.getCause();
                result = ex.getClass().getName()+"/"+text(ex.getMessage())+"/"+
                    (cause == null ? "-" : cause.getClass().getName()+"/"+text(cause.getMessage()));
            } else if (obj instanceof Named) result = text(((Named)obj).getCause());
            else if (obj instanceof Other) result = text(((Other)obj).getNote());
            else result = text(((Setter)obj).getCause());
            return "OK:"+result;
        } catch (Exception e) {
            return "EX:"+e.getClass().getName();
        }
    }
    private static void observe(StringBuilder out, Class<?> type, String input) {
        String plain = read(type,input,null);
        Monitor monitor = new Monitor(type);
        String watched = read(type,input,monitor);
        out.append(encode(plain)).append(',').append(encode(watched)).append(',')
           .append(monitor.trace()).append('|');
    }
    public static void main(String[] argv) {
        StringBuilder out = new StringBuilder();
        for (Class<?> type : new Class<?>[]{ IOException.class, IllegalArgumentException.class }) {
            for (String input : new String[]{ "{}", "{\"message\":\"alpha\"}",
                    "{\"message\":\"beta\",\"cause\":null}",
                    "{\"message\":\"gamma\",\"cause\":{\"message\":\"inner\"}}" }) {
                observe(out,type,input);
            }
        }
        for (Class<?> type : new Class<?>[]{ Named.class, Other.class, Setter.class }) {
            String key = type == Other.class ? "note" : "cause";
            for (String value : new String[]{ "\"alpha\"", "null" })
                observe(out,type,"{\""+key+"\":"+value+"}");
        }
        System.out.println("OBS="+out);
    }
}
