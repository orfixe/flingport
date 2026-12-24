// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Typing into apps with a keyboard of their own (YouTube, Kinopoisk): the TV knows of no text field there. Of
 *  what a remote sends such an app takes a–z, digits and spaces; signs come out as others, Cyrillic is swallowed
 *  without a word, Enter presses whatever has the focus, and a Del on the empty line is "Back": it closes the app
 *  (seen on Android 14, TYPING-OWN-KEYBOARD). So only those letters go as they are typed, never more Dels than
 *  letters, never Enter; the rest of a line waits in the phone's field, and Enter there opens YouTube's search
 *  with it or presses the letters on the app's own keyboard.
 *  Used by the remote and by LIVE, on the main thread. No Android here: test/OwnTypingCheck.java. */
final class OwnTyping {
    interface Door {
        long now();
        /** The paired remote takes this TV's text. */
        boolean paired();
        /** Its link is up. */
        boolean up();
        /** Debugging on this TV works now. */
        boolean adb();
        /** A change that goes as it is typed. */
        void live(TypedText.Edit e);
        /** An app's link over the paired remote; done: whether it left. */
        void link(String url, Consumer<Boolean> done);
        /** The chosen TV's address. */
        String tv();
        /** A shell command on that TV, blocking; only inside io(). */
        String sh(String tv, String command) throws Exception;
        void io(Runnable r);
        void main(Runnable r);
        /** WAIT is over, a hint or the way of typing changed: type again what the field reads, show state(). */
        void changed();
        /** Words for the person, Russian, for L.t: one phrase or two. */
        void say(String... ru);
        /** The line is on the TV: the phone's field empties. */
        void sent();
    }

    /** The PC says the same words. */
    static final String LETTERS = "У этого приложения своя клавиатура: таких букв и знаков оно с пульта не принимает.",
            ARROWS = "Наберите их стрелками.",
            LOOK = "Проверьте на экране ТВ.", TYPING = "Набираю на экране ТВ…", CLEAR = "Сотрите набранное на ТВ и нажмите Enter ещё раз.",
            NO_SPACES = "Набрано без пробелов: на клавиатуре приложения пробел не нашёлся.",
            DONE_SAID = "Набрано на ТВ.", CHANGE = "Измените строку и нажмите Enter.",
            SEARCH_HINT = "Enter — искать на YouTube", PRESS_HINT = "Enter — набрать на клавиатуре ТВ";

    /** Under the letters while they wait for the TV's word, and once they have waited too long. */
    static final String WAITS = "Жду ответа ТВ…", LATE_SAID = "Буквы ещё не на ТВ. Enter — отправить.";

    static final int WAIT = 0, ORDINARY = 1, OWN = 2, LATE = 3;
    private static final java.util.Set<String> KNOWN = new java.util.HashSet<>(java.util.Arrays.asList("com.google.android.youtube.tv",
            "com.google.android.youtube.tvkids", "com.google.android.youtube.tvmusic", "ru.kinopoisk.tv", "ru.kinopoisk"));
    static final String YOUTUBE = "com.google.android.youtube.tv", KIDS = "com.google.android.youtube.tvkids", MUSIC = "com.google.android.youtube.tvmusic";
    private static final long HEAR_MS = 1000;

    private final Door d;
    OwnTyping(Door d) { this.d = d; }

    // ------------------------------------------------------------ whose keyboard it is

    private String app;
    private final Set<String> speak = new HashSet<>();               // the TVs that have reported a field: only their silence means there is none
    private boolean field, seen;                                     // its field is open; one was, in this app
    private Boolean shellField;                                      // the same from the shell, for a TV without the remote
    private boolean asking;
    private long waitFrom = -1, frontAt;
    private volatile int no;                                             // bumped when what was begun is for nobody any more

    /** The app in front, from the remote (then it is the TV's first word too) or from the shell. Null: the link is gone.
     *  True: another app than before, and the line of the last one is over. */
    boolean app(String pkg, boolean remote) {
        if (pkg == null) { if (remote) { field = seen = false; app = null; shellField = null; } return false; }
        if (pkg.equals(app)) return false;
        boolean other = app != null;
        app = pkg;
        frontAt = d.now();
        seen = field;
        shellField = null;
        if (!other) return false;
        hold();
        no++;
        busy = pressing = false;
        live = "";
        count = 0;
        elsewhere = over = held;
        return !held;
    }

