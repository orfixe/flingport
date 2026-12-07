// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Plain values out of JavaScript text, nothing is run: JSON, and what module pages and READMEs
 *  write instead (names without quotes, 'text', comments, a comma at the end, 60 * 1000). */
final class JsLiteral {
    static final class Bad extends Exception {
        final int line;
        Bad(int line) { super("line " + line); this.line = line; }
    }

    private static final Pattern DEFAULTS = Pattern.compile("\\bdefaults\\s*:\\s*(?=\\{)");
    private static final int DEPTH = 30;
    private static final Object SKIPPED = new Object();

    private final String s;
    private final boolean skip;      // leave out what isn't a plain value (a function, a call), else fail
    private int i;

    private JsLiteral(String s, int i, boolean skip) { this.s = s; this.i = i; this.skip = skip; }

    /** A config the person typed: {…}, also with "config:" before it or a comma after it, as copied. */
    static Map<String, Object> config(String text) throws Bad {
        JsLiteral p = new JsLiteral(text, 0, false);
        try {
            p.space();
            if (p.i == text.length()) return new LinkedHashMap<>();
            Matcher m = Pattern.compile("[\"']?config[\"']?\\s*:").matcher(text).region(p.i, text.length());
            if (m.lookingAt()) { p.i = m.end(); p.space(); }
            if (text.charAt(p.i) != '{') throw p.bad();
            Map<String, Object> o = p.object(0);
            p.space();
            if (p.i < text.length() && (text.charAt(p.i) == ',' || text.charAt(p.i) == ';')) { p.i++; p.space(); }
            if (p.i != text.length()) throw p.bad();
            return o;
        } catch (IndexOutOfBoundsException e) {
            throw p.bad();
        }
    }

    /** The plain values of a module's `defaults: {…}`; empty when there are none to read. */
    static Map<String, Object> defaults(String source) {
        if (source == null) return new LinkedHashMap<>();
        Matcher m = DEFAULTS.matcher(source);
        if (!m.find()) return new LinkedHashMap<>();
        try { return new JsLiteral(source, m.end(), true).object(0); }
        catch (Bad | IndexOutOfBoundsException e) { return new LinkedHashMap<>(); }
    }

    /** The value as text for the editor: JSON, two spaces a level. */
    static String pretty(Object o) { StringBuilder b = new StringBuilder(); pretty(b, o, ""); return b.toString(); }

    private static void pretty(StringBuilder b, Object o, String in) {
        boolean map = o instanceof Map;
        java.util.Collection<?> all = map ? ((Map<?, ?>) o).entrySet() : o instanceof List ? (List<?>) o : null;
        if (all == null || all.isEmpty()) { b.append(WebOsProto.Json.str(o)); return; }
        b.append(map ? "{" : "[");
        boolean first = true;
        for (Object x : all) {
            b.append(first ? "\n" : ",\n").append(in).append("  ");
            first = false;
            if (map) {
                Map.Entry<?, ?> e = (Map.Entry<?, ?>) x;
                b.append(WebOsProto.Json.str((Object) String.valueOf(e.getKey()))).append(": ");
                x = e.getValue();
            }
            pretty(b, x, in + "  ");
        }
        b.append('\n').append(in).append(map ? "}" : "]");
    }

    // ------------------------------------------------------------ parsing

    private Bad bad() {
        int line = 1;
        for (int k = 0; k < i && k < s.length(); k++) if (s.charAt(k) == '\n') line++;
        return new Bad(line);
    }

    private void space() throws Bad {
        while (i < s.length()) {
            char c = s.charAt(i);
            if (Character.isWhitespace(c) || c == 0xFEFF || c == 0xA0) i++;
            else if (s.startsWith("//", i)) { int n = s.indexOf('\n', i); i = n < 0 ? s.length() : n; }
            else if (s.startsWith("/*", i)) { int n = s.indexOf("*/", i + 2); if (n < 0) throw bad(); i = n + 2; }
            else return;
        }
    }

