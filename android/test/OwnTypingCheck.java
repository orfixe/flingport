// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.Consumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** JVM self-check of OwnTyping.java and OwnKeys.java against a stand-in for apps with a keyboard of their own.
 *  YouTube behaves as measured on Android 14: letters and digits arrive (small), signs come out as others, Cyrillic is
 *  swallowed, a Del on the empty line is Back, Enter presses the microphone. Kinopoisk's screens are made up: nobody
 *  has measured them. "old" as the argument: the same through the typing before OwnTyping (TypedText alone). */
public final class OwnTypingCheck {
    private static int checks, failures;

    private static void ok(String what, boolean yes) {
        checks++;
        if (!yes) { failures++; System.out.println("FAILED: " + what); }
    }

    static final class Tv implements OwnTyping.Door {
        String app = OwnTyping.YOUTUBE, host = "tv", window = "Window{1 u0 " + OwnTyping.YOUTUBE + "/.Main}";
        String text = "", link, said = "";
        boolean paired = true, up = true, adb, closed, mic, sentCalled, ordinary, linkOk = true, linkLater, resolves;
        long t = 5000;
        int dels, enters, taps, reads, writes;
        Consumer<Boolean> later;
        // its keyboard
        String[][] pages = {};
        int page, focus;
        boolean touch = true, child, password, unread, stray, twins, lazyFocus;
        String space = "Пробел", jumpAfter;
        int width = 6;
        final ArrayDeque<Runnable> jobs = new ArrayDeque<>();
        boolean hold;
        OwnTyping own = new OwnTyping(this);

        @Override public long now() { return t; }
        @Override public boolean paired() { return paired; }
        @Override public boolean up() { return up; }
        @Override public boolean adb() { return adb; }
        @Override public void live(TypedText.Edit e) { take(e); }
        void take(TypedText.Edit e) {
            for (int i = 0; i < e.del; i++) del();
            for (char c : e.add.toCharArray()) {
                if (ordinary) { text += c; continue; }
                if (c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == ' ') text += Character.toLowerCase(c);
                else if (c == '-') text += "½"; else if (c == '.') text += "¾"; else if (c == '&') text += "7";
            }
            if (e.enter) { enters++; mic |= !ordinary; }
        }
        void del() { dels++; if (text.isEmpty()) closed |= !ordinary; else text = text.substring(0, text.length() - 1); }
        @Override public void link(String url, Consumer<Boolean> done) { if (linkOk) link = url; if (linkLater) later = done; else done.accept(linkOk); }
        @Override public String tv() { return host; }
        @Override public void io(Runnable r) { if (hold) jobs.add(r); else r.run(); }
        @Override public void main(Runnable r) { r.run(); }
        @Override public void changed() {}
        @Override public void say(String... ru) { said = String.join(" ", ru); }
        @Override public void sent() { sentCalled = true; }