    /** The TV says its text field is open or closed. */
    void field(boolean open) {
        field = open;
        seen |= open;
        if (open && d.tv() != null) speak.add(d.tv());
    }

    int mode() {
        if (field || seen) return ORDINARY;
        if (d.paired()) {
            long t = d.now();
            if (app != null && KNOWN.contains(app)) return OWN;
            if (waitFrom < 0) waitFrom = t;
            if (d.up()) {
                if (t - (app != null ? frontAt : waitFrom) < HEAR_MS) return WAIT;
                if (speak.contains(d.tv())) return OWN;              // else maybe it never tells: the shell knows
            } else if (shellField == null && t - waitFrom < 2500) {   // no link: the shell knows, too, and mostly sooner
                if (!asking && d.adb()) askShell();
                return WAIT;
            }
        }
        if (!d.adb()) return ORDINARY;                               // typed as ever, and said to be lost as ever
        if (shellField != null) return shellField ? ORDINARY : OWN;
        if (!asking) askShell();
        return WAIT;
    }

    static final long LATE_MS = 2000, SAY_MS = 500;
    private long since = -1, went;                                   // the first of the letters that wait; how old those that go now are
    private boolean late;

    /** Before the phone's field, as it reads now, goes to the TV; `enter`: Enter was pressed just now (not: it waits still).
     *  mode(), and LATE: they waited over 2 s, so nobody knows what they would land in. They stay in the phone's field until
     *  the next Enter; a word of the TV sends them no more. */
    int turn(boolean enter) {
        long t = d.now();
        if (enter) { late = false; since = -1; }
        if (late) return LATE;
        int m = mode();
        if (late) return LATE;                                       // the shell's word: another app
        if (since >= 0 && t - since > LATE_MS) { hold(); return LATE; }
        if (m == WAIT) { if (since < 0) since = t; return m; }
        went = since >= 0 ? since : t;
        since = -1;
        return m;
    }

    private void hold() { late |= since >= 0; since = -1; }

    boolean late() { return late; }

    /** When the first of the letters that go now was typed (Door.now). */
    long since() { return went; }

    /** For the person while letters wait; null: none do. */
    String waits() { return late ? LATE_SAID : since >= 0 && d.now() - since > SAY_MS ? WAITS : null; }

    static final String FRONT = "dumpsys activity activities 2>/dev/null | grep -m1 -E 'topResumedActivity|mResumedActivity'";
    private static final String ASK = FRONT + "; echo __IME__; dumpsys input_method | grep -E 'mInputShown=|inputType='";
    private static final Pattern TOP = Pattern.compile("u\\d+ ([A-Za-z][\\w.]*)/"), TYPE = Pattern.compile("inputType=0x([0-9a-fA-F]+)");

    /** dumpsys input_method: a text field has the TV's keyboard. The lines with fieldId are what was before. Null: it doesn't say. */
    static Boolean fieldIn(String out) {
        Boolean f = null;
        for (String s : out.split("\n")) {
            if (s.contains("mInputShown=true")) return true;
            Matcher m = TYPE.matcher(s);
            if (s.contains("fieldId") || !m.find()) continue;
            if (!m.group(1).matches("0+")) return true;
            f = false;
        }
        return f;
    }

    private void askShell() {
        asking = true;
        final int n = no;
        final String tv = d.tv();
        d.io(() -> {
            String out = "";
            try { out = d.sh(tv, ASK); } catch (Exception ignored) {}
            final String said = out;
            d.main(() -> {
                asking = false;
                if (n != no) return;
                int at = said.indexOf("__IME__");
                waitFrom = -1;
                Matcher m = TOP.matcher(at < 0 ? "" : said.substring(0, at));
                if (m.find()) app(m.group(1), false);
                Boolean f = at < 0 ? null : fieldIn(said.substring(at));
                shellField = f == null || f;                         // it doesn't say: as before
                d.changed();
            });
        });
    }

    // ------------------------------------------------------------ the line

    private String live = "";                                        // of the line, what went as it was typed
    private int count;                                               // letters of ours the TV surely holds: no more Dels than that
    private boolean held, over, busy, pressing, elsewhere;                            // it waits for Enter; a key moved the focus: nothing more goes by itself

    static boolean takes(String s) {
        for (int i = 0; i < s.length(); i++) { char c = s.charAt(i); if (!(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == ' ')) return false; }
        return true;
    }

    boolean held() { return held; }
    boolean busy() { return busy; }
    String live() { return live; }