    private Map<String, Object> object(int depth) throws Bad {
        Map<String, Object> m = new LinkedHashMap<>();
        i++;
        while (true) {
            space();
            char c = s.charAt(i);
            if (c == '}') { i++; return m; }
            String k = c == '"' || c == '\'' ? string() : word();
            space();
            if (k.isEmpty() || s.charAt(i) != ':') {                // a method, ...other, [computed]
                if (!skip) throw bad();
                expression();
            } else {
                i++;
                Object v = member(depth);
                if (v != SKIPPED) m.put(k, v);
            }
            space();
            if (s.charAt(i) == ',') i++;
            else if (s.charAt(i) != '}') throw bad();
        }
    }

    private List<Object> array(int depth) throws Bad {
        List<Object> l = new ArrayList<>();
        i++;
        while (true) {
            space();
            if (s.charAt(i) == ']') { i++; return l; }
            Object v = member(depth);
            if (v != SKIPPED) l.add(v);
            space();
            if (s.charAt(i) == ',') i++;
            else if (s.charAt(i) != ']') throw bad();
        }
    }

    /** One value up to its comma; an expression is left out, or is an error. */
    private Object member(int depth) throws Bad {
        space();
        int from = i;
        Object v;
        try { v = value(depth + 1); }
        catch (Bad e) { if (!skip || depth >= DEPTH) throw e; v = SKIPPED; }
        space();
        if (v != SKIPPED && ",}]".indexOf(s.charAt(i)) >= 0) return v;
        if (!skip) throw bad();
        i = from;
        expression();
        return SKIPPED;
    }

    private Object value(int depth) throws Bad {
        if (depth > DEPTH) throw bad();
        char c = s.charAt(i);
        if (c == '{') return object(depth);
        if (c == '[') return array(depth);
        if (c == '"' || c == '\'' || c == '`') return string();
        if (c == '-' || c == '+' || c == '.' || Character.isDigit(c)) {
            double n = number();
            for (space(); i < s.length() && s.charAt(i) == '*'; space()) { i++; space(); n *= number(); }
            if (Double.isNaN(n) || Double.isInfinite(n)) throw bad();
            return n == Math.rint(n) && Math.abs(n) < 1e15 ? (Object) (long) n : (Object) n;
        }
        switch (word()) {
            case "true": return true;
            case "false": return false;
            case "null": case "undefined": return null;
            default: throw bad();
        }
    }

    private double number() throws Bad {
        Matcher m = Pattern.compile("[-+]?(?:\\d+\\.?\\d*|\\.\\d+)(?:[eE][-+]?\\d+)?").matcher(s).region(i, s.length());
        if (!m.lookingAt()) throw bad();
        i = m.end();
        return Double.parseDouble(m.group());
    }

    private String word() {
        int from = i;
        while (i < s.length() && (Character.isLetterOrDigit(s.charAt(i)) || s.charAt(i) == '_' || s.charAt(i) == '$')) i++;
        return s.substring(from, i);
    }

    private String string() throws Bad {
        char q = s.charAt(i++);
        StringBuilder b = new StringBuilder();
        while (true) {
            char c = s.charAt(i);
            if (c == q) { i++; return b.toString(); }
            if (c == '\n' && q != '`' || q == '`' && s.startsWith("${", i)) throw bad();
            i++;
            if (c != '\\') { b.append(c); continue; }
            char e = s.charAt(i++);
            switch (e) {
                case 'n': b.append('\n'); break;
                case 't': b.append('\t'); break;
                case 'r': b.append('\r'); break;
                case 'b': b.append('\b'); break;
                case 'f': b.append('\f'); break;
                case '\n': break;
                case 'u': case 'x': {
                    int len = e == 'u' ? 4 : 2;
                    String h = s.substring(i, i + len);
                    if (!h.matches("[0-9A-Fa-f]+")) throw bad();
                    b.append((char) Integer.parseInt(h, 16));
                    i += len;
                    break;
                }
                default: b.append(e);
            }
        }
    }

    /** Past an expression: to the comma or bracket that ends it. */
    private void expression() throws Bad {
        int open = 0;
        while (true) {
            space();
            char c = s.charAt(i);
            if (c == '"' || c == '\'' || c == '`') {                 // `${…}` too: only its end matters
                for (i++; s.charAt(i) != c; i++) if (s.charAt(i) == '\\') i++;
                i++;
                continue;
            }
            if (open == 0 && (c == ',' || c == '}' || c == ']')) return;
            if (c == '(' || c == '[' || c == '{') open++;
            if (c == ')' || c == ']' || c == '}') open--;
            i++;
        }
    }
}