        /** Labels of the page: the letters, then the space and the layout keys. */
        List<String> keys() {
            List<String> k = new ArrayList<>(java.util.Arrays.asList(pages[page]));
            if (space != null) k.add(space);
            return k;
        }
        String node(String text, int[] b, String more, String inside) {
            return "<node text=\"" + text.replace("&", "&amp;").replace("<", "&lt;") + "\" package=\"" + app + "\" content-desc=\"\" enabled=\"true\" " + more
                    + " bounds=\"[" + b[0] + "," + b[1] + "][" + b[2] + "," + b[3] + "]\"" + (inside == null ? " />" : ">" + inside + "</node>");
        }
        int[] box(int i) { int x = 100 + i % width * 60, y = 300 + i / width * 60; return new int[]{x, y, x + 50, y + 50}; }
        String xml() {
            StringBuilder s = new StringBuilder("<?xml version='1.0'?><hierarchy rotation=\"0\">");
            StringBuilder in = new StringBuilder(node(text, new int[]{100, 100, 700, 160}, "password=\"" + password + "\"", null));
            if (stray) in.append(node("а", new int[]{1500, 900, 1550, 950}, "clickable=\"true\"", null));       // a letter far from the keyboard
            List<String> k = keys();
            for (int i = 0; i < k.size(); i++) {
                String at = "clickable=\"" + touch + "\" focusable=\"true\" focused=\"" + (!touch && i == focus && !lazyFocus) + "\"";
                in.append(child ? node("", box(i), at, node(k.get(i), box(i), "", null)) : node(k.get(i), box(i), at, null));
            }
            if (twins) in.append(node(k.get(0), box(k.size() + 1), "clickable=\"true\"", null));
            return s.append(node("", new int[]{0, 0, 1920, 1080}, "", in.toString())).append("</hierarchy>").toString();
        }
        void push(int i) {
            List<String> k = keys();
            if (i < 0 || i >= k.size()) return;
            String c = k.get(i);
            taps++;
            if (c.equals(space)) text += " ";
            else if (c.length() == 1) text += c.toLowerCase(Locale.ROOT);
            else for (int p = 0; p < pages.length; p++) if (p != page && c.equalsIgnoreCase(name(p))) { page = p; focus = 0; break; }
            if (jumpAfter != null && text.endsWith(jumpAfter)) window = "Window{2 u0 " + app + "/.Player}";
        }
        String name(int p) { String f = pages[p][0]; return f.matches("[a-zA-Z]") ? "ENG" : f.matches("\\d") ? "?123" : "РУС"; }
        @Override public String sh(String tv, String c) throws Exception {
            if (!tv.equals("tv")) throw new Exception("another TV");
            if (c.contains("uiautomator")) { reads++; return "  mCurrentFocus=" + window + "\n__WINDOW__\n" + (unread ? "" : xml()); }
            if (c.contains("dumpsys input_method"))
                return "topResumedActivity=ActivityRecord{1 u0 " + app + "/.Main t5}\n__IME__\n inputType=0x" + (ordinary ? "1" : "0") + " x\n inputType=0x1 fieldId=0x7\n mInputShown=" + ordinary;
            if (c.startsWith("am start")) { link = c; return "Starting: Intent"; }
            if (c.startsWith("cmd package")) { if (resolves) { link = c; return "Starting: Intent"; } return ""; }
            Matcher m = Pattern.compile("= '(.*)' ] && input (tap|keyevent) (\\d+)(?: (\\d+))? && echo __OK__$").matcher(c);
            if (!m.find()) throw new Exception("unknown: " + c);
            if (!m.group(1).equals("mCurrentFocus=" + window)) return "";
            int a = Integer.parseInt(m.group(3));
            if (m.group(2).equals("tap")) {
                int y = Integer.parseInt(m.group(4));
                for (int i = 0; i < keys().size(); i++) { int[] b = box(i); if (a > b[0] && a < b[2] && y > b[1] && y < b[3]) { push(i); break; } }
            } else if (a == 67) del();
            else if (a == 23) push(focus);
            else {
                int to = focus + (a == 19 ? -width : a == 20 ? width : a == 21 ? -1 : 1);
                if (to >= 0 && to < keys().size()) focus = to;
            }
            return "__OK__";
        }
        Tv front(String pkg) { app = pkg; window = "Window{1 u0 " + pkg + "/.Main}"; return this; }
        Tv known() { own.app(app, true); t += 1500; return this; }
        Tv kino(String[]... p) { front("ru.kinopoisk.tv"); pages = p; adb = true; return known(); }
        void line(String s) { for (int i = 1; i <= s.length(); i++) own.type(s.substring(0, i)); }
        void lineEnter(String s) { line(s); own.enter(s); }
    }

    private static String[] page(String letters, String... more) {
        List<String> l = new ArrayList<>();
        for (char c : letters.toCharArray()) l.add("" + c);
        l.addAll(java.util.Arrays.asList(more));
        return l.toArray(new String[0]);
    }

    private static final String RU = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ", EN = "abcdefghijklmnopqrstuvwxyz", D = "0123456789";

    public static void main(String[] a) {
        if (a.length > 0) { old(); System.out.println("OLD " + checks + " checked, " + failures + " failed"); return; }
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS OwnTypingCheck " + OwnTypingCheck.checks + " " + OwnTypingCheck.failures)));
        whose();
        live();
        youtube();
        screen();
        System.exit(failures == 0 ? 0 : 1);
    }