    /** The phone's field now reads `line`. */
    void type(String line) {
        if (busy) return;
        if (line.isEmpty()) {                                        // a new line, also after an arrow
            int n = Math.min(count, live.length());
            if (n > 0) send(live, "");
            live = "";
            count = 0;
            over = held = elsewhere = false;
            waitFrom = -1;
            shellField = null;
            return;
        }
        if (over || !takes(line)) { held = true; return; }
        int p = 0;
        while (p < live.length() && p < line.length() && live.charAt(p) == line.charAt(p)) p++;
        if (live.length() - p > count) { over = held = true; return; }
        held = false;
        if (p < live.length() || p < line.length()) send(live.substring(p), line.substring(p));
        live = line;
    }

    private void send(String cut, String add) {
        count += add.length() - cut.length();
        d.live(new TypedText.Edit(cut, add, add, false));
    }

    /** An arrow, OK, Back, Home: the focus may be anywhere, nothing of ours is deleted any more. */
    void reset() {
        if (pressing) {                                              // the person takes the TV's focus over
            no++;
            busy = pressing = false;
            live = "";
            over = held = true;
            d.changed();
        }
        count = 0;
        hold();                                                      // letters that wait still were for the place before
        if (held || !live.isEmpty()) over = true;
    }

    /** The phone's field was emptied by the app itself: a new line. */
    void clear() { live = ""; count = 0; held = over = elsewhere = late = false; waitFrom = since = -1; shellField = null; }

    /** Another TV, the link or the screen is gone. */
    void drop() {
        no++;
        busy = pressing = asking = false;
        clear();
        app = null;
        field = seen = false;
        shellField = null;
        waitFrom = -1;
    }

    /** The link broke: letters may be missing on the TV; a line that waits for Enter stays, letters that haven't left, too. True: it does. */
    boolean broke() {
        boolean stays = held;
        hold();
        no++;
        busy = pressing = asking = false;
        live = "";
        count = 0;
        over = stays;
        waitFrom = -1;
        return stays || late;
    }

    /** A line typed in this very app goes on in the field it reports now. */
    boolean joins() { return !elsewhere; }

    /** The field the TV reported only now holds `said`: the line there with the rest of ours, nothing twice. */
    static String join(String said, String line, String live) {
        int k = Math.min(live.length(), said.length());
        while (k > 0 && !said.regionMatches(true, said.length() - k, live, 0, k)) k--;
        return said + (line.startsWith(live) ? line.substring(k) : line);
    }

    // ------------------------------------------------------------ Enter

    boolean youtube() { return YOUTUBE.equals(app); }

    /** What Enter will do, for the field: null: nothing to say. */
    String hint(String line) {
        if (field || seen || !youtube() && !held) return null;
        if (!d.paired() && !Boolean.FALSE.equals(shellField)) return null;
        return youtube() ? SEARCH_HINT : d.adb() ? PRESS_HINT : LETTERS;
    }

    void enter(String line) {
        if (busy || line.trim().isEmpty()) return;
        if (youtube()) { search(line.trim()); return; }
        boolean tube = KIDS.equals(app) || MUSIC.equals(app);
        String rest = line.startsWith(live) ? line.substring(live.length()) : null;
        if (rest != null && rest.isEmpty() && !tube) { d.say(LOOK); return; }     // all of it went; what OK would press nobody knows
        if (!d.adb()) { d.say(LETTERS, ARROWS); return; }
        if (rest == null && live.length() > count) { d.say(CLEAR); return; }       // changed in what went already, and that can't be deleted now
        press(line, tube);
    }

    /** The search page's address; only %XX and plain signs in it. */
    static String searchUrl(String line) {
        StringBuilder b = new StringBuilder("https://www.youtube.com/results?search_query=");
        for (byte x : line.getBytes(StandardCharsets.UTF_8)) {
            char c = (char) (x & 0xFF);
            if (c < 128 && (Character.isLetterOrDigit(c) || c == '-' || c == '_' || c == '.')) b.append(c);
            else b.append(String.format("%%%02X", (int) c));
        }
        return b.toString();
    }

    private static final String VIEW = "-a android.intent.action.VIEW -d '";

    static String openUrl(String url, String pkg) { return "am start " + VIEW + url + "' -p " + pkg; }

    private void search(String line) {
        busy = true;
        final int n = ++no;
        final String url = searchUrl(line);
        d.changed();
        if (d.paired()) d.link(url, ok -> d.main(() -> { if (n == no) searched(ok); }));
        // not tried on a TV: only where there is no pairing
        else byShell(n, url);
    }

