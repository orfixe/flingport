// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.List;

/** Typing with `input` over the ADB shell: one command at a time, in order. A command takes up to a
 *  second on a slow TV, so what is typed meanwhile is put together into the next one. */
final class ShellTyping {
    private final List<Object> steps = new ArrayList<>();           // StringBuilder: text; Integer: a key
    private String tv;
    private boolean busy;

    /** True: nobody is typing yet, the caller starts (take until null). */
    synchronized boolean put(String host, TypedText.Edit e) {
        if (!host.equals(tv)) steps.clear();
        tv = host;
        String cut = e.cut;
        while (!cut.isEmpty()) {                                    // what hasn't left yet needs no Del
            Object last = steps.isEmpty() ? null : steps.get(steps.size() - 1);
            if (!(last instanceof StringBuilder)) break;
            StringBuilder b = (StringBuilder) last;
            int n = Math.min(b.length(), cut.length());
            b.setLength(b.length() - n);
            cut = cut.substring(0, cut.length() - n);
            if (b.length() == 0) steps.remove(steps.size() - 1);
        }
        for (int i = TypedText.chars(cut); i > 0; i--) steps.add(67);
        if (!e.add.isEmpty()) {
            Object last = steps.isEmpty() ? null : steps.get(steps.size() - 1);
            if (last instanceof StringBuilder) ((StringBuilder) last).append(e.add);
            else steps.add(new StringBuilder(e.add));
        }
        if (e.enter) steps.add(66);
        boolean start = !busy && !steps.isEmpty();
        busy |= start;
        return start;
    }

    /** The next command, or null: all of it is typed. */
    synchronized String take(String host) {
        if (steps.isEmpty() || !host.equals(tv)) { busy = false; return null; }
        String c = command(steps);
        steps.clear();
        return c;
    }

    synchronized boolean busy() { return busy; }

    /** What hasn't left yet never will. */
    synchronized void drop() { steps.clear(); }

    static String command(List<?> steps) {
        StringBuilder b = new StringBuilder();
        boolean keys = false;
        for (Object s : steps) {
            if (s instanceof Integer) {
                b.append(keys ? " " : b.length() == 0 ? "input keyevent " : " && input keyevent ").append(s);
                keys = true;
                continue;
            }
            keys = false;
            for (String t : pieces(s.toString()))
                b.append(b.length() == 0 ? "" : " && ").append("input text ").append(quoted(t));
        }
        return b.toString();
    }

    /** `input text` makes a space of every "%s", so a "%s" of the person's own goes in two pieces. */
    private static List<String> pieces(String t) {
        List<String> l = new ArrayList<>();
        for (int at; (at = t.indexOf("%s")) >= 0; t = t.substring(at + 1)) l.add(t.substring(0, at + 1));
        l.add(t);
        return l;
    }

    private static String quoted(String t) { return "'" + t.replace(" ", "%s").replace("'", "'\\''") + "'"; }
}
