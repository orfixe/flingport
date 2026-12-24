// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.net.InetAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The TV chooser: a small window under the TV's name, the remote stays in sight. Opening it starts a
 *  search (TvFinder); a row is a TV: does it answer, its name, what it is, ✓ on the chosen one. Its
 *  "⋯" (or a long press): its address, what works with it, its name here, take it off the list.
 *    • at home — mDNS (Chromecast / Google TV) and SSDP (Samsung, LG webOS, …), and the saved ones;
 *    • "+" — by address, by infrared, and devices on this Wi‑Fi with network debugging on port 5555 that
 *      aren't a Cast device (a Fire TV, an Android box): LIVE and the ADB tools work with them;
 *    • Tailscale — Android can't list the tailnet's devices (the Tailscale app keeps that to itself), so a
 *      tailnet TV is added once by its 100.x address or MagicDNS name. */
final class DevicePicker {
    interface Host {
        List<Discovery.Device> devices();               // discovered + Samsung + added by hand
        String current();                               // selected host, or null
        boolean paired(String host);                    // Android TV remote paired
        TvLinks links();                                // TVs with a remote of their own (Samsung, LG webOS)
        boolean manual(Discovery.Device d);
        void select(Discovery.Device d);
        void addByAddress(String text);                 // checks it, names it, saves it, selects it
        void addAdbOnly(String host, String name);      // a device that only answers ADB
        void forget(Discovery.Device d);
        boolean renamed(Discovery.Device d);            // has a name given here ("Reset" takes it back)
        void rename(Discovery.Device d, String name);   // empty: back to the TV's own name
        AdbWho adbWho(String ip);                       // off the main thread: what the device says it is; null when it doesn't know this phone
        void adbFound(String ip);                       // the sweep found ADB here: a saved TV at a new address?
        void rescan();                                  // restart mDNS + SSDP
        void closed();                                  // the search is not needed any more
        void tailscaleHelp();                           // install / open Tailscale
        IrRemote ir();                                  // the phone's IR emitter (IR TVs only when it has one)
        void irChanged(Discovery.Device select);        // an IR TV added (select it) or renamed (null)
    }

    private static final int SEARCH_MS = 10_000;

    /** What the list knows about a TV without asking the network. Read off the main thread. */
    private static final class Tv {
        final Discovery.Device d;
        boolean ir, paired, allowed;
        String irLabel, own;                            // the TV's own remote: "Samsung Remote"
        int[] ports;
        Tv(Discovery.Device d) { this.d = d; }
        boolean tail() { return Tailnet.isTailnetHost(d.host); }
    }

    /** TvFinder's network: every socket through Lan, all of them closed with the window. */
    private static final class Wire implements TvFinder.Net {
        private final Set<Socket> open = ConcurrentHashMap.newKeySet();
        private volatile boolean closed;

        @Override public long ask(String host, int port, int timeoutMs) { return ask(host, port, timeoutMs, Lan.sure(host)); }
        @Override public long adb(String ip, int timeoutMs) { return ask(ip, TalkBack.ADB_PORT, timeoutMs, false); }
        @Override public boolean honest(String own) { return Tailnet.honest(own); }

        private long ask(String host, int port, int timeoutMs, boolean connectIsEnough) {
            Socket s = null;
            try {
                s = Lan.socket(host);
                open.add(s);
                if (closed) return -1;
                return connectIsEnough ? TalkBack.connectMs(s, host, port, timeoutMs) : TalkBack.ms(s, host, port, timeoutMs, timeoutMs);
            } catch (java.io.IOException e) {
                return -1;
            } finally {
                if (s != null) { open.remove(s); Tls.closeQuietly(s); }
            }
        }

        @Override public void close() {
            closed = true;
            for (Socket s : open) Tls.closeQuietly(s);
        }
    }

    private final Activity a;
    private final Ui ui;
    private final Host host;
    private final Dialog dlg;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final TvFinder finder = new TvFinder(new Wire(), Executors.newFixedThreadPool(TvFinder.AT_ONCE),
            (ms, r) -> main.postDelayed(r, ms), this::draw);
    private final ExecutorService reader = Executors.newSingleThreadExecutor(), names = Executors.newFixedThreadPool(4);
    private final Map<String, String> adbName = new HashMap<>();   // ADB device → what it is called
    private final Map<String, AdbWho> adbWho = new HashMap<>();    // host → what it said about itself (it knows this phone)
    private List<Tv> tvs = new ArrayList<>();
    private Tailnet.Net away;                                      // the network app on this phone, or null
    private volatile int reads;
    private boolean closed, touched;                               // a finger is on the list