    private void byShell(int n, String url) {
        final String tv = d.tv();
        d.io(() -> {
            boolean ok = false;
            try { ok = opened(d.sh(tv, openUrl(url, YOUTUBE))); } catch (Exception ignored) {}
            final boolean went = ok;
            d.main(() -> { if (n == no) searched(went); });
        });
    }

    private static boolean opened(String out) { return out != null && out.contains("Starting:") && !out.contains("Error"); }

    private void searched(boolean ok) {
        busy = false;
        if (ok) { clear(); d.sent(); d.say(LOOK); }
        else d.say("Нет соединения с ТВ");
        d.changed();
    }

    // ------------------------------------------------------------ the letters on the app's own keyboard

    private static final String WINDOW = "dumpsys window 2>/dev/null | grep -m1 mCurrentFocus=Window", MARK = "__WINDOW__";
    private static final String SCREEN = WINDOW + "; echo " + MARK + "; f=/data/local/tmp/fp-keys.xml; uiautomator dump $f >/dev/null 2>&1 && cat $f; rm -f $f";
    /** What came of it. HERE: the line stands on the screen. */
    private static final int GONE = 0, UNREAD = 1, NONE = 2, ALIKE = 3, PASSWORD = 4, STILL = 5, DONE = 6, HERE = 7, SPACELESS = 8;
    static final String[] WHY = {"На ТВ открылся другой экран: набор остановлен.", "Экранную клавиатуру этого приложения не удалось прочитать.",
            "На клавиатуре ТВ нет такой буквы.",
            "На экране ТВ две одинаковые клавиши: FlingPort не стал гадать.", "На экране ТВ пароль: FlingPort его не набирает.",
            "Клавиша на экране ТВ не нашлась стрелками: набор остановлен."};

    private static final class Stop extends Exception {
        final int why;
        Stop(int why) { this.why = why; }
    }

    private volatile String pressOn;

    private void press(String line, boolean tube) {
        busy = pressing = true;
        final int n = ++no;
        final String was = live, front = app;
        pressOn = d.tv();
        d.say(TYPING);
        d.changed();
        d.io(() -> {
            final String[] put = {was};
            int r;
            try {
                if (tube && opened(d.sh(pressOn, "cmd package resolve-activity --brief " + VIEW + searchUrl(line.trim()) + "' -p " + front + " | grep -q / && "
                        + openUrl(searchUrl(line.trim()), front)))) r = HERE;
                else r = walk(n, line, was, front, put);
            } catch (Stop e) { r = e.why; }
            catch (Exception e) { r = UNREAD; }
            final int why = r;
            d.main(() -> {
                if (n != no) return;
                busy = pressing = false;
                if (why >= DONE) { clear(); d.sent(); d.say(why == SPACELESS ? NO_SPACES : why == HERE && !tube ? DONE_SAID : LOOK); }
                else {
                    live = put[0];
                    count = why == GONE || why == STILL ? 0 : live.length();
                    over = held = true;
                    d.say(WHY[why], live.length() > was.length() ? LOOK : why == NONE ? CHANGE : ARROWS);
                }
                d.changed();
            });
        });
    }

    private final class Page {
        final OwnKeys keys;
        final String window;
        Page(int n, String front, String want) throws Exception {
            if (n != no) throw new Stop(GONE);
            String out = d.sh(pressOn, SCREEN);
            int at = out == null ? -1 : out.indexOf(MARK);
            window = at < 0 ? "" : out.substring(0, at).trim();
            keys = at < 0 ? null : OwnKeys.read(out.substring(at));
            if (keys == null || window.isEmpty()) throw new Stop(want == null ? UNREAD : GONE);
            if (want != null && !want.equals(window)) throw new Stop(GONE);
            if (front != null && !keys.pkg.equals(front)) throw new Stop(want == null ? UNREAD : GONE);
            if (keys.password) throw new Stop(PASSWORD);
            if (!keys.board()) throw new Stop(want == null ? UNREAD : GONE);
        }
    }