    /** What the app did before: every change to the TV, Enter after it. */
    private static void old() {
        Tv v = new Tv();
        TypedText t = new TypedText();
        t.change("tv", "природа"); v.take(t.edit(true));
        ok("Cyrillic in YouTube: it arrives, or the person is told", !v.text.isEmpty() || v.link != null || !v.said.isEmpty());
        ok("Enter presses nothing there", v.enters == 0 && !v.mic);
        v = new Tv(); t = new TypedText();
        t.change("tv", "a-b"); v.take(t.edit(false));
        ok("signs aren't mangled", v.text.equals("ab") || v.text.equals("a-b") || v.text.equals("a"));
        v = new Tv(); t = new TypedText();
        t.change("tv", "да"); v.take(t.edit(false)); t.change("tv", ""); v.take(t.edit(false));
        ok("Del of letters that never came doesn't close the app", !v.closed);
    }

    /** Letters that waited over 2 s for the TV's word stay on the phone, and it says so. */
    private static void late() {
        final int W = OwnTyping.WAIT, L = OwnTyping.LATE, O = OwnTyping.ORDINARY;
        Tv v = new Tv().front("com.other"); v.up = false; v.adb = v.ordinary = v.hold = true;
        ok("after a break: waits", v.own.turn(false) == W && v.own.waits() == null);
        v.t += 600;
        ok("and says so", v.own.turn(false) == W && OwnTyping.WAITS.equals(v.own.waits()));
        v.t += 1500; v.own.turn(false);
        v.t += 3000; for (Runnable r; (r = v.jobs.poll()) != null; ) r.run();
        ok("the TV's word 5 s later: the letters don't go", v.own.turn(false) == L && OwnTyping.LATE_SAID.equals(v.own.waits()));
        ok("nor with the next letter", v.own.turn(false) == L);
        v.t += 60_000;
        int m = v.own.turn(true);
        if (m == W) { for (Runnable r; (r = v.jobs.poll()) != null; ) r.run(); m = v.own.turn(false); }
        ok("Enter sends them", m == O && v.own.waits() == null && v.own.since() >= v.t - 100);

        v = new Tv().front("com.other"); v.own.app("com.other", true);
        long at = v.t;
        v.own.turn(false); v.t += 1100;
        ok("within 2 s: they go", v.own.turn(false) == O);
        ok("and are as old as the first of them", v.own.since() == at);
        v.t += 5000;
        ok("the next letter is new", v.own.turn(false) == O && v.own.since() == v.t);

        v = new Tv(); v.own.app("com.a", true); v.own.turn(false); v.own.app("com.b", true); v.t += 1100;
        ok("another app came while they waited: not into it", v.own.turn(false) == L);
        v = new Tv(); v.own.app("com.a", true); v.own.turn(false); v.own.reset(); v.t += 1100;
        ok("an arrow left the field while they waited: not into the next", v.own.turn(false) == L);
        v.own.clear();
        ok("the field emptied: a new line", v.own.turn(false) == O);
        v = new Tv(); v.own.app("com.a", true); v.own.turn(false); v.own.drop(); v.host = "other"; v.own.app("com.a", true); v.t += 5000;
        ok("another TV: nothing of the last one's", v.own.waits() == null && v.own.turn(false) == O && v.own.since() == v.t);
        v = new Tv(); v.own.app("com.a", true); v.own.turn(true); v.t += 1100;
        ok("Enter waits, too, and goes", v.own.turn(false) == O);
        v = new Tv(); v.own.app("com.a", true); v.own.turn(false);
        ok("the link broke while they waited: they stay on the phone", v.own.broke() && v.own.turn(false) == L);
        v = new Tv().front("com.other"); v.up = false; v.adb = v.ordinary = true; v.own.turn(false);
        ok("no link: the shell is asked at once", v.own.turn(false) == O);
    }

