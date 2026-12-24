// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The keyboard an app on the TV draws itself, as `uiautomator dump` shows it: which key is which letter,
 *  and which one changes the layout. Read once, on Enter only. No Android here: test/OwnTypingCheck.java. */
final class OwnKeys {
    static final class Node {
        String text = "", desc = "", pkg = "";
        boolean clickable, focusable, focused, password;
        int l, t, r, b;
        Node parent;
        int x() { return (l + r) / 2; }
        int y() { return (t + b) / 2; }
        boolean same(Node o) { return o != null && o.l == l && o.t == t && o.r == r && o.b == b; }
        boolean seen() { return r > l && b > t; }
        boolean is(String s) { return text.equalsIgnoreCase(s) || desc.equalsIgnoreCase(s); }
        /** The key this label stands on: itself, or what around it takes a press. */
        Node key() {
            for (Node n = this; n != null; n = n.parent) if (n.clickable || n.focusable) return n;
            return this;
        }
    }

    final List<Node> nodes = new ArrayList<>();
    String pkg = "";
    boolean password;

    private static final Pattern TAG = Pattern.compile("<(/?)node\\b((?:[^>\"]|\"[^\"]*\")*?)(/?)>");
    private static final Pattern ATTR = Pattern.compile("([\\w-]+)=\"([^\"]*)\"");
    private static final Pattern BOUNDS = Pattern.compile("\\[(-?\\d{1,6}),(-?\\d{1,6})]\\[(-?\\d{1,6}),(-?\\d{1,6})]");

    /** Null: this is no screen (the TV couldn't read it). */
    static OwnKeys read(String xml) {
        if (xml == null || !xml.contains("<hierarchy")) return null;
        OwnKeys k = new OwnKeys();
        ArrayDeque<Node> open = new ArrayDeque<>();
        Matcher m = TAG.matcher(xml);
        while (m.find()) {
            if (!m.group(1).isEmpty()) { if (!open.isEmpty()) open.pop(); continue; }
            Node n = new Node();
            n.parent = open.peek();
            boolean on = true;
            Matcher a = ATTR.matcher(m.group(2));
            while (a.find()) {
                String v = a.group(2);
                switch (a.group(1)) {
                    case "text": n.text = plain(v); break;
                    case "content-desc": n.desc = plain(v); break;
                    case "package": n.pkg = v; break;
                    case "clickable": n.clickable = v.equals("true"); break;
                    case "focusable": n.focusable = v.equals("true"); break;
                    case "focused": n.focused = v.equals("true"); break;
                    case "password": n.password = v.equals("true"); break;
                    case "enabled": on = !v.equals("false"); break;
                    case "bounds": {
                        Matcher b = BOUNDS.matcher(v);
                        if (b.matches()) { n.l = Integer.parseInt(b.group(1)); n.t = Integer.parseInt(b.group(2)); n.r = Integer.parseInt(b.group(3)); n.b = Integer.parseInt(b.group(4)); }
                        break;
                    }
                    default:
                }
            }
            if (k.pkg.isEmpty()) k.pkg = n.pkg;
            k.password |= n.password;
            if (on && n.seen()) k.nodes.add(n);
            if (m.group(3).isEmpty()) open.push(n);
        }
        k.area();
        return k;
    }

    private int al = 1, at, ar, ab;                                  // where the keyboard is, with its space and layout keys; empty: there is none
    private int rus, lat, signs;

    private void area() {
        int w = 0, h = 0, l = Integer.MAX_VALUE, t = l, r = Integer.MIN_VALUE, b = r;
        java.util.Set<Node> keys = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
        java.util.Set<Node> together = block();
        for (Node n : nodes) for (String s : new String[]{n.text, n.desc}) {
            if (!single(s) || !keys.add(n.key())) continue;
            if (!together.contains(n.key())) continue;
            Node k = n.key();
            int c = s.codePointAt(0);
            if (kind(c) == RUS) rus++; else if (kind(c) == LAT) lat++; else signs++;
            w = Math.max(w, k.r - k.l); h = Math.max(h, k.b - k.t);
            l = Math.min(l, k.x()); r = Math.max(r, k.x()); t = Math.min(t, k.y()); b = Math.max(b, k.y());
        }
        if (together.size() < 8) return;
        al = l - 3 * w; ar = r + 3 * w; at = t - 2 * h; ab = b + 2 * h;
    }

    private static boolean single(String s) { return !s.isEmpty() && s.codePointCount(0, s.length()) == 1 && Character.isLetterOrDigit(s.codePointAt(0)); }