    /** Presses what of `line` isn't on the TV. First every letter is found, on whichever layout; only then the first is pressed. */
    private int walk(int n, String line, String was, String front, String[] put) throws Exception {
        Page p = new Page(n, front, null);
        final String w = p.window;
        int same = 0;
        while (same < was.length() && same < line.length() && was.charAt(same) == line.charAt(same)) same++;
        List<String> rest = new ArrayList<>();
        for (int i = same; i < line.length(); ) { int c = line.codePointAt(i); rest.add(new String(Character.toChars(c))); i += Character.charCount(c); }
        List<String> left = new ArrayList<>(rest);
        while (true) {
            for (java.util.Iterator<String> i = left.iterator(); i.hasNext(); ) {
                if (p.keys.find(i.next()) != null) i.remove();
                else if (p.keys.many) throw new Stop(ALIKE);
            }
            String c = null;
            for (String x : left) if (c == null && !x.equals(" ")) c = x;
            if (c == null) break;                                    // all found, but perhaps for the space
            p = seek(n, front, w, p, c);
        }
        boolean spaceless = !left.isEmpty();
        for (int i = same; i < was.length(); i++) { key(n, w, 67); put[0] = put[0].substring(0, put[0].length() - 1); }
        for (String c : rest) {
            OwnKeys.Node k = p.keys.find(c);
            if (k == null && c.equals(" ")) { spaceless = true; put[0] += c; continue; }
            if (k == null) {
                p = seek(n, front, w, p, c);
                k = p.keys.find(c);
            }
            if (k.clickable) tap(n, w, k);
            else p = ok(n, front, w, p, k);
            put[0] += c;
        }
        p = new Page(n, front, w);
        return spaceless ? SPACELESS : p.keys.shows(line) ? HERE : DONE;
    }

    /** The page with this letter: each layout key is pressed once. */
    private Page seek(int n, String front, String w, Page p, String c) throws Exception {
        Set<Integer> tried = new HashSet<>();
        int kind = OwnKeys.kind(c.codePointAt(0));
        while (p.keys.find(c) == null) {
            if (p.keys.many) throw new Stop(ALIKE);
            OwnKeys.Node to = null;
            int by = kind;
            if (!p.keys.has(kind)) {
                if (!tried.contains(kind)) to = p.keys.layout(kind);
                if (to == null && !p.keys.many && !p.keys.has(OwnKeys.RUS) && !p.keys.has(OwnKeys.LAT))      // digits: back to letters first, whichever
                    for (int k : new int[]{OwnKeys.LAT, OwnKeys.RUS}) if (to == null && !tried.contains(k)) to = p.keys.layout(by = k);
            }
            if (to == null) throw new Stop(p.keys.many ? ALIKE : NONE);
            tried.add(by);
            p = push(n, front, w, p, to);
        }
        return p;
    }

    /** A key that changes the layout, then the new one, once it is drawn. */
    private Page push(int n, String front, String w, Page p, OwnKeys.Node to) throws Exception {
        String was = p.keys.labels();
        if (to.clickable) { tap(n, w, to); p = new Page(n, front, w); } else p = ok(n, front, w, p, to);
        for (int i = 0; i < 3 && p.keys.labels().equals(was); i++) { Thread.sleep(400); p = new Page(n, front, w); }
        return p;
    }

    /** Only while the same window is in front. */
    private void run(int n, String w, String what) throws Exception {
        if (n != no) throw new Stop(GONE);
        String out = d.sh(pressOn, "[ \"$(" + WINDOW + " | sed 's/^ *//')\" = '" + w.replace("'", "'\\''") + "' ] && " + what + " && echo __OK__");
        if (out == null || !out.contains("__OK__")) throw new Stop(GONE);
    }

    private void tap(int n, String w, OwnKeys.Node k) throws Exception { run(n, w, "input tap " + k.x() + " " + k.y()); }
    private void key(int n, String w, int code) throws Exception { run(n, w, "input keyevent " + code); }

    /** A key no finger can press: the arrows go to it, and each step is looked at. */
    private Page ok(int n, String front, String w, Page p, OwnKeys.Node to) throws Exception {
        boolean wall = false;                                        // up or down led nowhere here: a short row beside it
        for (int i = 0; i < 40; i++) {
            OwnKeys.Node at = p.keys.focus();
            if (at == null) throw new Stop(STILL);
            int a = OwnKeys.step(at, to, wall);
            if (a == 0) { key(n, w, 23); return new Page(n, front, w); }
            key(n, w, a);
            p = new Page(n, front, w);
            wall = (a == 19 || a == 20) && at.same(p.keys.focus()) && at.x() != to.x();
            if (!wall && !OwnKeys.stepped(a, at, p.keys.focus())) throw new Stop(STILL);
        }
        throw new Stop(STILL);
    }
}