    private static void whose() {
        Tv v = new Tv();
        ok("not heard yet: wait", v.own.mode() == OwnTyping.WAIT);
        v.own.app(v.app, true);
        ok("YouTube is one from the start", v.own.mode() == OwnTyping.OWN);
        v.own.app("ru.kinopoisk.tv", true);
        ok("Kinopoisk, too", v.own.mode() == OwnTyping.OWN);
        v.own.app("com.other", true);
        ok("another app: a second for its field", v.own.mode() == OwnTyping.WAIT);
        v.t += 1100;
        ok("a TV that has never told of a field: as ever", v.own.mode() == OwnTyping.ORDINARY);
        v.own.app("com.first", true); v.own.field(true); v.own.field(false); v.own.app("com.other", true); v.t += 1100;
        ok("none: its own keyboard", v.own.mode() == OwnTyping.OWN);
        v.own.field(true);
        ok("a field: the ordinary way", v.own.mode() == OwnTyping.ORDINARY);
        v.own.field(false);
        ok("closed again: still an app with fields", v.own.mode() == OwnTyping.ORDINARY);
        v.own.app(null, true); v.own.app(OwnTyping.YOUTUBE, true);
        ok("a new link: from the start", v.own.mode() == OwnTyping.OWN);
        v = new Tv();
        v.own.mode(); v.t += 1100;
        ok("a TV that tells nothing: as ever", v.own.mode() == OwnTyping.ORDINARY);
        v = new Tv().front("com.other"); v.adb = true; v.known();
        v.own.mode(); v.t += 1100; v.own.mode();
        ok("with debugging the shell says it", v.own.mode() == OwnTyping.OWN);
        v = new Tv().front("com.other"); v.adb = v.ordinary = true; v.known();
        v.own.mode(); v.t += 1100; v.own.mode();
        ok("also that there is a field", v.own.mode() == OwnTyping.ORDINARY);
        v = new Tv(); v.up = false;
        v.own.mode(); v.t += 1500;
        ok("no link yet: wait", v.own.mode() == OwnTyping.WAIT);
        v.t += 1500;
        ok("no link at all: as ever", v.own.mode() == OwnTyping.ORDINARY);
        late();
        v = new Tv(); v.paired = false; v.adb = true; v.ordinary = true;
        v.own.mode();
        ok("ADB alone, a field is open", v.own.mode() == OwnTyping.ORDINARY);
        v = new Tv(); v.paired = false; v.adb = true;
        v.own.mode();
        ok("ADB alone, none", v.own.mode() == OwnTyping.OWN && v.own.youtube());
        ok("what was before isn't now", Boolean.FALSE.equals(OwnTyping.fieldIn("inputType=0x0 a\ninputType=0x1 fieldId=0x3\nmInputShown=false"))
                && OwnTyping.fieldIn("nothing") == null && OwnTyping.fieldIn("inputType=0x0\nmInputShown=true"));
        try {
            Proto.W app = new Proto.W().str(12, OwnTyping.YOUTUBE);
            ok("counters 0: no field", TvField.read(new Proto.R(new Proto.W().msg(20, new Proto.W().msg(1, app).msg(2, new Proto.W())).out()), null) == null);
            ok("a counted one is a field", TvField.read(new Proto.R(new Proto.W().msg(20, new Proto.W().msg(1, app).msg(2, new Proto.W().varint(1, 3))).out()), null) != null);
        } catch (Exception e) { ok("read: " + e, false); }
    }

    private static void live() {
        Tv v = new Tv().known();
        v.line("cats 2");
        ok("letters go as they are typed", v.text.equals("cats 2"));
        v.own.type("ca"); v.own.type("");
        ok("and are deleted, no more than there are", v.text.isEmpty() && !v.closed && v.dels == 6);
        v = new Tv().known();
        v.line("ab"); v.own.reset(); v.own.type("a"); v.own.type("");
        ok("after an arrow nothing is deleted", v.dels == 0 && v.text.equals("ab"));
        v.line("cd");
        ok("a new line goes on", v.text.equals("abcd"));
        v = new Tv().known();
        v.line("да"); v.own.type("");
        ok("Cyrillic typed and deleted: nothing of it reaches the TV", v.dels == 0 && !v.closed && v.text.isEmpty());
        v.line("a-b");
        ok("a sign holds the line", v.text.equals("a") && v.own.held());
        v.own.type("ab");
        ok("taken out: it goes on", v.text.equals("ab") && !v.own.held());
        v.own.app("com.other", true); v.own.clear(); v.own.type("");
        ok("another app: nothing is deleted there", v.dels == 0);
        v = new Tv().known();
        v.line("ab"); v.own.broke(); v.own.clear(); v.own.type("");
        ok("nor after a break", v.dels == 0);
        ok("a late field: nothing twice", OwnTyping.join("ab", "abc", "ab").equals("abc") && OwnTyping.join("", "abc", "ab").equals("abc")
                && OwnTyping.join("old ab", "ab-c", "ab").equals("old ab-c") && OwnTyping.join("a", "abc", "ab").equals("abc")
                && OwnTyping.join("", "да", "").equals("да") && OwnTyping.join("ab", "AB1", "AB").equals("ab1"));
    }