    private final View anchor;                                    // the TV's name on the main screen
    private FrameLayout root;
    private LinearLayout pop, list, adbList, more;
    private ScrollView scroll;
    private Spin spin;
    private View plus, back, again, adbBox, addRow, empty;         // empty: made when it is first shown
    private TextView note, adbHint, tailHint, title, tailName, tailAct;
    private EditText addField;
    private boolean adding, checking;                             // "+" is open; an address check is running
    private String said;                                          // about the address typed; over the state of the search
    private boolean saidBad;

    private DevicePicker(Activity a, Ui ui, View anchor, Host host) {
        this.a = a; this.ui = ui; this.anchor = anchor; this.host = host;
        dlg = new Dialog(a, android.R.style.Theme_DeviceDefault_NoActionBar);
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dlg.setTitle(L.t("Устройства"));                           // TalkBack says it on opening
        dlg.setContentView(build());
        Window w = dlg.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(0));
            w.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.setStatusBarColor(0);
            w.setNavigationBarColor(0);
            if (Build.VERSION.SDK_INT >= 29) w.setNavigationBarContrastEnforced(false);
            if (Build.VERSION.SDK_INT >= 30) {
                w.getDecorView();
                android.view.WindowInsetsController c = w.getInsetsController();
                if (c != null) {
                    int light = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                            | android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                    c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
                }
            }
        }
        View.OnLayoutChangeListener moved = (v, l, t, r, b, ol, ot, or, ob) -> root.post(this::place);   // rotation, the keyboard, the header
        root.addOnLayoutChangeListener(moved);
        anchor.addOnLayoutChangeListener(moved);
        dlg.setOnDismissListener(d -> {
            closed = true;
            anchor.removeOnLayoutChangeListener(moved);
            finder.close();
            reader.shutdownNow();
            names.shutdownNow();
            host.closed();
            if (open == this) open = null;
        });
    }

    private static DevicePicker open;

    static void show(Activity a, Ui ui, View anchor, Host host) {
        if (open != null) return;
        open = new DevicePicker(a, ui, anchor, host);
        open.dlg.show();
        open.search();
    }

    /** Opens the "+" part of the chooser that is on screen. */
    static void add() {
        if (open == null) return;
        if (!open.adding) open.toggleAdd();
        open.addField.requestFocus();
    }

    /** The activity goes away: its chooser with it. */
    static void leave(Activity a) { if (open != null && open.a == a) { open.dlg.dismiss(); open = null; } }

    /** The host's TV list changed (a search result came in): redraw the rows. */
    static void changed() { if (open != null) open.read(); }

    /** An error while the chooser is open (adding by address): its status line says it. */
    static boolean error(String m) {
        if (open == null || !open.checking) return false;         // only the address being added
        open.checking = false;
        open.say(m, true);
        return true;
    }

    /** A TV was picked or added: close the chooser. */
    static void close() { if (open != null) open.dlg.dismiss(); }

    // ------------------------------------------------------------ layout

    private View build() {
        root = new FrameLayout(a);
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);      // Back closes it there
        root.setOnClickListener(v -> dlg.dismiss());                                  // a tap outside
        root.setOnApplyWindowInsetsListener((v, ins) -> {          // edge to edge: keep clear of the bars and the keyboard
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets b = ins.getInsets(android.view.WindowInsets.Type.systemBars()
                        | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            v.post(this::place);
            return ins;
        });
        pop = ui.col();
        android.graphics.drawable.GradientDrawable bg = ui.round(ui.card, 20);
        bg.setStroke(Math.max(1, ui.dp(1)), ui.fgA(0.14f));        // nothing dims behind it: an edge of its own
        pop.setBackground(bg);
        pop.setElevation(ui.dp(12));
        pop.setClipToOutline(true);
        pop.setPadding(ui.dp(8), ui.dp(4), ui.dp(8), ui.dp(8));
        pop.setClickable(true);                                    // a tap on it is not outside
        pop.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        pop.setVisibility(View.INVISIBLE);                         // until it has its place
        root.addView(pop, new FrameLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.LEFT));

        LinearLayout head = ui.row();
        back = headKey("left", L.t("Назад к списку"), v -> toggleAdd());
        back.setVisibility(View.GONE);
        head.addView(back);
        title = ui.new Fit(L.t("Устройства"), 17, ui.fg, true, 2);
        title.setPaddingRelative(ui.dp(8), 0, 0, 0);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        head.addView(title, Ui.lpW(1));
        spin = new Spin(a);
        head.addView(spin, ui.margins(Ui.lp(ui.dp(18), ui.dp(18)), 8, 0, 4, 0));
        plus = headKey("plus", L.t("Добавить устройство"), v -> toggleAdd());
        head.addView(plus);
        head.addView(headKey("close", L.t("Закрыть"), v -> dlg.dismiss()));
        pop.addView(head, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 4));

        scroll = new ScrollView(a) {
            @Override public boolean dispatchTouchEvent(MotionEvent e) {
                int m = e.getActionMasked();
                touched = m != MotionEvent.ACTION_UP && m != MotionEvent.ACTION_CANCEL;
                return super.dispatchTouchEvent(e);
            }
        };
        pop.addView(scroll, Ui.lp(-1, -2));
        LinearLayout body = ui.col();
        scroll.addView(body);
        list = ui.col();
        body.addView(list, Ui.lp(-1, -2));
        addRow = addRow();
        body.addView(addRow, Ui.lp(-1, -2));
        note = ui.text("", 14, ui.fgA(0.7f), false);               // the one status line
        note.setLineSpacing(ui.dp(2), 1f);
        note.setPadding(ui.dp(12), ui.dp(8), ui.dp(12), ui.dp(10));
        note.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        body.addView(note, Ui.lp(-1, -2));
        again = ui.pill("refresh", L.t("Искать снова"), v -> search());
        again.setMinimumHeight(ui.dp(48));
        body.addView(again, ui.margins(Ui.lp(-1, -2), 4, 0, 4, 4));

        // the rest of "+": what the look for ADB found, infrared, Tailscale
        more = ui.col();
        LinearLayout ab = ui.col();
        ab.addView(ui.label(L.t("Android с отладкой")), ui.margins(Ui.lp(-1, -2), 12, 10, 12, 6));
        adbList = ui.col();
        ab.addView(adbList, Ui.lp(-1, -2));
        adbHint = small(L.t("Android TV и Google TV: Настройки → Система → Об устройстве → 7 раз «Сборка ОС Android TV». Затем Система → Для разработчиков → «Отладка по USB» или «Отладка по Wi‑Fi»."));
        ab.addView(adbHint, Ui.lp(-1, -2));
        adbBox = ab;
        more.addView(ab, Ui.lp(-1, -2));
        LinearLayout ways = ui.row();
        if (host.ir().available()) {                               // only on phones with an emitter
            LinearLayout ir = way("waves", ui.new Fit(L.t("Добавить по ИК"), 14, ui.onTonal, false, 3));
            ir.setOnClickListener(v -> IrUi.add(a, ui, host.ir(), d -> { dlg.dismiss(); host.irChanged(d); }));
            ways.addView(ir, ui.margins(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1), 0, 0, 8, 0));
        }
        LinearLayout tail = way("globe", tailName = ui.new Fit("", 14, ui.onTonal, false, 3));
        tailAct = ui.new Fit("", 13, ui.accentInk, true, 1);
        tailAct.setGravity(Gravity.CENTER);
        tail.addView(tailAct, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        tail.setOnClickListener(v -> host.tailscaleHelp());
        ways.addView(tail, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1));
        more.addView(ways, ui.margins(Ui.lp(-1, -2), 4, 4, 4, 10));
        tailHint = small(L.t("Чтобы управлять ТВ не из дома, нужно бесплатное приложение на телефоне и домашнем компьютере."));
        more.addView(tailHint, Ui.lp(-1, -2));
        body.addView(more, Ui.lp(-1, -2));
        return root;
    }

    private View headKey(String glyph, String name, View.OnClickListener on) {
        View k = ui.key(glyph, null, 48, false, on);
        k.setBackground(ui.rippleOval(0));
        k.setContentDescription(name);
        return k;
    }

    /** Another way to add a TV: its picture over its name. */
    private LinearLayout way(String glyph, TextView name) {
        LinearLayout c = ui.col();
        c.setGravity(Gravity.CENTER);
        c.setMinimumHeight(ui.dp(72));
        c.setPadding(ui.dp(8), ui.dp(10), ui.dp(8), ui.dp(10));
        c.setBackground(ui.rippleRound(ui.tonal, 16));
        c.setFocusable(true);
        c.addView(ui.icon(glyph, ui.onTonal, 22), Ui.lp(ui.dp(22), ui.dp(22)));
        name.setGravity(Gravity.CENTER);
        c.addView(name, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        return c;
    }

    private TextView small(String text) {
        TextView t = ui.text(text, 13, ui.fgA(0.7f), false);
        t.setLineSpacing(ui.dp(2), 1f);
        t.setPadding(ui.dp(12), 0, ui.dp(12), ui.dp(10));
        return t;
    }

    /** By address: a LAN IP, a tailnet IP or a MagicDNS name. */
    private View addRow() {
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(8), ui.dp(6), ui.dp(8), 0);
        addField = ui.field(L.t("IP-адрес ТВ"), false);
        addField.setContentDescription(L.t("Адрес устройства"));
        addField.setMinHeight(ui.dp(48));
        addField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        addField.setImeOptions(EditorInfo.IME_ACTION_DONE);
        addField.setOnEditorActionListener((v, id, e) -> {
            if (id == EditorInfo.IME_ACTION_DONE || (e != null && e.getKeyCode() == KeyEvent.KEYCODE_ENTER)) { check(); return true; }
            return false;
        });
        r.addView(addField, Ui.lpW(1));
        TextView b = ui.text(L.t("Найти"), 15, ui.onAccent, true);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(ui.dp(48));
        b.setPadding(ui.dp(16), 0, ui.dp(16), 0);
        b.setBackground(ui.rippleRound(ui.accent, 12));
        b.setOnClickListener(v -> check());
        r.addView(b, ui.margins(Ui.lp(-2, -2), 8, 0, 0, 0));
        return r;
    }

    /** Under the TV's name, as wide as a phone lets it, up to 360 dp; higher up when little room is left there. */
    private void place() {
        if (closed || root.getWidth() == 0) return;
        int[] r = new int[2], n = new int[2];
        root.getLocationOnScreen(r);
        anchor.getLocationOnScreen(n);
        int gap = ui.dp(8), left = root.getPaddingLeft(), top = root.getPaddingTop();
        int room = root.getWidth() - left - root.getPaddingRight() - 2 * gap, high = root.getHeight() - top - root.getPaddingBottom() - 2 * gap;
        int width = Math.min(room, ui.dp(360));
        int x = Math.max(0, Math.min(n[0] - r[0] - left - gap, room - width));
        int y = Math.max(0, Math.min(n[1] - r[1] + anchor.getHeight() - top - gap, high - ui.dp(240)));
        FrameLayout.LayoutParams p = (FrameLayout.LayoutParams) pop.getLayoutParams();
        if (p.width != width || p.leftMargin != x + gap || p.topMargin != y + gap) {
            p.width = width;
            p.setMargins(x + gap, y + gap, gap, gap);
            pop.setLayoutParams(p);
        }
        pop.setVisibility(View.VISIBLE);
    }

    /** "+" opens the ways to add a TV, and looks for ADB devices too; again: only the list. */
    private void toggleAdd() {
        adding = !adding;
        plus.setVisibility(adding ? View.GONE : View.VISIBLE);
        back.setVisibility(adding ? View.VISIBLE : View.GONE);
        title.setText(L.t(adding ? "Добавить устройство" : "Устройства"));
        if (!checking) said = null;
        if (adding) {
            if (!finder.searching()) search(); else finder.sweep(Lan.ipv4());
            scroll.post(() -> scroll.smoothScrollTo(0, addRow.getTop()));
        }
        draw();
    }

    private void say(String s, boolean bad) { said = s; saidBad = bad; draw(); }

    /** No TV at all: what to check, for any make of TV. Debugging is a matter for "+". */
    private View steps() {
        LinearLayout box = ui.col();
        box.setPadding(ui.dp(12), 0, ui.dp(12), ui.dp(8));
        String[] steps = {
                L.t("ТВ включён и подключён к той же сети Wi‑Fi, что и телефон. Гостевая сеть не подходит."),
                L.t("VPN на телефоне выключен."),
                L.t("Телевизор только что включили? Подождите минуту и нажмите «Искать снова»."),
                L.t("Не появился — нажмите «+» и введите адрес ТВ.")};
        for (int i = 0; i < steps.length; i++) {
            LinearLayout line = ui.row();
            line.setGravity(Gravity.TOP);
            TextView n = ui.text(String.valueOf(i + 1), 13, ui.onTonal, true);
            n.setTextSize(android.util.TypedValue.COMPLEX_UNIT_DIP, 13);        // in a circle of its own size
            n.setGravity(Gravity.CENTER);
            n.setBackground(ui.oval(ui.tonal));
            line.addView(n, ui.margins(Ui.lp(ui.dp(24), ui.dp(24)), 0, 0, 10, 0));
            TextView what = ui.text(steps[i], 14, ui.fgA(0.75f), false);
            what.setLineSpacing(ui.dp(2), 1f);
            what.setPadding(0, ui.dp(2), 0, 0);
            line.addView(what, Ui.lpW(1));
            box.addView(line, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        }
        LinearLayout by = ui.pill("plus", L.t("Ввести адрес ТВ"), v -> { if (!adding) toggleAdd(); addField.requestFocus(); });
        by.setMinimumHeight(ui.dp(48));
        box.addView(by, ui.margins(Ui.lp(-1, -2), 0, 14, 0, 0));
        return box;
    }

    // ------------------------------------------------------------ search

    private void search() {
        if (!checking) said = null;
        host.rescan();
        finder.start(SEARCH_MS);
        if (adding) finder.sweep(Lan.ipv4());                      // 254 addresses: only when the person adds a TV
        read();
        draw();
    }

    /** The TVs and what is saved about them, read off the main thread; then the new ones are asked. */
    private void read() {
        if (closed) return;
        final int mine = ++reads;
        final List<Discovery.Device> all = new ArrayList<>(host.devices());
        reader.execute(() -> {
            if (mine != reads) return;                           // a newer list is on its way
            final Tailnet.Net ts = Tailnet.installed(a);
            final List<Tv> out = new ArrayList<>();
            for (Discovery.Device d : all) out.add(tv(d));
            main.post(() -> {
                if (closed || mine != reads) return;
                tvs = out;
                away = ts;
                for (Tv t : out) if (!t.ir) finder.look(t.d.host, t.ports, t.tail());
                draw();
            });
        });
    }

    private Tv tv(Discovery.Device d) {
        Tv t = new Tv(d);
        t.ir = host.ir().handles(d.host);
        if (t.ir) { t.irLabel = host.ir().label(d.host); return t; }
        TvLink own = host.links().of(d.host);
        if (own != null) { t.own = own.tag(); t.allowed = own.allowed(d.host); }
        else t.paired = host.paired(d.host);
        int[] more = own == null ? new int[0] : own.ports();
        t.ports = java.util.Arrays.copyOf(new int[]{8009, 6466, 5555}, 3 + more.length);      // Cast, remote, ADB
        System.arraycopy(more, 0, t.ports, 3, more.length);
        return t;
    }

    /** A device the look for ADB found: the router's name for it, then its own (its maker and model, a TV
     *  or a phone) when it already knows this phone; nothing shows on its screen. */
    private void askWho(String ip) {
        adbName.put(ip, L.t("Устройство Android"));
        names.execute(() -> {
            String n = null;
            try {
                n = InetAddress.getByName(ip).getCanonicalHostName();
                n = n.equals(ip) ? null : n.replaceAll("\\.(lan|local|home|localdomain)$", "");
            } catch (Exception ignored) {}
            named(ip, n, null);
            AdbWho w = host.adbWho(ip);
            if (w != null) named(ip, w.name, w);
        });
    }

    private void named(String ip, String name, AdbWho who) {
        if (name == null) return;
        main.post(() -> {
            adbName.put(ip, name);
            if (who != null) adbWho.put(ip, who);
            finder.changed();
        });
    }

    private void check() {
        String t = addField.getText().toString().trim();
        if (t.isEmpty()) { addField.requestFocus(); return; }
        checking = true;
        say(L.f("Проверяю %s…", t), false);
        host.addByAddress(t);
    }

    // ------------------------------------------------------------ rows

    /** One row, as it is to be shown. */
    private static final class Row {
        final Discovery.Device d;
        String type, more = "", model = "", works = ""; // more: in its details only, with the two after it
        boolean current, adbOnly, ir;
        int dot;                                        // 1 answers now, -1 doesn't, 0 not known yet
        Row(Discovery.Device d) { this.d = d; }
        boolean same(Row o) {
            return d.name.equals(o.d.name) && type.equals(o.type) && more.equals(o.more) && current == o.current && dot == o.dot;
        }
    }

    /** What changed is redrawn; not under a finger: that would take its tap away. */
    private void draw() {
        if (closed) return;
        if (touched) { finder.changed(); return; }
        Map<String, Row> rows = new LinkedHashMap<>();
        List<Row> found = new ArrayList<>(), adb = new ArrayList<>();
        Set<String> listed = new HashSet<>();
        for (Tv t : tvs) { listed.add(t.d.host); rows.put(t.d.host, row(t)); }
        for (String h : finder.adb()) {
            if (!adbName.containsKey(h)) {
                askWho(h);
                if (!listed.contains(h)) host.adbFound(h);        // its row moves here if it is a saved TV
            }
            if (!rows.containsKey(h)) rows.put(h, adbRow(h));      // not already a TV's row
        }
        int online = 0, asked = 0;                                // asked: all but the IR ones
        for (String h : finder.order(rows.keySet())) {
            Row r = rows.get(h);
            if (r.dot > 0) online++;
            if (!r.ir) asked++;
            (r.adbOnly ? adb : found).add(r);
        }
        boolean none = !finder.searching() && found.isEmpty();
        if (adding) found.removeIf(r -> r.current || host.manual(r.d));    // adding one: only those not taken yet
        place(list, found);
        place(adbList, adb);
        adbBox.setVisibility(adb.isEmpty() && finder.searching() ? View.GONE : View.VISIBLE);
        adbHint.setVisibility(adb.isEmpty() ? View.VISIBLE : View.GONE);    // none found: how it is turned on
        tailHint.setVisibility(away == null ? View.VISIBLE : View.GONE);
        addRow.setVisibility(adding ? View.VISIBLE : View.GONE);
        more.setVisibility(adding ? View.VISIBLE : View.GONE);
        tailName.setText(away == null ? L.t("Вне дома") : away != Tailnet.Net.TAILSCALE ? away.title
                : L.t(Lan.tailscale() ? "Tailscale включён" : "Tailscale выключен"));
        tailAct.setText(L.t(away != null ? "Открыть" : "Установить"));

        boolean busy = finder.searching();
        spin.setVisibility(busy || checking ? View.VISIBLE : View.GONE);
        again.setVisibility(!busy && (adding || online == 0) ? View.VISIBLE : View.GONE);
        int state = TvFinder.state(busy, online, Lan.here(), Lan.blocked());
        String s = said != null ? said : adding && state == TvFinder.FOUND ? L.t("Адрес из настроек сети ТВ") : state(state, asked == 0);
        boolean warn = state == TvFinder.BLOCKED || state == TvFinder.NO_WIFI;
        if (said == null && state == TvFinder.NONE && asked > 0 && host.current() != null && !host.ir().handles(host.current())) {
            String why = Lan.why(host.current());                 // the TV chosen: the phone's network may be the reason
            if (why != null && !why.equals(L.t(Lan.TV_OFF))) { s = why; warn = true; }
        }
        note.setTextColor(said != null ? saidBad ? ui.redInk : ui.fgA(0.7f) : warn ? ui.orangeInk : ui.fgA(0.7f));
        if (!s.contentEquals(note.getText())) note.setText(s);     // a new text only: TalkBack reads it out
        note.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE);
        if (none && !adding && empty == null) ((LinearLayout) scroll.getChildAt(0)).addView(empty = steps(), Ui.lp(-1, -2));
        if (empty != null) empty.setVisibility(none && !adding ? View.VISIBLE : View.GONE);
    }

    private static String state(int state, boolean nothing) {
        switch (state) {
            case TvFinder.SEARCHING: return L.t("Ищу устройства…");
            case TvFinder.FOUND: return "";
            case TvFinder.NO_WIFI: return L.t(Lan.NO_WIFI);
            case TvFinder.BLOCKED: return L.t(Lan.VPN_OR_OFF);
            default: return L.t(nothing ? "Устройства не найдены" : "Устройства из списка не отвечают: выключены или спят.");
        }
    }

    /** The list's rows become these: one that shows the same stays the view it is. */
    private void place(LinearLayout list, List<Row> rows) {
        Set<String> hosts = new HashSet<>();
        for (Row r : rows) hosts.add(r.d.host);
        for (int i = list.getChildCount() - 1; i >= 0; i--) if (!hosts.contains(((Row) list.getChildAt(i).getTag()).d.host)) list.removeViewAt(i);
        for (int i = 0; i < rows.size(); i++) {
            Row r = rows.get(i), was = i < list.getChildCount() ? (Row) list.getChildAt(i).getTag() : null;
            boolean here = was != null && was.d.host.equals(r.d.host);
            if (here && was.same(r)) continue;
            if (here) list.removeViewAt(i);
            View c = view(r);
            c.setTag(r);
            list.addView(c, i, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        }
    }

    private Row row(Tv t) {
        Discovery.Device d = t.d;
        Row r = new Row(d);
        r.current = d.host.equals(host.current());
        r.ir = t.ir;
        if (t.ir) { r.type = L.t("ИК"); r.more = r.model = t.irLabel; return r; }
        String model = d.model == null || "manual".equals(d.model) || d.model.equals(d.name) ? "" : d.model;
        TvFinder.Probe p = finder.probe(d.host);
        Set<Integer> on = p == null ? new HashSet<>() : p.ports;
        r.dot = p == null ? 0 : p.any() ? 1 : -1;
        r.type = t.tail() ? Tailnet.name(d.host) : t.own != null ? t.own : !model.isEmpty() ? model
                : t.paired || on.contains(6466) ? "Android TV" : on.contains(8009) ? "Cast" : on.contains(5555) ? "ADB" : "";
        // what answers: Cast · remote · ADB. The protocols by their real names: the TV's own
        // (Samsung Remote, LG webOS) — ✓ once the TV has allowed this phone
        List<String> tags = new ArrayList<>();
        if (on.contains(8009)) tags.add("Cast");
        if (t.own != null) tags.add(t.own + (t.allowed ? " ✓" : ""));
        else if (t.paired) tags.add(L.t("Пульт") + " ✓");
        else if (on.contains(6466)) tags.add(L.t("Пульт"));
        if (on.contains(5555)) tags.add("ADB");
        if (t.tail()) tags.add(Tailnet.name(d.host) + (r.dot > 0 ? " · " + p.ms + " " + L.t("мс") : ""));
        r.model = model;
        r.works = String.join(" · ", tags);
        r.more = d.host + (model.isEmpty() ? "" : " · " + model) + (tags.isEmpty() ? "" : "\n" + String.join(" · ", tags));
        return r;
    }

    private Row adbRow(String h) {
        AdbWho who = adbWho.get(h);
        Row r = new Row(new Discovery.Device(adbName.get(h), h, "adb"));
        r.adbOnly = true;
        r.dot = 1;
        r.type = who == null || who.model == null || who.model.equals(who.name) ? h : who.model;
        return r;
    }

    private View view(Row w) {
        final Discovery.Device d = w.d;
        LinearLayout r = ui.row();
        r.setMinimumHeight(ui.dp(60));
        r.setPaddingRelative(ui.dp(10), ui.dp(8), w.adbOnly ? ui.dp(12) : 0, ui.dp(8));
        r.setBackground(ui.rippleRound(w.current ? ui.accA(ui.dark ? 0.22f : 0.14f) : ui.surfVar, 16));
        FrameLayout pic = new FrameLayout(a);                      // what it is, and in its corner: green — answers now; grey — doesn't; none — not known
        ImageView ic = ui.icon(w.ir ? "waves" : w.adbOnly ? "devices" : "tv_play", w.current ? ui.accentInk : ui.onSurfVar, 22);
        pic.addView(ic, new FrameLayout.LayoutParams(ui.dp(24), ui.dp(24), Gravity.CENTER));
        if (!w.ir && w.dot != 0) {
            View dot = new View(a);
            dot.setBackground(ui.oval(w.dot > 0 ? ui.green : ui.fgA(0.45f)));
            pic.addView(dot, new FrameLayout.LayoutParams(ui.dp(9), ui.dp(9), Gravity.TOP | Gravity.END));
        }
        r.addView(pic, ui.margins(Ui.lp(ui.dp(34), ui.dp(34)), 0, 0, 10, 0));
        String type = w.dot < 0 ? L.t("не в сети") : w.type;
        LinearLayout words = ui.col();
        words.addView(line(d.name, 16, w.current ? ui.accentInk : ui.fg));
        if (!type.isEmpty()) words.addView(line(type, 13, ui.mute), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        r.addView(words, Ui.lpW(1));
        if (w.current) r.addView(ui.text("✓", 18, ui.accentInk, true), ui.margins(Ui.lp(-2, -2), 8, 0, w.adbOnly ? 0 : 2, 0));
        if (!w.adbOnly) r.addView(headKey("more", d.name + ": " + L.t("Адрес и название"), v -> details(w)));
        r.setContentDescription(d.name + (type.isEmpty() ? "" : ", " + type) + (w.dot > 0 ? ", " + L.t("В сети") : "") + (w.current ? ", " + L.t("Сейчас выбран") : ""));
        r.setOnClickListener(v -> {
            if (w.adbOnly) host.addAdbOnly(d.host, d.name); else host.select(d);
            dlg.dismiss();
        });
        if (!w.adbOnly) {                                          // a found ADB device: once added
            r.setOnLongClickListener(v -> { details(w); return true; });
            r.setAccessibilityDelegate(new View.AccessibilityDelegate() {
                @Override public void onInitializeAccessibilityNodeInfo(View v, AccessibilityNodeInfo i) {
                    super.onInitializeAccessibilityNodeInfo(v, i);
                    i.addAction(new AccessibilityNodeInfo.AccessibilityAction(AccessibilityNodeInfo.ACTION_LONG_CLICK, L.t("Адрес и название")));
                }
            });
        }
        return r;
    }

    private TextView line(String s, int sp, int color) {
        TextView t = ui.text(s, sp, color, false);
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        return t;
    }

    /** "⋯" of a row: the TV's address, what works with it, its name in FlingPort (kept on this
     *  phone); one that was added here can be taken off the list. */
    private void details(Row w) {
        final Discovery.Device d = w.d;
        final Dialog[] box = new Dialog[1];
        LinearLayout col = ui.col(), head = ui.row();
        head.addView(ui.text(d.name, 20, ui.fg, true), Ui.lpW(1));
        View x = ui.key("close", null, 40, false, v -> box[0].dismiss());
        x.setContentDescription(L.t("Закрыть"));
        head.addView(x, ui.margins(Ui.lp(ui.dp(48), ui.dp(48)), 8, 0, 0, 0));
        col.addView(head);

        String[][] facts = {{L.t("Адрес устройства"), w.ir ? "" : d.host}, {w.ir ? L.t("ИК") : L.t("Модель"), w.model}, {L.t("Подключение"), w.works}};
        for (String[] f : facts) if (!f[1].isEmpty()) {
            LinearLayout c = ui.col();
            c.setBackground(ui.round(ui.surfVar, 16));
            c.setPadding(ui.dp(12), ui.dp(9), ui.dp(12), ui.dp(10));
            c.addView(ui.text(f[0], 12, ui.onSurfVar, false));
            c.addView(ui.text(f[1], 14, ui.fg, false), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
            c.setFocusable(true);
            c.setContentDescription(f[0] + ": " + f[1]);
            col.addView(c, ui.margins(Ui.lp(-1, -2), 0, col.getChildCount() == 1 ? 14 : 8, 0, 0));
        }

        col.addView(ui.text(L.t("Название"), 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 4, 16, 4, 6));
        EditText e = ui.field(d.name, false);
        e.setText(d.name);
        e.setSelectAllOnFocus(true);
        e.setContentDescription(L.t("Название"));
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        col.addView(e, Ui.lp(-1, -2));
        Runnable save = () -> {
            String n = e.getText().toString().trim();
            if (!n.isEmpty() && !n.equals(d.name)) { host.rename(d, n); read(); }
            box[0].dismiss();
        };
        e.setImeOptions(EditorInfo.IME_ACTION_DONE);
        e.setOnEditorActionListener((v, id, k) -> { if (id == EditorInfo.IME_ACTION_DONE) save.run(); return id == EditorInfo.IME_ACTION_DONE; });
        col.addView(button(L.t("Сохранить"), ui.onAccent, ui.accent, save), ui.margins(Ui.lp(-1, -2), 0, 12, 0, 0));
        if (host.renamed(d))
            col.addView(button(L.t("Вернуть название ТВ"), ui.accentInk, 0, () -> { box[0].dismiss(); host.rename(d, ""); read(); }), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        if (host.manual(d) || host.links().of(d.host) != null)
            col.addView(button(L.t("Убрать из списка"), ui.redInk, 0, () -> { box[0].dismiss(); host.forget(d); read(); }), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        box[0] = ui.ask(a, null, null, col, new String[0], new Runnable[0]);
        box[0].setTitle(d.name);                                   // not drawn: TalkBack says it as the window opens
    }

    private TextView button(String name, int ink, int fill, Runnable act) {
        TextView b = ui.text(name, 15, ink, true);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(ui.dp(48));
        b.setPadding(ui.dp(16), ui.dp(10), ui.dp(16), ui.dp(10));
        b.setBackground(ui.rippleRound(fill, 16));
        b.setFocusable(true);
        b.setOnClickListener(v -> act.run());
        return b;
    }

    // ------------------------------------------------------------ the search is running

    /** An arc that turns (motion off: three dots, lit in turn). The status line says it in words. */
    private final class Spin extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

        Spin(Context c) { super(c); setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO); }

        @Override protected void onDraw(Canvas c) {
            float m = getWidth() / 2f, w = ui.dp(2);
            long t = SystemClock.uptimeMillis();
            boolean moving = Motion.on(getContext());
            Motion.next(this, moving);
            if (!moving) { Motion.dots(c, p, m, m, m * 0.7f, m * 0.22f, ui.accent, t); return; }
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(w);
            p.setColor(ui.fgA(0.18f));
            c.drawCircle(m, m, m - w, p);
            p.setColor(ui.accent);
            c.drawArc(w, w, 2 * m - w, 2 * m - w, t % 1000 * 0.36f, 90, false, p);
        }
    }
}