    /** The keys that stand together: a lone "А" elsewhere on the screen (a profile, a rating) is none, as on the PC. */
    private java.util.Set<Node> block() {
        java.util.Set<Node> all = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>()), best;
        for (Node n : nodes) if (single(n.text) || single(n.desc)) all.add(n.key());
        List<Node> left = new ArrayList<>(all);
        best = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
        while (!left.isEmpty()) {
            List<Node> group = new ArrayList<>();
            group.add(left.remove(left.size() - 1));
            for (int i = 0; i < group.size(); i++) {
                Node k = group.get(i);
                for (int j = left.size() - 1; j >= 0; j--) {
                    Node o = left.get(j);
                    if (Math.abs(o.x() - k.x()) <= 2.5 * (k.r - k.l) && Math.abs(o.y() - k.y()) <= 2.5 * (k.b - k.t)) group.add(left.remove(j));
                }
            }
            if (group.size() > best.size()) { best.clear(); best.addAll(group); }
        }
        return best;
    }

    /** What stands on it: another layout reads otherwise. */
    String labels() {
        StringBuilder b = new StringBuilder();
        for (Node n : nodes) if (near(n.key())) b.append(n.text).append('|').append(n.desc).append('|');
        return b.toString();
    }

    boolean board() { return ar > al; }
    /** The page with letters of this kind is open. */
    boolean has(int kind) { return (kind == RUS ? rus : kind == LAT ? lat : 0) >= 8; }
    private boolean near(Node k) { return board() && k.x() >= al && k.x() <= ar && k.y() >= at && k.y() <= ab; }

    private static String plain(String s) {
        if (s.indexOf('&') >= 0) {
            Matcher m = Pattern.compile("&(?:#(\\d{1,7})|#x([0-9A-Fa-f]{1,6})|(\\w+));").matcher(s);
            StringBuffer b = new StringBuffer();
            while (m.find()) {
                String to;
                if (m.group(3) != null) switch (m.group(3)) {
                    case "amp": to = "&"; break; case "lt": to = "<"; break; case "gt": to = ">"; break;
                    case "quot": to = "\""; break; case "apos": to = "'"; break; default: to = m.group();
                } else {
                    int c = m.group(1) != null ? Integer.parseInt(m.group(1)) : Integer.parseInt(m.group(2), 16);
                    to = Character.isValidCodePoint(c) ? new String(Character.toChars(c)) : "";
                }
                m.appendReplacement(b, Matcher.quoteReplacement(to));
            }
            s = m.appendTail(b).toString();
        }
        return s.equals(" ") ? s : s.trim();
    }

    private static final String[] SPACE = {" ", "\u2423", "\u2334", "пробел", "space", "spacebar", "space bar"};

    /** The key of this letter: exactly one, whatever its case; null: there is none, or two alike. */
    Node find(String letter) {
        String[] names = letter.equals(" ") ? SPACE : new String[]{letter};
        return one(names);
    }

    boolean many;                                                    // the last one() met two different keys

    private Node one(String[] names) {
        Node key = null;
        many = false;
        for (Node n : nodes) {
            boolean is = false;
            for (String s : names) is |= n.is(s);
            if (!is) continue;
            Node k = n.key();
            if (!near(k)) continue;
            if (key != null && k != key) { many = true; return null; }
            key = k;
        }
        return key;
    }

    static final int RUS = 0, LAT = 1, SIGNS = 2;
    private static final String[][] TO = {
            {"рус", "ру", "ru", "rus", "абв", "абвг", "йцу", "русский", "русская", "русская раскладка", "russian", "кириллица"},
            {"eng", "en", "англ", "lat", "лат", "abc", "abcd", "qwe", "english", "английский", "английская раскладка", "latin", "латиница"},
            {"123", "?123", "&123", "!?123", "123#", "#+=", "!#1", "12#", "!123", "#123", "123?", "?!", "цифры", "символы", "цифры и символы", "digits", "numbers", "symbols"}};
    /** A key that goes round the languages. */
    private static final String[] ROUND = {"ru/en", "en/ru", "рус/eng", "рус/лат", "eng/рус", "рус/англ", "англ/рус", "ru|en", "en|ru", "сменить язык клавиатуры", "switch keyboard language", "язык", "сменить язык", "смена языка", "раскладка",
            "сменить раскладку", "language", "switch language", "change language", "\uD83C\uDF10"};

    static int kind(int c) {
        if (Character.UnicodeBlock.of(c) == Character.UnicodeBlock.CYRILLIC) return RUS;
        return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' ? LAT : SIGNS;
    }

    /** The key that opens the layout with letters of this kind, by its own words; null: none, or not sure. */
    Node layout(int kind) {
        Node n = one(TO[kind]);
        return n != null || many || kind == SIGNS ? n : one(ROUND);
    }

    /** The key the TV's own remote stands on. */
    Node focus() {
        Node f = null;
        for (Node n : nodes) if (n.focused) f = n;                   // the innermost
        return f;
    }

    /** The line stands somewhere on the screen as the app's text. */
    boolean shows(String line) {
        String s = line.trim().toLowerCase(Locale.ROOT);
        if (s.codePointCount(0, s.length()) < 2) return false;       // one letter: that is its key
        for (Node n : nodes) if (n.text.trim().toLowerCase(Locale.ROOT).equals(s)) return true;
        return false;
    }

    /** The arrow from one key towards another: the row first. 0: it stands there. */
    static int step(Node from, Node to, boolean alongFirst) {
        int dy = to.y() - from.y(), dx = to.x() - from.x();
        if (!alongFirst && Math.abs(dy) > Math.min(from.b - from.t, to.b - to.t) / 2) return dy > 0 ? 20 : 19;
        if (!alongFirst && (to.x() >= from.l && to.x() <= from.r || from.x() >= to.l && from.x() <= to.r)) return 0;
        return dx > 0 ? 22 : 21;
    }

    /** The arrow did what it should: a step that way, onto something else. */
    static boolean stepped(int arrow, Node was, Node now) {
        if (now == null || was.same(now)) return false;
        switch (arrow) {
            case 19: return now.y() < was.y();
            case 20: return now.y() > was.y();
            case 21: return now.x() < was.x() && now.b > was.t && now.t < was.b;
            default: return now.x() > was.x() && now.b > was.t && now.t < was.b;
        }
    }
}