    private static void youtube() {
        Tv v = new Tv().known();
        ok("a hint before Enter", OwnTyping.SEARCH_HINT.equals(v.own.hint("")));
        v.lineEnter("природа & 'x' \"$(y)\" `z`;");
        ok("the search opens with the whole line", v.link != null && v.link.startsWith("https://www.youtube.com/results?search_query=%D0%BF%D1%80%D0%B8%D1%80%D0%BE%D0%B4%D0%B0%20%26%20%27x%27")
                && v.link.substring(45).matches("[A-Za-z0-9%._-]*"));
        ok("no Enter, no Del, and it says to look", v.enters == 0 && v.dels == 0 && v.sentCalled && v.said.equals(OwnTyping.LOOK));
        ok("tilde, dash, dot", OwnTyping.searchUrl("a-b_c.d~").endsWith("a-b_c.d%7E") || OwnTyping.searchUrl("a-b_c.d~").endsWith("a-b_c.d~"));
        v = new Tv().known(); v.adb = true; v.linkOk = false;
        v.lineEnter("кот");
        ok("the link didn't leave: the line stays, no second way", !v.sentCalled && v.link == null && !v.said.equals(OwnTyping.LOOK));
        v = new Tv().known(); v.linkLater = true;
        v.lineEnter("кот"); v.own.enter("кот"); v.own.drop(); v.later.accept(true);
        ok("another TV meanwhile: nothing is said of it", !v.sentCalled && v.said.isEmpty());
        v = new Tv().known(); v.own.enter("  ");
        ok("an empty line's Enter does nothing", v.link == null && v.enters == 0);
        v = new Tv(); v.paired = false; v.adb = true; v.own.mode();
        v.lineEnter("кот");
        ok("no pairing: over ADB", v.link != null && v.link.contains("-d 'https://www.youtube.com/results?search_query=%D0%BA%D0%BE%D1%82' -p " + OwnTyping.YOUTUBE) && v.sentCalled);
        v = new Tv().front(OwnTyping.KIDS).known(); v.adb = true; v.resolves = true;
        v.lineEnter("кот");
        ok("Kids: only if it takes the link", v.link != null && v.link.contains(OwnTyping.KIDS) && v.sentCalled);
    }

    private static void screen() {
        Tv v = new Tv().kino(page(RU));
        ok("a hint", v.own.hint("") == null);
        v.line("ёж и кит");
        ok("held, with its hint", OwnTyping.PRESS_HINT.equals(v.own.hint("ёж и кит")) && v.text.isEmpty());
        v.own.enter("ёж и кит");
        ok("pressed on its keyboard, " + v.text, v.text.equals("ёж и кит") && v.sentCalled && v.enters == 0 && v.said.equals(OwnTyping.DONE_SAID));
        v = new Tv().kino(page(D + "-+", "ENG"), page(EN, "РУС", "?123"), page(RU, "ENG"));
        v.lineEnter("кит");
        ok("from the digits by way of Latin", v.text.equals("кит"));
        v = new Tv().kino(page(RU)); v.touch = false; v.space = "Space"; v.focus = 32;
        v.lineEnter("а я");
        ok("a short last row, with the arrows, " + v.text, v.text.equals("а я"));
        v = new Tv().kino(page(EN, "РУС", "?123"), page(RU, "ENG", "?123"), page(D + "-+", "ENG", "РУС"));
        v.lineEnter("Кит 2-abc");
        ok("three pages, " + v.text, v.text.equals("кит 2-abc") && v.sentCalled);
        v = new Tv().kino(page(EN, "РУС", "?123"), page(RU, "ENG", "?123"), page(D + "-+", "ENG", "РУС"));
        v.lineEnter("abc кит");
        ok("only what isn't there yet, " + v.text, v.text.equals("abc кит"));
        v = new Tv().kino(page(RU)); v.child = true;
        v.lineEnter("кит");
        ok("letters on a child of the key", v.text.equals("кит"));
        v = new Tv().kino(page(RU.replace("Ё", "")));
        v.lineEnter("ёж");
        ok("no ё: said, nothing pressed, the line stays", v.text.isEmpty() && !v.sentCalled && v.said.startsWith(OwnTyping.WHY[2]) && v.taps == 0);
        v = new Tv().kino(page(EN), page(RU));
        v.lineEnter("кит");
        ok("no Russian page to be found", v.text.isEmpty() && !v.sentCalled && !v.said.isEmpty() && v.taps == 0);
        v = new Tv().kino(page(RU)); v.space = null;
        v.lineEnter("да и");
        ok("no space key: left out and said", v.text.equals("даи") && v.said.equals(OwnTyping.NO_SPACES));
        v = new Tv().kino(page(RU)); v.password = true;
        v.lineEnter("кит");
        ok("not on a password's screen", v.taps == 0 && !v.sentCalled);
        v = new Tv().kino(page(RU)); v.unread = true;
        v.lineEnter("кит");
        ok("a screen that can't be read", v.taps == 0 && !v.sentCalled && !v.said.isEmpty());
        v = new Tv().kino(page(RU)); v.twins = true;
        v.lineEnter("да");
        ok("two alike: no guess", v.taps == 0 && !v.sentCalled);
        v = new Tv().kino(page(RU)); v.stray = true;
        v.lineEnter("да");
        ok("the same letter elsewhere on the screen is no key", v.text.equals("да") && v.sentCalled);
        v = new Tv().kino(page(EN)); v.stray = true;
        v.lineEnter("а");
        ok("not even when the keyboard lacks it: nothing pressed, and said", v.taps == 0 && v.text.isEmpty() && !v.sentCalled && !v.said.isEmpty());
        v = new Tv().kino(page(RU)); v.jumpAfter = "ки";
        v.lineEnter("кит");
        ok("another window: it stops", v.text.equals("ки") && !v.sentCalled && v.said.contains(OwnTyping.LOOK));
        v = new Tv().kino(page(EN, "РУС"), page(RU, "ENG")); v.touch = false;
        v.lineEnter("кит и ёж");
        ok("no touch: with the arrows, " + v.text, v.text.equals("кит и ёж") && v.sentCalled);
        v = new Tv().kino(page(RU)); v.touch = false; v.lazyFocus = true;
        v.lineEnter("кит");
        ok("no focus to be seen: it stops", v.text.isEmpty() && !v.sentCalled);
        v = new Tv().kino(page(RU)); v.adb = false;
        ok("without ADB the hint says why", v.own.hint("") == null);
        v.lineEnter("кит");
        ok("without ADB: said, the line stays", v.said.startsWith(OwnTyping.LETTERS) && !v.sentCalled && v.text.isEmpty());
        v.own.clear(); v.lineEnter("a!");
        ok("a sign: the same", v.said.startsWith(OwnTyping.LETTERS));
        v = new Tv().kino(page(EN));
        v.lineEnter("cats");
        ok("all of it went live: nothing is pressed, no Enter", v.text.equals("cats") && v.taps == 0 && v.enters == 0 && v.reads == 0 && v.said.equals(OwnTyping.LOOK));
        v = new Tv().kino(page(RU)); v.hold = true;
        v.lineEnter("кит");
        v.own.reset();
        while (!v.jobs.isEmpty()) v.jobs.poll().run();
        ok("an arrow meanwhile stops it", v.taps == 0 && !v.sentCalled && !v.own.busy());
        v = new Tv().kino(page(RU)); v.hold = true;
        v.lineEnter("кит"); v.own.drop(); v.host = "other";
        while (!v.jobs.isEmpty()) v.jobs.poll().run();
        ok("another TV meanwhile: nothing is pressed", v.taps == 0);
        v = new Tv().kino(page(EN + "1234567890")); v.own.type("ab"); v.own.reset(); v.own.type("a!");
        v.own.enter("a!");
        ok("changed after an arrow: asks to clear", v.said.equals(OwnTyping.CLEAR) && v.dels == 0);
    }
}
